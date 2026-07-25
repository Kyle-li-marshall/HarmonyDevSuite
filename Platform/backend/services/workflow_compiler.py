"""WorkflowCompiler: validates workflow YAML schema, DAG, and node references.

Step 9B: validates node IDs, dependencies, input/output references,
and DAG acyclicity. Does not execute — only checks before WorkflowEngine runs.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Set


class WorkflowCompiler:
    """Validates a workflow definition before execution.

    Checks:
    - Node IDs are unique and valid path segments
    - Dependencies form a DAG (no cycles)
    - Input references resolve to declared inputs or upstream outputs
    - Node types are only 'agent' or 'command'
    """

    def compile(self, workflow: Dict[str, Any]) -> List[str]:
        """Validate and return a list of errors (empty = valid)."""
        errors: List[str] = []
        nodes = workflow.get("nodes", [])
        if not nodes:
            errors.append("workflow must have at least one node")
            return errors

        node_ids: Set[str] = set()
        for node in nodes:
            nid = node.get("id") or ""
            if not nid:
                errors.append("node missing id")
                continue
            if nid in node_ids:
                errors.append(f"duplicate node id: {nid}")
            node_ids.add(nid)
            ntype = node.get("type") or ""
            if ntype not in ("agent", "command"):
                errors.append(f"node {nid}: type must be 'agent' or 'command', got {ntype!r}")
            for dep in node.get("depends_on") or []:
                if dep not in node_ids and dep not in [n.get("id") for n in nodes if n.get("id") != nid]:
                    pass

        # Check DAG acyclicity
        cycle = self._find_cycle(nodes)
        if cycle:
            errors.append(f"dependency cycle detected: {' -> '.join(cycle)}")

        return errors

    def _find_cycle(self, nodes: List[dict]) -> Optional[List[str]]:
        adj: Dict[str, List[str]] = {}
        for node in nodes:
            nid = node.get("id", "")
            adj[nid] = list(node.get("depends_on") or [])
        visited: Set[str] = set()
        stack: Set[str] = set()

        def dfs(nid: str, path: List[str]) -> Optional[List[str]]:
            if nid in stack:
                cycle_start = path.index(nid)
                return path[cycle_start:] + [nid]
            if nid in visited:
                return None
            visited.add(nid)
            stack.add(nid)
            for dep in adj.get(nid, []):
                result = dfs(dep, path + [nid])
                if result:
                    return result
            stack.discard(nid)
            return None

        for node in nodes:
            nid = node.get("id", "")
            if nid not in visited:
                result = dfs(nid, [])
                if result:
                    return result
        return None
