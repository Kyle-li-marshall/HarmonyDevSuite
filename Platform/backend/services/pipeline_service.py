"""Task lifecycle facade for repository-owned declarative workflows.

The historical scenario executor has been removed.  This service coordinates
only static ``agent``/``command`` workflows and delegates execution to
WorkflowEngine, persistence to FileTaskRepository, and runtime handles to
TaskSupervisor/TaskRuntimeRegistry.
"""
from __future__ import annotations

import asyncio
import json
import logging
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional

from models.models import (
    GateRetryState,
    NodeStatus,
    Pipeline,
    PipelineNode,
    ProcessInfo,
    RemediationState,
    TaskExecution,
    TaskRequest,
    TaskStatus,
    TaskSummary,
)
from services.file_task_repository import (
    CorruptCanonicalError as CorruptCanonicalError,
)
from services.file_task_repository import FileTaskRepository
from services.file_task_repository import StaleSnapshotError as StaleSnapshotError
from services.task_runtime_registry import TaskRuntimeRegistry
from services.workflow_compiler import WorkflowCompiler
from services.workflow_engine import WorkflowEngine, WorkflowNodeStatus
from services.environment_config_service import get_platform_config
from utils.task_supervisor import CANCELLED, KILLED, TaskSupervisor

logger = logging.getLogger(__name__)
RuntimeCapabilityChecker = Callable[[str], tuple[bool, str]]


class PipelineService:
    """Compatibility-named facade for static workflow task lifecycle."""

    LEGACY_EXECUTION_ERROR = (
        "Legacy non-declarative tasks are read-only and can no longer be "
        "started or resumed; create a new task from a static scenario YAML."
    )

    def __init__(
        self,
        data_dir: Path,
        task_supervisor: Optional[TaskSupervisor] = None,
        task_repository: Optional[FileTaskRepository] = None,
        runtime_registry: Optional[TaskRuntimeRegistry] = None,
        workflow_compiler: Optional[WorkflowCompiler] = None,
        workflow_engine: Optional[WorkflowEngine] = None,
        runtime_capability_checker: Optional[RuntimeCapabilityChecker] = None,
        **_removed_legacy_dependencies,
    ) -> None:
        self._data_dir = Path(data_dir)
        self._data_dir.mkdir(parents=True, exist_ok=True)
        if runtime_registry is None and task_supervisor is not None:
            runtime_registry = task_supervisor.runtime_registry
        self._runtime_registry = runtime_registry or TaskRuntimeRegistry()
        self._task_supervisor = task_supervisor or TaskSupervisor(
            self._runtime_registry
        )
        if self._task_supervisor.runtime_registry is not self._runtime_registry:
            raise ValueError(
                "TaskSupervisor and PipelineService must share one RuntimeRegistry"
            )
        self._task_repository = task_repository or FileTaskRepository(
            self._data_dir
        )
        self._workflow_compiler = workflow_compiler or WorkflowCompiler()
        self._workflow_engine = workflow_engine
        self._task_supervisor.set_process_removed_callback(
            self._on_process_removed
        )
        self._runtime_capability_checker = runtime_capability_checker

    async def _on_process_removed(
        self,
        task_id: str,
        pid: int,
        outcome: str,
        owner: str,
        started_at: datetime,
    ) -> None:
        """Broadcast ``process_update`` when a subprocess leaves the registry.

        Without this, the frontend process list retains stale entries after
        a parallel sibling finishes early, because only the manual kill path
        previously broadcast ``process_update``.
        """
        status = "killed" if outcome in (KILLED, CANCELLED) else "terminated"
        await self._broadcast_process_update(
            task_id,
            ProcessInfo(
                pid=pid,
                task_id=task_id,
                agent_type=owner,
                status=status,
                started_at=started_at,
            ),
        )

    @property
    def task_repository(self) -> FileTaskRepository:
        return self._task_repository

    @property
    def runtime_registry(self) -> TaskRuntimeRegistry:
        return self._runtime_registry

    @property
    def task_supervisor(self) -> TaskSupervisor:
        return self._task_supervisor

    @property
    def _tasks(self) -> Dict[str, TaskExecution]:
        """Compatibility view; FileTaskRepository remains the owner."""
        return self._task_repository.tasks

    @property
    def _running_processes(self) -> Dict[str, ProcessInfo]:
        return self._runtime_registry.processes

    @property
    def _stdout_buffers(self) -> Dict[str, Dict[str, List[str]]]:
        return self._runtime_registry.stdout_buffers

    @property
    def _ws_subscribers(self) -> Dict[str, list]:
        return self._runtime_registry.ws_subscribers

    @property
    def _sse_queues(self) -> Dict[str, Dict[str, asyncio.Queue]]:
        return self._runtime_registry.sse_queues

    @property
    def _task_write_locks(self):
        return self._task_repository.write_locks

    def save_task(self, task: TaskExecution) -> None:
        self._persist_task(task)

    @staticmethod
    def _is_declarative_task(task: TaskExecution) -> bool:
        return bool(task.pipeline.nodes) and all(
            node.type in {"agent", "command"}
            for node in task.pipeline.nodes
        )

    @classmethod
    def _require_declarative_task(cls, task: TaskExecution) -> None:
        if not cls._is_declarative_task(task):
            raise ValueError(cls.LEGACY_EXECUTION_ERROR)

    def _cleanup_failed_task(self, task_id: str) -> None:
        self._task_repository.forget(task_id, delete_files=True)
        self._runtime_registry.cleanup_task(task_id)

    def create_task(
        self,
        request: TaskRequest,
        scenario_service,
    ) -> TaskExecution:
        scenario = scenario_service.get_scenario(request.scenario_id)
        if not scenario:
            raise ValueError(f"Scenario {request.scenario_id} not found")
        if not scenario.enabled:
            raise ValueError(
                f"Scenario {request.scenario_id} is unavailable: "
                f"{scenario.availability_reason or 'disabled by catalog'}"
            )
        if request.selected_nodes is not None and not request.selected_nodes:
            raise ValueError("selected node set cannot be empty")

        workflow = scenario.pipeline.model_dump(mode="python")
        if not workflow.get("nodes") or not all(
            node.get("type") in {"agent", "command"}
            for node in workflow.get("nodes", [])
        ):
            raise ValueError(self.LEGACY_EXECUTION_ERROR)
        self._validate_runtime_requirements(
            workflow.get("inputs") or {},
            request.workflow_inputs,
        )

        selected_set = None
        if request.selected_nodes is not None:
            selected_set = self._workflow_compiler.dependency_closure(
                workflow,
                request.selected_nodes,
            )
        nodes = [
            node.model_copy(deep=True)
            for node in scenario.pipeline.nodes
            if selected_set is None or node.id in selected_set
        ]
        task_id = f"task-{uuid.uuid4().hex[:8]}"
        task = TaskExecution(
            id=task_id,
            scenario_id=request.scenario_id,
            scenario_name=scenario.name,
            pipeline=Pipeline(
                nodes=nodes,
                inputs=dict(scenario.pipeline.inputs),
                custom=False,
                available_skills=scenario.pipeline.available_skills,
                available_subagents=scenario.pipeline.available_subagents,
            ),
            android_project_path=request.android_project_path,
            target_project_path=request.target_project_path,
            assets_output_path=str(self._task_dir(task_id) / "workspace"),
            report_output_path=request.report_output_path,
            single_test_case=request.single_test_case,
            batch_test_cases=request.batch_test_cases,
            device_sn=request.device_sn,
            device_sns=list(request.device_sns) if request.device_sns else None,
            max_rounds_review=request.max_rounds_review,
            max_rounds_test=request.max_rounds_test,
            skip_test=request.skip_test,
            coding_agent_type=request.coding_agent_type,
            custom_prompt=request.custom_prompt,
            report_language=request.report_language,
            workflow_inputs=dict(request.workflow_inputs),
            selected_node_ids=(
                list(request.selected_nodes)
                if request.selected_nodes is not None
                else None
            ),
        )
        self._apply_cangjie_dynamic_dependencies(task)
        self._validate_cangjie_spec_for_logic_coding(task)
        self._disable_cangjie_codegraph_for_non_consumer_nodes(task)
        self._validate_task_paths(task)
        try:
            self._task_repository.ensure_task_dir(task)
            self._workflow_compiler.compile_or_raise(
                self._declarative_workflow_definition(task),
                selected_node_ids=task.selected_node_ids,
                workflow_inputs=self._workflow_inputs_for_task(task),
            )
            self._persist_task(task)
        except BaseException:
            self._cleanup_failed_task(task_id)
            raise

        buffers = self._runtime_registry.get_stdout_buffer(task_id)
        queues = self._runtime_registry.get_sse_queues(task_id)
        for node in task.pipeline.nodes:
            buffers[node.id] = []
            queues[node.id] = asyncio.Queue()
        return task

    def _validate_runtime_requirements(
        self,
        input_specs: Mapping[str, Any],
        supplied_inputs: Mapping[str, Any],
    ) -> None:
        for input_name, spec in input_specs.items():
            ui = spec.get("ui") if isinstance(spec, Mapping) else None
            requirement = (
                ui.get("runtime_requirement")
                if isinstance(ui, Mapping)
                else None
            )
            if not isinstance(requirement, Mapping):
                continue
            actual_value = supplied_inputs.get(
                input_name,
                spec.get("default"),
            )
            if actual_value != requirement.get("when"):
                continue
            capability = str(requirement.get("capability") or "").strip()
            if not capability:
                raise ValueError(
                    f"runtime requirement for input {input_name} has no capability"
                )
            if self._runtime_capability_checker is None:
                raise ValueError(
                    f"Platform runtime capability is not configured: {capability}"
                )
            ready, detail = self._runtime_capability_checker(capability)
            if not ready:
                raise ValueError(
                    detail
                    or f"Platform runtime capability is not ready: {capability}"
                )

    @staticmethod
    def _declarative_workflow_definition(task: TaskExecution) -> dict:
        allowed = {
            "id",
            "name",
            "type",
            "description",
            "depends_on",
            "inputs",
            "outputs",
            "prompt",
            "agent",
            "command",
            "gates",
            "timeout",
            "remediation",
        }
        return {
            "inputs": dict(task.pipeline.inputs),
            "nodes": [
                {
                    key: value
                    for key, value in node.model_dump(
                        mode="python",
                        exclude_none=True,
                    ).items()
                    if key in allowed
                }
                for node in task.pipeline.nodes
            ],
        }

    def _workflow_inputs_for_task(self, task: TaskExecution) -> dict:
        merged = {
            **task.workflow_inputs,
            "android_project_path": task.android_project_path,
            "target_project_path": task.target_project_path,
            "agent_adapter": task.coding_agent_type.value,
            "custom_prompt": task.custom_prompt or "",
            "device_sn": task.device_sn or "",
            "python_executable": sys.executable,
            "platform_root": str(Path(__file__).resolve().parents[3]),
            "task_dir": str(self._task_repository.task_dir(task.id)),
        }
        # 注入工程架构地图 JSON spec 路径（如果已生成），供后续场景消费
        if task.android_project_path:
            arch_map_spec = Path(task.android_project_path) / "doc" / "arch" / "arch_map_spec.json"
            if arch_map_spec.exists():
                merged["arch_map_path"] = str(arch_map_spec)
        # Auto-inject defaults for declared inputs the caller did not supply
        # (e.g. per-node skill overrides with a default in the YAML).
        for name, spec in (task.pipeline.inputs or {}).items():
            if name not in merged and isinstance(spec, dict) and "default" in spec:
                merged[name] = spec["default"]
        self._inject_cangjie_upstream_outputs(task, merged)
        return merged

    # --- Cangjie dynamic dependency + upstream-output injection ---
    # Path2 design (review PASS, experiment-verified): logic-dev declares
    # depends_on:[] in YAML so the closure does not force-pull ui-migrate on
    # "downstream-only" runs (segmented mode, user fills ui_migrate_result_path
    # with the prior run's artifact). When the user also selects ui-migrate in
    # the same task (full-chain mode), we rewrite logic-dev.depends_on to
    # [ui-migrate] so the engine waits for ui-migrate to SUCCEEDED before
    # resolving logic-dev inputs — otherwise they run concurrently and the
    # backend-injected ui-migrate output path does not exist yet (silent FAIL).
    # Guarded by scenario_id so KMP/ArkTS scenarios are untouched (zero blast
    # radius, verified).
    _CANGJIE_SCENARIO_ID = "full-migration-android-to-cangjie"

    def _apply_cangjie_dynamic_dependencies(self, task: TaskExecution) -> None:
        if task.scenario_id != self._CANGJIE_SCENARIO_ID:
            return
        selected = set(task.selected_node_ids or [])
        target_deps = ["ui-migrate"] if "ui-migrate" in selected else []
        for node in task.pipeline.nodes:
            if node.id == "logic-dev":
                node.depends_on = list(target_deps)

    def _disable_cangjie_codegraph_for_non_consumer_nodes(
        self, task: TaskExecution
    ) -> None:
        # Root-cause fix for issue #13 ("database is locked"): the global
        # ~/.config/opencode/opencode.jsonc registers the codegraph MCP server
        # with enabled:true, so EVERY opencode process — including nodes that
        # never touch codegraph — boots a codegraph MCP server that opens the
        # same SQLite db. When nodes run in parallel (ui-migrate + spec-generate
        # both depend_on:[]) the servers contend for the db write lock and the
        # non-consumer node is killed with "database is locked" exit 1.
        #
        # This injects a project-level override into each non-consumer node's
        # agent.mcp so _materialize_mcp_config writes
        # {"mcp":{"codegraph":{"type":"local","command":[...],"enabled":false}}}
        # into the node's working_dir/.opencode/opencode.json, which opencode
        # deep-merges over the global config (verified by experiment: a
        # project-level {"enabled":false} disables the server while preserving
        # the global command). Consumer nodes (spec-generate / convert-pipeline)
        # are left untouched so the global enabled:true still loads codegraph.
        #
        # Guarded by scenario_id so KMP/ArkTS scenarios are untouched. The
        # allowlist CANGJIE_CODEGRAPH_SKILLS lives in agent_adapters.
        if task.scenario_id != self._CANGJIE_SCENARIO_ID:
            return
        # Local import to avoid a circular import at module load
        # (agent_adapters imports nothing from services; pipeline_service is
        # imported widely). The constant is module-level in agent_adapters.
        from services.agent_adapters import CANGJIE_CODEGRAPH_SKILLS
        disable_entry = {
            "name": "codegraph",
            "command": ["codegraph", "serve", "--mcp"],
            "enabled": False,
        }
        for node in task.pipeline.nodes:
            if node.type != "agent" or not node.agent:
                continue
            skill_ref = str(node.agent.get("skill") or "")
            # The cangjie yaml declares each node's skill as a
            # ${workflow.inputs.<name>_skill} reference whose default lives in
            # pipeline.inputs.<name>_skill.default. Resolve the reference here
            # so the allowlist check sees the actual skill name (e.g.
            # hmos-cj-batch-ui-align), not the literal "${workflow.inputs...}".
            # If the reference can't be resolved (no matching input default),
            # fall back to the literal string.
            if skill_ref.startswith("${workflow.inputs.") and skill_ref.endswith("}"):
                input_name = skill_ref[len("${workflow.inputs."):-1]
                input_spec = (task.pipeline.inputs or {}).get(input_name)
                if isinstance(input_spec, dict) and input_spec.get("default"):
                    skill_ref = str(input_spec["default"])
            if skill_ref in CANGJIE_CODEGRAPH_SKILLS:
                continue  # consumer node — keep codegraph enabled
            # Non-consumer node: inject the disable override. agent is a
            # Dict[str, Any] at the model layer (schema forbids `mcp` on the
            # agent object, but that check only runs at yaml-load time via
            # workflow_compiler, not here at create_task mutation time).
            existing_mcp = node.agent.get("mcp")
            if isinstance(existing_mcp, list) and existing_mcp:
                # Preserve any explicit yaml mcp entries; append the disable
                # so an explicit same-named entry would take precedence via
                # last-wins in _materialize_mcp_config's dict assignment.
                if not any(
                    str(item.get("name")) == "codegraph"
                    for item in existing_mcp
                    if isinstance(item, dict)
                ):
                    existing_mcp.append(disable_entry)
            elif isinstance(existing_mcp, dict):
                # dict form — set the codegraph key to disabled
                existing_mcp["codegraph"] = {
                    "type": "local",
                    "command": disable_entry["command"],
                    "enabled": False,
                }
                node.agent["mcp"] = existing_mcp
            else:
                node.agent["mcp"] = [disable_entry]

    def _validate_cangjie_spec_for_logic_coding(self, task: TaskExecution) -> None:
        # Backend gate for selected_spec_file. The workflow-layer
        # selected_spec_file is required:false because ui-migrate+spec-generate-
        # only runs must be able to submit without a spec (their dependency
        # closure does not contain logic-coding). But when logic-coding IS in
        # the run set (user selected logic-coding, or any of its downstream
        # build/review-loop/test-loop which closure pulls in), a spec is
        # mandatory — logic-coding ARG3 consumes ${workflow.inputs.selected_spec_file}.
        # Static on selected_set (unlike ui_migrate_result_path which is
        # logically conditional on segmented mode); the front-end
        # needCangjieSpec mirrors this for UX, this is the authoritative gate.
        if task.scenario_id != self._CANGJIE_SCENARIO_ID:
            return
        node_ids = {n.id for n in task.pipeline.nodes}
        if "logic-coding" not in node_ids:
            return  # logic-coding not in this run → spec not required
        spec = ""
        if task.workflow_inputs:
            spec = str(task.workflow_inputs.get("selected_spec_file") or "").strip()
        if not spec:
            raise ValueError(
                "已勾选 logic-coding（或其下游 build/review-loop/test-loop）"
                "但未提供 selected_spec_file：请先在上一轮任务跑 spec-generate "
                "产出 specs，再在本任务单选一个 -SPEC.md 填入"
            )

    def _inject_cangjie_upstream_outputs(self, task: TaskExecution, merged: dict) -> None:
        # Full-chain mode: when ui-migrate is selected this run, inject the
        # deterministic in-run ui-migrate output path into ui_migrate_result_path
        # so logic-dev (rewritten to depends_on:[ui-migrate]) reads the freshly
        # produced file after ui-migrate SUCCEEDED. Segmented mode (ui-migrate
        # not selected) leaves it for the user to fill from the prior run.
        if task.scenario_id != self._CANGJIE_SCENARIO_ID:
            return
        selected = set(task.selected_node_ids or [])
        if "ui-migrate" not in selected:
            return
        if "ui_migrate_result_path" in merged and merged["ui_migrate_result_path"]:
            return  # user-supplied value wins
        task_dir = self._task_repository.task_dir(task.id)
        merged["ui_migrate_result_path"] = str(
            task_dir / "nodes" / "ui-migrate" / "outputs" / "result.json"
        )

    def _preflight_declarative_task(self, task: TaskExecution) -> None:
        self._require_declarative_task(task)
        if self._workflow_engine is None:
            raise RuntimeError("Declarative WorkflowEngine is not configured")
        self._validate_runtime_requirements(
            task.pipeline.inputs,
            task.workflow_inputs,
        )
        self._workflow_compiler.compile_or_raise(
            self._declarative_workflow_definition(task),
            selected_node_ids=task.selected_node_ids,
            workflow_inputs=self._workflow_inputs_for_task(task),
        )

    async def start_task(self, task_id: str) -> None:
        task = self._task_repository.get(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")
        if task.status == TaskStatus.RUNNING:
            return
        self._preflight_declarative_task(task)
        task.status = TaskStatus.RUNNING
        task.started_at = datetime.now()
        task.ended_at = None
        await self._persist_task_async(task)
        await self._broadcast_ws(
            task_id,
            {"type": "task_started", "task_id": task_id},
        )
        self.task_supervisor.submit(
            task_id,
            lambda: self._run_declarative_workflow(task_id),
            node_id="pipeline",
            name="declarative-workflow",
            owner="workflow-engine",
        )

    async def _run_declarative_workflow(
        self,
        task_id: str,
        completed_node_ids: Optional[List[str]] = None,
        preserve_output_node_ids: Optional[List[str]] = None,
    ) -> None:
        task = self._task_repository.require(task_id)
        node_map = {node.id: node for node in task.pipeline.nodes}
        persistent_status = {
            WorkflowNodeStatus.PENDING: NodeStatus.PENDING,
            WorkflowNodeStatus.READY: NodeStatus.READY,
            WorkflowNodeStatus.RUNNING: NodeStatus.IN_PROGRESS,
            WorkflowNodeStatus.SUCCEEDED: NodeStatus.SUCCEEDED,
            WorkflowNodeStatus.FAILED: NodeStatus.FAILED,
            WorkflowNodeStatus.BLOCKED: NodeStatus.BLOCKED,
            WorkflowNodeStatus.SKIPPED: NodeStatus.SKIPPED,
            WorkflowNodeStatus.CANCELLED: NodeStatus.CANCELLED,
        }

        async def on_status(
            node_id: str,
            status: WorkflowNodeStatus,
            error: Optional[str],
        ) -> None:
            node = node_map[node_id]
            previous_status = node.status
            node.status = persistent_status[status]
            if status == WorkflowNodeStatus.RUNNING:
                node.started_at = datetime.now()
                node.error_message = None
            if status in {
                WorkflowNodeStatus.SUCCEEDED,
                WorkflowNodeStatus.FAILED,
                WorkflowNodeStatus.BLOCKED,
                WorkflowNodeStatus.SKIPPED,
                WorkflowNodeStatus.CANCELLED,
            } and not (
                status == WorkflowNodeStatus.SUCCEEDED
                and previous_status
                in {NodeStatus.SUCCEEDED, NodeStatus.COMPLETED}
            ):
                node.ended_at = datetime.now()
                if node.started_at:
                    node.duration_seconds = (
                        node.ended_at - node.started_at
                    ).total_seconds()
            node.error_message = error
            await self._persist_task_async(task)
            await self._broadcast_ws(
                task_id,
                {
                    "type": "node_status_changed",
                    "task_id": task_id,
                    "node_id": node_id,
                    "status": node.status.value,
                    "error": error,
                },
            )

        async def on_stdout(node_id: str, line: str) -> None:
            await self.write_node_stdout(task_id, node_id, line)

        async def on_stderr(node_id: str, line: str) -> None:
            await self.write_node_stdout(task_id, node_id, f"[stderr] {line}")

        async def on_event(
            node_id: str,
            event: Mapping[str, Any],
        ) -> None:
            await self._broadcast_ws(
                task_id,
                {
                    "type": "node_event",
                    "task_id": task_id,
                    "node_id": node_id,
                    "event": dict(event),
                },
            )

        async def on_session(node_id: str, session_id: str) -> None:
            node = next(
                (item for item in task.pipeline.nodes if item.id == node_id),
                None,
            )
            if node is None or node.session_id == session_id:
                return
            node.session_id = session_id
            await self._persist_task_async(task)
            await self._broadcast_ws(
                task_id,
                {
                    "type": "node_session_changed",
                    "task_id": task_id,
                    "node_id": node_id,
                },
            )

        async def on_gate_retry(state: Mapping[str, Any]) -> None:
            node_id = str(state.get("node_id") or "")
            if not node_id:
                return
            feedback_path = state.get("feedback_path")
            task.gate_retry_states[node_id] = GateRetryState(
                current_round=int(state.get("round") or 1),
                max_rounds=int(state.get("max_rounds") or 3),
                status=str(state.get("status") or "running"),
                last_error=(
                    str(state["error"])
                    if state.get("error") is not None
                    else None
                ),
                feedback_path=(
                    str(feedback_path)
                    if feedback_path is not None
                    else None
                ),
            )
            await self._persist_task_async(task)
            await self._broadcast_ws(
                task_id,
                {
                    "type": "gate_retry_state_changed",
                    "task_id": task_id,
                    "node_id": node_id,
                    "round": state.get("round"),
                    "max_rounds": state.get("max_rounds"),
                    "status": state.get("status"),
                    "error": state.get("error"),
                    "feedback_path": feedback_path,
                },
            )

        async def on_remediation(state: Mapping[str, Any]) -> None:
            controller_id = str(state.get("controller_node_id") or "")
            if not controller_id:
                return
            back_to = str(state.get("back_to_node_id") or "")
            current_round = int(state.get("round") or 1)
            max_rounds = int(state.get("max_rounds") or 1)
            status = str(state.get("status") or "running")
            last_verdict = state.get("verdict")
            if last_verdict is not None:
                last_verdict = str(last_verdict)
            feedback_path = state.get("feedback_path")
            if feedback_path is not None:
                feedback_path = str(feedback_path)
            task.remediation_states[controller_id] = RemediationState(
                back_to=back_to,
                current_round=current_round,
                max_rounds=max_rounds,
                status=status,
                last_verdict=last_verdict,
                feedback_path=feedback_path,
            )
            await self._persist_task_async(task)
            await self._broadcast_ws(
                task_id,
                {
                    "type": "remediation_state_changed",
                    "task_id": task_id,
                    "controller_node_id": controller_id,
                    "back_to_node_id": back_to,
                    "round": current_round,
                    "max_rounds": max_rounds,
                    "verdict": state.get("verdict"),
                    "status": status,
                    "outcome": state.get("outcome"),
                    "feedback_path": feedback_path,
                },
            )

        try:
            result = await self._workflow_engine.execute(
                self._declarative_workflow_definition(task),
                task_id=task_id,
                task_dir=self._task_repository.task_dir(task_id),
                workflow_inputs=self._workflow_inputs_for_task(task),
                selected_node_ids=task.selected_node_ids,
                completed_node_ids=completed_node_ids,
                preserve_output_node_ids=preserve_output_node_ids,
                on_status=on_status,
                on_stdout=on_stdout,
                on_stderr=on_stderr,
                on_event=on_event,
                on_remediation=on_remediation,
                node_session_ids={
                    node.id: node.session_id
                    for node in task.pipeline.nodes
                    if node.session_id
                },
                initial_remediation_states={
                    controller_id: state.model_dump(mode="python")
                    for controller_id, state in task.remediation_states.items()
                },
                initial_gate_retry_states={
                    node_id: state.model_dump(mode="python")
                    for node_id, state in task.gate_retry_states.items()
                },
                on_session=on_session,
                on_gate_retry=on_gate_retry,
                scenario_id=task.scenario_id,
                runtime_config=get_platform_config(),
            )
            if any(
                status == WorkflowNodeStatus.CANCELLED
                for status in result.statuses.values()
            ):
                task.status = TaskStatus.CANCELLED
            elif result.succeeded:
                task.status = TaskStatus.COMPLETED
            else:
                task.status = TaskStatus.FAILED
        except asyncio.CancelledError:
            task.status = TaskStatus.CANCELLED
            raise
        except Exception:
            logger.exception("Declarative workflow failed for task %s", task_id)
            task.status = TaskStatus.FAILED
        finally:
            task.ended_at = datetime.now()
            await self._persist_task_async(task)
            event_type = {
                TaskStatus.COMPLETED: "task_completed",
                TaskStatus.CANCELLED: "task_cancelled",
            }.get(task.status, "task_failed")
            await self._broadcast_ws(
                task_id,
                {
                    "type": event_type,
                    "task_id": task_id,
                    "status": task.status.value,
                },
            )

    def _reset_node_for_resume(
        self,
        task_id: str,
        node: PipelineNode,
    ) -> None:
        node.status = NodeStatus.PENDING
        node.started_at = None
        node.ended_at = None
        node.duration_seconds = None
        node.error_message = None
        node.stdout_lines = []
        self._runtime_registry.get_stdout_buffer(task_id)[node.id] = []
        self._runtime_registry.get_sse_queues(task_id)[node.id] = asyncio.Queue()

    async def resume_from_failed(self, task_id: str) -> None:
        task = self._task_repository.get(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")
        self._require_declarative_task(task)
        if task.status == TaskStatus.RUNNING:
            raise ValueError("Task is already running")
        if task.status not in {
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
            TaskStatus.INTERRUPTED,
        }:
            raise ValueError(
                "Only failed, cancelled, or interrupted tasks can resume"
            )
        self._preflight_declarative_task(task)
        completed_node_ids = [
            node.id
            for node in task.pipeline.nodes
            if node.status in {NodeStatus.SUCCEEDED, NodeStatus.COMPLETED}
        ]
        pending_nodes = [
            node
            for node in task.pipeline.nodes
            if node.id not in completed_node_ids
        ]
        if not pending_nodes:
            raise ValueError("No incomplete node to resume")
        preserve_output_node_ids = [
            node.id
            for node in pending_nodes
            if node.started_at is not None
        ]
        for node in pending_nodes:
            self._reset_node_for_resume(task_id, node)

        task.status = TaskStatus.RUNNING
        task.ended_at = None
        await self._persist_task_async(task)
        await self._broadcast_ws(
            task_id,
            {
                "type": "task_started",
                "task_id": task_id,
                "resume_from_node_id": pending_nodes[0].id,
            },
        )
        # Broadcast node status reset so frontend can restart trace polling
        for node in pending_nodes:
            await self._broadcast_ws(
                task_id,
                {
                    "type": "node_status_changed",
                    "task_id": task_id,
                    "node_id": node.id,
                    "status": node.status.value,
                    "duration_seconds": None,
                },
            )
        self.task_supervisor.submit(
            task_id,
            lambda: self._run_declarative_workflow(
                task_id,
                completed_node_ids=completed_node_ids,
                preserve_output_node_ids=preserve_output_node_ids,
            ),
            node_id="pipeline",
            name="declarative-workflow-resume",
            owner="workflow-engine",
        )

    async def continue_functional_loop_from_report(self, *_args, **_kwargs):
        raise ValueError(self.LEGACY_EXECUTION_ERROR)

    async def activate_node_by_id(self, *_args, **_kwargs) -> None:
        raise ValueError(
            "Direct node control has been removed; WorkflowEngine owns node state."
        )

    async def complete_node_by_id(self, *_args, **_kwargs) -> None:
        raise ValueError(
            "Direct node control has been removed; WorkflowEngine owns node state."
        )

    def _find_node_by_id(
        self,
        task_id: str,
        node_id: str,
    ) -> Optional[PipelineNode]:
        task = self._task_repository.get(task_id)
        if not task:
            return None
        for node in self._task_repository.directory_service.iter_nodes(task):
            if node.id == node_id:
                return node
        return None

    async def write_node_stdout(
        self,
        task_id: str,
        node_id: str,
        line: str,
    ) -> None:
        node = self._find_node_by_id(task_id, node_id)
        if not node:
            return
        now = datetime.now()
        buffer = self._runtime_registry.get_stdout_buffer(task_id).setdefault(
            node_id,
            [],
        )
        buffer.append(line)
        node.stdout_lines.append(line)
        queue = self._runtime_registry.get_sse_queues(task_id).get(node_id)
        if queue is not None:
            await queue.put(line)
        await self._broadcast_ws(
            task_id,
            {
                "type": "stdout_line",
                "task_id": task_id,
                "node_id": node_id,
                "line": line,
                "timestamp": now.isoformat(),
            },
        )

    async def cancel_task(self, task_id: str) -> None:
        task = self._task_repository.get(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")
        self._require_declarative_task(task)
        task.status = TaskStatus.CANCELLED
        task.ended_at = datetime.now()
        await self.task_supervisor.cancel(
            task_id,
            orphan_command_markers=(
                str(self._task_repository.task_dir(task_id).resolve()),
            ),
        )
        for node in self._task_repository.directory_service.iter_nodes(task):
            if node.status in {
                NodeStatus.PENDING,
                NodeStatus.READY,
                NodeStatus.IN_PROGRESS,
            }:
                node.status = NodeStatus.CANCELLED
                node.ended_at = datetime.now()
        await self._persist_task_async(task)
        self._cleanup_uploaded_files(task)
        await self._broadcast_ws(
            task_id,
            {"type": "task_cancelled", "task_id": task_id},
        )

    def get_processes(self, task_id: str) -> List[ProcessInfo]:
        result = []
        for record in self.task_supervisor.list_managed(task_id):
            if record.pid is None:
                continue
            result.append(
                ProcessInfo(
                    pid=record.pid,
                    task_id=task_id,
                    agent_type=record.owner,
                    status=(
                        "running"
                        if self.task_supervisor.is_process_running(
                            task_id,
                            record.pid,
                        )
                        else record.outcome or "terminated"
                    ),
                    started_at=record.created_at,
                )
            )
        return result

    async def kill_process(
        self,
        task_id: str,
        pid: int,
    ) -> Optional[ProcessInfo]:
        record = self.task_supervisor.get_process(task_id, pid)
        if not record:
            return None
        info = ProcessInfo(
            pid=pid,
            task_id=task_id,
            agent_type=record.owner,
            status="killed",
            started_at=record.created_at,
        )
        if not await self.task_supervisor.terminate_process(task_id, pid):
            return None
        await self._broadcast_process_update(task_id, info)
        return info

    async def _broadcast_process_update(
        self,
        task_id: str,
        process: ProcessInfo,
    ) -> None:
        await self._broadcast_ws(
            task_id,
            {
                "type": "process_update",
                "task_id": task_id,
                "pid": process.pid,
                "agent_type": process.agent_type,
                "status": process.status,
                "started_at": process.started_at.isoformat(),
            },
        )

    def get_task(self, task_id: str) -> Optional[TaskExecution]:
        return self._task_repository.get(task_id)

    def list_tasks(self) -> List[TaskSummary]:
        summaries = []
        for task in self._task_repository.list_all():
            completed = sum(
                node.status in {NodeStatus.COMPLETED, NodeStatus.SUCCEEDED}
                for node in task.pipeline.nodes
            )
            duration = None
            if task.started_at and task.ended_at:
                duration = (
                    task.ended_at - task.started_at
                ).total_seconds()
            execution_outcome = self._extract_execution_outcome(task)
            summaries.append(
                TaskSummary(
                    id=task.id,
                    scenario_id=task.scenario_id,
                    scenario_name=task.scenario_name,
                    status=task.status,
                    created_at=task.created_at,
                    duration_seconds=duration,
                    completed_nodes=completed,
                    total_nodes=len(task.pipeline.nodes),
                    execution_outcome=execution_outcome,
                )
            )
        return sorted(
            summaries,
            key=lambda item: item.created_at,
            reverse=True,
        )

    def _extract_execution_outcome(self, task: TaskExecution) -> Optional[str]:
        """Scan node JSON outputs for a ``test_status`` field.

        This is a generic check across all nodes — it does not branch on
        scenario ID or node ID.  Returns ``"passed"`` or ``"failed"`` if
        a test_status field is found, otherwise ``None``.
        """
        if task.status not in {TaskStatus.COMPLETED, TaskStatus.FAILED}:
            return None
        try:
            task_dir = self._task_repository.task_dir(task.id)
        except Exception:
            return None
        for node in task.pipeline.nodes:
            for output_spec in (node.outputs or {}).values():
                path = output_spec.get("path") if isinstance(output_spec, dict) else None
                if not path or output_spec.get("type") != "json":
                    continue
                full_path = task_dir / path
                if not full_path.exists():
                    continue
                try:
                    data = json.loads(full_path.read_text(encoding="utf-8"))
                    if isinstance(data, dict):
                        test_status = data.get("test_status")
                        if test_status == "passed":
                            return "passed"
                        if test_status == "failed":
                            return "failed"
                except (json.JSONDecodeError, OSError):
                    continue
        return None

    def delete_task(self, task_id: str) -> None:
        task = self._task_repository.get(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")
        if task.status == TaskStatus.RUNNING:
            raise ValueError(
                f"Task {task_id} is running; cancel it before deletion"
            )
        self.task_supervisor.cleanup_task(task_id)
        self._cleanup_uploaded_files(task)
        self._task_repository.delete(task_id)
        self._runtime_registry.cleanup_task(task_id)

    def _cleanup_uploaded_files(self, task: TaskExecution) -> None:
        upload_dir = (
            Path(__file__).resolve().parent.parent / "data" / "uploads"
        ).resolve()
        file_keys = {
            "FIGMA_SCREENSHOT",
            "FIGMA_LAYOUT_TREE",
            "HARMONY_SCREENSHOT",
            "HARMONY_INSPECTOR_TREE",
        }
        for line in (task.custom_prompt or "").splitlines():
            key, separator, raw_path = line.strip().partition(":")
            if not separator or key.strip() not in file_keys:
                continue
            try:
                path = Path(raw_path.strip()).expanduser().resolve()
                path.relative_to(upload_dir)
            except (OSError, ValueError):
                continue
            if path.is_file():
                try:
                    path.unlink()
                except OSError:
                    logger.warning(
                        "Failed to delete uploaded file: %s",
                        path,
                        exc_info=True,
                    )

    def get_stdout(self, task_id: str, node_id: str) -> List[str]:
        lines = self._stdout_buffers.get(task_id, {}).get(node_id)
        if lines:
            return lines
        node = self._find_node_by_id(task_id, node_id)
        if not node:
            return []
        if node.stdout_lines:
            return node.stdout_lines
        if node.error_message:
            return [f"[ERROR] {node.error_message}"]
        return []

    def get_sse_queue(
        self,
        task_id: str,
        node_id: str,
    ) -> Optional[asyncio.Queue]:
        return self._sse_queues.get(task_id, {}).get(node_id)

    def register_ws(self, task_id: str, websocket) -> None:
        self._runtime_registry.get_ws_subscribers(task_id).append(websocket)

    def unregister_ws(self, task_id: str, websocket) -> None:
        subscribers = self._ws_subscribers.get(task_id, [])
        if websocket in subscribers:
            subscribers.remove(websocket)

    async def _broadcast_ws(self, task_id: str, message: dict) -> None:
        subscribers = self._ws_subscribers.get(task_id, [])
        dead = []
        for websocket in list(subscribers):
            try:
                await websocket.send_json(message)
            except Exception:
                dead.append(websocket)
        for websocket in dead:
            if websocket in subscribers:
                subscribers.remove(websocket)

    def _tasks_root(self) -> Path:
        return self._task_repository.tasks_root()

    def _quarantine_root(self) -> Path:
        return self._task_repository.quarantine_root()

    def _task_dir(self, task_id: str) -> Path:
        return self._task_repository.task_dir(task_id)

    def _task_json_path(self, task_id: str) -> Path:
        return self._task_repository.task_json_path(task_id)

    def _legacy_task_json_path(self, task_id: str) -> Path:
        return self._task_repository.legacy_task_json_path(task_id)

    def _validate_task_paths(self, task: TaskExecution) -> None:
        self._task_repository.directory_service.validate_task_paths(task)

    def _task_write_lock(self, task_id: str):
        return self._task_repository.task_write_lock(task_id)

    def _read_disk_revision(self, task_id: str) -> Optional[int]:
        return self._task_repository.read_disk_revision(task_id)

    async def _persist_task_async(self, task: TaskExecution) -> None:
        await self._task_repository.save_async(task)

    def _persist_task(self, task: TaskExecution) -> None:
        self._task_repository.save(task)

    def load_all_tasks(self) -> None:
        self._task_repository.load_all(self._apply_restart_recovery)

    def _apply_restart_recovery(self, task: TaskExecution) -> None:
        if task.status != TaskStatus.RUNNING:
            return
        task.status = TaskStatus.INTERRUPTED
        task.ended_at = datetime.now()
        for node in self._task_repository.directory_service.iter_nodes(task):
            if node.status == NodeStatus.IN_PROGRESS:
                node.status = NodeStatus.INTERRUPTED
                node.ended_at = datetime.now()
                node.error_message = "Interrupted by service restart"
        self._persist_task(task)
