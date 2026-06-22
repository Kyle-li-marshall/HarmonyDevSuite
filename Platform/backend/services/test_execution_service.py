from __future__ import annotations
import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from services.intent_to_testcase import convert_intents_to_testcases, get_intents_summary


SUBAGENTS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "SubAgents"
AUTOTEST_DIR = SUBAGENTS_DIR / "AutoTestAgent-master"
AUTOTEST_WORK_DIR = AUTOTEST_DIR / "AutoTest"


class TestExecutionService:
    _executions: dict[str, dict] = {}

    def __init__(self):
        pass

    def get_intents(self, task_id: str, android_path: str) -> dict:
        intents_path = self._find_intents_file(task_id, android_path)
        if not intents_path:
            raise FileNotFoundError("test_intents.json not found")
        return get_intents_summary(intents_path)

    async def start_execution(
        self,
        task_id: str,
        android_path: str,
        selected_ids: list[str] | None = None,
        broadcast_ws=None,
        pipeline_service=None,
    ) -> dict:
        if task_id in self._executions and self._executions[task_id].get("status") == "running":
            raise RuntimeError(f"Task {task_id} already has a running execution")

        intents_path = self._find_intents_file(task_id, android_path)
        if not intents_path:
            raise FileNotFoundError("test_intents.json not found")

        task_output_dir = Path(android_path) / "test_pipeline_outputs" / task_id
        testcases_dir = task_output_dir / "test_execution"
        testcases_dir.mkdir(parents=True, exist_ok=True)
        testcases_file = testcases_dir / "testcases.jsonl"
        reports_dir = testcases_dir / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)

        stats = convert_intents_to_testcases(intents_path, testcases_file, selected_ids)
        if stats["total"] == 0:
            raise ValueError("No test cases to execute after filtering")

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
            "progress": {"executed": 0, "pass": 0, "fail": 0, "unknown": 0},
            "stdout_lines": [],
        }
        self._executions[task_id] = exec_record

        if pipeline_service:
            await pipeline_service.activate_node_by_id(task_id, "test-execution")

        asyncio.create_task(
            self._run_batch(task_id, testcases_file, reports_dir, broadcast_ws, pipeline_service)
        )

        return {"status": "started", "total_cases": stats["total"], "stats": stats}

    async def _run_batch(
        self,
        task_id: str,
        testcases_file: Path,
        reports_dir: Path,
        broadcast_ws=None,
        pipeline_service=None,
    ):
        exec_record = self._executions[task_id]

        if not AUTOTEST_WORK_DIR.exists():
            exec_record["status"] = "failed"
            exec_record["ended_at"] = datetime.now().isoformat()
            err = f"AutoTest work directory not found: {AUTOTEST_WORK_DIR}"
            exec_record["stdout_lines"].append(f"[ERROR] {err}")
            if pipeline_service:
                await pipeline_service.write_node_stdout(task_id, "test-execution", f"[ERROR] {err}")
                await pipeline_service.complete_node_by_id(task_id, "test-execution", "failed", err)
            if broadcast_ws:
                await broadcast_ws(task_id, {"type": "test_execution_error", "task_id": task_id, "error": err})
            return

        cmd = [
            sys.executable,
            str(AUTOTEST_WORK_DIR / "batch.py"),
            "--task-dir", str(reports_dir),
            "--testcases", str(testcases_file),
            "--category", "intent-test",
            "--work-dir", str(AUTOTEST_WORK_DIR),
        ]

        env = os.environ.copy()
        env["PYTHONPATH"] = str(AUTOTEST_DIR) + os.pathsep + env.get("PYTHONPATH", "")

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                cwd=str(AUTOTEST_WORK_DIR),
                env=env,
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

            while True:
                line = await proc.stdout.readline()
                if not line:
                    break
                text = line.decode("utf-8", errors="replace").rstrip()
                if text:
                    exec_record["stdout_lines"].append(text)
                    self._parse_progress(text, exec_record)
                    if pipeline_service:
                        await pipeline_service.write_node_stdout(task_id, "test-execution", text)
                    if broadcast_ws:
                        await broadcast_ws(task_id, {
                            "type": "test_execution_progress",
                            "task_id": task_id,
                            "line": text,
                            "progress": exec_record["progress"],
                        })

            returncode = await proc.wait()
            exec_record["status"] = "completed" if returncode == 0 else "failed"
            exec_record["ended_at"] = datetime.now().isoformat()
            exec_record["return_code"] = returncode

            summary = self._load_summary(reports_dir)
            exec_record["summary"] = summary

            if pipeline_service:
                node_status = "completed" if returncode == 0 else "failed"
                await pipeline_service.complete_node_by_id(task_id, "test-execution", node_status)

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
                    if sys.platform == "win32":
                        await asyncio.create_subprocess_exec(
                            "taskkill", "/F", "/T", "/PID", str(proc.pid),
                            stdout=asyncio.subprocess.DEVNULL,
                            stderr=asyncio.subprocess.DEVNULL,
                        )
                    else:
                        proc.terminate()
                except Exception:
                    pass
            if pipeline_service:
                await pipeline_service.complete_node_by_id(task_id, "test-execution", "failed", "cancelled")
            if broadcast_ws:
                await broadcast_ws(task_id, {"type": "test_execution_cancelled", "task_id": task_id})

        except Exception as e:
            exec_record["status"] = "failed"
            exec_record["ended_at"] = datetime.now().isoformat()
            exec_record["stdout_lines"].append(f"[ERROR] {str(e)}")
            if pipeline_service:
                await pipeline_service.write_node_stdout(task_id, "test-execution", f"[ERROR] {str(e)}")
                await pipeline_service.complete_node_by_id(task_id, "test-execution", "failed", str(e))
            if broadcast_ws:
                await broadcast_ws(task_id, {"type": "test_execution_error", "task_id": task_id, "error": str(e)})

    async def cancel_execution(self, task_id: str) -> bool:
        exec_record = self._executions.get(task_id)
        if not exec_record or exec_record["status"] != "running":
            return False
        proc = exec_record.get("process")
        if proc and proc.returncode is None:
            if sys.platform == "win32":
                await asyncio.create_subprocess_exec(
                    "taskkill", "/F", "/T", "/PID", str(proc.pid),
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
            else:
                proc.terminate()
        exec_record["status"] = "cancelled"
        exec_record["ended_at"] = datetime.now().isoformat()
        return True

    def get_execution_status(self, task_id: str) -> dict | None:
        exec_record = self._executions.get(task_id)
        if not exec_record:
            return None
        return {
            "task_id": task_id,
            "status": exec_record["status"],
            "total_cases": exec_record["total_cases"],
            "progress": exec_record["progress"],
            "started_at": exec_record["started_at"],
            "ended_at": exec_record["ended_at"],
            "summary": exec_record.get("summary"),
            "reports_dir": exec_record.get("reports_dir"),
        }

    def get_execution_stdout(self, task_id: str) -> list[str]:
        exec_record = self._executions.get(task_id)
        if not exec_record:
            return []
        return exec_record["stdout_lines"]

    def _find_intents_file(self, task_id: str, android_path: str) -> Path | None:
        android = Path(android_path)
        task_dir = android / "test_pipeline_outputs" / task_id / "source_analysis"
        legacy_dir = android / "test_pipeline_outputs" / "source_analysis"
        for p in [task_dir / "test_intents.json", legacy_dir / "test_intents.json"]:
            if p.exists():
                return p
        outputs_dir = android / "test_pipeline_outputs"
        if outputs_dir.exists():
            for d in sorted(outputs_dir.iterdir(), reverse=True):
                candidate = d / "source_analysis" / "test_intents.json"
                if candidate.exists():
                    return candidate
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

    def _load_summary(self, reports_dir: Path) -> dict | None:
        summary_file = reports_dir / "summary.json"
        if summary_file.exists():
            try:
                return json.loads(summary_file.read_text(encoding="utf-8"))
            except Exception:
                pass
        return None
