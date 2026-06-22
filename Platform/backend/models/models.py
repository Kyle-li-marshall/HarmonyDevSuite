from __future__ import annotations
from enum import Enum
from datetime import datetime
from pydantic import BaseModel, Field


class CodingAgentType(str, Enum):
    OPENCODE = "opencode"
    JIUWENSWARM = "jiuwenswarm"
    DEVECO_CODER = "deveco-coder"
    CLAUDE = "claude"


class NodeStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class TaskStatus(str, Enum):
    CREATED = "created"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class PipelineNode(BaseModel):
    id: str
    name: str
    skill: str | None = None
    subagent_type: str | None = None
    description: str = ""
    execution_mode: str | None = None  # "direct" = bypass E2E skill process, trigger via API (e.g. AutoTestAgent)
    is_loop: bool = False
    max_rounds: int = 1
    sub_nodes: list[PipelineNode] = Field(default_factory=list)
    status: NodeStatus = NodeStatus.PENDING
    started_at: datetime | None = None
    ended_at: datetime | None = None
    duration_seconds: float | None = None
    stdout_lines: list[str] = Field(default_factory=list)
    error_message: str | None = None
    current_round: int = 0


class Pipeline(BaseModel):
    nodes: list[PipelineNode] = Field(default_factory=list)
    custom: bool = False
    available_skills: list[str] = Field(default_factory=list)
    available_subagents: list[str] = Field(default_factory=list)


class Scenario(BaseModel):
    id: str
    name: str
    icon: str
    color: str
    description: str
    category: str
    group: str = ""
    supported_agents: list[str] = Field(default_factory=lambda: ["opencode"])
    inputs: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)
    pipeline: Pipeline


class TaskRequest(BaseModel):
    scenario_id: str
    android_project_path: str
    target_project_path: str
    assets_output_path: str | None = None
    max_rounds_review: int = 2
    max_rounds_test: int = 2
    skip_test: bool = False
    coding_agent_type: CodingAgentType = CodingAgentType.OPENCODE
    custom_prompt: str | None = None
    selected_nodes: list[str] | None = None  # Node IDs to run; None = all


class CustomTaskRequest(BaseModel):
    android_project_path: str
    target_project_path: str
    assets_output_path: str | None = None
    nodes: list[PipelineNode]
    coding_agent_type: CodingAgentType = CodingAgentType.OPENCODE
    custom_prompt: str | None = None


class TaskExecution(BaseModel):
    id: str
    scenario_id: str | None = None
    scenario_name: str | None = None
    status: TaskStatus = TaskStatus.CREATED
    pipeline: Pipeline
    android_project_path: str
    target_project_path: str
    assets_output_path: str | None = None
    max_rounds_review: int = 2
    max_rounds_test: int = 2
    skip_test: bool = False
    coding_agent_type: CodingAgentType = CodingAgentType.OPENCODE
    custom_prompt: str | None = None
    created_at: datetime = Field(default_factory=datetime.now)
    started_at: datetime | None = None
    ended_at: datetime | None = None


class StdoutLine(BaseModel):
    task_id: str
    node_id: str
    line: str
    timestamp: datetime = Field(default_factory=datetime.now)
    round_num: int | None = None


class TaskSummary(BaseModel):
    id: str
    scenario_name: str | None = None
    status: TaskStatus
    created_at: datetime
    duration_seconds: float | None = None
    completed_nodes: int = 0
    total_nodes: int = 0


class ProcessInfo(BaseModel):
    """Runtime-only process tracking — not persisted to disk."""
    pid: int
    task_id: str
    agent_type: str        # "e2e" | "skill" | "subagent"
    status: str            # "running" | "terminated" | "killed"
    started_at: datetime = Field(default_factory=datetime.now)