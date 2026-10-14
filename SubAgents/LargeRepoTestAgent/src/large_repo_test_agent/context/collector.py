from __future__ import annotations

import math

from ..retrieval.engine import Repository
from ..telemetry import measured, span
from ..util import AgentError, digest, json_text
from .navigation import compact_node, pack_graph
from .planning import plan_queries
from .windows import read_window


def estimated_tokens(value) -> int:
    return math.ceil(len(json_text(value).encode()) / 3)


@measured("context.collect")
def collect(
    repo: Repository,
    case: dict,
    token_budget: int,
    request: dict | None = None,
    previous: dict | None = None,
    known_evidence: dict | None = None,
    trace: dict | None = None,
) -> dict:
    request = request or {}
    known_evidence = known_evidence or {}
    explicit = list(request.get("reads", []))
    queries = request.get("queries", [])
    if not queries and not explicit:
        if request.get("query", "").strip():
            queries = [{"purpose": "behavior", "query": request["query"]}]
        elif not request:
            # Each test point gets a retrieval slot instead of one large OR expression.
            queries = plan_queries(case)
    queries = queries[:4]
    rejected = set(request.get("rejected_candidates", []))
    routes, hits, attempts = [], [], []
    associations = {}
    for query in queries:
        route = repo.route(query["query"], purpose=query["purpose"])
        routes.append(route)
        modules = [item["name"] for item in route["modules"]]
        local = repo.search(
            query["query"], limit=4, modules=modules or None, purpose=query["purpose"]
        )
        global_hits = repo.search(query["query"], limit=2, purpose=query["purpose"])
        for hit in [*local["hits"], *global_hits["hits"]]:
            associations.setdefault(hit["entity"]["uid"], set()).update(
                query.get("requirement_ids") or request.get("gap_ids", [])
            )
        attempts.append(
            {
                "query": query["query"],
                "purpose": query["purpose"],
                "local_uids": [h["entity"]["uid"] for h in local["hits"]],
                "global_uids": [h["entity"]["uid"] for h in global_hits["hits"]],
                "routing": route,
                "local": local,
                "global": global_hits,
            }
        )
        hits.append([*local["hits"][:2], *global_hits["hits"], *local["hits"][2:]])
    selected, seen = [], set()
    for rank in range(max((len(items) for items in hits), default=0)):
        for items in hits:
            if rank >= len(items):
                continue
            hit = items[rank]
            uid = hit["entity"]["uid"]
            if uid not in seen and uid not in rejected and len(selected) < 8:
                selected.append(hit)
                seen.add(uid)
    seeds = list(
        dict.fromkeys(
            request.get("seeds")
            or [spec["uid"] for spec in explicit]
            or [hit["entity"]["uid"] for hit in selected[:4]]
        )
    )[:8]
    seeds = [seed for seed in seeds if seed not in rejected]
    graph_options = request.get("graph", {})
    graph_requested = not explicit or bool(graph_options) or bool(request.get("seeds"))
    focus = " ".join(
        [
            case["title"],
            *[q["query"] for q in queries],
            *[p["description"] for p in case["test_points"]],
        ]
    )
    raw_graph = (
        repo.traverse(
            seeds,
            depth=graph_options.get("depth", repo.config.context_graph_depth),
            max_nodes=graph_options.get("max_nodes", repo.config.context_graph_nodes),
            fanout=graph_options.get("fanout", repo.config.context_graph_fanout),
            max_edges=graph_options.get("max_edges", repo.config.context_graph_edges),
            kinds=graph_options.get("kinds"),
            direction=graph_options.get("direction", "both"),
            query=focus,
        )
        if seeds and graph_requested
        else {
            "snapshot": repo.snapshot,
            "nodes": [repo.entity(uid) for uid in seeds],
            "edges": [],
            "frontier": [],
            "truncated": False,
        }
    )
    with span(repo.config, "context.graph_pack"):
        graph = pack_graph(
            raw_graph,
            seeds,
            min(repo.config.context_graph_tokens, token_budget // 3),
            repo.config.context_frontier_limit,
        )
    if trace is not None:
        trace.update(graph=raw_graph, retrieval=attempts)
    packet = {
        "schema": "lrta.context/v2",
        "snapshot": repo.snapshot,
        "case": {
            **{key: value for key, value in case.items() if key not in ("source", "ordinal")},
            "expected_results": case.get("source", {}).get("expected_results", []),
        },
        "coverage": repo.manifest["coverage"],
        "queries": queries,
        "routing": {
            "modules": list(
                {item["name"]: item for route in routes for item in route["modules"]}.values()
            ),
            "hard_boundary": False,
        },
        "search": {
            "scopes": [
                {
                    "query": attempt["query"],
                    **{
                        scope: {
                            key: attempt[scope].get(key)
                            for key in (
                                "backend",
                                "search_scope_complete",
                                "unsearched_matching_shards",
                                "fallback_used",
                                "backend_failure",
                            )
                        }
                        for scope in ("local", "global")
                    },
                }
                for attempt in attempts
            ],
            "hits": [
                {
                    **{k: h[k] for k in ("match_line", "score", "channels")},
                    "entity": compact_node(h["entity"]),
                }
                for h in selected
            ],
            "global_rescue_applied": bool(queries),
            "truncated": len(selected) == 8,
        },
        "graph": graph,
        "reads": [],
        "reused_evidence": [],
        "deferred_reads": [],
        "continuations": [],
        "rejected_candidates": sorted(rejected),
        "previous_context": previous,
        "gap_ids": request.get("gap_ids", []),
        "warnings": [
            "Graph paths are candidates, not source or runtime proof.",
            "No retrieval result does not prove feature absence.",
        ],
        "budget": {
            "limit": token_budget,
            "estimator": "UTF-8 JSON bytes / 3; not model tokenizer",
            "scope": "generated packet only; excludes host/system/skill instructions",
        },
    }
    if graph["path_status"] == "budget_insufficient":
        packet["warnings"].append("No graph path fits its budget; use bounded graph exploration.")
    while estimated_tokens(packet) > token_budget * 0.6 and packet["search"]["hits"]:
        packet["search"]["hits"].pop()
        packet["search"]["truncated"] = True
    requested = [(spec, True) for spec in explicit]
    if not explicit:
        requested.extend(
            (
                {
                    "uid": hit["entity"]["uid"],
                    "start_line": hit["match_line"],
                    "start_column": hit.get("match_column", 0),
                    "max_lines": repo.config.context_read_lines,
                    "requirement_ids": sorted(associations.get(hit["entity"]["uid"], [])),
                },
                False,
            )
            for hit in selected
            if hit["entity"]["path"]
        )
        requested.extend(
            ({"uid": node["uid"], "max_lines": repo.config.context_read_lines}, False)
            for node in graph["nodes"]
            if node["path"]
        )
    seen_positions = set()
    delivered_ids = set()
    evidence_requirements = {}
    for spec, _ in requested:
        associations.setdefault(spec["uid"], set()).update(spec.get("requirement_ids", []))
    for spec, required in requested:
        if spec["uid"] in rejected:
            continue
        entity = repo.entity(spec["uid"])
        if not entity["path"]:
            continue
        start = spec.get("start_line", entity["start_line"])
        column = spec.get("start_column", 0)
        end = min(entity["end_line"], start + spec.get("max_lines", 60) - 1)
        position = (entity["path"], start, column)
        if position in seen_positions:
            continue
        seen_positions.add(position)
        reusable = next(
            (
                read
                for read in known_evidence.values()
                if not required
                and read["uid"] == spec["uid"]
                and (read["next"] is None or read["next"]["start_line"] > end)
                and read["start_line"] <= start
                and read["end_line"] >= end
                and read["start_column"] == column == 0
            ),
            None,
        )
        if reusable:
            summary = {
                k: reusable[k] for k in ("evidence_id", "uid", "path", "start_line", "end_line")
            }
            if estimated_tokens(packet) + estimated_tokens(summary) < token_budget - 200:
                packet["reused_evidence"].append(summary)
                evidence_requirements[reusable["evidence_id"]] = sorted(
                    associations.get(spec["uid"], [])
                )
            continue
        remaining = token_budget - estimated_tokens(packet) - 500
        if remaining < 400 or len(packet["reads"]) >= repo.config.context_max_reads:
            packet["deferred_reads"].append(spec)
            continue
        read = read_window(
            repo,
            spec["uid"],
            **{
                k: v
                for k, v in spec.items()
                if k in ("start_line", "start_column", "max_lines", "mode")
            },
            max_chars=min(16000, max(64, int(remaining * 1.5))),
        )
        if read["evidence_id"] in delivered_ids:
            continue
        packet["reads"].append(read)
        if estimated_tokens(packet) > token_budget - 250:
            packet["reads"].pop()
            packet["deferred_reads"].append(spec)
        elif read["next"]:
            packet["continuations"].append(
                {
                    "uid": read["uid"],
                    **read["next"],
                    "mode": "lines",
                    "evidence_id": read["evidence_id"],
                }
            )
        if read in packet["reads"]:
            delivered_ids.add(read["evidence_id"])
            evidence_requirements[read["evidence_id"]] = sorted(associations.get(spec["uid"], []))
    if trace is not None:
        trace["deferred_reads"] = list(packet["deferred_reads"])
        trace["evidence_requirements"] = evidence_requirements
    packet["deferred_reads"] = packet["deferred_reads"][:20]
    while estimated_tokens(packet) > token_budget - 120 and packet["deferred_reads"]:
        packet["deferred_reads"].pop()
        packet["warnings"] = list(
            dict.fromkeys(
                [*packet["warnings"], "Deferred reads truncated; consult the context request."]
            )
        )
    packet["context_id"] = digest(packet)[:24]
    packet["budget"]["estimated_tokens"] = estimated_tokens(packet)
    for _ in range(4):
        packet["budget"]["estimated_tokens"] = estimated_tokens(packet)
    if estimated_tokens(packet) > token_budget:
        raise AgentError("context_budget", "Case and navigation metadata exceed the context budget")
    return packet
