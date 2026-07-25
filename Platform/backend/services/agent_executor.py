"""AgentExecutor: unified agent execution boundary.

Selects an AgentAdapter, calls the agent, and collects a standard
NodeRunResult. This is a minimal stub for step 7 — full implementation
with adapter registry and structured event parsing comes in step 9.

NodeRunResult only expresses execution facts; node status and downstream
start decisions remain with WorkflowEngine.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Mapping, Optional


@dataclass(frozen=True)
class NodeRunResult:
    status: str  # "succeeded" | "failed" | "cancelled" | "timed_out"
    started_at: datetime
    finished_at: datetime
    exit_code: Optional[int]
    output_paths: Mapping[str, str]
    error: Optional[str]


class AgentExecutor:
    """Calls AgentAdapter to execute an agent node.

    Step 7 stub: delegates to the existing AgentRunner for now.
    Step 9 will replace this with a proper adapter registry.
    """

    async def execute(
        self,
        agent_adapter_name: str,
        skill: Optional[str],
        prompt: str,
        inputs: Mapping[str, str],
        output_paths: Mapping[str, str],
        *,
        task_id: str = "",
        node_id: str = "",
        timeout: Optional[float] = None,
    ) -> NodeRunResult:
        raise NotImplementedError(
            "AgentExecutor.execute will be implemented in step 9 with "
            "AgentAdapterRegistry, SkillManager, and SecretResolver integration."
        )
