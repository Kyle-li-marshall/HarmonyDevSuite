from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import resource
import shutil
import sqlite3
import time
import uuid
from collections import OrderedDict
from pathlib import Path

from .. import __version__
from ..config import Config
from ..graph.model import add_edge, add_node, index_symbols, resolve_references
from ..storage.database import connect, create_catalog, create_shard
from ..telemetry import Accumulated, measured, span
from ..util import (
    AgentError,
    atomic_json,
    digest,
    file_hash,
    file_lock,
    json_text,
    read_json,
    tokens,
    uid,
)
from .inventory import Inventory, git_head, inventory_fingerprint, stat_identity
from .parsers import extract

INDEX_FORMAT = 2


def toolchain() -> dict:
    packages = (
        "tree-sitter",
        "tree-sitter-java",
        "tree-sitter-kotlin",
        "tree-sitter-typescript",
        "tree-sitter-javascript",
        "tree-sitter-python",
        "tree-sitter-c",
        "tree-sitter-cpp",
    )
    source_root = Path(__file__).resolve().parents[1]
    implementation = digest(
        [
            (str(path.relative_to(source_root)), file_hash(path))
            for path in sorted(source_root.rglob("*.py"))
        ]
    )
    return {
        "lrta": __version__,
        "implementation": implementation,
        **{name: importlib.metadata.version(name) for name in packages},
    }


def current_snapshot(config: Config, snapshot: str | None = None) -> Path:
    if snapshot is None:
        pointer = config.index_root / "current.json"
        if not pointer.is_file():
            raise AgentError("index_missing", "Build an index first with: lrta index build")
        snapshot = read_json(pointer)["snapshot"]
    if (
        not isinstance(snapshot, str)
        or len(snapshot) != 24
        or any(c not in "0123456789abcdef" for c in snapshot)
    ):
        raise AgentError("invalid_snapshot", "Invalid snapshot identifier")
    path = config.index_root / "snapshots" / snapshot
    if not (path / "manifest.json").is_file():
        raise AgentError("index_missing", f"Snapshot is unavailable: {snapshot}")
    return path


def assert_fresh(config: Config, manifest: dict) -> None:
    if manifest["config_fingerprint"] != config.fingerprint:
        raise AgentError("stale_index", "Index interpretation settings changed; rebuild the index")
    current = toolchain()
    if manifest["toolchain"] != current:
        from .compatibility import verify_reuse

        verify_reuse(config, current_snapshot(config, manifest["snapshot"]), manifest, current)
    if manifest["inventory_fingerprint"] != inventory_fingerprint(config):
        raise AgentError(
            "stale_index", "Source checkout changed; rebuild and start a run on the new snapshot"
        )


class Shards:
    def __init__(self, root: Path):
        self.root = root
        self.handles: OrderedDict[int, sqlite3.Connection] = OrderedDict()

    def get(self, number: int) -> sqlite3.Connection:
        if number in self.handles:
            self.handles.move_to_end(number)
            return self.handles[number]
        if len(self.handles) >= 4:
            _, old = self.handles.popitem(last=False)
            old.commit()
            old.close()
        path = self.root / f"{number:03d}.sqlite"
        exists = path.exists()
        if exists and path.stat().st_nlink > 1:
            temporary = path.with_suffix(".copy")
            shutil.copyfile(path, temporary)
            os.replace(temporary, path)
        db = connect(path)
        if not exists:
            create_shard(db)
        self.handles[number] = db
        return db

    def close(self):
        for db in self.handles.values():
            db.commit()
            db.close()
        self.handles.clear()


def chunks(source: str, line_limit: int, char_limit: int):
    buffer: list[str] = []
    start = 1
    count = 0
    for line_no, line in enumerate(source.splitlines(keepends=True), 1):
        if buffer and (len(buffer) >= line_limit or count + len(line) > char_limit):
            yield start, line_no - 1, "".join(buffer), 0
            buffer, count = [], 0
        if not buffer:
            start = line_no
        if len(line) > char_limit:
            for offset in range(0, len(line), char_limit):
                yield line_no, line_no, line[offset : offset + char_limit], offset
        else:
            buffer.append(line)
            count += len(line)
    if buffer:
        yield start, start + len(buffer) - 1, "".join(buffer), 0


def remove_file(db, shards: Shards, row):
    path = row["path"]
    db.execute(
        "DELETE FROM edges WHERE path=? OR src IN (SELECT uid FROM nodes WHERE path=?) OR dst IN (SELECT uid FROM nodes WHERE path=?)",
        (path, path, path),
    )
    db.execute(
        "DELETE FROM ref_targets WHERE ref_id IN (SELECT id FROM refs WHERE path=?)", (path,)
    )
    db.execute("DELETE FROM refs WHERE path=?", (path,))
    db.execute("DELETE FROM nodes WHERE path=?", (path,))
    shards.get(row["shard"]).execute("DELETE FROM chunks WHERE path=?", (path,))
    db.execute("DELETE FROM files WHERE path=?", (path,))


@measured("index.build")
def build_index(config: Config, full: bool = False) -> dict:
    started = time.monotonic()
    root = config.index_root
    with file_lock(root / "writer.lock"):
        initial_inventory = inventory_fingerprint(config)
        previous = None
        if not full and (root / "current.json").exists():
            previous = current_snapshot(config)
            old_manifest = read_json(previous / "manifest.json")
            if (
                old_manifest["config_fingerprint"] != config.fingerprint
                or old_manifest["toolchain"] != toolchain()
            ):
                previous = None
            elif old_manifest["inventory_fingerprint"] == initial_inventory:
                return {**old_manifest, "reused_snapshot": True}
        stage = root / (".build-" + uuid.uuid4().hex)
        (stage / "shards").mkdir(parents=True)
        db = connect(stage / "catalog.sqlite")
        shards = Shards(stage / "shards")
        metrics = Accumulated(config)
        try:
            if previous:
                old = connect(previous / "catalog.sqlite", readonly=True)
                old.backup(db)
                old.close()
                for shard in (previous / "shards").glob("*.sqlite"):
                    os.link(shard, stage / "shards" / shard.name)
            else:
                create_catalog(db)
            db.execute("CREATE TEMP TABLE seen(path TEXT PRIMARY KEY)")
            db.execute("CREATE TEMP TABLE incoming(shard INTEGER, path TEXT, content TEXT)")
            with span(config, "index.inventory_catalog"):
                for row in Inventory(config).records():
                    db.execute(
                        "INSERT INTO incoming VALUES(?,?,?)",
                        (row["shard"], row["path"], json_text(row)),
                    )
            db.execute("DELETE FROM edges WHERE src IN (SELECT uid FROM nodes WHERE kind='module')")
            db.execute("DELETE FROM nodes WHERE kind='module'")
            changed = reused = deleted = 0
            changed_paths, changed_shards = set(), set()
            # Disk sort by physical shard keeps only a few SQLite writer handles resident.
            for incoming in db.execute("SELECT content FROM incoming ORDER BY shard,path"):
                row = json.loads(incoming[0])
                db.execute("INSERT INTO seen VALUES(?)", (row["path"],))
                old = db.execute("SELECT * FROM files WHERE path=?", (row["path"],)).fetchone()
                if (
                    old
                    and stat_identity(dict(old)) == stat_identity(row)
                    and old["module"] == row["module"]
                    and old["detail"] == row["detail"]
                    and row["status"] != "pending"
                ):
                    reused += 1
                    continue
                if (
                    old
                    and row["status"] == "pending"
                    and stat_identity(dict(old)) == stat_identity(row)
                    and old["module"] == row["module"]
                    and old["sha256"]
                ):
                    reused += 1
                    continue
                if old:
                    changed_shards.add(old["shard"])
                    remove_file(db, shards, old)
                changed += 1
                changed_paths.add(row["path"])
                changed_shards.add(row["shard"])
                if row["status"] == "pending":
                    try:
                        path = config.repo_path / row["path"]
                        with metrics.measure("index.source_read_hash"):
                            with path.open("rb") as stream:
                                source = stream.read(config.max_file_bytes + 1)
                            if len(source) > config.max_file_bytes:
                                raise AgentError(
                                    "source_changed", f"File grew while indexing: {row['path']}"
                                )
                            row["sha256"] = hashlib.sha256(source).hexdigest()
                            content = source.decode("utf-8")
                        if "\0" in content:
                            row.update(status="binary", detail="NUL in source")
                        else:
                            file_id = add_node(
                                db,
                                kind="file",
                                name=Path(row["path"]).name,
                                qualified=row["path"],
                                path=row["path"],
                                module=row["module"],
                                start=1,
                                end=max(1, len(content.splitlines())),
                                metadata={"file_sha256": row["sha256"]},
                            )
                            with metrics.measure("index.chunks_and_fts"):
                                shard = shards.get(row["shard"])
                                for number, (start, end, body, column) in enumerate(
                                    chunks(content, config.chunk_lines, config.chunk_chars)
                                ):
                                    chunk_id = uid("chunk", row["path"], start, number)
                                    shard.execute(
                                        "INSERT INTO chunks(uid,path,start_line,end_line,text,search_text) VALUES(?,?,?,?,?,?)",
                                        (
                                            chunk_id,
                                            row["path"],
                                            start,
                                            end,
                                            body,
                                            " ".join(tokens(row["path"] + " " + body)),
                                        ),
                                    )
                                    add_node(
                                        db,
                                        kind="chunk",
                                        name=f"{Path(row['path']).name}:{start}",
                                        path=row["path"],
                                        module=row["module"],
                                        start=start,
                                        end=end,
                                        node_id=chunk_id,
                                        metadata={
                                            "file_sha256": row["sha256"],
                                            "start_column": column,
                                        },
                                    )
                            with metrics.measure("index.syntax_extract"):
                                row["status"], row["detail"] = extract(
                                    db, row, source, config, file_id
                                )
                    except (OSError, UnicodeDecodeError) as exc:
                        row.update(status="unreadable", detail=str(exc)[:300])
                db.execute(
                    "INSERT INTO files VALUES(:path,:module,:shard,:language,:size,:mtime_ns,:ctime_ns,:mode,:sha256,:status,:detail)",
                    row,
                )
                if changed % 100 == 0:
                    db.commit()
            for old in db.execute(
                "SELECT * FROM files WHERE path NOT IN (SELECT path FROM seen)"
            ).fetchall():
                remove_file(db, shards, old)
                deleted += 1
                changed_paths.add(old["path"])
                changed_shards.add(old["shard"])
            for row in db.execute("SELECT DISTINCT module FROM files WHERE sha256 IS NOT NULL"):
                add_node(
                    db,
                    kind="module",
                    name=row["module"],
                    path=None,
                    module=row["module"],
                    node_id=uid("module", row["module"]),
                )
            for row in db.execute("SELECT uid,module,path FROM nodes WHERE kind='file'"):
                add_edge(
                    db,
                    uid("module", row["module"]),
                    row["uid"],
                    "contains",
                    row["path"],
                    1,
                    "Module membership",
                    extractor="module-catalog",
                )
            with span(config, "index.references", graph_mode=config.graph_mode):
                if config.graph_mode == "materialized":
                    resolution = resolve_references(db)
                else:
                    index_symbols(db, changed_paths if previous else None)
                    resolution = {
                        "resolution": "on_demand",
                        "references": db.execute("SELECT count(*) FROM refs").fetchone()[0],
                        "global_call_graph_materialized": False,
                    }
            # Rebuild only changed shard summaries. Tokens are streamed, not accumulated repo-wide.
            for shard_number in sorted(changed_shards):
                with metrics.measure("index.shard_summary"):
                    db.execute("DELETE FROM term_shards WHERE shard=?", (shard_number,))
                    shard = shards.get(shard_number)
                    for chunk in shard.execute("SELECT search_text FROM chunks"):
                        db.executemany(
                            "INSERT OR IGNORE INTO term_shards VALUES(?,?)",
                            ((term, shard_number) for term in set(chunk[0].split())),
                        )
            db.execute(
                "DELETE FROM nodes WHERE path IS NULL AND kind!='module' AND uid NOT IN (SELECT src FROM edges UNION SELECT dst FROM edges)"
            )
            coverage = {
                row[0]: row[1]
                for row in db.execute("SELECT status,count(*) FROM files GROUP BY status")
            }
            file_count = db.execute("SELECT count(*) FROM files").fetchone()[0]
            node_count = db.execute("SELECT count(*) FROM nodes").fetchone()[0]
            edge_count = db.execute("SELECT count(*) FROM edges").fetchone()[0]
            db.commit()
            shards.close()
            if inventory_fingerprint(config) != initial_inventory:
                raise AgentError(
                    "source_changed",
                    "Repository changed during indexing; snapshot was not published",
                )
            snapshot = digest(
                [config.repo_id, initial_inventory, config.fingerprint, toolchain(), INDEX_FORMAT]
            )[:24]
            manifest = {
                "schema": "lrta.index/v1",
                "format": INDEX_FORMAT,
                "snapshot": snapshot,
                "repo_id": config.repo_id,
                "repo_path": str(config.repo_path),
                "name": config.name,
                "commit": git_head(config.repo_path),
                "build_target": config.build_target,
                "config_fingerprint": config.fingerprint,
                "inventory_fingerprint": initial_inventory,
                "toolchain": toolchain(),
                "shard_count": config.shard_count,
                "files": file_count,
                "nodes": node_count,
                "edges": edge_count,
                "coverage": coverage,
                "resolution": resolution,
                "scope": {
                    "excluded_patterns": config.exclude,
                    "include_untracked": config.include_untracked,
                    "follow_symlinks": False,
                },
                "semantic_index": "not_configured",
                "graph_precision": "syntax_and_candidates",
                "graph_mode": config.graph_mode,
                "source_mode": "read_only_live_checkout_with_hash_validation",
                "metrics": {
                    "seconds": round(time.monotonic() - started, 3),
                    "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    "changed_files": changed,
                    "reused_files": reused,
                    "deleted_files": deleted,
                    "incremental": previous is not None,
                    "reference_resolution": "global_rebuild_on_disk"
                    if config.graph_mode == "materialized"
                    else "queried_per_task",
                    "updated_shard_summaries": len(changed_shards),
                },
            }
            atomic_json(stage / "manifest.json", manifest)
            db.close()
            destination = root / "snapshots" / snapshot
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                shutil.rmtree(stage)
            else:
                os.replace(stage, destination)
            atomic_json(root / "current.json", {"snapshot": snapshot})
            return manifest
        except BaseException:
            shards.close()
            db.close()
            shutil.rmtree(stage, ignore_errors=True)
            raise
        finally:
            metrics.flush()
