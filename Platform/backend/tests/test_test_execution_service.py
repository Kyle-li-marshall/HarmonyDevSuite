from __future__ import annotations

import sys
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from unittest.mock import AsyncMock


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from routes.tasks import cancel_task as cancel_task_route
from services.test_execution_service import TestExecutionService, resolve_autotest_python
from services.hdc_service import HdcResolution


class TestExecutionServicePythonTests(unittest.TestCase):
    def test_completed_process_with_failed_report_exposes_functional_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            reports = Path(tmp)
            (reports / "task_results.jsonl").write_text(
                json.dumps({"uuid": "INT001", "status": "FAIL"}) + "\n",
                encoding="utf-8",
            )
            result = TestExecutionService()._evaluate_completed_execution(reports, 0)

        self.assertEqual("FUNCTIONAL_FAILURE", result.status)
        self.assertEqual(["INT001"], result.failed_case_ids)

    @patch("services.test_execution_service.resolve_hdc")
    def test_find_hdc_path_uses_shared_resolver(self, resolver):
        resolver.return_value = HdcResolution(Path("/deveco/sdk/hdc"), "deveco")
        self.assertEqual("/deveco/sdk/hdc", TestExecutionService()._find_hdc_path())

    def test_resolve_autotest_python_prefers_local_venv(self):
        with tempfile.TemporaryDirectory() as tmp:
            autotest_dir = Path(tmp) / "AutoTestAgent-master"
            venv_python = autotest_dir / ".venv" / "bin" / "python"
            venv_python.parent.mkdir(parents=True)
            venv_python.write_text("#!/usr/bin/env python\n", encoding="utf-8")

            self.assertEqual(venv_python, resolve_autotest_python(autotest_dir))

    def test_resolve_autotest_python_falls_back_to_current_interpreter(self):
        with tempfile.TemporaryDirectory() as tmp:
            autotest_dir = Path(tmp) / "AutoTestAgent-master"
            autotest_dir.mkdir()

            self.assertEqual(Path(sys.executable), resolve_autotest_python(autotest_dir))

    def test_find_intents_prefers_current_task_canonical_kmp_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            canonical = (
                target
                / "test_pipeline_outputs"
                / "task-current"
                / ".a2c"
                / "kmp-migration"
                / "testcase-gen"
                / "test_intents.json"
            )
            canonical.parent.mkdir(parents=True)
            canonical.write_text('{"independent_intents":[]}', encoding="utf-8")

            found = TestExecutionService()._find_intents_file(
                "task-current", str(target)
            )

        self.assertEqual(canonical, found)

    def test_find_intents_never_reuses_another_task_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            stale = (
                target
                / "test_pipeline_outputs"
                / "task-old"
                / "testcase_design"
                / "test_intents.json"
            )
            stale.parent.mkdir(parents=True)
            stale.write_text('{"independent_intents":[]}', encoding="utf-8")

            found = TestExecutionService()._find_intents_file(
                "task-current", str(target)
            )

        self.assertIsNone(found)


class FakeProcess:
    pid = 12345
    returncode = None

    def __init__(self):
        self.terminated_directly = False

    def terminate(self):
        self.terminated_directly = True


class RecordingTestExecutionService(TestExecutionService):
    def __init__(self):
        super().__init__()
        self.terminated_process = None

    async def _terminate_process_tree(self, proc, timeout_seconds: float = 3.0):
        self.terminated_process = proc


class TestExecutionServiceCancelTests(unittest.IsolatedAsyncioTestCase):
    def test_subprocess_session_kwargs_isolates_unix_process_group(self):
        kwargs = TestExecutionService._subprocess_session_kwargs()
        if sys.platform == "win32":
            self.assertEqual(
                {
                    "creationflags": getattr(
                        subprocess,
                        "CREATE_NEW_PROCESS_GROUP",
                        0,
                    )
                },
                kwargs,
            )
        else:
            self.assertEqual({"start_new_session": True}, kwargs)

    async def test_cancel_execution_terminates_process_tree_not_only_parent(self):
        service = RecordingTestExecutionService()
        proc = FakeProcess()
        service._executions = {
            "task-a": {
                "task_id": "task-a",
                "status": "running",
                "process": proc,
                "ended_at": None,
            }
        }

        result = await service.cancel_execution("task-a")

        self.assertTrue(result)
        self.assertIs(proc, service.terminated_process)
        self.assertFalse(proc.terminated_directly)
        self.assertTrue(service._executions["task-a"]["cancel_requested"])
        self.assertEqual("cancelled", service._executions["task-a"]["status"])

    async def test_task_cancel_route_also_cancels_running_test_execution(self):
        ps = AsyncMock()
        tes = AsyncMock()
        tes.cancel_execution.return_value = True

        result = await cancel_task_route("task-a", ps=ps, tes=tes)

        tes.cancel_execution.assert_awaited_once_with("task-a")
        ps.cancel_task.assert_awaited_once_with("task-a")
        self.assertEqual({"status": "cancelled", "task_id": "task-a", "test_execution_cancelled": True}, result)


if __name__ == "__main__":
    unittest.main()
