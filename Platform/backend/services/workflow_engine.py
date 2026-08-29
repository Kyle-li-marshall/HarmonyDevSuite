"""Business-agnostic execution of static agent/command workflows."""
from __future__ import annotations

import asyncio
import glob
import inspect
import json
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Mapping, Optional

from services.execution_types import NodeRunStatus
from services.workflow_compiler import REFERENCE_RE, WorkflowCompiler

REMEDIATION_CONTINUE_PROMPT = (
    "上游节点已重新执行，输入文件内容可能已变化。"
    "请重新读取上方所有输入文件（路径已渲染到 Prompt 中），"
    "基于以下反馈继续完成任务：\n{feedback}"
)
GATE_AUTO_FIX_PROMPT = (
    "请重新读取上方所有输入文件（路径已渲染到 Prompt 中），"
    "根据以下门禁失败信息继续修复并完成任务：\n{feedback}"
)
REMEDIATION_FEEDBACK_MAX_BYTES = 1024 * 1024
AGENT_PROCESS_RECOVERY_PROMPT = "继续执行"


class WorkflowNodeStatus(str, Enum):
    PENDING = "pending"
    READY = "ready"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    BLOCKED = "blocked"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


class RemediationOutcome(str, Enum):
    SUCCEEDED = "succeeded"
    REMEDIATE = "remediate"
    BLOCKED = "blocked"
    FAILED = "failed"


@dataclass
class RemediationRuntimeState:
    controller_id: str
    back_to: str
    current_round: int
    max_rounds: int
    status: str = "running"
    last_verdict: Optional[str] = None
    feedback_path: Optional[str] = None
    outcome: Optional[RemediationOutcome] = None
    region: frozenset[str] = field(default_factory=frozenset)


@dataclass
class RemediationEvaluation:
    outcome: RemediationOutcome
    verdict: str
    error: Optional[str] = None


@dataclass
class GateRetryRuntimeState:
    node_id: str
    current_round: int
    max_rounds: int
    status: str = "running"
    last_error: Optional[str] = None
    feedback_path: Optional[str] = None


@dataclass
class WorkflowExecutionResult:
    statuses: Mapping[str, WorkflowNodeStatus]
    errors: Mapping[str, str]
    remediation_states: Mapping[str, RemediationRuntimeState] = field(default_factory=dict)
    node_session_ids: Mapping[str, str] = field(default_factory=dict)
    gate_retry_states: Mapping[str, GateRetryRuntimeState] = field(
        default_factory=dict
    )

    @property
    def succeeded(self) -> bool:
        return all(
            status in {WorkflowNodeStatus.SUCCEEDED, WorkflowNodeStatus.SKIPPED}
            for status in self.statuses.values()
        )


StatusCallback = Callable[
    [str, WorkflowNodeStatus, Optional[str]],
    Optional[Awaitable[None]],
]
LineCallback = Callable[[str, str], Optional[Awaitable[None]]]
EventCallback = Callable[[str, Mapping[str, Any]], Optional[Awaitable[None]]]
RemediationCallback = Callable[
    [Mapping[str, Any]],
    Optional[Awaitable[None]],
]
SessionCallback = Callable[
    [str, str],
    Optional[Awaitable[None]],
]
GateRetryCallback = Callable[
    [Mapping[str, Any]],
    Optional[Awaitable[None]],
]


async def _notify(callback, *args) -> None:
    if callback is None:
        return
    result = callback(*args)
    if inspect.isawaitable(result):
        await result


class WorkflowEngine:
    """Schedule two node types and enforce inputs, outputs and gates."""

    def __init__(
        self,
        compiler: Optional[WorkflowCompiler] = None,
        agent_executor=None,
        command_runner=None,
    ) -> None:
        self._compiler = compiler or WorkflowCompiler()
        self._agent_executor = agent_executor
        self._command_runner = command_runner

    def prepare_nodes(
        self,
        nodes: List[dict],
        selected_node_ids: Optional[List[str]] = None,
        completed_node_ids: Optional[set[str]] = None,
    ) -> Dict[str, WorkflowNodeStatus]:
        workflow = {"nodes": nodes}
        node_map = {node["id"]: node for node in nodes if node.get("id")}
        active = (
            self._compiler.dependency_closure(workflow, selected_node_ids)
            if selected_node_ids is not None
            else set(node_map)
        )
        completed = completed_node_ids or set()
        statuses: Dict[str, WorkflowNodeStatus] = {}
        for node_id, node in node_map.items():
            if node_id not in active:
                statuses[node_id] = WorkflowNodeStatus.SKIPPED
            elif node_id in completed:
                statuses[node_id] = WorkflowNodeStatus.SUCCEEDED
            elif node.get("depends_on"):
                statuses[node_id] = WorkflowNodeStatus.PENDING
            else:
                statuses[node_id] = WorkflowNodeStatus.READY
        return statuses

    def check_preconditions(
        self,
        node_id: str,
        nodes: List[dict],
        statuses: Dict[str, WorkflowNodeStatus],
    ) -> bool:
        node = next((item for item in nodes if item.get("id") == node_id), None)
        return bool(
            node
            and all(
                statuses.get(dependency) == WorkflowNodeStatus.SUCCEEDED
                for dependency in node.get("depends_on") or []
            )
        )

    async def execute(
        self,
        workflow: Mapping[str, Any],
        *,
        task_id: str,
        task_dir: Path,
        workflow_inputs: Mapping[str, Any],
        selected_node_ids: Optional[List[str]] = None,
        completed_node_ids: Optional[List[str]] = None,
        preserve_output_node_ids: Optional[List[str]] = None,
        on_status: Optional[StatusCallback] = None,
        on_stdout: Optional[LineCallback] = None,
        on_stderr: Optional[LineCallback] = None,
        on_event: Optional[EventCallback] = None,
        on_remediation: Optional[RemediationCallback] = None,
        node_session_ids: Optional[Mapping[str, str]] = None,
        initial_remediation_states: Optional[
            Mapping[str, Mapping[str, Any]]
        ] = None,
        initial_gate_retry_states: Optional[
            Mapping[str, Mapping[str, Any]]
        ] = None,
        on_session: Optional[SessionCallback] = None,
        on_gate_retry: Optional[GateRetryCallback] = None,
        scenario_id: Optional[str] = None,
        runtime_config: Optional[Mapping[str, Any]] = None,
    ) -> WorkflowExecutionResult:
        self._compiler.compile_or_raise(
            workflow,
            selected_node_ids=selected_node_ids,
            workflow_inputs=workflow_inputs,
        )
        if self._agent_executor is None or self._command_runner is None:
            raise RuntimeError("WorkflowEngine execution dependencies are not configured")

        nodes = list(workflow["nodes"])
        node_map = {node["id"]: node for node in nodes}
        outputs = self._resolve_output_paths(nodes, Path(task_dir).resolve())
        reusable = self._verified_completed_nodes(
            nodes,
            set(completed_node_ids or ()),
            Path(task_dir).resolve(),
            outputs,
        )
        statuses = self.prepare_nodes(
            nodes,
            selected_node_ids,
            completed_node_ids=reusable,
        )
        preserve_outputs = set(preserve_output_node_ids or ())
        errors: Dict[str, str] = {}
        sessions = {
            str(node_id): str(session_id)
            for node_id, session_id in (node_session_ids or {}).items()
            if node_id in node_map and session_id
        }
        remediation_states: Dict[str, RemediationRuntimeState] = {}
        for node_id, node in node_map.items():
            remediation = node.get("remediation")
            if not isinstance(remediation, Mapping):
                continue
            back_to = str(remediation.get("back_to") or "")
            max_rounds = int(remediation.get("max_rounds") or 1)
            remediation_states[node_id] = RemediationRuntimeState(
                controller_id=node_id,
                back_to=back_to,
                current_round=1,
                max_rounds=max_rounds,
                region=frozenset(
                    WorkflowCompiler._remediation_region(
                        node_id,
                        back_to,
                        node_map,
                    )
                    or ()
                ),
            )
            restored = (initial_remediation_states or {}).get(node_id)
            if (
                isinstance(restored, Mapping)
                and restored.get("status") == "running"
            ):
                try:
                    restored_round = int(restored.get("current_round") or 1)
                except (TypeError, ValueError):
                    restored_round = 1
                restored_feedback = self._restored_feedback_path(
                    restored.get("feedback_path"),
                    Path(task_dir).resolve(),
                )
                if (
                    1 < restored_round <= max_rounds
                    and restored_feedback is not None
                ):
                    state = remediation_states[node_id]
                    state.current_round = restored_round
                    state.feedback_path = restored_feedback
                    state.last_verdict = (
                        str(restored["last_verdict"])
                        if restored.get("last_verdict") is not None
                        else None
                    )
                    for member_id in state.region:
                        if statuses.get(member_id) == WorkflowNodeStatus.SKIPPED:
                            continue
                        statuses[member_id] = (
                            WorkflowNodeStatus.READY
                            if member_id == state.back_to
                            else WorkflowNodeStatus.PENDING
                        )
        gate_retry_states: Dict[str, GateRetryRuntimeState] = {}
        for node_id, node in node_map.items():
            restored = (initial_gate_retry_states or {}).get(node_id)
            if (
                node.get("type") != "agent"
                or not isinstance(restored, Mapping)
                or restored.get("status") != "running"
            ):
                continue
            max_rounds = self._gate_auto_fix_max_rounds(node)
            try:
                restored_round = int(restored.get("current_round") or 1)
            except (TypeError, ValueError):
                restored_round = 1
            restored_feedback = self._restored_feedback_path(
                restored.get("feedback_path"),
                Path(task_dir).resolve(),
            )
            if (
                1 < restored_round <= max_rounds
                and restored_feedback is not None
            ):
                gate_retry_states[node_id] = GateRetryRuntimeState(
                    node_id=node_id,
                    current_round=restored_round,
                    max_rounds=max_rounds,
                    status="running",
                    last_error=(
                        str(restored["last_error"])
                        if restored.get("last_error") is not None
                        else None
                    ),
                    feedback_path=restored_feedback,
                )

        for node_id, status in statuses.items():
            await _notify(on_status, node_id, status, None)

        while True:
            before_promotion = dict(statuses)
            self._promote_nodes(node_map, statuses, errors)
            for node_id, status in statuses.items():
                if (
                    status == WorkflowNodeStatus.READY
                    and before_promotion.get(node_id) != status
                ):
                    await _notify(on_status, node_id, status, None)
            ready = [
                node_map[node_id]
                for node_id, status in statuses.items()
                if status == WorkflowNodeStatus.READY
            ]
            if not ready:
                break
            async def _execute_and_record(node: Mapping[str, Any]) -> None:
                """Run a single node and immediately persist/notify its final status.

                The notification happens as soon as the node finishes, rather
                than after the whole wave's ``asyncio.gather`` returns. This
                keeps parallel siblings from appearing "running" while a
                sibling is still executing, and lets downstream promotion in
                the next wave observe the real terminal status sooner.
                Exceptions are recorded as cancelled/failed so that
                ``return_exceptions=True`` still surfaces them through the
                gather result list for the post-loop accounting below.
                """
                node_id = node["id"]
                try:
                    status, error = await self._execute_node(
                        node,
                        task_id=task_id,
                        task_dir=Path(task_dir).resolve(),
                        workflow_inputs=workflow_inputs,
                        outputs=outputs,
                        statuses=statuses,
                        on_status=on_status,
                        on_stdout=on_stdout,
                        on_stderr=on_stderr,
                        on_event=on_event,
                        session_ids=sessions,
                        on_session=on_session,
                        gate_retry_states=gate_retry_states,
                        on_gate_retry=on_gate_retry,
                        attempt_round=self._attempt_round_for(
                            node_id,
                            node_map,
                            remediation_states,
                        ),
                        remediation_states=remediation_states,
                        scenario_id=scenario_id,
                        runtime_config=runtime_config,
                        preserve_existing_outputs=(
                            node["id"] in preserve_outputs
                        ),
                    )
                except asyncio.CancelledError:
                    statuses[node_id] = WorkflowNodeStatus.CANCELLED
                    errors[node_id] = "node execution cancelled"
                    await _notify(
                        on_status,
                        node_id,
                        statuses[node_id],
                        errors.get(node_id),
                    )
                    raise
                except BaseException as exc:  # pragma: no cover - defensive
                    statuses[node_id] = WorkflowNodeStatus.FAILED
                    errors[node_id] = f"{type(exc).__name__}: {exc}"
                    await _notify(
                        on_status,
                        node_id,
                        statuses[node_id],
                        errors.get(node_id),
                    )
                    raise
                statuses[node_id] = status
                if error:
                    errors[node_id] = error
                await _notify(
                    on_status,
                    node_id,
                    statuses[node_id],
                    errors.get(node_id),
                )

            await asyncio.gather(
                *[_execute_and_record(node) for node in ready],
                return_exceptions=True,
            )

            pending_remediation = self._collect_pending_remediation(
                node_map, statuses, remediation_states
            )
            for controller_id in pending_remediation:
                await self._apply_remediation_outcome(
                    controller_id,
                    node_map=node_map,
                    statuses=statuses,
                    errors=errors,
                    outputs=outputs,
                    task_dir=Path(task_dir).resolve(),
                    remediation_states=remediation_states,
                    on_status=on_status,
                    on_remediation=on_remediation,
                )

        self._promote_nodes(node_map, statuses, errors, final=True)
        for node_id, status in statuses.items():
            if status in {WorkflowNodeStatus.BLOCKED, WorkflowNodeStatus.SKIPPED}:
                await _notify(
                    on_status,
                    node_id,
                    status,
                    errors.get(node_id),
                )
        return WorkflowExecutionResult(
            dict(statuses),
            dict(errors),
            {k: v for k, v in remediation_states.items()},
            dict(sessions),
            {k: v for k, v in gate_retry_states.items()},
        )

    def _verified_completed_nodes(
        self,
        nodes: List[Mapping[str, Any]],
        candidates: set[str],
        task_dir: Path,
        outputs: Mapping[str, Mapping[str, str]],
    ) -> set[str]:
        node_map = {str(node["id"]): node for node in nodes}
        verified: set[str] = set()
        remaining = candidates & set(node_map)
        changed = True
        while changed:
            changed = False
            for node_id in list(remaining):
                dependencies = set(node_map[node_id].get("depends_on") or ())
                if not dependencies.issubset(verified):
                    continue
                if self._cached_node_passes(
                    node_map[node_id],
                    task_dir,
                    outputs[node_id],
                ):
                    verified.add(node_id)
                remaining.remove(node_id)
                changed = True
        return verified

    def _cached_node_passes(
        self,
        node: Mapping[str, Any],
        task_dir: Path,
        output_paths: Mapping[str, str],
    ) -> bool:
        node_id = str(node["id"])
        gates_dir = task_dir / "nodes" / node_id / "gates"
        execution = self._read_json_object(gates_dir / "execution.json")
        quick = self._read_json_object(gates_dir / "quick.json")
        if execution.get("passed") is not True:
            return False
        results = quick.get("results")
        if not isinstance(results, list) or any(
            not isinstance(item, Mapping) or item.get("passed") is not True
            for item in results
        ):
            return False
        for name, spec in (node.get("outputs") or {}).items():
            if not spec.get("required", False):
                continue
            path = Path(output_paths.get(str(name), ""))
            try:
                path.resolve().relative_to(task_dir)
            except ValueError:
                return False
            if not path.exists():
                return False
        for item in results:
            gate_type = str(item.get("type") or "")
            if gate_type == "required_output":
                continue
            path = Path(str(item.get("path") or "")).expanduser()
            passed, _detail = self._quick_gate(gate_type, path)
            if not passed:
                return False
        model_gate = (node.get("gates") or {}).get("model") or {}
        if model_gate.get("enabled", False):
            model = self._read_json_object(gates_dir / "model.json")
            if model.get("passed") is not True:
                return False
        return True

    @staticmethod
    def _promote_nodes(
        node_map: Mapping[str, Mapping[str, Any]],
        statuses: Dict[str, WorkflowNodeStatus],
        errors: Dict[str, str],
        *,
        final: bool = False,
    ) -> None:
        changed = True
        while changed:
            changed = False
            for node_id, node in node_map.items():
                if statuses[node_id] != WorkflowNodeStatus.PENDING:
                    continue
                dependency_statuses = [
                    statuses.get(dependency)
                    for dependency in node.get("depends_on") or []
                ]
                if all(
                    status == WorkflowNodeStatus.SUCCEEDED
                    for status in dependency_statuses
                ):
                    statuses[node_id] = WorkflowNodeStatus.READY
                    changed = True
                elif any(
                    status
                    in {
                        WorkflowNodeStatus.FAILED,
                        WorkflowNodeStatus.BLOCKED,
                        WorkflowNodeStatus.CANCELLED,
                        WorkflowNodeStatus.SKIPPED,
                    }
                    for status in dependency_statuses
                ):
                    statuses[node_id] = WorkflowNodeStatus.SKIPPED
                    errors[node_id] = "upstream node did not succeed"
                    changed = True
                elif final:
                    statuses[node_id] = WorkflowNodeStatus.SKIPPED
                    errors[node_id] = "workflow could not satisfy dependencies"
                    changed = True

    async def _execute_node(
        self,
        node: Mapping[str, Any],
        *,
        task_id: str,
        task_dir: Path,
        workflow_inputs: Mapping[str, Any],
        outputs: Mapping[str, Mapping[str, str]],
        statuses: Mapping[str, WorkflowNodeStatus],
        on_status: Optional[StatusCallback],
        on_stdout: Optional[LineCallback],
        on_stderr: Optional[LineCallback],
        on_event: Optional[EventCallback],
        session_ids: Dict[str, str],
        on_session: Optional[SessionCallback],
        gate_retry_states: Dict[str, GateRetryRuntimeState],
        on_gate_retry: Optional[GateRetryCallback],
        attempt_round: int = 1,
        remediation_states: Optional[Mapping[str, RemediationRuntimeState]] = None,
        scenario_id: Optional[str] = None,
        runtime_config: Optional[Mapping[str, Any]] = None,
        preserve_existing_outputs: bool = False,
    ) -> tuple[WorkflowNodeStatus, Optional[str]]:
        node_id = str(node["id"])
        node_dir = task_dir / "nodes" / node_id
        output_dir = node_dir / "outputs"
        gates_dir = node_dir / "gates"
        output_dir.mkdir(parents=True, exist_ok=True)
        gates_dir.mkdir(parents=True, exist_ok=True)
        stdout_path = node_dir / "stdout.log"
        stderr_path = node_dir / "stderr.log"
        events_path = node_dir / "events.jsonl"
        protocol_path = node_dir / "protocol.jsonl"
        stdout_path.touch(exist_ok=True)
        stderr_path.touch(exist_ok=True)
        events_path.touch(exist_ok=True)
        protocol_path.touch(exist_ok=True)

        trace_meta: dict[str, Any] = {
            "schema_version": 1,
            "node_id": node_id,
            "node_type": str(node.get("type") or ""),
            "adapter": None,
            "skill": None,
            "session_id": None,
            "started_at": datetime.now().astimezone().isoformat(),
            "finished_at": None,
            "exit_code": None,
        }

        # Track whether we preserved a previous round's snapshot before
        # clearing.  When true, the final trace-meta/protocol mirror
        # should go to attempt_round + 1 so the previous round's data
        # in attempts/1/ is not overwritten.
        had_prior_snapshot = False

        def _finalize_trace_meta(exit_code: Optional[int] = None) -> None:
            trace_meta["session_id"] = session_ids.get(node_id)
            if exit_code is not None:
                trace_meta["exit_code"] = exit_code
                trace_meta["finished_at"] = datetime.now().astimezone().isoformat()
            try:
                self._write_json(node_dir / "trace-meta.json", trace_meta)
                # Determine which attempt directory to write to.
                # When a prior snapshot was preserved (cancel+resume),
                # the current round's data goes to attempt_round + 1
                # so the previous round's snapshot in attempts/1/ is
                # not overwritten.
                final_attempt_round = (
                    attempt_round + 1 if had_prior_snapshot else attempt_round
                )
                attempt_meta_dir = (
                    node_dir / "attempts" / str(final_attempt_round)
                )
                attempt_meta_dir.mkdir(parents=True, exist_ok=True)
                self._write_json(
                    attempt_meta_dir / "trace-meta.json", trace_meta
                )
                # When had_prior_snapshot, also write trace-meta.json to
                # attempts/1/ so trace_service can detect round 1 as
                # valid even though the snapshot didn't include it.
                if had_prior_snapshot:
                    prior_dir = node_dir / "attempts" / "1"
                    prior_dir.mkdir(parents=True, exist_ok=True)
                    if not (prior_dir / "trace-meta.json").is_file():
                        self._write_json(
                            prior_dir / "trace-meta.json", trace_meta
                        )
                # Only mirror protocol.jsonl to the attempt directory
                # when the node has finished (exit_code is set).  Early
                # calls during execution would otherwise overwrite a
                # previous round's snapshot with an incomplete file.
                if exit_code is not None:
                    root_proto = node_dir / "protocol.jsonl"
                    if root_proto.exists():
                        shutil.copy2(
                            root_proto, attempt_meta_dir / "protocol.jsonl"
                        )
            except Exception:
                pass

        try:
            resolved_inputs = self._resolve_inputs(
                node,
                task_dir,
                workflow_inputs,
                outputs,
                statuses,
                remediation_states=remediation_states or {},
            )
        except (OSError, ValueError) as exc:
            self._write_json(
                gates_dir / "preconditions.json",
                {"passed": False, "error": str(exc)},
            )
            _finalize_trace_meta()
            return WorkflowNodeStatus.BLOCKED, str(exc)
        self._write_json(
            gates_dir / "preconditions.json",
            {"passed": True, "inputs": resolved_inputs},
        )

        local_outputs = outputs[node_id]
        gate_retry_state = gate_retry_states.get(node_id)
        if gate_retry_state is not None and gate_retry_state.status != "running":
            gate_retry_state.current_round = 1
            gate_retry_state.status = "running"
            gate_retry_state.last_error = None
            gate_retry_state.feedback_path = None
        remediation_feedback_path = self._remediation_feedback_for_node(
            node_id, remediation_states or {}
        )
        # Only provide remediation feedback to the controller node and
        # nodes that explicitly declare a remediation_feedback input
        # referencing ${remediation.feedback}.  Other nodes in the region
        # re-execute with fresh inputs and do not need the inlined feedback.
        if remediation_feedback_path and not node.get("remediation") and not any(
            "${remediation.feedback}" in str(spec.get("path") or "")
            for spec in (node.get("inputs") or {}).values()
        ):
            remediation_feedback_path = ""
        variables = {
            "workflow": {"inputs": dict(workflow_inputs)},
            "nodes": {
                upstream_id: {"outputs": dict(paths)}
                for upstream_id, paths in outputs.items()
            },
            "inputs": resolved_inputs,
            "outputs": local_outputs,
            "remediation": {"feedback": remediation_feedback_path},
        }
        adapter: Optional[str] = None
        continued_session_id: Optional[str] = None
        restored_gate_retry = False
        # On a fresh execution (round 1, not a gate-retry or remediation
        # continuation), reset node log files so stale data from a previous
        # failed run does not contaminate trace data after resuming from failed.
        # On a continuation (round > 1), first snapshot the previous round's
        # files into attempts/<round-1>/ so they survive, then clear root
        # logs so the current round's output stays isolated and does not
        # mix with the previous round's appended content.
        is_continuation = (
            attempt_round > 1
            or bool(remediation_feedback_path)
            or (
                gate_retry_state is not None
                and gate_retry_state.feedback_path is not None
            )
        )
        if not is_continuation:
            # If root protocol.jsonl has data from a previous cancelled/failed
            # run, snapshot it into attempts/1/ before clearing so the
            # previous trace is preserved as round 1.  The trace service
            # will then show two rounds: round 1 (old, from attempts/1/) and
            # round 2 (new, from root after clearing).
            if protocol_path.exists() and protocol_path.stat().st_size > 0:
                self._snapshot_attempt(node_dir, 1)
                had_prior_snapshot = True
            stdout_path.write_text("", encoding="utf-8")
            stderr_path.write_text("", encoding="utf-8")
            events_path.write_text("", encoding="utf-8")
            protocol_path.write_text("", encoding="utf-8")
        else:
            # Snapshot the previous round before clearing so its content
            # is preserved in attempts/<round-1>/.  _snapshot_attempt is
            # a no-op when attempt_round - 1 < 1 (e.g. gate-retry resume
            # with attempt_round == 1), which is the correct behaviour.
            self._snapshot_attempt(node_dir, attempt_round - 1)
            stdout_path.write_text("", encoding="utf-8")
            stderr_path.write_text("", encoding="utf-8")
            events_path.write_text("", encoding="utf-8")
            protocol_path.write_text("", encoding="utf-8")
        # Compute working_dir early so MCP servers can be collected for trace
        working_dir = self._working_directory(workflow_inputs, task_dir)
        try:
            if node["type"] == "agent":
                agent = node["agent"]
                adapter = self._render(str(agent["adapter"]), variables)
                raw_skill = agent.get("skill")
                skill = self._render(str(raw_skill), variables) if raw_skill else None
                trace_meta["adapter"] = adapter
                trace_meta["skill"] = skill
                # Collect MCP servers from node-level configs and agent config files
                mcp_servers: list[dict[str, Any]] = []
                mcp_list = agent.get("mcp") or ()
                if mcp_list:
                    for m in mcp_list:
                        if isinstance(m, Mapping):
                            mcp_servers.append(
                                {"name": str(m.get("name") or m.get("id") or "mcp"), "enabled": True}
                            )
                # Also read from agent config files (global + project-level)
                config_mcp = self._collect_mcp_servers(adapter, working_dir)
                seen_names = {s["name"] for s in mcp_servers}
                for cm in config_mcp:
                    if cm["name"] not in seen_names:
                        mcp_servers.append(cm)
                        seen_names.add(cm["name"])
                if mcp_servers:
                    trace_meta["mcp_servers"] = mcp_servers
                # Extract companion agents from skill
                if skill:
                    try:
                        loaded = self._agent_executor._skills.resolve(skill)
                        if loaded and loaded.companion_agents:
                            trace_meta["companion_agents"] = [
                                {"name": a.name} for a in loaded.companion_agents
                            ]
                    except Exception:
                        pass
                # Write trace-meta.json early so it's available during execution
                _finalize_trace_meta()
                candidate_session_id = session_ids.get(node_id)
                if (
                    gate_retry_state is not None
                    and gate_retry_state.feedback_path
                    and candidate_session_id
                    and self._supports_session_continue(adapter)
                ):
                    feedback = Path(gate_retry_state.feedback_path).read_text(
                        encoding="utf-8"
                    )
                    original_prompt = self._render(
                        str(node.get("prompt") or ""),
                        variables,
                    )
                    prompt = original_prompt + "\n\n---\n\n" + GATE_AUTO_FIX_PROMPT.format(
                        feedback=feedback
                    )
                    continued_session_id = candidate_session_id
                    restored_gate_retry = True
                elif (
                    attempt_round > 1
                    and remediation_feedback_path
                    and candidate_session_id
                    and self._supports_session_continue(adapter)
                ):
                    feedback = Path(remediation_feedback_path).read_text(
                        encoding="utf-8"
                    )
                    original_prompt = self._render(
                        str(node.get("prompt") or ""),
                        variables,
                    )
                    prompt = original_prompt + "\n\n---\n\n" + REMEDIATION_CONTINUE_PROMPT.format(
                        feedback=feedback
                    )
                    continued_session_id = candidate_session_id
                else:
                    prompt = self._render(
                        str(node.get("prompt") or ""),
                        variables,
                    )
            else:
                prompt = self._render(str(node.get("prompt") or ""), variables)
        except (OSError, ValueError) as exc:
            self._write_json(
                gates_dir / "preconditions.json",
                {"passed": False, "error": str(exc)},
            )
            _finalize_trace_meta()
            return WorkflowNodeStatus.BLOCKED, str(exc)
        if not restored_gate_retry:
            if gate_retry_state is not None:
                gate_retry_state.current_round = 1
                gate_retry_state.status = "running"
                gate_retry_state.last_error = None
                gate_retry_state.feedback_path = None
            if not preserve_existing_outputs:
                self._clear_declared_outputs(local_outputs)
        (node_dir / "prompt.md").write_text(prompt, encoding="utf-8")

        async def stdout(line: str) -> None:
            timestamp = datetime.now().strftime("%H:%M:%S")
            timed_line = f"[{timestamp}] {line}"
            self._append_line(stdout_path, timed_line)
            await _notify(on_stdout, node_id, timed_line)

        async def stderr(line: str) -> None:
            timestamp = datetime.now().strftime("%H:%M:%S")
            timed_line = f"[{timestamp}] {line}"
            self._append_line(stderr_path, timed_line)
            await _notify(on_stderr, node_id, timed_line)

        async def event(value: Mapping[str, Any]) -> None:
            payload = dict(value)
            child_session_id = str(payload.get("session_id") or "").strip()
            if (
                adapter
                and child_session_id
                and (
                    payload.get("phase") == "subagent"
                    or str(payload.get("type") or "").startswith("subagent_")
                )
            ):
                try:
                    conversation = (
                        await self._agent_executor.load_subagent_conversation(
                            adapter,
                            child_session_id,
                        )
                    )
                except (OSError, ValueError, RuntimeError):
                    conversation = None
                if conversation is not None:
                    conversation_path = (
                        node_dir / "subagents" / f"{child_session_id}.json"
                    )
                    self._write_json(conversation_path, conversation)
                    payload["conversation_path"] = (
                        conversation_path.relative_to(task_dir).as_posix()
                    )
            payload.setdefault("timestamp", datetime.now().astimezone().isoformat())
            self._append_line(
                events_path,
                json.dumps(payload, ensure_ascii=False),
            )
            await _notify(on_event, node_id, payload)

        async def protocol(line: str) -> None:
            self._append_line(protocol_path, line)

        async def persist_session(session_id: str) -> None:
            normalized = str(session_id or "").strip()
            if not normalized or session_ids.get(node_id) == normalized:
                return
            session_ids[node_id] = normalized
            await _notify(on_session, node_id, normalized)

        await _notify(on_status, node_id, WorkflowNodeStatus.RUNNING, None)
        try:
            if node["type"] == "agent":
                agent = node["agent"]
                if continued_session_id is not None:
                    result = await self._agent_executor.continue_session(
                        adapter,
                        continued_session_id,
                        prompt,
                        task_id=task_id,
                        node_id=node_id,
                        working_dir=str(working_dir),
                        authorized_external_paths=workflow_inputs,
                        timeout=self._timeout(node),
                        output_paths=local_outputs,
                        options=agent.get("options") or {},
                        on_stdout=stdout,
                        on_stderr=stderr,
                        on_event=event,
                        on_protocol=protocol,
                        on_session=persist_session,
                        scenario_id=scenario_id,
                        runtime_config=runtime_config,
                    )
                else:
                    result = await self._agent_executor.execute(
                        adapter,
                        skill,
                        prompt,
                        resolved_inputs,
                        local_outputs,
                        task_id=task_id,
                        node_id=node_id,
                        working_dir=str(working_dir),
                        authorized_external_paths=workflow_inputs,
                        timeout=self._timeout(node),
                        required_capabilities=agent.get("requires") or (),
                        mcp_configs=agent.get("mcp") or (),
                        options=agent.get("options") or {},
                        on_stdout=stdout,
                        on_stderr=stderr,
                        on_event=event,
                        on_protocol=protocol,
                        on_session=persist_session,
                        scenario_id=scenario_id,
                        runtime_config=runtime_config,
                    )
            else:
                command = self._render(str(node["command"]), variables)
                (node_dir / "command.sh").write_text(
                    command + "\n",
                    encoding="utf-8",
                )
                result = await self._command_runner.execute(
                    command,
                    task_id=task_id,
                    node_id=node_id,
                    cwd=str(working_dir),
                    timeout=self._timeout(node),
                    output_paths=local_outputs,
                    on_stdout=stdout,
                    on_stderr=stderr,
                )
        except asyncio.CancelledError:
            self._write_json(
                gates_dir / "execution.json",
                {"passed": False, "status": "cancelled"},
            )
            _finalize_trace_meta()
            return WorkflowNodeStatus.CANCELLED, "node execution cancelled"
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            self._write_json(
                gates_dir / "execution.json",
                {"passed": False, "status": "failed", "error": error},
            )
            _finalize_trace_meta()
            return WorkflowNodeStatus.FAILED, error

        if result.session_id:
            await persist_session(result.session_id)
        execution_passed = result.status == NodeRunStatus.SUCCEEDED
        self._write_json(
            gates_dir / "execution.json",
            {
                "passed": execution_passed,
                "status": result.status.value,
                "exit_code": result.exit_code,
                "error": result.error,
            },
        )
        if result.status == NodeRunStatus.CANCELLED:
            _finalize_trace_meta(result.exit_code)
            return WorkflowNodeStatus.CANCELLED, result.error
        if result.status == NodeRunStatus.BLOCKED:
            _finalize_trace_meta(result.exit_code)
            return WorkflowNodeStatus.BLOCKED, result.error
        if result.status != NodeRunStatus.SUCCEEDED:
            # agent 子进程异常退出时，支持 session_continue 且已有 session 则续跑一次恢复
            if (
                node["type"] == "agent"
                and adapter
                and result.session_id
                and result.status
                in (NodeRunStatus.FAILED, NodeRunStatus.TIMED_OUT)
                and self._supports_session_continue(adapter)
            ):
                recovery = await self._agent_executor.continue_session(
                    adapter,
                    result.session_id,
                    AGENT_PROCESS_RECOVERY_PROMPT,
                    task_id=task_id,
                    node_id=node_id,
                    working_dir=str(working_dir),
                    timeout=self._timeout(node),
                    output_paths=local_outputs,
                    options=(node["agent"] or {}).get("options") or {},
                    on_stdout=stdout,
                    on_stderr=stderr,
                    on_event=event,
                    on_protocol=protocol,
                    on_session=persist_session,
                    scenario_id=scenario_id,
                    runtime_config=runtime_config,
                )
                if recovery.session_id:
                    await persist_session(recovery.session_id)
                self._write_json(
                    gates_dir / "execution.json",
                    {
                        "passed": recovery.status == NodeRunStatus.SUCCEEDED,
                        "status": recovery.status.value,
                        "exit_code": recovery.exit_code,
                        "error": recovery.error,
                        "recovered_from": result.status.value,
                    },
                )
                if recovery.status == NodeRunStatus.CANCELLED:
                    _finalize_trace_meta(recovery.exit_code)
                    return WorkflowNodeStatus.CANCELLED, recovery.error
                if recovery.status != NodeRunStatus.SUCCEEDED:
                    _finalize_trace_meta(recovery.exit_code)
                    return (
                        WorkflowNodeStatus.FAILED,
                        recovery.error or recovery.status.value,
                    )
                result = recovery
            else:
                _finalize_trace_meta(result.exit_code)
                return (
                    WorkflowNodeStatus.FAILED,
                    result.error or result.status.value,
                )

        gate_round = (
            gate_retry_state.current_round
            if restored_gate_retry and gate_retry_state is not None
            else 1
        )
        max_gate_rounds = self._gate_auto_fix_max_rounds(node)
        while True:
            gate_error = await self._evaluate_gates(
                node,
                task_id=task_id,
                node_dir=node_dir,
                workflow_inputs=workflow_inputs,
                resolved_inputs=resolved_inputs,
                outputs=outputs,
                variables=variables,
                on_stdout=stdout,
                on_stderr=stderr,
            )
            if not gate_error:
                if gate_retry_state is not None:
                    gate_retry_state.status = "succeeded"
                    gate_retry_state.last_error = None
                    await self._notify_gate_retry(
                        gate_retry_state,
                        on_gate_retry,
                    )
                self._snapshot_attempt(node_dir, attempt_round + (1 if had_prior_snapshot else 0))
                _finalize_trace_meta(result.exit_code)
                return WorkflowNodeStatus.SUCCEEDED, None

            session_id = session_ids.get(node_id)
            can_continue = bool(
                node["type"] == "agent"
                and adapter
                and session_id
                and self._supports_session_continue(adapter)
            )
            if not can_continue or max_gate_rounds <= 1:
                if gate_retry_state is not None:
                    gate_retry_state.status = "failed"
                    gate_retry_state.last_error = gate_error
                    await self._notify_gate_retry(
                        gate_retry_state,
                        on_gate_retry,
                    )
                self._snapshot_attempt(node_dir, attempt_round + (1 if had_prior_snapshot else 0))
                _finalize_trace_meta(result.exit_code)
                return WorkflowNodeStatus.FAILED, gate_error

            feedback_path = self._write_gate_failure_feedback(
                node=node,
                node_dir=node_dir,
                output_paths=local_outputs,
                remediation_round=attempt_round,
                gate_round=gate_round,
                error=gate_error,
            )
            if gate_round >= max_gate_rounds:
                if gate_retry_state is None:
                    gate_retry_state = GateRetryRuntimeState(
                        node_id=node_id,
                        current_round=gate_round,
                        max_rounds=max_gate_rounds,
                    )
                    gate_retry_states[node_id] = gate_retry_state
                gate_retry_state.status = "exhausted"
                gate_retry_state.last_error = gate_error
                gate_retry_state.feedback_path = feedback_path
                await self._notify_gate_retry(
                    gate_retry_state,
                    on_gate_retry,
                )
                self._snapshot_attempt(node_dir, attempt_round + (1 if had_prior_snapshot else 0))
                _finalize_trace_meta(result.exit_code)
                return WorkflowNodeStatus.FAILED, (
                    f"gate_auto_fix_exhausted: {gate_error}"
                )

            if gate_retry_state is None:
                gate_retry_state = GateRetryRuntimeState(
                    node_id=node_id,
                    current_round=gate_round + 1,
                    max_rounds=max_gate_rounds,
                )
                gate_retry_states[node_id] = gate_retry_state
            else:
                gate_retry_state.current_round = gate_round + 1
                gate_retry_state.max_rounds = max_gate_rounds
            gate_retry_state.status = "running"
            gate_retry_state.last_error = gate_error
            gate_retry_state.feedback_path = feedback_path
            await self._notify_gate_retry(
                gate_retry_state,
                on_gate_retry,
            )

            feedback = Path(feedback_path).read_text(encoding="utf-8")
            original_prompt = self._render(
                str(node.get("prompt") or ""),
                variables,
            )
            prompt = original_prompt + "\n\n---\n\n" + GATE_AUTO_FIX_PROMPT.format(
                feedback=feedback
            )
            (node_dir / "prompt.md").write_text(prompt, encoding="utf-8")
            try:
                result = await self._agent_executor.continue_session(
                    adapter,
                    session_id,
                    prompt,
                    task_id=task_id,
                    node_id=node_id,
                    working_dir=str(working_dir),
                    timeout=self._timeout(node),
                    output_paths=local_outputs,
                    options=agent.get("options") or {},
                    on_stdout=stdout,
                    on_stderr=stderr,
                    on_event=event,
                    on_protocol=protocol,
                    on_session=persist_session,
                    scenario_id=scenario_id,
                    runtime_config=runtime_config,
                )
            except asyncio.CancelledError:
                self._write_json(
                    gates_dir / "execution.json",
                    {"passed": False, "status": "cancelled"},
                )
                _finalize_trace_meta()
                return WorkflowNodeStatus.CANCELLED, "node execution cancelled"
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
                self._write_json(
                    gates_dir / "execution.json",
                    {
                        "passed": False,
                        "status": "failed",
                        "error": error,
                    },
                )
                gate_retry_state.status = "failed"
                gate_retry_state.last_error = error
                await self._notify_gate_retry(
                    gate_retry_state,
                    on_gate_retry,
                )
                _finalize_trace_meta(result.exit_code)
                return WorkflowNodeStatus.FAILED, error

            if result.session_id:
                await persist_session(result.session_id)
            execution_passed = result.status == NodeRunStatus.SUCCEEDED
            self._write_json(
                gates_dir / "execution.json",
                {
                    "passed": execution_passed,
                    "status": result.status.value,
                    "exit_code": result.exit_code,
                    "error": result.error,
                },
            )
            if result.status == NodeRunStatus.CANCELLED:
                _finalize_trace_meta(result.exit_code)
                return WorkflowNodeStatus.CANCELLED, result.error
            if result.status != NodeRunStatus.SUCCEEDED:
                error = result.error or result.status.value
                gate_retry_state.status = "failed"
                gate_retry_state.last_error = error
                await self._notify_gate_retry(
                    gate_retry_state,
                    on_gate_retry,
                )
                _finalize_trace_meta(result.exit_code)
                return WorkflowNodeStatus.FAILED, error
            gate_round += 1

    @staticmethod
    def _attempt_round_for(
        node_id: str,
        node_map: Mapping[str, Mapping[str, Any]],
        remediation_states: Mapping[str, RemediationRuntimeState],
    ) -> int:
        for controller_id, state in remediation_states.items():
            controller = node_map.get(controller_id) or {}
            remediation = controller.get("remediation") or {}
            back_to = str(remediation.get("back_to") or "")
            if not back_to:
                continue
            region = WorkflowCompiler._remediation_region(
                controller_id, back_to, node_map
            )
            if region and node_id in region:
                return state.current_round
        return 1

    @staticmethod
    def _remediation_feedback_for_node(
        node_id: str,
        remediation_states: Mapping[str, RemediationRuntimeState],
    ) -> str:
        for state in remediation_states.values():
            if state.feedback_path and node_id in state.region:
                return state.feedback_path
        return ""

    def _supports_session_continue(self, adapter: str) -> bool:
        supports = getattr(
            self._agent_executor,
            "supports_capability",
            None,
        )
        return bool(
            callable(supports)
            and supports(adapter, "session_continue")
        )

    @staticmethod
    def _gate_auto_fix_max_rounds(node: Mapping[str, Any]) -> int:
        auto_fix = ((node.get("gates") or {}).get("auto_fix") or {})
        return int(auto_fix.get("max_rounds", 3))

    @staticmethod
    async def _notify_gate_retry(
        state: GateRetryRuntimeState,
        callback: Optional[GateRetryCallback],
    ) -> None:
        await _notify(
            callback,
            {
                "node_id": state.node_id,
                "round": state.current_round,
                "max_rounds": state.max_rounds,
                "status": state.status,
                "error": state.last_error,
                "feedback_path": state.feedback_path,
            },
        )

    def _write_gate_failure_feedback(
        self,
        *,
        node: Mapping[str, Any],
        node_dir: Path,
        output_paths: Mapping[str, str],
        remediation_round: int,
        gate_round: int,
        error: str,
    ) -> str:
        attempt_dir = (
            node_dir
            / "attempts"
            / str(remediation_round)
            / "gate-attempts"
            / str(gate_round)
        )
        attempt_dir.mkdir(parents=True, exist_ok=True)
        prompt_path = node_dir / "prompt.md"
        if prompt_path.is_file():
            shutil.copy2(prompt_path, attempt_dir / "prompt.md")
        for name in ("outputs", "gates"):
            source = node_dir / name
            if not source.exists():
                continue
            destination = attempt_dir / name
            if destination.exists():
                shutil.rmtree(destination)
            shutil.copytree(source, destination)

        outputs = {
            str(name): self._feedback_artifact(
                output_paths.get(str(name)),
                spec,
            )
            for name, spec in (node.get("outputs") or {}).items()
        }
        feedback_path = attempt_dir / "gate-feedback.json"
        self._write_json(
            feedback_path,
            {
                "schema_version": 1,
                "node_id": str(node["id"]),
                "remediation_round": remediation_round,
                "gate_round": gate_round,
                "error": error,
                "execution": self._read_json_object(
                    node_dir / "gates" / "execution.json"
                ),
                "quick": self._read_json_object(
                    node_dir / "gates" / "quick.json"
                ),
                "model": self._read_json_object(
                    node_dir / "gates" / "model.json"
                ),
                "outputs": outputs,
            },
        )
        return str(feedback_path.resolve())

    @staticmethod
    def _restored_feedback_path(
        raw_path: Any,
        task_dir: Path,
    ) -> Optional[str]:
        if not raw_path:
            return None
        path = Path(str(raw_path)).expanduser()
        if not path.is_absolute():
            path = task_dir / path
        try:
            resolved = path.resolve()
            resolved.relative_to(task_dir)
        except (OSError, ValueError):
            return None
        return str(resolved) if resolved.is_file() else None

    @staticmethod
    def _snapshot_attempt(node_dir: Path, attempt_round: int) -> None:
        if attempt_round < 1:
            return
        attempt_dir = node_dir / "attempts" / str(attempt_round)
        attempt_dir.mkdir(parents=True, exist_ok=True)
        for name in (
            "prompt.md",
            "stdout.log",
            "stderr.log",
            "events.jsonl",
            "protocol.jsonl",
            "command.sh",
            "trace-meta.json",
        ):
            src = node_dir / name
            if src.exists():
                shutil.copy2(src, attempt_dir / name)
        for sub in ("outputs", "gates"):
            src = node_dir / sub
            if not src.exists():
                continue
            dst = attempt_dir / sub
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst)

    @staticmethod
    def _collect_pending_remediation(
        node_map: Mapping[str, Mapping[str, Any]],
        statuses: Mapping[str, WorkflowNodeStatus],
        remediation_states: Mapping[str, RemediationRuntimeState],
    ) -> List[str]:
        pending: List[str] = []
        for controller_id, state in remediation_states.items():
            if state.outcome is not None:
                continue
            if statuses.get(controller_id) != WorkflowNodeStatus.SUCCEEDED:
                continue
            pending.append(controller_id)
        return pending

    async def _apply_remediation_outcome(
        self,
        controller_id: str,
        *,
        node_map: Mapping[str, Mapping[str, Any]],
        statuses: Dict[str, WorkflowNodeStatus],
        errors: Dict[str, str],
        outputs: Mapping[str, Mapping[str, str]],
        task_dir: Path,
        remediation_states: Dict[str, RemediationRuntimeState],
        on_status: Optional[StatusCallback],
        on_remediation: Optional[RemediationCallback],
    ) -> None:
        controller = node_map[controller_id]
        state = remediation_states[controller_id]
        evaluation = self._evaluate_remediation(
            controller_id,
            controller,
            outputs=outputs,
            task_dir=task_dir,
        )
        state.last_verdict = evaluation.verdict
        state.outcome = evaluation.outcome
        if evaluation.error:
            errors[controller_id] = evaluation.error

        if evaluation.outcome == RemediationOutcome.SUCCEEDED:
            state.status = "succeeded"
            statuses[controller_id] = WorkflowNodeStatus.SUCCEEDED
        elif evaluation.outcome == RemediationOutcome.BLOCKED:
            state.status = "blocked"
            statuses[controller_id] = WorkflowNodeStatus.BLOCKED
        elif evaluation.outcome == RemediationOutcome.FAILED:
            state.status = "failed"
            statuses[controller_id] = WorkflowNodeStatus.FAILED
        elif evaluation.outcome == RemediationOutcome.REMEDIATE:
            if state.current_round < state.max_rounds:
                state.status = "running"
                state.feedback_path = self._write_remediation_feedback(
                    controller_id=controller_id,
                    controller=controller,
                    task_dir=task_dir,
                    output_paths=outputs.get(controller_id, {}),
                    attempt_round=state.current_round,
                    evaluation=evaluation,
                )
                self._reset_remediation_region(
                    controller_id=controller_id,
                    back_to=state.back_to,
                    node_map=node_map,
                    statuses=statuses,
                    errors=errors,
                )
                state.current_round += 1
                state.outcome = None
                statuses[controller_id] = WorkflowNodeStatus.PENDING
            else:
                state.status = "exhausted"
                statuses[controller_id] = WorkflowNodeStatus.FAILED
                if not errors.get(controller_id):
                    errors[controller_id] = "remediation_exhausted"

        await _notify(
            on_status,
            controller_id,
            statuses[controller_id],
            errors.get(controller_id),
        )
        await _notify(
            on_remediation,
            {
                "controller_node_id": controller_id,
                "back_to_node_id": state.back_to,
                "round": state.current_round,
                "max_rounds": state.max_rounds,
                "verdict": state.last_verdict,
                "status": state.status,
                "outcome": evaluation.outcome.value if evaluation.outcome else None,
                "feedback_path": state.feedback_path,
            },
        )

    def _evaluate_remediation(
        self,
        controller_id: str,
        controller: Mapping[str, Any],
        *,
        outputs: Mapping[str, Mapping[str, str]],
        task_dir: Path,
    ) -> RemediationEvaluation:
        remediation = controller.get("remediation") or {}
        decision = remediation.get("decision") or {}
        output_name = str(decision.get("output") or "")
        json_pointer = str(decision.get("json_pointer") or "")
        outcomes = decision.get("outcomes") or {}

        output_path_str = outputs.get(controller_id, {}).get(output_name, "")
        if not output_path_str:
            return RemediationEvaluation(
                outcome=RemediationOutcome.FAILED,
                verdict="",
                error="remediation_decision_invalid: missing decision output path",
            )
        output_path = Path(output_path_str)
        try:
            payload = json.loads(output_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return RemediationEvaluation(
                outcome=RemediationOutcome.FAILED,
                verdict="",
                error=f"remediation_decision_invalid: {exc}",
            )
        verdict = self._resolve_json_pointer(payload, json_pointer)
        if verdict is None:
            return RemediationEvaluation(
                outcome=RemediationOutcome.FAILED,
                verdict="",
                error=(
                    "remediation_decision_invalid: json_pointer "
                    f"{json_pointer!r} not found"
                ),
            )
        if isinstance(verdict, (dict, list)):
            return RemediationEvaluation(
                outcome=RemediationOutcome.FAILED,
                verdict=str(verdict),
                error=(
                    "remediation_decision_invalid: json_pointer must resolve to a "
                    "scalar"
                ),
            )
        verdict_str = str(verdict)
        for outcome_key in (
            RemediationOutcome.SUCCEEDED,
            RemediationOutcome.REMEDIATE,
            RemediationOutcome.BLOCKED,
            RemediationOutcome.FAILED,
        ):
            allowed = outcomes.get(outcome_key.value) or []
            if verdict_str in allowed:
                return RemediationEvaluation(
                    outcome=RemediationOutcome(outcome_key.value),
                    verdict=verdict_str,
                )
        return RemediationEvaluation(
            outcome=RemediationOutcome.FAILED,
            verdict=verdict_str,
            error=f"remediation_decision_invalid: unknown verdict {verdict_str!r}",
        )

    @staticmethod
    def _resolve_json_pointer(payload: Any, pointer: str) -> Any:
        if not pointer or not pointer.startswith("/"):
            return None
        current = payload
        for token in pointer.split("/")[1:]:
            if token == "":
                continue
            token = token.replace("~1", "/").replace("~0", "~")
            if isinstance(current, list):
                try:
                    index = int(token)
                except ValueError:
                    return None
                if index < 0 or index >= len(current):
                    return None
                current = current[index]
            elif isinstance(current, Mapping):
                if token not in current:
                    return None
                current = current[token]
            else:
                return None
        return current

    def _write_remediation_feedback(
        self,
        *,
        controller_id: str,
        controller: Mapping[str, Any],
        task_dir: Path,
        output_paths: Mapping[str, str],
        attempt_round: int,
        evaluation: RemediationEvaluation,
    ) -> str:
        attempt_dir = (
            task_dir
            / "nodes"
            / controller_id
            / "attempts"
            / str(attempt_round)
        )
        preconditions = self._read_json_object(
            attempt_dir / "gates" / "preconditions.json"
        )
        resolved_inputs = preconditions.get("inputs")
        if not isinstance(resolved_inputs, Mapping):
            resolved_inputs = {}

        inputs = {
            str(name): self._feedback_artifact(
                resolved_inputs.get(name),
                spec,
            )
            for name, spec in (controller.get("inputs") or {}).items()
        }
        outputs = {
            str(name): self._feedback_artifact(
                output_paths.get(str(name)),
                spec,
            )
            for name, spec in (controller.get("outputs") or {}).items()
        }
        path = attempt_dir / "remediation-feedback.json"
        self._write_json(
            path,
            {
                "schema_version": 1,
                "controller_node_id": controller_id,
                "round": attempt_round,
                "decision": dict(
                    (controller.get("remediation") or {}).get("decision") or {}
                ),
                "inputs": inputs,
                "outputs": outputs,
                "verdict": evaluation.verdict,
                "outcome": evaluation.outcome.value,
                "error": evaluation.error,
            },
        )
        return str(path.resolve())

    @staticmethod
    def _feedback_artifact(
        raw_path: Any,
        spec: Mapping[str, Any],
    ) -> dict[str, Any]:
        path_text = str(raw_path or "")
        artifact: dict[str, Any] = {
            "path": path_text,
            "type": str(spec.get("type") or "any"),
            "required": bool(spec.get("required", True)),
        }
        if not path_text:
            return artifact
        path = Path(path_text)
        if not path.is_file():
            return artifact
        try:
            size = path.stat().st_size
        except OSError as exc:
            artifact["content_error"] = str(exc)
            return artifact
        if size > REMEDIATION_FEEDBACK_MAX_BYTES:
            artifact["content_omitted"] = (
                f"file exceeds {REMEDIATION_FEEDBACK_MAX_BYTES} bytes"
            )
            return artifact
        artifact_type = artifact["type"]
        try:
            if artifact_type == "json":
                artifact["content"] = json.loads(
                    path.read_text(encoding="utf-8")
                )
            elif artifact_type == "text":
                artifact["content"] = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            artifact["content_error"] = str(exc)
        return artifact

    @staticmethod
    def _reset_remediation_region(
        *,
        controller_id: str,
        back_to: str,
        node_map: Mapping[str, Mapping[str, Any]],
        statuses: Dict[str, WorkflowNodeStatus],
        errors: Dict[str, str],
    ) -> None:
        region = WorkflowCompiler._remediation_region(
            controller_id, back_to, node_map
        )
        if not region:
            return
        for member_id in region:
            if member_id == back_to:
                statuses[member_id] = WorkflowNodeStatus.READY
            elif member_id == controller_id:
                statuses[member_id] = WorkflowNodeStatus.PENDING
            else:
                statuses[member_id] = WorkflowNodeStatus.PENDING
            errors.pop(member_id, None)

    def _resolve_inputs(
        self,
        node: Mapping[str, Any],
        task_dir: Path,
        workflow_inputs: Mapping[str, Any],
        outputs: Mapping[str, Mapping[str, str]],
        statuses: Mapping[str, WorkflowNodeStatus],
        *,
        remediation_states: Mapping[str, RemediationRuntimeState] = None,
    ) -> Dict[str, str]:
        remediation_states = remediation_states or {}
        remediation_feedback_path = self._remediation_feedback_for_node(
            str(node.get("id") or ""), remediation_states
        )
        # Mirror the guard in _execute_node: only the controller node and
        # nodes that explicitly declare a remediation_feedback input get
        # the path.
        if remediation_feedback_path and not node.get("remediation") and not any(
            "${remediation.feedback}" in str(spec.get("path") or "")
            for spec in (node.get("inputs") or {}).values()
        ):
            remediation_feedback_path = ""
        variables = {
            "workflow": {"inputs": dict(workflow_inputs)},
            "nodes": {
                node_id: {"outputs": dict(node_outputs)}
                for node_id, node_outputs in outputs.items()
            },
            "remediation": {"feedback": remediation_feedback_path},
        }
        resolved: Dict[str, str] = {}
        for name, spec in (node.get("inputs") or {}).items():
            raw_path = str(spec.get("path") or "")
            for reference in REFERENCE_RE.findall(raw_path):
                parts = reference.split(".")
                if (
                    len(parts) == 4
                    and parts[0] == "nodes"
                    and statuses.get(parts[1]) != WorkflowNodeStatus.SUCCEEDED
                ):
                    raise ValueError(
                        f"input {name}: upstream node {parts[1]} did not succeed"
                    )
            value = self._render(raw_path, variables)
            required = bool(spec.get("required", True))
            if not value:
                if required:
                    raise ValueError(f"input {name}: value is required")
                resolved[str(name)] = ""
                continue
            input_type = str(spec.get("type") or "any")
            path = Path(value).expanduser()
            if not path.is_absolute():
                path = (task_dir / path).resolve()
            if any(
                reference.startswith("nodes.")
                for reference in REFERENCE_RE.findall(raw_path)
            ):
                try:
                    path.resolve().relative_to(task_dir)
                except ValueError as exc:
                    raise ValueError(
                        f"input {name}: upstream output escapes task directory"
                    ) from exc
            if required:
                self._assert_input_type(name, path, input_type)
            elif path.exists():
                self._assert_input_type(name, path, input_type)
            resolved[str(name)] = str(path)
        return resolved

    @staticmethod
    def _assert_input_type(name: str, path: Path, input_type: str) -> None:
        if input_type == "glob":
            if not glob.glob(str(path)):
                raise ValueError(f"input {name}: glob has no matches: {path}")
        elif input_type in {"any", "path"}:
            if not path.exists():
                raise ValueError(f"input {name}: path does not exist: {path}")
        elif input_type == "directory":
            if not path.is_dir():
                raise ValueError(f"input {name}: directory does not exist: {path}")
        elif input_type in {"file", "json", "text"}:
            if not path.is_file():
                raise ValueError(f"input {name}: file does not exist: {path}")
            if input_type == "json":
                try:
                    json.loads(path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as exc:
                    raise ValueError(f"input {name}: invalid JSON: {path}") from exc

    @staticmethod
    def _resolve_output_paths(
        nodes: List[Mapping[str, Any]],
        task_dir: Path,
    ) -> Dict[str, Dict[str, str]]:
        result: Dict[str, Dict[str, str]] = {}
        for node in nodes:
            node_id = str(node["id"])
            result[node_id] = {}
            for name, spec in (node.get("outputs") or {}).items():
                raw = str(spec["path"]).replace("\\", "/")
                if "${" in raw:
                    raise ValueError(
                        f"node {node_id}: output path cannot contain runtime references"
                    )
                path = (task_dir / raw).resolve()
                try:
                    path.relative_to(task_dir)
                except ValueError as exc:
                    raise ValueError(
                        f"node {node_id}: output {name} escapes task directory"
                    ) from exc
                path.parent.mkdir(parents=True, exist_ok=True)
                result[node_id][str(name)] = str(path)
        return result

    @staticmethod
    def _clear_declared_outputs(output_paths: Mapping[str, str]) -> None:
        for raw_path in output_paths.values():
            path = Path(raw_path)
            if path.is_symlink() or path.is_file():
                path.unlink(missing_ok=True)
            elif path.is_dir():
                shutil.rmtree(path)
            path.parent.mkdir(parents=True, exist_ok=True)

    async def _evaluate_gates(
        self,
        node: Mapping[str, Any],
        *,
        task_id: str,
        node_dir: Path,
        workflow_inputs: Mapping[str, Any],
        resolved_inputs: Mapping[str, str],
        outputs: Mapping[str, Mapping[str, str]],
        variables: Mapping[str, Any],
        on_stdout,
        on_stderr,
    ) -> Optional[str]:
        node_id = str(node["id"])
        gates_dir = node_dir / "gates"
        results: List[dict[str, Any]] = []
        for name, spec in (node.get("outputs") or {}).items():
            if not spec.get("required", False):
                continue
            path = Path(outputs[node_id][name])
            try:
                path.resolve().relative_to(node_dir.parents[1])
                contained = True
            except ValueError:
                contained = False
            passed = contained and path.exists()
            results.append(
                {
                    "type": "required_output",
                    "output": name,
                    "path": str(path),
                    "passed": passed,
                    "detail": (
                        "required output exists inside task directory"
                        if passed
                        else "required output is missing or escapes task directory"
                    ),
                }
            )

        for gate in ((node.get("gates") or {}).get("quick") or []):
            gate_type = str(gate.get("type") or "")
            rendered = self._render(str(gate.get("path") or ""), variables)
            path = Path(rendered).expanduser()
            passed, detail = self._quick_gate(gate_type, path)
            results.append(
                {
                    "type": gate_type,
                    "path": str(path),
                    "passed": passed,
                    "detail": detail,
                }
            )

        quick_path = gates_dir / "quick.json"
        self._write_json(quick_path, {"results": results})
        failed = [item for item in results if not item["passed"]]
        if failed:
            return "quick gate failed: " + "; ".join(
                f"{item['type']}:{item.get('path')}" for item in failed
            )

        model_gate = (node.get("gates") or {}).get("model") or {}
        model_result_path = gates_dir / "model.json"
        if not model_gate.get("enabled", False):
            self._write_json(
                model_result_path,
                {"enabled": False, "passed": True, "status": "disabled"},
            )
            return None
        model_prompt = self._render(str(model_gate.get("prompt") or ""), variables)
        verdict_path = gates_dir / "model-verdict.json"
        verdict_path.unlink(missing_ok=True)
        model_prompt = (
            f"{model_prompt}\n\n"
            "Write a JSON object with boolean field `passed` and string field "
            f"`reason` to: {verdict_path}"
        )
        (gates_dir / "model-prompt.md").write_text(
            model_prompt,
            encoding="utf-8",
        )
        adapter = self._render(
            str(
                model_gate.get("adapter")
                or workflow_inputs.get("agent_adapter")
                or "opencode"
            ),
            variables,
        )
        result = await self._agent_executor.execute(
            adapter,
            None,
            model_prompt,
            resolved_inputs,
            {"verdict": str(verdict_path)},
            task_id=task_id,
            node_id=f"{node_id}-model-gate",
            working_dir=str(self._working_directory(workflow_inputs, node_dir)),
            authorized_external_paths=workflow_inputs,
            timeout=self._optional_float(model_gate.get("timeout")),
            options=(
                {"model": model_gate["model"]}
                if model_gate.get("model") and "${" not in str(model_gate["model"])
                else {}
            ),
            on_stdout=on_stdout,
            on_stderr=on_stderr,
        )
        if result.status != NodeRunStatus.SUCCEEDED:
            error = result.error or "model gate execution failed"
            self._write_json(
                model_result_path,
                {
                    "enabled": True,
                    "passed": False,
                    "status": result.status.value,
                    "error": error,
                },
            )
            return error
        try:
            verdict = json.loads(verdict_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            error = f"model gate verdict missing or invalid: {exc}"
            self._write_json(
                model_result_path,
                {
                    "enabled": True,
                    "passed": False,
                    "status": "invalid_verdict",
                    "error": error,
                },
            )
            return error
        if verdict.get("passed") is not True:
            error = f"model gate failed: {verdict.get('reason') or 'no reason'}"
            self._write_json(
                model_result_path,
                {
                    "enabled": True,
                    "passed": False,
                    "status": "rejected",
                    "verdict": verdict,
                    "error": error,
                },
            )
            return error
        self._write_json(
            model_result_path,
            {
                "enabled": True,
                "passed": True,
                "status": "accepted",
                "verdict": verdict,
            },
        )
        return None

    @staticmethod
    def _quick_gate(gate_type: str, path: Path) -> tuple[bool, str]:
        if gate_type == "file_exists":
            return path.is_file(), "file must exist"
        if gate_type == "directory_exists":
            return path.is_dir(), "directory must exist"
        if gate_type == "non_empty_file":
            return path.is_file() and path.stat().st_size > 0, "file must be non-empty"
        if gate_type == "glob":
            return bool(glob.glob(str(path))), "glob must match"
        if gate_type == "json_valid":
            try:
                json.loads(path.read_text(encoding="utf-8"))
                return True, "valid JSON"
            except (OSError, json.JSONDecodeError):
                return False, "file must contain valid JSON"
        return False, f"unknown quick gate type: {gate_type}"

    @staticmethod
    def _render(template: str, variables: Mapping[str, Any]) -> str:
        def replace(match) -> str:
            current: Any = variables
            reference = match.group(1)
            for part in reference.split("."):
                if not isinstance(current, Mapping) or part not in current:
                    raise ValueError(f"unresolved workflow reference: {reference}")
                current = current[part]
            return str(current)

        return REFERENCE_RE.sub(replace, template)

    @staticmethod
    def _working_directory(
        workflow_inputs: Mapping[str, Any],
        fallback: Path,
    ) -> Path:
        for name in ("target_project_path", "android_project_path", "working_dir"):
            value = workflow_inputs.get(name)
            if value and Path(str(value)).expanduser().is_dir():
                return Path(str(value)).expanduser().resolve()
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback

    @staticmethod
    def _collect_mcp_servers(
        adapter: Optional[str],
        working_dir: Path,
    ) -> list[dict[str, Any]]:
        """Collect MCP server names from agent config files.

        Reads both the global opencode config and the project-level
        .opencode/opencode.json to discover all MCP servers the agent
        will have access to during execution.
        """
        servers: list[dict[str, Any]] = []
        seen: set[str] = set()

        config_paths: list[Path] = []
        if adapter == "opencode":
            config_paths.append(
                Path.home() / ".config" / "opencode" / "opencode.json"
            )
            config_paths.append(working_dir / ".opencode" / "opencode.json")
        elif adapter == "deveco-coder":
            config_paths.append(
                Path.home() / ".config" / "deveco" / "deveco.jsonc"
            )
            config_paths.append(working_dir / ".deveco" / "deveco.jsonc")

        for config_path in config_paths:
            if not config_path.is_file():
                continue
            try:
                raw = config_path.read_text(encoding="utf-8")
                # Strip JSONC comments for deveco.jsonc
                if config_path.suffix == ".jsonc":
                    raw = re.sub(r"//.*?$", "", raw, flags=re.S)
                    raw = re.sub(r"/\*.*?\*/", "", raw, flags=re.S)
                    raw = re.sub(r",\s*([}\]])", r"\1", raw)
                config = json.loads(raw)
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(config, dict):
                continue
            mcp = config.get("mcp")
            if not isinstance(mcp, dict):
                continue
            for name, spec in mcp.items():
                if isinstance(name, str) and name not in seen:
                    seen.add(name)
                    enabled = True
                    if isinstance(spec, dict):
                        enabled = bool(spec.get("enabled", True))
                    servers.append({"name": name, "enabled": enabled})

        return servers

    @staticmethod
    def _append_line(path: Path, line: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(line)
            if not line.endswith("\n"):
                stream.write("\n")

    @staticmethod
    def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def _read_json_object(path: Path) -> Mapping[str, Any]:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return payload if isinstance(payload, Mapping) else {}

    @staticmethod
    def _optional_float(value: Any) -> Optional[float]:
        if value in (None, ""):
            return None
        return float(value)

    @classmethod
    def _timeout(cls, node: Mapping[str, Any]) -> Optional[float]:
        return cls._optional_float(node.get("timeout"))
