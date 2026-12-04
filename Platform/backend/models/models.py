from __future__ import annotations
from enum import Enum
from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator


class CodingAgentType(str, Enum):
    OPENCODE = "opencode"
    COPILOT = "copilot"
    DSH = "dsh"
    JIUWENSWARM = "jiuwenswarm"
    DEVECO_CODER = "deveco-coder"
    CLAUDE = "claude"


class NodeStatus(str, Enum):
    PENDING = "pending"
    READY = "ready"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    BLOCKED = "blocked"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"


class TaskStatus(str, Enum):
    CREATED = "created"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"


# ── 空间站四层架构：Root → 项目 → 场景 → 任务 ──────────────────────────

class ProjectType(str, Enum):
    ANDROID = "android"
    HARMONY = "harmony"
    OTHER = "other"


class TaskWorkspace(BaseModel):
    """任务空间站 — 一次任务执行，含产物目录，L4"""
    id: str
    scenario_workspace_id: str
    name: str
    workspace_path: str
    status: TaskStatus = TaskStatus.CREATED
    coding_agent_type: CodingAgentType = CodingAgentType.OPENCODE
    output_path: str
    created_at: datetime = Field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None


class ScenarioWorkspace(BaseModel):
    """场景空间站 — 每种场景一个，创建任务时懒初始化 Agent 配置，L3"""
    id: str
    project_workspace_id: str
    scenario_id: str
    workspace_path: str
    task_workspaces: List[TaskWorkspace] = Field(default_factory=list)


class ProjectWorkspace(BaseModel):
    """项目空间站 — 绑定项目名称和路径，L2"""
    id: str
    root_id: str
    name: str
    project_type: ProjectType
    source_project_path: str
    target_project_path: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)
    scenario_workspaces: List[ScenarioWorkspace] = Field(default_factory=list)


class RootWorkspace(BaseModel):
    """Root 工作目录 — 用户创建的顶层空间站，L1"""
    id: str
    name: str
    root_path: str
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    project_workspaces: List[ProjectWorkspace] = Field(default_factory=list)


class CreateRootRequest(BaseModel):
    """创建 Root 空间站请求"""
    name: str
    root_path: str


class RemediationDecision(BaseModel):
    """Verdict-driven remediation control block attached to a validator node."""

    output: str
    json_pointer: str
    succeeded: List[str] = Field(default_factory=list)
    remediate: List[str] = Field(default_factory=list)
    blocked: List[str] = Field(default_factory=list)
    failed: List[str] = Field(default_factory=list)
    outcomes: Dict[str, List[str]] = Field(default_factory=dict)


class RemediationConfig(BaseModel):
    """Declarative remediation edge declared in workflow YAML.

    `max_rounds` counts the first attempt, so `max_rounds=3` means at most
    three `back_to .. controller` attempts, not first + three retries.
    """

    back_to: str
    label: Optional[str] = None
    max_rounds: int = 1
    decision: RemediationDecision


class RemediationState(BaseModel):
    """Persisted runtime state for a single remediation edge.

    The controller node id (the node carrying `remediation`) is the dict
    key in `TaskExecution.remediation_states`; do not duplicate it here.
    """

    back_to: str
    current_round: int = 1
    max_rounds: int
    status: str = "running"  # running | succeeded | failed | blocked | exhausted
    last_verdict: Optional[str] = None
    feedback_path: Optional[str] = None


class GateRetryState(BaseModel):
    """Persisted state for one node's gate-driven session continuation."""

    current_round: int = Field(default=1, ge=1, le=10)
    max_rounds: int = Field(default=3, ge=1, le=10)
    status: str = "running"  # running | succeeded | exhausted | failed
    last_error: Optional[str] = None
    feedback_path: Optional[str] = None


class PipelineNode(BaseModel):
    id: str
    name: str
    type: Optional[str] = None
    skill: Optional[str] = None
    subagent_type: Optional[str] = None
    description: str = ""
    inputs: Dict[str, Any] = Field(default_factory=dict)
    outputs: Dict[str, Any] = Field(default_factory=dict)
    prompt: str = ""
    agent: Optional[Dict[str, Any]] = None
    command: Optional[str] = None
    gates: Dict[str, Any] = Field(default_factory=dict)
    timeout: Optional[float] = None
    remediation: Optional[Dict[str, Any]] = None
    # Agent conversation identity is a persisted execution fact. It is kept
    # per node because remediation may continue several independent agents.
    session_id: Optional[str] = None
    execution_mode: Optional[str] = None  # "direct" = bypass E2E skill process, trigger via API (e.g. AutoTestAgent)
    depends_on: List[str] = Field(default_factory=list)  # Node IDs this node depends on; empty = serial (backward compatible)
    status: NodeStatus = NodeStatus.PENDING
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    duration_seconds: Optional[float] = None
    stdout_lines: List[str] = Field(default_factory=list)
    error_message: Optional[str] = None


class Pipeline(BaseModel):
    nodes: List[PipelineNode] = Field(default_factory=list)
    inputs: Dict[str, Any] = Field(default_factory=dict)
    custom: bool = False
    available_skills: List[str] = Field(default_factory=list)
    available_subagents: List[str] = Field(default_factory=list)


class Scenario(BaseModel):
    id: str
    name: str
    icon: str
    color: str
    description: str
    hint: Optional[str] = None
    category: str
    group: str = ""
    enabled: bool = True
    listed: bool = True
    availability_reason: Optional[str] = None
    supported_agents: List[str] = Field(default_factory=lambda: ["opencode"])
    inputs: List[str] = Field(default_factory=list)
    outputs: List[str] = Field(default_factory=list)
    pipeline: Pipeline


class ReportLanguageModel(BaseModel):
    report_language: str = "zh"

    @field_validator("report_language", mode="before")
    @classmethod
    def normalize_report_language(cls, value):
        normalized = str(value or "zh").strip().lower()
        return "en" if normalized.startswith("en") else "zh"


class TaskRequest(ReportLanguageModel):
    scenario_id: str
    android_project_path: str = ""
    target_project_path: str = ""
    assets_output_path: Optional[str] = None
    report_output_path: Optional[str] = None
    single_test_case: Optional[str] = None
    batch_test_cases: Optional[str] = None
    device_sn: Optional[str] = None
    # Multi-device collaborative execution (same app, device-per-role).
    # More than one entry routes test execution through batch.py --devices.
    device_sns: Optional[List[str]] = None
    max_rounds_review: int = 2
    max_rounds_test: int = 2
    skip_test: bool = False
    # The caller must make the execution adapter explicit. A default here can
    # silently run OpenCode after the UI selected a different adapter.
    coding_agent_type: CodingAgentType
    custom_prompt: Optional[str] = None
    selected_nodes: Optional[List[str]] = None  # Node IDs to run; None = all
    project_id: Optional[str] = None  # 工程管理项目ID，用于查找绑定的空间站路径
    workflow_inputs: Dict[str, Any] = Field(default_factory=dict)


class TaskExecution(ReportLanguageModel):
    id: str
    scenario_id: Optional[str] = None
    scenario_name: Optional[str] = None
    status: TaskStatus = TaskStatus.CREATED
    pipeline: Pipeline
    android_project_path: str = ""
    target_project_path: str = ""
    assets_output_path: Optional[str] = None
    report_output_path: Optional[str] = None
    single_test_case: Optional[str] = None
    batch_test_cases: Optional[str] = None
    device_sn: Optional[str] = None
    device_sns: Optional[List[str]] = None
    max_rounds_review: int = 2
    max_rounds_test: int = 2
    skip_test: bool = False
    coding_agent_type: CodingAgentType = CodingAgentType.OPENCODE
    custom_prompt: Optional[str] = None
    workflow_inputs: Dict[str, Any] = Field(default_factory=dict)
    selected_node_ids: Optional[List[str]] = None
    created_at: datetime = Field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    # Schema versioning for forward-compatible task.json reads. Legacy JSON
    # written before step 5 has neither field; pydantic defaults cover that.
    schema_version: int = 4
    revision: int = 0
    # Persisted runtime state for remediation edges keyed by controller node id
    # (the node carrying the `remediation` block). Old tasks have none; the
    # empty dict default keeps them loadable.
    remediation_states: Dict[str, RemediationState] = Field(default_factory=dict)
    # Gate auto-fix state is keyed by node id and persists only execution facts.
    gate_retry_states: Dict[str, GateRetryState] = Field(default_factory=dict)

    @field_validator("schema_version", mode="before")
    @classmethod
    def _validate_schema_version(cls, v):
        val = int(v) if v is not None else 1
        if val < 1:
            raise ValueError(f"schema_version must be >= 1, got {val}")
        return val

    @field_validator("revision", mode="before")
    @classmethod
    def _validate_revision(cls, v):
        val = int(v) if v is not None else 0
        if val < 0:
            raise ValueError(f"revision must be >= 0, got {val}")
        return val


class StdoutLine(BaseModel):
    task_id: str
    node_id: str
    line: str
    timestamp: datetime = Field(default_factory=datetime.now)
    round_num: Optional[int] = None


class TaskSummary(BaseModel):
    id: str
    scenario_id: Optional[str] = None
    scenario_name: Optional[str] = None
    status: TaskStatus
    created_at: datetime
    duration_seconds: Optional[float] = None
    completed_nodes: int = 0
    total_nodes: int = 0
    execution_outcome: Optional[str] = None  # "passed" | "failed" | None


class ProcessInfo(BaseModel):
    """Runtime-only process tracking — not persisted to disk."""
    pid: int
    task_id: str
    agent_type: str        # "e2e" | "skill" | "subagent"
    status: str            # "running" | "terminated" | "killed"
    started_at: datetime = Field(default_factory=datetime.now)
