from __future__ import annotations
from typing import Optional, List, Dict, Any
import asyncio
import hashlib
import json
import logging
import os
import re
import shlex
import shutil
import stat
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid

from utils.safe_path import UnsafeAssetNameError, validate_path_segment
from utils.task_supervisor import TaskSupervisor
import yaml
from datetime import datetime
from pathlib import Path
from models.models import (
    TaskExecution, TaskRequest, CustomTaskRequest, TaskStatus, NodeStatus,
    Pipeline, PipelineNode, TaskSummary, StdoutLine, CodingAgentType, ProcessInfo,
)
from services.agent_runner import AgentRunner
from services.benchmark_score_service import BenchmarkScoreService
from services.environment_config_service import get_config_paths, get_platform_config
from services.hdc_service import HdcError, get_device_udid, install_hap, list_targets, resolve_hdc, select_device
from services.harmony_signing_service import HarmonySigningService
from services.functional_test_loop import FunctionalExecutionResult, FunctionalTestLoopService
from services.migrate_validate_loop import (
    MigrateValidateLoopService,
    ValidationGapIssue,
    ValidationGapReport,
    ValidationGapReportInvalid,
    ValidationGapReportMissing,
)
from services.node_boundary_service import NodeBoundaryService
from services.stdout_capture import StdoutCapture

logger = logging.getLogger(__name__)
KMP_SHARED_ASSET_PATH = AgentRunner.KMP_SHARED_ASSET_PATH

# D2C fidelity threshold: scores at or above this value skip the visual fix loop.
# Uses the denoised (清洗对比) total score from process_pair; the visual_score
# field is not considered for the loop decision.
FIDELITY_THRESHOLD = 90


class StaleSnapshotError(RuntimeError):
    """A persist was attempted with a revision older than the canonical disk file.

    Raised inside _persist_task's optimistic version check: the incoming
    task.revision must equal the disk revision (or the disk must have no
    canonical file yet). A stale in-memory snapshot must never overwrite a
    newer canonical state.
    """

    def __init__(self, task_id: str, incoming: int, disk: int):
        self.task_id = task_id
        self.incoming_revision = incoming
        self.disk_revision = disk
        super().__init__(
            f"Stale snapshot for {task_id}: incoming revision {incoming} "
            f"!= disk revision {disk}; refusing to overwrite canonical state"
        )


class CorruptCanonicalError(RuntimeError):
    """Canonical task.json exists but is unparseable.

    Raised by _read_disk_revision when the canonical file cannot be parsed.
    _persist_task must refuse to write — silently overwriting a corrupt
    canonical would lose data without diagnostic. The corrupt file is left
    in place for load_all_tasks/get_task to quarantine on the next read.
    """

    def __init__(self, task_id: str):
        self.task_id = task_id
        super().__init__(
            f"Canonical task.json for {task_id} is corrupt; refusing to overwrite"
        )


class PipelineService:
    FULL_KMP_SCENARIO_IDS = frozenset({
        "full-migration-android-to-kmp",
        "full-migration-android-to-kmp-validate-loop",
    })
    PRODUCT_KMP_SCENARIO_IDS = FULL_KMP_SCENARIO_IDS | {
        "incremental-android-to-kmp",
    }
    CONTRACT_ROUTE_AMENDMENT_FIELDS = frozenset({
        "selectedRoute",
        "alternativesChecked",
        "sdkEvidence",
        "implementationPlan",
        "runtimeChecks",
        "runtimeVerificationRequired",
        "blocker",
    })

    def __init__(
        self,
        data_dir: Path,
        task_supervisor: Optional[TaskSupervisor] = None,
        test_execution_service=None,
        agent_executor=None,
        command_runner=None,
    ):
        self._data_dir = data_dir
        self._data_dir.mkdir(parents=True, exist_ok=True)
        self._tasks: Dict[str, TaskExecution] = {}
        self._running_processes: Dict[str, ProcessInfo] = {}
        self._stdout_buffers: Dict[str, Dict[str, List[str]]] = {}
        self._ws_subscribers: Dict[str, list] = {}
        self._sse_queues: Dict[str, Dict[str, asyncio.Queue]] = {}
        self._migrate_validate_round_contexts: Dict[str, Dict[str, Any]] = {}
        self._migrate_validate_resume_round_offsets: Dict[str, int] = {}
        self._task_write_locks: Dict[str, threading.Lock] = {}
        self._task_write_locks_guard = threading.Lock()
        self._task_supervisor = task_supervisor or TaskSupervisor()
        self._test_execution_service = test_execution_service
        self._agent_executor = agent_executor
        self._command_runner = command_runner

    def set_task_supervisor(self, supervisor) -> None:
        """Inject the process-wide TaskSupervisor for background task tracking."""
        self._task_supervisor = supervisor

    @property
    def task_supervisor(self) -> TaskSupervisor:
        return self._task_supervisor

    def set_test_execution_service(self, service) -> None:
        self._test_execution_service = service

    @property
    def test_execution_service(self):
        if self._test_execution_service is None:
            raise RuntimeError("TestExecutionService is not configured")
        return self._test_execution_service

    def save_task(self, task: TaskExecution) -> None:
        """Compatibility facade for callers; Repository becomes owner in step 8."""
        self._persist_task(task)

    async def _spawn_managed_subprocess(
        self,
        task_id: str,
        name: str,
        owner: str,
        *command: str,
        node_id: Optional[str] = None,
        **kwargs,
    ) -> asyncio.subprocess.Process:
        spawn_task = asyncio.create_task(
            asyncio.create_subprocess_exec(*command, **kwargs)
        )
        try:
            process = await asyncio.shield(spawn_task)
        except asyncio.CancelledError:
            process = await spawn_task
            self.task_supervisor.register_pid(
                task_id,
                process.pid,
                node_id=node_id,
                name=name,
                owner=owner,
            )
            terminated = await self.task_supervisor.terminate_process(
                task_id,
                process.pid,
            )
            if not terminated and process.returncode is None:
                process.kill()
            await process.wait()
            raise
        self.task_supervisor.register_pid(
            task_id,
            process.pid,
            node_id=node_id,
            name=name,
            owner=owner,
        )
        return process

    @staticmethod
    def _task_kmp_artifact_root(task: TaskExecution) -> Path:
        base = Path(task.assets_output_path).expanduser() if task.assets_output_path else Path(task.target_project_path).expanduser()
        return base / ".a2c" / "kmp-migration"

    @staticmethod
    def _status_value(status: Any) -> str:
        return status.value if hasattr(status, "value") else str(status)

    @classmethod
    def _controlled_contract_route_amendment(
        cls,
        before_bytes: bytes,
        after_bytes: bytes,
        fix_request_path: Path,
    ) -> tuple[bool, dict[str, Any]]:
        """Allow a remediation node to revise only target-route decision fields.

        Source evidence, scope, behavior, slices, acceptance items and contract
        shards remain analysis-owned.  The exception exists because installed
        SDK evidence discovered during implementation can disprove an earlier
        Harmony route without requiring a full source-analysis rerun.
        """
        try:
            before = json.loads(before_bytes.decode("utf-8"))
            after = json.loads(after_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            return False, {"reason": f"invalid contract JSON: {exc}"}
        if not isinstance(before, dict) or not isinstance(after, dict):
            return False, {"reason": "contract root must remain a JSON object"}

        before_static = dict(before)
        after_static = dict(after)
        before_decisions_raw = before_static.pop("platformCapabilityDecisions", [])
        after_decisions_raw = after_static.pop("platformCapabilityDecisions", [])
        if before_static != after_static:
            return False, {
                "reason": "source/scope/acceptance contract facts changed outside platformCapabilityDecisions"
            }
        if not isinstance(before_decisions_raw, list) or not isinstance(after_decisions_raw, list):
            return False, {"reason": "platformCapabilityDecisions must remain an array"}

        def index_decisions(items: list[Any]) -> dict[str, dict[str, Any]] | None:
            indexed: dict[str, dict[str, Any]] = {}
            for item in items:
                if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                    return None
                decision_id = item["id"]
                if decision_id in indexed:
                    return None
                indexed[decision_id] = item
            return indexed

        before_decisions = index_decisions(before_decisions_raw)
        after_decisions = index_decisions(after_decisions_raw)
        if before_decisions is None or after_decisions is None:
            return False, {"reason": "platform decisions must retain unique string ids"}
        if set(before_decisions) != set(after_decisions):
            return False, {"reason": "platform decision ids cannot be added or removed"}

        changed: dict[str, list[str]] = {}
        for decision_id, before_decision in before_decisions.items():
            after_decision = after_decisions[decision_id]
            fields = sorted({
                key
                for key in set(before_decision) | set(after_decision)
                if before_decision.get(key) != after_decision.get(key)
            })
            if not fields:
                continue
            forbidden = sorted(set(fields) - cls.CONTRACT_ROUTE_AMENDMENT_FIELDS)
            if forbidden:
                return False, {
                    "reason": (
                        f"platform decision {decision_id} changed analysis-owned fields: "
                        + ", ".join(forbidden)
                    ),
                    "changedDecisionIds": sorted(changed),
                }
            changed[decision_id] = fields
        if not changed:
            return False, {"reason": "no semantic target-route decision change found"}

        try:
            fix_request = json.loads(fix_request_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return False, {"reason": f"missing or invalid remediation fix request: {exc}"}
        issues = fix_request.get("blockingIssues", []) if isinstance(fix_request, dict) else []
        if not isinstance(issues, list):
            return False, {"reason": "remediation fix request has no blockingIssues array"}
        issue_texts = [
            json.dumps(issue, ensure_ascii=False).lower()
            for issue in issues
            if isinstance(issue, dict)
        ]
        unauthorized = [
            decision_id
            for decision_id in changed
            if not any(
                decision_id.lower() in issue_text
                and any(token in issue_text for token in ("route", "selectedroute", "contract"))
                for issue_text in issue_texts
            )
        ]
        if unauthorized:
            return False, {
                "reason": "fix request does not authorize target-route revision for: "
                + ", ".join(sorted(unauthorized)),
                "changedDecisionIds": sorted(changed),
            }
        return True, {
            "reason": "validated remediation-scoped target-route amendment",
            "changedDecisionIds": sorted(changed),
            "changedFields": changed,
        }

    @staticmethod
    def _write_contract_amendment_audit(
        round_root: Path,
        *,
        node_id: str,
        contract_path: Path,
        before_bytes: bytes,
        after_bytes: bytes,
        accepted: bool,
        details: dict[str, Any],
    ) -> Path:
        path = round_root / (
            "contract_amendment.json" if accepted else "contract_amendment_rejected.json"
        )
        payload = {
            "schemaVersion": 1,
            "status": "accepted" if accepted else "restored",
            "nodeId": node_id,
            "contractPath": str(contract_path),
            "beforeSha256": hashlib.sha256(before_bytes).hexdigest(),
            "afterSha256": hashlib.sha256(after_bytes).hexdigest(),
            **details,
        }
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def _begin_migrate_validate_round(
        self,
        task_id: str,
        task: TaskExecution,
        round_root: Path,
        round_num: int,
        attempt_num: int,
        max_rounds: int,
        migrate_node: PipelineNode,
        validate_node: PipelineNode,
    ) -> None:
        round_root.mkdir(parents=True, exist_ok=True)
        started_at = datetime.now().astimezone().isoformat()
        context = {
            "round_root": round_root,
            "round": round_num,
            "attempt": attempt_num,
            "max_rounds": max_rounds,
            "started_at": started_at,
            "nodes": {
                "migrate": migrate_node,
                "validate": validate_node,
            },
            "logs": {
                migrate_node.id: round_root / "migrate.log",
                validate_node.id: round_root / "validate.log",
            },
        }
        self._migrate_validate_round_contexts[task_id] = context
        header = (
            f"=== migrate/validate loop round {round_num} "
            f"(attempt {attempt_num}/{max_rounds}) started {started_at} ==="
        )
        for log_path in context["logs"].values():
            try:
                with log_path.open("a", encoding="utf-8") as stream:
                    stream.write(f"{header}\n")
            except OSError:
                logger.warning("Failed to initialize loop log: %s", log_path, exc_info=True)
        self._write_migrate_validate_round_state(
            task_id,
            task,
            status="running",
            phase="migrate",
        )

    def _append_migrate_validate_round_log(
        self,
        task_id: str,
        node_id: str,
        line: str,
    ) -> None:
        context = self._migrate_validate_round_contexts.get(task_id)
        if not context:
            return
        log_path = context["logs"].get(node_id)
        if not log_path:
            return
        try:
            with log_path.open("a", encoding="utf-8") as stream:
                stream.write(line)
                if not line.endswith("\n"):
                    stream.write("\n")
        except OSError:
            # Log archival is diagnostic evidence and must not fail migration.
            logger.warning("Failed to append loop log: %s", log_path, exc_info=True)

    def _write_migrate_validate_round_state(
        self,
        task_id: str,
        task: TaskExecution,
        *,
        status: str,
        phase: str,
        **details: Any,
    ) -> None:
        context = self._migrate_validate_round_contexts.get(task_id)
        if not context:
            return
        context["phase"] = phase
        round_root: Path = context["round_root"]
        nodes: Dict[str, PipelineNode] = context["nodes"]
        updated_at = datetime.now().astimezone().isoformat()
        terminal_statuses = {
            "passed",
            "completed_with_unverified_runtime",
            "completed_with_remaining_gaps",
            "needs_migration_fix",
            "blocked",
            "deferred",
            "failed",
            "cancelled",
            "stopped",
            "exhausted",
        }
        payload = {
            "schemaVersion": 1,
            "taskId": task.id,
            "scenarioId": task.scenario_id,
            "round": context["round"],
            "attempt": context["attempt"],
            "maxRounds": context["max_rounds"],
            "status": status,
            "phase": phase,
            "startedAt": context["started_at"],
            "updatedAt": updated_at,
            "endedAt": updated_at if status in terminal_statuses else None,
            "roundDirectory": str(round_root),
            "nodes": {
                role: {
                    "id": node.id,
                    "status": self._status_value(node.status),
                    "error": node.error_message,
                    "log": f"{role}.log",
                }
                for role, node in nodes.items()
            },
            "artifacts": {
                "migrationFixRequest": "migration_fix_request.json",
                "contractAmendment": "contract_amendment.json",
                "contractAmendmentRejected": "contract_amendment_rejected.json",
                "codeChangeEvidence": "code_change_evidence.json",
                "validationGapReport": "validation_gap_report.json",
                "validationGapMarkdown": "validation_gap_report.md",
            },
        }
        payload.update({key: value for key, value in details.items() if value is not None})
        state_path = round_root / "round-state.json"
        temp_path = round_root / f".round-state.{os.getpid()}.tmp"
        try:
            temp_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            os.replace(temp_path, state_path)
        except OSError:
            logger.warning("Failed to persist loop round state: %s", state_path, exc_info=True)
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass

    def _finish_migrate_validate_round_context(self, task_id: str) -> None:
        self._migrate_validate_round_contexts.pop(task_id, None)

    def _cleanup_failed_task(self, task_id: str) -> None:
        """Remove all traces of a brand-new task whose creation failed.

        Safe only for task IDs that have never been committed to runtime
        dictionaries — it does not check running state or try to stop
        processes. Called from create_task/create_custom_task exception
        paths to prevent ghost entries.
        """
        task_dir = self._task_dir(task_id)
        if task_dir.exists():
            shutil.rmtree(task_dir, ignore_errors=True)
        self._legacy_task_json_path(task_id).unlink(missing_ok=True)
        self._tasks.pop(task_id, None)
        self._stdout_buffers.pop(task_id, None)
        self._sse_queues.pop(task_id, None)
        self._ws_subscribers.pop(task_id, None)
        self._migrate_validate_round_contexts.pop(task_id, None)
        self._migrate_validate_resume_round_offsets.pop(task_id, None)
        with self._task_write_locks_guard:
            self._task_write_locks.pop(task_id, None)

    def create_task(self, request: TaskRequest, scenario_service) -> TaskExecution:
        scenario = scenario_service.get_scenario(request.scenario_id)
        if not scenario:
            raise ValueError(f"Scenario {request.scenario_id} not found")
        task_id = f"task-{uuid.uuid4().hex[:8]}"
        if request.selected_nodes is not None and len(request.selected_nodes) > 0:
            selected_set = set(request.selected_nodes)
            filtered_nodes = [self._deep_copy_node(n) for n in scenario.pipeline.nodes if n.id in selected_set]
        else:
            filtered_nodes = [self._deep_copy_node(n) for n in scenario.pipeline.nodes]
        pipeline = Pipeline(
            nodes=filtered_nodes,
            custom=scenario.pipeline.custom,
            available_skills=scenario.pipeline.available_skills,
            available_subagents=scenario.pipeline.available_subagents,
        )
        workspace_path = None
        if request.scenario_id in ("eval-ui-fidelity", "d2c-figma-to-arkui") and request.custom_prompt:
            for line in request.custom_prompt.splitlines():
                line = line.strip()
                if line.startswith("WORKSPACE_PATH:"):
                    workspace_path = line.split(":", 1)[1].strip()
                    break

        task_output_path = str(self._task_dir(task_id) / "workspace")

        task = TaskExecution(
            id=task_id,
            scenario_id=request.scenario_id,
            scenario_name=scenario.name,
            pipeline=pipeline,
            android_project_path=request.android_project_path,
            target_project_path=request.target_project_path,
            assets_output_path=task_output_path,
            report_output_path=request.report_output_path,
            single_test_case=request.single_test_case,
            batch_test_cases=request.batch_test_cases,
            device_sn=request.device_sn,
            max_rounds_review=request.max_rounds_review,
            max_rounds_test=request.max_rounds_test,
            skip_test=request.skip_test,
            coding_agent_type=request.coding_agent_type,
            custom_prompt=request.custom_prompt,
            report_language=request.report_language,
        )
        self._validate_task_paths(task)
        try:
            self._persist_task(task)
            if workspace_path:
                self._init_fidelity_workspace(task, workspace_path)
        except BaseException:
            self._cleanup_failed_task(task_id)
            raise
        self._tasks[task_id] = task
        self._stdout_buffers[task_id] = {}
        self._sse_queues[task_id] = {}
        return task

    def create_custom_task(self, request: CustomTaskRequest) -> TaskExecution:
        task_id = f"task-{uuid.uuid4().hex[:8]}"
        pipeline = Pipeline(
            nodes=[self._deep_copy_node(n) for n in request.nodes],
            custom=True,
        )
        task_output_path = str(self._task_dir(task_id) / "workspace")

        task = TaskExecution(
            id=task_id,
            scenario_id="custom-orchestrate",
            scenario_name="自定义编排",
            pipeline=pipeline,
            android_project_path=request.android_project_path,
            target_project_path=request.target_project_path,
            assets_output_path=task_output_path,
            coding_agent_type=request.coding_agent_type,
            custom_prompt=request.custom_prompt,
            report_language=request.report_language,
        )
        self._validate_task_paths(task)
        try:
            self._persist_task(task)
        except BaseException:
            self._cleanup_failed_task(task_id)
            raise
        self._tasks[task_id] = task
        self._stdout_buffers[task_id] = {}
        self._sse_queues[task_id] = {}
        return task

    def _deep_copy_node(self, node: PipelineNode) -> PipelineNode:
        return PipelineNode(
            id=node.id,
            name=node.name,
            skill=node.skill,
            subagent_type=node.subagent_type,
            description=node.description,
            execution_mode=node.execution_mode,
            is_loop=node.is_loop,
            max_rounds=node.max_rounds,
            sub_nodes=[self._deep_copy_node(sn) for sn in node.sub_nodes],
            depends_on=list(node.depends_on) if node.depends_on else [],
            loop_back_to=node.loop_back_to,
            loop_label=node.loop_label,
        )

    @staticmethod
    def _line_mentions_parallel_execution(line: str) -> bool:
        lowered = line.lower()
        return "parallel" in lowered or "并行" in line or "同时" in line

    @staticmethod
    def _node_has_only_activation_markers(node: PipelineNode) -> bool:
        meaningful_lines = [line.strip() for line in node.stdout_lines if line.strip()]
        if not meaningful_lines:
            return True
        return all("[SKILL:" in line for line in meaningful_lines)

    @staticmethod
    def _natural_step_context_matches(step_num: int, line: str) -> bool:
        context_by_step = {
            1: ("scope-bind", "scope binding", "功能范围", "范围选择", "源码绑定"),
            2: ("diff analysis", "scoped diff", "phase 1", "差异分析", "源码分析"),
            3: ("incremental migration", "migration implementation", "migration is complete", "增量迁移", "迁移实现"),
            4: ("scoped validation", "fast validation", "validation", "fidelity audit", "hap packaging", "代码验证"),
            5: ("testcase", "test case", "test_intents", "测试用例"),
            6: ("test execution", "自动化测试"),
            7: ("report", "报告"),
        }
        return any(keyword in line for keyword in context_by_step.get(step_num, ()))

    @classmethod
    def _infer_natural_language_step_node(
        cls,
        line: str,
        skill_to_node: Dict[str, PipelineNode],
    ) -> Optional[PipelineNode]:
        normalized = line.lower()
        matches = list(re.finditer(r"(?:\bstep|步骤)\s*(\d+)", normalized))
        if not matches:
            return None

        node_keys_by_step = {
            1: ("scope-bind",),
            2: ("android-project-analyst-team", "diff-analyze", "analyze", "phase1-analyze"),
            3: ("android-to-kmp-migrator-team", "incremental-migrate", "migrate", "phase2-migrate"),
            4: ("kmp-test-validator-team", "validate", "phase3-validate"),
            5: ("testcase-gen", "test-design", "testcase-design", "generate-tests"),
            6: ("test-execution",),
            7: ("report", "phase4-report"),
        }
        for match in reversed(matches):
            step_num = int(match.group(1))
            if not cls._natural_step_context_matches(step_num, normalized):
                continue
            for key in node_keys_by_step.get(step_num, ()):
                node = skill_to_node.get(key)
                if node:
                    return node
        return None

    @staticmethod
    def _is_validate_node(node: PipelineNode) -> bool:
        return node.id in {"validate", "phase3-validate"} or node.skill == "kmp-test-validator-team"

    @classmethod
    def _find_validate_node(cls, nodes: List[PipelineNode]) -> Optional[PipelineNode]:
        for node in nodes:
            if cls._is_validate_node(node):
                return node
            if node.is_loop:
                found = cls._find_validate_node(node.sub_nodes)
                if found:
                    return found
        return None

    @staticmethod
    def _has_current_harmony_hap(target_root: Path, task_started_at: Optional[float]) -> bool:
        return bool(PipelineService._current_harmony_haps(target_root, task_started_at))

    @staticmethod
    def _current_harmony_haps(target_root: Path, task_started_at: Optional[float]) -> List[Path]:
        harmony_root = target_root / "harmonyApp"
        if not harmony_root.is_dir():
            return []
        min_mtime = (task_started_at or 0) - 1
        haps: List[Path] = []
        for path in harmony_root.rglob("*.hap"):
            if not path.is_file():
                continue
            lower_name = path.name.lower()
            if "signed" not in lower_name or "unsigned" in lower_name:
                continue
            rel_parts = {part.lower() for part in path.relative_to(harmony_root).parts}
            if "build" not in rel_parts or "outputs" not in rel_parts:
                continue
            if path.stat().st_mtime >= min_mtime:
                haps.append(path)
        return haps

    @staticmethod
    def _harmony_compose_resource_gate_failure(target_root: Path) -> Optional[str]:
        raw_compose_resources = (
            target_root
            / "harmonyApp/entry/src/main/resources/rawfile/composeResources"
        )
        if not raw_compose_resources.is_dir():
            return None

        source_xml = sorted(
            path
            for path in raw_compose_resources.rglob("*.xml")
            if path.is_file() and "values" in path.relative_to(raw_compose_resources).parts
        )
        compiled_cvr = sorted(path for path in raw_compose_resources.rglob("*.cvr") if path.is_file())
        source_value_resources = list(
            (target_root / "composeApp/src/commonMain/composeResources").glob("**/values/*.xml")
        )
        if not source_xml and (not source_value_resources or compiled_cvr):
            return None

        xml_detail = ", ".join(
            path.relative_to(target_root).as_posix() for path in source_xml[:5]
        ) or "none"
        return (
            "HarmonyOS Compose resource gate failed: publish output contains source .xml value "
            f"resources or is missing compiled .cvr resources (xml={xml_detail}, cvr_count={len(compiled_cvr)}). "
            "Make publish*BinariesToHarmonyApp depend on prepareComposeResourcesTaskForCommonMain "
            "and copy build/generated/compose/resourceGenerator/preparedResources/commonMain/composeResources."
        )

    @classmethod
    def _harmony_hap_packaging_gate_failure(cls, task: TaskExecution) -> Optional[str]:
        if not task.scenario_id or "kmp" not in task.scenario_id:
            return None
        if cls._find_validate_node(task.pipeline.nodes) is None:
            return None

        target_root = Path(task.target_project_path).expanduser()
        if not (target_root / "harmonyApp").is_dir():
            return None

        task_started_at = task.started_at.timestamp() if task.started_at else task.created_at.timestamp()
        if cls._has_current_harmony_hap(target_root, task_started_at):
            return None

        return (
            "HarmonyOS HAP packaging gate failed: target contains harmonyApp but no current .hap "
            "was generated after this task started. Incremental KMP validation must run the "
            "HarmonyOS publish/HAP packaging path or fail as BLOCKED with the exact missing prerequisite; "
            "SKIPPED_WITH_REASON is not accepted for this gate."
        )

    async def start_task(self, task_id: str):
        task = self._tasks.get(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")
        if task.status == TaskStatus.RUNNING:
            return
        task.status = TaskStatus.RUNNING
        task.started_at = datetime.now()
        await self._persist_task_async(task)
        await self._broadcast_ws(task_id, {"type": "task_started", "task_id": task_id})
        self.task_supervisor.submit(
            task_id, lambda: self._run_pipeline_e2e(task_id),
            node_id="pipeline", name="_run_pipeline_e2e", owner="pipeline",
        )

    def _reset_node_for_resume(self, task_id: str, node: PipelineNode):
        node.status = NodeStatus.PENDING
        node.started_at = None
        node.ended_at = None
        node.duration_seconds = None
        node.error_message = None
        node.current_round = 0
        node.stdout_lines = []
        self._stdout_buffers.setdefault(task_id, {})[node.id] = []
        self._sse_queues.setdefault(task_id, {})[node.id] = asyncio.Queue()

    def _top_level_resume_nodes(self, task: TaskExecution) -> List[PipelineNode]:
        nodes = task.pipeline.nodes
        failed_index = next((i for i, node in enumerate(nodes) if node.status == NodeStatus.FAILED), None)
        if failed_index is None:
            for i, node in enumerate(nodes):
                if node.is_loop and any(sn.status == NodeStatus.FAILED for sn in node.sub_nodes):
                    failed_index = i
                    break
        if failed_index is None:
            failed_index = next(
                (
                    i
                    for i, node in enumerate(nodes)
                    if node.status in (NodeStatus.PENDING, NodeStatus.IN_PROGRESS)
                    or (node.is_loop and any(sn.status in (NodeStatus.PENDING, NodeStatus.IN_PROGRESS) for sn in node.sub_nodes))
                ),
                None,
            )
        if failed_index is None:
            return []
        return nodes[failed_index:]

    def _prepare_migrate_validate_resume(
        self,
        task: TaskExecution,
        resume_nodes: List[PipelineNode],
    ) -> List[PipelineNode]:
        if not resume_nodes:
            return resume_nodes

        # A server restart or agent-stream failure can leave the migrate node
        # as the first failed node in an already-created remediation round.
        # Reuse that round and its fix request instead of falling back to round
        # 1 (or incorrectly consuming a new round).
        first_node = resume_nodes[0]
        validate_after_migrate = next(
            (
                node
                for node in task.pipeline.nodes
                if self._is_validate_node(node)
                and (node.loop_back_to or "").strip() == first_node.id
            ),
            None,
        )
        if validate_after_migrate is not None:
            artifact_root = self._task_kmp_artifact_root(task)
            latest_round = self._latest_migrate_validate_round(artifact_root)
            if latest_round > 0:
                loop_service = MigrateValidateLoopService(report_language=task.report_language)
                round_root = loop_service.round_root(artifact_root, latest_round)
                round_state_path = round_root / "round-state.json"
                fix_request_path = round_root / "migration_fix_request.json"
                try:
                    round_state = json.loads(round_state_path.read_text(encoding="utf-8"))
                except (OSError, ValueError, TypeError):
                    round_state = {}
                if (
                    fix_request_path.is_file()
                    and str(round_state.get("phase") or "").strip().lower() == "migrate"
                    and str(round_state.get("status") or "").strip().lower()
                    in {"running", "failed", "cancelled"}
                ):
                    self._migrate_validate_resume_round_offsets[task.id] = max(
                        0, latest_round - 1
                    )
                    migrate_index = task.pipeline.nodes.index(first_node)
                    return task.pipeline.nodes[migrate_index:]

        validate_node = resume_nodes[0]
        migrate_id = (validate_node.loop_back_to or "").strip()
        if not migrate_id or not self._is_validate_node(validate_node):
            return resume_nodes

        nodes = task.pipeline.nodes
        migrate_index = next(
            (
                index
                for index, node in enumerate(nodes)
                if node.id == migrate_id
                and (
                    node.skill == "android-to-kmp-migrator-team"
                    or node.id in {"migrate", "incremental-migrate"}
                )
            ),
            None,
        )
        validate_index = next(
            (index for index, node in enumerate(nodes) if node.id == validate_node.id),
            None,
        )
        if migrate_index is None or validate_index is None or migrate_index >= validate_index:
            return resume_nodes

        artifact_root = self._task_kmp_artifact_root(task)
        latest_round = self._latest_migrate_validate_round(artifact_root)
        if latest_round <= 0:
            return nodes[migrate_index:]

        loop_service = MigrateValidateLoopService(report_language=task.report_language)
        round_root = loop_service.round_root(artifact_root, latest_round)
        try:
            report = loop_service.load_gap_report(round_root)
        except (ValidationGapReportMissing, ValidationGapReportInvalid):
            return resume_nodes

        failure_detail = validate_node.error_message or ""
        if (
            "HarmonyOS HAP packaging gate failed" in failure_detail
            and not loop_service.is_external_environment_failure(failure_detail)
        ):
            packaging_issue = ValidationGapIssue(
                id=f"hap-packaging-round-{latest_round}",
                type="hap_packaging_failure",
                severity="blocker",
                contractRef="HarmonyOS current HAP gate",
                evidence=failure_detail,
                expected="OHOS compilation succeeds and produces a current HAP",
                actual="HarmonyOS HAP packaging failed because target packaging configuration is invalid",
                suggestedFixScope=["harmonyApp/entry/src/main/module.json5"],
                rerunRequired=[migrate_id, validate_node.id, "hap-packaging"],
                responsibleLayer="target packaging",
            )
            report = report.model_copy(
                update={
                    "verdict": "NEEDS_MIGRATION_FIX",
                    "blockingIssues": loop_service._dedupe_issues(
                        [*report.blockingIssues, packaging_issue]
                    ),
                }
            )
            loop_service.write_gap_report_artifacts(report, round_root)

        if not loop_service.repairable_issues(report):
            return resume_nodes

        next_round_root = loop_service.round_root(artifact_root, latest_round + 1)
        loop_service.write_fix_request(report, next_round_root)
        self._migrate_validate_resume_round_offsets[task.id] = latest_round
        return nodes[migrate_index:]

    def _recover_one_round_ahead_validation_report(self, task: TaskExecution) -> bool:
        validate_node = self._find_validate_node(task.pipeline.nodes)
        if (
            validate_node is None
            or validate_node.status != NodeStatus.FAILED
            or "validation_gap_report_invalid" not in (validate_node.error_message or "")
        ):
            return False
        match = re.search(r"round-(\d+)/validation_gap_report\.json", validate_node.error_message or "")
        if not match:
            return False
        expected_round = int(match.group(1))
        artifact_root = self._task_kmp_artifact_root(task)
        loop_service = MigrateValidateLoopService(report_language=task.report_language)
        expected_root = loop_service.round_root(artifact_root, expected_round)
        candidate_root = loop_service.round_root(artifact_root, expected_round + 1)
        if (expected_root / "validation_gap_report.json").exists():
            return False
        try:
            report = loop_service.load_gap_report(candidate_root)
        except (ValidationGapReportMissing, ValidationGapReportInvalid):
            return False
        if report.verdict.strip().upper() != "PASSED" or report.blockingIssues:
            return False
        validation_report = candidate_root / "validation_report.json"
        if not validation_report.is_file():
            return False

        normalized = report.model_copy(update={"round": expected_round})
        loop_service.write_gap_report_artifacts(normalized, expected_root)
        shutil.copy2(validation_report, expected_root / "validation_report.json")
        validate_node.status = NodeStatus.COMPLETED
        validate_node.error_message = None
        validate_node.ended_at = datetime.now()
        validate_node.display_round = max(0, expected_round - 1)
        return True

    async def resume_from_failed(self, task_id: str):
        task = self._tasks.get(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")
        if task.status == TaskStatus.RUNNING:
            raise ValueError("Task is already running")
        if task.status not in (TaskStatus.FAILED, TaskStatus.CANCELLED):
            raise ValueError("Only failed or cancelled tasks can resume from an incomplete node")

        self._recover_one_round_ahead_validation_report(task)
        resume_nodes = self._top_level_resume_nodes(task)
        if not resume_nodes:
            raise ValueError("No failed node to resume from")
        resume_nodes = self._prepare_migrate_validate_resume(task, resume_nodes)

        for node in resume_nodes:
            self._reset_node_for_resume(task_id, node)
            if node.is_loop:
                for sub_node in node.sub_nodes:
                    self._reset_node_for_resume(task_id, sub_node)

        task.status = TaskStatus.RUNNING
        task.ended_at = None
        await self._persist_task_async(task)
        await self._broadcast_ws(task_id, {
            "type": "task_started",
            "task_id": task_id,
            "resume_from_node_id": resume_nodes[0].id,
        })
        for node in resume_nodes:
            await self._broadcast_ws(task_id, {
                "type": "node_status_changed",
                "task_id": task_id,
                "node_id": node.id,
                "status": node.status.value,
            })
            if node.is_loop:
                for sub_node in node.sub_nodes:
                    await self._broadcast_ws(task_id, {
                        "type": "node_status_changed",
                        "task_id": task_id,
                        "node_id": sub_node.id,
                        "status": sub_node.status.value,
                    })

        self.task_supervisor.submit(
            task_id, lambda: self._run_pipeline_e2e(task_id, resume_nodes=resume_nodes),
            node_id="pipeline", name="_run_pipeline_e2e_resume", owner="pipeline",
        )

    async def continue_functional_loop_from_report(
        self, task_id: str, reports_dir: Path, test_execution_service,
    ) -> None:
        task = self._tasks.get(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")
        reports_dir = reports_dir.resolve()
        task_root = (Path(task.assets_output_path).expanduser() if task.assets_output_path
                     else Path(task.target_project_path) / "test_pipeline_outputs" / task_id).resolve()
        if task_root not in reports_dir.parents:
            raise ValueError("Historical report must belong to this task")
        result = FunctionalTestLoopService().evaluate_execution(reports_dir, 0)
        if result.status != "FUNCTIONAL_FAILURE":
            raise ValueError(f"Historical report cannot enter remediation loop: {result.status}")
        _, flat_nodes = self._build_skill_node_map(task.pipeline.nodes)
        migrate_node = next((node for node in flat_nodes if node.id == "incremental-migrate"), None)
        validate_node = self._find_validate_node(flat_nodes)
        test_node = next((node for node in flat_nodes if node.id == "test-execution"), None)
        if not migrate_node or not validate_node or not test_node:
            raise ValueError("Functional remediation nodes are missing")

        task.status = TaskStatus.RUNNING
        task.ended_at = None
        self._reset_node_for_resume(task_id, test_node)
        passed_count = sum(
            1 for case in result.cases if str(case.get("status") or "").upper() == "PASS"
        )
        unknown_count = len(result.cases) - passed_count - len(result.failed_case_ids)
        historical_lines = [
            f"[INFO] 使用历史测试报告继续功能修复循环: {reports_dir.name.replace('_', ' ')}",
            f"[INFO] 已加载 {len(result.cases)} 条结果：{passed_count} PASS / "
            f"{len(result.failed_case_ids)} FAIL / {unknown_count} UNKNOWN",
            f"[INFO] 失败用例: {', '.join(result.failed_case_ids)}",
            "[INFO] 历史测试结论：FAILED，进入功能修复循环",
        ]
        test_node.stdout_lines.extend(historical_lines)
        self._stdout_buffers[task_id][test_node.id].extend(historical_lines)
        await self._persist_task_async(task)
        runner = AgentRunner(
            coding_agent_type=task.coding_agent_type,
            report_language=task.report_language,
        )

        async def run() -> None:
            try:
                passed = await self._run_functional_test_remediation_loop(
                    task_id, task, test_execution_service, runner, migrate_node, validate_node,
                    max_rounds=3, prompt_override=task.custom_prompt,
                    initial_result=result.model_dump(),
                )
                if not passed:
                    return
                report_node = next((node for node in flat_nodes if node.id == "report"), None)
                if report_node and report_node.status != NodeStatus.COMPLETED:
                    await self._complete_node(task_id, task, report_node, NodeStatus.COMPLETED)
                task.status = TaskStatus.COMPLETED
                task.ended_at = datetime.now()
                await self._persist_task_async(task)
                await self._broadcast_ws(task_id, {"type": "task_completed", "task_id": task_id})
            except Exception:
                task.status = TaskStatus.FAILED
                task.ended_at = datetime.now()
                await self._persist_task_async(task)
                await self._broadcast_ws(task_id, {"type": "task_failed", "task_id": task_id})
        self.task_supervisor.submit(
            task_id, lambda: run(),
            node_id="pipeline", name="continue_functional_loop", owner="pipeline",
        )

    # ------------------------------------------------------------------ #
    # DAG stage computation — topology sort for parallel scheduling
    # ------------------------------------------------------------------ #

    def _has_depends_on(self, nodes: List[PipelineNode]) -> bool:
        """Check if any node in the list has explicit depends_on declarations."""
        return any(getattr(n, "depends_on", None) for n in nodes)

    def _compute_stages(self, nodes: List[PipelineNode]) -> List[List[PipelineNode]]:
        """Topology-sort nodes into stages based on depends_on.

        Nodes with no depends_on are placed in the same stage as their list
        predecessor (backward-compatible serial behavior).

        Returns a list of stages, where each stage is a list of nodes that
        can execute in parallel.
        """
        if not self._has_depends_on(nodes):
            # No explicit dependencies — fall back to fully serial (one node per stage)
            return [[n] for n in nodes]

        # Build node map (including sub_nodes for loop containers)
        node_map: Dict[str, PipelineNode] = {}
        for node in nodes:
            node_map[node.id] = node
            if node.is_loop:
                for sn in node.sub_nodes:
                    node_map[sn.id] = sn

        completed: set = set()
        stages: List[List[PipelineNode]] = []
        remaining = list(nodes)

        while remaining:
            # Nodes whose ALL depends_on are satisfied (or have no depends_on
            # but we're in DAG mode — they go in the first stage)
            stage = []
            for n in remaining:
                deps = getattr(n, "depends_on", None) or []
                # All deps must be in completed set
                if all(d in completed for d in deps):
                    stage.append(n)

            if not stage:
                # Circular dependency detected — fall back to serial for remaining
                stage = [remaining[0]]

            stages.append(stage)
            for n in stage:
                completed.add(n.id)
                try:
                    remaining.remove(n)
                except ValueError:
                    pass

        return stages

    def _compute_deferred_nodes(self, nodes: List[PipelineNode], direct_ids: set) -> set:
        """Return IDs of non-direct nodes that depend (directly or transitively)
        on a direct node.  These nodes must be executed *after* the direct
        nodes finish, not in the main E2E stage loop.
        """
        if not direct_ids:
            return set()

        deferred = set()
        # Build reverse dependency map: for each node, which nodes depend on it
        dependents: Dict[str, List[str]] = {}
        for node in nodes:
            for dep_id in (node.depends_on or []):
                dependents.setdefault(dep_id, []).append(node.id)

        # BFS from each direct node to find all transitive dependents
        queue = list(direct_ids)
        while queue:
            current = queue.pop(0)
            for child_id in dependents.get(current, []):
                if child_id not in direct_ids and child_id not in deferred:
                    deferred.add(child_id)
                    queue.append(child_id)
        return deferred

    # ------------------------------------------------------------------ #
    # E2E pipeline execution — single opencode process, stdout-parsed progress
    # ------------------------------------------------------------------ #

    def _build_skill_node_map(self, nodes: list) -> tuple[dict, list]:
        """Build skill→node mapping and flattened node list from pipeline nodes.

        Maps both skill names AND node IDs so that nodes without skills
        (e.g. e2e-case-run, e2e-report) can also be activated.
        """
        skill_to_node = {}
        flat_nodes = []
        for node in nodes:
            if node.is_loop and node.sub_nodes:
                for sn in node.sub_nodes:
                    flat_nodes.append(sn)
                    if sn.skill:
                        skill_to_node[sn.skill] = sn
                    # Also map by node ID for skill-less nodes
                    skill_to_node[sn.id] = sn
            else:
                flat_nodes.append(node)
                if node.skill:
                    skill_to_node[node.skill] = node
                # Also map by node ID for skill-less nodes
                skill_to_node[node.id] = node
        return skill_to_node, flat_nodes

    async def _complete_node(self, task_id: str, task: TaskExecution, node, status: NodeStatus, error: Optional[str] = None):
        """Mark a node as completed/failed and broadcast the change."""
        node.status = status
        node.ended_at = datetime.now()
        if node.started_at and node.ended_at:
            node.duration_seconds = (node.ended_at - node.started_at).total_seconds()
        if error:
            node.error_message = error
        await self._persist_task_async(task)
        await self._broadcast_ws(task_id, {
            "type": "node_status_changed",
            "task_id": task_id,
            "node_id": node.id,
            "status": node.status.value,
            "duration_seconds": node.duration_seconds,
        })

    async def _activate_node(self, task_id: str, task: TaskExecution, node):
        """Mark a node as in_progress, init its buffers, and broadcast."""
        node.status = NodeStatus.IN_PROGRESS
        node.started_at = datetime.now()
        node.current_round = 0
        self._persist_task(task)
        # Init stdout buffers for this node
        if task_id not in self._stdout_buffers:
            self._stdout_buffers[task_id] = {}
        self._stdout_buffers[task_id][node.id] = []
        if task_id not in self._sse_queues:
            self._sse_queues[task_id] = {}
        self._sse_queues[task_id][node.id] = asyncio.Queue()
        await self._broadcast_ws(task_id, {
            "type": "node_status_changed",
            "task_id": task_id,
            "node_id": node.id,
            "status": "in_progress",
        })

    async def _activate_node_with_parent(self, task_id: str, task: TaskExecution, node):
        """Activate a node and its parent container node (if any)."""
        await self._activate_node(task_id, task, node)
        
        # Find and activate parent container node
        for parent in task.pipeline.nodes:
            if parent.is_loop and parent.sub_nodes:
                if node in parent.sub_nodes:
                    # Activate parent if not already active
                    if parent.status == NodeStatus.PENDING:
                        await self._activate_node(task_id, task, parent)
                    break

    # ------------------------------------------------------------------ #
    # Public node control — used by TestExecutionService to drive direct nodes
    # ------------------------------------------------------------------ #

    def _find_node_by_id(self, task_id: str, node_id: str):
        task = self._tasks.get(task_id)
        if not task:
            return None
        for node in task.pipeline.nodes:
            if node.id == node_id:
                return node
            if node.is_loop and node.sub_nodes:
                for sn in node.sub_nodes:
                    if sn.id == node_id:
                        return sn
        return None

    async def activate_node_by_id(self, task_id: str, node_id: str):
        node = self._find_node_by_id(task_id, node_id)
        if not node:
            return
        task = self._tasks[task_id]
        if task.status != TaskStatus.RUNNING:
            task.status = TaskStatus.RUNNING
            task.ended_at = None
            await self._broadcast_ws(task_id, {
                "type": "task_started",
                "task_id": task_id,
                "resume_from_node_id": node_id,
            })
        # Reset downstream nodes to PENDING so they can be re-triggered
        flat_nodes = task.pipeline.nodes
        deferred_ids = self._compute_deferred_nodes(flat_nodes, {node_id})
        for n in flat_nodes:
            if n.id in deferred_ids and n.status in (NodeStatus.COMPLETED, NodeStatus.FAILED, NodeStatus.SKIPPED):
                n.status = NodeStatus.PENDING
                n.started_at = None
                n.ended_at = None
                n.error_message = None
                n.stdout_lines = []
                self._stdout_buffers.get(task_id, {}).pop(n.id, None)
                self._sse_queues.get(task_id, {}).pop(n.id, None)
                await self._broadcast_ws(task_id, {
                    "type": "node_status_changed",
                    "task_id": task_id,
                    "node_id": n.id,
                    "status": "pending",
                })
        self._persist_task(task)
        await self._activate_node(task_id, task, node)

    async def write_node_stdout(self, task_id: str, node_id: str, line: str):
        node = self._find_node_by_id(task_id, node_id)
        if not node:
            return
        if task_id not in self._stdout_buffers:
            self._stdout_buffers[task_id] = {}
        if node_id not in self._stdout_buffers[task_id]:
            self._stdout_buffers[task_id][node_id] = []
        self._stdout_buffers[task_id][node_id].append(line)
        node.stdout_lines.append(line)
        self._append_migrate_validate_round_log(task_id, node_id, line)
        if task_id in self._sse_queues and node_id in self._sse_queues[task_id]:
            await self._sse_queues[task_id][node_id].put(line)
        self.task_supervisor.submit(
            task_id,
            lambda: self._broadcast_ws(task_id, {
                "type": "stdout_line",
                "task_id": task_id,
                "node_id": node_id,
                "line": line,
            }),
            node_id=node_id,
            name="broadcast-stdout",
            owner="websocket",
        )

    async def complete_node_by_id(self, task_id: str, node_id: str, status: str, error: Optional[str] = None):
        node = self._find_node_by_id(task_id, node_id)
        if not node:
            return
        task = self._tasks[task_id]
        node_status = NodeStatus(status)
        await self._complete_node(task_id, task, node, node_status, error)

        # When case-exec / test-execution completes via the "测试执行" button,
        # trigger deferred nodes (report, intelligent-attribution) that would
        # otherwise only run inside _run_pipeline.
        if node_id in ("case-exec", "test-execution") and node_status != NodeStatus.IN_PROGRESS:
            flat_nodes = task.pipeline.nodes
            deferred_node_ids = self._compute_deferred_nodes(flat_nodes, {node_id})
            pending_deferred = [
                n for n in flat_nodes
                if n.id in deferred_node_ids and n.status == NodeStatus.PENDING
            ]
            for dnode in pending_deferred:
                if dnode.id == "intelligent-attribution":
                    await self.write_node_stdout(task_id, dnode.id, "[SKIP] 该节点能力尚未实现，自动跳过")
                    await self._complete_node(task_id, task, dnode, NodeStatus.COMPLETED)
                elif dnode.id == "report":
                    await self._generate_test_report_node(task_id, task, dnode)

        # If all nodes are now terminal, finalize the task
        all_done = True
        for n in task.pipeline.nodes:
            if n.status in (NodeStatus.PENDING, NodeStatus.IN_PROGRESS):
                all_done = False
                break
            if n.is_loop and n.sub_nodes:
                for sn in n.sub_nodes:
                    if sn.status in (NodeStatus.PENDING, NodeStatus.IN_PROGRESS):
                        all_done = False
                        break
        if all_done and task.status == TaskStatus.RUNNING:
            node_statuses = []
            for n in task.pipeline.nodes:
                if n.is_loop and n.sub_nodes:
                    node_statuses.extend(sn.status for sn in n.sub_nodes)
                else:
                    node_statuses.append(n.status)
            if any(s == NodeStatus.FAILED for s in node_statuses):
                task.status = TaskStatus.FAILED
            else:
                task.status = TaskStatus.COMPLETED
            task.ended_at = datetime.now()
            self._persist_task(task)
            await self._broadcast_ws(task_id, {
                "type": "task_completed",
                "task_id": task_id,
                "status": task.status.value,
            })

    async def _run_agent_nodes_once(
        self,
        task_id: str,
        task: TaskExecution,
        runner: AgentRunner,
        nodes_to_execute: List[PipelineNode],
        android_path: str,
        target_path: str,
        output_path: str,
        custom_prompt: Optional[str],
        skill_to_node: Optional[Dict[str, PipelineNode]] = None,
        flat_nodes: Optional[List[PipelineNode]] = None,
    ) -> None:
        """Run a group of E2E nodes once and map agent markers back to nodes."""
        if skill_to_node is None or flat_nodes is None:
            skill_to_node, flat_nodes = self._build_skill_node_map(nodes_to_execute)

        active_node = None
        active_nodes: List[PipelineNode] = []
        parallel_hint_until = 0.0

        async for line in runner.run_e2e(
            nodes=nodes_to_execute,
            android_path=android_path,
            target_path=target_path,
            output_path=output_path,
            custom_prompt=custom_prompt,
        ):
            if task.status == TaskStatus.CANCELLED:
                break

            if line.startswith("__PID__:"):
                parts = line.split(":")
                if len(parts) >= 3:
                    pid = int(parts[1])
                    agent_type = parts[2] if len(parts) > 2 else "unknown"
                    proc_info = ProcessInfo(
                        pid=pid,
                        task_id=task_id,
                        agent_type=agent_type,
                        status="running",
                    )
                    key = f"{task_id}:{pid}"
                    self._running_processes[key] = proc_info
                    self.task_supervisor.register_pid(
                        task_id,
                        pid,
                        name=f"agent-{agent_type}",
                        owner="agent",
                    )
                    await self._broadcast_process_update(task_id, proc_info)
                continue

            if line.startswith("__SKILL__:"):
                skill_name = line[10:].strip()
                new_node = skill_to_node.get(skill_name)
                if new_node and new_node is not active_node:
                    should_group_parallel = (
                        time.monotonic() <= parallel_hint_until
                        and active_node is not None
                        and active_node.status == NodeStatus.IN_PROGRESS
                        and self._node_has_only_activation_markers(active_node)
                    )
                    if not should_group_parallel:
                        for node_to_complete in list(active_nodes):
                            if node_to_complete.status == NodeStatus.IN_PROGRESS:
                                await self._complete_node(task_id, task, node_to_complete, NodeStatus.COMPLETED)
                        active_nodes = []

                    active_node = new_node
                    await self._activate_node_with_parent(task_id, task, active_node)
                    if active_node not in active_nodes:
                        active_nodes.append(active_node)

                    for parent_node in task.pipeline.nodes:
                        if parent_node.is_loop and active_node in parent_node.sub_nodes:
                            round_num = parent_node.current_round + 1
                            parent_node.current_round = round_num
                            await self._broadcast_ws(task_id, {
                                "type": "loop_round_changed",
                                "task_id": task_id,
                                "node_id": parent_node.id,
                                "round": round_num,
                                "max_rounds": parent_node.max_rounds,
                            })
                            break
                continue

            inferred_step_node = self._infer_natural_language_step_node(line, skill_to_node)
            if inferred_step_node and inferred_step_node is not active_node and inferred_step_node.status != NodeStatus.COMPLETED:
                for node_to_complete in list(active_nodes):
                    if node_to_complete.status == NodeStatus.IN_PROGRESS:
                        await self._complete_node(task_id, task, node_to_complete, NodeStatus.COMPLETED)
                active_nodes = []
                active_node = inferred_step_node
                await self._activate_node_with_parent(task_id, task, active_node)
                active_nodes.append(active_node)

            if self._line_mentions_parallel_execution(line):
                parallel_hint_until = time.monotonic() + 5.0

            target_nodes = [node for node in active_nodes if node.status == NodeStatus.IN_PROGRESS]
            if not target_nodes:
                if not active_node and flat_nodes:
                    active_node = flat_nodes[0]
                    await self._activate_node_with_parent(task_id, task, active_node)
                    active_nodes = [active_node]
                target_nodes = [active_node] if active_node else []

            for target_node in target_nodes:
                if not target_node:
                    continue
                node_key = target_node.id
                self._stdout_buffers.setdefault(task_id, {}).setdefault(node_key, []).append(line)
                target_node.stdout_lines.append(line)
                if node_key in self._sse_queues.get(task_id, {}):
                    await self._sse_queues[task_id][node_key].put(line)
                await self._broadcast_ws(task_id, {
                    "type": "stdout_line",
                    "task_id": task_id,
                    "node_id": node_key,
                    "line": line,
                })
                for parent_node in task.pipeline.nodes:
                    if parent_node.is_loop and parent_node.sub_nodes:
                        if any(sn.id == node_key for sn in parent_node.sub_nodes):
                            parent_key = parent_node.id
                            self._stdout_buffers.setdefault(task_id, {}).setdefault(parent_key, []).append(line)
                            parent_node.stdout_lines.append(line)
                            if parent_key in self._sse_queues.get(task_id, {}):
                                await self._sse_queues[task_id][parent_key].put(line)
                            await self._broadcast_ws(task_id, {
                                "type": "stdout_line",
                                "task_id": task_id,
                                "node_id": parent_key,
                                "line": line,
                            })
                            break

        for node_to_complete in list(active_nodes):
            if node_to_complete.status == NodeStatus.IN_PROGRESS:
                await self._complete_node(task_id, task, node_to_complete, NodeStatus.COMPLETED)

    @classmethod
    def _migrate_validate_edge_indices(cls, nodes: List[PipelineNode]) -> Optional[tuple[int, int]]:
        """Return the configured migration remediation edge.

        The scenario contract owns whether a loop exists.  Node IDs differ
        between full and incremental migration, so do not infer a loop from a
        scenario ID or from the mere presence of migrate/validate nodes.
        """
        for validate_index, validate_node in enumerate(nodes):
            migrate_id = (validate_node.loop_back_to or "").strip()
            if not migrate_id or not cls._is_validate_node(validate_node):
                continue
            migrate_index = next(
                (
                    index
                    for index, candidate in enumerate(nodes[:validate_index])
                    if candidate.id == migrate_id
                    and (
                        candidate.skill == "android-to-kmp-migrator-team"
                        or candidate.id in {"migrate", "incremental-migrate"}
                    )
                ),
                None,
            )
            if migrate_index is not None:
                return migrate_index, validate_index
        return None

    @classmethod
    def _depends_on_any_node(
        cls,
        node: PipelineNode,
        dependency_map: Dict[str, PipelineNode],
        target_ids: set[str],
    ) -> bool:
        pending = list(getattr(node, "depends_on", None) or [])
        seen: set[str] = set()
        while pending:
            dep_id = pending.pop()
            if dep_id in target_ids:
                return True
            if dep_id in seen:
                continue
            seen.add(dep_id)
            dep_node = dependency_map.get(dep_id)
            if dep_node:
                pending.extend(getattr(dep_node, "depends_on", None) or [])
        return False

    @classmethod
    def _split_migrate_validate_loop_nodes(
        cls,
        execution_nodes: List[PipelineNode],
        nodes_to_execute: List[PipelineNode],
        migrate_index: int,
        validate_index: int,
    ) -> tuple[
        List[PipelineNode],
        PipelineNode,
        PipelineNode,
        List[PipelineNode],
        List[PipelineNode],
    ]:
        migrate_node = nodes_to_execute[migrate_index]
        validate_node = nodes_to_execute[validate_index]
        loop_ids = {migrate_node.id, validate_node.id}
        dependency_map = {node.id: node for node in execution_nodes}
        pre_loop_nodes: List[PipelineNode] = []
        parallel_loop_nodes: List[PipelineNode] = []
        post_loop_nodes: List[PipelineNode] = []

        for node in nodes_to_execute:
            if node.id in loop_ids:
                continue
            if cls._depends_on_any_node(node, dependency_map, loop_ids):
                post_loop_nodes.append(node)
            elif any(
                cls._depends_on_any_node(loop_node, dependency_map, {node.id})
                for loop_node in (migrate_node, validate_node)
            ):
                pre_loop_nodes.append(node)
            else:
                parallel_loop_nodes.append(node)

        return (
            pre_loop_nodes,
            migrate_node,
            validate_node,
            parallel_loop_nodes,
            post_loop_nodes,
        )

    async def _run_migrate_validate_edge_loop(
        self,
        task_id: str,
        task: TaskExecution,
        migrate_node: PipelineNode,
        validate_node: PipelineNode,
        runner: AgentRunner,
        max_rounds: int,
        prompt_override: Optional[str],
        round_offset: int = 0,
    ) -> bool:
        try:
            return await self._run_migrate_validate_edge_loop_impl(
                task_id,
                task,
                migrate_node,
                validate_node,
                runner,
                max_rounds,
                prompt_override,
                round_offset,
            )
        except asyncio.CancelledError:
            context = self._migrate_validate_round_contexts.get(task_id, {})
            self._write_migrate_validate_round_state(
                task_id,
                task,
                status="cancelled",
                phase=context.get("phase", "unknown"),
                error="migrate/validate loop coroutine cancelled",
            )
            raise
        except Exception as exc:
            context = self._migrate_validate_round_contexts.get(task_id, {})
            self._write_migrate_validate_round_state(
                task_id,
                task,
                status="failed",
                phase=context.get("phase", "unknown"),
                error=f"{type(exc).__name__}: {exc}",
            )
            raise
        finally:
            self._finish_migrate_validate_round_context(task_id)

    async def _route_recoverable_artifact_gate_issue(
        self,
        task_id: str,
        task: TaskExecution,
        migrate_node: PipelineNode,
        validate_node: PipelineNode,
        loop_service: MigrateValidateLoopService,
        round_root: Path,
        round_num: int,
        attempt_num: int,
        max_rounds: int,
        issue: ValidationGapIssue,
        phase: str,
    ) -> str:
        """Route a loop-node artifact failure through remediation, not task failure."""
        report = ValidationGapReport(
            taskId=task.id,
            round=round_num,
            verdict="NEEDS_MIGRATION_FIX",
            summary=(
                f"The {phase} node produced a missing or invalid canonical artifact. "
                "The issue is recoverable by the owning node."
            ),
            blockingIssues=[issue],
            artifactRefs={
                "contract": str(self._task_kmp_artifact_root(task) / "migration_contract.json"),
                "ledger": str(self._task_kmp_artifact_root(task) / "implementation_ledger.json"),
                "validationReport": str(
                    self._task_kmp_artifact_root(task) / "validation_result.json"
                ),
            },
        )
        loop_service.write_gap_report_artifacts(report, round_root)
        owner_node = migrate_node if phase == "migrate" else validate_node
        if attempt_num < max_rounds:
            next_round_root = loop_service.round_root(
                self._task_kmp_artifact_root(task), round_num + 1
            )
            fix_request = loop_service.write_fix_request(report, next_round_root)
            await self.write_node_stdout(
                task_id,
                owner_node.id,
                "[migrate-validate-loop] recoverable artifact gate issue; "
                f"retry request: {fix_request}",
            )
            self._write_migrate_validate_round_state(
                task_id,
                task,
                status="needs_migration_fix",
                phase=phase,
                verdict=report.verdict,
                action="rerun_migrate",
                reason="canonical artifact gate failed inside remediation loop",
                nextRound=round_num + 1,
                fixRequest=str(fix_request),
            )
            self._finish_migrate_validate_round_context(task_id)
            return "retry"

        if validate_node.status in {NodeStatus.PENDING, NodeStatus.IN_PROGRESS}:
            await self._complete_node(
                task_id,
                task,
                validate_node,
                NodeStatus.SKIPPED,
                "validation deferred: canonical artifact repair budget exhausted",
            )
        self._write_migrate_validate_round_state(
            task_id,
            task,
            status="completed_with_remaining_gaps",
            phase=phase,
            verdict=report.verdict,
            action="complete_partial",
            reason="artifact remediation budget exhausted; preserving partial output",
        )
        self._finish_migrate_validate_round_context(task_id)
        return "complete"

    async def _run_migrate_validate_edge_loop_impl(
        self,
        task_id: str,
        task: TaskExecution,
        migrate_node: PipelineNode,
        validate_node: PipelineNode,
        runner: AgentRunner,
        max_rounds: int,
        prompt_override: Optional[str],
        round_offset: int = 0,
    ) -> bool:
        loop_service = MigrateValidateLoopService(report_language=task.report_language)
        artifact_root = self._task_kmp_artifact_root(task)
        loop_nodes = [migrate_node, validate_node]

        for attempt_num in range(1, max_rounds + 1):
            round_num = round_offset + attempt_num
            round_root = loop_service.round_root(artifact_root, round_num)
            round_contract = "\n".join([
                "MIGRATE_VALIDATE_ROUND_CONTRACT_BEGIN",
                f"Current artifact round: {round_num} (artifact round {round_num}).",
                f"Current round directory: {round_root}",
                f"Validation JSON MUST be written to: {round_root / 'validation_gap_report.json'}",
                f"Canonical validation evidence MUST be written to: {artifact_root / 'validation_result.json'}",
                "Use this exact round directory even when migration_fix_request.json or migration_fix_report.json already exists there.",
                "You must not increment the artifact round or write validation outputs to the next round directory.",
                "MIGRATE_VALIDATE_ROUND_CONTRACT_END",
            ])
            loop_prompt = f"{prompt_override or ''}\n\n{round_contract}".strip()
            for node in loop_nodes:
                self._reset_node_for_resume(task_id, node)
                node.current_round = round_num
                node.display_round = attempt_num - 1
                # Keep the configured total round budget when a resumed run is
                # executing only the remaining attempts. Persisting the smaller
                # remaining count makes every later resume look exhausted.
                node.max_rounds = max(node.max_rounds, round_offset + max_rounds)
            self._begin_migrate_validate_round(
                task_id,
                task,
                round_root,
                round_num,
                attempt_num,
                max_rounds,
                migrate_node,
                validate_node,
            )
            fix_request_path = round_root / "migration_fix_request.json"
            requires_production_change = loop_service.fix_request_requires_production_change(
                fix_request_path
            )
            production_before = loop_service.production_source_snapshot(
                Path(task.target_project_path).expanduser()
            )

            await self._broadcast_ws(task_id, {
                "type": "migrate_validate_round_changed",
                "task_id": task_id,
                "round": attempt_num - 1,
                "artifact_round": round_num,
                "max_rounds": max_rounds,
                "node_ids": [node.id for node in loop_nodes],
            })
            await self.write_node_stdout(
                task_id,
                validate_node.id,
                f"[migrate-validate-loop] round {round_num} (attempt {attempt_num}/{max_rounds})",
            )

            # Keep migrate and validate as isolated node agents so the Phase 2
            # artifact gate can complete (including one repair attempt) before
            # validation starts.
            skill_to_node, _ = self._build_skill_node_map(loop_nodes)
            active_nodes: List[PipelineNode] = []
            await self._run_single_e2e_node(
                task_id, task, runner, migrate_node,
                skill_to_node, loop_prompt, active_nodes,
            )
            production_after = loop_service.production_source_snapshot(
                Path(task.target_project_path).expanduser()
            )
            changed_production_sources = loop_service.changed_production_sources(
                production_before,
                production_after,
            )
            (round_root / "code_change_evidence.json").write_text(
                json.dumps(
                    {
                        "round": round_num,
                        "requiresProductionChange": requires_production_change,
                        "changedProductionSources": changed_production_sources,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            round_context = self._migrate_validate_round_contexts.get(task_id, {})
            contract_boundary_raw = round_context.pop("contract_boundary_issue", None)
            if isinstance(contract_boundary_raw, dict):
                contract_boundary_raw.pop("audit", None)
                boundary_issue = ValidationGapIssue.model_validate(contract_boundary_raw)
                boundary_report = ValidationGapReport(
                    taskId=task.id,
                    round=round_num,
                    verdict="NEEDS_MIGRATION_FIX",
                    summary=(
                        "The migration node attempted an unauthorized contract change. "
                        "The control plane restored the contract and preserved production "
                        "code changes for a focused reconciliation round."
                    ),
                    blockingIssues=[boundary_issue],
                    artifactRefs={
                        "contract": str(artifact_root / "migration_contract.json"),
                        "ledger": str(artifact_root / "implementation_ledger.json"),
                    },
                )
                loop_service.write_gap_report_artifacts(boundary_report, round_root)
                if attempt_num < max_rounds:
                    next_round_root = loop_service.round_root(artifact_root, round_num + 1)
                    fix_request = loop_service.write_fix_request(
                        boundary_report, next_round_root
                    )
                    await self.write_node_stdout(
                        task_id,
                        migrate_node.id,
                        "[migrate-validate-loop] contract edit was restored; continuing "
                        f"with focused reconciliation request: {fix_request}",
                    )
                    self._write_migrate_validate_round_state(
                        task_id,
                        task,
                        status="needs_migration_fix",
                        phase="complete",
                        verdict=boundary_report.verdict,
                        action="rerun_migrate",
                        reason="unauthorized contract edit restored without failing task",
                        nextRound=round_num + 1,
                        fixRequest=str(fix_request),
                    )
                    self._finish_migrate_validate_round_context(task_id)
                    continue

                await self._complete_node(
                    task_id,
                    task,
                    validate_node,
                    NodeStatus.SKIPPED,
                    "validation deferred: contract reconciliation still required",
                )
                self._write_migrate_validate_round_state(
                    task_id,
                    task,
                    status="completed_with_remaining_gaps",
                    phase="complete",
                    verdict=boundary_report.verdict,
                    action="complete_partial",
                    reason="contract reconciliation remains after remediation budget",
                )
                self._finish_migrate_validate_round_context(task_id)
                return True
            artifact_gate_raw = round_context.pop("artifact_gate_issue", None)
            if isinstance(artifact_gate_raw, dict):
                action = await self._route_recoverable_artifact_gate_issue(
                    task_id,
                    task,
                    migrate_node,
                    validate_node,
                    loop_service,
                    round_root,
                    round_num,
                    attempt_num,
                    max_rounds,
                    ValidationGapIssue.model_validate(artifact_gate_raw),
                    "migrate",
                )
                if action == "retry":
                    continue
                return True
            if task.status != TaskStatus.RUNNING:
                self._write_migrate_validate_round_state(
                    task_id,
                    task,
                    status=(
                        "cancelled"
                        if task.status == TaskStatus.CANCELLED
                        else "stopped"
                    ),
                    phase="migrate",
                    error=migrate_node.error_message,
                )
                self._finish_migrate_validate_round_context(task_id)
                return False
            self._write_migrate_validate_round_state(
                task_id,
                task,
                status="running",
                phase="validate",
            )
            await self._run_single_e2e_node(
                task_id, task, runner, validate_node,
                skill_to_node, loop_prompt, active_nodes,
            )

            round_context = self._migrate_validate_round_contexts.get(task_id, {})
            artifact_gate_raw = round_context.pop("artifact_gate_issue", None)
            if isinstance(artifact_gate_raw, dict):
                action = await self._route_recoverable_artifact_gate_issue(
                    task_id,
                    task,
                    migrate_node,
                    validate_node,
                    loop_service,
                    round_root,
                    round_num,
                    attempt_num,
                    max_rounds,
                    ValidationGapIssue.model_validate(artifact_gate_raw),
                    "validate",
                )
                if action == "retry":
                    continue
                return True
            if task.status != TaskStatus.RUNNING:
                self._write_migrate_validate_round_state(
                    task_id,
                    task,
                    status=(
                        "cancelled"
                        if task.status == TaskStatus.CANCELLED
                        else "stopped"
                    ),
                    phase="validate",
                    error=validate_node.error_message,
                )
                self._finish_migrate_validate_round_context(task_id)
                return False
            self._write_migrate_validate_round_state(
                task_id,
                task,
                status="running",
                phase="decision",
            )

            try:
                report = loop_service.load_gap_report(round_root)
            except (ValidationGapReportMissing, ValidationGapReportInvalid) as exc:
                error = f"validation_gap_report_invalid: {exc}"
                await self.write_node_stdout(task_id, validate_node.id, f"[migrate-validate-loop] {error}")
                action = await self._route_recoverable_artifact_gate_issue(
                    task_id,
                    task,
                    migrate_node,
                    validate_node,
                    loop_service,
                    round_root,
                    round_num,
                    attempt_num,
                    max_rounds,
                    ValidationGapIssue(
                        id=f"validation-gap-report-round-{round_num}",
                        type="validation_report_contract",
                        severity="blocker",
                        contractRef=str(round_root / "validation_gap_report.json"),
                        targetRef=str(round_root / "validation_gap_report.json"),
                        evidence=error,
                        expected=(
                            "validation_gap_report.json exists and satisfies the "
                            "migrate/validate loop schema"
                        ),
                        actual=error,
                        suggestedFixScope=[
                            str(round_root / "validation_gap_report.json")
                        ],
                        rerunRequired=[validate_node.id],
                        responsibleLayer="validation artifact",
                    ),
                    "validate",
                )
                if action == "retry":
                    continue
                return True

            report = loop_service.with_deterministic_blockers(task, artifact_root, report)
            if requires_production_change and not changed_production_sources:
                no_code_change_issue = ValidationGapIssue(
                    id=f"no-production-code-change-round-{round_num}",
                    type="no_production_code_change",
                    severity="blocker",
                    contractRef=str(fix_request_path),
                    evidence=(
                        "The remediation round changed no production source file; "
                        "artifact/report-only edits cannot close a code-owned migration gap"
                    ),
                    expected="Fix the requested behavior in production KMP/Harmony source and rerun its focused gates",
                    actual="No production .kt/.kts/.ets/.c/.cc/.cpp/.h/.hpp/.def file changed",
                    suggestedFixScope=[str(Path(task.target_project_path).expanduser())],
                    rerunRequired=[migrate_node.id, validate_node.id],
                    responsibleLayer="migration implementation",
                )
                report = report.model_copy(
                    update={
                        "verdict": "NEEDS_MIGRATION_FIX",
                        "blockingIssues": loop_service._dedupe_issues(
                            [*report.blockingIssues, no_code_change_issue]
                        ),
                    }
                )
            if (Path(task.target_project_path).expanduser() / "harmonyApp").is_dir():
                await self.write_node_stdout(
                    task_id,
                    validate_node.id,
                    "[migrate-validate-loop] Running HarmonyOS compile/HAP packaging gate",
                )
                generated, generation_detail = await self._generate_harmony_hap_package(
                    task_id, task, validate_node
                )
                if not generated:
                    environment_blocker = loop_service.is_external_environment_failure(
                        generation_detail
                    )
                    packaging_issue = ValidationGapIssue(
                        id=f"hap-packaging-round-{round_num}",
                        type=(
                            "environment_prerequisite"
                            if environment_blocker
                            else "hap_packaging_failure"
                        ),
                        severity="blocker",
                        contractRef="HarmonyOS current HAP gate",
                        evidence=generation_detail,
                        expected="OHOS compilation succeeds and produces a current HAP",
                        actual=(
                            "Required packaging environment is unavailable"
                            if environment_blocker
                            else "HarmonyOS compilation or HAP packaging failed"
                        ),
                        suggestedFixScope=(
                            []
                            if environment_blocker
                            else ["OHOS compile errors reported by hap-packaging.log"]
                        ),
                        rerunRequired=(
                            []
                            if environment_blocker
                            else [migrate_node.id, validate_node.id, "hap-packaging"]
                        ),
                        responsibleLayer=(
                            "environment" if environment_blocker else "target packaging"
                        ),
                    )
                    merged_issues = [*report.blockingIssues, packaging_issue]
                    if environment_blocker:
                        code_owned = any(
                            not loop_service.is_environment_issue(issue)
                            for issue in report.blockingIssues
                        )
                        packaging_verdict = (
                            "NEEDS_MIGRATION_FIX" if code_owned else "BLOCKED"
                        )
                    else:
                        packaging_verdict = "NEEDS_MIGRATION_FIX"
                    report = report.model_copy(update={
                        "verdict": packaging_verdict,
                        "blockingIssues": merged_issues,
                    })
            loop_service.write_gap_report_artifacts(report, round_root)
            decision = loop_service.decide(report, attempt_num, max_rounds)
            await self.write_node_stdout(
                task_id,
                validate_node.id,
                f"[migrate-validate-loop] verdict={report.verdict} action={decision.action}",
            )

            if decision.action == "continue":
                environment_only = (
                    report.verdict.strip().upper() == "BLOCKED"
                    and bool(report.blockingIssues)
                    and all(
                        loop_service.is_environment_issue(issue)
                        for issue in report.blockingIssues
                    )
                )
                self._write_migrate_validate_round_state(
                    task_id,
                    task,
                    status=(
                        "completed_with_unverified_runtime"
                        if environment_only
                        else "passed"
                    ),
                    phase="complete",
                    verdict=report.verdict,
                    action=(
                        "complete_with_unverified_runtime"
                        if environment_only
                        else decision.action
                    ),
                    reason=decision.reason,
                )
                self._finish_migrate_validate_round_context(task_id)
                return True

            if decision.action == "rerun_migrate":
                next_round_root = loop_service.round_root(artifact_root, round_num + 1)
                fix_request = loop_service.write_fix_request(report, next_round_root)
                await self.write_node_stdout(
                    task_id,
                    migrate_node.id,
                    f"[migrate-validate-loop] fix request: {fix_request}",
                )
                self._write_migrate_validate_round_state(
                    task_id,
                    task,
                    status="needs_migration_fix",
                    phase="complete",
                    verdict=report.verdict,
                    action=decision.action,
                    nextRound=round_num + 1,
                    fixRequest=str(fix_request),
                )
                self._finish_migrate_validate_round_context(task_id)
                continue

            if decision.action == "complete_partial":
                await self.write_node_stdout(
                    task_id,
                    validate_node.id,
                    "[migrate-validate-loop] remediation budget reached; preserving "
                    "working migration output and remaining gaps as PARTIAL",
                )
                self._write_migrate_validate_round_state(
                    task_id,
                    task,
                    status="completed_with_remaining_gaps",
                    phase="complete",
                    verdict=report.verdict,
                    action=decision.action,
                    reason=decision.reason,
                )
                self._finish_migrate_validate_round_context(task_id)
                return True

            if (
                decision.action == "block"
                and report.blockingIssues
                and all(
                    loop_service.is_environment_issue(issue)
                    for issue in report.blockingIssues
                )
                and (Path(task.target_project_path).expanduser() / "harmonyApp").is_dir()
            ):
                await self.write_node_stdout(
                    task_id,
                    validate_node.id,
                    "[migrate-validate-loop] external HarmonyOS prerequisite deferred "
                    "to the package/device readiness gate; no migration round consumed",
                )
                self._write_migrate_validate_round_state(
                    task_id,
                    task,
                    status="deferred",
                    phase="complete",
                    verdict=report.verdict,
                    action="defer_external_prerequisite",
                )
                self._finish_migrate_validate_round_context(task_id)
                return True

            error = decision.reason or f"validation loop stopped with action={decision.action}"
            await self.write_node_stdout(task_id, validate_node.id, f"[migrate-validate-loop] {error}")
            await self._complete_node(task_id, task, validate_node, NodeStatus.FAILED, error)
            task.status = TaskStatus.FAILED
            task.ended_at = datetime.now()
            self._write_migrate_validate_round_state(
                task_id,
                task,
                status="failed",
                phase="complete",
                verdict=report.verdict,
                action=decision.action,
                error=error,
            )
            self._finish_migrate_validate_round_context(task_id)
            await self._persist_task_async(task)
            await self._broadcast_ws(task_id, {"type": "task_failed", "task_id": task_id, "error": error})
            return False

        error = "remediation_exhausted: validation loop exhausted without a passing report"
        await self._complete_node(task_id, task, validate_node, NodeStatus.FAILED, error)
        task.status = TaskStatus.FAILED
        task.ended_at = datetime.now()
        self._write_migrate_validate_round_state(
            task_id,
            task,
            status="exhausted",
            phase="complete",
            error=error,
        )
        self._finish_migrate_validate_round_context(task_id)
        await self._persist_task_async(task)
        await self._broadcast_ws(task_id, {"type": "task_failed", "task_id": task_id, "error": error})
        return False

    async def _run_functional_test_remediation_loop(
        self,
        task_id: str,
        task: TaskExecution,
        test_execution_service,
        runner: AgentRunner,
        migrate_node: PipelineNode,
        validate_node: PipelineNode,
        max_rounds: int = 3,
        prompt_override: Optional[str] = None,
        initial_result: Optional[dict] = None,
    ) -> bool:
        loop_service = FunctionalTestLoopService()
        artifact_root = self._task_kmp_artifact_root(task)
        selected_ids: Optional[List[str]] = None
        remediation_round = 0
        pending_result = (
            FunctionalExecutionResult.model_validate(initial_result)
            if initial_result is not None
            else None
        )

        async def publish_round(test_node: Optional[PipelineNode]) -> None:
            if not test_node or remediation_round <= 0:
                return
            test_node.current_round = remediation_round
            test_node.max_rounds = max_rounds
            await self.write_node_stdout(
                task_id,
                test_node.id,
                f"[functional-test-loop] round {remediation_round}/{max_rounds}",
            )
            await self._persist_task_async(task)
            await self._broadcast_ws(task_id, {
                "type": "functional_test_round_changed",
                "node_id": test_node.id,
                "round": remediation_round,
                "max_rounds": max_rounds,
            })

        while True:
            test_node = next((node for node in task.pipeline.nodes if node.id == "test-execution"), None)
            if pending_result is not None:
                result = pending_result
                pending_result = None
            else:
                if test_node:
                    self._reset_node_for_resume(task_id, test_node)
                    test_node.max_rounds = max_rounds
                    await publish_round(test_node)
                await test_execution_service.start_execution(
                    task_id=task_id,
                    android_path=task.target_project_path,
                    selected_ids=selected_ids,
                    model_override=None,
                    broadcast_ws=self._broadcast_ws,
                    pipeline_service=self,
                    task_output_path=task.assets_output_path,
                )
                completion_event = test_execution_service.get_completion_event(task_id)
                if completion_event:
                    await completion_event.wait()
                raw_result = test_execution_service.get_functional_result(task_id)
                if not raw_result:
                    return await self._fail_functional_test_loop(
                        task_id, task, test_node, "functional test result is missing"
                    )
                result = FunctionalExecutionResult.model_validate(raw_result)

            if result.status == "PASSED":
                if selected_ids is None:
                    return True
                selected_ids = None
                continue
            if result.status != "FUNCTIONAL_FAILURE":
                return await self._fail_functional_test_loop(
                    task_id, task, test_node, result.reason or result.status
                )

            remediation_round += 1
            if remediation_round > max_rounds:
                return await self._fail_functional_test_loop(
                    task_id, task, test_node, "functional_remediation_exhausted"
                )
            await publish_round(test_node)
            round_root = loop_service.write_round_artifacts(
                artifact_root, remediation_round, result
            )

            fix_request = round_root / "functional_fix_request.json"
            failure_analyzer_skill = (
                Path(task.target_project_path)
                / ".opencode"
                / "skills"
                / "functional-test-failure-analyzer"
                / "SKILL.md"
            )
            functional_prompt = (
                f"{prompt_override or ''}\n\nFUNCTIONAL FIX MODE\n"
                f"Before editing, read and follow {failure_analyzer_skill}. "
                f"Analyze the failed-case evidence referenced by {fix_request}, then write "
                f"{round_root / 'functional_failure_analysis.json'} and "
                f"{round_root / 'functional_failure_analysis.md'}. "
                "Fix only cases classified PRODUCT_DEFECT in that analysis. "
                "Do not edit test reports or expand scope. Write functional_fix_report.json."
            ).strip()
            for node in (migrate_node, validate_node):
                self._reset_node_for_resume(task_id, node)
            small_loop_passed = await self._run_migrate_validate_edge_loop(
                task_id,
                task,
                migrate_node,
                validate_node,
                runner,
                max_rounds=3,
                prompt_override=functional_prompt,
                round_offset=self._latest_migrate_validate_round(artifact_root),
            )
            if not small_loop_passed:
                return False
            selected_ids = loop_service.load_impact_case_ids(round_root)

    @staticmethod
    def _latest_migrate_validate_round(artifact_root: Path) -> int:
        loop_root = artifact_root / "loops" / "migrate-validate"
        rounds = []
        if loop_root.is_dir():
            for path in loop_root.glob("round-*"):
                try:
                    rounds.append(int(path.name.removeprefix("round-")))
                except ValueError:
                    continue
        return max(rounds, default=0)

    async def _fail_functional_test_loop(
        self,
        task_id: str,
        task: TaskExecution,
        test_node: Optional[PipelineNode],
        reason: str,
    ) -> bool:
        message = f"Functional test remediation loop failed: {reason}"
        if test_node:
            await self.write_node_stdout(task_id, test_node.id, f"[functional-loop] {message}")
            await self._complete_node(task_id, task, test_node, NodeStatus.FAILED, message)
        task.status = TaskStatus.FAILED
        task.ended_at = datetime.now()
        await self._persist_task_async(task)
        await self._broadcast_ws(task_id, {
            "type": "task_failed", "task_id": task_id, "error": message,
        })
        return False

    async def _run_pipeline_e2e(self, task_id: str, resume_nodes: Optional[List[PipelineNode]] = None):
        """Run the entire pipeline, supporting parallel stages via depends_on DAG.

        If no node declares depends_on, falls back to the original single-process
        serial E2E execution (fully backward compatible).
        """
        task = self._tasks[task_id]
        runner = AgentRunner(
            coding_agent_type=task.coding_agent_type,
            report_language=task.report_language,
        )
        execution_nodes = resume_nodes or task.pipeline.nodes

        # Build skill→node mapping
        skill_to_node, flat_nodes = self._build_skill_node_map(execution_nodes)

        # Init buffers for all nodes upfront (including container nodes)
        if task_id not in self._stdout_buffers:
            self._stdout_buffers[task_id] = {}
        if task_id not in self._sse_queues:
            self._sse_queues[task_id] = {}

        # Initialize buffers for flat nodes
        for node in flat_nodes:
            self._stdout_buffers[task_id][node.id] = []
            self._sse_queues[task_id][node.id] = asyncio.Queue()

        # Initialize buffers for container nodes
        for node in execution_nodes:
            if node.is_loop:
                self._stdout_buffers[task_id][node.id] = []
                self._sse_queues[task_id][node.id] = asyncio.Queue()

        # Separate direct-execution nodes (e.g. AutoTestAgent) from E2E skill nodes.
        direct_nodes = [n for n in execution_nodes if n.execution_mode == "direct"]
        prepare_nodes = [n for n in execution_nodes if n.execution_mode == "benchmark-prepare"]
        normalize_nodes = [n for n in execution_nodes if n.execution_mode == "benchmark-artifact-normalize"]
        auto_direct_nodes = [n for n in execution_nodes if n.execution_mode == "benchmark-score"]
        # Fidelity script nodes (platform-side execution, not via coding agent)
        fidelity_baseline_nodes = [n for n in execution_nodes if n.execution_mode == "fidelity-figma-baseline"]
        fidelity_compare_nodes = [n for n in execution_nodes if n.execution_mode == "fidelity-compare"]
        # Fidelity report node has a skill (fidelity-analysis) — it runs the
        # objective report script first, then proceeds as a normal E2E skill node.
        fidelity_report_nodes = [n for n in execution_nodes if n.execution_mode == "fidelity-report"]
        # D2C platform-executed nodes (figma-fetch / react-preview / build / fidelity-score)
        d2c_fetch_nodes = [n for n in execution_nodes if n.execution_mode == "d2c-figma-fetch"]
        d2c_react_preview_nodes = [n for n in execution_nodes if n.execution_mode == "d2c-react-preview"]
        d2c_build_nodes = [n for n in execution_nodes if n.execution_mode == "d2c-build"]
        d2c_fidelity_nodes = [n for n in execution_nodes if n.execution_mode == "d2c-fidelity-score"]
        # nodes_to_execute includes direct nodes so that _compute_stages can
        # correctly resolve depends_on chains (e.g. report depends on
        # test-execution).  Direct nodes are skipped during stage execution
        # below and triggered via their own logic.
        benchmark_ids = {n.id for n in prepare_nodes + normalize_nodes + auto_direct_nodes}
        fidelity_script_ids = {n.id for n in fidelity_baseline_nodes + fidelity_compare_nodes}
        d2c_platform_ids = {n.id for n in d2c_fetch_nodes + d2c_react_preview_nodes + d2c_build_nodes + d2c_fidelity_nodes}
        nodes_to_execute = [
            n for n in execution_nodes
            if n.id not in benchmark_ids and n.id not in fidelity_script_ids and n.id not in d2c_platform_ids
        ]
        all_special_ids = benchmark_ids | fidelity_script_ids | d2c_platform_ids | {n.id for n in direct_nodes}
        if all_special_ids:
            for skill_name in list(skill_to_node.keys()):
                if skill_to_node[skill_name] is not None and getattr(skill_to_node[skill_name], "id", None) in all_special_ids:
                    del skill_to_node[skill_name]
            flat_nodes = [n for n in flat_nodes if n.id not in all_special_ids]

        # Track all active nodes across the pipeline for error handling
        all_active_nodes: List[PipelineNode] = []
        # E2E skill nodes = nodes_to_execute minus direct nodes
        e2e_skill_nodes = [n for n in nodes_to_execute if n.id not in {d.id for d in direct_nodes}]
        try:
            for node in prepare_nodes:
                await self._run_benchmark_prepare_node(task_id, task, node)

            # Fidelity script nodes: baseline extraction → comparison → objective report (before E2E)
            for node in fidelity_baseline_nodes:
                await self._run_fidelity_baseline_node(task_id, task, node)
            for node in fidelity_compare_nodes:
                await self._run_fidelity_compare_node(task_id, task, node)
            # Generate objective fidelity report before the LLM analysis node runs
            for node in fidelity_report_nodes:
                await self._run_fidelity_report_node(task_id, task, node)

            # ── D2C Figma-to-ArkUI platform nodes ──
            # figma-fetch runs first (platform Python, calls anchor-d2c-mcp)
            for node in d2c_fetch_nodes:
                await self._run_d2c_fetch_node(task_id, task, node, runner, all_active_nodes)
            # react-preview runs after figma-fetch (creates + validates React project)
            for node in d2c_react_preview_nodes:
                await self._run_d2c_react_preview_node(task_id, task, node, runner, all_active_nodes)

            prompt_override = self._build_benchmark_prompt_override(task)
            # Inject fidelity artifacts paths for the report node (LLM analysis)
            if fidelity_report_nodes or fidelity_compare_nodes:
                prompt_override = self._build_fidelity_prompt_override(task, prompt_override)
            # Inject D2C context for the ui-generate agent node
            if d2c_fetch_nodes:
                prompt_override = self._build_d2c_prompt_override(task, prompt_override or "")

            if not e2e_skill_nodes and (normalize_nodes or auto_direct_nodes):
                for node in normalize_nodes:
                    await self._run_benchmark_artifact_normalize_node(task_id, task, node)
                for node in auto_direct_nodes:
                    await self._run_benchmark_score_node(task_id, task, node)

            if not e2e_skill_nodes and (normalize_nodes or auto_direct_nodes) and not direct_nodes:
                if task.status == TaskStatus.RUNNING:
                    task.status = TaskStatus.COMPLETED
                    task.ended_at = datetime.now()
                self._persist_task(task)
                await self._persist_task_async(task)
                await self._broadcast_ws(task_id, {
                    "type": "task_completed",
                    "task_id": task_id,
                    "status": task.status.value,
                })
                return

            if not e2e_skill_nodes and direct_nodes:
                # 自动触发 test-execution / case-exec 节点（全量执行），其他 direct 节点仍交给前端
                test_exec_node = next((n for n in direct_nodes if n.id == "test-execution"), None)
                case_exec_node = next((n for n in direct_nodes if n.id == "case-exec"), None)
                if test_exec_node:
                    test_execution_service = self.test_execution_service
                    try:
                        await test_execution_service.start_execution(
                            task_id=task_id,
                            android_path=task.target_project_path,
                            selected_ids=None,
                            model_override=None,
                            broadcast_ws=self._broadcast_ws,
                            pipeline_service=self,
                            task_output_path=task.assets_output_path,
                        )
                        # Wait for test-execution to finish before running deferred
                        # nodes (e.g. report) that depend on it.
                        completion_event = test_execution_service.get_completion_event(task_id)
                        if completion_event:
                            await completion_event.wait()
                    except Exception as e:
                        await self.write_node_stdout(task_id, "test-execution", f"[ERROR] 自动启动测试执行失败: {type(e).__name__}: {e}")
                        await self._complete_node(task_id, task, test_exec_node, NodeStatus.FAILED, str(e))
                elif case_exec_node:
                    test_execution_service = self.test_execution_service
                    try:
                        await test_execution_service.start_execution_from_testcases(
                            task_id=task_id,
                            android_path=task.target_project_path or task.assets_output_path or "",
                            single_test_case=task.single_test_case,
                            batch_test_cases=task.batch_test_cases,
                            device_sn_override=task.device_sn,
                            model_override=None,
                            broadcast_ws=self._broadcast_ws,
                            pipeline_service=self,
                            task_output_path=task.assets_output_path,
                        )
                        completion_event = test_execution_service.get_completion_event(task_id)
                        if completion_event:
                            await completion_event.wait()
                    except Exception as e:
                        await self.write_node_stdout(task_id, "case-exec", f"[ERROR] 自动启动用例执行失败: {type(e).__name__}: {e}")
                        await self._complete_node(task_id, task, case_exec_node, NodeStatus.FAILED, str(e))

                # If case-exec failed, skip deferred nodes and mark task as failed
                case_exec_status = next((n.status for n in direct_nodes if n.id == "case-exec"), None)
                if case_exec_status == NodeStatus.FAILED:
                    for node in nodes_to_execute:
                        if node.status == NodeStatus.PENDING:
                            await self._complete_node(task_id, task, node, NodeStatus.SKIPPED, "case-exec failed")
                    task.status = TaskStatus.FAILED
                    task.ended_at = datetime.now()
                    self._persist_task(task)
                    await self._persist_task_async(task)
                    await self._broadcast_ws(task_id, {"type": "task_completed", "task_id": task_id, "status": task.status.value})
                    return

                # Execute deferred nodes that depend on direct nodes
                deferred_node_ids = self._compute_deferred_nodes(nodes_to_execute, {n.id for n in direct_nodes})
                deferred_nodes = [
                    n for n in nodes_to_execute
                    if n.id in deferred_node_ids and n.status == NodeStatus.PENDING
                ]
                if deferred_nodes:
                    # Nodes that should be auto-completed without running an agent
                    auto_complete_ids = {"intelligent-attribution"}
                    # report node is handled directly from test execution results
                    report_nodes = [n for n in deferred_nodes if n.id == "report" and n.status == NodeStatus.PENDING]
                    agent_nodes = [
                        n for n in deferred_nodes
                        if n.id not in auto_complete_ids and n.id != "report"
                    ]
                    skip_nodes = [n for n in deferred_nodes if n.id in auto_complete_ids]

                    # Auto-complete skip nodes (no capability yet)
                    for node in skip_nodes:
                        await self.write_node_stdout(task_id, node.id, "[SKIP] 该节点能力尚未实现，自动跳过")
                        await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)

                    # Generate report directly from test execution results
                    for node in report_nodes:
                        await self._generate_test_report_node(task_id, task, node)

                    # Run remaining deferred nodes through the agent
                    if agent_nodes:
                        deferred_stages = self._compute_stages(agent_nodes)
                        for stage_nodes in deferred_stages:
                            if task.status == TaskStatus.CANCELLED:
                                break
                            pending = [n for n in stage_nodes if n.status == NodeStatus.PENDING]
                            if not pending:
                                continue
                            if len(pending) == 1:
                                await self._run_single_e2e_node(
                                    task_id, task, runner, pending[0],
                                    skill_to_node, prompt_override, all_active_nodes
                                )
                            else:
                                await self._run_parallel_e2e_stage(
                                    task_id, task, runner, pending,
                                    skill_to_node, prompt_override, all_active_nodes
                                )
                    for node in deferred_nodes:
                        if node.status in (NodeStatus.PENDING, NodeStatus.IN_PROGRESS):
                            await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)

                other_direct_nodes = [n for n in direct_nodes if n.id != "test-execution"]
                if other_direct_nodes:
                    await self._broadcast_ws(task_id, {
                        "type": "direct_execution_ready",
                        "task_id": task_id,
                        "direct_nodes": [{"id": n.id, "name": n.name} for n in other_direct_nodes],
                    })
                self._persist_task(task)
                await self._persist_task_async(task)
                await self._broadcast_ws(task_id, {
                    "type": "task_completed",
                    "task_id": task_id,
                    "status": task.status.value,
                })
                return

            # Compute direct/deferred node IDs for stage filtering
            direct_node_ids = {n.id for n in direct_nodes}
            deferred_node_ids = self._compute_deferred_nodes(nodes_to_execute, direct_node_ids)

            async def run_nodes_by_stage(stage_nodes_source: List[PipelineNode]) -> bool:
                stages = self._compute_stages(stage_nodes_source)
                for stage_nodes in stages:
                    if task.status != TaskStatus.RUNNING:
                        return False

                    pending_in_stage = [
                        n for n in stage_nodes
                        if n.status == NodeStatus.PENDING
                        and n.id not in direct_node_ids
                        and n.id not in deferred_node_ids
                    ]
                    if not pending_in_stage:
                        continue

                    if len(pending_in_stage) == 1:
                        await self._run_single_e2e_node(
                            task_id,
                            task,
                            runner,
                            pending_in_stage[0],
                            skill_to_node,
                            prompt_override,
                            all_active_nodes,
                        )
                    else:
                        await self._run_parallel_e2e_stage(
                            task_id,
                            task,
                            runner,
                            pending_in_stage,
                            skill_to_node,
                            prompt_override,
                            all_active_nodes,
                        )

                return task.status == TaskStatus.RUNNING

            edge_indices = self._migrate_validate_edge_indices(nodes_to_execute)
            if edge_indices:
                migrate_index, validate_index = edge_indices
                (
                    pre_loop_nodes,
                    migrate_node,
                    validate_node,
                    parallel_loop_nodes,
                    post_loop_nodes,
                ) = self._split_migrate_validate_loop_nodes(
                    execution_nodes,
                    nodes_to_execute,
                    migrate_index,
                    validate_index,
                )

                if pre_loop_nodes:
                    pre_loop_completed = await run_nodes_by_stage(pre_loop_nodes)
                    if not pre_loop_completed:
                        await self._cleanup_processes(task_id, "terminated")
                        return

                loop_task = self.task_supervisor.submit(
                    task_id, lambda: self._run_migrate_validate_edge_loop(
                        task_id, task, migrate_node, validate_node, runner,
                        max_rounds=max(
                            1,
                            validate_node.max_rounds
                            - self._migrate_validate_resume_round_offsets.get(task_id, 0),
                        ),
                        prompt_override=prompt_override,
                        round_offset=self._migrate_validate_resume_round_offsets.pop(task_id, 0),
                    ),
                    node_id="migrate-validate-loop", name="_run_migrate_validate_edge_loop", owner="pipeline",
                )
                parallel_task = (
                    self.task_supervisor.submit(
                        task_id, lambda: run_nodes_by_stage(parallel_loop_nodes),
                        node_id="parallel-loop-nodes", name="run_nodes_by_stage", owner="pipeline",
                    )
                    if parallel_loop_nodes
                    else None
                )
                branch_tasks = [loop_task] + ([parallel_task] if parallel_task else [])
                pending_branches = set(branch_tasks)
                branches_passed = True
                try:
                    while pending_branches:
                        done, pending_branches = await asyncio.wait(
                            pending_branches,
                            return_when=asyncio.FIRST_COMPLETED,
                        )
                        if not all(completed.result() for completed in done):
                            branches_passed = False
                            for pending in pending_branches:
                                pending.cancel()
                            await asyncio.gather(*pending_branches, return_exceptions=True)
                            break
                except BaseException:
                    for branch_task in branch_tasks:
                        if not branch_task.done():
                            branch_task.cancel()
                    await asyncio.gather(*branch_tasks, return_exceptions=True)
                    raise

                if not branches_passed:
                    await self._cleanup_processes(task_id, "terminated")
                    return

                if post_loop_nodes:
                    post_loop_completed = await run_nodes_by_stage(post_loop_nodes)
                    if not post_loop_completed:
                        await self._cleanup_processes(task_id, "terminated")
                        return
            else:
                nodes_completed = await run_nodes_by_stage(nodes_to_execute)
                if not nodes_completed:
                    await self._cleanup_processes(task_id, "terminated")
                    return

            # ── D2C build + fidelity-score nodes (after ui-generate E2E) ──
            if d2c_build_nodes:
                for node in d2c_build_nodes:
                    await self._run_d2c_build_node(task_id, task, node, runner, all_active_nodes)
                    # If build failed and marked task as FAILED, skip fidelity
                    if task.status != TaskStatus.RUNNING:
                        break
            if d2c_fidelity_nodes and task.status == TaskStatus.RUNNING:
                for node in d2c_fidelity_nodes:
                    await self._run_d2c_fidelity_node(task_id, task, node, runner, all_active_nodes)

            # Mark remaining non-direct, non-deferred nodes: IN_PROGRESS → COMPLETED, PENDING → COMPLETED
            for node in flat_nodes:
                if node.id in direct_node_ids or node.id in deferred_node_ids:
                    continue
                if node.status in (NodeStatus.PENDING, NodeStatus.IN_PROGRESS):
                    await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)

            # Mark parent loop nodes as completed
            for node in task.pipeline.nodes:
                if node.is_loop and node.status != NodeStatus.COMPLETED:
                    node.status = NodeStatus.COMPLETED
                    node.ended_at = datetime.now()
                    if node.started_at and node.ended_at:
                        node.duration_seconds = (node.ended_at - node.started_at).total_seconds()

            await self._enforce_benchmark_artifact_gate(task_id, task, nodes_to_execute)

            for node in normalize_nodes:
                await self._run_benchmark_artifact_normalize_node(task_id, task, node)

            for node in auto_direct_nodes:
                await self._run_benchmark_score_node(task_id, task, node)

            # Benchmark evidence and code-quality scoring must survive an
            # external signing/HDC/device blocker.  Package/device readiness is
            # enforced afterwards as a separate terminal gate.
            if not await self._enforce_harmony_hap_packaging_gate(task_id, task):
                await self._cleanup_processes(task_id, "terminated")
                return

            # If there are direct nodes, pause pipeline and wait for frontend to trigger them.
            # Exception: test-execution / case-exec node is auto-triggered (full suite) so the pipeline
            # runs to completion without manual interaction.
            test_exec_node = next((n for n in direct_nodes if n.id == "test-execution"), None)
            case_exec_node = next((n for n in direct_nodes if n.id == "case-exec"), None)
            auto_exec_node = test_exec_node or case_exec_node
            auto_exec_ids = {"test-execution", "case-exec"}
            other_direct_nodes = [n for n in direct_nodes if n.id not in auto_exec_ids]

            if test_exec_node:
                test_execution_service = self.test_execution_service
                try:
                    functional_migrate = next(
                        (node for node in flat_nodes if node.id == "incremental-migrate"), None
                    )
                    functional_validate = self._find_validate_node(flat_nodes)
                    if functional_migrate and functional_validate:
                        functional_passed = await self._run_functional_test_remediation_loop(
                            task_id,
                            task,
                            test_execution_service,
                            runner,
                            functional_migrate,
                            functional_validate,
                            max_rounds=3,
                            prompt_override=prompt_override,
                        )
                        if not functional_passed:
                            await self._cleanup_processes(task_id, "terminated")
                            return
                    else:
                        await test_execution_service.start_execution(
                            task_id=task_id,
                            android_path=task.target_project_path,
                            selected_ids=None,
                            model_override=None,
                            broadcast_ws=self._broadcast_ws,
                            pipeline_service=self,
                            task_output_path=task.assets_output_path,
                        )
                        completion_event = test_execution_service.get_completion_event(task_id)
                        if completion_event:
                            await completion_event.wait()
                except Exception as e:
                    await self.write_node_stdout(task_id, "test-execution", f"[ERROR] 自动启动测试执行失败: {type(e).__name__}: {e}")
                    await self._complete_node(task_id, task, test_exec_node, NodeStatus.FAILED, str(e))
                    task.status = TaskStatus.FAILED
                    task.ended_at = datetime.now()
                    await self._persist_task_async(task)
                    return
            elif case_exec_node:
                test_execution_service = self.test_execution_service
                try:
                    await test_execution_service.start_execution_from_testcases(
                        task_id=task_id,
                        android_path=task.target_project_path or task.assets_output_path or "",
                        single_test_case=task.single_test_case,
                        batch_test_cases=task.batch_test_cases,
                        device_sn_override=task.device_sn,
                        model_override=None,
                        broadcast_ws=self._broadcast_ws,
                        pipeline_service=self,
                        task_output_path=task.assets_output_path,
                    )
                    completion_event = test_execution_service.get_completion_event(task_id)
                    if completion_event:
                        await completion_event.wait()
                except Exception as e:
                    await self.write_node_stdout(task_id, "case-exec", f"[ERROR] 自动启动用例执行失败: {type(e).__name__}: {e}")
                    await self._complete_node(task_id, task, case_exec_node, NodeStatus.FAILED, str(e))
                    task.status = TaskStatus.FAILED
                    task.ended_at = datetime.now()
                    await self._persist_task_async(task)
                    return

                # If case-exec failed in background, skip deferred nodes
                if case_exec_node.status == NodeStatus.FAILED:
                    for node in nodes_to_execute:
                        if node.status == NodeStatus.PENDING:
                            await self._complete_node(task_id, task, node, NodeStatus.SKIPPED, "case-exec failed")
                    task.status = TaskStatus.FAILED
                    task.ended_at = datetime.now()
                    self._persist_task(task)
                    await self._persist_task_async(task)
                    await self._broadcast_ws(task_id, {"type": "task_completed", "task_id": task_id, "status": task.status.value})
                    return

                # Execute deferred nodes (e.g. report) that depend on direct
                # nodes, now that the direct nodes have finished.
                deferred_nodes = [
                    n for n in nodes_to_execute
                    if n.id in deferred_node_ids and n.status == NodeStatus.PENDING
                ]
                # Re-compute stages for deferred nodes only
                if deferred_nodes:
                    # Nodes that should be auto-completed without running an agent
                    auto_complete_ids = {"intelligent-attribution"}
                    agent_nodes = [n for n in deferred_nodes if n.id not in auto_complete_ids]
                    skip_nodes = [n for n in deferred_nodes if n.id in auto_complete_ids]

                    # Auto-complete skip nodes (no capability yet)
                    for node in skip_nodes:
                        await self.write_node_stdout(task_id, node.id, "[SKIP] 该节点能力尚未实现，自动跳过")
                        await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)

                    if agent_nodes:
                        deferred_stages = self._compute_stages(agent_nodes)
                        for stage_nodes in deferred_stages:
                            if task.status == TaskStatus.CANCELLED:
                                break
                            pending = [n for n in stage_nodes if n.status == NodeStatus.PENDING]
                            if not pending:
                                continue
                            if len(pending) == 1:
                                await self._run_single_e2e_node(
                                    task_id, task, runner, pending[0],
                                    skill_to_node, prompt_override, all_active_nodes
                                )
                            else:
                                await self._run_parallel_e2e_stage(
                                    task_id, task, runner, pending,
                                    skill_to_node, prompt_override, all_active_nodes
                                )
                    # Mark any remaining deferred nodes as completed
                    for node in deferred_nodes:
                        if node.status in (NodeStatus.PENDING, NodeStatus.IN_PROGRESS):
                            await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)

            if other_direct_nodes:
                direct_node_info = [{"id": n.id, "name": n.name} for n in other_direct_nodes]
                await self._broadcast_ws(task_id, {
                    "type": "direct_execution_ready",
                    "task_id": task_id,
                    "direct_nodes": direct_node_info,
                })
                self._persist_task(task)
                await self._cleanup_processes(task_id, "terminated")
                await self._persist_task_async(task)
                await self._broadcast_ws(task_id, {
                    "type": "task_completed",
                    "task_id": task_id,
                    "status": task.status.value,
                })
                return

            if task.status == TaskStatus.RUNNING:
                task.status = TaskStatus.COMPLETED
                task.ended_at = datetime.now()

                done_line = f"═══ E2E PIPELINE COMPLETED ═══"
                for node in flat_nodes:
                    self._stdout_buffers[task_id][node.id].append(done_line)
                    node.stdout_lines.append(done_line)
                    await self._broadcast_ws(task_id, {
                        "type": "stdout_line",
                        "task_id": task_id,
                        "node_id": node.id,
                        "line": done_line,
                    })

            await self._cleanup_processes(task_id, "terminated")

        except Exception as e:
            # Mark active node as failed
            for node_to_fail in list(all_active_nodes):
                if node_to_fail.status == NodeStatus.IN_PROGRESS:
                    await self._complete_node(task_id, task, node_to_fail, NodeStatus.FAILED, str(e))
            # Mark remaining pending/in_progress flat nodes as failed
            for node in flat_nodes:
                if node.status in (NodeStatus.PENDING, NodeStatus.IN_PROGRESS):
                    await self._complete_node(task_id, task, node, NodeStatus.FAILED, str(e))
            # Mark direct/prepare/normalize/score nodes as failed too — they
            # were removed from flat_nodes (line ~647) so the loop above
            # skips them, leaving them stuck in PENDING forever.
            for node in direct_nodes + prepare_nodes + normalize_nodes + auto_direct_nodes + d2c_fetch_nodes + d2c_build_nodes + d2c_fidelity_nodes:
                if node.status in (NodeStatus.PENDING, NodeStatus.IN_PROGRESS):
                    await self._complete_node(task_id, task, node, NodeStatus.FAILED, str(e))
            # Mark parent loop/container nodes as failed too
            for node in task.pipeline.nodes:
                if node.is_loop and node.status not in (NodeStatus.COMPLETED, NodeStatus.FAILED):
                    node.status = NodeStatus.FAILED
                    node.ended_at = datetime.now()
                    if node.started_at and node.ended_at:
                        node.duration_seconds = (node.ended_at - node.started_at).total_seconds()
                    node.error_message = str(e)
            task.status = TaskStatus.FAILED
            task.ended_at = datetime.now()

            error_line = f"[ERROR] Task failed: {str(e)}"

            # Push the error line only to the node(s) that were active when
            # the exception was raised — not every node in the pipeline.
            for node in all_active_nodes:
                if task_id in self._stdout_buffers and node.id in self._stdout_buffers[task_id]:
                    self._stdout_buffers[task_id][node.id].append(error_line)
                node.stdout_lines.append(error_line)
                await self._broadcast_ws(task_id, {
                    "type": "stdout_line",
                    "task_id": task_id,
                    "node_id": node.id,
                    "line": error_line,
                })

            await self._broadcast_ws(task_id, {"type": "task_failed", "task_id": task_id, "error": str(e)})

            # Kill any surviving OS processes — _cleanup_processes only updates
            # in-memory tracking state without sending kill signals, so agent
            # subprocesses keep running after the task is marked FAILED.
            await self._kill_all_processes(task_id)

        await self._persist_task_async(task)
        await self._broadcast_ws(task_id, {
            "type": "task_completed",
            "task_id": task_id,
            "status": task.status.value,
        })
        # Clean up uploaded fidelity files after task finishes
        self._cleanup_uploaded_files(task)
        # Remove from running async tasks so the task can be deleted

    async def _generate_test_report_node(
        self,
        task_id: str,
        task: TaskExecution,
        node: PipelineNode,
    ):
        """Generate a test report directly from test execution results.

        Instead of launching a coding agent, this reads the summary.json and
        task_results.jsonl already produced by the AutoTestAgent (case-exec)
        and writes a consolidated markdown report.
        """
        assets_path = task.assets_output_path or ""
        if not assets_path:
            await self._complete_node(task_id, task, node, NodeStatus.SKIPPED, "no assets_output_path")
            return

        base_dir = Path(assets_path) / "test_execution" / "reports"
        if not base_dir.is_dir():
            await self._complete_node(task_id, task, node, NodeStatus.SKIPPED, "no test execution reports found")
            return

        report_dirs = sorted([d for d in base_dir.iterdir() if d.is_dir()], key=lambda d: d.name)
        if not report_dirs:
            await self._complete_node(task_id, task, node, NodeStatus.SKIPPED, "no test run directories found")
            return

        latest_dir = report_dirs[-1]
        await self.write_node_stdout(task_id, node.id, f"[report] Reading test results from: {latest_dir}")

        summary_file = latest_dir / "summary.json"
        results_file = latest_dir / "task_results.jsonl"

        summary = {}
        if summary_file.exists():
            try:
                summary = json.loads(summary_file.read_text(encoding="utf-8"))
            except Exception:
                pass

        results = []
        if results_file.exists():
            for line in results_file.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line:
                    try:
                        results.append(json.loads(line))
                    except Exception:
                        pass

        if not summary and not results:
            await self._complete_node(task_id, task, node, NodeStatus.FAILED, "no test results data found")
            return

        total = summary.get("total_cases", len(results))
        passed = summary.get("pass_count", sum(1 for r in results if r.get("status") == "PASS"))
        failed = summary.get("fail_count", sum(1 for r in results if r.get("status") == "FAIL"))
        unknown = summary.get("unknown_count", sum(1 for r in results if r.get("status") not in ("PASS", "FAIL")))
        pass_rate = summary.get("pass_rate", f"{(passed / total * 100):.2f}%" if total else "N/A")

        lines = []
        lines.append("# 测试执行报告")
        lines.append("")
        lines.append(f"**任务ID**: {task_id}")
        lines.append(f"**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("")
        lines.append("## 汇总")
        lines.append("")
        lines.append(f"| 指标 | 数值 |")
        lines.append(f"|------|------|")
        lines.append(f"| 总用例数 | {total} |")
        lines.append(f"| 通过 | {passed} |")
        lines.append(f"| 失败 | {failed} |")
        lines.append(f"| 未知 | {unknown} |")
        lines.append(f"| 通过率 | {pass_rate} |")
        if summary.get("start_time"):
            lines.append(f"| 开始时间 | {summary['start_time']} |")
        if summary.get("end_time"):
            lines.append(f"| 结束时间 | {summary['end_time']} |")
        if summary.get("avg_duration"):
            lines.append(f"| 平均耗时 | {summary['avg_duration']:.1f}s |")
        lines.append("")
        lines.append("## 用例详情")
        lines.append("")
        if results:
            lines.append("| # | 用例名称 | 状态 | 耗时(s) | 原因 |")
            lines.append("|---|---------|------|---------|------|")
            for i, r in enumerate(results, 1):
                name = r.get("case_name", "unknown")
                status = r.get("status", "UNKNOWN")
                duration = r.get("duration_seconds", 0)
                reason = r.get("reason", "")
                lines.append(f"| {i} | {name} | {status} | {duration:.1f} | {reason} |")
        else:
            lines.append("无详细用例结果数据。")
        lines.append("")
        lines.append("## 失败分析")
        lines.append("")
        failed_cases = [r for r in results if r.get("status") == "FAIL"]
        if failed_cases:
            for r in failed_cases:
                lines.append(f"### {r.get('case_name', 'unknown')}")
                lines.append(f"- **状态**: FAIL")
                lines.append(f"- **原因**: {r.get('reason', 'N/A')}")
                report_dir = r.get("report_dir", "")
                if report_dir:
                    lines.append(f"- **报告目录**: {report_dir}")
                lines.append("")
        else:
            lines.append("无失败用例。")
        lines.append("")

        report_text = "\n".join(lines)
        report_dir = Path(assets_path) / "reports"
        report_dir.mkdir(parents=True, exist_ok=True)
        report_file = report_dir / "test_report.md"
        report_file.write_text(report_text, encoding="utf-8")

        await self.write_node_stdout(task_id, node.id, f"[report] 报告已生成: {report_file}")
        await self.write_node_stdout(task_id, node.id, f"[report] 通过 {passed}/{total} ({pass_rate})")
        await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)

    async def _run_single_e2e_node(
        self,
        task_id: str,
        task: TaskExecution,
        runner: AgentRunner,
        node: PipelineNode,
        skill_to_node: dict,
        prompt_override: Optional[str],
        all_active_nodes: List[PipelineNode],
        mirror_to_node_id: Optional[str] = None,
    ):
        """Run a single E2E node in its own opencode process.

        This is the building block for both serial and parallel stage execution.

        Args:
            mirror_to_node_id: If set, every stdout line emitted by this node's
                agent will also be appended to this node_id's stdout buffer
                (and SSE stream). Used by platform-executed nodes (e.g.
                react-preview / build / fidelity) to surface the fix-loop
                agent's output on the parent platform node, so the user can
                see the entire flow in one place.
        """
        # For e2e-test-design, each node should only see its own EXECUTION
        # PIPELINE steps. The full multi-step prompt_override causes later
        # nodes (e.g. testcase-gen) to re-execute earlier steps (e.g.
        # feature-checklist-gen), which deletes intermediate artifacts like
        # feature_tree_en.json. Instead, let build_e2e_prompt([node]) generate
        # a single-step prompt, and only carry over the user's feature
        # selection block if present.
        effective_prompt_override = prompt_override
        if task.scenario_id in {
            "full-migration-android-to-kmp",
            "full-migration-android-to-kmp-validate-loop",
            "incremental-android-to-kmp",
            "full-migration-android-to-kmp-benchmark",
            "full-migration-android-to-arkts",
            "incremental-android-to-arkts",
        }:
            effective_prompt_override = self._build_node_scoped_prompt(
                runner,
                node,
                task.android_project_path,
                task.target_project_path,
                task.assets_output_path or "",
                prompt_override,
                task.scenario_id,
            )
        elif task.scenario_id == "e2e-test-design":
            selection_block = runner._feature_selection_block(prompt_override or "")
            effective_prompt_override = selection_block if selection_block else None

        boundary_service = NodeBoundaryService()
        is_analysis_node = node.id in {"analyze", "diff-analyze"} or (
            node.skill == "android-project-analyst-team"
        )
        protected_contract_path = self._task_kmp_artifact_root(task) / "migration_contract.json"
        protect_upstream_contract = (
            task.scenario_id in self.PRODUCT_KMP_SCENARIO_IDS
            and not is_analysis_node
            and (
                node.id in {"incremental-migrate", "migrate", "validate", "phase3-validate"}
                or node.skill in {
                    "android-to-kmp-migrator-team",
                    "kmp-test-validator-team",
                }
            )
        )
        protected_contract_snapshots: dict[Path, bytes] = {}
        if protect_upstream_contract and protected_contract_path.is_file():
            try:
                protected_contract_snapshots[protected_contract_path] = (
                    protected_contract_path.read_bytes()
                )
                protected_contract = json.loads(
                    protected_contract_path.read_text(encoding="utf-8")
                )
                for shard_ref in (
                    protected_contract.get("contractShards", [])
                    if isinstance(protected_contract, dict)
                    else []
                ):
                    if not isinstance(shard_ref, dict):
                        continue
                    raw_path = shard_ref.get("path")
                    if (
                        not isinstance(raw_path, str)
                        or not raw_path.startswith("contract-shards/")
                        or ".." in Path(raw_path).parts
                    ):
                        continue
                    shard_path = protected_contract_path.parent / raw_path
                    if shard_path.is_file():
                        protected_contract_snapshots[shard_path] = shard_path.read_bytes()
            except (OSError, json.JSONDecodeError):
                protected_contract_snapshots = {}
        command_violation: Optional[str] = None

        local_skill_map: Dict[str, PipelineNode] = {}
        if node.is_loop and node.sub_nodes:
            for sn in node.sub_nodes:
                if sn.skill:
                    local_skill_map[sn.skill] = sn
                local_skill_map[sn.id] = sn
        else:
            if node.skill:
                local_skill_map[node.skill] = node
            local_skill_map[node.id] = node

        active_node: Optional[PipelineNode] = None
        active_nodes: List[PipelineNode] = []
        # Track PIDs spawned by THIS node so we can deregister them when the
        # agent process exits, preventing stale "running" entries from
        # lingering across subsequent pipeline stages.
        local_pids: List[int] = []

        agent_gen = runner.run_e2e(
            nodes=[node],
            android_path=task.android_project_path,
            target_path=task.target_project_path,
            output_path=task.assets_output_path or "",
            custom_prompt=effective_prompt_override,
        )
        async for line in agent_gen:
            if task.status == TaskStatus.CANCELLED:
                break

            bash_command = boundary_service.extract_bash_command(line)
            if bash_command:
                command_violation = boundary_service.forbidden_command_for_node(
                    node.id, bash_command
                )
                if command_violation:
                    await self._kill_all_processes(task_id)
                    break

            # PID marker
            if line.startswith("__PID__:"):
                parts = line.split(":")
                if len(parts) >= 3:
                    pid = int(parts[1])
                    agent_type = parts[2] if len(parts) > 2 else "unknown"
                    proc_info = ProcessInfo(
                        pid=pid, task_id=task_id, agent_type=agent_type, status="running",
                    )
                    key = f"{task_id}:{pid}"
                    self._running_processes[key] = proc_info
                    self.task_supervisor.register_pid(
                        task_id,
                        pid,
                        node_id=node.id,
                        name=f"agent-{agent_type}",
                        owner="agent",
                    )
                    local_pids.append(pid)
                    await self._broadcast_process_update(task_id, proc_info)
                continue

            # Skill activation marker
            if line.startswith("__SKILL__:"):
                skill_name = line[10:].strip()
                new_node = local_skill_map.get(skill_name) or skill_to_node.get(skill_name)
                if new_node and new_node is not active_node:
                    # Complete previous active nodes
                    for node_to_complete in list(active_nodes):
                        if node_to_complete.status == NodeStatus.IN_PROGRESS:
                            ok = await self._translate_node_artifacts(task_id, task, node_to_complete)
                            _status = NodeStatus.COMPLETED if ok else NodeStatus.FAILED
                            _err = None if ok else "English artifact translation failed"
                            await self._complete_node(task_id, task, node_to_complete, _status, _err)
                            try:
                                all_active_nodes.remove(node_to_complete)
                            except ValueError:
                                pass
                    active_nodes = []

                    active_node = new_node
                    await self._activate_node_with_parent(task_id, task, active_node)
                    if active_node not in active_nodes:
                        active_nodes.append(active_node)
                    if active_node not in all_active_nodes:
                        all_active_nodes.append(active_node)

                    # Broadcast loop round info
                    for parent_node in task.pipeline.nodes:
                        if parent_node.is_loop and active_node in parent_node.sub_nodes:
                            round_num = parent_node.current_round + 1
                            parent_node.current_round = round_num
                            await self._broadcast_ws(task_id, {
                                "type": "loop_round_changed",
                                "task_id": task_id,
                                "node_id": parent_node.id,
                                "round": round_num,
                                "max_rounds": parent_node.max_rounds,
                            })
                            break
                continue

            # Natural language step inference
            inferred = self._infer_natural_language_step_node(line, local_skill_map)
            if inferred and inferred is not active_node and inferred.status != NodeStatus.COMPLETED:
                for node_to_complete in list(active_nodes):
                    if node_to_complete.status == NodeStatus.IN_PROGRESS:
                        await self._complete_node(task_id, task, node_to_complete, NodeStatus.COMPLETED)
                        try:
                            all_active_nodes.remove(node_to_complete)
                        except ValueError:
                            pass
                active_nodes = []
                active_node = inferred
                await self._activate_node_with_parent(task_id, task, active_node)
                active_nodes.append(active_node)
                if active_node not in all_active_nodes:
                    all_active_nodes.append(active_node)

            # Regular stdout line
            target_nodes = [n for n in active_nodes if n.status == NodeStatus.IN_PROGRESS]
            if not target_nodes:
                if not active_node:
                    # Auto-activate the first node in this stage
                    if node.is_loop and node.sub_nodes:
                        active_node = node.sub_nodes[0]
                    else:
                        active_node = node
                    await self._activate_node_with_parent(task_id, task, active_node)
                    active_nodes = [active_node]
                    if active_node not in all_active_nodes:
                        all_active_nodes.append(active_node)
                target_nodes = [active_node] if active_node else []

            for target_node in target_nodes:
                if not target_node:
                    continue
                node_key = target_node.id
                self._stdout_buffers[task_id][node_key].append(line)
                target_node.stdout_lines.append(line)
                self._append_migrate_validate_round_log(task_id, node_key, line)
                if node_key in self._sse_queues.get(task_id, {}):
                    await self._sse_queues[task_id][node_key].put(line)
                await self._broadcast_ws(task_id, {
                    "type": "stdout_line",
                    "task_id": task_id,
                    "node_id": node_key,
                    "line": line,
                })
                # Mirror to a platform parent node (e.g. react-preview) so the
                # user sees the fix-loop agent output in the same stream.
                if mirror_to_node_id and node_key != mirror_to_node_id:
                    mirror_node = next((n for n in task.pipeline.nodes if n.id == mirror_to_node_id), None)
                    if mirror_node:
                        self._stdout_buffers[task_id][mirror_to_node_id].append(line)
                        mirror_node.stdout_lines.append(line)
                        if mirror_to_node_id in self._sse_queues.get(task_id, {}):
                            await self._sse_queues[task_id][mirror_to_node_id].put(line)
                        await self._broadcast_ws(task_id, {
                            "type": "stdout_line",
                            "task_id": task_id,
                            "node_id": mirror_to_node_id,
                            "line": line,
                        })
                # Mirror to parent loop node
                for parent_node in task.pipeline.nodes:
                    if parent_node.is_loop and parent_node.sub_nodes:
                        if any(sn.id == node_key for sn in parent_node.sub_nodes):
                            parent_key = parent_node.id
                            self._stdout_buffers[task_id][parent_key].append(line)
                            parent_node.stdout_lines.append(line)
                            if parent_key in self._sse_queues.get(task_id, {}):
                                await self._sse_queues[task_id][parent_key].put(line)
                            await self._broadcast_ws(task_id, {
                                "type": "stdout_line",
                                "task_id": task_id,
                                "node_id": parent_key,
                                "line": line,
                            })
                            break

        # Deregister processes spawned by this node now that the agent has
        # exited. Without this, stale "running" entries persist in
        # _running_processes until the entire pipeline finishes, causing the
        # process list UI to show ghost processes from prior stages.
        for pid in local_pids:
            key = f"{task_id}:{pid}"
            proc_info = self._running_processes.get(key)
            if proc_info and proc_info.status == "running":
                proc_info.status = "terminated"
                await self._broadcast_process_update(task_id, proc_info)
                del self._running_processes[key]
                self.task_supervisor.unregister_process(task_id, pid)

        if protected_contract_snapshots:
            mutated_contract_paths: list[Path] = []
            mutated_contract_bytes: dict[Path, bytes | None] = {}
            restore_errors: list[str] = []
            for protected_path, protected_snapshot in protected_contract_snapshots.items():
                try:
                    current_contract = (
                        protected_path.read_bytes()
                        if protected_path.is_file()
                        else None
                    )
                except OSError:
                    current_contract = None
                if current_contract == protected_snapshot:
                    continue
                mutated_contract_paths.append(protected_path)
                mutated_contract_bytes[protected_path] = current_contract
            if mutated_contract_paths:
                round_context = self._migrate_validate_round_contexts.get(task_id)
                is_migration_node = node.id in {"incremental-migrate", "migrate"} or (
                    node.skill == "android-to-kmp-migrator-team"
                )
                amendment_allowed = False
                amendment_details: dict[str, Any] = {
                    "reason": "contract shards or analysis-owned contract facts changed"
                }
                if (
                    round_context
                    and is_migration_node
                    and mutated_contract_paths == [protected_contract_path]
                    and mutated_contract_bytes.get(protected_contract_path) is not None
                ):
                    amendment_allowed, amendment_details = (
                        self._controlled_contract_route_amendment(
                            protected_contract_snapshots[protected_contract_path],
                            mutated_contract_bytes[protected_contract_path] or b"",
                            round_context["round_root"] / "migration_fix_request.json",
                        )
                    )
                    if amendment_allowed:
                        contract_errors = self._canonical_artifact_validation_errors(
                            task,
                            protected_contract_path,
                            "migration_contract.json",
                        )
                        if contract_errors:
                            amendment_allowed = False
                            amendment_details = {
                                **amendment_details,
                                "reason": "amended contract failed validation",
                                "validationErrors": contract_errors[:20],
                            }

                if amendment_allowed and round_context:
                    audit_path = self._write_contract_amendment_audit(
                        round_context["round_root"],
                        node_id=node.id,
                        contract_path=protected_contract_path,
                        before_bytes=protected_contract_snapshots[protected_contract_path],
                        after_bytes=mutated_contract_bytes[protected_contract_path] or b"",
                        accepted=True,
                        details=amendment_details,
                    )
                    round_context["contract_amendment"] = str(audit_path)
                    await self.write_node_stdout(
                        task_id,
                        node.id,
                        "[node-boundary] accepted remediation-scoped target-route "
                        f"contract amendment; audit={audit_path}",
                    )
                else:
                    for protected_path in mutated_contract_paths:
                        protected_snapshot = protected_contract_snapshots[protected_path]
                        protected_path.parent.mkdir(parents=True, exist_ok=True)
                        temp_path = protected_path.parent / (
                            f".{protected_path.name}.restore-{os.getpid()}-{uuid.uuid4().hex}.tmp"
                        )
                        try:
                            temp_path.write_bytes(protected_snapshot)
                            os.replace(temp_path, protected_path)
                        except OSError as exc:
                            restore_errors.append(f"{protected_path}: {exc}")
                            try:
                                temp_path.unlink(missing_ok=True)
                            except OSError:
                                pass
                restore_detail = (
                    f"; restore_failed: {', '.join(restore_errors)}"
                    if restore_errors
                    else ""
                )
                if not amendment_allowed:
                    error = (
                        "upstream_contract_mutation_restored: migrate/validate nodes may not "
                        "rewrite analysis-owned contract facts: "
                        f"{', '.join(str(path) for path in mutated_contract_paths)}; "
                        f"reason={amendment_details.get('reason', 'not authorized')}"
                        f"{restore_detail}"
                    )
                    if round_context and is_migration_node and not restore_errors:
                        audit_path = self._write_contract_amendment_audit(
                            round_context["round_root"],
                            node_id=node.id,
                            contract_path=protected_contract_path,
                            before_bytes=protected_contract_snapshots[protected_contract_path],
                            after_bytes=(
                                mutated_contract_bytes.get(protected_contract_path) or b""
                            ),
                            accepted=False,
                            details=amendment_details,
                        )
                        round_context["contract_boundary_issue"] = {
                            "id": f"contract-boundary-restored-round-{round_context['round']}",
                            "type": "contract_boundary_restored",
                            "severity": "high",
                            "contractRef": str(protected_contract_path),
                            "evidence": error,
                            "expected": (
                                "Keep source/scope/acceptance facts immutable; amend only a "
                                "fix-request-authorized platform target route or reconcile code "
                                "and ledger to the existing contract"
                            ),
                            "actual": "Unauthorized contract edits were restored automatically",
                            "suggestedFixScope": [
                                str(Path(task.target_project_path).expanduser()),
                                str(self._task_kmp_artifact_root(task) / "implementation_ledger.json"),
                            ],
                            "rerunRequired": [node.id, "validate"],
                            "responsibleLayer": "contract target-route reconciliation",
                            "audit": str(audit_path),
                        }
                        await self.write_node_stdout(
                            task_id,
                            node.id,
                            f"[node-boundary] {error}; queued as recoverable loop issue",
                        )
                        await self._complete_node(
                            task_id, task, node, NodeStatus.COMPLETED
                        )
                        return
                    await self.write_node_stdout(task_id, node.id, f"[node-boundary] {error}")
                    await self._complete_node(task_id, task, node, NodeStatus.FAILED, error)
                    task.status = TaskStatus.FAILED
                    task.ended_at = datetime.now()
                    await self._persist_task_async(task)
                    await self._broadcast_ws(task_id, {
                        "type": "task_failed", "task_id": task_id, "error": error,
                    })
                    return

        if command_violation:
            violation_prefix = (
                "analysis_phase_command_violation"
                if is_analysis_node
                else "agent_command_violation"
            )
            error = f"{violation_prefix}: {command_violation}"
            await self.write_node_stdout(task_id, node.id, f"[node-boundary] {error}")
            await self._complete_node(task_id, task, node, NodeStatus.FAILED, error)
            task.status = TaskStatus.FAILED
            task.ended_at = datetime.now()
            await self._persist_task_async(task)
            await self._broadcast_ws(task_id, {
                "type": "task_failed", "task_id": task_id, "error": error,
            })
            return

        if (
            node.id in {"diff-analyze", "incremental-migrate", "analyze", "migrate", "validate", "test-design"}
            or node.skill in {
                "android-project-analyst-team",
                "android-to-kmp-migrator-team",
                "kmp-test-validator-team",
                "testcase-gen",
            }
        ):
            gate_ok = await self._ensure_node_artifacts(
                task_id, task, runner, node, effective_prompt_override
            )
            if not gate_ok:
                return

        # Single-skill DFX fallback: if the agent didn't write report.md,
        # extract model text output from stdout and write it as report.md.
        if node.id in self._SINGLE_SKILL_NODE_IDS:
            self._ensure_single_skill_report(task, node)

        # Complete remaining active nodes for this stage
        for node_to_complete in list(active_nodes):
            if node_to_complete.status == NodeStatus.IN_PROGRESS:
                ok = await self._translate_node_artifacts(task_id, task, node_to_complete)
                _status = NodeStatus.COMPLETED if ok else NodeStatus.FAILED
                _err = None if ok else "English artifact translation failed"
                await self._complete_node(task_id, task, node_to_complete, _status, _err)
                try:
                    all_active_nodes.remove(node_to_complete)
                except ValueError:
                    pass

    _SINGLE_SKILL_NODE_IDS = {"jscrash", "arkts-oom", "native-oom", "cppcrash", "appfreeze", "arkts-oom-source"}

    def _ensure_single_skill_report(self, task: TaskExecution, node: PipelineNode) -> None:
        """Fallback: ensure report.md exists in the artifacts directory.

        The agent may write the report to various locations (target_path/,
        target_path/{node_id}/, or effective_output/). This method:
        1. Checks if report.md already exists in the expected artifacts dir
        2. If not, searches common locations where the agent might have written it
        3. If found, copies it to the expected artifacts dir
        4. If not found anywhere, extracts model text from stdout_lines as last resort
        """
        import os
        import shutil
        base = task.assets_output_path or task.target_project_path or ""
        if not base:
            return
        report_dir = os.path.join(base, node.id)
        report_file = os.path.join(report_dir, "report.md")
        # 1. Already exists in artifacts dir
        if os.path.isfile(report_file) and os.path.getsize(report_file) > 0:
            return
        # 2. Search common locations where the agent might have written the report
        target_path = task.target_project_path or ""
        candidate_files = []
        if target_path:
            candidate_files.append(os.path.join(target_path, "report.md"))
            candidate_files.append(os.path.join(target_path, node.id, "report.md"))
        for candidate in candidate_files:
            if os.path.isfile(candidate) and os.path.getsize(candidate) > 0:
                try:
                    os.makedirs(report_dir, exist_ok=True)
                    shutil.copy2(candidate, report_file)
                    logger.info(f"Report copied from {candidate} to {report_file}")
                    return
                except OSError as e:
                    logger.warning(f"Failed to copy report from {candidate}: {e}")
        # 3. Last resort: extract model text from stdout_lines
        report_lines: List[str] = []
        in_model_output = False
        for raw in node.stdout_lines:
            line = raw.rstrip()
            if not line:
                continue
            # Strip leading "[timestamp] " prefix
            content = line
            if line.startswith("[") and "]" in line:
                idx = line.find("]")
                if idx != -1:
                    content = line[idx + 1:].strip()
            # Check for model output marker
            if "🤖" in content and "Model output" in content:
                in_model_output = True
                continue
            # Other event markers (tool calls, tool results, etc.) end model output
            if in_model_output:
                if any(marker in content for marker in ("🔧", "📥", "📝", "📋", "═══", "===")):
                    in_model_output = False
                    continue
                # Strip "│ " prefix (vertical bar + space)
                if content.startswith("│"):
                    text = content[1:].strip()
                    if text:
                        report_lines.append(text)
                else:
                    report_lines.append(content)
        if not report_lines:
            return
        try:
            os.makedirs(report_dir, exist_ok=True)
            header = f"# {node.name} - 分析报告\n\n"
            with open(report_file, "w", encoding="utf-8") as f:
                f.write(header)
                f.write("\n".join(report_lines))
                f.write("\n")
            logger.info(f"Fallback report written to {report_file} ({len(report_lines)} lines)")
        except OSError as e:
            logger.warning(f"Failed to write fallback report to {report_file}: {e}")

    @staticmethod
    def _node_artifact_requirements(
        node_id: str,
        node_skill: Optional[str] = None,
    ) -> dict[str, list[str]]:
        if node_id == "diff-analyze" or node_skill == "android-project-analyst-team":
            return {
                "migration-contract": ["migration_contract.json"],
            }
        if node_id == "incremental-migrate" or node_skill == "android-to-kmp-migrator-team":
            return {
                "implementation-ledger": ["implementation_ledger.json"],
            }
        if node_id in {"validate", "phase3-validate"} or node_skill == "kmp-test-validator-team":
            return {
                "validation-result": ["validation_result.json"],
            }
        if node_id == "test-design" or node_skill == "testcase-gen":
            return {
                "test-intents-zh": ["testcase-gen/test_intents.json"],
                "test-intents-en": ["testcase-gen/test_intents_en.json"],
            }
        return {}

    def _missing_node_artifacts(
        self,
        task: TaskExecution,
        node_id: str,
        node_skill: Optional[str] = None,
    ) -> list[dict]:
        root = self._task_kmp_artifact_root(task)
        requirements = self._node_artifact_requirements(node_id, node_skill)
        missing: list[dict] = []
        for name, candidates in requirements.items():
            valid = False
            validation_errors: list[str] = []
            for relative in candidates:
                path = root / relative
                errors = self._canonical_artifact_validation_errors(task, path, relative)
                if errors:
                    validation_errors.extend(errors)
                    continue
                valid = True
                break
            if not valid:
                item = {"name": name, "acceptedPaths": candidates}
                if validation_errors:
                    item["validationErrors"] = list(dict.fromkeys(validation_errors))[:20]
                missing.append(item)
        return missing

    def _canonical_artifact_validation_errors(
        self,
        task: TaskExecution,
        path: Path,
        relative: str,
    ) -> list[str]:
        if not path.is_file():
            return [f"missing: {path}"]
        try:
            if path.stat().st_size == 0:
                return [f"empty: {path}"]
        except OSError as exc:
            return [f"unreadable: {path}: {exc}"]

        document: Any = None
        if path.suffix == ".json":
            try:
                document = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                return [f"invalid_json: {path}: {exc}"]

        canonical_kinds = {
            "migration_contract.json": "contract",
            "implementation_ledger.json": "ledger",
            "validation_result.json": "result",
        }
        artifact_kind = canonical_kinds.get(relative)
        if artifact_kind:
            validator = (
                Path(__file__).resolve().parents[3]
                / "Skills/android-to-kmp/kmp-migration-orchestrator/scripts/validate_migration_artifacts.py"
            )
            try:
                completed = subprocess.run(
                    [sys.executable, str(validator), "--kind", artifact_kind, str(path)],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=15,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                return [f"validator_unavailable: {path}: {exc}"]
            if completed.returncode != 0:
                detail = (completed.stderr or completed.stdout or "semantic validation failed").strip()
                detail_lines = [line.strip() for line in detail.splitlines() if line.strip()]
                return [
                    f"schema_or_semantic_invalid: {path}: {line}"
                    for line in (detail_lines or ["semantic validation failed"])
                ][:20]

        if (
            relative == "migration_contract.json"
            and task.scenario_id in self.FULL_KMP_SCENARIO_IDS
            and isinstance(document, dict)
        ):
            policy_errors: list[str] = []
            for index, decision in enumerate(document.get("dependencyDecisions") or []):
                if not isinstance(decision, dict):
                    continue
                fallback = decision.get("migrationFallback")
                if not isinstance(fallback, dict) or fallback.get("kind") != "source_derived":
                    continue
                allowed_by = fallback.get("allowedBy") or decision.get("allowedBy")
                if allowed_by == "user_instruction":
                    continue
                decision_id = decision.get("id") or f"dependencyDecisions[{index}]"
                policy_errors.append(
                    "full_project_source_derived_fallback_not_authorized: "
                    f"{decision_id}; use a production replacement, bounded_port, or BLOCKED"
                )
            if policy_errors:
                return policy_errors
        return []

    async def _promote_node_local_canonical_artifacts(
        self,
        task_id: str,
        task: TaskExecution,
        node: PipelineNode,
    ) -> list[str]:
        """Promote valid current-node canonical facts without asking an agent to rewrite them."""
        if not task.assets_output_path:
            return []
        canonical_root = self._task_kmp_artifact_root(task)
        node_root = (
            Path(task.assets_output_path).expanduser()
            / node.id
            / ".a2c"
            / "kmp-migration"
        )
        promoted: list[str] = []
        for candidates in self._node_artifact_requirements(node.id, node.skill).values():
            for relative in candidates:
                destination = canonical_root / relative
                if not self._canonical_artifact_validation_errors(task, destination, relative):
                    break
                source = node_root / relative
                if self._canonical_artifact_validation_errors(task, source, relative):
                    continue
                companion_paths: list[str] = []
                if relative == "migration_contract.json":
                    try:
                        source_contract = json.loads(source.read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError):
                        source_contract = {}
                    for shard_ref in (
                        source_contract.get("contractShards", [])
                        if isinstance(source_contract, dict)
                        else []
                    ):
                        if not isinstance(shard_ref, dict):
                            continue
                        raw_path = shard_ref.get("path")
                        if (
                            not isinstance(raw_path, str)
                            or not raw_path.startswith("contract-shards/")
                            or ".." in Path(raw_path).parts
                        ):
                            continue
                        companion_paths.append(raw_path)

                companions_promoted = True
                for companion_relative in companion_paths:
                    companion_source = node_root / companion_relative
                    companion_destination = canonical_root / companion_relative
                    companion_destination.parent.mkdir(parents=True, exist_ok=True)
                    companion_temp = companion_destination.parent / (
                        f".{companion_destination.name}.promote-"
                        f"{os.getpid()}-{uuid.uuid4().hex}.tmp"
                    )
                    try:
                        shutil.copy2(companion_source, companion_temp)
                        os.replace(companion_temp, companion_destination)
                    except OSError:
                        companions_promoted = False
                        logger.warning(
                            "Failed to promote node-local contract shard %s to %s",
                            companion_source,
                            companion_destination,
                            exc_info=True,
                        )
                        try:
                            companion_temp.unlink(missing_ok=True)
                        except OSError:
                            pass
                        break
                    promoted.append(companion_relative)
                if not companions_promoted:
                    continue

                destination.parent.mkdir(parents=True, exist_ok=True)
                temp_path = destination.parent / (
                    f".{destination.name}.promote-{os.getpid()}-{uuid.uuid4().hex}.tmp"
                )
                try:
                    shutil.copy2(source, temp_path)
                    os.replace(temp_path, destination)
                except OSError:
                    logger.warning(
                        "Failed to promote node-local canonical artifact %s to %s",
                        source,
                        destination,
                        exc_info=True,
                    )
                    try:
                        temp_path.unlink(missing_ok=True)
                    except OSError:
                        pass
                    continue
                promoted.append(relative)
                await self.write_node_stdout(
                    task_id,
                    node.id,
                    f"[artifact-gate] promoted valid node-local artifact without rewrite: "
                    f"{source} -> {destination}",
                )
                break
        return promoted

    async def _ensure_node_artifacts(
        self,
        task_id: str,
        task: TaskExecution,
        runner: AgentRunner,
        node: PipelineNode,
        base_prompt: Optional[str],
    ) -> bool:
        await self._promote_node_local_canonical_artifacts(task_id, task, node)
        missing = self._missing_node_artifacts(task, node.id, node.skill)
        if not missing:
            await self.write_node_stdout(task_id, node.id, "[artifact-gate] passed")
            return True

        artifact_root = self._task_kmp_artifact_root(task)
        request_path = artifact_root / "loops" / "artifact-repair" / node.id / "artifact_fix_request.json"
        request_path.parent.mkdir(parents=True, exist_ok=True)
        request_missing = [
            {
                **item,
                "acceptedPaths": [str((artifact_root / path).resolve()) for path in item["acceptedPaths"]],
            }
            for item in missing
        ]
        request_path.write_text(json.dumps({
            "nodeId": node.id,
            "attempt": 1,
            "artifactRoot": str(artifact_root.resolve()),
            "missingOrInvalidArtifacts": request_missing,
            "constraint": "Only repair listed artifacts; do not execute later pipeline nodes.",
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        await self.write_node_stdout(
            task_id, node.id,
            f"[artifact-gate] missing {', '.join(item['name'] for item in missing)}; repair attempt 1/1",
        )
        shared_contract_root = (
            Path(task.target_project_path).resolve()
            / KMP_SHARED_ASSET_PATH
            / "contracts"
        )
        canonical_repairs = {
            "migration-contract": (
                shared_contract_root / "migration_contract.schema.json",
                "contract",
                artifact_root / "migration_contract.json",
            ),
            "implementation-ledger": (
                shared_contract_root / "implementation_ledger.schema.json",
                "ledger",
                artifact_root / "implementation_ledger.json",
            ),
            "validation-result": (
                shared_contract_root / "validation_result.schema.json",
                "result",
                artifact_root / "validation_result.json",
            ),
        }
        canonical_repair_lines: list[str] = []
        for item in missing:
            repair = canonical_repairs.get(item["name"])
            if not repair:
                continue
            schema_path, artifact_kind, artifact_path = repair
            validator_path = shared_contract_root / "validate_migration_artifacts.py"
            canonical_repair_lines.extend([
                f"Canonical artifact {item['name']}: read and follow {schema_path} exactly.",
                "Do not invent a legacy/custom schema and do not treat JSON parsing as validation.",
                "Use only this task-local validator copied from the Suite; do not copy, replace, or invoke a global/user-installed validator.",
                f"Required semantic command: python3 {validator_path} --kind {artifact_kind} {artifact_path}",
                "The command must exit 0 before stopping.",
            ])
        repair_prompt = (
            f"{base_prompt or ''}\n\nARTIFACT GATE REPAIR MODE\n"
            f"Read {request_path}. Use only {node.skill or node.id}. "
            "Create or repair only the listed current-node artifacts, verify their contents, then stop."
            + ("\n" + "\n".join(canonical_repair_lines) if canonical_repair_lines else "")
        )
        async for line in runner.run_e2e(
            nodes=[node],
            android_path=task.android_project_path,
            target_path=task.target_project_path,
            output_path=task.assets_output_path or "",
            custom_prompt=repair_prompt,
        ):
            if line.startswith("__PID__:") or line.startswith("__SKILL__:"):
                continue
            await self.write_node_stdout(task_id, node.id, line)

        remaining = self._missing_node_artifacts(task, node.id, node.skill)
        if not remaining:
            await self.write_node_stdout(task_id, node.id, "[artifact-gate] passed after repair attempt 1/1")
            return True

        error = "artifact_gate_failed: " + ", ".join(item["name"] for item in remaining)
        await self.write_node_stdout(task_id, node.id, f"[artifact-gate] {error}")
        round_context = self._migrate_validate_round_contexts.get(task_id)
        is_loop_node = (
            isinstance(round_context, dict)
            and (
                node.id in {"incremental-migrate", "migrate", "validate", "phase3-validate"}
                or node.skill in {
                    "android-to-kmp-migrator-team",
                    "kmp-test-validator-team",
                }
            )
        )
        if is_loop_node:
            validation_errors = [
                str(validation_error)
                for item in remaining
                for validation_error in item.get("validationErrors", [])
            ]
            accepted_paths = [
                str((artifact_root / relative).resolve())
                for item in remaining
                for relative in item.get("acceptedPaths", [])
            ]
            round_context["artifact_gate_issue"] = ValidationGapIssue(
                id=f"artifact-gate-{node.id}-round-{round_context.get('round', 0)}",
                type="artifact_contract",
                severity="blocker",
                contractRef=str(request_path),
                targetRef=", ".join(accepted_paths),
                evidence="\n".join(validation_errors) or error,
                expected="Current-node canonical artifacts pass the Suite validator",
                actual=error,
                suggestedFixScope=accepted_paths,
                rerunRequired=[node.id],
                responsibleLayer=(
                    "migration artifact"
                    if node.skill == "android-to-kmp-migrator-team"
                    or node.id in {"incremental-migrate", "migrate"}
                    else "validation artifact"
                ),
            ).model_dump()
            await self.write_node_stdout(
                task_id,
                node.id,
                "[artifact-gate] queued as recoverable migrate/validate loop issue",
            )
            await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)
            return False
        await self._complete_node(task_id, task, node, NodeStatus.FAILED, error)
        task.status = TaskStatus.FAILED
        task.ended_at = datetime.now()
        await self._persist_task_async(task)
        await self._broadcast_ws(task_id, {"type": "task_failed", "task_id": task_id, "error": error})
        return False

    @staticmethod
    def _build_node_scoped_prompt(
        runner: AgentRunner,
        node: PipelineNode,
        android_path: str,
        target_path: str,
        output_path: str,
        full_prompt: Optional[str],
        scenario_id: str = "",
    ) -> str:
        generated = runner.build_e2e_prompt(
            [node], android_path, target_path, output_path
        )
        is_analysis_node = node.id == "diff-analyze" or (
            node.id == "analyze" and node.skill == "hmos-spec-generate"
        )
        if node.id == "diff-analyze":
            generated = PipelineService._remove_prompt_sections(generated, {
                "KMP FOUNDATION LIBRARY DEPENDENCY CONTRACT:",
                "KMP INCREMENTAL IMPLEMENTATION ORDER:",
                "HARMONYOS HAP PACKAGING GATE:",
            })
        is_full_kmp = scenario_id in PipelineService.FULL_KMP_SCENARIO_IDS
        if is_full_kmp:
            full_artifact_root = (
                Path(output_path).expanduser() / ".a2c" / "kmp-migration"
            )
            generated = generated.replace(
                f"  - {full_artifact_root / 'nodes/preflight/scope_binding.json'}\n",
                "",
            )
            generated = PipelineService._remove_prompt_sections(generated, {
                "KMP INCREMENTAL IMPLEMENTATION ORDER:",
                "STRICT SCOPED INCREMENTAL EXECUTION:",
                "MIGRATION FIX MODE:",
            })
        selection = "" if is_full_kmp else runner._feature_selection_block(full_prompt or "")
        round_contract_match = re.search(
            r"MIGRATE_VALIDATE_ROUND_CONTRACT_BEGIN.*?MIGRATE_VALIDATE_ROUND_CONTRACT_END",
            full_prompt or "",
            flags=re.DOTALL,
        )
        boundary_lines = [
            "CURRENT NODE EXECUTION BOUNDARY",
            "----------------------------------------",
            f"Current node: {node.id}",
            f"Current skill: {node.skill or node.id}",
            "Execute only this node. Do not activate or perform later pipeline phases.",
            "Stop immediately after the current node artifacts are complete.",
        ]
        if is_analysis_node:
            boundary_lines.extend([
                "本节点只执行需求/源码分析和契约产物生成。",
                "不得修改目标工程源码、资源、Gradle 或 HarmonyOS 工程配置。",
                "不得运行 Gradle compile/build/assemble/publish/test。",
                "不得运行 ohpm、hvigor、HAP 签名、安装或设备测试。",
            ])
        if node.skill == "android-project-analyst-team":
            scope_mode = "full_project" if is_full_kmp else "selected_feature"
            external_capability_index = (
                Path(target_path).expanduser()
                / KMP_SHARED_ASSET_PATH
                / "foundation-knowledge"
                / "external-capabilities"
                / "index.json"
            )
            boundary_lines.extend([
                "ANDROID ANALYSIS SCOPE INPUT:",
                f"scope_mode={scope_mode}",
                "The scope_mode value is required and authoritative. Pass it to android-project-analyst-team before establishing source scope; do not infer or replace it.",
                (
                    "For scope_mode=full_project, inventory the complete reachable application across all included Gradle modules, manifest/navigation entries, legacy View/XML features, data paths, resources, and platform integrations. Do not choose the narrowest feature and do not exclude a feature because it lacks a Compose counterpart."
                    if is_full_kmp
                    else
                    "For scope_mode=selected_feature, use the task scope binding or explicit feature selection as the hard boundary. Do not expand to the complete application."
                ),
                "Harmony host/native capability lookup:",
                f"  {external_capability_index}",
                "When the KMP foundation catalog has no match, read only the matching external capability record before declaring the route unavailable. Registry evidence nominates a candidate; record target API/ABI/version and remaining compile/package/runtime gates.",
            ])
        parts = [generated, "\n".join(boundary_lines)]
        if node.skill == "testcase-gen" and "kmp" in scenario_id:
            testcase_root = (
                Path(output_path).expanduser()
                / ".a2c"
                / "kmp-migration"
                / "testcase-gen"
            )
            parts.append("\n".join([
                "KMP TEST INTENT ARTIFACT CONTRACT",
                "----------------------------------------",
                f"Write Chinese intents to: {testcase_root / 'test_intents.json'}",
                f"Write English intents to: {testcase_root / 'test_intents_en.json'}",
                "Do not write test intents to testcase_design, source_analysis, or another task directory.",
            ]))
        if is_full_kmp:
            artifact_root = (
                Path(output_path).expanduser() / ".a2c" / "kmp-migration"
            )
            parts.append("\n".join([
                "FULL KMP MIGRATION EXECUTION PROFILE",
                "----------------------------------------",
                "This is full-project migration. Do not use scope_binding.json to narrow the source closure.",
                "Analyze the complete reachable application. Build a Gradle-module + Kotlin-symbol dependency DAG, collapse strongly connected components, and emit migrationTopology in dependency-first order.",
                "Express implementation as production vertical slices. Foundation slices may be dependency-only; every user capability slice must close UI/event -> state/domain -> data/platform -> observable result.",
                "For medium/large projects keep migration_contract.json as a compact index and put symbol-level callEdges/dataFlows in contract-shards/*.json referenced by contractShards. Migrate loads only the active shard plus dependency shards.",
                "Do not claim project completion until every required slice has implementation and validation evidence.",
                "The primary output is working KMP/Harmony production code. Do not spend migration turns generating prose reports or Markdown; canonical JSON is minimal evidence projection after code and gates.",
                "Full-project mode does not authorize source-derived migrationFallback by itself. Use migrationFallback.kind=source_derived only when the contract records allowedBy=user_instruction from an explicit user requirement.",
                "The absence of a catalog library is not enough to block portable algorithms, parsers, protocol transforms, repositories, use cases, or other pure Kotlin logic. Migrate that logic directly with decision=bounded_port and targeted common tests.",
                "Do not turn a blocked third-party dependency into a weaker source-derived replacement when its required behavior can be implemented as a bounded Kotlin port.",
                f"Canonical artifact root: {artifact_root}",
                f"Before a remediation migrate run, read the newest {artifact_root}/loops/migrate-validate/round-*/migration_fix_request.json.",
                "In remediation mode, fix the listed code-owned blockingIssues and source-backed direct dependencies in the affected business call chain. Do not broaden to unrelated features.",
            ]))
        if scenario_id in PipelineService.PRODUCT_KMP_SCENARIO_IDS:
            platform_lines = [
                "HARMONYOS PRODUCTION CAPABILITY ROUTING",
                "----------------------------------------",
                "For every Android system capability reachable from this migration scope, close a production HarmonyOS route instead of stopping at UI, state, interfaces, or expect/actual declarations.",
                "Route order: reuse an existing production implementation; use a verified KMP library; bind the installed OHOS C API; implement an ArkTS Bridge; combine CAPI and ArkTS when lifecycle or host ownership requires both; otherwise record an evidence-backed blocker.",
                "Inspect the installed target SDK, native headers/libraries, ArkTS declarations, generated bridge surfaces and current harmonyApp/ohosMain wiring before naming APIs. Never invent an SDK symbol.",
                "A missing implementation is a migration defect. Missing SDK, device, signing or runtime infrastructure is an unverified runtime prerequisite: record it as BLOCKED evidence, but do not turn an otherwise code-complete migration task into failure.",
            ]
            if node.skill == "android-project-analyst-team":
                platform_lines.extend([
                    "Write migration_contract.json.platformCapabilityDecisions with exactly one decision per required Harmony capability.",
                    "Each decision must include exact SDK/symbol evidence, alternatives checked, selected route, planned production files/binding, error/lifecycle semantics and runtime checks.",
                    "For every user-observable behavior, record symbol-level source callEdges and critical input dataFlows in its contract shard. Directory-level evidence and prose such as 'implement camera' are insufficient.",
                    "Do not modify target production code in this analysis node.",
                ])
            elif node.skill == "android-to-kmp-migrator-team":
                platform_lines.extend([
                    "For a slice that depends on a system capability, implement the platform route first, bind it to the common boundary, then migrate logic/state/UI that consumes it.",
                    "Write implementation_ledger.json.platformImplementations. CAPI routes require real OHOS/native source and linkage; ArkTS routes require a real .ets host implementation and bridge registration/binding; hybrid routes require both.",
                    "Reject no-op, fixed false/null/404, always-throwing, in-memory production substitutes, or bridge/type declarations without runtime binding.",
                    "Work code-first: spend the turn on production source and focused gates; update the ledger only after implementation exists. Report-only or ledger-only edits do not repair code-owned gaps.",
                    "In remediation only, an explicit contract_route_revision_required issue may amend the named platform decision's target-route fields. Do not change source evidence, scope, behavior, slices, acceptance items, or contract shards; the control plane validates and audits the amendment.",
                ])
            elif node.skill == "kmp-test-validator-team":
                platform_lines.extend([
                    "Trace every platformCapabilityDecisions item to a route-matching platformImplementations item and actual target files.",
                    "Write validation_result.json.platformCapabilityResults and require the decision's executed runtime check when runtimeVerificationRequired is true.",
                    "For every PASS acceptance item, execute the validation type requested by each typed contract clause (for example common-test, ui-runtime, screenshot, device-launch, persistence-smoke, network-smoke or window-insets). Generic build/static checks do not satisfy UI/runtime/test clauses.",
                    "For static-call-chain clauses, resolve actual target symbols, contracted callEdges and critical argument source-to-sink flow. For CAPI routes, compile probes against installed official headers and inspect unresolved/exported symbols; a handwritten header plus successful HAP is insufficient.",
                    "Every supporting check must include validationRefs using `<acceptanceId>#validation[<zero-based-index>]` or validationClauses containing the exact contract clause. Link only checks that actually exercise that requirement.",
                    "Route fixable gaps to harmony-capability-resolution, harmony-capi, harmony-arkts-bridge or harmony-production-binding and rerun this scenario's migrate node followed by validate.",
                    "If installed target evidence disproves the contracted platform route, use issue type contract_route_revision_required, cite the exact decision id, and request only its target-route reconciliation; never ask migrate to rewrite source/scope/behavior/slice/acceptance facts.",
                ])
            parts.append("\n".join(platform_lines))
        if scenario_id == "incremental-android-to-kmp":
            reuse_lines = [
                "INCREMENTAL TARGET REUSE CONTRACT",
                "----------------------------------------",
                "Treat the user's existing KMP project as production code to preserve and extend, not as an empty generation target.",
                "Inventory and reuse compatible modules, source sets, dependency versions, domain models, repositories/services, DI bindings, navigation, resources, networking/storage clients and Harmony platform seams before adding files or dependencies.",
                "Select reuse_existing when the target already satisfies the contracted behavior. Cite exact existing target files, symbols and production bindings in the canonical artifacts.",
                "Do not create a parallel repository, client, navigation stack, DI container, resource system or platform adapter when a compatible target capability exists.",
                "When an existing capability is only partially compatible, extend the smallest existing seam and preserve its public API, ownership, lifecycle and error semantics unless source-backed acceptance requires a change.",
            ]
            if node.skill == "android-project-analyst-team":
                reuse_lines.append(
                    "Record every selected reuse and rejected reuse candidate with target-backed evidence; never infer absence before inspecting the target project."
                )
            elif node.skill == "android-to-kmp-migrator-team":
                reuse_lines.append(
                    "For reuse_existing decisions, modify no existing production file unless the contract identifies a concrete compatibility gap; otherwise bind the migrated slice directly to the existing implementation."
                )
            elif node.skill == "kmp-test-validator-team":
                reuse_lines.append(
                    "Reject duplicate parallel implementations and verify that reuse_existing ledger targets resolve to the pre-existing production path and remain reachable from the migrated feature."
                )
            parts.append("\n".join(reuse_lines))
        if selection:
            parts.append(selection)
        if round_contract_match:
            parts.append(round_contract_match.group(0))
        return "\n\n".join(parts)

    @staticmethod
    def _remove_prompt_sections(prompt: str, headings: set[str]) -> str:
        lines: List[str] = []
        skipping = False
        for line in prompt.splitlines():
            stripped = line.strip()
            if stripped in headings:
                skipping = True
                continue
            if skipping and re.fullmatch(r"[A-Z][A-Z0-9 /_()\-]+:", stripped):
                skipping = False
            if not skipping:
                lines.append(line)
        return "\n".join(lines)

    async def _run_parallel_e2e_stage(
        self,
        task_id: str,
        task: TaskExecution,
        runner: AgentRunner,
        stage_nodes: List[PipelineNode],
        skill_to_node: dict,
        prompt_override: Optional[str],
        all_active_nodes: List[PipelineNode],
    ):
        """Run multiple E2E nodes concurrently in separate opencode processes.

        Each node gets its own _run_single_e2e_node coroutine; stdout lines
        are interleaved but routed to the correct node buffer by __SKILL__ markers.
        """
        await asyncio.gather(*[
            self._run_single_e2e_node(
                task_id, task, runner, node,
                skill_to_node, prompt_override, all_active_nodes,
            )
            for node in stage_nodes
        ])

    async def _run_benchmark_score_node(self, task_id: str, task: TaskExecution, node: PipelineNode):
        await self._activate_node(task_id, task, node)
        try:
            await self.write_node_stdout(task_id, node.id, "[benchmark-score] Loading benchmark contract and migration artifacts")
            report, output_dir = BenchmarkScoreService().score_task(task)
            await self.write_node_stdout(task_id, node.id, f"[benchmark-score] Score: {report['score']} ({report['status']})")
            if report.get("failures"):
                await self.write_node_stdout(task_id, node.id, f"[benchmark-score] Failures: {', '.join(report['failures'])}")
            await self.write_node_stdout(task_id, node.id, f"[benchmark-score] Report directory: {output_dir}")
            await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)
        except Exception as e:
            await self.write_node_stdout(task_id, node.id, f"[benchmark-score] [ERROR] {type(e).__name__}: {e}")
            await self._complete_node(task_id, task, node, NodeStatus.FAILED, str(e))
            raise

    async def _run_benchmark_artifact_normalize_node(self, task_id: str, task: TaskExecution, node: PipelineNode):
        await self._activate_node(task_id, task, node)
        try:
            await self.write_node_stdout(task_id, node.id, "[benchmark-artifact-normalize] Materializing canonical migration artifacts")
            logs, output_dir = await asyncio.to_thread(BenchmarkScoreService().normalize_task_artifacts, task)
            for line in logs:
                await self.write_node_stdout(task_id, node.id, f"[benchmark-artifact-normalize] {line}")
            await self.write_node_stdout(task_id, node.id, f"[benchmark-artifact-normalize] Artifact root: {output_dir}")
            await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)
            await self._persist_task_async(task)
        except Exception as e:
            await self.write_node_stdout(task_id, node.id, f"[benchmark-artifact-normalize] [ERROR] {type(e).__name__}: {e}")
            await self._complete_node(task_id, task, node, NodeStatus.FAILED, str(e))
            raise

    async def _run_benchmark_prepare_node(self, task_id: str, task: TaskExecution, node: PipelineNode):
        await self._activate_node(task_id, task, node)
        try:
            await self.write_node_stdout(task_id, node.id, "[benchmark-prepare] Preparing benchmark source and target workspaces")
            logs, workspace = await asyncio.to_thread(BenchmarkScoreService().prepare_task_workspace, task)
            for line in logs:
                await self.write_node_stdout(task_id, node.id, f"[benchmark-prepare] {line}")
            await self.write_node_stdout(task_id, node.id, f"[benchmark-prepare] Workspace ready: {workspace['run_dir']}")
            self._refresh_benchmark_custom_prompt(task, workspace)
            await self.write_node_stdout(task_id, node.id, f"[benchmark-prepare] Canonical artifact root: {self._task_kmp_artifact_root(task)}")
            await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)
            await self._persist_task_async(task)
        except Exception as e:
            await self.write_node_stdout(task_id, node.id, f"[benchmark-prepare] [ERROR] {type(e).__name__}: {e}")
            await self._complete_node(task_id, task, node, NodeStatus.FAILED, str(e))
            raise

    async def _run_fidelity_baseline_node(self, task_id: str, task: TaskExecution, node: PipelineNode):
        await self._activate_node(task_id, task, node)
        try:
            from services.fidelity_service import FidelityService
            await self.write_node_stdout(task_id, node.id, "[fidelity-baseline] Extracting Figma design baseline")
            # Stream logs in real time via a thread-safe queue so the user
            # can follow progress instead of staring at a single "Extracting"
            # line for up to ~3 minutes (Figma API + image download).
            import queue as _queue
            log_q: "_queue.Queue[Optional[str]]" = _queue.Queue()

            def on_log(line: str) -> None:
                log_q.put(line)

            async def _drain_logs():
                while True:
                    line = await asyncio.to_thread(log_q.get)
                    if line is None:
                        break
                    await self.write_node_stdout(task_id, node.id, f"[fidelity-baseline] {line}")

            # Local drain task — awaited in finally below, not registered with Supervisor.
            drain_task = asyncio.create_task(_drain_logs())
            try:
                logs, result = await asyncio.to_thread(
                    FidelityService().extract_figma_baseline, task, on_log,
                )
            finally:
                log_q.put(None)  # sentinel to stop the drain loop
                await drain_task
            await self.write_node_stdout(task_id, node.id, f"[fidelity-baseline] Output: {result.get('output_dir', '')}")
            await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)
            await self._persist_task_async(task)
        except Exception as e:
            await self.write_node_stdout(task_id, node.id, f"[fidelity-baseline] [ERROR] {type(e).__name__}: {e}")
            await self._complete_node(task_id, task, node, NodeStatus.FAILED, str(e))
            raise

    async def _run_fidelity_compare_node(self, task_id: str, task: TaskExecution, node: PipelineNode):
        await self._activate_node(task_id, task, node)
        try:
            from services.fidelity_service import FidelityService
            await self.write_node_stdout(task_id, node.id, "[fidelity-compare] Comparing Figma baseline with HarmonyOS rendering")
            logs, result = await asyncio.to_thread(FidelityService().compare_fidelity, task)
            for line in logs:
                await self.write_node_stdout(task_id, node.id, f"[fidelity-compare] {line}")
            await self.write_node_stdout(task_id, node.id, f"[fidelity-compare] Metrics: {result.get('metrics_path', '')}")
            await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)
            await self._persist_task_async(task)
        except Exception as e:
            await self.write_node_stdout(task_id, node.id, f"[fidelity-compare] [ERROR] {type(e).__name__}: {e}")
            await self._complete_node(task_id, task, node, NodeStatus.FAILED, str(e))
            raise

    async def _run_fidelity_report_node(self, task_id: str, task: TaskExecution, node: PipelineNode):
        await self._activate_node(task_id, task, node)
        try:
            from services.fidelity_service import FidelityService
            await self.write_node_stdout(task_id, node.id, "[fidelity-report] Generating objective fidelity report")
            logs, result = await asyncio.to_thread(FidelityService().generate_report, task)
            for line in logs:
                await self.write_node_stdout(task_id, node.id, f"[fidelity-report] {line}")
            await self.write_node_stdout(task_id, node.id, f"[fidelity-report] Report: {result.get('report_dir', '')}")
            await self.write_node_stdout(task_id, node.id, f"[fidelity-report] Summary: {result.get('summary_path', '')}")
            # Reset the node back to PENDING so the subsequent E2E skill stage
            # (fidelity-analysis) can pick it up and run the LLM analysis.
            # The objective report script is only step 1 of 2 for this node.
            node.status = NodeStatus.PENDING
            await self._persist_task_async(task)
        except Exception as e:
            await self.write_node_stdout(task_id, node.id, f"[fidelity-report] [ERROR] {type(e).__name__}: {e}")
            await self._complete_node(task_id, task, node, NodeStatus.FAILED, str(e))
            raise

    def _refresh_benchmark_custom_prompt(self, task: TaskExecution, workspace: dict):
        """Replace pre-prepare placeholder paths with the persisted benchmark workspace paths."""
        if not task.custom_prompt:
            return

        prompt = task.custom_prompt
        run_dir = Path(str(workspace.get("run_dir") or "")).expanduser()
        benchmark_dir = run_dir.parent if run_dir.name != "_pending" else run_dir.parent
        canonical = str(self._task_kmp_artifact_root(task))
        replacements = [
            (str(benchmark_dir / "_pending" / "target" / ".a2c" / "kmp-migration"), canonical),
            (str(benchmark_dir / "_pending" / "source"), str(workspace.get("source_dir") or task.android_project_path)),
            (str(benchmark_dir / "_pending" / "target"), str(workspace.get("target_dir") or task.target_project_path)),
        ]
        for old, new in replacements:
            prompt = prompt.replace(old, new)

        output_path = str(workspace.get("output_dir") or task.assets_output_path or "")
        if output_path:
            prompt = re.sub(r"(?m)^  ★ Your output directory:\s*$", f"  ★ Your output directory: {output_path}", prompt)
            prompt = re.sub(r"(?m)^  Your outputs go to:\s*$", f"  Your outputs go to: {output_path}", prompt)

        prompt = re.sub(
            r"(?m)^  ★ Canonical KMP orchestration artifacts MUST be written under: .*$",
            f"  ★ Canonical KMP orchestration artifacts MUST be written under: {canonical}",
            prompt,
        )
        task.custom_prompt = prompt

    def _init_fidelity_workspace(self, task: TaskExecution, workspace_path: str) -> None:
        """Initialize agent workspace for fidelity mode inside canonical task dir.

        Creates data/tasks/<task_id>/workspace/.opencode/ with:
        - opencode.json (permission config, grants access to the external
          workspace_path as an input reference)
        - skills/fidelity-analysis -> copy of the skill

        The external workspace_path is an input project reference only;
        task outputs live inside the canonical task directory.
        """
        task_dir = self._task_dir(task.id) / "workspace"
        task_dir.mkdir(parents=True, exist_ok=True)

        # Initialize .opencode permission config
        opencode_dir = task_dir / ".opencode"
        opencode_dir.mkdir(parents=True, exist_ok=True)
        config_path = opencode_dir / "opencode.json"

        workspace_resolved = str(Path(workspace_path).expanduser().resolve()).replace("\\", "/")
        config = {}
        if config_path.exists():
            try:
                config = json.loads(config_path.read_text(encoding="utf-8"))
            except Exception:
                config = {}

        permission = config.get("permission") or {}
        ext_dir = permission.get("external_directory") or {}
        pattern = workspace_resolved + "/**"
        ext_dir[pattern] = "allow"
        permission["external_directory"] = ext_dir
        config["permission"] = permission
        if "$schema" not in config:
            config["$schema"] = "https://opencode.ai/config.json"

        # ── 注入多模态视觉模型，让 fidelity-analysis skill 可以读取截图 ──
        # 优先使用 runtime.yaml 中 ui_visual_alignment.multimodal_model 配置的模型
        # （它支持图像理解）。如未配置或 disabled，则不覆盖顶层 model 字段，
        # opencode 将回退到默认模型（可能不支持图像，但至少能跑分析）。
        try:
            from services.environment_config_service import get_platform_config
            mm = (get_platform_config().get("ui_visual_alignment") or {}).get("multimodal_model") or {}
            mm_enabled = bool(mm.get("enabled", True))
            mm_name = (mm.get("name") or "").strip()
            mm_base_url = (mm.get("base_url") or "").strip()
            mm_api_key = (mm.get("api_key") or "").strip()
            mm_provider = (mm.get("provider") or "openai").strip().lower()
        except Exception:
            mm_enabled, mm_name, mm_base_url, mm_api_key, mm_provider = False, "", "", "", "openai"

        if mm_enabled and mm_name and mm_base_url and mm_api_key:
            # 注入一个 OpenAI 兼容的自定义 provider，让 opencode 能直接调用
            # 多模态模型。provider id 与 model id 区分，避免与全局配置冲突。
            provider_id = "fidelity-vision"
            provider_cfg = config.setdefault("provider", {})
            # 仅在用户未自定义同 id provider 时写入，避免覆盖既有配置
            if provider_id not in provider_cfg:
                provider_cfg[provider_id] = {
                    "npm": "@ai-sdk/openai-compatible",
                    "name": "Fidelity Vision (multimodal)",
                    # opencode 从 options.apiKey 直接读取凭据，
                    # 不依赖环境变量；这样无需修改 spawn opencode 的环境
                    "options": {
                        "baseURL": mm_base_url,
                        "apiKey": mm_api_key,
                    },
                    "models": {
                        mm_name: {
                            "name": mm_name,
                            "options": {
                                "temperature": float(mm.get("temperature", 0.1)),
                                "maxTokens": int(mm.get("max_tokens", 4096)),
                            },
                        },
                    },
                }
            # 顶层 model 字段设为 provider_id/model_id，opencode 优先级：
            # --model CLI > 项目 opencode.json.model > 全局配置
            # 我们只覆盖项目配置，不动全局，其他任务不受影响
            config["model"] = f"{provider_id}/{mm_name}"
            logger.info(
                "Injected multimodal model %s (provider=%s, base=%s)",
                config["model"], mm_provider, mm_base_url,
            )
        else:
            logger.info(
                "Multimodal model not fully configured (enabled=%s, name=%s), "
                "falling back to default opencode model",
                mm_enabled, mm_name or "<empty>",
            )

        config_path.write_text(
            json.dumps(config, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        logger.info("Initialized opencode config for fidelity workspace: %s", config_path)

        # Setup skill symlinks
        skills_dir = opencode_dir / "skills"
        skills_dir.mkdir(parents=True, exist_ok=True)

        # Find fidelity-analysis skill
        # pipeline_service.py is at Platform/backend/services/, Skills is at project root
        skills_root = Path(__file__).resolve().parent.parent.parent.parent / "Skills"
        skill_path = skills_root / "fidelity-analysis"
        if not skill_path.exists():
            logger.warning("fidelity-analysis skill not found at %s", skill_path)
            return

        link_path = skills_dir / "fidelity-analysis"
        if link_path.is_symlink() or link_path.exists():
            try:
                if link_path.is_symlink():
                    link_path.unlink()
                elif link_path.is_dir():
                    shutil.rmtree(link_path, ignore_errors=True)
            except Exception:
                pass

        # Always copy (not symlink) so the skill can be modified independently
        try:
            shutil.copytree(str(skill_path), str(link_path))
            logger.info("Copied skill: %s -> %s", skill_path, link_path)
        except Exception as e:
            logger.warning("Failed to copy skill: %s", e)

        # ── Copy D2C skills for d2c-figma-to-arkui scenario ──
        if task.scenario_id == "d2c-figma-to-arkui":
            d2c_skills_root = skills_root / "figma-to-arkui"
            if d2c_skills_root.exists():
                for d2c_skill_name in ("react-to-arkui", "arkui-build-fix", "arkui-visual-fix", "react-jsx-fix"):
                    src = d2c_skills_root / d2c_skill_name
                    if not src.exists():
                        continue
                    dst = skills_dir / d2c_skill_name
                    if dst.is_symlink() or dst.exists():
                        try:
                            if dst.is_symlink():
                                dst.unlink()
                            elif dst.is_dir():
                                shutil.rmtree(dst, ignore_errors=True)
                        except Exception:
                            pass
                    try:
                        shutil.copytree(str(src), str(dst))
                        logger.info("Copied D2C skill: %s -> %s", src, dst)
                    except Exception as e:
                        logger.warning("Failed to copy D2C skill %s: %s", d2c_skill_name, e)
            else:
                logger.warning("D2C skills root not found at %s", d2c_skills_root)

    def _build_fidelity_prompt_override(self, task: TaskExecution, base_prompt: str) -> str:
        """Inject fidelity artifact paths into the prompt for the report-llm node."""
        from services.fidelity_service import _task_output_dir
        params = {}
        try:
            from services.fidelity_service import parse_fidelity_params
            params = parse_fidelity_params(task)
        except Exception:
            pass
        out_dir = _task_output_dir(task, params)
        report_dir = out_dir / "report"
        comparison_dir = out_dir / "comparison"
        figma_input_mode = (params.get("figma_input_mode") or "").strip().lower()
        if figma_input_mode == "url":
            figma_dir = out_dir / "figma_baseline"
        else:
            figma_dir = comparison_dir / "figma_data"
        # Discover dimension reports (written by write_s1_report etc.)
        # File names embed the round N; fall back to "1" when not found.
        dim_files = {
            "S1": None, "S2": None, "S3_non_text": None,
            "S3_text": None, "structure": None, "summary": None,
        }
        name_map = {
            "S1": "位置与尺寸报告",
            "S2": "文本内容报告",
            "S3_non_text": "样式报告-非文本",
            "S3_text": "样式报告-文本",
            "structure": "结构概览报告",
            "summary": "综合诊断报告",
        }
        try:
            for key, prefix in name_map.items():
                matches = sorted(report_dir.glob(f"{prefix}_*.md"))
                if matches:
                    dim_files[key] = str(matches[-1])
        except Exception:
            pass

        guard = [
            "",
            "FIDELITY EVALUATION ARTIFACTS:",
            "-" * 40,
            f"Fidelity output root: {out_dir}",
            f"Figma baseline directory: {figma_dir}",
            f"Comparison metrics: {comparison_dir}/metrics.json",
            f"Report directory: {report_dir}",
            f"Fidelity summary: {report_dir}/fidelity_summary.json",
            f"Figma screenshot: {figma_dir}/figma_screenshot.png",
            f"Harmony screenshot: {comparison_dir}/harmony_screenshot.png",
            "",
            "DIMENSION REPORTS (vp-converted, data-validated):",
            "-" * 40,
        ]
        for key, prefix in name_map.items():
            path = dim_files.get(key)
            if path:
                guard.append(f"{key} ({prefix}): {path}")
            else:
                guard.append(f"{key} ({prefix}): NOT FOUND")
        guard.extend([
            "",
            "Read fidelity_summary.json and metrics.json to understand the evaluation results.",
            "Read the DIMENSION REPORTS above for vp-converted target values and same-source",
            "clusters — these contain pre-validated data you MUST use as source of truth for",
            "target_values. Do NOT recompute vp/px conversions yourself.",
            "",
            "OUTPUT REQUIREMENT — produce TWO files in the report directory:",
            "1. llm_analysis.json (existing schema, see references/report-spec.md)",
            "2. fix_suggestions.json (new schema below)",
            "",
            "fix_suggestions.json schema:",
            json.dumps({
                "version": 1,
                "suggestions": [
                    {
                        "id": "F1",
                        "priority": "P0|P1|P2",
                        "group_id": "G1 (关联分维度报告的聚类ID)",
                        "dim": "S1|S2|S3|S4",
                        "target_files": ["Index.ets"],
                        "locator_hints": ["seq=94 ListItem 父节点 / tabItems ForEach 外层 Row"],
                        "fix_type": "layout|style|content|structure",
                        "description": "ListItem 内 13 项 Text Δy≈0.02 同源，修父节点 ListItem 的 space/padding",
                        "target_values": {"ListItem.padding_top": "5.2vp", "ListItem.space": "0"},
                        "evidence": [{"report": "位置与尺寸报告", "items": [7, 8, 9, 15, 18, 21, 22, 24, 25, 26]}],
                        "expected_gain": "+5~8 分",
                        "data_validation": {
                            "source": "位置与尺寸报告 G4 组 + S3 非文本 G2 组",
                            "figma_node_refs": ["DuxTabBars", "ListItem"],
                            "cross_checked": True,
                        },
                    }
                ],
                "blocked_props": [],
            }, ensure_ascii=False, indent=2),
            "",
            "DATA ACCURACY RULES for fix_suggestions.json:",
            "- target_values MUST be copied from the dimension reports' Figma column (vp values)",
            "- DO NOT estimate vp values from screenshots or guess",
            "- Each suggestion's evidence.items MUST reference actual 编号 in the dimension reports",
            "- If a dimension report marks an item as '边缘不合格', do NOT include it as P0/P1",
            "- If you cannot find target value in reports, set target_values to {} and note in description",
            "- data_validation.cross_checked MUST be True (you cross-checked across reports)",
            "",
        ])
        return base_prompt + "\n" + "\n".join(guard)

    # ── D2C Figma-to-ArkUI support ──────────────────────────────────

    @staticmethod
    def _load_mcp_bindings_for_scenario(scenario_id: str) -> list[dict]:
        """Read MCP instance configs bound to this scenario from mcp_library.json."""
        library_path = Path(__file__).resolve().parent.parent / "data" / "mcp_library.json"
        if not library_path.exists():
            return []
        try:
            data = json.loads(library_path.read_text(encoding="utf-8"))
        except Exception:
            return []
        bindings = data.get("bindings", [])
        instances = {i["id"]: i for i in data.get("instances", [])}
        templates = {t["id"]: t for t in data.get("templates", [])}
        result: list[dict] = []
        for binding in bindings:
            if binding.get("scenarioId") != scenario_id:
                continue
            for inst_id in binding.get("instanceIds", []):
                inst = instances.get(inst_id)
                if not inst or not inst.get("enabled", True):
                    continue
                tmpl = templates.get(inst.get("templateId", ""), {})
                cmd = inst.get("command") or tmpl.get("command") or ""
                args = inst.get("args") or tmpl.get("args", [])
                command = [cmd] + list(args) if cmd else list(args)
                # Resolve env keys
                env: dict[str, str] = {}
                for key in (tmpl.get("envKeys") or []):
                    val = os.environ.get(key, "")
                    if val:
                        env[key] = val
                # Instance-level env overrides
                for k, v in (inst.get("env") or {}).items():
                    env[k] = v
                key_name = inst.get("name", "").lower().replace(" ", "-") or tmpl.get("id", "")
                result.append({
                    "key": key_name,
                    "command": command,
                    "env": env,
                    "transport": inst.get("transport") or tmpl.get("transport", "stdio"),
                })
        return result

    def _build_d2c_prompt_override(self, task: TaskExecution, base_prompt: str) -> str:
        """Inject D2C context paths for the ui-generate agent node."""
        task_dir = Path(task.assets_output_path).expanduser() if task.assets_output_path else Path(task.target_project_path)
        guard = [
            "",
            "D2C FIGMA TO ARKUI CONTEXT:",
            "-" * 40,
            f"Reference screenshot: {task_dir}/figma_fetch/preview.png",
            f"React JSX source: {task_dir}/figma_fetch/FigmaNode.jsx",
            f"Figma layout tree: {task_dir}/figma_fetch/figma_layout_raw.json",
            f"React preview project: {task_dir}/react_preview/",
            f"ArkUI project path: {task_dir}/Myapplication",
            f"Workspace path: {task_dir}",
            "",
            "Read the reference screenshot and React JSX, then follow the react-to-arkui skill",
            "to translate the static DOM into ArkUI/ArkTS pages in the ArkUI project.",
            "",
            "CRITICAL — ENTRY PAGE WIRING:",
            "The ArkUI shell's EntryAbility.ets calls windowStage.loadContent('pages/Index')",
            "on app startup. You MUST write the main translated page content to",
            "entry/src/main/ets/pages/Index.ets — do NOT leave it as an empty/placeholder",
            "shell. If you create additional page files (e.g. MessagePage.ets), you MUST",
            "also: (1) register them in entry/src/main/resources/base/profile/main_pages.json",
            "under the \"src\" array, AND (2) update EntryAbility.ets's loadContent call",
            "to point at the correct entry page. An unregistered or unwired page will cause",
            "the app to launch with the wrong/blank page.",
            "",
        ]
        return base_prompt + "\n" + "\n".join(guard)

    @staticmethod
    def _build_d2c_build_fix_prompt(task: TaskExecution, attempt: int, max_rounds: int, errors: list, build_errors_path: str) -> str:
        task_dir = Path(task.assets_output_path).expanduser() if task.assets_output_path else Path(task.target_project_path)
        # Render structured error records (dict with file/line/message) as
        # readable text for the prompt. Falls back to str() for legacy shapes.
        err_lines = []
        for e in (errors or [])[:20]:
            if isinstance(e, dict):
                sev = e.get("severity", "error")
                fp = e.get("file") or "(unknown file)"
                ln = e.get("line") or 0
                col = e.get("col") or 0
                msg = e.get("message") or ""
                code = e.get("code") or ""
                err_lines.append(f"[{sev}] {fp}:{ln}:{col} {code} {msg}".strip())
            else:
                err_lines.append(str(e))
        errors_text = "\n".join(err_lines) if err_lines else "(no error details extracted)"

        # round_dir is the parent dir of build_errors.json — Agent writes
        # its build_fix_report.json there too, so the build node can verify.
        round_dir = str(Path(build_errors_path).parent)
        fix_report_path = str(Path(round_dir) / "build_fix_report.json")

        return "\n".join([
            "",
            "D2C BUILD FIX CONTEXT:",
            "-" * 40,
            f"Build attempt: {attempt}/{max_rounds}",
            f"Build errors file: {build_errors_path}",
            f"Fix report file (write here): {fix_report_path}",
            f"Round working dir: {round_dir}",
            f"ArkUI project path: {task_dir}/Myapplication",
            "",
            "Build errors:",
            errors_text,
            "",
            "You are in a BUILD FIX loop. The ArkUI code has already been generated.",
            "Do NOT redo the full react-to-arkui workflow.",
            "Follow the arkui-build-fix skill: read build_errors.json, fix the specific",
            "ArkTS compilation errors at the file/line indicated, and write",
            f"build_fix_report.json to {fix_report_path}.",
            "Make minimal necessary changes. Do NOT simplify UI structure or replace",
            "real content with placeholders. Do NOT call MCP tools for building.",
            "",
        ])

    @staticmethod
    def _build_d2c_visual_fix_prompt(task: TaskExecution, attempt: int, max_rounds: int, issues: list, visual_issues_path: str, round_dir: str, llm_analysis_path: str = "", comparison_dir: str = "", report_dir: str = "", fix_suggestions_path: str = "", figma_screenshot_path: str = "", figma_layout_path: str = "", harmony_screenshot_path: str = "", harmony_layout_path: str = "") -> str:
        task_dir = Path(task.assets_output_path).expanduser() if task.assets_output_path else Path(task.target_project_path)
        issues_text = ""
        for issue in issues:
            if isinstance(issue, dict):
                issues_text += f"- {issue.get('issue', '')} (severity: {issue.get('severity', 'medium')}, area: {issue.get('area', '')})\n"
            else:
                issues_text += f"- {issue}\n"
        lines = [
            "",
            "D2C VISUAL FIX CONTEXT:",
            "-" * 40,
            f"Fidelity round: {attempt}/{max_rounds}",
            f"Visual issues file: {visual_issues_path}",
            f"Reference screenshot (Figma): {figma_screenshot_path or f'{task_dir}/figma_fetch/preview.png'}",
            f"Figma layout tree: {figma_layout_path or f'{task_dir}/figma_fetch/figma_layout_raw.json'}",
            f"Implementation screenshot (Harmony): {harmony_screenshot_path or f'{round_dir}/harmony_output/screenshot.png'}",
            f"Harmony inspector tree: {harmony_layout_path or f'{round_dir}/harmony_output/inspector_tree_content.json'}",
            f"ArkUI project path: {task_dir}/Myapplication",
            f"Comparison artifacts dir: {comparison_dir}",
            f"Report artifacts dir: {report_dir}",
        ]
        # LLM analysis report (llm_analysis.json) produced by the
        # fidelity-analysis skill at the start of this round. Pass it to
        # the visual-fix agent so it can follow the structured analysis
        # (problem list / fix plan / priority) instead of only the raw
        # issue hints.
        if llm_analysis_path:
            lines.append(f"LLM analysis report: {llm_analysis_path}")
        # fix_suggestions.json (new) — produced by fidelity-analysis LLM
        # alongside llm_analysis.json. Contains vp-converted target_values
        # + same-source clusters + locator_hints, sourced from dimension
        # reports. Agent MUST use target_values from this file.
        if fix_suggestions_path:
            lines.append(f"Fix suggestions: {fix_suggestions_path}")
        # 6 份分维度报告（vp 换算 + 同源聚类 + 数据验证）
        # Agent 按需读取对应维度报告，获取具体数值。
        dim_files = {
            "S1": "位置与尺寸报告",
            "S2": "文本内容报告",
            "S3_non_text": "样式报告-非文本",
            "S3_text": "样式报告-文本",
            "structure": "结构概览报告",
            "summary": "综合诊断报告",
        }
        try:
            report_dir_path = Path(report_dir) if report_dir else None
            if report_dir_path and report_dir_path.exists():
                lines.append("")
                lines.append("DIMENSION REPORTS (vp-converted, data-validated):")
                lines.append("-" * 40)
                for key, prefix in dim_files.items():
                    matches = sorted(report_dir_path.glob(f"{prefix}_*.md"))
                    if matches:
                        lines.append(f"{key} ({prefix}): {matches[-1]}")
        except Exception:
            pass
        lines.extend([
            "",
            "Issues this round:",
            issues_text,
            "",
            "You are in a VISUAL FIX loop. Follow the arkui-visual-fix skill:",
            "read visual_issues.json, compare reference and implementation screenshots,",
        ])
        if llm_analysis_path:
            lines.extend([
                "read the LLM analysis report (llm_analysis.json) for structured problem",
                "list and fix plan,",
            ])
        lines.extend([
            "fix the visual issues, and write visual_fix_report.json.",
            "The comparison/ and report/ directories above contain the full objective",
            "metrics (metrics.json, fidelity_summary.json) and HTML reports — consult",
            "them to locate the exact diffs (node pairs, dimension scores, unmatched",
            "nodes) before editing the ArkUI project.",
        ])
        if fix_suggestions_path:
            lines.extend([
                "",
                "FIX SUGGESTIONS GUIDANCE:",
                "-" * 40,
                "Read fix_suggestions.json FIRST. Each suggestion has:",
                "- priority (execute P0 first, then P1, P2 — fix as many as possible)",
                "- target_files + locator_hints (where to edit)",
                "- target_values (exact vp values from dimension reports, DO NOT recompute)",
                "- evidence (which dimension report items support this)",
                "- data_validation.cross_checked (must be True, else skip the suggestion)",
                "",
                "HARD RULES:",
                "1. target_values MUST come from fix_suggestions.json (sourced from dimension",
                "   reports). DO NOT estimate vp from screenshots.",
                "2. If fix_suggestions.json is missing, fall back to dimension reports directly.",
                "3. After editing, write visual_fix_report.json with actual edits",
                "   (file, property, old, new) so the loop can record & detect oscillation.",
                "",
            ])
        lines.extend([
            "Make minimal necessary changes. Do NOT simplify UI structure or replace",
            "real content with placeholders. Do NOT call MCP tools for building.",
            "",
        ])
        return "\n".join(lines)

    async def _run_d2c_fetch_node(
        self, task_id: str, task: TaskExecution, node: PipelineNode,
        runner: AgentRunner, all_active_nodes: List[PipelineNode],
    ):
        """Platform node: call anchor-d2c-mcp to get Figma data + prepare projects."""
        from services.d2c_service import D2cFigmaService

        await self._activate_node(task_id, task, node)
        try:
            # Parse inputs from custom_prompt
            figma_url = ""
            figma_token = ""
            for line in (task.custom_prompt or "").splitlines():
                line = line.strip()
                if line.startswith("FIGMA_URL:"):
                    figma_url = line.split(":", 1)[1].strip()
                elif line.startswith("FIGMA_TOKEN:"):
                    figma_token = line.split(":", 1)[1].strip()

            if not figma_url:
                raise ValueError("FIGMA_URL not found in task prompt")
            if "node-id" not in figma_url:
                raise ValueError("FIGMA_URL must contain node-id parameter")

            # Figma token fallback from environment config
            if not figma_token:
                try:
                    figma_token = (get_platform_config().get("figma") or {}).get("token", "")
                except Exception:
                    pass
            if not figma_token:
                raise ValueError("FIGMA_TOKEN not configured. Set it in the Environment Config page.")

            task_dir = Path(task.assets_output_path).expanduser() if task.assets_output_path else Path(task.target_project_path)
            task_dir.mkdir(parents=True, exist_ok=True)

            # Load MCP configs (deveco-mcp + anchor-d2c-mcp)
            mcp_configs = self._load_mcp_bindings_for_scenario(task.scenario_id)

            # Set up environment for MCP
            env = {"FIGMA_ACCESS_TOKEN": figma_token, "MCP_TEXT_FALLBACK": "true", "ENABLE_IMAGE_EMBED": "true", "ENABLE_VECTOR_EMBED": "true"}
            for c in mcp_configs:
                if "anchor-d2c" in c.get("key", ""):
                    c["env"] = {**c.get("env", {}), **env}

            svc = D2cFigmaService(
                self.task_supervisor,
                task_id,
                node.id,
            )

            async def on_log(msg: str):
                await self.write_node_stdout(task_id, node.id, f"[d2c-fetch] {msg}")

            await self.write_node_stdout(task_id, node.id, "[d2c-fetch] Fetching Figma design data via anchor-d2c-mcp...")

            logs, result = await svc.fetch_figma_design(
                task_id, task_dir, figma_url, figma_token, mcp_configs, on_log,
            )
            for line in logs:
                await self.write_node_stdout(task_id, node.id, f"[d2c-fetch] {line}")

            # ArkUI shell
            await self.write_node_stdout(task_id, node.id, "[d2c-fetch] Preparing ArkUI shell project...")
            arkui_path = await svc.prepare_arkui_shell(task_dir, on_log)
            await self.write_node_stdout(task_id, node.id, f"[d2c-fetch] ArkUI shell: {arkui_path}")

            await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)
            await self._persist_task_async(task)
        except Exception as e:
            await self.write_node_stdout(task_id, node.id, f"[d2c-fetch] [ERROR] {type(e).__name__}: {e}")
            await self._complete_node(task_id, task, node, NodeStatus.FAILED, str(e))
            raise

    async def _run_d2c_react_preview_node(
        self, task_id: str, task: TaskExecution, node: PipelineNode,
        runner: AgentRunner, all_active_nodes: List[PipelineNode],
    ):
        """Platform node: create React preview project + build validation + fix loop."""
        from services.d2c_service import D2cFigmaService

        await self._activate_node(task_id, task, node)
        try:
            task_dir = Path(task.assets_output_path).expanduser() if task.assets_output_path else Path(task.target_project_path)
            svc = D2cFigmaService(
                self.task_supervisor,
                task_id,
                node.id,
            )
            max_rounds = node.max_rounds or 3

            react_dir = task_dir / "react_preview"
            jsx_path = task_dir / "figma_fetch" / "FigmaNode.jsx"
            figma_fetch_dir = task_dir / "figma_fetch"

            async def on_log(msg: str):
                await self.write_node_stdout(task_id, node.id, f"[react-preview] {msg}")

            await self.write_node_stdout(task_id, node.id, "[react-preview] Creating React preview project...")

            # Stage 1: Create template + copy assets
            logs = await svc._create_react_template(react_dir, jsx_path)
            for line in logs:
                await self.write_node_stdout(task_id, node.id, f"[react-preview] {line}")

            logs = await svc._copy_react_assets(figma_fetch_dir, react_dir)
            for line in logs:
                await self.write_node_stdout(task_id, node.id, f"[react-preview] {line}")

            # Stage 2: npm install
            success, err_msg = await svc._npm_install(react_dir, on_log)
            if not success:
                await self.write_node_stdout(task_id, node.id, f"[react-preview] {err_msg}")
                await self._complete_node(task_id, task, node, NodeStatus.FAILED, err_msg)
                raise RuntimeError(err_msg)
            await self.write_node_stdout(task_id, node.id, "[react-preview] npm install succeeded")

            # Stage 3: Build validation loop
            # dev_proc is tracked so it can be terminated in finally, preventing
            # the Vite server from lingering and holding port 5173 after the
            # node finishes or fails.
            dev_proc: Optional[asyncio.subprocess.Process] = None
            try:
                for attempt in range(1, max_rounds + 1):
                    if task.status != TaskStatus.RUNNING:
                        return

                    if attempt > 1:
                        node.current_round = attempt - 1
                        node.display_round = attempt - 1
                        node.max_rounds = max_rounds
                        await self._broadcast_ws(task_id, {
                            "type": "loop_round_changed",
                            "task_id": task_id,
                            "node_id": node.id,
                            "round": attempt - 1,
                            "max_rounds": max_rounds,
                        })

                    await self.write_node_stdout(task_id, node.id, f"[react-preview] Round {attempt}/{max_rounds}: validating build...")

                    build_ok, errors = await svc._npm_build_validate(react_dir, on_log)

                    if build_ok:
                        await self.write_node_stdout(task_id, node.id, f"[react-preview] Build succeeded (attempt {attempt})")
                        # Start dev server briefly to verify runtime, then close it
                        react_url, dev_proc = await svc._start_dev_server(react_dir, on_log)
                        if react_url:
                            await self.write_node_stdout(task_id, node.id, f"[react-preview] Runtime verified: {react_url}")
                        else:
                            await self.write_node_stdout(task_id, node.id, "[react-preview] Dev server failed to start (build passed)")
                        await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)
                        await self._persist_task_async(task)
                        return

                    # Build failed
                    await self.write_node_stdout(task_id, node.id, f"[react-preview] Build failed (attempt {attempt}/{max_rounds})")

                    if attempt >= max_rounds:
                        error = f"React build failed after {max_rounds} rounds. Last errors: {'; '.join(errors[:3])}"
                        await self.write_node_stdout(task_id, node.id, f"[react-preview] {error}")
                        await self._complete_node(task_id, task, node, NodeStatus.FAILED, error)
                        task.status = TaskStatus.FAILED
                        task.ended_at = datetime.now()
                        await self._persist_task_async(task)
                        await self._broadcast_ws(task_id, {"type": "task_failed", "task_id": task_id, "error": error})
                        return

                    # Write build_errors.json for agent to read.
                    # Use the agent_runner-created per-node output dir
                    # (task_dir / "react-preview", named after fix_node.id)
                    # for fix-loop artifacts, so react_preview/ holds only the
                    # React project itself (src/dist/public/...) and
                    # react-preview/ holds agent fix outputs (build_errors,
                    # fix_report, etc.). The dir is created lazily here in
                    # case the agent_runner's makedirs ran before the first
                    # build attempt; mkdir(exist_ok=True) is a no-op if so.
                    loops_dir = task_dir / node.id / f"round-{attempt}"
                    loops_dir.mkdir(parents=True, exist_ok=True)
                    build_errors_path = loops_dir / "build_errors.json"

                    # List available assets
                    assets_dir = react_dir / "public" / "assets"
                    available_assets = [f.name for f in assets_dir.iterdir()] if assets_dir.exists() else []

                    build_errors_path.write_text(json.dumps({
                        "round": attempt,
                        "project_path": str(react_dir),
                        "jsx_path": str(react_dir / "src" / "figma" / "FigmaNode.jsx"),
                        "assets_dir": str(assets_dir),
                        "available_assets": available_assets,
                        "errors": [{"file": "src/figma/FigmaNode.jsx", "line": 0, "message": e} for e in errors],
                    }, ensure_ascii=False, indent=2), encoding="utf-8")

                    # Run agent fix with react-jsx-fix skill.
                    # fix_node.id reuses the parent platform node's id so that
                    # agent_runner's per-node output dir collapses into the
                    # parent's directory instead of creating stray top-level
                    # task dirs like "react-fix-1/".
                    fix_node = PipelineNode(
                        id=node.id,
                        name=f"{node.name} (Fix R{attempt})",
                        skill="react-jsx-fix",
                        subagent_type=node.subagent_type,
                        description="Fix React JSX compilation errors",
                        execution_mode="",
                        is_loop=False,
                        max_rounds=1,
                        sub_nodes=[],
                        depends_on=[],
                        loop_back_to=None,
                        loop_label=None,
                    )

                    fix_prompt = self._build_d2c_react_fix_prompt(
                        task, attempt, max_rounds, errors, str(build_errors_path),
                    )

                    skill_to_node: Dict[str, PipelineNode] = {"react-jsx-fix": fix_node, fix_node.id: fix_node}
                    await self._run_single_e2e_node(
                        task_id, task, runner, fix_node,
                        skill_to_node, fix_prompt, all_active_nodes,
                        mirror_to_node_id=node.id,
                    )

                    # Verify fix_report.json
                    fix_report_path = loops_dir / "fix_report.json"
                    if not fix_report_path.exists():
                        await self.write_node_stdout(task_id, node.id, "[react-preview] Warning: fix_report.json not produced")
                    else:
                        await self.write_node_stdout(task_id, node.id, "[react-preview] Agent fix report received")

                await self._complete_node(task_id, task, node, NodeStatus.FAILED, "React build failed after max rounds")
            finally:
                # Always terminate the dev server so it doesn't linger and
                # hold port 5173 after the node finishes or fails.
                # On Windows, `npm run dev` spawns a child node.exe (Vite)
                # that survives kill() on the npm.cmd shim — we must kill
                # the whole tree via taskkill /T (see kill_process_tree).
                if dev_proc is not None:
                    try:
                        await svc.stop_process(dev_proc)
                        await self.write_node_stdout(task_id, node.id, "[react-preview] Dev server stopped")
                    except Exception:
                        pass
        except Exception as e:
            await self.write_node_stdout(task_id, node.id, f"[react-preview] [ERROR] {type(e).__name__}: {e}")
            await self._complete_node(task_id, task, node, NodeStatus.FAILED, str(e))
            raise

    @staticmethod
    def _build_d2c_react_fix_prompt(task: TaskExecution, attempt: int, max_rounds: int, errors: list[str], build_errors_path: str) -> str:
        task_dir = Path(task.assets_output_path).expanduser() if task.assets_output_path else Path(task.target_project_path)
        errors_text = "\n".join(errors[:20]) if errors else "(no error details extracted)"
        # fix_report.json goes in the same dir as build_errors.json (per
        # react-jsx-fix SKILL.md §3). That dir is the per-node output dir
        # (task_dir/react-preview/round-N) created by pipeline_service and
        # reused by agent_runner's per-node makedirs — keeping fix-loop
        # artifacts out of the react_preview/ project tree.
        fix_report_path = Path(build_errors_path).parent / "fix_report.json"
        return "\n".join([
            "",
            "REACT PREVIEW FIX CONTEXT:",
            "-" * 40,
            f"Build attempt: {attempt}/{max_rounds}",
            f"Build errors file: {build_errors_path}",
            f"Fix report file: {fix_report_path}",
            f"React project path: {task_dir}/react_preview",
            f"JSX file to fix: {task_dir}/react_preview/src/figma/FigmaNode.jsx",
            f"Static assets directory: {task_dir}/react_preview/public/assets",
            "",
            "Build errors:",
            errors_text,
            "",
            "You are in a REACT JSX FIX loop. The MCP-generated JSX has compilation errors.",
            "Follow the react-jsx-fix skill: read build_errors.json, fix the specific",
            "JSX compilation errors (syntax, imports, asset paths), and write fix_report.json",
            f"to {fix_report_path}.",
            "Make minimal necessary changes. Do NOT rewrite the entire JSX or simplify",
            "the UI structure. Fix asset paths to use /assets/<filename> format.",
            "",
        ])

    async def _run_d2c_build_node(
        self, task_id: str, task: TaskExecution, node: PipelineNode,
        runner: AgentRunner, all_active_nodes: List[PipelineNode],
    ):
        """Platform node: call `devecocli build` + loop back to ui-generate on failure.

        Each round spawns `devecocli build --build-mode debug` (see
        D2cFigmaService.build_project). On failure (non-zero exit code), the
        ui-generate node is reset and re-run with the arkui-build-fix skill so
        the Agent fixes the ArkTS code, then the next round re-runs the build.
        """
        from services.d2c_service import D2cFigmaService

        await self._activate_node(task_id, task, node)
        try:
            task_dir = Path(task.assets_output_path).expanduser() if task.assets_output_path else Path(task.target_project_path)
            # Load MCP bindings so run_and_capture can talk to the
            # DevEco Toolbox MCP (deveco-mcp) for start_app +
            # perform_ui_action + get_app_ui_tree after a successful build.
            mcp_configs = self._load_mcp_bindings_for_scenario(task.scenario_id)
            svc = D2cFigmaService(
                self.task_supervisor,
                task_id,
                node.id,
            )
            max_rounds = node.max_rounds or 3

            # The build node can be re-entered multiple times by the
            # fidelity node's visual-fix loop (fidelity → ui-generate →
            # build → fidelity → ...). Each re-entry is a new "time" —
            # we nest rounds under time-1/, time-2/, etc. so the worst
            # case (fidelity 3 rounds × build 3 rounds = 9 build rounds)
            # has a clear directory structure:
            #   build/time-1/round-1
            #   build/time-1/round-2
            #   build/time-1/round-3   (fidelity round 1 finishes here)
            #   build/time-2/round-1
            #   ...
            # The fidelity node picks the newest time-* / newest round-* as
            # the build artifacts to score.
            build_root = task_dir / node.id
            build_root.mkdir(parents=True, exist_ok=True)
            existing_times = [
                p for p in build_root.iterdir()
                if p.is_dir() and p.name.startswith("time-")
            ]
            def _time_num(p):
                try:
                    return int(p.name.split("-", 1)[1])
                except Exception:
                    return -1
            existing_times.sort(key=_time_num, reverse=True)
            if existing_times:
                # If the latest time-* has no completed rounds (e.g. an
                # earlier build crashed before writing anything), reuse it;
                # otherwise start a new time-*.
                latest_time = existing_times[0]
                any_round_done = any(
                    (latest_time / f"round-{r}" / "hvigor_build.log").exists()
                    for r in range(1, max_rounds + 1)
                )
                if any_round_done:
                    time_index = _time_num(latest_time) + 1
                else:
                    time_index = _time_num(latest_time)
            else:
                time_index = 1
            time_dir = build_root / f"time-{time_index}"
            time_dir.mkdir(parents=True, exist_ok=True)
            await self.write_node_stdout(task_id, node.id, f"[d2c-build] Build round group: time-{time_index}")

            def _fmt_errors(err_list: list) -> str:
                """Render structured error records as a readable string for
                stdout / task_failed broadcasts. Accepts both the new
                dict-shaped records ({file, line, message, ...}) and
                legacy plain strings."""
                lines = []
                for e in err_list:
                    if isinstance(e, dict):
                        sev = e.get("severity", "error")
                        fp = e.get("file") or "(unknown file)"
                        ln = e.get("line") or 0
                        msg = e.get("message") or ""
                        code = e.get("code") or ""
                        lines.append(f"[{sev}] {fp}:{ln} {code} {msg}".strip())
                    else:
                        lines.append(str(e))
                return "\n".join(lines)

            for attempt in range(1, max_rounds + 1):
                if task.status != TaskStatus.RUNNING:
                    return

                # Create the per-round output dir at the TOP of each round
                # (before build_project writes hvigor_build.log into it)
                # so that round-1 / round-2 / round-3 all exist on disk —
                # previously round-N was only created when attempt < max_rounds,
                # which is why the last round left no directory.
                # Rounds nest under the current time-* group so the
                # directory tree shows the loop-back history.
                round_dir = time_dir / f"round-{attempt}"
                round_dir.mkdir(parents=True, exist_ok=True)

                # Broadcast loop round at the START of each round with
                # round = attempt - 1 (= number of already-completed rounds)
                # so the frontend DAG shows R0/3 as soon as the loop node
                # activates and counts up as each round begins.
                node.current_round = attempt - 1
                node.display_round = attempt - 1
                node.max_rounds = max_rounds
                await self._broadcast_ws(task_id, {
                    "type": "loop_round_changed",
                    "task_id": task_id,
                    "node_id": node.id,
                    "round": attempt - 1,
                    "max_rounds": max_rounds,
                })

                await self.write_node_stdout(task_id, node.id, f"[d2c-build] Round {attempt}/{max_rounds}: building...")

                async def on_log(msg: str):
                    full_line = f"[d2c-build] {msg}"
                    target_node = self._find_node_by_id(task_id, node.id)
                    if target_node:
                        target_node.stdout_lines.append(full_line)
                    if task_id not in self._stdout_buffers:
                        self._stdout_buffers[task_id] = {}
                    if node.id not in self._stdout_buffers[task_id]:
                        self._stdout_buffers[task_id][node.id] = []
                    self._stdout_buffers[task_id][node.id].append(full_line)
                    self.task_supervisor.submit(
                        task_id,
                        lambda: self._broadcast_ws(task_id, {
                            "type": "stdout_line",
                            "task_id": task_id,
                            "node_id": node.id,
                            "line": full_line,
                        }),
                        node_id=node.id,
                        name="broadcast-stdout",
                        owner="websocket",
                    )

                # Per-round hvigor log path so each round's build log is
                # preserved separately under round-N/hvigor_build.log
                # instead of all rounds overwriting the same file.
                round_log_path = round_dir / "hvigor_build.log"
                logs, result = await svc.build_project(
                    task_dir, mcp_configs=mcp_configs,
                    on_log=on_log, log_path=str(round_log_path),
                )
                for line in logs:
                    await self.write_node_stdout(task_id, node.id, f"[d2c-build] {line}")

                # Broadcast round = attempt (this round just finished) so the
                # badge reflects the total number of rounds actually executed.
                # Without this, the last round (max_rounds) would leave the
                # badge stuck at R(N-1)/N because no next-round start broadcast
                # ever fires after the final build completes.
                node.current_round = attempt
                node.display_round = attempt
                await self._broadcast_ws(task_id, {
                    "type": "loop_round_changed",
                    "task_id": task_id,
                    "node_id": node.id,
                    "round": attempt,
                    "max_rounds": max_rounds,
                })

                if result["success"]:
                    await self.write_node_stdout(task_id, node.id, f"[d2c-build] Build succeeded (attempt {attempt})")

                    # ─── Run + Screenshot (single MCP session) ───────
                    # Build success → run_and_capture does 4 tools in ONE
                    # MCP session: tools/list → start_app → perform_ui_action
                    # (screenshot) → get_app_ui_tree. Keeping all calls in
                    # one session preserves the MCP server's internal
                    # "device ready" state — re-spawning between start_app
                    # and screenshot caused "Timeout waiting for emulator
                    # to start" because the new server process had to
                    # re-discover the device.
                    run_log_path = round_dir / "deveco_mcp_run.log"
                    await self.write_node_stdout(task_id, node.id, f"[d2c-build] App running; capturing screenshot + UI tree via DevEco MCP...")
                    try:
                        run_logs, run_result = await svc.run_and_capture(
                            task_dir, round_dir, mcp_configs=mcp_configs,
                            on_log=on_log, log_path=str(run_log_path),
                            hvd=task.device_sn or "Pura 90",
                        )
                        for line in run_logs:
                            await self.write_node_stdout(task_id, node.id, f"[d2c-build] {line}")
                    except Exception as e:
                        await self.write_node_stdout(task_id, node.id, f"[d2c-build] run_and_capture failed: {e}")
                        await self._complete_node(task_id, task, node, NodeStatus.FAILED, str(e))
                        task.status = TaskStatus.FAILED
                        task.ended_at = datetime.now()
                        await self._persist_task_async(task)
                        await self._broadcast_ws(task_id, {
                            "type": "task_failed", "task_id": task_id, "error": f"run_and_capture failed: {e}",
                        })
                        return

                    if not run_result.get("success"):
                        # run_and_capture failure = device/launch/screenshot
                        # issue, NOT an ArkTS compile error. Looping back to
                        # ui-generate won't help (the Agent can't fix a dead
                        # emulator or a missing device by editing ArkTS). So
                        # we don't loop back here — the node fails outright.
                        run_errors = run_result.get("errors", [])
                        err_msg = _fmt_errors(run_errors) or "run_and_capture failed"
                        await self.write_node_stdout(task_id, node.id, f"[d2c-build] run_and_capture failed (attempt {attempt}/{max_rounds}); aborting build node (not a code-fixable error).")
                        await self._complete_node(task_id, task, node, NodeStatus.FAILED, err_msg)
                        task.status = TaskStatus.FAILED
                        task.ended_at = datetime.now()
                        await self._persist_task_async(task)
                        await self._broadcast_ws(task_id, {
                            "type": "task_failed", "task_id": task_id, "error": err_msg,
                        })
                        return
                    # Run + screenshot + UI tree all done in one session.
                    screenshot_path = run_result.get("screenshot_path")
                    if screenshot_path:
                        await self.write_node_stdout(task_id, node.id, f"[d2c-build] Screenshot saved: {screenshot_path}")
                    inspector_path = run_result.get("inspector_tree_path")
                    if inspector_path:
                        await self.write_node_stdout(task_id, node.id, f"[d2c-build] UI tree saved: {inspector_path}")

                    # Build + run + screenshot + UI tree all succeeded →
                    # the build node is DONE. Don't fall through to the
                    # failure loop-back block below.
                    await self._complete_node(task_id, task, node, NodeStatus.COMPLETED, "Build + run + screenshot succeeded")
                    return

                # Build failed → check failure type to decide between
                # hard-abort and loop-back to ui-generate.
                errors = result.get("errors", [])
                failure_type = result.get("failure_type", "")

                if failure_type == "sync":
                    # project_sync failed (ohpm install / hvigor configure /
                    # dependency issue). The arkui-build-fix Agent can't fix
                    # these by editing ArkTS code, so loop-back is pointless.
                    # Abort the build node immediately on the first sync
                    # failure, regardless of attempt number.
                    err_msg = _fmt_errors(errors) or "project_sync failed"
                    await self.write_node_stdout(task_id, node.id, f"[d2c-build] project_sync failed (attempt {attempt}/{max_rounds}); aborting build node (not a code-fixable error).")
                    await self._complete_node(task_id, task, node, NodeStatus.FAILED, err_msg)
                    task.status = TaskStatus.FAILED
                    task.ended_at = datetime.now()
                    await self._persist_task_async(task)
                    await self._broadcast_ws(task_id, {
                        "type": "task_failed", "task_id": task_id, "error": err_msg,
                    })
                    return

                # build_project failure (ArkTS compile errors) → loop back
                # to ui-generate with arkui-build-fix skill so the Agent
                # can patch the code and we re-build next round.
                await self.write_node_stdout(task_id, node.id, f"[d2c-build] Build failed (attempt {attempt}/{max_rounds}), looping back to ui-generate for fix...")

                if attempt >= max_rounds:
                    await self.write_node_stdout(task_id, node.id, f"[d2c-build] Build failed after {max_rounds} attempts")
                    await self._complete_node(task_id, task, node, NodeStatus.FAILED, _fmt_errors(errors))
                    task.status = TaskStatus.FAILED
                    task.ended_at = datetime.now()
                    await self._persist_task_async(task)
                    await self._broadcast_ws(task_id, {
                        "type": "task_failed", "task_id": task_id, "error": _fmt_errors(errors),
                    })
                    return

                # Write build_errors.json for the agent to read (per
                # arkui-build-fix SKILL.md). Uses the per-round dir created
                # above so fix reports don't overwrite each other across rounds.
                # `errors` is already a list of structured records with
                # {file, line, col, severity, code, message, suggestion} as
                # produced by D2cFigmaService._parse_arkts_errors. We pass
                # them through verbatim so the Agent has real file/line to fix.
                build_errors_path = round_dir / "build_errors.json"
                build_errors_path.write_text(json.dumps({
                    "round": attempt,
                    "project_path": str(task_dir / "Myapplication"),
                    "errors": errors,
                }, ensure_ascii=False, indent=2), encoding="utf-8")

                # Reset ui-generate node and switch skill to arkui-build-fix
                # so the Agent only fixes ArkTS compile errors (no full re-gen).
                ui_node = next((n for n in task.pipeline.nodes if n.id == "ui-generate"), None)
                if not ui_node:
                    await self.write_node_stdout(task_id, node.id, "[d2c-build] ui-generate node not found; cannot loop back for fix")
                    await self._complete_node(task_id, task, node, NodeStatus.FAILED, _fmt_errors(errors))
                    task.status = TaskStatus.FAILED
                    task.ended_at = datetime.now()
                    await self._persist_task_async(task)
                    await self._broadcast_ws(task_id, {
                        "type": "task_failed", "task_id": task_id, "error": _fmt_errors(errors),
                    })
                    return

                self._reset_node_for_resume(task_id, ui_node)
                ui_node.skill = "arkui-build-fix"
                fix_prompt = self._build_d2c_build_fix_prompt(
                    task, attempt, max_rounds, errors, str(build_errors_path),
                )

                skill_to_node: Dict[str, PipelineNode] = {"arkui-build-fix": ui_node, ui_node.id: ui_node}
                await self._run_single_e2e_node(
                    task_id, task, runner, ui_node,
                    skill_to_node, fix_prompt, all_active_nodes,
                    mirror_to_node_id=node.id,
                )

                # Restore ui-generate skill after the fix agent ran.
                ui_node.skill = "react-to-arkui"

                # Verify build_fix_report.json (informational only)
                fix_report_path = round_dir / "build_fix_report.json"
                if not fix_report_path.exists():
                    await self.write_node_stdout(task_id, node.id, "[d2c-build] Warning: build_fix_report.json not produced")
                else:
                    await self.write_node_stdout(task_id, node.id, "[d2c-build] Agent fix report received")
        except Exception as e:
            await self.write_node_stdout(task_id, node.id, f"[d2c-build] [ERROR] {type(e).__name__}: {e}")
            await self._complete_node(task_id, task, node, NodeStatus.FAILED, str(e))
            raise

    async def _run_d2c_fidelity_node(
        self, task_id: str, task: TaskExecution, node: PipelineNode,
        runner: AgentRunner, all_active_nodes: List[PipelineNode],
    ):
        """Platform node: fidelity score + visual fix loop."""
        from services.d2c_service import D2cFigmaService

        # Short-circuit if a prior stage (e.g. build) already failed the task.
        # We mark the node as SKIPPED instead of activating it, so the UI
        # doesn't show "running" forever.
        if task.status != TaskStatus.RUNNING:
            await self._complete_node(task_id, task, node, NodeStatus.SKIPPED,
                                      f"Skipped: task status is {task.status.value}")
            return

        await self._activate_node(task_id, task, node)
        try:
            task_dir = Path(task.assets_output_path).expanduser() if task.assets_output_path else Path(task.target_project_path)
            # Load MCP bindings so run_and_capture can talk to the
            # DevEco Toolbox MCP (deveco-mcp) for start_app +
            # perform_ui_action + get_app_ui_tree. Same path as the build
            # node uses post-build.
            mcp_configs = self._load_mcp_bindings_for_scenario(task.scenario_id)
            svc = D2cFigmaService(
                self.task_supervisor,
                task_id,
                node.id,
            )
            max_rounds = node.max_rounds or 3

            # Figma baseline paths (from figma-fetch)
            figma_screenshot = task_dir / "figma_fetch" / "preview.png"
            figma_layout = task_dir / "figma_fetch" / "figma_layout_raw.json"

            score_history: list[dict] = []

            for attempt in range(1, max_rounds + 1):
                if task.status != TaskStatus.RUNNING:
                    return

                if attempt > 1:
                    node.current_round = attempt - 1
                    node.display_round = attempt - 1
                    node.max_rounds = max_rounds
                    await self._broadcast_ws(task_id, {
                        "type": "loop_round_changed",
                        "task_id": task_id,
                        "node_id": node.id,
                        "round": attempt - 1,
                        "max_rounds": max_rounds,
                    })

                # Fidelity node workspace: task_dir/fidelity/. Loop artifacts
                # live under fidelity/loops/visual-fix/round-N/ so they stay
                # with the fidelity node's workspace, not in task root.
                round_dir = task_dir / "fidelity" / "loops" / "visual-fix" / f"round-{attempt}"
                round_dir.mkdir(parents=True, exist_ok=True)

                await self.write_node_stdout(task_id, node.id, f"[d2c-fidelity] Round {attempt}/{max_rounds}: fetching harmony output...")

                async def on_log(msg: str):
                    await self.write_node_stdout(task_id, node.id, f"[d2c-fidelity] {msg}")

                # Step 1: Locate the latest build artifacts.
                # The fidelity node NEVER re-launches the app itself — it
                # always reuses the screenshot + UI tree captured by the
                # build node's last round. The build node is re-entered by
                # the visual-fix loop (fidelity → ui-generate → build), so
                # after each visual-fix iteration the build node has
                # already re-built + re-run + re-captured; fidelity just
                # picks the newest time-*/round-*/harmony_output.
                build_root = task_dir / "build"
                last_build_round_dir = None
                if build_root.exists():
                    # Glob all time-* / round-* dirs and pick the newest by
                    # (time_index, round_index) tuple.
                    candidates: list[tuple[int, int, Path]] = []
                    for time_p in build_root.iterdir():
                        if not (time_p.is_dir() and time_p.name.startswith("time-")):
                            continue
                        try:
                            t_num = int(time_p.name.split("-", 1)[1])
                        except Exception:
                            continue
                        for round_p in time_p.iterdir():
                            if not (round_p.is_dir() and round_p.name.startswith("round-")):
                                continue
                            try:
                                r_num = int(round_p.name.split("-", 1)[1])
                            except Exception:
                                continue
                            # Only consider rounds that actually produced a
                            # harmony_output (i.e. build + run + screenshot
                            # all succeeded). Otherwise we might pick an
                            # in-progress or failed build round.
                            if (round_p / "harmony_output" / "screenshot.png").exists():
                                candidates.append((t_num, r_num, round_p))
                    if candidates:
                        # Highest time first, then highest round.
                        candidates.sort(key=lambda x: (x[0], x[1]), reverse=True)
                        last_build_round_dir = candidates[0][2]
                if not last_build_round_dir:
                    await self.write_node_stdout(task_id, node.id, f"[d2c-fidelity] No build/time-*/round-*/harmony_output found; cannot score.")
                    await self._complete_node(task_id, task, node, NodeStatus.FAILED, "build artifacts not found")
                    task.status = TaskStatus.FAILED
                    task.ended_at = datetime.now()
                    await self._persist_task_async(task)
                    await self._broadcast_ws(task_id, {
                        "type": "task_failed", "task_id": task_id, "error": "build artifacts not found",
                    })
                    return

                # Copy build's harmony_output into this round's workspace so
                # all downstream scoring + report paths stay local to round_dir.
                src_harmony = last_build_round_dir / "harmony_output"
                dst_harmony = round_dir / "harmony_output"
                if src_harmony.exists():
                    if dst_harmony.exists():
                        shutil.rmtree(dst_harmony, ignore_errors=True)
                    shutil.copytree(str(src_harmony), str(dst_harmony))
                    rel = last_build_round_dir.relative_to(build_root)
                    await self.write_node_stdout(task_id, node.id, f"[d2c-fidelity] Reusing build artifacts from build/{rel}/harmony_output")
                else:
                    await self.write_node_stdout(task_id, node.id, f"[d2c-fidelity] Build's harmony_output not found at {src_harmony}; cannot score.")
                    await self._complete_node(task_id, task, node, NodeStatus.FAILED, "build harmony_output missing")
                    task.status = TaskStatus.FAILED
                    task.ended_at = datetime.now()
                    await self._persist_task_async(task)
                    await self._broadcast_ws(task_id, {
                        "type": "task_failed", "task_id": task_id, "error": "build harmony_output missing",
                    })
                    return

                harmony_screenshot = dst_harmony / "screenshot.png"
                # Prefer the extracted content file (just the ArkUI
                # component tree) over the full MCP envelope.
                harmony_inspector = dst_harmony / "inspector_tree_content.json"
                if not harmony_inspector.exists():
                    harmony_inspector = dst_harmony / "inspector_tree.json"

                # Step 2+3: Score fidelity
                await self.write_node_stdout(task_id, node.id, "[d2c-fidelity] Running fidelity comparison...")

                score_logs, score_result = await svc.score_fidelity(
                    task, round_dir,
                    figma_screenshot, figma_layout,
                    harmony_screenshot, harmony_inspector,
                    on_log,
                )
                for line in score_logs:
                    await self.write_node_stdout(task_id, node.id, f"[d2c-fidelity] {line}")

                overall_score = score_result.get("overall_score", 0)
                issues = score_result.get("issues", [])
                await self.write_node_stdout(task_id, node.id, f"[d2c-fidelity] Score: {overall_score}/100, issues: {len(issues)}")

                # Broadcast round = attempt (this round just finished) so the
                # badge reflects the total number of rounds actually executed.
                # Without this, the last round (max_rounds) would leave the
                # badge stuck at R(N-1)/N because no next-round start broadcast
                # ever fires after the final round completes.
                node.current_round = attempt
                node.display_round = attempt
                await self._broadcast_ws(task_id, {
                    "type": "loop_round_changed",
                    "task_id": task_id,
                    "node_id": node.id,
                    "round": attempt,
                    "max_rounds": max_rounds,
                })

                # Append to score history
                score_history.append({
                    "round": attempt,
                    "score": overall_score,
                    "issues_count": len(issues),
                    "issues_summary": [i.get("issue", str(i)) if isinstance(i, dict) else str(i) for i in issues[:3]],
                })

                # Write score_history.json under the fidelity workspace
                fidelity_dir = task_dir / "fidelity"
                fidelity_dir.mkdir(parents=True, exist_ok=True)
                (fidelity_dir / "score_history.json").write_text(
                    json.dumps(score_history, ensure_ascii=False, indent=2), encoding="utf-8",
                )

                # Step 4: Check if done.
                # Loop trigger is based on the denoised (清洗对比) total score only.
                # The `issues` list is NOT used for the loop decision — it is only
                # passed to the visual-fix agent when the loop actually runs.
                if overall_score >= FIDELITY_THRESHOLD:
                    await self.write_node_stdout(task_id, node.id, f"[d2c-fidelity] Passed (score={overall_score})")

                    # Copy final round products to top-level directories
                    for sub in ["harmony_output", "figma_baseline", "comparison", "report"]:
                        src = round_dir / sub
                        dst = task_dir / sub
                        if src.exists():
                            if dst.exists():
                                shutil.rmtree(dst, ignore_errors=True)
                            shutil.copytree(str(src), str(dst))

                    # Generate d2c_summary.md
                    summary_lines = ["# D2C Summary\n", f"Final score: {overall_score}/100\n", "\n## Score History\n"]
                    summary_lines.append("| Round | Score | Issues |\n|-------|-------|--------|")
                    for entry in score_history:
                        summary_lines.append(f"| {entry['round']} | {entry['score']} | {entry['issues_count']} |")
                    (task_dir / "d2c_summary.md").write_text("\n".join(summary_lines), encoding="utf-8")

                    # Step 4.5: Mandatory LLM analysis report.
                    # Run the fidelity-analysis skill once to produce
                    # llm_analysis.json under the final report directory.
                    await self._run_d2c_fidelity_llm_analysis(
                        task_id, task, node, runner, task_dir, all_active_nodes,
                    )

                    await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)
                    await self._persist_task_async(task)
                    return

                # Step 5: Visual fix loop
                await self.write_node_stdout(task_id, node.id, f"[d2c-fidelity] Score below threshold, entering visual fix loop...")

                if attempt >= max_rounds:
                    await self.write_node_stdout(task_id, node.id, f"[d2c-fidelity] Max rounds reached. Final score: {overall_score}")

                    # Copy final round products to top-level
                    for sub in ["harmony_output", "figma_baseline", "comparison", "report"]:
                        src = round_dir / sub
                        dst = task_dir / sub
                        if src.exists():
                            if dst.exists():
                                shutil.rmtree(dst, ignore_errors=True)
                            shutil.copytree(str(src), str(dst))

                    # Generate d2c_summary.md
                    summary_lines = ["# D2C Summary\n", f"Final score: {overall_score}/100 (max rounds reached)\n", "\n## Score History\n"]
                    summary_lines.append("| Round | Score | Issues |\n|-------|-------|--------|")
                    for entry in score_history:
                        summary_lines.append(f"| {entry['round']} | {entry['score']} | {entry['issues_count']} |")
                    (task_dir / "d2c_summary.md").write_text("\n".join(summary_lines), encoding="utf-8")

                    # Step 5.5: Mandatory LLM analysis report (max rounds path).
                    await self._run_d2c_fidelity_llm_analysis(
                        task_id, task, node, runner, task_dir, all_active_nodes,
                    )

                    await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)
                    await self._persist_task_async(task)
                    return

                # Write visual_issues.json
                visual_issues_path = round_dir / "visual_issues.json"
                visual_issues_path.write_text(json.dumps({
                    "round": attempt,
                    "overall_score": overall_score,
                    "issues": issues,
                }, ensure_ascii=False, indent=2), encoding="utf-8")

                # Step 5.1: Generate this round's LLM analysis report BEFORE
                # invoking the visual-fix agent, so the agent can consume
                # llm_analysis.json (structured problem list / fix plan /
                # priority) together with the comparison/report artifacts.
                # The analysis targets round_dir (not task_dir) so it sees
                # this round's metrics, not a stale top-level copy.
                round_comparison_dir = round_dir / "comparison"
                round_report_dir = round_dir / "report"
                await self.write_node_stdout(
                    task_id, node.id,
                    f"[d2c-fidelity] Round {attempt}: preparing LLM analysis + artifacts for visual-fix agent",
                )
                await self.write_node_stdout(
                    task_id, node.id,
                    f"[d2c-fidelity] Round {attempt}: comparison artifacts -> {round_comparison_dir}",
                )
                await self.write_node_stdout(
                    task_id, node.id,
                    f"[d2c-fidelity] Round {attempt}: report artifacts -> {round_report_dir}",
                )
                await self._run_d2c_fidelity_llm_analysis(
                    task_id, task, node, runner, round_dir, all_active_nodes,
                )
                round_llm_analysis_path = round_report_dir / "llm_analysis.json"
                if round_llm_analysis_path.exists():
                    await self.write_node_stdout(
                        task_id, node.id,
                        f"[d2c-fidelity] Round {attempt}: LLM analysis report -> {round_llm_analysis_path}",
                    )
                else:
                    await self.write_node_stdout(
                        task_id, node.id,
                        f"[d2c-fidelity] Round {attempt}: Warning — llm_analysis.json not produced, visual-fix agent will run without it",
                    )

                # Reset ui-generate + build nodes
                ui_node = next((n for n in task.pipeline.nodes if n.id == "ui-generate"), None)
                build_node = next((n for n in task.pipeline.nodes if n.id == "build"), None)

                if ui_node:
                    self._reset_node_for_resume(task_id, ui_node)
                    ui_node.skill = "arkui-visual-fix"
                    fix_suggestions_path = round_report_dir / "fix_suggestions.json"
                    # Harmony screenshot + inspector tree (from build artifacts)
                    harmony_shot = str(dst_harmony / "screenshot.png") if dst_harmony else ""
                    harmony_insp = str(dst_harmony / "inspector_tree_content.json") if dst_harmony else ""
                    if not harmony_insp and dst_harmony:
                        alt = dst_harmony / "inspector_tree.json"
                        harmony_insp = str(alt) if alt.exists() else ""
                    fix_prompt = self._build_d2c_visual_fix_prompt(
                        task, attempt, max_rounds, issues,
                        str(visual_issues_path), str(round_dir),
                        str(round_llm_analysis_path) if round_llm_analysis_path.exists() else "",
                        str(round_comparison_dir), str(round_report_dir),
                        str(fix_suggestions_path) if fix_suggestions_path.exists() else "",
                        str(task_dir / "figma_fetch" / "preview.png"),
                        str(task_dir / "figma_fetch" / "figma_layout_raw.json"),
                        harmony_shot,
                        harmony_insp,
                    )
                    await self.write_node_stdout(
                        task_id, node.id,
                        f"[d2c-fidelity] Round {attempt}: handing off to visual-fix agent "
                        f"(comparison={round_comparison_dir}, report={round_report_dir}, "
                        f"llm_analysis={round_llm_analysis_path if round_llm_analysis_path.exists() else 'N/A'}, "
                        f"fix_suggestions={'yes' if fix_suggestions_path.exists() else 'N/A'})",
                    )

                    skill_to_node: Dict[str, PipelineNode] = {"arkui-visual-fix": ui_node, ui_node.id: ui_node}
                    await self._run_single_e2e_node(
                        task_id, task, runner, ui_node,
                        skill_to_node, fix_prompt, all_active_nodes,
                        mirror_to_node_id=node.id,
                    )

                    # Verify visual_fix_report.json
                    fix_report_path = round_dir / "visual_fix_report.json"
                    if not fix_report_path.exists():
                        await self.write_node_stdout(task_id, node.id, "[d2c-fidelity] Warning: visual_fix_report.json not produced")
                    else:
                        await self.write_node_stdout(task_id, node.id, "[d2c-fidelity] Agent fix report received")

                    # Reset ui-generate skill back
                    ui_node.skill = "react-to-arkui"

                # Rebuild after visual fix
                if build_node:
                    self._reset_node_for_resume(task_id, build_node)
                    await self.write_node_stdout(task_id, node.id, "[d2c-fidelity] Rebuilding after visual fix (full build-fix loop)...")

                    await self._run_d2c_build_node(
                        task_id, task, build_node, runner, all_active_nodes,
                    )
                    # _run_d2c_build_node sets task.status=FAILED + returns
                    # on hard failure; check build_node.status too.
                    if build_node.status != NodeStatus.COMPLETED:
                        await self.write_node_stdout(task_id, node.id, "[d2c-fidelity] Rebuild failed after visual fix")
                        await self._complete_node(task_id, task, node, NodeStatus.FAILED, "Rebuild failed after visual fix")
                        if task.status != TaskStatus.FAILED:
                            task.status = TaskStatus.FAILED
                            task.ended_at = datetime.now()
                        await self._persist_task_async(task)
                        await self._broadcast_ws(task_id, {"type": "task_failed", "task_id": task_id, "error": "Rebuild failed"})
                        return
                    await self.write_node_stdout(task_id, node.id, "[d2c-fidelity] Rebuild succeeded; continuing to next fidelity round")

            await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)
            await self._persist_task_async(task)
        except Exception as e:
            await self.write_node_stdout(task_id, node.id, f"[d2c-fidelity] [ERROR] {type(e).__name__}: {e}")
            await self._complete_node(task_id, task, node, NodeStatus.FAILED, str(e))
            raise

    async def _run_d2c_fidelity_llm_analysis(
        self, task_id: str, task: TaskExecution, node: PipelineNode,
        runner: AgentRunner, task_dir: Path, all_active_nodes: List[PipelineNode],
    ):
        """Run the fidelity-analysis skill once to produce llm_analysis.json.

        Reuses the same capability as the eval-ui-fidelity scenario's
        fidelity-report node (skill=fidelity-analysis). That scenario relies
        on the main dispatch loop to (a) inject artifact paths via
        ``_build_fidelity_prompt_override`` and (b) run the node through the
        normal E2E skill stage. The d2c-fidelity-score node is platform-
        executed and bypasses that dispatch, so we drive the same two steps
        directly here: build the prompt with the shared helper, then run a
        transient fidelity-analysis node via ``_run_single_e2e_node``.

        ``task_dir`` is either the task's top-level output dir (when called
        from the Passed / Max-rounds path) or a per-round dir (when called
        from the visual-fix loop). _task_output_dir must resolve to it, so we
        blank out WORKSPACE_PATH in the prompt copy and override
        assets_output_path to task_dir — the same trick score_fidelity uses.
        """
        import copy as _copy
        from models.models import PipelineNode as _PN
        from services.fidelity_service import _task_output_dir

        # Throwaway shallow copy; never mutate the real task object.
        # Override WORKSPACE_PATH -> "" so _task_output_dir falls through to
        # task.assets_output_path, then point assets_output_path at task_dir
        # so out_dir == task_dir (covers both task_dir and round_dir cases).
        # Append FIGMA_INPUT_MODE: url so figma_dir resolves to
        # out_dir/figma_baseline (d2c layout) rather than comparison/figma_data.
        task_for_prompt = _copy.copy(task)
        task_for_prompt.assets_output_path = str(task_dir)
        task_for_prompt.custom_prompt = (task.custom_prompt or "") + "\nFIGMA_INPUT_MODE: url\nWORKSPACE_PATH: \n"

        out_dir = _task_output_dir(task_for_prompt, {})
        report_dir = out_dir / "report"
        summary_path = report_dir / "fidelity_summary.json"
        metrics_path = out_dir / "comparison" / "metrics.json"

        if not summary_path.exists() or not metrics_path.exists():
            await self.write_node_stdout(
                task_id, node.id,
                f"[d2c-fidelity] Skipping LLM analysis: missing summary/metrics "
                f"(summary={summary_path}, metrics={metrics_path})",
            )
            return

        await self.write_node_stdout(task_id, node.id, f"[d2c-fidelity] Generating LLM analysis report (fidelity-analysis) under {report_dir}...")

        # Transient node carrying the fidelity-analysis skill. Its output is
        # mirrored onto the parent fidelity-score node so the user sees the
        # analysis logs in the same stream.
        analysis_node = _PN(
            id="d2c-fidelity-llm-analysis",
            name="还原度LLM分析",
            skill="fidelity-analysis",
            description="基于客观指标和截图生成 llm_analysis.json",
        )
        self._stdout_buffers.setdefault(task_id, {})[analysis_node.id] = []
        self._sse_queues.setdefault(task_id, {})[analysis_node.id] = asyncio.Queue()

        # Reuse the eval-ui-fidelity prompt injector on the throwaway copy.
        # Because WORKSPACE_PATH is blanked and assets_output_path=task_dir,
        # _task_output_dir returns task_dir; url mode puts figma_dir at
        # task_dir/figma_baseline — matching where score_fidelity placed the
        # figma baseline for this round (or where Step 4 copied it for the
        # final top-level case).
        prompt = self._build_fidelity_prompt_override(task_for_prompt, task_for_prompt.custom_prompt)

        skill_to_node: Dict[str, PipelineNode] = {
            "fidelity-analysis": analysis_node,
            analysis_node.id: analysis_node,
        }

        # _run_single_e2e_node reads task fields from `task` (the real one);
        # only the prompt carries the analysis instructions, so passing the
        # original task here is fine.
        try:
            await self._run_single_e2e_node(
                task_id, task, runner, analysis_node,
                skill_to_node, prompt, all_active_nodes,
                mirror_to_node_id=node.id,
            )
            llm_report_path = report_dir / "llm_analysis.json"
            if llm_report_path.exists():
                await self.write_node_stdout(task_id, node.id, f"[d2c-fidelity] LLM analysis report generated: {llm_report_path}")
            else:
                await self.write_node_stdout(task_id, node.id, "[d2c-fidelity] Warning: llm_analysis.json not produced")
        except Exception as exc:
            await self.write_node_stdout(
                task_id, node.id,
                f"[d2c-fidelity] LLM analysis failed: {type(exc).__name__}: {exc}",
            )

    def _build_benchmark_prompt_override(self, task: TaskExecution) -> str:
        prompt = task.custom_prompt or ""
        if task.scenario_id != "full-migration-android-to-kmp-benchmark":
            return prompt

        canonical = str(self._task_kmp_artifact_root(task))
        output_path = task.assets_output_path or ""
        visual_references = self._benchmark_visual_reference_lines(task)
        foundation_library_path = (
            f"{task.target_project_path}/.opencode/skills/android-to-kmp-migrator-team/"
            "references/harmonyos-kmp-foundation-libraries.md"
        )
        foundation_api_knowledge_path = (
            f"{task.target_project_path}/.opencode/skills/android-to-kmp-migrator-team/"
            "references/foundation-api-knowledge/index.json"
        )
        external_capability_index_path = (
            f"{task.target_project_path}/{KMP_SHARED_ASSET_PATH}/"
            "foundation-knowledge/external-capabilities/index.json"
        )
        guard = [
            "",
            "BENCHMARK WORKSPACE PATH OVERRIDE:",
            "-" * 40,
            "The benchmark workspace has already been materialized. Ignore any stale `_pending` paths that may appear earlier in this prompt.",
            f"Android source project: {task.android_project_path}",
            f"Target project: {task.target_project_path}",
            f"Output directory: {output_path}",
            f"Canonical KMP artifact root: {canonical}",
            f"All `.a2c/kmp-migration` artifacts MUST be written under: {canonical}",
            "Do not read or inspect any paired KMP/CMP reference repository during migration, analysis, or validation.",
            "Reference repositories are reserved for backend benchmark-artifact-normalize and benchmark-score evaluation only.",
            "",
            "BENCHMARK KMP FOUNDATION LIBRARY CONTRACT:",
            "-" * 40,
            f"Use the project-local HarmonyOS KMP foundation library reference for dependency decisions: {foundation_library_path}",
            f"Use the fixed foundation API knowledge base for selected foundation-library APIs: {foundation_api_knowledge_path}",
            f"When no KMP foundation entry matches a Harmony host/native capability, consult the external-capability index: {external_capability_index_path}",
            "Read only the matching record/cookbook and re-check its API, ABI, package version, compile, package, and runtime gates before selecting or blocking the route.",
            "Do not infer APIs from library names and do not probe Maven during normal benchmark migration.",
            "When a knowledge-base entry has a `cookbook` path, read that cookbook and follow its recommended imports, replacement patterns, and HarmonyOS constraints before writing code.",
            f"Record dependency decisions and their source/API evidence in `{canonical}/migration_contract.json`; record the selected target coordinates, files, implementation status, and blockers in `{canonical}/implementation_ledger.json`.",
            "Inventory Android-only source Gradle dependencies/imports including Hilt/Dagger, Retrofit/OkHttp, Room/SQLite, DataStore/SharedPreferences/MMKV, Coil/Glide/Picasso, WorkManager, Firebase, protobuf/Wire, paging, logging, crypto, and test libraries.",
            "For each in-scope dependency choose exactly one decision: reuse_existing, replace_with_foundation_library, wrap_with_expect_actual, accepted_fixture, out_of_scope, or blocked.",
            "An explicit deterministic fixture requirement in scenario scope, acceptance criteria, or known risks authorizes accepted_fixture with allowedBy: scenario_contract; an explicit user instruction authorizes it with allowedBy: user_instruction. Authorization is valid only after every checked production alternative is unavailable or out of scope with evidence.",
            "For every selected foundation coordinate, record the matching API knowledge entry, linked cookbook path when present, or `api_knowledge_missing`; if missing, block or choose another known coordinate instead of guessing imports/signatures.",
            "Do not silently downgrade in-scope persistence, networking, image loading, DI, logging, paging, protobuf, or stream-test behavior to final in-memory repositories, fake API clients, manual service locators, placeholders, or unverified stubs when the foundation reference lists a compatible production library.",
            "Use the listed KMP/HarmonyOS library or record a concrete build/API blocker with user-visible impact. Final validation must check this plan was followed.",
            "",
            "BENCHMARK CANONICAL FACT SOURCE CONTRACT:",
            "-" * 40,
            "Require only three machine-readable artifacts; do not generate duplicate PRD/design/plan/parity/status Markdown files.",
            f"  - Analyze: `{canonical}/migration_contract.json`",
            f"  - Migrate: `{canonical}/implementation_ledger.json`",
            f"  - Validate: `{canonical}/validation_result.json`",
            "Embed UI/resource structure, logic behavior, dependency decisions, platform capabilities, source evidence, and acceptance criteria in migration_contract.json.",
            "Embed target files, per-item status, blockers, and implementation evidence in implementation_ledger.json.",
            "Embed machine-executed build/test/HAP evidence and per-contract verdicts in validation_result.json.",
            "",
            "BENCHMARK PRODUCTION IMPLEMENTATION CONTRACT:",
            "-" * 40,
            "For UI-bearing benchmark scopes, Phase 2 must not stop at screenshot alignment.",
            "Implement the selected UI and its real source-backed state, navigation, networking/cache/persistence, resources, permissions, system-bar/full-screen behavior, and HarmonyOS capabilities as one production vertical slice.",
            "Do not add sample, mock, fixture, placeholder, or hardcoded success data unless migration_contract.json contains an evidence-backed accepted_fixture decision authorized by the scenario/user. Authorized fixtures must remain behind replacementBoundary and be linked by dependencyDecisionId; otherwise record the item as BLOCKED.",
            "An authorized accepted_fixture is a behavior-preserving fixture: keep source-derived models and wire CMP UI -> state holder -> repository interface -> fixture behind replacementBoundary, selected only for the debug/assessment runtime.",
            "Preserve every declared loading, content, empty, error, retry, refresh, pagination, and navigation-identity behavior through the real state/event path; do not hardcode fixture content in Composables.",
            "When an authorized fixture exists, implementation must not replace the migrated UI with a primary technical unavailable/error screen. Keep dependency diagnostics in the three canonical facts and generated report instead.",
            "Record missing production capabilities in validation_result.json acceptedDifferences and notEvaluatedChecks; never claim real network, extraction, persistence, or playback checks passed through fixture data.",
            "",
        ]
        if visual_references:
            guard.extend(self._benchmark_visual_alignment_instruction_lines(task, canonical))
            guard.extend([
                "BENCHMARK VISUAL REFERENCES:",
                "-" * 40,
                "Use these Android reference screenshots for UI visual alignment when the migrated scope includes matching screens/states.",
                "When visual references are present, do not skip visual alignment because the text model cannot read PNGs.",
                f"Generate KMP screenshots and run the project-local kmp-ui-visual-aligner-node workflow/scripts to produce PNG/JSON evidence under `{canonical}/nodes/ui-visual-aligner/`.",
                "If screenshot capture or scoring cannot run, mark visual_alignment_status as BLOCKED with the exact missing prerequisite; do not claim COMPLETE with no PNG evidence.",
                *visual_references,
                "",
            ])
        return prompt + "\n" + "\n".join(guard)

    def _benchmark_visual_alignment_instruction_lines(self, task: TaskExecution, artifact_root: Optional[str] = None) -> List[str]:
        platform_config = get_platform_config()
        multimodal_model = (
            (platform_config.get("ui_visual_alignment") or {}).get("multimodal_model") or {}
        )
        skill_root = Path(task.target_project_path).expanduser() / ".opencode" / "skills" / "kmp-ui-visual-aligner-node"
        script_path = skill_root / "scripts" / "semantic_visual_inspect.py"
        artifact_root = artifact_root or str(self._task_kmp_artifact_root(task))
        return [
            "BENCHMARK UI VISUAL ALIGNER CONFIG:",
            "-" * 40,
            f"- Android source project path: {Path(task.android_project_path).expanduser().resolve()}",
            f"- Skill path: {skill_root}",
            f"- Semantic inspector script: {script_path}",
            f"- Runtime config file: {get_config_paths().get('runtime')}",
            f"- Multimodal enabled: {bool(multimodal_model.get('enabled', True))}",
            f"- Multimodal provider: {multimodal_model.get('provider') or ''}",
            f"- Multimodal model: {multimodal_model.get('name') or ''}",
            f"- Multimodal base URL: {multimodal_model.get('base_url') or ''}",
            "- API key is stored in the runtime config file; do not print it in logs or reports.",
            f"- Before visual repair, inspect the Android source project and write `{artifact_root}/nodes/ui-visual-aligner/android-ui-source-contract.json` with source-backed layout/resource/state evidence.",
            f"- Before screenshot-only issue selection, read `{artifact_root}/nodes/phase1/ui_tree.json`, `{artifact_root}/nodes/phase1/resource_parity_matrix.json`, and `{artifact_root}/nodes/phase2/resource_fill_status.json` when present.",
            "- Use Android XML/layout includes, drawable/style/color/dimens resources, Activity/Fragment setup, adapters, and initial state/data paths to decide what to fix; do not rely on screenshot-only guessing when source evidence exists.",
            "- Expected semantic inspector command shape:",
            f"  <python> {script_path} \\",
            f"    --runtime-config {get_config_paths().get('runtime')} \\",
            "    --reference <android-reference.png> \\",
            "    --candidate <kmp-generated.png> \\",
            "    --score <artifact-dir>/score-report/<visual_id>/score.json \\",
            "    --out <artifact-dir>/visual-issues.json \\",
            "    --visual-id <visual_id>",
            "",
        ]

    def _benchmark_visual_reference_lines(self, task: TaskExecution) -> List[str]:
        try:
            suite_path, _benchmark_id, _suite, benchmark = BenchmarkScoreService()._benchmark_context(task.custom_prompt)
        except Exception:
            return []

        suite_root = suite_path.parent
        lines: List[str] = []
        for item in benchmark.get("visual_references") or []:
            if not isinstance(item, dict):
                continue
            raw_path = str(item.get("path") or "").strip()
            if not raw_path:
                continue
            path = Path(raw_path).expanduser()
            if not path.is_absolute():
                path = suite_root / path
            parts = [
                f"visual_id={item.get('visual_id') or 'unnamed'}",
                f"screen={item.get('screen') or 'unknown'}",
                f"state={item.get('state') or 'unknown'}",
                f"path={path.resolve()}",
            ]
            viewport = item.get("viewport") or {}
            if isinstance(viewport, dict):
                width = viewport.get("width_px")
                height = viewport.get("height_px")
                density = viewport.get("density")
                if width and height:
                    parts.append(f"viewport={width}x{height}")
                if density:
                    parts.append(f"density={density}")
            lines.append("- " + "; ".join(parts))
        return lines

    @staticmethod
    def _validate_bilingual_test_intents(zh_path: Path, en_path: Path) -> tuple[bool, str]:
        if not zh_path.is_file():
            return False, f"Missing required artifact: {zh_path.name}"
        if not en_path.is_file():
            return False, f"Missing required artifact: {en_path.name} (must be generated by testcase-gen)"
        try:
            zh_data = json.loads(zh_path.read_text(encoding="utf-8"))
            en_data = json.loads(en_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return False, f"Invalid bilingual test intent JSON: {exc}"

        group_names = (
            "independent_intents", "setup_intents",
            "dependent_intents", "blocked_intents",
        )

        def grouped_ids(data: dict) -> dict[str, list[str]]:
            result: dict[str, list[str]] = {}
            for group in group_names:
                intents = data.get(group) or []
                result[group] = [str(item.get("id") or "") for item in intents if isinstance(item, dict)]
            return result

        if not isinstance(zh_data, dict) or not isinstance(en_data, dict):
            return False, "Bilingual test intent artifacts must contain JSON objects"
        if grouped_ids(zh_data) != grouped_ids(en_data):
            return False, "Chinese/English test intent IDs/grouping do not match"
        return True, ""

    async def _translate_node_artifacts(self, task_id: str, task: TaskExecution, node) -> bool:
        """Translate node artifacts to English. Returns True if successful."""
        output_path = task.assets_output_path or ""
        if not output_path:
            return True

        suite_root = str(Path(__file__).resolve().parent.parent.parent.parent)
        skills_dir = os.path.join(suite_root, "Skills", "android-analysis")
        # KMP testcase-gen has one canonical task-private location shared by
        # its artifact gate and device execution service.
        node_output_dir = (
            str(self._task_kmp_artifact_root(task) / "testcase-gen")
            if node.skill == "testcase-gen" and "kmp" in (task.scenario_id or "")
            else os.path.join(output_path, "testcase-gen")
            if node.skill == "testcase-gen"
            else os.path.join(output_path, node.id)
        )
        node_id = node.id

        def _log(line_text):
            self._stdout_buffers.get(task_id, {}).get(node_id, []).append(line_text)
            node.stdout_lines.append(line_text)
            self.task_supervisor.submit(
                task_id,
                lambda: self._broadcast_ws(
                    task_id,
                    {
                        "type": "stdout_line",
                        "task_id": task_id,
                        "node_id": node_id,
                        "line": line_text,
                    },
                ),
                node_id=node_id,
                name="broadcast-translation",
                owner="websocket",
            )

        async def _run_script(script_path, input_file, out_dir, label):
            if not os.path.isfile(script_path):
                _log(f"[Translation] Script not found: {script_path}")
                return False
            # Remove placeholder if exists
            en_file = os.path.join(out_dir, os.path.basename(input_file).replace(".json", "_en.json"))
            if os.path.isfile(en_file):
                os.remove(en_file)
            _log(f"[Translation] Translating {os.path.basename(input_file)} -> {os.path.basename(en_file)} ...")
            env = {**os.environ, "SUITE_ROOT": suite_root}
            process_group_args = (
                {
                    "creationflags": getattr(
                        subprocess,
                        "CREATE_NEW_PROCESS_GROUP",
                        0,
                    )
                }
                if sys.platform == "win32"
                else {"start_new_session": True}
            )
            proc = await self._spawn_managed_subprocess(
                task_id,
                f"translation-{label}",
                "command",
                sys.executable, script_path, input_file, out_dir,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, env=env,
                node_id=node_id,
                **process_group_args,
            )
            # Register the translation subprocess so the process list UI
            # stays consistent with the node's in_progress (yellow) state
            # during this post-translation phase.
            proc_key = f"{task_id}:{proc.pid}"
            proc_info = ProcessInfo(
                pid=proc.pid, task_id=task_id,
                agent_type=f"translation-{label}", status="running",
            )
            self._running_processes[proc_key] = proc_info
            await self._broadcast_process_update(task_id, proc_info)
            try:
                while True:
                    try:
                        line_bytes = await asyncio.wait_for(proc.stdout.readline(), timeout=120)
                    except asyncio.TimeoutError:
                        _log(f"[Translation] Still running, no output for 120s...")
                        continue
                    if not line_bytes:
                        break
                    line_text = line_bytes.decode("utf-8", errors="replace").rstrip()
                    if line_text:
                        _log(f"  {line_text}")
                await proc.wait()
            except asyncio.CancelledError:
                if proc.returncode is None:
                    await self.task_supervisor.terminate_process(
                        task_id,
                        proc.pid,
                    )
                    await proc.wait()
                raise
            finally:
                proc_info.status = "terminated"
                await self._broadcast_process_update(task_id, proc_info)
                self._running_processes.pop(proc_key, None)
                self.task_supervisor.unregister_process(task_id, proc.pid)
            if os.path.isfile(en_file):
                _log(f"[Translation] OK {os.path.basename(en_file)} generated")
                return True
            else:
                _log(f"[Translation] FAIL {os.path.basename(en_file)} not generated")
                return False

        if node.skill == "feature-checklist-gen":
            ft_json = os.path.join(node_output_dir, "feature_tree.json")
            if not os.path.isfile(ft_json):
                return True  # Nothing to translate
            script = os.path.join(skills_dir, "feature-checklist-gen", "scripts", "translate_tree.py")
            return await _run_script(script, ft_json, node_output_dir, "feature_tree")

        elif node.skill == "testcase-gen":
            # testcase-gen now produces both languages with the same coding
            # agent. Do not invoke the unrelated UI multimodal model here.
            ti_json = os.path.join(node_output_dir, "test_intents.json")
            if not os.path.isfile(ti_json):
                return True  # Nothing to translate
            en_json = os.path.join(node_output_dir, "test_intents_en.json")
            ok, error = self._validate_bilingual_test_intents(Path(ti_json), Path(en_json))
            if ok:
                _log("[Artifacts] OK bilingual test intents generated by testcase-gen")
                return True
            _log(f"[Artifacts] FAIL {error}")
            return False

        return True  # No translation needed for this node

    async def _enforce_benchmark_artifact_gate(self, task_id: str, task: TaskExecution, nodes_to_execute: List[PipelineNode]):
        if task.scenario_id != "full-migration-android-to-kmp-benchmark":
            return
        if not any(n.skill in {"android-project-analyst-team", "android-to-kmp-migrator-team", "kmp-test-validator-team"} for n in nodes_to_execute):
            return

        target_root = Path(task.target_project_path).expanduser()
        artifact_root = self._task_kmp_artifact_root(task)
        required_groups = {
            "migration_contract": [artifact_root / "migration_contract.json"],
            "implementation_ledger": [artifact_root / "implementation_ledger.json"],
            "validation_result": [artifact_root / "validation_result.json"],
        }
        missing = [
            name for name, candidates in required_groups.items()
            if not any(path.is_file() for path in candidates)
        ]
        if not missing:
            return

        stale_hint = ""
        run_dir = target_root.parents[1] if len(target_root.parents) > 1 else None
        if run_dir:
            pending_root = run_dir.parent / "_pending" / "target" / ".a2c" / "kmp-migration"
            if pending_root.exists():
                stale_hint = f"; stale artifacts found at {pending_root}"

        message = (
            "Benchmark artifact gate warning: missing canonical .a2c/kmp-migration artifacts "
            f"under {artifact_root}: {', '.join(missing)}{stale_hint}"
        )
        await self.write_node_stdout(task_id, nodes_to_execute[-1].id, f"[artifact-gate] {message}")

    async def _enforce_harmony_hap_packaging_gate(self, task_id: str, task: TaskExecution) -> bool:
        target_root = Path(task.target_project_path).expanduser()
        if (
            not task.scenario_id
            or "kmp" not in task.scenario_id
            or self._find_validate_node(task.pipeline.nodes) is None
            or not (target_root / "harmonyApp").is_dir()
        ):
            return True

        validate_node = self._find_validate_node(task.pipeline.nodes)
        failure = None
        if validate_node:
            if validate_node.started_at is None:
                validate_node.started_at = datetime.now()
            await self.write_node_stdout(
                task_id,
                validate_node.id,
                "[hap-gate] Republishing current KMP binaries and generating a fresh HarmonyOS HAP",
            )
            generated, generation_detail = await self._generate_harmony_hap_package(task_id, task, validate_node)
            if generated and not self._harmony_hap_packaging_gate_failure(task):
                await self.write_node_stdout(task_id, validate_node.id, f"[hap-gate] Generated current HAP: {generation_detail}")
            else:
                freshness_failure = self._harmony_hap_packaging_gate_failure(task)
                failure = (
                    "HarmonyOS HAP packaging gate failed: platform-controlled republish/package "
                    f"did not produce a current HAP. {freshness_failure or ''} {generation_detail}"
                ).strip()

        if not failure and validate_node:
            await self.write_node_stdout(task_id, validate_node.id, "[hap-gate] Installing current HAP on connected device")
            installed, install_detail = await self._install_current_harmony_hap(task_id, task, validate_node)
            if installed:
                await self.write_node_stdout(task_id, validate_node.id, f"[hap-gate] Installed current HAP: {install_detail}")
                return True
            failure = f"HarmonyOS HAP installation gate failed: {install_detail}"

        if validate_node:
            await self.write_node_stdout(task_id, validate_node.id, f"[hap-gate] {failure}")
            await self._complete_node(task_id, task, validate_node, NodeStatus.FAILED, failure)

        task.status = TaskStatus.FAILED
        task.ended_at = datetime.now()
        await self._persist_task_async(task)
        await self._broadcast_ws(task_id, {"type": "task_failed", "task_id": task_id, "error": failure})
        await self._broadcast_ws(task_id, {
            "type": "task_completed",
            "task_id": task_id,
            "status": task.status.value,
        })
        return False

    async def _install_current_harmony_hap(
        self,
        task_id: str,
        task: TaskExecution,
        validate_node: Optional[PipelineNode],
    ) -> tuple[bool, str]:
        target_root = Path(task.target_project_path).expanduser()
        task_started_at = task.started_at.timestamp() if task.started_at else task.created_at.timestamp()
        current_haps = self._current_harmony_haps(target_root, task_started_at)
        if not current_haps:
            return False, "no current HAP is available for installation"
        hap_path = max(current_haps, key=lambda path: path.stat().st_mtime)

        resolution = resolve_hdc()
        if resolution.path is None:
            return False, resolution.detail

        output_root = Path(task.assets_output_path).expanduser() if task.assets_output_path else target_root / "test_pipeline_outputs" / task_id
        log_path = output_root / "hap_packaging" / "hap-packaging.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        relative_hap = hap_path.relative_to(target_root).as_posix()
        device_sn = ""
        try:
            targets = await asyncio.to_thread(list_targets, resolution.path)
            device_sn = select_device(targets)
            device_udid = await asyncio.to_thread(get_device_udid, resolution.path, device_sn)
            evidence_dir = log_path.parent / "signature-evidence"
            profile_path = evidence_dir / f"{hap_path.stem}.profile.p7b"
            deveco_path = Path(os.environ.get("DEVECO_PATH") or "/Applications/DevEco-Studio.app")
            deveco_home = Path(os.environ.get("DEVECO_HOME") or str(deveco_path / "Contents"))
            signing_service = HarmonySigningService(deveco_home)
            if not profile_path.is_file():
                verification = await asyncio.to_thread(
                    signing_service.verify_signed_hap,
                    hap_path,
                    evidence_dir,
                )
                if not verification.ok:
                    with log_path.open("a", encoding="utf-8") as log:
                        log.write(f"\n[Harmony device authorization failed] {verification.detail}\n")
                    return False, verification.detail
            authorization = await asyncio.to_thread(
                signing_service.authorize_device,
                profile_path,
                device_udid,
            )
            if not authorization.ok:
                with log_path.open("a", encoding="utf-8") as log:
                    log.write(f"\n[Harmony device authorization failed] {authorization.detail}\n")
                return False, authorization.detail
            result = await asyncio.to_thread(install_hap, resolution.path, device_sn, hap_path)
        except HdcError as exc:
            with log_path.open("a", encoding="utf-8") as log:
                log.write(
                    f"\n[HDC install failed] source={resolution.source} "
                    f"device={device_sn or 'unavailable'} hap={relative_hap}\n{exc}\n"
                )
            return False, str(exc)

        with log_path.open("a", encoding="utf-8") as log:
            log.write(f"\n[HDC install] source={resolution.source} device={device_sn} hap={relative_hap}\n")
            if result.stdout:
                log.write(result.stdout + "\n")
            if result.stderr:
                log.write(result.stderr + "\n")
        return True, f"{relative_hap} -> {device_sn} (HDC source: {resolution.source})"

    async def _generate_harmony_hap_package(
        self,
        task_id: str,
        task: TaskExecution,
        validate_node: Optional[PipelineNode],
    ) -> tuple[bool, str]:
        target_root = Path(task.target_project_path).expanduser()
        harmony_root = target_root / "harmonyApp"
        if not harmony_root.is_dir():
            return False, f"harmonyApp directory not found: {harmony_root}"

        output_root = Path(task.assets_output_path).expanduser() if task.assets_output_path else target_root / "test_pipeline_outputs" / task_id
        log_dir = output_root / "hap_packaging"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / "hap-packaging.log"
        log_path.write_text("", encoding="utf-8")

        deveco_path = Path(os.environ.get("DEVECO_PATH") or "/Applications/DevEco-Studio.app")
        deveco_home = Path(os.environ.get("DEVECO_HOME") or str(deveco_path / "Contents"))
        hvigorw = deveco_home / "tools" / "hvigor" / "bin" / "hvigorw.js"
        bundled_node = deveco_home / "tools" / "node" / "bin" / "node"
        bundled_ohpm = deveco_home / "tools" / "ohpm" / "bin" / "ohpm"

        gradlew = target_root / "gradlew"
        if not gradlew.is_file():
            return False, f"missing Gradle wrapper: {gradlew}"
        if not hvigorw.is_file():
            return False, f"missing hvigorw.js: {hvigorw}"

        runtime_config = get_platform_config()
        harmony_signing_config = runtime_config.get("harmony_signing") if isinstance(runtime_config, dict) else None
        configured_signing_source = (
            harmony_signing_config.get("debug_source")
            if isinstance(harmony_signing_config, dict)
            else ""
        )
        signing_source_value = os.environ.get("HARMONY_DEBUG_SIGNING_SOURCE") or configured_signing_source
        signing_source = Path(signing_source_value).expanduser() if signing_source_value else None
        signing_service = HarmonySigningService(deveco_home, signing_source=signing_source)
        signing_result = await asyncio.to_thread(signing_service.prepare_debug_signing, harmony_root)
        with log_path.open("a", encoding="utf-8") as log:
            log.write(f"[Harmony debug signing] source={signing_result.source} detail={signing_result.detail}\n")
        if not signing_result.ok:
            return False, f"HarmonyOS debug signing preparation failed: {signing_result.detail}. Log: {log_path}"

        env = os.environ.copy()
        env["DEVECO_HOME"] = str(deveco_home)
        env["DEVECO_SDK_HOME"] = str(deveco_home / "sdk")
        extra_path = [
            str(deveco_home / "jbr" / "Contents" / "Home" / "bin"),
            str(deveco_home / "tools" / "node" / "bin"),
            str(deveco_home / "tools" / "ohpm" / "bin"),
            str(deveco_home / "tools" / "hvigor" / "bin"),
        ]
        env["PATH"] = os.pathsep.join(extra_path + [env.get("PATH", "")])

        node_cmd = str(bundled_node) if bundled_node.is_file() else "node"
        ohpm_cmd = str(bundled_ohpm) if bundled_ohpm.is_file() else "ohpm"
        commands = [
            (
                "Gradle publishDebugBinariesToHarmonyApp",
                [str(gradlew), ":composeApp:publishDebugBinariesToHarmonyApp"],
                target_root,
            ),
            (
                "ohpm install --all",
                [ohpm_cmd, "install", "--all"],
                harmony_root,
            ),
            (
                "hvigor clean",
                [
                    node_cmd,
                    str(hvigorw),
                    "clean",
                    "--analyze=normal",
                    "--parallel",
                    "--incremental",
                    "--daemon",
                ],
                harmony_root,
            ),
            (
                "hvigor sync",
                [
                    node_cmd,
                    str(hvigorw),
                    "--sync",
                    "-p",
                    "product=default",
                    "-p",
                    "buildMode=debug",
                    "--analyze=normal",
                    "--parallel",
                    "--incremental",
                    "--daemon",
                ],
                harmony_root,
            ),
            (
                "hvigor assembleHap",
                [
                    node_cmd,
                    str(hvigorw),
                    "--mode",
                    "module",
                    "-p",
                    "module=entry@default",
                    "-p",
                    "product=default",
                    "-p",
                    "buildMode=debug",
                    "-p",
                    "requiredDeviceType=phone",
                    "assembleHap",
                    "--analyze=normal",
                    "--parallel",
                    "--incremental",
                    "--daemon",
                ],
                harmony_root,
            ),
        ]

        for label, command, cwd in commands:
            if validate_node:
                await self.write_node_stdout(task_id, validate_node.id, f"[hap-gate] Running {label}")
            return_code, output_tail = await self._run_hap_packaging_command(
                task_id,
                label,
                command,
                cwd,
                env,
                log_path,
            )
            if return_code != 0:
                return False, f"{label} failed with exit code {return_code}. Log: {log_path}. Tail: {output_tail}"
            if label == "Gradle publishDebugBinariesToHarmonyApp":
                resource_failure = self._harmony_compose_resource_gate_failure(target_root)
                if resource_failure:
                    with log_path.open("a", encoding="utf-8") as log:
                        log.write(f"\n[Compose resource gate failed]\n{resource_failure}\n")
                    return False, f"{resource_failure} Log: {log_path}"

        task_started_at = task.started_at.timestamp() if task.started_at else task.created_at.timestamp()
        current_haps = self._current_harmony_haps(target_root, task_started_at)
        if not current_haps:
            return False, f"commands completed but no current signed .hap found. Log: {log_path}"
        signature_evidence_dir = log_dir / "signature-evidence"
        for hap_path in current_haps:
            verification = await asyncio.to_thread(
                signing_service.verify_signed_hap,
                hap_path,
                signature_evidence_dir,
            )
            with log_path.open("a", encoding="utf-8") as log:
                log.write(f"[Harmony HAP signature] source={verification.source} detail={verification.detail}\n")
            if not verification.ok:
                return False, f"HarmonyOS HAP signature gate failed: {verification.detail}. Log: {log_path}"
        return True, ", ".join(path.relative_to(target_root).as_posix() for path in current_haps)

    async def _run_hap_packaging_command(
        self,
        task_id: str,
        label: str,
        command: List[str],
        cwd: Path,
        env: Dict[str, str],
        log_path: Path,
        timeout_seconds: int = 900,
    ) -> tuple[int, str]:
        with log_path.open("a", encoding="utf-8") as log_file:
            log_file.write(f"\n$ {' '.join(command)}\n")
        if self._command_runner is not None:
            stdout_lines: list[str] = []
            stderr_lines: list[str] = []
            shell_command = (
                subprocess.list2cmdline(command)
                if sys.platform == "win32"
                else shlex.join(command)
            )
            result = await self._command_runner.execute(
                shell_command,
                task_id=task_id,
                node_id=f"hap-packaging-{label}",
                cwd=str(cwd),
                timeout=timeout_seconds,
                env=env,
                on_stdout=stdout_lines.append,
                on_stderr=stderr_lines.append,
            )
            output = "\n".join([*stdout_lines, *stderr_lines])
            if output:
                output += "\n"
            with log_path.open("a", encoding="utf-8") as log_file:
                log_file.write(output)
            output_tail = "\n".join(output.splitlines()[-20:])
            if result.status.value == "timed_out":
                return 124, f"{label} timed out after {timeout_seconds}s"
            return (
                result.exit_code if result.exit_code is not None else 1,
                output_tail,
            )

        process = None
        stdout = b""
        try:
            process_group_args = (
                {
                    "creationflags": getattr(
                        subprocess,
                        "CREATE_NEW_PROCESS_GROUP",
                        0,
                    )
                }
                if sys.platform == "win32"
                else {"start_new_session": True}
            )
            process = await self._spawn_managed_subprocess(
                task_id,
                f"hap-packaging-{label}",
                "command",
                *command,
                cwd=str(cwd),
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                **process_group_args,
            )
            stdout, _ = await asyncio.wait_for(process.communicate(), timeout=timeout_seconds)
        except asyncio.TimeoutError:
            if process is not None and process.returncode is None:
                await self.task_supervisor.terminate_process(
                    task_id,
                    process.pid,
                    timeout=1.0,
                )
                await process.wait()
            return 124, f"{label} timed out after {timeout_seconds}s"
        except asyncio.CancelledError:
            if process is not None and process.returncode is None:
                await self.task_supervisor.terminate_process(
                    task_id,
                    process.pid,
                    timeout=1.0,
                )
                await process.wait()
            raise
        except FileNotFoundError as e:
            return 127, str(e)
        finally:
            if process is not None:
                self.task_supervisor.unregister_process(task_id, process.pid)

        output = stdout.decode("utf-8", errors="replace") if stdout else ""
        with log_path.open("a", encoding="utf-8") as log_file:
            log_file.write(output)
        output_tail = "\n".join(output.splitlines()[-20:])
        if "BUILD FAILED" in output:
            return process.returncode or 1, output_tail
        return process.returncode or 0, output_tail

    async def cancel_task(self, task_id: str):
        task = self._tasks.get(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")

        # Kill all running OS processes for this task FIRST
        await self._kill_all_processes(task_id)

        task.status = TaskStatus.CANCELLED
        task.ended_at = datetime.now()
        await self.task_supervisor.cancel(task_id)
        await self._persist_task_async(task)
        # Mark any in_progress nodes as cancelled too
        for node in task.pipeline.nodes:
            if node.is_loop and node.sub_nodes:
                for sn in node.sub_nodes:
                    if sn.status in (NodeStatus.PENDING, NodeStatus.IN_PROGRESS):
                        sn.status = NodeStatus.FAILED
                        sn.ended_at = datetime.now()
                if node.status in (NodeStatus.PENDING, NodeStatus.IN_PROGRESS):
                    node.status = NodeStatus.FAILED
                    node.ended_at = datetime.now()
            else:
                if node.status in (NodeStatus.PENDING, NodeStatus.IN_PROGRESS):
                    node.status = NodeStatus.FAILED
                    node.ended_at = datetime.now()
        self._persist_task(task)
        # Clean up uploaded fidelity files on cancel too
        self._cleanup_uploaded_files(task)
        await self._broadcast_ws(task_id, {"type": "task_cancelled", "task_id": task_id})

    # ------------------------------------------------------------------ #
    # Process management
    # ------------------------------------------------------------------ #

    def get_processes(self, task_id: str) -> List[ProcessInfo]:
        """Get all tracked processes for a task."""
        result = []
        for key, proc_info in self._running_processes.items():
            if key.startswith(f"{task_id}:"):
                result.append(proc_info)
        return result

    async def kill_process(self, task_id: str, pid: int) -> Optional[ProcessInfo]:
        """Kill a specific process by PID, validating it belongs to this task."""
        key = f"{task_id}:{pid}"
        proc_info = self._running_processes.get(key)
        if not proc_info:
            # Search all keys for this task+pid
            for k, p in self._running_processes.items():
                if k.startswith(f"{task_id}:") and p.pid == pid:
                    key = k
                    proc_info = p
                    break
        if not proc_info or proc_info.status != "running":
            return None

        terminated = await self.task_supervisor.terminate_process(
            task_id,
            proc_info.pid,
        )
        if not terminated:
            await self._kill_process(proc_info)
        proc_info.status = "killed"
        await self._broadcast_process_update(task_id, proc_info)
        del self._running_processes[key]
        self.task_supervisor.unregister_process(task_id, proc_info.pid, "killed")
        return proc_info

    async def _kill_process(self, proc_info: ProcessInfo) -> None:
        """Kill a process and its entire child tree."""
        try:
            if sys.platform == "win32":
                # Windows: taskkill /F /T /PID kills process + all children
                # Windows taskkill — short-lived, awaited in this function, not registered with Supervisor.
                killer = await asyncio.create_subprocess_exec(
                    "taskkill", "/F", "/T", "/PID", str(proc_info.pid),
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                await killer.wait()
            else:
                # Unix: SIGTERM to process group, then SIGKILL
                try:
                    target_pgid = os.getpgid(proc_info.pid)
                    backend_pgid = os.getpgrp()
                    if target_pgid == backend_pgid:
                        # Older task processes may have been launched in the
                        # backend server's process group. Never kill that group,
                        # because it terminates the Suite service itself.
                        os.kill(proc_info.pid, signal.SIGTERM)
                        await asyncio.sleep(1)
                        try:
                            os.kill(proc_info.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    else:
                        os.killpg(target_pgid, signal.SIGTERM)
                        await asyncio.sleep(1)
                        os.killpg(target_pgid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError, OSError):
                    pass
        except Exception:
            pass

    async def _kill_all_processes(self, task_id: str) -> None:
        """Kill all running processes for a task."""
        await self.task_supervisor.cancel_processes(task_id)
        keys_to_remove = []
        for key, proc_info in self._running_processes.items():
            if key.startswith(f"{task_id}:") and proc_info.status == "running":
                proc_info.status = "killed"
                await self._broadcast_process_update(task_id, proc_info)
                keys_to_remove.append(key)
        for key in keys_to_remove:
            proc_info = self._running_processes[key]
            self.task_supervisor.unregister_process(
                task_id,
                proc_info.pid,
                "killed",
            )
            del self._running_processes[key]

    async def _cleanup_processes(self, task_id: str, status: str) -> None:
        """Mark all running processes as terminated/killed and clean up."""
        keys_to_remove = []
        for key, proc_info in self._running_processes.items():
            if key.startswith(f"{task_id}:") and proc_info.status == "running":
                proc_info.status = status
                await self._broadcast_process_update(task_id, proc_info)
                keys_to_remove.append(key)
        for key in keys_to_remove:
            proc_info = self._running_processes[key]
            self.task_supervisor.unregister_process(task_id, proc_info.pid, status)
            del self._running_processes[key]

    async def _broadcast_process_update(self, task_id: str, proc_info: ProcessInfo):
        """Broadcast process status update via WebSocket."""
        await self._broadcast_ws(task_id, {
            "type": "process_update",
            "task_id": task_id,
            "pid": proc_info.pid,
            "agent_type": proc_info.agent_type,
            "status": proc_info.status,
            "started_at": proc_info.started_at.isoformat(),
        })

    def get_task(self, task_id: str) -> Optional[TaskExecution]:
        try:
            validate_path_segment(task_id)
        except UnsafeAssetNameError:
            return None
        task = self._tasks.get(task_id)
        if task:
            return task
        # Canonical task directory exists = authority placeholder. Even if
        # task.json is missing or corrupt, we do NOT fall back to legacy.
        task_dir = self._task_dir(task_id)
        if task_dir.exists():
            task = self._load_task_json(self._task_json_path(task_id), task_id)
            if task:
                self._tasks[task_id] = task
            return task
        # Only check legacy when the canonical task directory does not exist.
        legacy_path = self._legacy_task_json_path(task_id)
        if legacy_path.exists():
            task = self._load_task_json(legacy_path, task_id)
            if task:
                self._tasks[task_id] = task
            return task
        return None

    def list_tasks(self) -> List[TaskSummary]:
        result = []
        for t in self._tasks.values():
            total = len(t.pipeline.nodes)
            completed = sum(1 for n in t.pipeline.nodes if n.status == NodeStatus.COMPLETED)
            dur = None
            if t.started_at and t.ended_at:
                dur = (t.ended_at - t.started_at).total_seconds()
            result.append(TaskSummary(
                id=t.id, scenario_id=t.scenario_id, scenario_name=t.scenario_name, status=t.status,
                created_at=t.created_at, duration_seconds=dur,
                completed_nodes=completed, total_nodes=total,
            ))
        return sorted(result, key=lambda x: x.created_at, reverse=True)

    def delete_task(self, task_id: str) -> None:
        task = self._tasks.get(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")
        if task.status == TaskStatus.RUNNING:
            raise ValueError(f"Task {task_id} is running; cancel it before deletion")
        # Clean up stale async task entries left by crashes/restarts
        self.task_supervisor.cleanup_task(task_id)

        # Clean up uploaded fidelity files referenced in custom_prompt
        # (do this early so it still runs even if output_path validation fails)
        self._cleanup_uploaded_files(task)

        def _on_rmtree_error(func, path, exc_info):  # py3.12: (func, path, exc_info); py3.13: (func, path, exc)
            # Windows: git object files (and some others) are read-only; clear and retry.
            try:
                os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
                func(path)
            except Exception:
                pass

        output_path = Path(task.assets_output_path).expanduser().resolve() if task.assets_output_path else None
        task_dir = self._task_dir(task_id)
        if output_path and output_path.exists():
            # New canonical layout: assets live inside data/tasks/<id>/;
            # the whole task_dir is removed below, so skip separate deletion.
            is_inside_task_dir = (
                output_path == task_dir.resolve()
                or task_dir.resolve() in output_path.parents
            )
            is_managed_output = (
                output_path.name == task_id
                and output_path.parent.name in {"test_pipeline_outputs", "opencode_test_pipeline", "test_execution_runs"}
            )
            is_fidelity_workspace = (
                output_path.name == task_id
                or (output_path.name == "output" and output_path.parent.name == task_id)
            )
            if is_inside_task_dir:
                pass  # cleaned by task_dir removal
            elif is_managed_output or is_fidelity_workspace:
                if is_fidelity_workspace and output_path.name == "output":
                    shutil.rmtree(output_path.parent, onexc=_on_rmtree_error)
                else:
                    shutil.rmtree(output_path, onexc=_on_rmtree_error)
            else:
                raise ValueError(f"Refusing to delete unmanaged task output path: {output_path}")

        # Remove the canonical task directory (new layout) and any legacy
        # flat JSON, so deletion works whether the task was created before
        # or after step 5.
        if task_dir.exists():
            shutil.rmtree(task_dir, onexc=_on_rmtree_error)
        legacy_json = self._legacy_task_json_path(task_id)
        legacy_json.unlink(missing_ok=True)
        self._tasks.pop(task_id, None)
        self._stdout_buffers.pop(task_id, None)
        self._sse_queues.pop(task_id, None)
        self._ws_subscribers.pop(task_id, None)
        self._migrate_validate_round_contexts.pop(task_id, None)
        self._migrate_validate_resume_round_offsets.pop(task_id, None)
        with self._task_write_locks_guard:
            self._task_write_locks.pop(task_id, None)

    def _cleanup_uploaded_files(self, task: TaskExecution) -> None:
        """Delete uploaded files (from data/uploads/) referenced in the task prompt."""
        upload_dir = (Path(__file__).resolve().parent.parent / "data" / "uploads").resolve()
        prompt = task.custom_prompt or ""
        file_keys = (
            "FIGMA_SCREENSHOT", "FIGMA_LAYOUT_TREE",
            "HARMONY_SCREENSHOT", "HARMONY_INSPECTOR_TREE",
        )
        for line in prompt.splitlines():
            line = line.strip()
            if ":" not in line:
                continue
            key, _, value = line.partition(":")
            if key.strip() not in file_keys:
                continue
            file_path = value.strip()
            if not file_path:
                continue
            try:
                resolved = Path(file_path).expanduser().resolve()
            except Exception:
                continue
            # Only delete files inside the uploads directory
            try:
                resolved.relative_to(upload_dir)
            except ValueError:
                continue
            if resolved.is_file():
                try:
                    resolved.unlink()
                    logger.info("Cleaned up uploaded file: %s", resolved)
                except Exception:
                    logger.warning("Failed to delete uploaded file: %s", resolved, exc_info=True)

    def get_stdout(self, task_id: str, node_id: str) -> List[str]:
        """Get stdout lines for a node.

        Tries in-memory buffer first (for running tasks).
        Falls back to persisted stdout_lines on the node (for completed/failed tasks
        loaded from disk after a backend restart).
        """
        # Try in-memory buffer first
        buffers = self._stdout_buffers.get(task_id, {})
        lines = buffers.get(node_id)
        if lines:
            return lines

        # Fall back to persisted node.stdout_lines
        task = self._tasks.get(task_id)
        if task:
            # Search flat nodes and sub_nodes
            for node in task.pipeline.nodes:
                if node.id == node_id:
                    if node.stdout_lines:
                        return node.stdout_lines
                    if node.error_message:
                        return [f"[ERROR] {node.error_message}"]
                    status = node.status.value if hasattr(node.status, "value") else str(node.status)
                    if status == "failed" and node_id in ("test-execution", "case-exec"):
                        return ["[ERROR] 用例执行节点没有执行日志，可能是历史任务未触发 AutoTestAgent；请重新执行测试。"]
                    if status == "failed":
                        return [f"[INFO] {node.name}未生成额外执行日志。"]
                    return []
                if node.sub_nodes:
                    for sn in node.sub_nodes:
                        if sn.id == node_id:
                            if sn.stdout_lines:
                                return sn.stdout_lines
                            if sn.error_message:
                                return [f"[ERROR] {sn.error_message}"]
                            status = sn.status.value if hasattr(sn.status, "value") else str(sn.status)
                            if status == "failed" and node_id in ("test-execution", "case-exec"):
                                return ["[ERROR] 用例执行节点没有执行日志，可能是历史任务未触发 AutoTestAgent；请重新执行测试。"]
                            if status == "failed":
                                return [f"[INFO] {sn.name}未生成额外执行日志。"]
                            return []

        return []

    def get_sse_queue(self, task_id: str, node_id: str) -> asyncio.Optional[Queue]:
        queues = self._sse_queues.get(task_id, {})
        return queues.get(node_id)

    def register_ws(self, task_id: str, ws):
        if task_id not in self._ws_subscribers:
            self._ws_subscribers[task_id] = []
        self._ws_subscribers[task_id].append(ws)

    def unregister_ws(self, task_id: str, ws):
        if task_id in self._ws_subscribers:
            self._ws_subscribers[task_id] = [w for w in self._ws_subscribers[task_id] if w != ws]

    async def _broadcast_ws(self, task_id: str, message: dict):
        if task_id in self._ws_subscribers:
            dead = []
            for ws in self._ws_subscribers[task_id]:
                try:
                    await ws.send_json(message)
                except Exception:
                    dead.append(ws)
            for ws in dead:
                self._ws_subscribers[task_id].remove(ws)

    # ── Task directory layout (step 5) ───────────────────────────────
    # New layout:  data/tasks/<task-id>/task.json
    #              data/tasks/<task-id>/{workspace,nodes,reports,tmp,task.log}
    # Legacy layout: data/<task-id>.json  (flat, single file)
    # _persist_task always writes the new layout. load_all_tasks and
    # get_task read both; a legacy task is transparently migrated on its
    # next persist. No SQLite, no Artifact abstraction — just one JSON
    # per task, atomically replaced, with a monotonic revision.

    TASKS_SUBDIR = "tasks"
    QUARANTINE_SUBDIR = "quarantine"
    TASK_SUBDIRS = ("workspace", "nodes", "reports", "tmp")

    def _tasks_root(self) -> Path:
        return self._data_dir / self.TASKS_SUBDIR

    def _quarantine_root(self) -> Path:
        return self._data_dir / self.QUARANTINE_SUBDIR

    def _task_dir(self, task_id: str) -> Path:
        validate_path_segment(task_id)
        return self._tasks_root() / task_id

    def _task_json_path(self, task_id: str) -> Path:
        return self._task_dir(task_id) / "task.json"

    def _legacy_task_json_path(self, task_id: str) -> Path:
        return self._data_dir / f"{task_id}.json"

    def _iter_all_nodes(self, task: TaskExecution):
        """Recursively yield every node in the pipeline tree to any depth."""
        def _walk(node):
            yield node
            for sub in node.sub_nodes:
                yield from _walk(sub)
        for node in task.pipeline.nodes:
            yield from _walk(node)

    def _validate_task_paths(self, task: TaskExecution) -> None:
        """Validate task.id and every node.id (recursive) before any mkdir
        or memory registration. A single bad segment aborts the whole task."""
        validate_path_segment(task.id)
        for node in self._iter_all_nodes(task):
            validate_path_segment(node.id)

    def _ensure_task_dir(self, task: TaskExecution) -> Path:
        """Create the canonical task directory with standard subdirs and
        per-node output/gate directories.

        All path segments (task.id, every node.id at any depth) are
        validated BEFORE any directory is created, so a single bad segment
        leaves the filesystem untouched.
        """
        validate_path_segment(task.id)
        for node in self._iter_all_nodes(task):
            validate_path_segment(node.id)
        task_dir = self._task_dir(task.id)
        task_dir.mkdir(parents=True, exist_ok=True)
        for sub in self.TASK_SUBDIRS:
            (task_dir / sub).mkdir(exist_ok=True)
        nodes_root = task_dir / "nodes"
        nodes_root.mkdir(exist_ok=True)
        for node in self._iter_all_nodes(task):
            node_dir = nodes_root / node.id
            node_dir.mkdir(exist_ok=True)
            (node_dir / "outputs").mkdir(exist_ok=True)
            (node_dir / "gates").mkdir(exist_ok=True)
        task_log = task_dir / "task.log"
        if not task_log.exists():
            task_log.touch()
        return task_dir

    def _task_write_lock(self, task_id: str) -> threading.Lock:
        with self._task_write_locks_guard:
            lock = self._task_write_locks.get(task_id)
            if lock is None:
                lock = threading.Lock()
                self._task_write_locks[task_id] = lock
            return lock

    def _quarantine_corrupt_file(self, path: Path, exc: Exception) -> None:
        """Move a corrupt task JSON to data/quarantine/ with diagnostics.

        The quarantine file name always includes the task_id (derived from
        the canonical directory name or the legacy file stem) so multiple
        corrupt task.json files in the same second remain distinguishable.
        Never overwrites an existing quarantine file: appends a counter.
        """
        quarantine = self._quarantine_root()
        quarantine.mkdir(parents=True, exist_ok=True)
        # Derive task_id: canonical layout uses the parent dir name;
        # legacy flat files use the file stem.
        if path.parent.name.startswith("task-"):
            task_id = path.parent.name
        else:
            task_id = path.stem
        stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
        dest = quarantine / f"{task_id}.{path.name}.{stamp}.bad"
        counter = 0
        while dest.exists():
            counter += 1
            dest = quarantine / f"{task_id}.{path.name}.{stamp}.{counter}.bad"
        try:
            shutil.move(str(path), str(dest))
            logger.error(
                "Quarantined corrupt task file for task %s (%s): %s; moved to %s",
                task_id, path.name, exc, dest.name,
            )
        except OSError as move_exc:
            logger.error(
                "Failed to quarantine corrupt task file for task %s (%s): "
                "orig error: %s; move error: %s",
                task_id, path.name, exc, move_exc,
            )

    def _load_task_json(self, path: Path, expected_id: str) -> Optional[TaskExecution]:
        """Unified loader: read, validate model, verify id, quarantine on any failure.

        Steps (any failure → quarantine + return None):
        1. Parse JSON.
        2. Validate revision is a non-negative int, schema_version a positive int.
        3. Construct TaskExecution(**data) — full model validation catches
           missing required fields (pipeline, android_project_path, etc.).
        4. Verify parsed.id == expected_id.
        """
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("task.json root must be a JSON object")
            revision = data.get("revision", 0)
            if not isinstance(revision, int) or revision < 0:
                raise ValueError(f"revision must be non-negative int, got {revision!r}")
            sv = data.get("schema_version", 1)
            if not isinstance(sv, int) or sv < 1:
                raise ValueError(f"schema_version must be positive int, got {sv!r}")
            task = TaskExecution(**data)
            if task.id != expected_id:
                raise ValueError(f"payload id {task.id!r} != expected {expected_id!r}")
            return task
        except Exception as exc:
            self._quarantine_corrupt_file(path, exc)
            return None

    def _read_disk_revision(self, task_id: str) -> Optional[int]:
        """Read the revision from canonical task.json via full model validation.

        Returns None only if the file does not exist. Raises
        CorruptCanonicalError for any validation failure — _persist_task
        must refuse to overwrite a corrupt/invalid canonical silently.
        """
        path = self._task_json_path(task_id)
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise CorruptCanonicalError(task_id)
            revision = data.get("revision", 0)
            if not isinstance(revision, int) or revision < 0:
                raise CorruptCanonicalError(task_id)
            sv = data.get("schema_version", 1)
            if not isinstance(sv, int) or sv < 1:
                raise CorruptCanonicalError(task_id)
            task = TaskExecution(**data)
            if task.id != task_id:
                raise CorruptCanonicalError(task_id)
            return task.revision
        except CorruptCanonicalError:
            raise
        except Exception as exc:
            raise CorruptCanonicalError(task_id) from exc

    async def _persist_task_async(self, task: TaskExecution):
        await asyncio.to_thread(self._persist_task, task)

    def _persist_task(self, task: TaskExecution):
        """Atomically persist task.json with strict CAS revision.

        revision is assigned to the live object ONLY after os.replace
        succeeds. A deep-copy snapshot carries new_revision through
        serialisation so any pre-write failure (_ensure_task_dir, dump,
        mkstemp, flush, fsync) leaves task.revision and the disk file
        untouched.
        """
        self._ensure_kmp_failure_migration_report(task)
        with self._task_write_lock(task.id):
            incoming_revision = task.revision or 0
            disk_revision = self._read_disk_revision(task.id)
            if disk_revision is not None and incoming_revision != disk_revision:
                raise StaleSnapshotError(task.id, incoming_revision, disk_revision)
            new_revision = (disk_revision if disk_revision is not None else incoming_revision) + 1
            # Build payload from a snapshot so the live object is untouched
            # until os.replace succeeds.
            snapshot = task.model_copy(deep=True)
            snapshot.revision = new_revision
            payload = snapshot.model_dump_json(indent=2)
            task_dir = self._ensure_task_dir(task)
            path = self._task_json_path(task.id)
            tmp_fd, tmp_path = tempfile.mkstemp(
                prefix=f".{task.id}.", suffix=".json.tmp", dir=str(task_dir)
            )
            try:
                with os.fdopen(tmp_fd, "w", encoding="utf-8") as f:
                    f.write(payload)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp_path, str(path))
            except BaseException:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
                raise
            task.revision = new_revision
            legacy_path = self._legacy_task_json_path(task.id)
            if legacy_path.exists():
                try:
                    legacy_path.unlink()
                except OSError:
                    logger.warning(
                        "Failed to remove legacy flat JSON %s after canonical persist",
                        legacy_path,
                    )

    def _ensure_kmp_failure_migration_report(self, task: TaskExecution) -> None:
        def walk(nodes: List[PipelineNode]):
            for node in nodes:
                yield node
                yield from walk(node.sub_nodes)

        all_nodes = list(walk(task.pipeline.nodes))
        is_kmp_migration = task.scenario_id in self.PRODUCT_KMP_SCENARIO_IDS or any(
            node.skill in {"android-to-kmp-migrator-team", "kmp-test-validator-team"}
            for node in all_nodes
        )
        if task.status != TaskStatus.FAILED or not is_kmp_migration:
            return

        failed_nodes = [node for node in all_nodes if node.status == NodeStatus.FAILED]
        reason = next(
            (str(node.error_message).strip() for node in reversed(failed_nodes) if node.error_message),
            "KMP migration task failed without a node-level error message",
        )
        try:
            MigrateValidateLoopService(task.report_language).write_failure_migration_report(
                task,
                self._task_kmp_artifact_root(task),
                reason,
            )
        except Exception:
            logger.exception("Failed to write KMP migration failure report for task %s", task.id)

    def _load_scenario_node_defaults(self) -> Dict[tuple[str, str], PipelineNode]:
        config_path = Path(__file__).resolve().parent.parent / "config" / "scenarios.yaml"
        with open(config_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        defaults: Dict[tuple[str, str], PipelineNode] = {}
        for scenario_data in data.get("scenarios", []):
            scenario_id = scenario_data.get("id")
            if not scenario_id:
                continue
            for node_data in scenario_data.get("pipeline", {}).get("nodes", []):
                try:
                    node = PipelineNode(**node_data)
                except Exception:
                    continue
                defaults[(scenario_id, node.id)] = node
                for sub_node in node.sub_nodes:
                    defaults[(scenario_id, sub_node.id)] = sub_node
        return defaults

    def _restore_node_execution_defaults(
        self,
        task: TaskExecution,
        defaults: Dict[tuple[str, str], PipelineNode],
    ) -> bool:
        if not task.scenario_id:
            return False

        dirty = False

        def restore(node: PipelineNode):
            nonlocal dirty
            default = defaults.get((task.scenario_id, node.id))
            if default:
                for field in ("skill", "subagent_type", "execution_mode"):
                    if getattr(node, field) != getattr(default, field):
                        setattr(node, field, getattr(default, field))
                        dirty = True
                if node.description != default.description:
                    node.description = default.description
                    dirty = True
            for sub_node in node.sub_nodes:
                restore(sub_node)

        for node in task.pipeline.nodes:
            restore(node)
        return dirty

    def load_all_tasks(self):
        scenario_node_defaults = self._load_scenario_node_defaults()
        loaded_ids: set[str] = set()
        # Collect canonical directory names first — a directory existing
        # (even without task.json or with corrupt content) blocks legacy
        # fallback for that same directory name. This is stable across
        # restarts because it's based on directory presence, not in-memory
        # sets or quarantine scans.
        canonical_dir_ids: set[str] = set()
        tasks_root = self._tasks_root()
        if tasks_root.exists():
            canonical_dir_ids = {
                d.name for d in tasks_root.iterdir() if d.is_dir()
            }
            for task_dir_name in sorted(canonical_dir_ids):
                task_dir = tasks_root / task_dir_name
                json_path = task_dir / "task.json"
                if not json_path.exists():
                    continue
                # Unified loader: validates model + id match + revision.
                # expected_id = directory name so mismatch is caught here.
                task = self._load_task_json(json_path, task_dir_name)
                if task is None:
                    continue
                self._apply_restart_recovery(task, scenario_node_defaults)
                self._tasks[task.id] = task
                loaded_ids.add(task.id)
        for path in sorted(self._data_dir.glob("task-*.json")):
            file_id = path.stem
            if file_id in loaded_ids or file_id in canonical_dir_ids:
                continue
            task = self._load_task_json(path, file_id)
            if task is None:
                continue
            self._apply_restart_recovery(task, scenario_node_defaults)
            self._tasks[task.id] = task
            loaded_ids.add(task.id)

    def _apply_restart_recovery(
        self,
        task: TaskExecution,
        scenario_node_defaults: Dict[tuple[str, str], PipelineNode],
    ) -> None:
        """Restore node defaults and mark running tasks as interrupted.

        REL-03: a task that was RUNNING when the server crashed is uniformly
        marked INTERRUPTED. We do NOT complete it by scenario name (the old
        "功能清单树生成" special-case) and do NOT fake pending/in_progress
        nodes as FAILED — they stay as-is so the caller can resume or inspect
        them. Faking terminal node states destroys evidence of where
        execution actually stopped.
        """
        dirty = False
        if self._restore_node_execution_defaults(task, scenario_node_defaults):
            dirty = True
        if task.status == TaskStatus.RUNNING:
            task.status = TaskStatus.INTERRUPTED
            task.ended_at = datetime.now()
            dirty = True
        if dirty:
            self._persist_task(task)
