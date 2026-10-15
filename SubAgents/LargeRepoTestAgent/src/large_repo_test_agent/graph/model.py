from __future__ import annotations

import json
import sqlite3

from ..util import json_text, tokens, uid

EDGE_KINDS = {
    "contains",
    "imports",
    "calls",
    "inherits",
    "implements",
    "uses_resource",
    "publishes",
    "subscribes",
    "handles",
    "navigates",
    "binds_handler",
    "registers",
}


def add_node(
    db: sqlite3.Connection,
    *,
    kind: str,
    name: str,
    path: str | None,
    module: str,
    start: int = 0,
    end: int = 0,
    qualified: str = "",
    signature: str = "",
    metadata: dict | None = None,
    node_id: str | None = None,
) -> str:
    node_id = node_id or uid(kind, path, start, qualified or name)
    db.execute(
        "INSERT OR IGNORE INTO nodes VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            node_id,
            kind,
            name,
            qualified or name,
            path,
            module,
            start,
            end,
            signature[:1000],
            json_text(metadata or {}),
        ),
    )
    return node_id


def add_edge(
    db: sqlite3.Connection,
    src: str,
    dst: str,
    kind: str,
    path: str | None,
    line: int,
    evidence: str,
    confidence: str = "syntax",
    extractor: str = "tree-sitter",
    metadata: dict | None = None,
) -> None:
    if kind not in EDGE_KINDS:
        raise ValueError(kind)
    db.execute(
        "INSERT OR IGNORE INTO edges VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            uid("edge", src, dst, kind, path, line),
            src,
            dst,
            kind,
            path,
            line,
            evidence[:1000],
            confidence,
            extractor,
            json_text(metadata or {}),
        ),
    )


def add_ref(
    db: sqlite3.Connection,
    src: str,
    target: str,
    kind: str,
    path: str,
    line: int,
    evidence: str,
    metadata: dict | None = None,
) -> None:
    if target:
        cursor = db.execute(
            "INSERT INTO refs(src,target,kind,path,line,evidence,metadata) VALUES(?,?,?,?,?,?,?)",
            (src, target[:300], kind, path, line, evidence[:1000], json_text(metadata or {})),
        )
        db.execute(
            "INSERT INTO ref_targets(ref_id,short_name) VALUES(?,?)",
            (cursor.lastrowid, target[:300].replace("::", ".").split(".")[-1]),
        )


def index_symbols(db: sqlite3.Connection, paths: set[str] | None = None) -> None:
    if paths is None:
        db.execute("DELETE FROM symbols")
        rows = db.execute("SELECT * FROM nodes WHERE kind!='chunk'")
    else:
        db.execute("DELETE FROM symbols WHERE uid NOT IN (SELECT uid FROM nodes)")
        db.execute("CREATE TEMP TABLE IF NOT EXISTS symbol_paths(path TEXT PRIMARY KEY)")
        db.execute("DELETE FROM symbol_paths")
        db.executemany("INSERT INTO symbol_paths VALUES(?)", ((path,) for path in paths))
        db.execute(
            "DELETE FROM symbols WHERE uid IN (SELECT uid FROM nodes WHERE path IN "
            "(SELECT path FROM symbol_paths) OR kind='module')"
        )
        rows = db.execute(
            "SELECT * FROM nodes WHERE kind!='chunk' AND (path IN "
            "(SELECT path FROM symbol_paths) OR kind='module' OR "
            "(path IS NULL AND uid NOT IN (SELECT uid FROM symbols)))"
        )
    for row in rows:
        body = " ".join(
            str(row[key] or "")
            for key in ("name", "qualified_name", "path", "signature", "metadata")
        )
        db.execute(
            "INSERT INTO symbols(uid,text) VALUES(?,?)", (row["uid"], " ".join(tokens(body)))
        )


def reference_candidates(db: sqlite3.Connection, ref) -> tuple[list, str]:
    metadata = json.loads(ref["metadata"])
    target = ref["target"]
    short = target.replace("::", ".").split(".")[-1]
    callable_filter = " AND kind IN ('function','class')" if ref["kind"] == "calls" else ""
    rows = db.execute(
        "SELECT * FROM nodes WHERE qualified_name=? AND kind NOT IN ('chunk','file','module')"
        + callable_filter
        + " ORDER BY uid LIMIT 9",
        (target,),
    ).fetchall()
    receiver_type = metadata.get("receiver_type")
    if not rows and receiver_type:
        rows = db.execute(
            "SELECT * FROM nodes WHERE name=? AND (qualified_name LIKE ? OR qualified_name=?)"
            + callable_filter
            + " ORDER BY uid LIMIT 9",
            (short, "%." + receiver_type + "." + short, receiver_type + "." + short),
        ).fetchall()
        if not rows:
            return [], "declared_receiver_target_unavailable"
    if not rows and metadata.get("receiver") in (None, "", "this", "self"):
        rows = db.execute(
            "SELECT * FROM nodes WHERE name=? AND path=? AND kind NOT IN ('chunk','file','module')"
            + callable_filter
            + " ORDER BY uid LIMIT 9",
            (short, ref["path"]),
        ).fetchall()
    if not rows:
        rows = db.execute(
            "SELECT * FROM nodes WHERE name=? AND kind NOT IN ('chunk','file','module')"
            + callable_filter
            + " ORDER BY uid LIMIT 9",
            (short,),
        ).fetchall()
    return ([], "fanout_limited") if len(rows) > 8 else (rows, "" if rows else "unresolved_symbol")


def lazy_edges(db: sqlite3.Connection, node: dict, kinds: list[str], direction: str, limit: int):
    """Resolve only references adjacent to the requested node; never materialize a global call graph."""
    marks = ",".join("?" for _ in kinds)
    refs = {}
    if direction in ("out", "both"):
        for ref in db.execute(
            f"SELECT * FROM refs WHERE src=? AND kind IN ({marks}) ORDER BY id LIMIT ?",
            (node["uid"], *kinds, limit + 1),
        ):
            refs[ref["id"]] = ref
    if direction in ("in", "both"):
        for ref in db.execute(
            f"SELECT r.* FROM ref_targets t JOIN refs r ON r.id=t.ref_id WHERE "
            f"t.short_name=? AND r.kind IN ({marks}) ORDER BY r.id LIMIT ?",
            (node["name"], *kinds, limit + 1),
        ):
            refs[ref["id"]] = ref
    result, unresolved = [], []
    for ref in refs.values():
        candidates, reason = reference_candidates(db, ref)
        if reason:
            unresolved.append({"uid": ref["src"], "reason": reason, "target": ref["target"]})
        for target in candidates:
            if ref["src"] != node["uid"] and target["uid"] != node["uid"]:
                continue
            result.append(
                {
                    "id": uid(
                        "edge", ref["src"], target["uid"], ref["kind"], ref["path"], ref["line"]
                    ),
                    "src": ref["src"],
                    "dst": target["uid"],
                    "kind": ref["kind"],
                    "path": ref["path"],
                    "line": ref["line"],
                    "evidence": ref["evidence"],
                    "confidence": "candidate",
                    "extractor": "on-demand-resolver",
                    "metadata": json_text(
                        {
                            **json.loads(ref["metadata"]),
                            "candidate_count": len(candidates),
                            "requires_source_confirmation": True,
                        }
                    ),
                }
            )
    if len(refs) > limit:
        unresolved.append({"uid": node["uid"], "reason": "reference_budget"})
    return result, unresolved


def resolve_references(db: sqlite3.Connection) -> dict:
    # Re-resolve all symbolic references after an update: unchanged callers can have new targets.
    db.execute("DELETE FROM edges WHERE extractor='symbol-resolver'")
    db.execute("DELETE FROM unresolved")
    resolved = ambiguous = missing = 0
    for ref in db.execute("SELECT * FROM refs ORDER BY id"):
        metadata = json.loads(ref["metadata"])
        target = ref["target"]
        short = target.replace("::", ".").split(".")[-1]
        rows = db.execute(
            "SELECT * FROM nodes WHERE qualified_name=? AND kind NOT IN ('chunk','file','module') LIMIT 9",
            (target,),
        ).fetchall()
        if not rows and metadata.get("receiver") in (None, "", "this", "self"):
            rows = db.execute(
                "SELECT * FROM nodes WHERE name=? AND path=? AND kind NOT IN ('chunk','file','module') LIMIT 9",
                (short, ref["path"]),
            ).fetchall()
        if not rows:
            rows = db.execute(
                "SELECT * FROM nodes WHERE name=? AND kind NOT IN ('chunk','file','module') LIMIT 9",
                (short,),
            ).fetchall()
        if ref["kind"] == "calls":
            rows = [row for row in rows if row["kind"] in ("function", "class")]
        if not rows or len(rows) > 8:
            reason = "unresolved_symbol" if not rows else "fanout_limited"
            db.execute("INSERT INTO unresolved VALUES(?,?,?)", (ref["id"], reason, len(rows)))
            missing += 1
            continue
        for row in rows:
            add_edge(
                db,
                ref["src"],
                row["uid"],
                ref["kind"],
                ref["path"],
                ref["line"],
                ref["evidence"],
                "candidate",
                "symbol-resolver",
                {**metadata, "candidate_count": len(rows), "requires_source_confirmation": True},
            )
        if len(rows) > 1:
            ambiguous += 1
        else:
            resolved += 1
    index_symbols(db)
    return {
        "single_candidate_references": resolved,
        "ambiguous_references": ambiguous,
        "unresolved_references": missing,
        "resolution": "syntactic_candidates_not_type_checked",
    }
