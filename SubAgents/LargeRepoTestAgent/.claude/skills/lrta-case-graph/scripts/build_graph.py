#!/usr/bin/env python3
"""从固定快照的绑定产物或已有 v2 数据生成离线用例关系图。"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
from collections import OrderedDict
from datetime import UTC, datetime
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]

CALLS_PER_SOURCE = 2
TOTAL_CANDIDATES = 10
MAX_REF_SCAN = 80
DIRECTORIES_PER_MODULE = 100


def module_of(path: str | None) -> str:
    if not path:
        return "unknown"
    parts = path.split("/")
    if parts[0] == "business_modules" and len(parts) > 1:
        return parts[1]
    return parts[0]


class Catalog:
    def __init__(self, path: Path):
        self.db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA query_only=ON")
        self.cache: dict[str, dict] = {}

    def node(self, uid: str) -> dict | None:
        if uid in self.cache:
            return self.cache[uid]
        row = self.db.execute(
            "SELECT uid,kind,name,path,module,start_line,end_line FROM nodes WHERE uid=?",
            (uid,),
        ).fetchone()
        self.cache[uid] = dict(row) if row else None
        return self.cache[uid]

    def enclosing(self, path: str, line: int | None) -> dict | None:
        if not path or line is None or line < 1:
            return None
        row = self.db.execute(
            """SELECT uid,kind,name,path,module,start_line,end_line FROM nodes
               WHERE path=? AND start_line<=? AND end_line>=?
                 AND kind IN ('function','class')
               ORDER BY end_line-start_line, start_line DESC LIMIT 1""",
            (path, line, line),
        ).fetchone()
        return dict(row) if row else None

    def file_node(self, path: str) -> dict | None:
        row = self.db.execute(
            "SELECT uid,kind,name,path,module,start_line,end_line FROM nodes "
            "WHERE path=? AND kind='file' LIMIT 1",
            (path,),
        ).fetchone()
        return dict(row) if row else None

    def calls_refs(self, uid: str) -> list[sqlite3.Row]:
        return self.db.execute(
            "SELECT id,target,path,line,evidence,metadata FROM refs "
            "WHERE src=? AND kind='calls' ORDER BY line, id LIMIT ?",
            (uid, MAX_REF_SCAN + 1),
        ).fetchall()

    def binding_nodes(self, path: str, start: int, end: int) -> list[dict]:
        rows = self.db.execute(
            "SELECT uid,kind,name,path,module,start_line,end_line FROM nodes "
            "WHERE path=? AND kind='function' AND start_line<=? AND end_line>=? "
            "ORDER BY end_line-start_line,uid",
            (path, end, start),
        ).fetchall()
        enclosing = [r for r in rows if r["start_line"] <= start and r["end_line"] >= end]
        if enclosing:
            return [dict(enclosing[0])]
        if rows:
            return [dict(r) for r in rows]
        node = self.enclosing(path, start)
        if node and node["end_line"] >= end:
            return [node]
        node = self.file_node(path)
        return [node] if node else []

    def resolve(self, ref) -> tuple[list[dict], str]:
        meta = json.loads(ref["metadata"])
        target = ref["target"]
        short = target.replace("::", ".").split(".")[-1]
        callable_filter = " AND kind IN ('function','class')"
        rows = self.db.execute(
            "SELECT uid,kind,name,path,module,start_line,end_line FROM nodes "
            "WHERE qualified_name=? AND kind NOT IN ('chunk','file','module')"
            + callable_filter
            + " ORDER BY uid LIMIT 9",
            (target,),
        ).fetchall()
        receiver_type = meta.get("receiver_type")
        if not rows and receiver_type:
            rows = self.db.execute(
                "SELECT uid,kind,name,path,module,start_line,end_line FROM nodes "
                "WHERE name=? AND (qualified_name LIKE ? OR qualified_name=?)"
                + callable_filter
                + " ORDER BY uid LIMIT 9",
                (short, f"%.{receiver_type}.{short}", receiver_type + "." + short),
            ).fetchall()
            if not rows:
                return [], "declared_receiver_target_unavailable"
        if not rows and meta.get("receiver") in (None, "", "this", "self"):
            rows = self.db.execute(
                "SELECT uid,kind,name,path,module,start_line,end_line FROM nodes "
                "WHERE name=? AND path=? AND kind NOT IN ('chunk','file','module')"
                + callable_filter
                + " ORDER BY uid LIMIT 9",
                (short, ref["path"]),
            ).fetchall()
        if not rows:
            rows = self.db.execute(
                "SELECT uid,kind,name,path,module,start_line,end_line FROM nodes "
                "WHERE name=? AND kind NOT IN ('chunk','file','module')"
                + callable_filter
                + " ORDER BY uid LIMIT 9",
                (short,),
            ).fetchall()
        if len(rows) > 8:
            return [], "fanout_limited"
        if not rows:
            return [], "unresolved_symbol"
        return [dict(r) for r in rows], ""

    def close(self):
        self.db.close()


def short_node(n: dict) -> dict:
    return {
        "uid": n["uid"],
        "kind": n["kind"],
        "name": n["name"],
        "path": n["path"],
        "module": n["module"] or module_of(n["path"]),
        "start": n.get("start_line") or 0,
        "end": n.get("end_line") or 0,
    }


def build_repo_map(cat: Catalog) -> dict:
    """从索引统计全部模块，目录信息仅作为辅助元数据。"""
    modules: OrderedDict[str, dict] = OrderedDict()
    rows = cat.db.execute(
        "SELECT path,module FROM nodes WHERE kind='file' AND path IS NOT NULL ORDER BY path"
    )
    for row in rows:
        path = row["path"] or ""
        parts = path.split("/")
        module = row["module"] or (
            parts[1] if len(parts) > 1 and parts[0] == "business_modules" else parts[0]
        )
        directory = "/".join(parts[:3]) if len(parts) >= 3 else path
        item = modules.setdefault(
            module, {"id": module, "name": module, "files": 0, "dirs": OrderedDict()}
        )
        item["files"] += 1
        if directory not in item["dirs"] and len(item["dirs"]) >= DIRECTORIES_PER_MODULE:
            item["directory_files_omitted"] = item.get("directory_files_omitted", 0) + 1
            continue
        directory_item = item["dirs"].setdefault(
            directory,
            {
                "id": directory,
                "name": parts[2] if len(parts) >= 3 else directory,
                "path": directory,
                "files": 0,
            },
        )
        directory_item["files"] += 1
    for row in cat.db.execute(
        "SELECT module,kind,COUNT(*) AS n FROM nodes WHERE kind IN ('function','class') GROUP BY module,kind"
    ):
        if row["module"] in modules:
            modules[row["module"]][row["kind"] + "s"] = row["n"]
    return {
        "modules": [
            {
                **item,
                "dirs": list(item["dirs"].values()),
            }
            for item in modules.values()
        ],
        "files": sum(item["files"] for item in modules.values()),
        "directories": sum(len(item["dirs"]) for item in modules.values()),
        "directory_limit_per_module": DIRECTORIES_PER_MODULE,
    }


def build_case(task: str, cat: Catalog, index: dict, runtime: Path, snapshot: str):
    base = runtime / "a2h" / task
    if not (base / "bindings.json").exists():
        return None, "missing_bindings"
    if (base / "run.json").exists():
        run = json.loads((base / "run.json").read_text(encoding="utf-8"))
        if run.get("status") != "completed":
            return None, "unaccepted_run:" + str(run.get("status"))
    report_path = base / "report.json"
    if not report_path.is_file():
        return None, "missing_acceptance_report"
    bindings = json.loads((base / "bindings.json").read_text(encoding="utf-8"))
    if bindings.get("snapshot") != snapshot:
        raise ValueError(f"{task}: bindings.json 的快照与指定快照不一致")
    case_meta = {}
    if (base / "case.json").exists():
        case_meta = json.loads((base / "case.json").read_text(encoding="utf-8"))
    report = json.loads(report_path.read_text(encoding="utf-8"))
    task_meta = json.loads((runtime / "tasks" / task / "task.json").read_text(encoding="utf-8"))
    if (
        any(
            value.get("snapshot") != snapshot
            or value.get("case_id") != bindings["case_id"]
            or value.get("task_id") != task
            for value in (bindings, report)
        )
        or task_meta.get("task_id") != task
        or task_meta.get("snapshot") != snapshot
    ):
        raise ValueError(f"{task}: 任务、验收报告或用例身份不一致")
    if task_meta.get("repo_id") != cat.repo_id:
        raise ValueError(f"{task}: 源码任务属于另一仓库")
    if report.get("citation_validation") != "passed":
        return None, "citations_not_accepted"
    catalog_path = runtime / "tasks" / task / "evidence_catalog.json"
    if not catalog_path.exists():
        return None, "missing_evidence_catalog"
    evidence = json.loads(catalog_path.read_text(encoding="utf-8"))
    if evidence.get("snapshot") != snapshot:
        raise ValueError(f"{task}: evidence_catalog.json 的快照与指定快照不一致")
    if any(i.get("snapshot", snapshot) != snapshot for i in evidence["items"]):
        raise ValueError(f"{task}: 源码片段包含其他快照")
    items = {i["evidence_id"]: i for i in evidence["items"]}
    if len(items) != len(evidence["items"]):
        raise ValueError(f"{task}: 重复源码片段 ID")
    source_path = runtime / "tasks" / task / "export/source_evidence.json"
    if not source_path.exists():
        return None, "missing_source_export"
    sources = {i["evidence_id"]: i for i in json.loads(source_path.read_text(encoding="utf-8"))}

    case_id = bindings["case_id"]
    nodes: OrderedDict[str, dict] = OrderedDict()
    meta_by_uid: dict[str, dict] = {}
    claims = []
    tps = []
    diagnostics = []
    point_ids = [p["test_point_id"] for p in bindings.get("bindings", [])]
    if len(set(point_ids)) != len(point_ids) or len(point_ids) != report.get("test_points"):
        raise ValueError(f"{task}: 测试点与验收分母不一致")
    if case_meta.get("test_points") and set(point_ids) != {
        p["id"] for p in case_meta["test_points"]
    }:
        raise ValueError(f"{task}: 绑定遗漏原始测试点")

    def touch(uid: str, meta: dict) -> dict:
        meta_by_uid.setdefault(uid, meta)
        if uid not in nodes:
            nodes[uid] = {
                "uid": uid,
                "provenance": [],
                "tps": [],
                "aspects": [],
                "chain_order": None,
            }
        return nodes[uid]

    for tp in bindings.get("bindings", []):
        tp_id = tp["test_point_id"]
        aspects = []
        for part in tp.get("parts", []):
            for chk in part.get("checks", []):
                ev = items.get(chk.get("evidence_id"))
                if ev is None or chk.get("evidence_id") not in sources:
                    raise ValueError(f"{task}: {tp_id} 引用了未保存的源码片段")
                start, end = chk["start_line"], chk["end_line"]
                source = sources[chk["evidence_id"]]
                original_node = cat.node(ev.get("uid"))
                if not original_node or original_node["path"] != ev["path"]:
                    raise ValueError(f"{task}: 片段 UID 与文件身份不一致")
                if any(
                    source.get(k) != ev.get(k)
                    for k in ("snapshot", "path", "file_sha256", "start_line", "end_line", "uid")
                ):
                    raise ValueError(f"{task}: 导出源码与片段目录不一致")
                file_row = cat.db.execute(
                    "SELECT sha256 FROM files WHERE path=?", (ev["path"],)
                ).fetchone()
                if not file_row or file_row[0] != ev["file_sha256"]:
                    raise ValueError(f"{task}: 源码片段与索引文件哈希不一致")
                if not ev["start_line"] <= start <= end <= ev["end_line"]:
                    raise ValueError(f"{task}: 引用行超出持久化窗口")
                quote = chk.get("quote", "").strip()
                excerpt = "\n".join(
                    source["text"].splitlines()[
                        start - ev["start_line"] : end - ev["start_line"] + 1
                    ]
                )
                if not quote or quote not in excerpt:
                    raise ValueError(f"{task}: 引文不在指定源码行中")
                mapped = cat.binding_nodes(ev["path"], start, end)
                if not mapped:
                    raise ValueError(f"{task}: 引用无法映射到索引节点: {ev['path']}:{start}")
                uids = []
                status = part.get("status", "unknown")
                for raw in mapped:
                    uid, meta = raw["uid"], short_node(raw)
                    uids.append(uid)
                    node = touch(uid, meta)
                    provenance = "binding" if status == "supported" else "reference"
                    if provenance not in node["provenance"]:
                        node["provenance"].append(provenance)
                    if tp_id not in node["tps"]:
                        node["tps"].append(tp_id)
                    if chk.get("aspect") and chk["aspect"] not in node["aspects"]:
                        node["aspects"].append(chk["aspect"])
                if chk.get("aspect") and chk["aspect"] not in aspects:
                    aspects.append(chk["aspect"])
                claims.append(
                    {
                        "tp": tp_id,
                        "asp": chk.get("aspect") or "action",
                        "st": status,
                        "c": chk.get("claim") or "",
                        "q": quote,
                        "u": uids[0],
                        "us": uids,
                        "evidence_id": ev["evidence_id"],
                        "file": ev["path"],
                        "file_sha256": ev["file_sha256"],
                        "ls": start,
                        "le": end,
                        "w": [ev["start_line"], ev["end_line"]],
                    }
                )
        tps.append(
            {
                "id": tp_id,
                "description": tp.get("description") or "",
                "status": tp.get("status") or "unknown",
                "aspects": aspects,
            }
        )

    # 锚点路径只保留成功映射到当前索引的单元。
    chains = []
    anchor_path = base / "source_locator/code_anchor_index.json"
    anchors = {}
    if anchor_path.exists():
        anchors = json.loads(anchor_path.read_text(encoding="utf-8")).get("anchors", {})
    anchor_edges = []
    for key, anchor in anchors.items():
        tp_id = key.split(" > ")[-1]
        if tp_id not in {t["id"] for t in tps}:
            continue
        steps = []
        for i, step in enumerate(anchor.get("call_chain") or [], 1):
            enc = cat.enclosing(step.get("file"), step.get("line"))
            meta = short_node(enc) if enc else None
            if not meta:
                diagnostics.append(
                    {
                        "kind": "unmapped_anchor",
                        "tp": tp_id,
                        "order": i,
                        "file": step.get("file"),
                        "line": step.get("line"),
                    }
                )
                continue
            node = touch(meta["uid"], meta)
            if "anchor" not in node["provenance"]:
                node["provenance"].append("anchor")
            if tp_id not in node["tps"]:
                node["tps"].append(tp_id)
            if node["chain_order"] is None:
                node["chain_order"] = i
            steps.append(
                {
                    "o": i,
                    "u": meta["uid"],
                    "m": step.get("method") or meta["name"],
                    "f": step.get("file"),
                    "l": step.get("line") or 0,
                }
            )
        if steps:
            for left, right in zip(steps, steps[1:], strict=False):
                if right["o"] == left["o"] + 1 and left["u"] != right["u"]:
                    anchor_edges.append(
                        {
                            "s": left["u"],
                            "d": right["u"],
                            "tp": tp_id,
                            "authority": "model_anchor_sequence",
                            "runtime_verified": False,
                        }
                    )
            chains.append(
                {
                    "tp": tp_id,
                    "entry": anchor.get("source_file"),
                    "confidence": anchor.get("confidence"),
                    "steps": steps,
                }
            )

    # 符号调用只作有预算的一跳候选扩展，不计入绑定覆盖。
    seeds = set(nodes)
    expanded: list[dict] = []
    expanded_edges: list[dict] = []
    expanded_uids: set[str] = set(seeds)
    unresolved: dict[str, dict] = {}
    call_edges = []
    edge_keys = set()
    refs_scanned = 0
    bounded_sources = []

    ordered_sources = sorted(
        nodes.values(),
        key=lambda n: (
            n["chain_order"] is None,
            n["chain_order"] or 99,
            meta_by_uid[n["uid"]]["name"],
        ),
    )
    for node in ordered_sources:
        meta = meta_by_uid[node["uid"]]
        if meta["kind"] not in ("function", "class"):
            continue
        src = {**node, **meta}
        got = 0
        refs = cat.calls_refs(src["uid"])
        if len(refs) > MAX_REF_SCAN:
            bounded_sources.append(src["uid"])
        for ref in refs[:MAX_REF_SCAN]:
            refs_scanned += 1
            cands, why = cat.resolve(ref)
            if why:
                unresolved.setdefault(
                    str(ref["id"]),
                    {
                        "source": src["uid"],
                        "target": ref["target"],
                        "line": ref["line"],
                        "reason": why,
                    },
                )
                continue
            if len(cands) > 1:
                unresolved.setdefault(
                    str(ref["id"]),
                    {
                        "source": src["uid"],
                        "target": ref["target"],
                        "line": ref["line"],
                        "reason": "ambiguous",
                    },
                )
                continue
            tgt = cands[0]
            edge = {
                "s": src["uid"],
                "d": tgt["uid"],
                "k": "calls",
                "l": ref["line"] or 0,
                "origin": ref["target"],
                "authority": "static_symbol_candidate",
                "runtime_verified": False,
            }
            pair = (src["uid"], tgt["uid"])
            if pair in edge_keys:
                continue
            if tgt["uid"] in seeds:
                call_edges.append(edge)
                edge_keys.add(pair)
                continue
            if tgt["uid"] not in expanded_uids and (
                len(expanded) >= TOTAL_CANDIDATES or got >= CALLS_PER_SOURCE
            ):
                unresolved.setdefault(
                    str(ref["id"]),
                    {
                        "source": src["uid"],
                        "target": ref["target"],
                        "line": ref["line"],
                        "reason": "candidate_budget",
                    },
                )
                continue
            edge_keys.add(pair)
            expanded_edges.append(edge)
            if tgt["uid"] in expanded_uids:
                next(n for n in expanded if n["uid"] == tgt["uid"])["callers"].append(src["uid"])
                continue
            expanded_uids.add(tgt["uid"])
            meta = short_node(tgt)
            meta_by_uid.setdefault(meta["uid"], meta)
            expanded.append({"uid": meta["uid"], "callers": [src["uid"]]})
            got += 1

    seed_nodes = [n for n in nodes.values() if "binding" in n["provenance"]]
    files = sorted(
        {meta_by_uid[n["uid"]]["path"] for n in seed_nodes if meta_by_uid[n["uid"]]["path"]}
    )
    units = sum(meta_by_uid[n["uid"]]["kind"] in ("function", "class") for n in seed_nodes)
    windows = len({c["evidence_id"] for c in claims})
    depth = max((len(c["steps"]) for c in chains), default=0)
    transitions = 0
    transitions = sum(
        meta_by_uid[e["s"]]["module"] != meta_by_uid[e["d"]]["module"] for e in anchor_edges
    )
    status = "complete" if all(t["status"] == "complete" for t in tps) else "partial"

    metrics = {
        "files": len(files),
        "units": units,
        "functions": sum(meta_by_uid[n["uid"]]["kind"] == "function" for n in seed_nodes),
        "classes": sum(meta_by_uid[n["uid"]]["kind"] == "class" for n in seed_nodes),
        "windows": windows,
        "claims": len(claims),
        "depth": depth,
        "cross_module": transitions,
        "modules": sorted({meta_by_uid[n["uid"]]["module"] for n in seed_nodes}),
        "candidate_edges": len(expanded_edges),
        "static_call_edges": len(call_edges),
        "anchor_edges": len({(e["s"], e["d"]) for e in anchor_edges}),
        "candidate_shown": len(expanded),
        "unresolved": {
            "fanout_limited": sum(
                1 for u in unresolved.values() if u["reason"] == "fanout_limited"
            ),
            "ambiguous": sum(1 for u in unresolved.values() if u["reason"] == "ambiguous"),
            "unresolved_symbol": sum(
                1 for u in unresolved.values() if u["reason"] == "unresolved_symbol"
            ),
        },
    }

    for uid, meta in meta_by_uid.items():
        index.setdefault(
            uid,
            [meta["name"], meta["kind"], meta["path"], meta["module"], meta["start"], meta["end"]],
        )

    return (
        {
            "id": case_id,
            "title": case_meta.get("title") or bindings.get("title") or "",
            "domain": case_meta.get("domain") or case_id.split("-")[0],
            "status": status,
            "tp_count": len(tps),
            "tps": tps,
            "nodes": list(nodes.values()),
            "chains": chains,
            "claims": claims,
            "expanded": expanded,
            "expanded_edges": expanded_edges,
            "call_edges": call_edges,
            "anchor_edges": anchor_edges,
            "diagnostics": diagnostics,
            "relation_coverage": {
                "refs_scanned": refs_scanned,
                "bounded_sources": bounded_sources,
                "unresolved": list(unresolved.values()),
                "exhaustive": False,
            },
            "acceptance": {
                "citation_validation": report["citation_validation"],
                "semantic_correctness_verified": report.get("semantic_correctness_verified", False),
                "runtime_behavior_verified": report.get("runtime_behavior_verified", False),
            },
            "files": files,
            "metrics": metrics,
        },
        None,
    )


def build_payload(args: argparse.Namespace) -> dict:
    runtime = args.runtime_dir.resolve()
    snapshot_dir = runtime / "indexes" / args.repo_id / "snapshots" / args.snapshot
    manifest = json.loads((snapshot_dir / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("snapshot") != args.snapshot or manifest.get("repo_id") != args.repo_id:
        raise ValueError("索引清单的仓库或快照标识不匹配")
    cat = Catalog(snapshot_dir / "catalog.sqlite")
    cat.repo_id = args.repo_id
    index: dict[str, list] = {}
    cases = []
    skipped = []
    paths = set()
    for pattern in args.task_glob:
        if "/" in pattern or "\\" in pattern or pattern == "..":
            raise ValueError("--task-glob 只接受 a2h 下的任务目录名或通配符")
        paths.update(p for p in (runtime / "a2h").glob(pattern) if p.is_dir())
    if not paths:
        raise ValueError("未找到匹配任务")
    inputs = {str(snapshot_dir / "manifest.json"): sha256(snapshot_dir / "manifest.json")}
    try:
        for path in sorted(paths):
            task = path.name
            if args.case_id:
                raw_path = path / "case.json"
                if not raw_path.exists():
                    raise ValueError(f"{task}: 无法确认所选任务的用例身份")
                raw = json.loads(raw_path.read_text(encoding="utf-8"))
                if raw.get("id") not in args.case_id:
                    continue
            source_paths = [
                path / name
                for name in (
                    "case.json",
                    "bindings.json",
                    "report.json",
                    "run.json",
                    "source_locator/code_anchor_index.json",
                )
            ]
            source_paths.extend(
                runtime / "tasks" / task / name
                for name in ("task.json", "evidence_catalog.json", "export/source_evidence.json")
            )
            inputs.update({str(p): sha256(p) for p in source_paths if p.is_file()})
            case, err = build_case(task, cat, index, runtime, args.snapshot)
            if err or not case["claims"]:
                skipped.append({"task_id": task, "reason": err or "no_bound_claims"})
                continue
            case["task_id"] = task
            cases.append(case)
        repo_stats = {
            "files": cat.db.execute("SELECT COUNT(*) FROM nodes WHERE kind='file'").fetchone()[0],
            "units": cat.db.execute(
                "SELECT COUNT(*) FROM nodes WHERE kind IN ('function','class')"
            ).fetchone()[0],
            "nodes": cat.db.execute("SELECT COUNT(*) FROM nodes").fetchone()[0],
            "functions": cat.db.execute(
                "SELECT COUNT(*) FROM nodes WHERE kind='function'"
            ).fetchone()[0],
            "classes": cat.db.execute("SELECT COUNT(*) FROM nodes WHERE kind='class'").fetchone()[
                0
            ],
            "index_coverage": manifest.get("coverage", {}),
        }
        repo_map = build_repo_map(cat)
    finally:
        cat.close()
    if any(sha256(Path(p)) != value for p, value in inputs.items()):
        raise ValueError("构建期间输入材料发生变化")

    reverse: dict[str, list[str]] = {}
    for c in cases:
        for n in c["nodes"]:
            reverse.setdefault(n["uid"], []).append(c["id"])

    return {
        "schema": "lrta.case-lens/v2",
        "snapshot": args.snapshot,
        "repo_id": args.repo_id,
        "generated_at": datetime.now(UTC).isoformat(),
        "source": str(runtime),
        "repo": repo_stats,
        "repoMap": repo_map,
        "stats": {
            "cases": len(cases),
            "skipped": len(skipped),
            "claims": sum(len(c["claims"]) for c in cases),
            "units": len(index),
        },
        "cases": cases,
        "index": index,
        "reverse": reverse,
        "skipped_tasks": skipped,
        "provenance": {
            "input_sha256": inputs,
            "validation": "accepted_bindings_persisted_quotes_index_hashes",
            "producer_sha256": sha256(Path(__file__)),
            "source_code_read": False,
            "catalog_size_bytes": (snapshot_dir / "catalog.sqlite").stat().st_size,
        },
    }


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def union_lines(claims: list[dict]) -> int:
    by_file = {}
    for claim in claims:
        if claim["st"] == "supported":
            by_file.setdefault(claim["file"], []).append((claim["ls"], claim["le"]))
    total = 0
    for ranges in by_file.values():
        end = -1
        for start, stop in sorted(ranges):
            total += max(0, stop - max(start, end + 1) + 1)
            end = max(end, stop)
    return total


def metrics(cases: list[dict], index: dict) -> dict:
    covered = {n["uid"] for c in cases for n in c["nodes"] if "binding" in n["provenance"]}
    functions = {u for u in covered if index[u][1] == "function"}
    classes = {u for u in covered if index[u][1] == "class"}
    claims = [cl for c in cases for cl in c["claims"]]
    files = {index[u][2] for u in covered}
    references = {}
    for case in cases:
        for uid in {n["uid"] for n in case["nodes"] if "binding" in n["provenance"]}:
            references[uid] = references.get(uid, 0) + 1
    return {
        "cases": len(cases),
        "files": len(files),
        "units": len(functions | classes),
        "functions": len(functions),
        "classes": len(classes),
        "modules": sorted({index[u][3] for u in covered}),
        "windows": len({c.get("evidence_id", (c["file"], *c["w"])) for c in claims}),
        "cited_lines": union_lines(claims),
        "static_call_edges": len({(e["s"], e["d"]) for c in cases for e in c.get("call_edges", [])})
        if all("call_edges" in c for c in cases)
        else None,
        "anchor_edges": len({(e["s"], e["d"]) for c in cases for e in c.get("anchor_edges", [])}),
        "candidate_edges": len(
            {(e["s"], e["d"]) for c in cases for e in c.get("expanded_edges", [])}
        ),
        "shared_units": sum(
            n > 1 and index[u][1] in ("function", "class") for u, n in references.items()
        ),
        "test_points": sum(len(c["tps"]) for c in cases),
        "complete_points": sum(t["status"] == "complete" for c in cases for t in c["tps"]),
    }


def validate_payload(payload: dict) -> None:
    if payload.get("schema") != "lrta.case-lens/v2":
        raise ValueError("仅支持 lrta.case-lens/v2 数据")
    if not payload.get("repo_id") or not payload.get("snapshot"):
        raise ValueError("数据缺少 repo_id 或 snapshot")
    repo = payload.get("repo", {})
    if (
        any(type(repo.get(k)) is not int or repo[k] < 0 for k in ("files", "units"))
        or repo["files"] == 0
    ):
        raise ValueError("缺少有效的全仓文件/单元分母，不能用所选用例并集代替")
    modules = payload.get("repoMap", {}).get("modules", [])
    module_ids = {m["id"] for m in modules}
    if not module_ids or len(module_ids) != len(modules):
        raise ValueError("全仓模块底图为空或模块 ID 重复")
    if sum(m["files"] for m in modules) != repo["files"]:
        raise ValueError("模块文件合计与全仓文件分母不一致")
    if not payload.get("cases"):
        raise ValueError("没有可显示的绑定用例")
    index = payload["index"]
    seen = set()
    for case in payload["cases"]:
        if case["id"] in seen:
            raise ValueError(f"重复用例 {case['id']}，请用 --task-glob 明确选择批次")
        seen.add(case["id"])
        if not case.get("claims"):
            raise ValueError(f"{case['id']}: 无已绑定源码条目")
        uids = {n["uid"] for n in case["nodes"]}
        uids.update(n["uid"] for n in case.get("expanded", []))
        for chain in case.get("chains", []):
            uids.update(s["u"] for s in chain["steps"])
        uids.update(c["u"] for c in case["claims"])
        for claim in case["claims"]:
            uids.update(claim.get("us", []))
            if (
                type(claim["ls"]) is not int
                or type(claim["le"]) is not int
                or not 1 <= claim["ls"] <= claim["le"]
            ):
                raise ValueError(f"{case['id']}: 无效引文行号")
        for edge in (
            case.get("expanded_edges", [])
            + case.get("call_edges", [])
            + case.get("anchor_edges", [])
        ):
            uids.update((edge["s"], edge["d"]))
        for uid in uids:
            if uid not in index or len(index[uid]) != 6:
                raise ValueError(f"{case['id']}: 节点 {uid} 缺少完整元数据")
            if index[uid][3] not in module_ids:
                raise ValueError(f"{case['id']}: 节点 {uid} 的模块不在全仓底图中")
        if case["tp_count"] != len(case["tps"]) or len({t["id"] for t in case["tps"]}) != len(
            case["tps"]
        ):
            raise ValueError(f"{case['id']}: 测试点分母错误")


def finalize_payload(payload: dict, args: argparse.Namespace) -> dict:
    if args.case_id:
        found = {c["id"] for c in payload["cases"]}
        missing = set(args.case_id) - found
        if missing:
            raise ValueError("指定用例不存在或未绑定成功: " + ", ".join(sorted(missing)))
        payload["cases"] = [c for c in payload["cases"] if c["id"] in args.case_id]
    payload["cases"].sort(key=lambda c: c["id"])
    reverse: dict[str, list[str]] = {}
    needed = set()
    for case in payload["cases"]:
        for node in case["nodes"]:
            needed.add(node["uid"])
            reverse.setdefault(node["uid"], []).append(case["id"])
        needed.update(c["u"] for c in case["claims"])
        for claim in case["claims"]:
            needed.update(claim.get("us", []))
            claim.setdefault("file", payload["index"][claim["u"]][2])
        needed.update(n["uid"] for n in case.get("expanded", []))
        for chain in case.get("chains", []):
            needed.update(s["u"] for s in chain["steps"])
        for edge in (
            case.get("expanded_edges", [])
            + case.get("call_edges", [])
            + case.get("anchor_edges", [])
        ):
            needed.update((edge["s"], edge["d"]))
    payload["index"] = {u: v for u, v in payload["index"].items() if u in needed}
    payload["reverse"] = reverse
    for case in payload["cases"]:
        case["metrics"].update(metrics([case], payload["index"]))
    payload["selection_metrics"] = metrics(payload["cases"], payload["index"])
    if any(payload["selection_metrics"][k] > payload["repo"][k] for k in ("files", "units")):
        raise ValueError("绑定分子超出索引分母")
    payload["stats"] = {
        "cases": len(payload["cases"]),
        "skipped": len(payload.get("skipped_tasks", [])),
        "claims": sum(len(c["claims"]) for c in payload["cases"]),
        "units": len(payload["index"]),
    }
    payload["graph_scope"] = {
        "modules": "repository_index",
        "module_edges": "bound_case_anchor_chains",
        "functions": "selected_case_binding_and_anchor",
        "candidate_edges": "bounded_symbol_resolution",
        "call_edges": "static_symbol_candidates_among_case_nodes_not_runtime_calls",
        "anchor_edges": "model_authored_sequence_not_verified_direct_calls",
        "coverage": "source_binding_not_runtime_execution",
    }
    payload["display"] = {"functions_per_module": args.functions_per_module}
    payload["generated_at"] = datetime.now(UTC).isoformat()
    return payload


def write_bundle(payload: dict, output: Path) -> None:
    if output.exists():
        raise ValueError("输出目录已存在，请指定新目录以保留历史产物")
    template = SKILL_ROOT / "assets" / "case-graph.html"
    if not template.is_file():
        raise ValueError("缺少离线模板 assets/case-graph.html")
    resources = [SKILL_ROOT / "assets" / name for name in ("case-graph.css", "case-graph.js")]
    for resource in resources:
        if not resource.is_file():
            raise ValueError(f"缺少离线资源 assets/{resource.name}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".case-graph-", dir=output.parent) as temporary:
        stage = Path(temporary) / "bundle"
        data_dir = stage / "data"
        data_dir.mkdir(parents=True)
        text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        (data_dir / "case-lens.json").write_text(text, encoding="utf-8")
        script = text.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
        (data_dir / "case-lens.data.js").write_text(
            "window.CASE_LENS=" + script + ";\n", encoding="utf-8"
        )
        shutil.copyfile(template, stage / "index.html")
        for resource in resources:
            shutil.copyfile(resource, stage / resource.name)
        icons = SKILL_ROOT / "assets/icons"
        if icons.is_dir():
            shutil.copytree(icons, stage / "icons")
        # The parent exists, but a concurrent destination is never replaced.
        output.mkdir()
        try:
            for child in stage.iterdir():
                shutil.move(str(child), output / child.name)
        except BaseException:
            shutil.rmtree(output)
            raise


def positive_int(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("参数必须大于 0")
    return parsed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--dataset", type=Path, help="已有 lrta.case-lens/v2 JSON 文件")
    source.add_argument("--runtime-dir", type=Path, help="包含 a2h/tasks/indexes 的运行目录")
    parser.add_argument("--repo-id", help="索引仓库 ID")
    parser.add_argument("--snapshot", help="固定快照 ID")
    parser.add_argument(
        "--task-glob", action="append", default=[], help="任务目录名通配符，可重复指定"
    )
    parser.add_argument("--case-id", action="append", default=[], help="仅导出指定用例，可重复指定")
    parser.add_argument(
        "--functions-per-module", type=positive_int, default=28, help="模块展开预算"
    )
    parser.add_argument("--output", type=Path, required=True, help="尚不存在的输出目录")
    args = parser.parse_args()
    if args.runtime_dir and not (args.repo_id and args.snapshot and args.task_glob):
        parser.error("--runtime-dir 必须同时指定 --repo-id、--snapshot、--task-glob")
    if args.dataset and (args.repo_id or args.snapshot or args.task_glob):
        parser.error("--dataset 不与运行目录参数混用")
    try:
        payload = (
            json.loads(args.dataset.read_text(encoding="utf-8"))
            if args.dataset
            else build_payload(args)
        )
        validate_payload(payload)
        payload = finalize_payload(payload, args)
        validate_payload(payload)
        write_bundle(payload, args.output.resolve())
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as exc:
        print(f"图谱生成失败: {exc}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "output": str(args.output.resolve() / "index.html"),
                "repo_id": payload["repo_id"],
                "snapshot": payload["snapshot"],
                "cases": len(payload["cases"]),
                "modules": len(payload["repoMap"]["modules"]),
                "repo": payload["repo"],
                "skipped_tasks": payload.get("skipped_tasks", []),
                "graph_scope": payload["graph_scope"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
