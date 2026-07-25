"""Business-agnostic execution of static agent/command workflows."""
from __future__ import annotations

import asyncio
import glob
import inspect
import json
import shutil
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Mapping, Optional

from services.execution_types import NodeRunStatus
from services.workflow_compiler import REFERENCE_RE, WorkflowCompiler


class WorkflowNodeStatus(str, Enum):
    PENDING = "pending"
    READY = "ready"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    BLOCKED = "blocked"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class WorkflowExecutionResult:
    statuses: Mapping[str, WorkflowNodeStatus]
    errors: Mapping[str, str]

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
        on_status: Optional[StatusCallback] = None,
        on_stdout: Optional[LineCallback] = None,
        on_stderr: Optional[LineCallback] = None,
        on_event: Optional[EventCallback] = None,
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
        errors: Dict[str, str] = {}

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
            results = await asyncio.gather(
                *[
                    self._execute_node(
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
                    )
                    for node in ready
                ],
                return_exceptions=True,
            )
            for node, result in zip(ready, results):
                node_id = node["id"]
                if isinstance(result, asyncio.CancelledError):
                    statuses[node_id] = WorkflowNodeStatus.CANCELLED
                    errors[node_id] = "node execution cancelled"
                elif isinstance(result, BaseException):
                    statuses[node_id] = WorkflowNodeStatus.FAILED
                    errors[node_id] = f"{type(result).__name__}: {result}"
                else:
                    status, error = result
                    statuses[node_id] = status
                    if error:
                        errors[node_id] = error
                await _notify(
                    on_status,
                    node_id,
                    statuses[node_id],
                    errors.get(node_id),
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
        return WorkflowExecutionResult(dict(statuses), dict(errors))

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
        stdout_path.touch(exist_ok=True)
        stderr_path.touch(exist_ok=True)
        events_path.touch(exist_ok=True)

        try:
            resolved_inputs = self._resolve_inputs(
                node,
                task_dir,
                workflow_inputs,
                outputs,
                statuses,
            )
        except (OSError, ValueError) as exc:
            self._write_json(
                gates_dir / "preconditions.json",
                {"passed": False, "error": str(exc)},
            )
            return WorkflowNodeStatus.BLOCKED, str(exc)
        self._write_json(
            gates_dir / "preconditions.json",
            {"passed": True, "inputs": resolved_inputs},
        )

        local_outputs = outputs[node_id]
        self._clear_declared_outputs(local_outputs)
        variables = {
            "workflow": {"inputs": dict(workflow_inputs)},
            "nodes": {
                upstream_id: {"outputs": dict(paths)}
                for upstream_id, paths in outputs.items()
            },
            "inputs": resolved_inputs,
            "outputs": local_outputs,
        }
        try:
            prompt = self._render(str(node.get("prompt") or ""), variables)
        except ValueError as exc:
            self._write_json(
                gates_dir / "preconditions.json",
                {"passed": False, "error": str(exc)},
            )
            return WorkflowNodeStatus.BLOCKED, str(exc)
        (node_dir / "prompt.md").write_text(prompt, encoding="utf-8")

        async def stdout(line: str) -> None:
            self._append_line(stdout_path, line)
            await _notify(on_stdout, node_id, line)

        async def stderr(line: str) -> None:
            self._append_line(stderr_path, line)
            await _notify(on_stderr, node_id, line)

        async def event(value: Mapping[str, Any]) -> None:
            payload = dict(value)
            payload.setdefault("timestamp", datetime.now().astimezone().isoformat())
            self._append_line(
                events_path,
                json.dumps(payload, ensure_ascii=False),
            )
            await _notify(on_event, node_id, payload)

        await _notify(on_status, node_id, WorkflowNodeStatus.RUNNING, None)
        working_dir = self._working_directory(workflow_inputs, task_dir)
        try:
            if node["type"] == "agent":
                agent = node["agent"]
                adapter = self._render(str(agent["adapter"]), variables)
                result = await self._agent_executor.execute(
                    adapter,
                    agent.get("skill"),
                    prompt,
                    resolved_inputs,
                    local_outputs,
                    task_id=task_id,
                    node_id=node_id,
                    working_dir=str(working_dir),
                    timeout=self._timeout(node),
                    required_capabilities=agent.get("requires") or (),
                    mcp_configs=agent.get("mcp") or (),
                    options=agent.get("options") or {},
                    on_stdout=stdout,
                    on_stderr=stderr,
                    on_event=event,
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
            return WorkflowNodeStatus.CANCELLED, "node execution cancelled"
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            self._write_json(
                gates_dir / "execution.json",
                {"passed": False, "status": "failed", "error": error},
            )
            return WorkflowNodeStatus.FAILED, error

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
            return WorkflowNodeStatus.CANCELLED, result.error
        if result.status != NodeRunStatus.SUCCEEDED:
            return WorkflowNodeStatus.FAILED, result.error or result.status.value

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
        if gate_error:
            return WorkflowNodeStatus.FAILED, gate_error
        return WorkflowNodeStatus.SUCCEEDED, None

    def _resolve_inputs(
        self,
        node: Mapping[str, Any],
        task_dir: Path,
        workflow_inputs: Mapping[str, Any],
        outputs: Mapping[str, Mapping[str, str]],
        statuses: Mapping[str, WorkflowNodeStatus],
    ) -> Dict[str, str]:
        variables = {
            "workflow": {"inputs": dict(workflow_inputs)},
            "nodes": {
                node_id: {"outputs": dict(node_outputs)}
                for node_id, node_outputs in outputs.items()
            },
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
