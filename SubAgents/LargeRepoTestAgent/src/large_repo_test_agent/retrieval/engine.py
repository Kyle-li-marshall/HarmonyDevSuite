from __future__ import annotations

import json
import math
import re
from collections import defaultdict, deque

from ..config import Config
from ..graph.model import EDGE_KINDS, lazy_edges
from ..indexing.builder import assert_fresh, current_snapshot, toolchain
from ..storage.database import connect
from ..telemetry import measured, span
from ..util import AgentError, atomic_json, digest, file_hash, read_json, safe_child, tokens
from .ranking import (
    check_purpose,
    contextual_weight,
    identifiers,
    kind_weight,
    resource_group,
    select_variants,
)


def node_dict(row) -> dict:
    result = dict(row)
    result["metadata"] = json.loads(result["metadata"])
    return result


class Repository:
    def __init__(self, config: Config, snapshot: str | None = None, check_fresh: bool = True):
        self.config = config
        self.root = current_snapshot(config, snapshot)
        self.manifest = read_json(self.root / "manifest.json")
        self.snapshot = self.manifest["snapshot"]
        if check_fresh and self.manifest.get("graph_mode", "materialized") == "materialized":
            assert_fresh(config, self.manifest)
        elif check_fresh:
            if self.manifest["config_fingerprint"] != config.fingerprint:
                raise AgentError("stale_index", "Index interpretation settings changed")
            current = toolchain()
            if self.manifest["toolchain"] != current:
                from ..indexing.compatibility import verify_reuse

                verify_reuse(config, self.root, self.manifest, current)
        self.db = connect(self.root / "catalog.sqlite", readonly=True)
        self._verified: dict[str, tuple] = {}
        self._backend = None

    def close(self):
        try:
            if self._backend is not None:
                self._backend.close()
        finally:
            self.db.close()

    def backend(self):
        if self._backend is None:
            from ..backends.codesearch import CodeSearchBackend

            with span(self.config, "backend.mcp_open"):
                self._backend = CodeSearchBackend(self)
        return self._backend

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def entity(self, entity_id: str) -> dict:
        row = self.db.execute("SELECT * FROM nodes WHERE uid=?", (entity_id,)).fetchone()
        if row is None:
            raise AgentError(
                "entity_missing", f"Entity does not belong to this snapshot: {entity_id}"
            )
        return node_dict(row)

    def locate(self, path: str, line: int | None = None, name: str | None = None) -> dict:
        safe_child(self.config.repo_path, path)
        if (line is None and not name) or (line is not None and line < 1):
            raise AgentError("invalid_locator", "A positive source line or symbol name is required")
        sql = "SELECT * FROM nodes WHERE path=? AND kind IN ('function','class','chunk','resource_definition')"
        parameters = [path]
        if line is not None:
            sql += " AND start_line<=? AND end_line>=?"
            parameters.extend([line, line])
        if name:
            sql += " AND (name=? OR qualified_name=?)"
            parameters.extend([name, name])
        rows = self.db.execute(
            sql
            + " ORDER BY CASE kind WHEN 'chunk' THEN 1 ELSE 0 END,end_line-start_line,uid LIMIT 21",
            parameters,
        ).fetchall()
        return {
            "snapshot": self.snapshot,
            "path": path,
            "line": line,
            "candidates": [node_dict(row) for row in rows[:20]],
            "truncated": len(rows) > 20,
        }

    def find(self, entity_id: str, text: str, start_line: int | None = None, limit: int = 20):
        if not text.strip() or len(text) > 500 or not 1 <= limit <= 100:
            raise AgentError(
                "invalid_locator", "Use a nonempty literal and a result limit of 1..100"
            )
        entity = self.entity(entity_id)
        start = entity["start_line"] if start_line is None else start_line
        self.read(entity_id, start, 1, 64, 0)
        matches = []
        with safe_child(self.config.repo_path, entity["path"]).open(encoding="utf-8") as stream:
            for line, content in enumerate(stream, 1):
                if line > entity["end_line"]:
                    break
                if line >= start and text in content:
                    matches.append({"line": line, "text": content.strip()[:1000]})
                    if len(matches) > limit:
                        break
        return {
            "snapshot": self.snapshot,
            "uid": entity_id,
            "path": entity["path"],
            "matches": matches[:limit],
            "next_line": matches[limit]["line"] if len(matches) > limit else None,
            "note": "Location hints only; persist source windows before citing them",
        }

    def enclosing(self, entity: dict, line: int | None = None) -> dict:
        if entity["kind"] != "chunk":
            return entity
        definition = self.db.execute(
            "SELECT * FROM nodes WHERE path=? AND kind='resource_definition' AND start_line=? LIMIT 1",
            (entity["path"], line or entity["start_line"]),
        ).fetchone()
        if definition:
            return node_dict(definition)
        row = self.db.execute(
            """SELECT * FROM nodes WHERE path=? AND start_line<=? AND end_line>=?
                                 AND kind IN ('function','class')
                                 ORDER BY end_line-start_line,start_line DESC LIMIT 1""",
            (entity["path"], line or entity["start_line"], line or entity["start_line"]),
        ).fetchone()
        return node_dict(row) if row else entity

    def query_terms(self, query: str) -> tuple[list[str], list[str]]:
        if not query.strip() or len(query) > 4096:
            raise AgentError("invalid_query", "Query must contain 1..4096 characters")
        expanded = [query]
        for key, aliases in self.config.aliases.items():
            if key.lower() in query.lower():
                expanded.extend(aliases)
        terms = tokens(" ".join(expanded))[:40]
        if len(expanded) == 1 and re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", query.strip()):
            terms = [query.strip().lower()]
        return expanded, terms

    @measured("retrieval.route")
    def route(self, query: str, limit: int = 3, purpose: str = "behavior") -> dict:
        check_purpose(purpose)
        if not 1 <= limit <= 12:
            raise AgentError("invalid_argument", "Module routing limit must be 1..12")
        expanded, terms = self.query_terms(query)
        if not terms:
            return {"modules": [], "truncated": False, "method": "symbol_catalog"}
        expression = " OR ".join('"' + term.replace('"', '""') + '"' for term in terms)
        rows = []
        for code in (True, False):
            rows.extend(
                self.db.execute(
                    """SELECT n.*,bm25(symbols) AS rank FROM symbols
                                  JOIN nodes n ON n.uid=symbols.uid
                                  WHERE symbols MATCH ? AND n.module!='@shared' AND """
                    + (
                        "n.kind IN ('function','class')"
                        if code
                        else "n.kind NOT IN ('function','class')"
                    )
                    + " ORDER BY rank,n.uid LIMIT 201",
                    (expression,),
                ).fetchall()
            )
        scores: dict[str, float] = defaultdict(float)
        names = identifiers(expanded)
        groups = set()
        contributions = defaultdict(list)
        for rank, row in enumerate(rows, 1):
            entity = dict(row)
            group = resource_group(entity) or (entity["path"], entity["qualified_name"])
            if group in groups:
                continue
            groups.add(group)
            contributions[row["module"]].append(
                kind_weight(entity, purpose) * contextual_weight(entity, names) / (60 + rank)
            )
        for module, values in contributions.items():
            scores[module] = sum(
                value / (i + 1) for i, value in enumerate(sorted(values, reverse=True)[:8])
            )
        exact_names = names or expanded[:30]
        for row in self.db.execute(
            "SELECT DISTINCT module FROM nodes WHERE name IN ("
            + ",".join("?" for _ in exact_names)
            + ") AND path IS NOT NULL LIMIT 100",
            exact_names,
        ):
            scores[row["module"]] += 0.1
        ordered = sorted(scores, key=lambda name: (-scores[name], name))
        return {
            "modules": [
                {"name": name, "score": round(scores[name], 6)} for name in ordered[:limit]
            ],
            "truncated": len(rows) > 200 or len(ordered) > limit,
            "method": "symbol_catalog",
            "hard_boundary": False,
            "purpose": purpose,
            "aggregation": "unique_symbols_and_resource_keys_with_capped_module_votes",
        }

    @measured("retrieval.search")
    def search(
        self,
        query: str,
        limit: int = 12,
        modules: list[str] | None = None,
        purpose: str = "behavior",
        all_locales: bool = False,
        all_shards: bool = False,
    ) -> dict:
        if self.config.retrieval_backend == "codesearch":
            try:
                return self.backend().search(query, limit, modules, purpose)
            except AgentError as exc:
                if not self.config.backend_fallback:
                    raise
                result = self.search_native(query, limit, modules, purpose, all_locales, all_shards)
                result["backend_failure"] = {"code": exc.code, "message": str(exc)}
                result["fallback_used"] = True
                return result
        return self.search_native(query, limit, modules, purpose, all_locales, all_shards)

    def search_native(
        self,
        query: str,
        limit: int = 12,
        modules: list[str] | None = None,
        purpose: str = "behavior",
        all_locales: bool = False,
        all_shards: bool = False,
    ) -> dict:
        check_purpose(purpose)
        if not query.strip() or len(query) > 4096 or not 1 <= limit <= 100:
            raise AgentError(
                "invalid_query", "Query must contain 1..4096 characters; limit is 1..100"
            )
        expanded, terms = self.query_terms(query)
        if not terms:
            return {"snapshot": self.snapshot, "query": query, "hits": [], "truncated": False}
        expression = " OR ".join('"' + term.replace('"', '""') + '"' for term in terms)
        params: list = [expression]
        clause = ""
        if modules:
            clause = " AND n.module IN (" + ",".join("?" for _ in modules) + ")"
            params.extend(modules)
        candidates = max(30, limit * 3)
        locale_order = (
            "CASE "
            + " ".join(
                f"WHEN n.path LIKE ? THEN {i}" for i, _ in enumerate(self.config.resource_locales)
            )
            + f" ELSE {len(self.config.resource_locales)} END"
        )
        locale_patterns = [
            f"%/values{'-' + loc if loc != 'default' else ''}/%"
            for loc in self.config.resource_locales
        ]
        symbol_rows = []
        for code in (True, False):
            symbol_rows.extend(
                self.db.execute(
                    """SELECT n.*,bm25(symbols) AS rank FROM symbols
                                        JOIN nodes n ON n.uid=symbols.uid WHERE symbols MATCH ?"""
                    + clause
                    + (
                        " AND n.kind IN ('function','class')"
                        if code
                        else " AND n.kind NOT IN ('function','class')"
                    )
                    + f" ORDER BY {locale_order},rank,n.uid LIMIT ?",
                    (*params, *locale_patterns, candidates + 1),
                ).fetchall()
            )
        scores: dict[str, float] = defaultdict(float)
        matches: dict[str, dict] = {}
        channels: dict[str, set] = defaultdict(set)
        capped = len(symbol_rows) > candidates
        for rank, row in enumerate(symbol_rows, 1):
            item = dict(row)
            item.pop("rank")
            entity = node_dict(item)
            scores[entity["uid"]] += 1 / (60 + rank)
            matches[entity["uid"]] = {"entity": entity, "match_line": entity["start_line"]}
            channels[entity["uid"]].add("symbol")
        exact_names = identifiers(expanded) or expanded[:30]
        exact_params = (
            tuple(exact_names) + tuple(modules or []) + tuple(locale_patterns) + (candidates + 1,)
        )
        exact_rows = self.db.execute(
            "SELECT n.* FROM nodes n WHERE n.name IN ("
            + ",".join("?" for _ in exact_names)
            + ")"
            + clause
            + f" ORDER BY {locale_order},n.uid LIMIT ?",
            exact_params,
        ).fetchall()
        capped |= len(exact_rows) > candidates
        for rank, row in enumerate(exact_rows[:candidates], 1):
            entity = node_dict(row)
            scores[entity["uid"]] += 1 / (60 + rank)
            matches.setdefault(
                entity["uid"], {"entity": entity, "match_line": entity["start_line"]}
            )
            channels[entity["uid"]].add("exact_symbol")
        selected_shards = None
        if modules:
            selected_shards = {
                row[0]
                for row in self.db.execute(
                    "SELECT DISTINCT shard FROM files WHERE module IN ("
                    + ",".join("?" for _ in modules)
                    + ")",
                    modules,
                )
            }
        available = {int(path.stem) for path in (self.root / "shards").glob("*.sqlite")}
        eligible = available if selected_shards is None else available & selected_shards
        omitted = []
        if self.manifest.get("format", 1) >= 2 and not all_shards:
            ranked_shards = [
                row[0]
                for row in self.db.execute(
                    "SELECT shard,count(*) n FROM term_shards WHERE term IN ("
                    + ",".join("?" for _ in terms)
                    + ") GROUP BY shard ORDER BY n DESC,shard",
                    terms,
                )
                if row[0] in eligible
            ]
            omitted = ranked_shards[self.config.search_shard_limit :]
            selected_shards = set(ranked_shards[: self.config.search_shard_limit])
        else:
            selected_shards = eligible
        text_hits = []
        for shard in sorted((self.root / "shards").glob("*.sqlite")):
            if selected_shards is not None and int(shard.stem) not in selected_shards:
                continue
            db = connect(shard, readonly=True)
            try:
                # Module filtering occurs before LIMIT, including in mixed physical shards.
                if modules:
                    db.execute(
                        "ATTACH DATABASE ? AS catalog",
                        ((self.root / "catalog.sqlite").as_uri() + "?mode=ro",),
                    )
                    join = " JOIN catalog.files f ON f.path=c.path"
                    module_clause = " AND f.module IN (" + ",".join("?" for _ in modules) + ")"
                else:
                    join = module_clause = ""
                rows = db.execute(
                    "SELECT c.uid,c.start_line,c.text,bm25(chunks_fts) AS rank FROM chunks_fts JOIN chunks c ON c.id=chunks_fts.rowid"
                    + join
                    + " WHERE chunks_fts MATCH ?"
                    + module_clause
                    + " ORDER BY rank,c.uid LIMIT ?",
                    (expression, *(modules or []), candidates + 1),
                ).fetchall()
                capped |= len(rows) > candidates
                for local_rank, row in enumerate(rows[:candidates], 1):
                    lines = row["text"].splitlines() or [""]
                    best = max(
                        range(len(lines)), key=lambda i: len(set(tokens(lines[i])) & set(terms))
                    )
                    text_hits.append(
                        {
                            "uid": row["uid"],
                            "start_line": row["start_line"] + best,
                            "matched_terms": len(set(tokens(row["text"])) & set(terms)),
                            "local_rank": local_rank,
                        }
                    )
            finally:
                db.close()
        # Shard BM25 scales differ. Merge by shard-local reciprocal rank, not raw BM25 score.
        text_hits.sort(key=lambda hit: (-hit["matched_terms"], hit["local_rank"], hit["uid"]))
        seen = set()
        for hit in text_hits:
            original = self.entity(hit["uid"])
            entity = self.enclosing(original, hit["start_line"])
            key = entity["uid"]
            if key in seen:
                continue
            seen.add(key)
            scores[key] += 1 / (60 + len(seen))
            if key not in matches or "text" not in channels[key]:
                matches[key] = {
                    "entity": entity,
                    "match_line": hit["start_line"],
                    "match_column": original["metadata"].get("start_column", 0),
                    "chunk_uid": original["uid"],
                }
            channels[key].add("text")
        for key in scores:
            entity = matches[key]["entity"]
            scores[key] *= kind_weight(entity, purpose) * contextual_weight(entity, exact_names)
            path = entity.get("path") or ""
            if purpose != "resource":
                if "changelogs/" in path:
                    scores[key] *= 0.08
                elif "/test/" in path or "/androidTest/" in path or path.startswith("tests/"):
                    scores[key] *= 0.35
        ranked = sorted(scores, key=lambda key: (-scores[key], key))
        hits = [
            {**matches[key], "score": round(scores[key], 6), "channels": sorted(channels[key])}
            for key in ranked
        ]
        hits = select_variants(hits, self.config.resource_locales, all_locales)
        return {
            "snapshot": self.snapshot,
            "query": query,
            "expanded_query": expanded,
            "scope": modules or "repository",
            "hits": hits[:limit],
            "truncated": capped or len(ranked) > limit or bool(omitted),
            "unsearched_matching_shards": omitted,
            "search_scope_complete": not omitted,
            "backend": "native",
            "freshness": "snapshot_metadata; source hashes checked on read",
            "searched_shards": len(selected_shards)
            if selected_shards is not None
            else len(list((self.root / "shards").glob("*.sqlite"))),
            "search_mode": "symbol_and_bm25_rrf_with_aliases",
            "semantic_enabled": False,
            "global_fallback_available": bool(modules),
            "coverage": self.manifest["coverage"],
            "purpose": purpose,
            "resource_locales": "all" if all_locales else self.config.resource_locales,
        }

    @measured("graph.local_reference_resolution")
    def _local_relations(self, entity, kinds, direction, fanout):
        return lazy_edges(self.db, entity, kinds, direction, fanout)

    @measured("graph.traverse")
    def traverse(
        self,
        seeds: list[str],
        depth: int = 2,
        max_nodes: int = 60,
        fanout: int = 20,
        kinds: list[str] | None = None,
        direction: str = "both",
        max_edges: int = 160,
        query: str = "",
    ) -> dict:
        if (
            not seeds
            or len(seeds) > 50
            or not 0 <= depth <= 6
            or not 1 <= max_nodes <= 500
            or not 1 <= fanout <= 100
        ):
            raise AgentError("invalid_traversal", "Invalid graph seed/depth/node/fanout budget")
        if direction not in ("both", "in", "out") or not 1 <= max_edges <= 1000:
            raise AgentError("invalid_traversal", "Invalid direction/edge budget")
        kinds = kinds or sorted(EDGE_KINDS - {"contains", "imports"})
        if not set(kinds) <= EDGE_KINDS:
            raise AgentError("invalid_traversal", "Unknown edge type")
        nodes = {key: self.entity(key) for key in dict.fromkeys(seeds[:max_nodes])}
        pending = deque((key, 0) for key in nodes)
        visited = set()
        edges = {}
        frontier = []
        focus = {value.lower() for value in identifiers([query])}
        entity_cache = dict(nodes)
        kind_order = {
            kind: rank
            for rank, kind in enumerate(
                (
                    "calls",
                    "handles",
                    "publishes",
                    "subscribes",
                    "binds_handler",
                    "navigates",
                    "registers",
                    "uses_resource",
                    "inherits",
                    "implements",
                    "contains",
                    "imports",
                )
            )
        }

        def relevance(row, key):
            other = row["dst"] if row["src"] == key else row["src"]
            if other not in entity_cache:
                entity_cache[other] = self.entity(other)
            target = entity_cache[other]
            description = " ".join(
                str(target.get(field) or "")
                for field in ("name", "qualified_name", "path", "module")
            ).lower()
            matches = sum(term in description or term in row["evidence"].lower() for term in focus)
            return (-matches, kind_order.get(row["kind"], 99), row["id"])

        placeholders = ",".join("?" for _ in kinds)
        while pending:
            key, level = pending.popleft()
            if key in visited:
                continue
            visited.add(key)
            if level >= depth:
                frontier.append({"uid": key, "reason": "depth_limit"})
                continue
            branches = []
            if direction in ("out", "both"):
                branches.append("SELECT * FROM edges WHERE src=?")
            if direction in ("in", "both"):
                branches.append("SELECT * FROM edges WHERE dst=?")
            query = " UNION ".join(branch + f" AND kind IN ({placeholders})" for branch in branches)
            parameters = tuple(value for _ in branches for value in (key, *kinds))
            candidate_limit = min(500, max(fanout + 1, fanout * 4))
            rows = list(
                self.db.execute(
                    query + " ORDER BY kind,id LIMIT ?", (*parameters, candidate_limit + 1)
                ).fetchall()
            )
            if len(rows) > candidate_limit:
                frontier.append({"uid": key, "reason": "candidate_scan_limit"})
            if self.config.retrieval_backend == "codesearch" and nodes[key]["kind"] in (
                "function",
                "class",
            ):
                try:
                    relations = self.backend().neighbors(nodes[key], direction, candidate_limit)
                    inferred = [edge for edge in relations["edges"] if edge["kind"] in kinds]
                    missing = relations["frontier"]
                    if self.manifest.get("graph_mode") == "on_demand":
                        native, unresolved = self._local_relations(
                            nodes[key], kinds, direction, candidate_limit
                        )
                        inferred.extend(native)
                        missing.extend(unresolved)
                except AgentError as exc:
                    if not self.config.backend_fallback:
                        raise
                    inferred, missing = self._local_relations(
                        nodes[key], kinds, direction, candidate_limit
                    )
                    missing.append({"uid": key, "reason": "backend_fallback", "error": exc.code})
                # Stored syntax edges remain useful for resources and handlers.
                rows = [row for row in rows if row["extractor"] != "symbol-resolver"]
                rows = sorted([*rows, *inferred], key=lambda row: (row["kind"], row["id"]))
                frontier.extend(missing)
            elif self.manifest.get("graph_mode") == "on_demand":
                inferred, missing = self._local_relations(
                    nodes[key], kinds, direction, candidate_limit
                )
                rows = sorted([*rows, *inferred], key=lambda row: (row["kind"], row["id"]))
                frontier.extend(missing)
            rows = sorted(rows, key=lambda row: relevance(row, key))
            if len(rows) > fanout:
                frontier.extend(
                    {
                        "uid": key,
                        "next_uid": row["dst"] if row["src"] == key else row["src"],
                        "edge_id": row["id"],
                        "reason": "fanout_limit",
                    }
                    for row in rows[fanout:]
                )
            for row in rows[:fanout]:
                other = row["dst"] if row["src"] == key else row["src"]
                if (other not in nodes and len(nodes) >= max_nodes) or len(edges) >= max_edges:
                    frontier.append(
                        {
                            "uid": key,
                            "next_uid": other,
                            "edge_id": row["id"],
                            "reason": "graph_budget",
                        }
                    )
                    continue
                nodes.setdefault(other, self.entity(other))
                edge = dict(row)
                edge["metadata"] = json.loads(edge["metadata"])
                edge["evidence"] = edge["evidence"][:400]
                source = self.db.execute(
                    "SELECT sha256 FROM files WHERE path=?", (edge["path"],)
                ).fetchone()
                edge["file_sha256"] = source[0] if source else None
                edges[edge["id"]] = edge
                if other not in visited:
                    pending.append((other, level + 1))
        return {
            "snapshot": self.snapshot,
            "nodes": list(nodes.values()),
            "edges": list(edges.values()),
            "frontier": frontier,
            "truncated": bool(frontier) or len(seeds) > max_nodes,
            "depth": depth,
            "direction": direction,
            "limits": {"max_nodes": max_nodes, "max_edges": max_edges, "fanout": fanout},
            "graph_precision": "syntax_and_candidates_not_runtime_proof",
        }

    @measured("source.read")
    def read(
        self,
        entity_id: str,
        start_line: int | None = None,
        max_lines: int = 60,
        max_chars: int = 6000,
        start_column: int | None = None,
    ) -> dict:
        if (
            not 1 <= max_lines <= 300
            or not 64 <= max_chars <= 32000
            or (start_column is not None and start_column < 0)
        ):
            raise AgentError("invalid_read", "Read budget is outside allowed limits")
        entity = self.entity(entity_id)
        if start_column is None:
            start_column = entity["metadata"].get("start_column", 0)
        if not entity["path"]:
            raise AgentError(
                "no_source", "Symbolic node has no body; traverse to a source-bearing node"
            )
        row = self.db.execute("SELECT * FROM files WHERE path=?", (entity["path"],)).fetchone()
        path = safe_child(self.config.repo_path, entity["path"])
        if path.is_symlink():
            raise AgentError("stale_index", "Source was replaced by a symlink")
        try:
            stat = path.stat()
            identity = (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
            if self._verified.get(entity["path"]) != identity:
                if file_hash(path) != row["sha256"]:
                    raise AgentError("stale_index", f"Source hash changed: {entity['path']}")
                self._verified[entity["path"]] = identity
        except OSError as exc:
            raise AgentError("source_unavailable", str(exc)) from exc
        start_line = entity["start_line"] if start_line is None else start_line
        if not entity["start_line"] <= start_line <= entity["end_line"]:
            raise AgentError("invalid_read", "Requested start line is outside the entity")
        key = digest([self.snapshot, entity_id, start_line, start_column, max_lines, max_chars])
        cache = self.config.runtime_dir / "cache" / self.snapshot / key[:2] / (key + ".json")
        if cache.is_file():
            return {**read_json(cache), "cache_hit": True}
        lines = []
        remaining = max_chars
        final_line = start_line
        cursor = None
        with path.open(encoding="utf-8") as stream:
            for number, line in enumerate(stream, 1):
                if number < start_line:
                    continue
                if number > min(entity["end_line"], start_line + max_lines - 1):
                    cursor = (
                        {"start_line": number, "start_column": 0}
                        if number <= entity["end_line"]
                        else None
                    )
                    break
                column = start_column if number == start_line else 0
                if column >= len(line) and column:
                    raise AgentError("invalid_read", "start_column exceeds line length")
                selected = line[column : column + remaining]
                lines.append(selected)
                final_line = number
                remaining -= len(selected)
                if column + len(selected) < len(line):
                    cursor = {"start_line": number, "start_column": column + len(selected)}
                    break
                if remaining == 0:
                    cursor = (
                        {"start_line": number + 1, "start_column": 0}
                        if number < entity["end_line"]
                        else None
                    )
                    break
        # Recheck after reading, so a concurrent edit never acquires valid evidence provenance.
        after = path.stat()
        if identity != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise AgentError("source_changed", "Source changed during the read")
        body = "".join(lines)
        result = {
            "snapshot": self.snapshot,
            "uid": entity_id,
            "path": entity["path"],
            "file_sha256": row["sha256"],
            "start_line": start_line,
            "end_line": final_line,
            "start_column": start_column,
            "text": body,
            "next": cursor,
            "truncated": cursor is not None,
            "estimated_tokens": math.ceil(len(body.encode()) / 3),
            "evidence_id": "evidence:"
            + digest([self.snapshot, entity_id, start_line, start_column, body])[:24],
            "cache_hit": False,
        }
        atomic_json(cache, result)
        return result

    def coverage(self, limit: int = 50, offset: int = 0, status: str | None = None) -> dict:
        if not 1 <= limit <= 200 or offset < 0:
            raise AgentError("invalid_argument", "Invalid coverage pagination")
        where = "status=?" if status else "status NOT IN ('indexed','indexed_resources')"
        parameters = (status,) if status else ()
        rows = self.db.execute(
            "SELECT path,language,status,detail FROM files WHERE "
            + where
            + " ORDER BY path LIMIT ? OFFSET ?",
            (*parameters, limit + 1, offset),
        ).fetchall()
        return {
            "snapshot": self.snapshot,
            "summary": self.manifest["coverage"],
            "files": [dict(row) for row in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None,
        }
