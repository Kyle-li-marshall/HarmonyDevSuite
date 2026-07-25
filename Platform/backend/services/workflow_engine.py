"""WorkflowEngine: schedules agent/command nodes and manages state transitions.

Step 9C: minimal implementation. Full gate evaluation, prompt rendering,
and structured event parsing come in step 9D/9E (future iterations).

Node states (per plan §5.2):
  pending → ready → running → succeeded/failed
  blocked (input preconditions failed)
  skipped (upstream failed, independent branches continue)
  cancelled
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional


class WorkflowNodeStatus(str, Enum):
    PENDING = "pending"
    READY = "ready"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    BLOCKED = "blocked"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


class WorkflowEngine:
    """Schedules two node types (agent, command) and manages state transitions.

    Step 9C stub: validates and prepares nodes for execution. Full
    execution delegation to AgentExecutor/CommandRunner comes in step 9F.
    """

    def prepare_nodes(
        self,
        nodes: List[dict],
        selected_node_ids: Optional[List[str]] = None,
    ) -> Dict[str, WorkflowNodeStatus]:
        """Initialize node statuses. If selected_node_ids is provided,
        only those nodes and their dependency closure are set to READY;
        others remain PENDING. Unselected upstream of selected downstream
        are SKIPPED if their outputs are not needed.
        """
        statuses: Dict[str, WorkflowNodeStatus] = {}
        node_map = {n["id"]: n for n in nodes if "id" in n}

        if selected_node_ids:
            selected_set = set(selected_node_ids)
            # Expand to include all dependencies of selected nodes
            closure = set()
            def expand(nid: str):
                if nid in closure:
                    return
                closure.add(nid)
                node = node_map.get(nid, {})
                for dep in node.get("depends_on") or []:
                    expand(dep)
            for sid in selected_set:
                expand(sid)
            for nid in node_map:
                if nid in closure:
                    statuses[nid] = WorkflowNodeStatus.READY
                else:
                    statuses[nid] = WorkflowNodeStatus.SKIPPED
        else:
            for nid in node_map:
                deps = node_map[nid].get("depends_on") or []
                if not deps:
                    statuses[nid] = WorkflowNodeStatus.READY
                else:
                    statuses[nid] = WorkflowNodeStatus.PENDING

        return statuses

    def check_preconditions(
        self,
        node_id: str,
        nodes: List[dict],
        statuses: Dict[str, WorkflowNodeStatus],
    ) -> bool:
        """Check if all upstream nodes of a node have succeeded."""
        node = next((n for n in nodes if n.get("id") == node_id), None)
        if not node:
            return False
        for dep in node.get("depends_on") or []:
            if statuses.get(dep) != WorkflowNodeStatus.SUCCEEDED:
                return False
        return True
