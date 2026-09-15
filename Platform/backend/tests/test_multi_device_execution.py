"""多设备协同执行的契约测试。

覆盖：
- ``_resolve_devices`` 优先级（多设备列表 > 单设备 override > 自动探测）、清洗与去重
- ``start_execution_from_testcases`` / ``start_execution`` 将 devices 写入 exec_record
- ``_run_batch`` 命令构建：多设备 ``--devices``、单设备 ``--device``、无设备省略
- ``TaskRequest.device_sns`` → ``TaskExecution.device_sns`` 透传
"""

import asyncio
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.models import Pipeline, TaskExecution, TaskRequest  # noqa: E402


class ResolveDevicesTests(unittest.TestCase):
    def _service(self):
        from services.test_execution_service import TestExecutionService

        return TestExecutionService()

    def test_multi_list_takes_priority(self):
        tes = self._service()
        devices = tes._resolve_devices("sn-single", ["sn-a", "sn-b"])
        self.assertEqual(devices, ["sn-a", "sn-b"])

    def test_single_override_used_when_no_list(self):
        tes = self._service()
        with patch.object(tes, "_detect_hdc_device", return_value="sn-auto"):
            devices = tes._resolve_devices("sn-single", None)
        self.assertEqual(devices, ["sn-single"])

    def test_blank_entries_ignored(self):
        tes = self._service()
        devices = tes._resolve_devices(None, ["sn-a", "  ", "", "sn-b "])
        self.assertEqual(devices, ["sn-a", "sn-b"])

    def test_duplicates_removed_order_preserved(self):
        tes = self._service()
        devices = tes._resolve_devices(None, ["sn-b", "sn-a", "sn-b"])
        self.assertEqual(devices, ["sn-b", "sn-a"])

    def test_falls_back_to_detection(self):
        tes = self._service()
        with patch.object(tes, "_detect_hdc_device", return_value="sn-auto"):
            devices = tes._resolve_devices(None, None)
        self.assertEqual(devices, ["sn-auto"])

    def test_empty_when_nothing_resolves(self):
        tes = self._service()
        with patch.object(tes, "_detect_hdc_device", return_value=""):
            devices = tes._resolve_devices(None, [])
        self.assertEqual(devices, [])


class StartExecutionRecordsDevicesTests(unittest.TestCase):
    def _mock_run_batch(self):
        async def _mock(self_inner, task_id, *args, **kwargs):
            rec = self_inner._executions.get(task_id, {})
            rec["status"] = "completed"
            rec["ended_at"] = datetime.now().isoformat()
            ev = self_inner._completion_events.get(task_id)
            if ev:
                ev.set()

        return _mock

    def test_from_testcases_records_multi_devices(self):
        from services.test_execution_service import TestExecutionService

        with tempfile.TemporaryDirectory() as tmp:
            tes = TestExecutionService()
            canonical = Path(tmp) / "canonical"
            canonical.mkdir(parents=True)
            tid = "task-md-1"

            async def _run():
                with patch.object(TestExecutionService, "_run_batch", self._mock_run_batch()):
                    return await tes.start_execution_from_testcases(
                        task_id=tid,
                        android_path=str(Path(tmp) / "android"),
                        single_test_case="用户A拨打用户B，B接听后通话10秒",
                        task_output_path=str(canonical),
                        device_sns_override=["sn-a", "sn-b"],
                    )

            result = asyncio.run(_run())
            self.assertEqual(result["status"], "started")
            rec = tes._executions[tid]
            self.assertEqual(rec["devices"], ["sn-a", "sn-b"])
            self.assertEqual(rec["device_sn"], "sn-a")  # backward-compatible first device
            tes._executions.pop(tid, None)
            tes._completion_events.pop(tid, None)

    def test_from_testcases_single_sn_still_works(self):
        from services.test_execution_service import TestExecutionService

        with tempfile.TemporaryDirectory() as tmp:
            tes = TestExecutionService()
            canonical = Path(tmp) / "canonical"
            canonical.mkdir(parents=True)
            tid = "task-md-2"

            async def _run():
                with patch.object(TestExecutionService, "_run_batch", self._mock_run_batch()):
                    return await tes.start_execution_from_testcases(
                        task_id=tid,
                        android_path=str(Path(tmp) / "android"),
                        single_test_case="打开应用检查登录",
                        task_output_path=str(canonical),
                        device_sn_override="sn-only",
                    )

            asyncio.run(_run())
            rec = tes._executions[tid]
            self.assertEqual(rec["devices"], ["sn-only"])
            self.assertEqual(rec["device_sn"], "sn-only")
            tes._executions.pop(tid, None)
            tes._completion_events.pop(tid, None)


class RunBatchCommandTests(unittest.TestCase):
    """build_batch_cmd 的命令构建（--devices / --device）。"""

    def _cmd(self, devices, override=None):
        from services.test_execution_service import build_batch_cmd

        return build_batch_cmd(
            Path("python.exe"),
            Path("reports"),
            Path("testcases.jsonl"),
            devices,
            override,
        )

    def test_multi_devices_flag(self):
        cmd = self._cmd(["sn-a", "sn-b"])
        self.assertIn("--devices", cmd)
        self.assertEqual(cmd[cmd.index("--devices") + 1], "sn-a,sn-b")
        self.assertNotIn("--device", cmd)

    def test_single_device_flag(self):
        cmd = self._cmd(["sn-only"])
        self.assertIn("--device", cmd)
        self.assertEqual(cmd[cmd.index("--device") + 1], "sn-only")
        self.assertNotIn("--devices", cmd)

    def test_no_device_omits_flags(self):
        cmd = self._cmd([])
        self.assertNotIn("--device", cmd)
        self.assertNotIn("--devices", cmd)

    def test_override_config_appended(self):
        cmd = self._cmd(["sn-a", "sn-b"], override=Path("override.yaml"))
        self.assertEqual(cmd[cmd.index("--config") + 1], "override.yaml")


class TaskRequestPassthroughTests(unittest.TestCase):
    def test_task_request_accepts_device_sns(self):
        request = TaskRequest(
            scenario_id="e2e-test-execution",
            android_project_path="/a",
            target_project_path="/b",
            coding_agent_type="opencode",
            device_sns=["sn-a", "sn-b"],
        )
        self.assertEqual(request.device_sns, ["sn-a", "sn-b"])
        self.assertIsNone(request.device_sn)

    def test_task_execution_defaults_none(self):
        task = TaskExecution(
            id="t1",
            pipeline=Pipeline(),
            android_project_path="/a",
            target_project_path="/b",
        )
        self.assertIsNone(task.device_sns)
        self.assertIsNone(task.device_sn)

    def test_task_execution_roundtrip_device_sns(self):
        task = TaskExecution(
            id="t2",
            pipeline=Pipeline(),
            android_project_path="/a",
            target_project_path="/b",
            device_sns=["sn-a", "sn-b"],
        )
        self.assertEqual(task.device_sns, ["sn-a", "sn-b"])


if __name__ == "__main__":
    unittest.main()
