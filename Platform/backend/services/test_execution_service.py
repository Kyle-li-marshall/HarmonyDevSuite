from __future__ import annotations
from typing import Optional, List, Dict, Any
import asyncio
import json
import os
import re
import signal
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import yaml

from services.environment_config_service import get_platform_config
from services.environment_config_service import get_autotest_config
from tools.hdc import resolve_hdc
from services.intent_to_testcase import convert_intents_to_testcases, get_intents_summary, resolve_harmony_launch_config
from services.functional_test_loop import FunctionalExecutionResult, FunctionalTestLoopService
from tools.testcase_input import extract_case_name, parse_batch_test_cases
from utils.task_supervisor import TaskSupervisor


SUBAGENTS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "SubAgents"
AUTOTEST_DIR = SUBAGENTS_DIR / "AutoTestAgent-master"
AUTOTEST_WORK_DIR = AUTOTEST_DIR / "AutoTest"
AUTOTEST_OVERRIDE_API_KEY_ENV = "HARMONY_SUITE_AUTOTEST_OVERRIDE_API_KEY"
AUTOTEST_MODEL_API_KEY_ENVS = {
    "execute_model": "AUTOTEST_EXECUTE_MODEL_API_KEY",
    "decision_model": "AUTOTEST_DECISION_MODEL_API_KEY",
    "unified_model": "AUTOTEST_UNIFIED_MODEL_API_KEY",
    "verify_model": "AUTOTEST_VERIFY_MODEL_API_KEY",
    "dom_model": "AUTOTEST_DOM_MODEL_API_KEY",
    "xmind_convert_model": "AUTOTEST_XMIND_CONVERT_MODEL_API_KEY",
}


def resolve_autotest_batch_script(autotest_dir: Path = AUTOTEST_DIR) -> Path:
    """Resolve the batch entry point across current and legacy layouts."""
    root_script = autotest_dir / "batch.py"
    if root_script.exists():
        return root_script
    return autotest_dir / "AutoTest" / "batch.py"


def resolve_autotest_python(autotest_dir: Path = AUTOTEST_DIR) -> Path:
    # Prefer the host-native venv layout, while accepting the POSIX layout in
    # fixtures and shared checkouts. This keeps interpreter discovery
    # portable without changing the fallback to the current interpreter.
    candidates = []
    if sys.platform == "win32":
        candidates.extend([
            autotest_dir / ".venv" / "Scripts" / "python.exe",
            autotest_dir / "venv" / "Scripts" / "python.exe",
        ])
    candidates.extend([
        autotest_dir / ".venv" / "bin" / "python",
        autotest_dir / ".venv" / "bin" / "python3",
        autotest_dir / "venv" / "bin" / "python",
        autotest_dir / "venv" / "bin" / "python3",
    ])

    for candidate in candidates:
        if candidate.exists():
            return candidate
    return Path(sys.executable)


def build_batch_cmd(
    autotest_python: Path,
    reports_dir: Path,
    testcases_file: Path,
    devices: List[str],
    override_config_file: Optional[Path] = None,
) -> List[str]:
    """Build the batch.py command line.

    Multi-device (>1) collaborative execution routes through ``--devices`` so
    AutoTest's overall planner splits each case into per-device segments;
    a single device keeps the legacy ``--device`` flag; no device omits both.
    """
    cmd = [
        str(autotest_python),
        str(AUTOTEST_DIR / "batch.py"),
        "--task-dir", str(reports_dir),
        "--testcases", str(testcases_file),
        "--category", "intent-test",
        "--work-dir", str(AUTOTEST_DIR),
    ]
    if len(devices) > 1:
        cmd.extend(["--devices", ",".join(devices)])
    elif devices:
        cmd.extend(["--device", devices[0]])
    if override_config_file:
        cmd.extend(["--config", str(override_config_file)])
    return cmd


class TestExecutionService:
    def __init__(self, task_supervisor: Optional[TaskSupervisor] = None):
        self._functional_loop = FunctionalTestLoopService()
        self._task_supervisor = task_supervisor or TaskSupervisor()
        self._executions: Dict[str, dict] = {}
        self._completion_events: Dict[str, asyncio.Event] = {}

    def set_task_supervisor(self, supervisor) -> None:
        self._task_supervisor = supervisor

    @property
    def task_supervisor(self) -> TaskSupervisor:
        return self._task_supervisor

    def _resolve_task_output_dir(
        self, task_id: str, android_path: str,
        task_output_path: Optional[str] = None,
    ) -> Path:
        """Canonical output root for a task's test execution files.

        With task_output_path (step 5): returns that path directly — all
        test_execution writes go under it.
        Without (legacy): falls back to android_path/test_pipeline_outputs/<id>
        or data/test_execution_runs/<id> when android_path is empty.
        """
        if task_output_path:
            return Path(task_output_path)
        if android_path:
            p = Path(android_path)
            if p.name == task_id:
                return p.resolve()
            return (p / "test_pipeline_outputs" / task_id).resolve()
        return Path("data", "test_execution_runs", task_id).resolve()

    def _evaluate_completed_execution(
        self, reports_dir: Path, return_code: int
    ) -> FunctionalExecutionResult:
        return self._functional_loop.evaluate_execution(reports_dir, return_code)

    def get_functional_result(self, task_id: str) -> Optional[dict]:
        record = self._executions.get(task_id)
        return record.get("functional_result") if record else None

    def get_completion_event(self, task_id: str) -> Optional[asyncio.Event]:
        """Return the asyncio.Event that is set when _run_batch finishes, or None."""
        return self._completion_events.get(task_id)

    @staticmethod
    def _result_review_cli_args(enabled: bool) -> List[str]:
        """Return an explicit result-review switch for the AutoTest CLI."""
        return ["--enable-result-review" if enabled else "--disable-result-review"]

    @staticmethod
    def _subprocess_session_kwargs() -> dict:
        if sys.platform == "win32":
            return {
                "creationflags": getattr(
                    subprocess,
                    "CREATE_NEW_PROCESS_GROUP",
                    0,
                )
            }
        return {"start_new_session": True}

    async def _spawn_managed_process(
        self,
        task_id: str,
        node_id: str,
        command: List[str],
        **kwargs,
    ) -> subprocess.Popen:
        spawn_task = asyncio.create_task(
            asyncio.to_thread(subprocess.Popen, command, **kwargs)
        )
        try:
            process = await asyncio.shield(spawn_task)
        except asyncio.CancelledError:
            process = await spawn_task
            self.task_supervisor.register_process(
                task_id,
                process,
                node_id=node_id,
                name="autotest-main",
                owner="test-execution",
            )
            terminated = await self.task_supervisor.terminate_process(
                task_id,
                process.pid,
            )
            if not terminated and process.poll() is None:
                await self._terminate_process_tree(process)
            await asyncio.to_thread(process.wait)
            raise
        self.task_supervisor.register_process(
            task_id,
            process,
            node_id=node_id,
            name="autotest-main",
            owner="test-execution",
        )
        return process

    @staticmethod
    def _descendant_pids(pid: int) -> List[int]:
        try:
            result = subprocess.run(
                ["ps", "-axo", "pid=,ppid="],
                capture_output=True,
                text=True,
                timeout=3,
            )
        except Exception:
            return []
        if result.returncode != 0:
            return []

        children_by_parent: Dict[int, List[int]] = {}
        for line in result.stdout.splitlines():
            parts = line.split()
            if len(parts) != 2:
                continue
            try:
                child_pid = int(parts[0])
                parent_pid = int(parts[1])
            except ValueError:
                continue
            children_by_parent.setdefault(parent_pid, []).append(child_pid)

        descendants: List[int] = []
        stack = list(children_by_parent.get(pid, []))
        while stack:
            child = stack.pop()
            descendants.append(child)
            stack.extend(children_by_parent.get(child, []))
        return descendants

    async def _terminate_process_tree(self, proc, timeout_seconds: float = 3.0):
        if not proc or proc.returncode is not None:
            return

        if sys.platform == "win32":
            try:
                await asyncio.to_thread(
                    subprocess.run,
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    capture_output=True,
                    timeout=5,
                )
            except Exception:
                pass
            return

        try:
            target_pgid = os.getpgid(proc.pid)
            backend_pgid = os.getpgrp()
        except (ProcessLookupError, PermissionError, OSError):
            target_pgid = None
            backend_pgid = None

        if target_pgid and target_pgid != backend_pgid:
            try:
                os.killpg(target_pgid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError, OSError):
                pass
            try:
                await asyncio.wait_for(proc.wait(), timeout=timeout_seconds)
                return
            except asyncio.TimeoutError:
                try:
                    os.killpg(target_pgid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError, OSError):
                    pass
            return

        pids = list(reversed(self._descendant_pids(proc.pid))) + [proc.pid]
        for pid in pids:
            try:
                os.kill(pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError, OSError):
                pass
        try:
            await asyncio.wait_for(proc.wait(), timeout=timeout_seconds)
            return
        except asyncio.TimeoutError:
            pass
        for pid in pids:
            try:
                os.kill(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError, OSError):
                pass

    def get_intents(self, task_id: str, android_path: str, lang: str = "zh", *, task_output_path: Optional[str] = None) -> dict:
        intents_path = self._find_intents_file(task_id, android_path, lang, task_output_path=task_output_path)
        if not intents_path:
            raise FileNotFoundError("test_intents.json not found")
        return get_intents_summary(intents_path)

    def _find_hdc_path(self) -> str:
        resolution = resolve_hdc(
            get_platform_config().get("tools", {}) or {}
        )
        return resolution.path.as_posix() if resolution.path else ""

    def _detect_hdc_device(self) -> str:
        hdc_path = self._find_hdc_path()
        if not hdc_path:
            return ""
        try:
            result = subprocess.run(
                [hdc_path, "list", "targets"],
                capture_output=True,
                text=True,
                timeout=5,
            )
        except Exception:
            return ""
        if result.returncode != 0:
            return ""
        for line in result.stdout.splitlines():
            line = line.strip()
            if line and line != "[Empty]":
                return line.split()[0]
        return ""

    def _resolve_devices(
        self,
        device_sn_override: Optional[str] = None,
        device_sns_override: Optional[List[str]] = None,
    ) -> List[str]:
        """Resolve the device list for test execution.

        Priority: explicit multi-device list > single device_sn override >
        auto-detected first HDC target. Entries are stripped and de-duplicated
        while preserving order. An empty list means "no device resolved".
        """
        devices: List[str] = []
        if device_sns_override:
            devices = [d.strip() for d in device_sns_override if d and d.strip()]
        if not devices and device_sn_override and device_sn_override.strip():
            devices = [device_sn_override.strip()]
        if not devices:
            detected = self._detect_hdc_device()
            if detected:
                devices = [detected]
        seen: set = set()
        unique: List[str] = []
        for d in devices:
            if d not in seen:
                seen.add(d)
                unique.append(d)
        return unique

    async def start_execution(
        self,
        task_id: str,
        android_path: str,
        selected_ids: Optional[List[str]] = None,
        model_override: Optional[dict] = None,
        broadcast_ws=None,
        pipeline_service=None,
        lang: str = "zh",
        *,
        task_output_path: Optional[str] = None,
        device_sn_override: Optional[str] = None,
        device_sns_override: Optional[List[str]] = None,
        enable_result_review: bool = True,
        **kwargs,
    ) -> dict:
        if task_id in self._executions and self._executions[task_id].get("status") == "running":
            raise RuntimeError(f"Task {task_id} already has a running execution")

        intents_path = self._find_intents_file(task_id, android_path, lang, task_output_path=task_output_path)
        if not intents_path:
            raise FileNotFoundError("test_intents.json not found")

        task_output_dir = self._resolve_task_output_dir(task_id, android_path, task_output_path)
        testcases_dir = task_output_dir / "test_execution"
        testcases_dir.mkdir(parents=True, exist_ok=True)
        testcases_file = testcases_dir / "testcases.jsonl"
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        reports_dir = testcases_dir / "reports" / timestamp
        reports_dir.mkdir(parents=True, exist_ok=True)

        launch_config = resolve_harmony_launch_config(android_path)
        stats = convert_intents_to_testcases(
            intents_path,
            testcases_file,
            selected_ids,
            app_package_override=launch_config.get("bundle_name") or None,
            ability_name=launch_config.get("ability_name") or "EntryAbility",
        )
        if stats["total"] == 0:
            raise ValueError("No test cases to execute after filtering")
        devices = self._resolve_devices(device_sn_override, device_sns_override)
        # device_sn kept as the first device for backward-compatible status reads
        device_sn = devices[0] if devices else ""
        # Always materialize a sanitized config so the reviewer can resolve the
        # configured model through api_key_env, even without a UI override.
        override_config_file = self._write_autotest_config_override(reports_dir, model_override)
        autotest_secret_env = self._build_autotest_secret_env(model_override)

        exec_record = {
            "task_id": task_id,
            "status": "running",
            "testcases_file": str(testcases_file),
            "reports_dir": str(reports_dir),
            "total_cases": stats["total"],
            "stats": stats,
            "started_at": datetime.now().isoformat(),
            "ended_at": None,
            "process": None,
            "cancel_requested": False,
            "progress": {"executed": 0, "pass": 0, "fail": 0, "unknown": 0},
            "stdout_lines": [],
            "device_sn": device_sn,
            "devices": devices,
            "bundle_name": launch_config.get("bundle_name") or "",
            "ability_name": launch_config.get("ability_name") or "EntryAbility",
            "enable_result_review": bool(enable_result_review),
        }
        self._executions[task_id] = exec_record
        self._completion_events[task_id] = asyncio.Event()

        if pipeline_service:
            try:
                await pipeline_service.activate_node_by_id(task_id, "test-execution")
            except Exception:
                self._executions.pop(task_id, None)
                self._completion_events.pop(task_id, None)
                raise

        self.task_supervisor.submit(
            task_id, lambda: self._run_batch(
                task_id,
                testcases_file,
                reports_dir,
                broadcast_ws,
                pipeline_service,
                override_config_file,
                autotest_secret_env,
                bool(enable_result_review),
                node_id="test-execution",
            ),
            node_id="test-execution", name="_run_batch", owner="test-execution",
        )

        return {"status": "started", "total_cases": stats["total"], "stats": stats}

    def _build_testcases_from_input(
        self,
        single_test_case: Optional[str],
        batch_test_cases: Optional[str],
        output_path: Path,
        app_package: str = "",
        ability_name: str = "EntryAbility",
    ) -> dict:
        """Convert raw user-input test cases to testcases.jsonl format."""
        testcases: List[dict] = []
        idx = 0

        def make_case_name(steps: str) -> str:
            markdown_name = extract_case_name(steps)
            if markdown_name:
                return markdown_name
            compact = steps.strip().replace("\n", " ")
            return compact[:30] + ("..." if len(compact) > 30 else "")

        # Add single test case
        if single_test_case and single_test_case.strip():
            idx += 1
            steps = single_test_case.strip()
            testcases.append({
                "uuid": f"user-case-{idx}",
                "case_name": make_case_name(steps),
                "app_package": app_package,
                "ability_name": ability_name,
                "setup": "",
                "test_steps": steps,
            })

        # Add batch test cases; Markdown blocks are kept as complete cases.
        if batch_test_cases and batch_test_cases.strip():
            for steps in parse_batch_test_cases(batch_test_cases):
                if not steps:
                    continue
                idx += 1
                testcases.append({
                    "uuid": f"user-case-{idx}",
                    "case_name": make_case_name(steps),
                    "app_package": app_package,
                    "ability_name": ability_name,
                    "setup": "",
                    "test_steps": steps,
                })

        with open(output_path, "w", encoding="utf-8") as f:
            for tc in testcases:
                f.write(json.dumps(tc, ensure_ascii=False) + "\n")

        return {"total": len(testcases), "independent": len(testcases), "setup_dependent": 0, "skipped_blocked": 0}

    async def start_execution_from_testcases(
        self,
        task_id: str,
        android_path: str,
        single_test_case: Optional[str] = None,
        batch_test_cases: Optional[str] = None,
        device_sn_override: Optional[str] = None,
        device_sns_override: Optional[List[str]] = None,
        model_override: Optional[dict] = None,
        broadcast_ws=None,
        pipeline_service=None,
        *,
        task_output_path: Optional[str] = None,
        enable_result_review: bool = True,
        **kwargs,
    ) -> dict:
        """Execute test cases directly from user input (no intents file needed)."""
        if task_id in self._executions and self._executions[task_id].get("status") == "running":
            raise RuntimeError(f"Task {task_id} already has a running execution")

        effective_path = android_path if android_path and android_path.strip() else ""
        task_output_dir = self._resolve_task_output_dir(task_id, effective_path, task_output_path)
        testcases_dir = task_output_dir / "test_execution"
        testcases_dir.mkdir(parents=True, exist_ok=True)
        testcases_file = testcases_dir / "testcases.jsonl"
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        reports_dir = testcases_dir / "reports" / timestamp
        reports_dir.mkdir(parents=True, exist_ok=True)

        launch_config = resolve_harmony_launch_config(effective_path) if effective_path else {}
        app_package = launch_config.get("bundle_name") or ""
        ability_name = launch_config.get("ability_name") or "EntryAbility"

        stats = self._build_testcases_from_input(
            single_test_case, batch_test_cases, testcases_file,
            app_package=app_package, ability_name=ability_name,
        )
        if stats["total"] == 0:
            raise ValueError("No test cases provided")

        devices = self._resolve_devices(device_sn_override, device_sns_override)
        # device_sn kept as the first device for backward-compatible status reads
        device_sn = devices[0] if devices else ""
        # Always write a config override so AutoTest gets the platform's model config
        override_config_file = self._write_autotest_config_override(reports_dir, model_override)
        autotest_secret_env = self._build_autotest_secret_env(model_override)

        exec_record = {
            "task_id": task_id,
            "status": "running",
            "testcases_file": str(testcases_file),
            "reports_dir": str(reports_dir),
            "total_cases": stats["total"],
            "stats": stats,
            "started_at": datetime.now().isoformat(),
            "ended_at": None,
            "process": None,
            "cancel_requested": False,
            "progress": {"executed": 0, "pass": 0, "fail": 0, "unknown": 0},
            "stdout_lines": [],
            "device_sn": device_sn,
            "devices": devices,
            "bundle_name": app_package,
            "ability_name": ability_name,
            "enable_result_review": bool(enable_result_review),
        }
        self._executions[task_id] = exec_record
        self._completion_events[task_id] = asyncio.Event()

        node_id = "case-exec"
        if pipeline_service:
            try:
                await pipeline_service.activate_node_by_id(task_id, node_id)
            except Exception:
                self._executions.pop(task_id, None)
                self._completion_events.pop(task_id, None)
                raise

        self.task_supervisor.submit(
            task_id, lambda: self._run_batch(
                task_id,
                testcases_file,
                reports_dir,
                broadcast_ws,
                pipeline_service,
                override_config_file,
                autotest_secret_env,
                bool(enable_result_review),
                node_id=node_id,
            ),
            node_id=node_id, name="_run_batch_from_testcases", owner="test-execution",
        )

        return {"status": "started", "total_cases": stats["total"], "stats": stats}

    async def _run_batch(
        self,
        task_id: str,
        testcases_file: Path,
        reports_dir: Path,
        broadcast_ws=None,
        pipeline_service=None,
        override_config_file: Optional[Path] = None,
        autotest_secret_env: Optional[Dict[str, str]] = None,
        enable_result_review: bool = True,
        node_id: str = "test-execution",
    ):
        exec_record = self._executions[task_id]
        proc = None
        stdout_task = None

        try:
            if not AUTOTEST_WORK_DIR.exists():
                exec_record["status"] = "failed"
                exec_record["ended_at"] = datetime.now().isoformat()
                err = f"AutoTest work directory not found: {AUTOTEST_WORK_DIR}"
                exec_record["stdout_lines"].append(f"[ERROR] {err}")
                if pipeline_service:
                    await pipeline_service.write_node_stdout(task_id, node_id, f"[ERROR] {err}")
                    await pipeline_service.complete_node_by_id(task_id, node_id, "failed", err)
                if broadcast_ws:
                    await broadcast_ws(task_id, {"type": "test_execution_error", "task_id": task_id, "error": err})
                return

            autotest_python = resolve_autotest_python()
            devices = exec_record.get("devices") or (
                [exec_record["device_sn"]] if exec_record.get("device_sn") else []
            )
            cmd = build_batch_cmd(
                autotest_python,
                reports_dir,
                testcases_file,
                devices,
                override_config_file,
            )
            cmd.extend(self._result_review_cli_args(enable_result_review))

            env = os.environ.copy()
            env["PYTHONPATH"] = str(AUTOTEST_DIR) + os.pathsep + env.get("PYTHONPATH", "")
            env["PYTHONIOENCODING"] = "utf-8"
            env["PYTHONUTF8"] = "1"
            if autotest_secret_env:
                env.update(autotest_secret_env)
            venv_bin = str(autotest_python.parent)
            env["PATH"] = venv_bin + os.pathsep + env.get("PATH", "")
            timeout_seconds = str(get_platform_config().get("autotest", {}).get("hypium_mcp_startup_timeout_seconds", 60))
            env["HYPIUM_MCP_STARTUP_TIMEOUT_SECONDS"] = timeout_seconds
            hdc_path = self._find_hdc_path()
            if hdc_path:
                env["HDC_PATH"] = hdc_path
                env["PATH"] = str(Path(hdc_path).parent) + os.pathsep + env.get("PATH", "")

            if len(devices) > 1:
                msg = f"[INFO] Multi-device collaborative execution: {', '.join(devices)}"
            elif devices:
                msg = f"[INFO] Using HDC device: {devices[0]}"
            else:
                msg = "[WARN] No HDC device detected; AutoTest will use its default device config"
            exec_record["stdout_lines"].append(msg)
            if pipeline_service:
                await pipeline_service.write_node_stdout(task_id, node_id, msg)

            python_msg = f"[INFO] Using AutoTest Python: {autotest_python}"
            exec_record["stdout_lines"].append(python_msg)
            if pipeline_service:
                await pipeline_service.write_node_stdout(task_id, node_id, python_msg)

            if override_config_file:
                override_msg = f"[INFO] Using test execution model override: {override_config_file}"
                exec_record["stdout_lines"].append(override_msg)
                if pipeline_service:
                    await pipeline_service.write_node_stdout(task_id, node_id, override_msg)

            try:
                # Use subprocess.Popen instead of asyncio.create_subprocess_exec
                # to avoid NotImplementedError on Windows SelectorEventLoop
                proc = await self._spawn_managed_process(
                    task_id,
                    node_id,
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    cwd=str(AUTOTEST_DIR),
                    env=env,
                    **self._subprocess_session_kwargs(),
                )
                exec_record["process"] = proc
                exec_record["pid"] = proc.pid
                if broadcast_ws:
                    await broadcast_ws(task_id, {
                        "type": "test_execution_started",
                        "task_id": task_id,
                        "pid": proc.pid,
                        "total_cases": exec_record["total_cases"],
                    })

                # Local reader is always joined or cancelled in this method.
                stdout_task = asyncio.create_task(
                    self._read_stdout(proc, exec_record, task_id, broadcast_ws, pipeline_service, node_id)
                )

                returncode = await asyncio.to_thread(proc.wait)

                try:
                    await asyncio.wait_for(stdout_task, timeout=5.0)
                except asyncio.TimeoutError:
                    stdout_task.cancel()
                    try:
                        await stdout_task
                    except asyncio.CancelledError:
                        pass

                if sys.platform == "win32":
                    try:
                        await asyncio.to_thread(
                            subprocess.run,
                            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                            capture_output=True,
                            timeout=5,
                        )
                    except Exception:
                        pass

                if exec_record.get("cancel_requested") or exec_record.get("status") == "cancelled":
                    exec_record["status"] = "cancelled"
                    exec_record["ended_at"] = exec_record.get("ended_at") or datetime.now().isoformat()
                    exec_record["return_code"] = returncode
                    if pipeline_service:
                        await pipeline_service.complete_node_by_id(task_id, node_id, "failed", "cancelled")
                    if broadcast_ws:
                        await broadcast_ws(task_id, {"type": "test_execution_cancelled", "task_id": task_id})
                    return

                self._refresh_progress_from_results(exec_record, reports_dir)

                functional_result = self._evaluate_completed_execution(reports_dir, returncode)
                exec_record["functional_result"] = functional_result.model_dump()
                exec_record["status"] = (
                    "completed"
                    if functional_result.status in {"PASSED", "FUNCTIONAL_FAILURE"}
                    else "failed"
                )
                exec_record["ended_at"] = datetime.now().isoformat()
                exec_record["return_code"] = returncode

                summary = self._load_summary(reports_dir)
                exec_record["summary"] = summary

                if pipeline_service:
                    node_status = "completed" if exec_record["status"] == "completed" else "failed"
                    await pipeline_service.complete_node_by_id(task_id, node_id, node_status)

                if broadcast_ws:
                    await broadcast_ws(task_id, {
                        "type": "test_execution_completed",
                        "task_id": task_id,
                        "status": exec_record["status"],
                        "progress": exec_record["progress"],
                        "summary": summary,
                    })

            except asyncio.CancelledError:
                exec_record["status"] = "cancelled"
                exec_record["ended_at"] = datetime.now().isoformat()
                if proc:
                    try:
                        await self._terminate_process_tree(proc)
                    except Exception:
                        pass
                if pipeline_service:
                    await pipeline_service.complete_node_by_id(task_id, node_id, "failed", "cancelled")
                if broadcast_ws:
                    await broadcast_ws(task_id, {"type": "test_execution_cancelled", "task_id": task_id})

            except Exception as e:
                import traceback
                error_detail = f"{type(e).__name__}: {str(e)}" if str(e) else type(e).__name__
                tb_str = traceback.format_exc()
                exec_record["status"] = "failed"
                exec_record["ended_at"] = datetime.now().isoformat()
                exec_record["stdout_lines"].append(f"[ERROR] {error_detail}")
                exec_record["stdout_lines"].append(tb_str)
                if pipeline_service:
                    await pipeline_service.write_node_stdout(task_id, node_id, f"[ERROR] {error_detail}")
                    await pipeline_service.write_node_stdout(task_id, node_id, tb_str)
                    await pipeline_service.complete_node_by_id(task_id, node_id, "failed", error_detail)
                if broadcast_ws:
                    await broadcast_ws(task_id, {"type": "test_execution_error", "task_id": task_id, "error": error_detail})
        finally:
            if stdout_task is not None and not stdout_task.done():
                stdout_task.cancel()
                await asyncio.gather(stdout_task, return_exceptions=True)
            if proc is not None:
                try:
                    terminated = await self.task_supervisor.terminate_process(
                        task_id,
                        proc.pid,
                    )
                    if not terminated and proc.poll() is None:
                        await self._terminate_process_tree(proc)
                except Exception:
                    pass
                try:
                    await asyncio.to_thread(proc.wait, timeout=2)
                except Exception:
                    pass
                self.task_supervisor.unregister_process(task_id, proc.pid)
                if proc.stdout is not None and not proc.stdout.closed:
                    proc.stdout.close()
            event = self._completion_events.pop(task_id, None)
            if event:
                event.set()

    async def _read_stdout(self, proc, exec_record, task_id, broadcast_ws, pipeline_service, node_id: str = "test-execution"):
        while True:
            line_bytes = await asyncio.to_thread(proc.stdout.readline)
            if not line_bytes:
                break
            text = line_bytes.decode("utf-8", errors="replace").rstrip()
            if text:
                exec_record["stdout_lines"].append(text)
                self._parse_progress(text, exec_record)
                if pipeline_service:
                    await pipeline_service.write_node_stdout(task_id, node_id, text)
                if broadcast_ws:
                    from datetime import datetime as _dt
                    _ts = _dt.now().strftime("%H:%M:%S")
                    _timed = f"[{_ts}] {text}"
                    await broadcast_ws(task_id, {
                        "type": "stdout_line",
                        "task_id": task_id,
                        "node_id": node_id,
                        "line": _timed,
                    })
                    await broadcast_ws(task_id, {
                        "type": "test_execution_progress",
                        "task_id": task_id,
                        "line": text,
                        "progress": exec_record["progress"],
                    })

    async def cancel_execution(self, task_id: str) -> bool:
        exec_record = self._executions.get(task_id)
        if not exec_record or exec_record["status"] != "running":
            return False
        proc = exec_record.get("process")
        if proc and proc.returncode is None:
            exec_record["cancel_requested"] = True
        await self.task_supervisor.cancel(task_id)
        # Compatibility isolation for executions created before Supervisor
        # registration (or reconstructed by tests/legacy in-memory state).
        if proc and proc.returncode is None:
            await self._terminate_process_tree(proc)
        exec_record["status"] = "cancelled"
        exec_record["ended_at"] = datetime.now().isoformat()
        return True

    def get_execution_status(self, task_id: str) -> Optional[dict]:
        exec_record = self._executions.get(task_id)
        if not exec_record:
            return None

        reports_dir_value = exec_record.get("reports_dir")
        reports_dir = Path(reports_dir_value) if reports_dir_value else None
        if exec_record["status"] == "running":
            proc = exec_record.get("process")
            if proc and proc.returncode is not None:
                exec_record["status"] = "completed" if proc.returncode == 0 else "failed"
                exec_record["ended_at"] = datetime.now().isoformat()
                exec_record["return_code"] = proc.returncode
                if reports_dir and reports_dir.exists():
                    self._refresh_progress_from_results(exec_record, reports_dir)
                    exec_record["summary"] = self._load_summary(reports_dir)

        return {
            "task_id": task_id,
            "status": exec_record["status"],
            "total_cases": exec_record["total_cases"],
            "progress": exec_record["progress"],
            "started_at": exec_record["started_at"],
            "ended_at": exec_record["ended_at"],
            "summary": exec_record.get("summary"),
            "reports_dir": exec_record.get("reports_dir"),
            "enable_result_review": bool(exec_record.get("enable_result_review", True)),
            **self._review_status_fields(reports_dir),
        }

    def get_execution_status_from_task(self, task_id: str, android_path: str, task=None, *, task_output_path: Optional[str] = None) -> Optional[dict]:
        status = self.get_execution_status(task_id)
        if status:
            return status

        node = None
        if task:
            node = next(
                (
                    n for n in task.pipeline.nodes
                    if n.id in {"test-execution", "case-exec"}
                ),
                None,
            )

        reports = self.list_reports(task_id, android_path, task_output_path=task_output_path)
        latest_report = reports[0] if reports else None
        progress = {
            "executed": 0,
            "pass": 0,
            "fail": 0,
            "unknown": 0,
        }
        total_cases = 0
        reports_dir = None
        summary = None
        if latest_report:
            total_cases = int(latest_report.get("total_cases") or latest_report.get("case_count") or 0)
            progress = {
                "executed": int(latest_report.get("case_count") or total_cases),
                "pass": int(latest_report.get("pass_count") or 0),
                "fail": int(latest_report.get("fail_count") or 0),
                "unknown": int(latest_report.get("unknown_count") or 0),
            }
            reports_dir = str(self._get_reports_base_dir(task_id, android_path, task_output_path=task_output_path) / latest_report["exec_id"])
            summary = self._load_summary(Path(reports_dir))
        elif node and node.stdout_lines:
            total_cases = 0
            for line in node.stdout_lines:
                self._parse_progress(line, {"progress": progress})
            progress["executed"] = progress["pass"] + progress["fail"] + progress["unknown"]
            total_cases = progress["executed"]
        else:
            intents_path = self._find_intents_file(task_id, android_path, task_output_path=task_output_path)
            if intents_path:
                try:
                    total_cases = int(get_intents_summary(intents_path).get("statistics", {}).get("total") or 0)
                except Exception:
                    total_cases = 0

        if not latest_report and not node:
            return None
        if not latest_report and node and not node.stdout_lines and not node.error_message and str(node.status) == "pending":
            return None

        node_status = str(node.status.value if hasattr(node.status, "value") else node.status) if node else "failed"
        status_value = latest_report.get("status") if latest_report else node_status
        if status_value not in {"running", "completed", "failed", "cancelled"}:
            status_value = "failed" if node_status == "failed" else "completed"

        return {
            "task_id": task_id,
            "status": status_value,
            "total_cases": total_cases,
            "progress": progress,
            "started_at": node.started_at.isoformat() if node and node.started_at else None,
            "ended_at": node.ended_at.isoformat() if node and node.ended_at else None,
            "summary": summary,
            "reports_dir": reports_dir,
            "enable_result_review": (
                bool(latest_report.get("review_enabled"))
                if latest_report and latest_report.get("review_enabled") is not None
                else True
            ),
            **self._review_status_fields(Path(reports_dir) if reports_dir else None),
        }

    def _find_intents_file(self, task_id: str, android_path: str, lang: str = "zh", *, task_output_path: Optional[str] = None) -> Optional[Path]:
        archive_base = (
            Path(__file__).resolve().parents[1]
            / "data" / "task_history" / task_id / "outputs"
        )
        if lang == "en":
            filenames = ["test_intents_en.json", "test_intents.json"]
        else:
            filenames = ["test_intents.json"]
        # Build candidate directories in priority order:
        # 1. canonical task_output_path (step 5)
        # 2. legacy android_path/test_pipeline_outputs/<id>
        # 3. task_history archive
        canonical_base = Path(task_output_path) if task_output_path else None
        legacy_base = Path(android_path) / "test_pipeline_outputs" / task_id if android_path else None
        search_dirs = []
        if canonical_base:
            search_dirs.append(canonical_base)
        if legacy_base:
            search_dirs.append(legacy_base)
        search_dirs.append(archive_base)
        # Sub-paths where intents files have been written across versions
        sub_paths = [
            Path(".a2c") / "kmp-migration" / "testcase-gen",
            Path("testcase-gen"),
            Path("testcase_design"),
            Path("source_analysis"),
        ]
        candidates = []
        for fname in filenames:
            for d in search_dirs:
                for sp in sub_paths:
                    candidates.append(d / sp / fname)
        for p in candidates:
            if p.exists():
                return p
        return None

    def _parse_progress(self, line: str, exec_record: dict):
        import re
        progress = exec_record["progress"]
        m = re.search(r'\[(\d+)/(\d+)\]', line)
        if m:
            progress["executed"] = int(m.group(1))
        if "结果: ✓ PASS" in line:
            progress["pass"] += 1
        elif "结果: ✗ FAIL" in line:
            progress["fail"] += 1
        elif "结果: ? UNKNOWN" in line:
            progress["unknown"] += 1

    def _load_summary(self, reports_dir: Path) -> Optional[dict]:
        summary_file = reports_dir / "summary.json"
        if summary_file.exists():
            try:
                return json.loads(summary_file.read_text(encoding="utf-8"))
            except Exception:
                pass
        return None

    @staticmethod
    def _load_json_file(path: Path) -> Optional[dict]:
        if not path.is_file():
            return None
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return value if isinstance(value, dict) else None

    def _load_review_summary(self, reports_dir: Path) -> Optional[dict]:
        return self._load_json_file(reports_dir / "review" / "review-summary.json")

    def _load_review_status(self, reports_dir: Path) -> Optional[dict]:
        return self._load_json_file(reports_dir / "review" / "review-status.json")

    def _review_status_fields(self, reports_dir: Optional[Path]) -> dict:
        # ``Path("")`` becomes ``Path(".")``. Treat it as missing so status
        # polling never inspects the backend's current working directory.
        if not reports_dir or str(reports_dir) in {"", "."}:
            return {
                "review_enabled": False,
                "review_status": None,
                "review_summary": None,
                "review_summary_path": None,
                "review_report_path": None,
            }
        summary = self._load_review_summary(reports_dir)
        status = self._load_review_status(reports_dir)
        review_dir = reports_dir / "review"
        summary_path = review_dir / "review-summary.json"
        report_path = review_dir / "test-result-review-report.md"
        return {
            "review_enabled": bool(summary or status or review_dir.is_dir()),
            "review_status": (summary or status or {}).get("review_status"),
            "review_summary": summary,
            "review_summary_path": "review/review-summary.json" if summary_path.is_file() else None,
            "review_report_path": "review/test-result-review-report.md" if report_path.is_file() else None,
        }

    @staticmethod
    def _review_relative_path(reports_dir: Path, relative_path: str) -> Optional[str]:
        """Return a safe report-relative review path for artifact URLs."""
        if not isinstance(relative_path, str) or not relative_path.strip():
            return None
        reports_root = reports_dir.resolve()
        candidate = (reports_root / relative_path).resolve()
        review_root = (reports_root / "review").resolve()
        try:
            review_root.relative_to(reports_root)
        except ValueError:
            return None
        try:
            candidate.relative_to(review_root)
        except ValueError:
            return None
        return candidate.relative_to(reports_root).as_posix()

    @staticmethod
    def _review_execution_dir(reports_root: Path, exec_id: str) -> Optional[Path]:
        """Resolve an execution directory without allowing report-root escape."""
        if not isinstance(exec_id, str) or not exec_id.strip():
            return None
        root = reports_root.resolve()
        candidate = (root / exec_id).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            return None
        return candidate if candidate.is_dir() else None

    @staticmethod
    def _display_reason(case: dict) -> str:
        status = str(case.get("status") or case.get("original_status") or "UNKNOWN").upper()
        original_reason = str(case.get("reason") or case.get("original_reason") or "").strip()
        if status == "FAIL":
            if original_reason:
                return original_reason
            review_reason = str(case.get("review_reason") or "").strip()
            if review_reason:
                return review_reason
            root_cause = case.get("root_cause")
            if isinstance(root_cause, dict):
                observation = str(root_cause.get("observation") or "").strip()
                if observation:
                    return observation
            review_error = str(case.get("review_error") or "").strip()
            return review_error or "测试执行失败"
        if status == "UNKNOWN":
            return original_reason or "无法确定执行结果"
        return "执行通过"

    def _merge_review_case(self, reports_dir: Path, raw_case: dict, review: Optional[dict]) -> dict:
        merged = dict(raw_case)
        merged["original_status"] = str(raw_case.get("status") or "UNKNOWN").upper()
        merged["original_reason"] = str(raw_case.get("reason") or "")
        if review:
            for key, value in review.items():
                if key not in {"status", "reason", "original_status", "original_reason"}:
                    merged[key] = value
            root_cause = review.get("root_cause")
            review_reason = review.get("review_reason")
            if not isinstance(review_reason, str) or not review_reason.strip():
                review_reason = (
                    root_cause.get("observation")
                    if isinstance(root_cause, dict) else ""
                ) or review.get("review_error", "")
            merged["review_reason"] = str(review_reason or "")
            if review.get("evidence_package_path"):
                safe_path = self._review_relative_path(
                    reports_dir, str(review["evidence_package_path"])
                )
                if safe_path:
                    merged["evidence_package_path"] = safe_path
            merged["review_summary_path"] = "review/review-summary.json"
            if (reports_dir / "review" / "test-result-review-report.md").is_file():
                merged["review_report_path"] = "review/test-result-review-report.md"
        merged["display_reason"] = self._display_reason(merged)
        return merged

    def _refresh_progress_from_results(self, exec_record: dict, reports_dir: Path):
        results = self._load_case_results(reports_dir)
        if not results:
            return
        progress = exec_record["progress"]
        progress["executed"] = len(results)
        progress["pass"] = sum(1 for r in results if r.get("status") == "PASS")
        progress["fail"] = sum(1 for r in results if r.get("status") == "FAIL")
        progress["unknown"] = sum(1 for r in results if r.get("status") not in ("PASS", "FAIL"))

    def _write_model_override_config(self, reports_dir: Path, model_override: Optional[dict]) -> Optional[Path]:
        if not isinstance(model_override, dict) or not model_override:
            return None

        unified = model_override.get("unified_model")
        if not isinstance(unified, dict):
            unified = model_override

        name = str(unified.get("name") or "").strip()
        base_url = str(unified.get("base_url") or "").strip()
        provider = str(unified.get("provider") or "openai").strip() or "openai"
        config = get_autotest_config()
        current_unified = config.get("unified_model") if isinstance(config.get("unified_model"), dict) else {}
        api_key = str(
            unified.get("api_key")
            or os.environ.get("OPENAI_API_KEY")
            or os.environ.get("DASHSCOPE_API_KEY")
            or current_unified.get("api_key")
            or ""
        ).strip()
        if not name or not base_url:
            raise ValueError("model_override requires unified_model.name and unified_model.base_url")
        if "api.openai.com" in base_url and not api_key:
            raise ValueError("OpenAI model_override requires api_key or OPENAI_API_KEY")

        config["agent_mode"] = "single"
        config["unified_model"] = {
            **current_unified,
            "name": name,
            "base_url": base_url,
            "api_key_env": AUTOTEST_OVERRIDE_API_KEY_ENV,
            "api_key": None,
            "provider": provider,
            "temperature": unified.get("temperature", current_unified.get("temperature", 0.1)),
            "top_p": unified.get("top_p", current_unified.get("top_p", 0.9)),
            "frequency_penalty": unified.get(
                "frequency_penalty",
                current_unified.get("frequency_penalty", 0.5),
            ),
        }

        self._write_sanitized_autotest_config(reports_dir, config)
        override_file = reports_dir / "autotest_config.override.yaml"
        return override_file

    def _write_autotest_config_override(self, reports_dir: Path, model_override: Optional[dict]) -> Path:
        """Write a config override file for AutoTest, using platform config as base."""
        config = get_autotest_config()
        config.setdefault("agent_mode", "single")

        # Fill in api_key from environment variable if empty
        env_api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("DASHSCOPE_API_KEY") or ""
        for section_name in ("execute_model", "decision_model", "unified_model", "verify_model"):
            section = config.get(section_name)
            if isinstance(section, dict) and not section.get("api_key"):
                section["api_key"] = env_api_key

        # If model_override is provided, merge it on top
        if isinstance(model_override, dict) and model_override:
            override_unified = model_override.get("unified_model")
            if not isinstance(override_unified, dict):
                override_unified = model_override
            name = str(override_unified.get("name") or "").strip()
            base_url = str(override_unified.get("base_url") or "").strip()
            if name and base_url:
                current_unified = config.get("unified_model") if isinstance(config.get("unified_model"), dict) else {}
                config["unified_model"] = {
                    **current_unified,
                    "name": name,
                    "base_url": base_url,
                    "api_key_env": AUTOTEST_OVERRIDE_API_KEY_ENV,
                    "api_key": None,
                    "provider": str(override_unified.get("provider") or "openai").strip() or "openai",
                    "temperature": override_unified.get("temperature", current_unified.get("temperature", 0.1)),
                    "top_p": override_unified.get("top_p", current_unified.get("top_p", 0.9)),
                    "frequency_penalty": override_unified.get("frequency_penalty", current_unified.get("frequency_penalty", 0.5)),
                }

        self._write_sanitized_autotest_config(reports_dir, config)
        override_file = reports_dir / "autotest_config.override.yaml"
        return override_file

    @staticmethod
    def _write_sanitized_autotest_config(reports_dir: Path, config: dict) -> Path:
        """Persist model references only; literal credentials stay in env."""
        reports_dir.mkdir(parents=True, exist_ok=True)
        sanitized = json.loads(json.dumps(config))
        for section_name, default_env in AUTOTEST_MODEL_API_KEY_ENVS.items():
            section = sanitized.get(section_name)
            entries = section if isinstance(section, list) else [section]
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                entry.pop("api_key", None)
                entry.pop("api_key_configured", None)
                entry.pop("api_key_source", None)
                entry["api_key_env"] = str(entry.get("api_key_env") or default_env)
        override_file = reports_dir / "autotest_config.override.yaml"
        with open(override_file, "w", encoding="utf-8") as f:
            yaml.safe_dump(sanitized, f, allow_unicode=True, sort_keys=False)
        return override_file

    @staticmethod
    def _build_autotest_secret_env(model_override: Optional[dict]) -> Dict[str, str]:
        """Build a child-process environment containing resolved model keys."""
        config = get_autotest_config()
        result: Dict[str, str] = {}
        for section_name, default_env in AUTOTEST_MODEL_API_KEY_ENVS.items():
            section = config.get(section_name)
            entries = section if isinstance(section, list) else [section]
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                key = str(entry.get("api_key") or "").strip()
                env_name = str(entry.get("api_key_env") or default_env).strip()
                if key and env_name:
                    result[env_name] = key

        if isinstance(model_override, dict) and model_override:
            unified = model_override.get("unified_model")
            if not isinstance(unified, dict):
                unified = model_override
            key = str(
                unified.get("api_key")
                or os.environ.get("OPENAI_API_KEY")
                or os.environ.get("DASHSCOPE_API_KEY")
                or ""
            ).strip()
            if key:
                result[AUTOTEST_OVERRIDE_API_KEY_ENV] = key
        return result

    def _get_reports_base_dir(self, task_id: str, android_path: str, *, task_output_path: Optional[str] = None) -> Path:
        archived_reports = (
            Path(__file__).resolve().parents[1]
            / "data" / "task_history" / task_id / "outputs" / "test_execution" / "reports"
        )
        if task_output_path:
            # The current task output is authoritative while the task is live.
            # Only fall through to history when no canonical output was given.
            return Path(task_output_path) / "test_execution" / "reports"
        if archived_reports.is_dir():
            return archived_reports
        if android_path:
            p = Path(android_path)
            if p.name == task_id:
                return p / "test_execution" / "reports"
            return p / "test_pipeline_outputs" / task_id / "test_execution" / "reports"
        return Path("data", "test_execution_runs", task_id, "test_execution", "reports")

    def list_reports(self, task_id: str, android_path: str, *, task_output_path: Optional[str] = None) -> List[dict]:
        base_dir = self._get_reports_base_dir(task_id, android_path, task_output_path=task_output_path)
        if not base_dir.exists():
            return []

        exec_record = self._executions.get(task_id)
        running_reports_dir = None
        if exec_record and exec_record.get("status") == "running":
            running_reports_dir = exec_record.get("reports_dir", "")

        result = []
        for d in sorted(base_dir.iterdir(), reverse=True):
            if not d.is_dir():
                continue
            summary = self._load_summary(d)
            cases = self._load_case_results(d)
            review_summary = self._load_review_summary(d)
            review_status = self._load_review_status(d)
            total = (summary or {}).get("total_cases", len(cases))
            pass_count = (summary or {}).get("pass_count", sum(1 for c in cases if c.get("status") == "PASS"))
            fail_count = (summary or {}).get("fail_count", sum(1 for c in cases if c.get("status") == "FAIL"))
            unknown_count = (summary or {}).get("unknown_count", sum(1 for c in cases if c.get("status") not in ("PASS", "FAIL")))
            pass_rate = (summary or {}).get("pass_rate", f"{round(pass_count / total * 100, 2)}%" if total > 0 else "0%")

            explicit_status = str((summary or {}).get("status") or "").lower()
            if running_reports_dir and Path(running_reports_dir).name == d.name:
                status = "running"
            elif explicit_status in {"completed", "failed", "cancelled"}:
                status = explicit_status
            elif summary:
                status = "completed"
            else:
                status = "failed"

            result.append({
                "exec_id": d.name,
                "timestamp": d.name,
                "total_cases": total,
                "pass_count": pass_count,
                "fail_count": fail_count,
                "unknown_count": unknown_count,
                "pass_rate": pass_rate,
                "start_time": (summary or {}).get("start_time"),
                "end_time": (summary or {}).get("end_time"),
                "avg_duration": (summary or {}).get("avg_duration"),
                "category": (summary or {}).get("category", "intent-test"),
                "case_count": len(cases),
                "status": status,
                **self._review_status_fields(d),
            })
        return result

    def _load_case_results(self, reports_dir: Path) -> List[dict]:
        results_file = reports_dir / "task_results.jsonl"
        if not results_file.exists():
            return []
        cases = []
        for line in results_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    cases.append(json.loads(line))
                except Exception:
                    pass
        return cases

    def get_report_detail(self, task_id: str, android_path: str, exec_id: str, *, task_output_path: Optional[str] = None) -> Optional[dict]:
        base_dir = self._get_reports_base_dir(task_id, android_path, task_output_path=task_output_path)
        exec_dir = self._review_execution_dir(base_dir, exec_id)
        if exec_dir is None:
            return None
        summary = self._load_summary(exec_dir)
        cases = self._load_case_results(exec_dir)
        review_summary = self._load_review_summary(exec_dir)
        review_cases = {
            str(item.get("uuid")): item
            for item in (review_summary or {}).get("cases", [])
            if isinstance(item, dict) and item.get("uuid")
        }
        merged_cases = [
            self._merge_review_case(exec_dir, case, review_cases.get(str(case.get("uuid"))))
            for case in cases
        ]
        return {
            "exec_id": exec_id,
            "summary": summary,
            "cases": merged_cases,
            "summary_html_available": (exec_dir / "index.html").is_file(),
            **self._review_status_fields(exec_dir),
        }

    def _resolve_execution_dir(
        self,
        task_id: str,
        android_path: str,
        exec_id: str,
        *,
        task_output_path: Optional[str] = None,
    ) -> Optional[Path]:
        base_dir = self._get_reports_base_dir(task_id, android_path, task_output_path=task_output_path).resolve()
        exec_dir = (base_dir / exec_id).resolve()
        if not exec_dir.is_dir():
            return None
        try:
            exec_dir.relative_to(base_dir)
        except ValueError:
            return None
        return exec_dir

    def get_case_html(self, task_id: str, android_path: str, exec_id: str, case_dir: str, *, task_output_path: Optional[str] = None) -> Optional[str]:
        import re
        base_dir = self._get_reports_base_dir(task_id, android_path, task_output_path=task_output_path)
        exec_dir = self._review_execution_dir(base_dir, exec_id)
        if exec_dir is None:
            return None
        case_path = (exec_dir / case_dir).resolve()
        try:
            case_path.relative_to(exec_dir.resolve())
        except ValueError:
            return None
        html_record = next(
            (case for case in self._load_case_results(exec_dir) if case.get("case_dir") == case_dir),
            None,
        )
        html_path = str(html_record.get("html_path") or "") if html_record else ""
        if html_path:
            recorded_html = (exec_dir / html_path).resolve()
            try:
                recorded_html.relative_to(exec_dir.resolve())
            except ValueError:
                return None
            if recorded_html.is_file():
                return self._rewrite_case_html(recorded_html, case_path)
        if not case_path.exists() or not case_path.is_dir():
            return None
        for root, _dirs, files in os.walk(case_path):
            for f in files:
                if f.endswith(".html"):
                    html_file = Path(root) / f
                    return self._rewrite_case_html(html_file, case_path)
        return None

    @staticmethod
    def _rewrite_case_html(html_file: Path, case_path: Path) -> str:
        content = html_file.read_text(encoding="utf-8", errors="replace")
        rel_dir = html_file.parent.relative_to(case_path)
        rel_dir_str = str(rel_dir).replace("\\", "/")

        def _rewrite_src(match):
            prefix = match.group(1)
            path = match.group(2)
            quote = match.group(3)
            if path.startswith(("http://", "https://", "/", "data:", "//")):
                return match.group(0)
            if rel_dir_str and rel_dir_str != ".":
                new_path = f"asset?p={rel_dir_str}/{path}"
            else:
                new_path = f"asset?p={path}"
            return f"{prefix}{new_path}{quote}"

        return re.sub(r"(src=[\"'])([^\"']+)([\"'])", _rewrite_src, content)

    @staticmethod
    def _rewrite_summary_html(html_file: Path, exec_dir: Path) -> str:
        content = html_file.read_text(encoding="utf-8", errors="replace")
        rel_dir = html_file.parent.relative_to(exec_dir)
        rel_dir_str = str(rel_dir).replace("\\", "/")

        def _rewrite_src(match):
            prefix = match.group(1)
            path = match.group(2)
            quote_char = match.group(3)
            if path.startswith(("http://", "https://", "/", "data:", "//")):
                return match.group(0)
            relative_path = f"{rel_dir_str}/{path}" if rel_dir_str and rel_dir_str != "." else path
            return f"{prefix}asset?p={quote(relative_path, safe='/')}{quote_char}"

        def _rewrite_href(match):
            prefix = match.group(1)
            path = match.group(2)
            quote_char = match.group(3)
            if path.startswith(("http://", "https://", "/", "data:", "//", "#", "mailto:")):
                return match.group(0)
            try:
                target = (html_file.parent / path).resolve()
                relative_target = target.relative_to(exec_dir.resolve())
            except (OSError, ValueError):
                return match.group(0)
            if target == html_file.resolve() or not relative_target or target.suffix.lower() != ".html":
                return match.group(0)
            case_dir = relative_target.parts[0]
            return f"{prefix}../cases/{quote(case_dir, safe='')}/html{quote_char}"

        content = re.sub(r"(src=[\"'])([^\"']+)([\"'])", _rewrite_src, content)
        return re.sub(r"(href=[\"'])([^\"']+)([\"'])", _rewrite_href, content)

    def get_summary_html(self, task_id: str, android_path: str, exec_id: str, *, task_output_path: Optional[str] = None) -> Optional[str]:
        exec_dir = self._resolve_execution_dir(task_id, android_path, exec_id, task_output_path=task_output_path)
        if exec_dir is None:
            return None
        summary_file = exec_dir / "index.html"
        if not summary_file.is_file():
            return None
        return self._rewrite_summary_html(summary_file, exec_dir)

    @staticmethod
    def _asset_response(asset: Path) -> tuple[bytes, str]:
        mime_map = {
            ".jpeg": "image/jpeg",
            ".jpg": "image/jpeg",
            ".png": "image/png",
            ".gif": "image/gif",
            ".webp": "image/webp",
            ".svg": "image/svg+xml",
            ".css": "text/css",
            ".js": "application/javascript",
        }
        mime = mime_map.get(asset.suffix.lower(), "application/octet-stream")
        return asset.read_bytes(), mime

    def get_summary_asset(self, task_id: str, android_path: str, exec_id: str, asset_path: str, *, task_output_path: Optional[str] = None) -> tuple[bytes, str] | None:
        exec_dir = self._resolve_execution_dir(task_id, android_path, exec_id, task_output_path=task_output_path)
        if exec_dir is None:
            return None
        asset = (exec_dir / asset_path).resolve()
        try:
            asset.relative_to(exec_dir)
        except ValueError:
            return None
        if not asset.exists() or not asset.is_file():
            return None
        return self._asset_response(asset)

    def get_case_asset(self, task_id: str, android_path: str, exec_id: str, case_dir: str, asset_path: str, *, task_output_path: Optional[str] = None) -> tuple[bytes, str] | None:
        base_dir = self._get_reports_base_dir(task_id, android_path, task_output_path=task_output_path)
        exec_dir = self._review_execution_dir(base_dir, exec_id)
        if exec_dir is None:
            return None
        case_path = (exec_dir / case_dir).resolve()
        try:
            case_path.relative_to(exec_dir.resolve())
        except ValueError:
            return None
        if not case_path.exists() or not case_path.is_dir():
            return None
        if not isinstance(asset_path, str) or not asset_path.strip() or Path(asset_path).is_absolute():
            return None
        asset = (case_path / asset_path).resolve()
        try:
            asset.relative_to(case_path.resolve())
        except ValueError:
            return None
        if not asset.exists() or not asset.is_file():
            return None
        ext = asset.suffix.lower()
        mime_map = {
            ".jpeg": "image/jpeg",
            ".jpg": "image/jpeg",
            ".png": "image/png",
            ".gif": "image/gif",
            ".webp": "image/webp",
            ".svg": "image/svg+xml",
            ".css": "text/css",
            ".js": "application/javascript",
        }
        mime = mime_map.get(ext, "application/octet-stream")
        return asset.read_bytes(), mime

    def get_review_artifact(
        self,
        task_id: str,
        android_path: str,
        exec_id: str,
        artifact_path: str,
        *,
        task_output_path: Optional[str] = None,
    ) -> tuple[bytes, str] | None:
        """Read one review artifact while keeping the review root isolated."""
        base_dir = self._get_reports_base_dir(
            task_id, android_path, task_output_path=task_output_path
        )
        exec_dir = self._review_execution_dir(base_dir, exec_id)
        if exec_dir is None:
            return None
        relative = self._review_relative_path(exec_dir, artifact_path)
        if not relative:
            return None
        artifact = (exec_dir / relative).resolve()
        review_root = (exec_dir / "review").resolve()
        try:
            artifact.relative_to(review_root)
        except ValueError:
            return None
        if not artifact.is_file():
            return None
        media_types = {
            ".json": "application/json; charset=utf-8",
            ".md": "text/markdown; charset=utf-8",
            ".txt": "text/plain; charset=utf-8",
        }
        return artifact.read_bytes(), media_types.get(
            artifact.suffix.lower(), "application/octet-stream"
        )

    @staticmethod
    def _case_execution_dir(exec_dir: Path, case_dir: str) -> Optional[Path]:
        """Resolve a case directory without allowing execution-root escape."""
        if not isinstance(case_dir, str) or not case_dir.strip():
            return None
        relative = Path(case_dir)
        if relative.is_absolute():
            return None
        root = exec_dir.resolve()
        candidate = (root / relative).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            return None
        return candidate if candidate.is_dir() else None
