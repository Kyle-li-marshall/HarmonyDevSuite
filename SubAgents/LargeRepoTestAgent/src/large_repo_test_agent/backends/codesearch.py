from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import time
import uuid
from pathlib import Path

from ..indexing.inventory import git_head
from ..retrieval.ranking import check_purpose, contextual_weight, identifiers, kind_weight
from ..telemetry import measured, span
from ..util import AgentError, atomic_json, file_hash, file_lock, read_json, safe_child, uid
from .codesearch_patches import runtime_identity
from .codesearch_verify import verify_index
from .mcp_client import ToolClient
from .progress import run_observed

UPSTREAM = "https://gitcode.com/OpenHarmonyToolkitsPlaza/codesearch.git"
UPSTREAM_COMMIT = "5731f61c618ef522a667db5577df1d1269513f38"


def backend_root(config) -> Path:
    return config.runtime_dir / "backends" / "codesearch" / config.repo_id


def binding_for(repo) -> tuple[Path, dict]:
    index = repo.config.codesearch_index
    if index is None:
        pointer = backend_root(repo.config) / (repo.snapshot + ".json")
        if not pointer.is_file():
            raise AgentError("backend_not_built", "Run backend build for this local snapshot first")
        index = Path(read_json(pointer)["index_path"])
    index = index.resolve()
    binding = read_json(index / "lrta-binding.json")
    if binding.get("runtime_identity") != runtime_identity(repo.config.codesearch_command):
        raise AgentError(
            "backend_runtime_changed",
            "CodeSearch runtime changed; rebuild its index for this snapshot",
        )
    if binding.get("snapshot") != repo.snapshot or binding.get("repo_id") != repo.config.repo_id:
        raise AgentError(
            "backend_snapshot_mismatch", "CodeSearch index is bound to another snapshot"
        )
    if binding.get("local_manifest_sha256") != file_hash(repo.root / "manifest.json"):
        raise AgentError("backend_snapshot_mismatch", "Local index manifest changed")
    if binding.get("meta_sha256") != file_hash(index / "meta.json"):
        raise AgentError(
            "backend_snapshot_mismatch", "CodeSearch metadata changed after attestation"
        )
    meta = read_json(index / "meta.json")
    if meta.get("lastCommit") != binding.get("source_commit"):
        raise AgentError("backend_snapshot_mismatch", "CodeSearch source commit differs")
    return index, binding


def isolated_env(home: Path) -> dict:
    home.mkdir(parents=True, exist_ok=True)
    return {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(home),
        "LANG": "C.UTF-8",
        "NODE_OPTIONS": "--max-old-space-size=4096",
    }


def relocate_metadata(output: Path, old: dict, source: Path) -> None:
    # Upstream CSV manifests contain absolute paths. Rebase only the private copy,
    # otherwise incremental merge can write into the previous published index.
    roots = ((Path(old["output_root"]), output), (Path(old["source_root"]), source))

    def relocate(value):
        if isinstance(value, dict):
            return {key: relocate(item) for key, item in value.items()}
        if isinstance(value, list):
            return [relocate(item) for item in value]
        if isinstance(value, str) and Path(value).is_absolute():
            for previous, current in roots:
                if Path(value).is_relative_to(previous):
                    return str(current / Path(value).relative_to(previous))
        return value

    for name in ("meta.json", "csv_meta.json"):
        for path in output.rglob(name):
            atomic_json(path, relocate(read_json(path)))


@measured("backend.build")
def build(repo, mode: str = "single", previous: Path | None = None) -> dict:
    config = repo.config
    if not config.codesearch_command:
        raise AgentError("backend_not_configured", "Set codesearch_command to the installed CLI")
    if mode not in ("single", "modules", "incremental"):
        raise AgentError("invalid_argument", "Expected single, modules or incremental")
    started = time.monotonic()
    work = backend_root(config) / ("build-" + uuid.uuid4().hex[:12])
    source = work / "source"
    output = work / "output"
    work.mkdir(parents=True)
    env = isolated_env(work / "home")
    env["CODESEARCH_MAX_FILE_BYTES"] = str(config.max_file_bytes)
    env["LRTA_CODESEARCH_TRACE_CLOSE"] = "1"
    identity = runtime_identity(config.codesearch_command)
    phase = "source_snapshot"
    try:
        if mode == "incremental":
            if previous is None:
                raise AgentError(
                    "invalid_argument", "Incremental build requires a previous attested index"
                )
            old = read_json(previous / "lrta-binding.json")
            if old.get("runtime_identity") != identity:
                raise AgentError(
                    "backend_runtime_changed",
                    "Rebuild modules before incrementally using a changed runtime",
                )
            if old.get("repo_id") != config.repo_id or old.get("mode") not in (
                "modules",
                "incremental",
            ):
                raise AgentError(
                    "backend_snapshot_mismatch",
                    "Previous index must be a module build of this repository",
                )
            shutil.copytree(old["source_root"], source)
            shutil.copytree(old["output_root"], output)
            relocate_metadata(output, old, source)
            for row in read_json(previous / "lrta-files.json"):
                old_path = safe_child(source, row["path"])
                if old_path.is_file():
                    old_path.unlink()
        else:
            source.mkdir()
        files = []
        with span(config, "backend.source_copy_hash"):
            for row in repo.db.execute(
                "SELECT path,sha256 FROM files WHERE sha256 IS NOT NULL ORDER BY path"
            ):
                original = safe_child(config.repo_path, row["path"])
                destination = safe_child(source, row["path"])
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(original, destination)
                if file_hash(destination) != row["sha256"]:
                    raise AgentError(
                        "stale_index", f"Source changed before backend build: {row['path']}"
                    )
                files.append(dict(row))
        for args in (
            ["init", "-q"],
            ["add", "--all"],
            [
                "-c",
                "user.name=LRTA snapshot",
                "-c",
                "user.email=lrta@localhost",
                "commit",
                "--allow-empty",
                "-qm",
                repo.snapshot,
            ],
        ):
            with span(config, "backend.source_git", operation=args[0]):
                subprocess.run(
                    ["git", "-C", str(source), *args], env=env, check=True, capture_output=True
                )
        source_commit = git_head(source)
        if mode == "single":
            command = [
                *config.codesearch_command,
                "analyze",
                str(source),
                "--output-path",
                str(output),
            ]
            index = output
        else:
            command = [
                *config.codesearch_command,
                "analyze-dist" if mode == "modules" else "incremental",
                str(source),
                str(output),
            ]
            index = output / "mergeRepo"
        phase = "analyze"
        with (work / "build.log").open("w") as log:
            try:
                with span(config, "backend.analyze", mode=mode):
                    completed = (
                        run_observed(config, command, env, log)
                        if config.metrics_enabled
                        else subprocess.run(
                            command,
                            env=env,
                            stdout=log,
                            stderr=subprocess.STDOUT,
                            timeout=config.backend_timeout_seconds,
                        )
                    )
                    if completed.returncode:
                        raise AgentError(
                            "backend_build_failed",
                            "CodeSearch build failed; snapshot not published",
                            log=str(work / "build.log"),
                            returncode=completed.returncode,
                            signal=(
                                signal.Signals(-completed.returncode).name
                                if completed.returncode < 0
                                else None
                            ),
                        )
            except subprocess.TimeoutExpired as exc:
                raise AgentError(
                    "backend_timeout",
                    "CodeSearch build timed out; snapshot not published",
                    log=str(work / "build.log"),
                ) from exc
        phase = "verification"
        with span(config, "backend.source_verify"):
            for row in files:
                if file_hash(safe_child(source, row["path"])) != row["sha256"]:
                    raise AgentError(
                        "backend_source_changed", "Backend modified the controlled source snapshot"
                    )
        meta = read_json(index / "meta.json")
        if meta.get("lastCommit") != source_commit:
            raise AgentError(
                "backend_snapshot_mismatch", "Backend did not index the controlled source commit"
            )
        with span(config, "backend.health_check"):
            health = (
                verify_index(config.codesearch_command, index, env, config.backend_timeout_seconds)
                if identity is not None
                else {"status": "unavailable", "reason": "unrecognized_runtime"}
            )
        binding = {
            "schema": "lrta.codesearch-binding/v1",
            "snapshot": repo.snapshot,
            "repo_id": config.repo_id,
            "local_manifest_sha256": file_hash(repo.root / "manifest.json"),
            "meta_sha256": file_hash(index / "meta.json"),
            "source_commit": source_commit,
            "source_root": str(source),
            "output_root": str(output),
            "index_path": str(index),
            "mode": mode,
            "files": len(files),
            "upstream": UPSTREAM,
            "adapter_reference_commit": UPSTREAM_COMMIT,
            "command": config.codesearch_command,
            "runtime_identity": identity,
            "health_check": health,
            "provider_line_base": 0,
            "build_seconds": round(time.monotonic() - started, 3),
        }
        atomic_json(index / "lrta-files.json", files)
        atomic_json(index / "lrta-binding.json", binding)
        atomic_json(backend_root(config) / (repo.snapshot + ".json"), {"index_path": str(index)})
        return binding
    except Exception as exc:
        atomic_json(
            work / "failed.json",
            {
                "snapshot": repo.snapshot,
                "published": False,
                "phase": phase,
                "error": {
                    "code": exc.code if isinstance(exc, AgentError) else type(exc).__name__,
                    "message": str(exc),
                    **(exc.details if isinstance(exc, AgentError) else {}),
                },
            },
        )
        raise


class CodeSearchBackend:
    def __init__(self, repo):
        self.repo = repo
        self.index, self.binding = binding_for(repo)
        config = repo.config
        if not config.codesearch_command:
            raise AgentError("backend_not_configured", "codesearch_command is empty")
        # The pinned MCP server's multi-process database mode is not yet attested.
        # Hold the lock only for this Repository's retrieval, never for a model session.
        self.client = None
        self._lock = file_lock(self.index / "lrta-client.lock", wait=True)
        with span(config, "backend.client_queue"):
            self._lock.__enter__()
        try:
            self.client = ToolClient(
                [*config.codesearch_command, "mcp", "--mode", "stdio", "--repo", str(self.index)],
                isolated_env(backend_root(config) / "client-home"),
                config.backend_timeout_seconds,
                config.backend_max_bytes,
            )
            repos = self.client.call("list_repos", {})
            if isinstance(repos, dict):
                repos = repos.get("repos", repos.get("repositories", []))
            if (
                not isinstance(repos, list)
                or len(repos) != 1
                or repos[0].get("lastCommit") != self.binding["source_commit"]
            ):
                raise AgentError(
                    "backend_snapshot_mismatch", "MCP serves an unexpected repository or commit"
                )
            self.name = repos[0]["name"]
        except Exception:
            self.close()
            raise

    def close(self):
        try:
            if self.client is not None:
                self.client.close()
                self.client = None
        finally:
            if self._lock is not None:
                self._lock.__exit__(None, None, None)
                self._lock = None

    def capabilities(self) -> dict:
        return {
            "backend": "codesearch",
            "snapshot": self.repo.snapshot,
            "tools": sorted(self.client.tools),
            "semantic_configured": bool(read_json(self.index / "meta.json").get("embedding_url")),
            "backend_stats": read_json(self.index / "meta.json").get("stats", {}),
            "runtime_identity": self.binding.get("runtime_identity"),
            "health_check": self.binding.get("health_check", {"status": "not_recorded"}),
            "incremental_build": "experimental_requires_repository_validation",
            "module_build": "experimental_requires_repository_validation",
            "attested": True,
            "concurrent_clients": "serialized_retrieval_only",
            "graph_precision": "external_candidates_require_source_confirmation",
        }

    def _map(self, candidate: dict) -> dict | None:
        if not isinstance(candidate, dict):
            return None
        path = candidate.get("filePath")
        if not isinstance(path, str):
            return None
        if Path(path).is_absolute():
            try:
                path = str(Path(path).relative_to(self.binding["source_root"]))
            except ValueError:
                return None
        if ".." in Path(path).parts:
            return None
        name = candidate.get("name")
        provider_id = candidate.get("id", candidate.get("uid"))
        is_file = candidate.get("type") == "File" or (
            isinstance(provider_id, str) and provider_id.startswith("File:")
        )
        line = candidate.get("startLine")
        if is_file and (type(line) is not int or line < 0):
            line = 0
        # This pinned release uses zero-based AST rows, including a row suffix in symbol IDs.
        if (type(line) is not int or line < 0) and isinstance(provider_id, str) and name:
            for label in ("Method", "Function", "Class", "Interface", "Constructor"):
                prefix = f"{label}:{path}:{name}:"
                if provider_id.startswith(prefix) and provider_id[len(prefix) :].isdigit():
                    line = int(provider_id[len(prefix) :])
                    break
        if type(line) is not int or line < 0:
            rows = self.repo.db.execute(
                "SELECT * FROM nodes WHERE path=? AND name=? AND kind IN ('function','class') LIMIT 2",
                (path, name),
            ).fetchall()
            if len(rows) != 1:
                return None
            line = rows[0]["start_line"]
        else:
            line += 1
        if is_file:
            row = self.repo.db.execute(
                "SELECT uid FROM nodes WHERE path=? AND kind='file'", (path,)
            ).fetchone()
        else:
            row = self.repo.db.execute(
                "SELECT uid FROM nodes WHERE path=? AND name=? AND start_line<=? AND end_line>=? "
                "AND kind IN ('function','class') ORDER BY end_line-start_line LIMIT 1",
                (path, name, line, line),
            ).fetchone()
        if row is None:
            return None
        return {
            "entity": self.repo.entity(row["uid"]),
            "match_line": line,
            "channels": ["codesearch_bm25"],
            "provider_uid": provider_id,
            "external_provenance": {
                "backend": "codesearch",
                "snapshot": self.repo.snapshot,
                "source_commit": self.binding["source_commit"],
                "provider_line_base": 0,
            },
        }

    @measured("backend.fulltext_search")
    def search(self, query: str, limit: int, modules: list[str] | None, purpose: str) -> dict:
        check_purpose(purpose)
        if not query.strip() or len(query) > 4096 or not 1 <= limit <= 100:
            raise AgentError("invalid_query", "Invalid backend query or limit")
        expanded, _ = self.repo.query_terms(query)
        names = identifiers([query])
        candidate_limit, rounds = min(100, max(30, limit * 3)), 0
        while True:
            rounds += 1
            scores, matches, discarded, capped = {}, {}, 0, False
            for table in ("Method", "Function", "Class", "File"):
                raw = self.client.call(
                    "bm25",
                    {
                        "query": " ".join(expanded)[:4096],
                        "tableName": table,
                        "limit": candidate_limit,
                        "include_content": False,
                    },
                )
                if isinstance(raw, dict):
                    raw = raw.get("results", raw.get("hits", []))
                if not isinstance(raw, list):
                    raise AgentError("backend_protocol", "BM25 did not return candidates")
                capped |= len(raw) >= candidate_limit
                seen = set()
                for rank, candidate in enumerate(raw[:candidate_limit], 1):
                    mapped = self._map(candidate)
                    if not mapped or (modules and mapped["entity"]["module"] not in modules):
                        discarded += 1
                        continue
                    key = mapped["entity"]["uid"]
                    if key in seen:
                        continue
                    seen.add(key)
                    matches.setdefault(key, mapped)
                    scores[key] = scores.get(key, 0) + 1 / (60 + rank)
            if not modules or len(matches) >= limit or not capped or candidate_limit == 100:
                break
            candidate_limit = min(100, candidate_limit * 2)
        for key, mapped in matches.items():
            entity = mapped["entity"]
            scores[key] *= kind_weight(entity, purpose) * contextual_weight(entity, names)
            if entity["name"] in names or entity["qualified_name"] in names:
                scores[key] *= 4
        ordered = sorted(matches, key=lambda key: (-scores[key], key))
        hits = [{**matches[key], "score": scores[key]} for key in ordered[:limit]]
        return {
            "snapshot": self.repo.snapshot,
            "query": query,
            "hits": hits,
            "backend": "codesearch",
            "semantic_enabled": False,
            "truncated": len(matches) > limit or discarded > 0 or capped,
            "scope": modules or "repository",
            "discarded_candidates": discarded,
            "provider_candidate_limit": candidate_limit,
            "retrieval_rounds": rounds,
            "search_scope_complete": False,
            "purpose": purpose,
            "note": "Per-table reciprocal ranks are fused; module post-filtering widens top-k up to 100, not exhaustive.",
        }

    @measured("graph.backend_neighbors")
    def neighbors(self, entity: dict, direction: str, limit: int) -> dict:
        result = self.client.call(
            "context",
            {
                "name": entity["name"],
                "file_path": entity["path"],
                "include_content": False,
                "repo": self.name,
            },
        )
        if not isinstance(result, dict) or result.get("status") != "found":
            return {
                "edges": [],
                "frontier": [{"uid": entity["uid"], "reason": "backend_ambiguous_or_missing"}],
            }
        target = self._map(result.get("symbol", {}))
        if not target or target["entity"]["uid"] != entity["uid"]:
            return {
                "edges": [],
                "frontier": [{"uid": entity["uid"], "reason": "backend_symbol_mismatch"}],
            }
        edges, frontier = [], []
        for side in ("incoming", "outgoing"):
            if (side == "incoming" and direction == "out") or (
                side == "outgoing" and direction == "in"
            ):
                continue
            for kind, candidates in result.get(side, {}).items():
                kind = {"extends": "inherits"}.get(kind, kind)
                if kind not in ("calls", "inherits", "implements", "imports"):
                    continue
                for candidate in candidates:
                    mapped = self._map(candidate)
                    if not mapped:
                        frontier.append(
                            {"uid": entity["uid"], "reason": "backend_relation_unmapped"}
                        )
                        continue
                    other = mapped["entity"]
                    src, dst = (other, entity) if side == "incoming" else (entity, other)
                    edges.append(
                        {
                            "id": uid(
                                "backend-edge", self.repo.snapshot, src["uid"], dst["uid"], kind
                            ),
                            "src": src["uid"],
                            "dst": dst["uid"],
                            "kind": kind,
                            "path": src["path"],
                            "line": src["start_line"],
                            "evidence": "CodeSearch context candidate; call site not independently verified",
                            "confidence": "candidate",
                            "extractor": "codesearch-context",
                            "metadata": json.dumps(
                                {
                                    "source_commit": self.binding["source_commit"],
                                    "requires_source_confirmation": True,
                                }
                            ),
                        }
                    )
        if len(edges) > limit:
            frontier.append({"uid": entity["uid"], "reason": "backend_fanout_limit"})
        if not edges:
            frontier.append(
                {"uid": entity["uid"], "reason": "backend_no_relations_not_proof_of_absence"}
            )
        return {"edges": edges[:limit], "frontier": frontier}
