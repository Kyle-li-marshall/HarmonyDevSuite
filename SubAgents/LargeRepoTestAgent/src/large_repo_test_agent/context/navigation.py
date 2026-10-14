from __future__ import annotations

import math
from collections import Counter, defaultdict, deque

from ..util import json_text


def size(value) -> int:
    return math.ceil(len(json_text(value).encode()) / 3)


def compact_node(node: dict) -> dict:
    return {
        key: node[key]
        for key in (
            "uid",
            "kind",
            "name",
            "path",
            "start_line",
            "end_line",
            "qualified_name",
            "module",
        )
        if key in node
    }


def pack_graph(graph: dict, seeds: list[str], budget: int, frontier_limit: int) -> dict:
    nodes = {node["uid"]: compact_node(node) for node in graph["nodes"]}
    edges = {
        edge["id"]: {
            key: edge[key] for key in ("id", "src", "dst", "kind", "path", "line", "confidence")
        }
        for edge in graph["edges"]
    }
    adjacent = defaultdict(list)
    for edge in edges.values():
        if graph.get("direction", "both") != "in":
            adjacent[edge["src"]].append((edge["dst"], edge["id"]))
        if graph.get("direction", "both") != "out":
            adjacent[edge["dst"]].append((edge["src"], edge["id"]))
    frontier = Counter(
        (item["uid"], item["reason"], item.get("next_uid")) for item in graph["frontier"]
    )
    depth = graph.get("depth", 2)
    packed = {
        "snapshot": graph.get("snapshot"),
        "nodes": [],
        "edges": [],
        "paths": [],
        "frontier": [
            {
                "uid": uid,
                "reason": reason,
                "count": count,
                **({"next_uid": next_uid} if next_uid else {}),
            }
            for (uid, reason, next_uid), count in list(frontier.items())[:frontier_limit]
        ],
        "frontier_omitted": max(0, len(frontier) - frontier_limit),
        "truncated": graph["truncated"],
        "omitted_edges": len(edges),
        "depth": depth,
        "graph_precision": "syntactic_candidates_require_source_confirmation",
        "continuation": "Full collected graph: run inspect --section edges; expand with graph SEED",
    }
    while packed["frontier"] and size(packed) > budget // 4:
        packed["frontier"].pop()
        packed["frontier_omitted"] += 1
    candidates = []
    for seed in seeds:
        pending = deque([([seed], [])])
        paths = []
        while pending and len(paths) < max(32, min(500, len(nodes) * 4)):
            node_ids, edge_ids = pending.popleft()
            if edge_ids:
                paths.append((node_ids, edge_ids))
            if len(edge_ids) >= depth:
                continue
            for other, edge_id in adjacent[node_ids[-1]]:
                if other not in node_ids:
                    pending.append(([*node_ids, other], [*edge_ids, edge_id]))
        paths.sort(key=lambda item: -len(item[1]))
        candidates.append(paths)
    kept_nodes, kept_edges = {}, {}
    # Retain or reject an entire connected path, round-robin across query seeds.
    for index in range(max((len(paths) for paths in candidates), default=0)):
        for paths in candidates:
            if index >= len(paths):
                continue
            node_ids, edge_ids = paths[index]
            if set(edge_ids) <= kept_edges.keys():
                continue
            proposed_nodes = {**kept_nodes, **{uid: nodes[uid] for uid in node_ids}}
            proposed_edges = {**kept_edges, **{uid: edges[uid] for uid in edge_ids}}
            path = {"nodes": node_ids, "edges": edge_ids, "candidate": True}
            proposed = {
                **packed,
                "nodes": list(proposed_nodes.values()),
                "edges": list(proposed_edges.values()),
                "paths": [*packed["paths"], path],
            }
            if size(proposed) <= budget - 40:
                packed = proposed
                kept_nodes, kept_edges = proposed_nodes, proposed_edges
    for seed in seeds:
        if seed not in kept_nodes and seed in nodes:
            proposed = {**packed, "nodes": [*packed["nodes"], nodes[seed]]}
            if size(proposed) <= budget - 40:
                packed = proposed
                kept_nodes[seed] = nodes[seed]
    packed["omitted_edges"] = len(edges) - len(kept_edges)
    packed["truncated"] |= bool(packed["omitted_edges"] or packed["frontier_omitted"])
    packed["path_status"] = (
        "retained" if kept_edges else ("budget_insufficient" if edges else "no_candidate_edges")
    )
    return packed
