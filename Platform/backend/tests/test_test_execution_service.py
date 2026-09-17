from __future__ import annotations

import sys
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from unittest.mock import AsyncMock

import yaml


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from routes.tasks import cancel_task as cancel_task_route
from services.test_execution_service import TestExecutionService, resolve_autotest_python
from tools.hdc import HdcResolution


class TestExecutionServicePythonTests(unittest.TestCase):
    def _make_execution_report(self, tmp, records=None):
        reports_dir = Path(tmp) / "task-output" / "test_execution" / "reports"
        exec_dir = reports_dir / "exec-1"
        case_dir = exec_dir / "case"
        case_dir.mkdir(parents=True)
        if records is not None:
            (exec_dir / "task_results.jsonl").write_text(
                "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
                encoding="utf-8",
            )
        return reports_dir, exec_dir, case_dir

    def test_builds_markdown_batch_cases_with_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "testcases.jsonl"
            markdown = (
                "## 用例描述：会员only顶部提示文案\n\n"
                "测试步骤：\n1、启动腾讯视频\n预期结果：显示会员提示\n\n"
                "---\n\n"
                "## 用例描述：包月单点顶部提示文案\n\n"
                "测试步骤：\n1、启动腾讯视频\n预期结果：显示包月提示\n"
            )

            stats = TestExecutionService()._build_testcases_from_input(
                None,
                markdown,
                output,
            )
            with output.open(encoding="utf-8") as file:
                cases = [json.loads(line) for line in file if line.strip()]

        self.assertEqual(stats["total"], 2)
        self.assertEqual(
            [case["case_name"] for case in cases],
            ["会员only顶部提示文案", "包月单点顶部提示文案"],
        )
        self.assertIn("预期结果：显示会员提示", cases[0]["test_steps"])
        self.assertIn("预期结果：显示包月提示", cases[1]["test_steps"])

    def test_builds_plain_batch_cases_one_per_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "testcases.jsonl"

            stats = TestExecutionService()._build_testcases_from_input(
                None,
                "case one\ncase two\n\n",
                output,
            )
            with output.open(encoding="utf-8") as file:
                cases = [json.loads(line) for line in file if line.strip()]

        self.assertEqual(stats["total"], 2)
        self.assertEqual(
            [case["test_steps"] for case in cases],
            ["case one", "case two"],
        )

    def test_get_case_html_uses_recorded_html_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir, _exec_dir, case_dir = self._make_execution_report(
                tmp,
                records=[
                    {
                        "case_dir": "case",
                        "html_path": "case/recorded/report.html",
                    }
                ],
            )
            recorded = case_dir / "recorded" / "report.html"
            recorded.parent.mkdir()
            recorded.write_text('<img src="image.png">recorded', encoding="utf-8")
            other = case_dir / "other.html"
            other.write_text("other", encoding="utf-8")

            html = TestExecutionService().get_case_html(
                "task-a",
                "",
                "exec-1",
                "case",
                task_output_path=str(Path(tmp) / "task-output"),
            )

        self.assertIn("asset?p=recorded/image.png", html)
        self.assertIn("recorded", html)

    def test_get_case_html_falls_back_to_recursive_html_search_for_legacy_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._make_execution_report(tmp)
            case_dir = Path(tmp) / "task-output" / "test_execution" / "reports" / "exec-1" / "case"
            legacy = case_dir / "nested" / "legacy.html"
            legacy.parent.mkdir()
            legacy.write_text("legacy report", encoding="utf-8")

            html = TestExecutionService().get_case_html(
                "task-a",
                "",
                "exec-1",
                "case",
                task_output_path=str(Path(tmp) / "task-output"),
            )

        self.assertIn("legacy report", html)

    def test_get_case_html_rejects_escape_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir, _exec_dir, _case_dir = self._make_execution_report(
                tmp,
                records=[{"case_dir": "../escaped", "html_path": "../escaped.html"}],
            )
            escaped_html = reports_dir / "escaped.html"
            escaped_html.write_text("escaped", encoding="utf-8")

            html = TestExecutionService().get_case_html(
                "task-a",
                "",
                "exec-1",
                "../escaped",
                task_output_path=str(Path(tmp) / "task-output"),
            )

        self.assertIsNone(html)

    def test_get_case_html_rejects_recorded_path_outside_execution_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir, _exec_dir, case_dir = self._make_execution_report(
                tmp,
                records=[{"case_dir": "case", "html_path": "../escaped.html"}],
            )
            escaped_html = reports_dir / "escaped.html"
            escaped_html.write_text("escaped", encoding="utf-8")

            html = TestExecutionService().get_case_html(
                "task-a",
                "",
                "exec-1",
                "case",
                task_output_path=str(Path(tmp) / "task-output"),
            )

        self.assertIsNone(html)

    def test_report_detail_exposes_and_serves_summary_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            _reports_dir, exec_dir, case_dir = self._make_execution_report(tmp)
            report = case_dir / "2026" / "report.html"
            report.parent.mkdir()
            report.write_text("case report", encoding="utf-8")
            chart = case_dir / "chart.png"
            chart.write_bytes(b"chart")
            (exec_dir / "index.html").write_text(
                '<a href="./case/2026/report.html">case</a>'
                '<img src="case/chart.png">',
                encoding="utf-8",
            )

            service = TestExecutionService()
            detail = service.get_report_detail(
                "task-a",
                "",
                "exec-1",
                task_output_path=str(Path(tmp) / "task-output"),
            )
            html = service.get_summary_html(
                "task-a",
                "",
                "exec-1",
                task_output_path=str(Path(tmp) / "task-output"),
            )
            asset = service.get_summary_asset(
                "task-a",
                "",
                "exec-1",
                "case/chart.png",
                task_output_path=str(Path(tmp) / "task-output"),
            )

        self.assertTrue(detail["summary_html_available"])
        self.assertIn('../cases/case/html', html)
        self.assertIn('asset?p=case/chart.png', html)
        self.assertEqual(asset, (b"chart", "image/png"))

    def test_summary_html_rejects_execution_directory_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            _reports_dir, _exec_dir, _case_dir = self._make_execution_report(tmp)
            escaped = Path(tmp) / "escaped"
            escaped.mkdir()
            (escaped / "index.html").write_text("escaped", encoding="utf-8")

            html = TestExecutionService().get_summary_html(
                "task-a",
                "",
                "../escaped",
                task_output_path=str(Path(tmp) / "task-output"),
            )

        self.assertIsNone(html)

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
        self.assertEqual(
            str(Path("/deveco/sdk/hdc")),
            TestExecutionService()._find_hdc_path(),
        )

    def test_resolve_autotest_python_prefers_local_venv(self):
        with tempfile.TemporaryDirectory() as tmp:
            autotest_dir = Path(tmp) / "AutoTestAgent-master"
            if sys.platform == "win32":
                venv_python = autotest_dir / ".venv" / "Scripts" / "python.exe"
            else:
                venv_python = autotest_dir / ".venv" / "bin" / "python"
            venv_python.parent.mkdir(parents=True)
            venv_python.write_text("#!/usr/bin/env python\n", encoding="utf-8")

            self.assertEqual(venv_python, resolve_autotest_python(autotest_dir))

    def test_resolve_autotest_python_falls_back_to_current_interpreter(self):
        with tempfile.TemporaryDirectory() as tmp:
            autotest_dir = Path(tmp) / "AutoTestAgent-master"
            autotest_dir.mkdir()

            self.assertEqual(Path(sys.executable), resolve_autotest_python(autotest_dir))

    def test_autotest_override_includes_verify_model_api_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir = Path(tmp) / "reports"
            reports_dir.mkdir()
            config = {
                "agent_mode": "single",
                "verify_model": {
                    "name": "verify-model",
                    "base_url": "https://example.test/v1",
                    "api_key": "verify-secret",
                    "video_enable": True,
                },
            }

            with patch(
                "services.test_execution_service.get_autotest_config",
                return_value=config,
            ):
                override_file = TestExecutionService()._write_autotest_config_override(
                    reports_dir,
                    None,
                )

            with open(override_file, encoding="utf-8") as f:
                override = yaml.safe_load(f)

        self.assertEqual("verify-secret", override["verify_model"]["api_key"])
        self.assertTrue(override["verify_model"]["video_enable"])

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
