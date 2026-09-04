from __future__ import annotations

import sys
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from unittest.mock import AsyncMock
from types import SimpleNamespace
import yaml


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from routes.tasks import cancel_task as cancel_task_route
from services.test_execution_service import (
    TestExecutionService,
    resolve_autotest_batch_script,
    resolve_autotest_python,
)
from tools.hdc import HdcResolution


class TestExecutionServicePythonTests(unittest.TestCase):
    def test_result_review_cli_args_are_explicit_for_both_modes(self):
        service = TestExecutionService()
        self.assertEqual(
            ["--enable-result-review"],
            service._result_review_cli_args(True),
        )
        self.assertEqual(
            ["--disable-result-review"],
            service._result_review_cli_args(False),
        )

    def test_override_config_does_not_persist_api_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir = Path(tmp) / "reports"
            with patch(
                "services.test_execution_service.get_autotest_config",
                return_value={
                    "unified_model": {
                        "name": "configured",
                        "base_url": "https://example.test/v1",
                        "api_key": "do-not-persist",
                        "api_key_env": "AUTOTEST_UNIFIED_MODEL_API_KEY",
                    },
                },
            ):
                service = TestExecutionService()
                override = service._write_autotest_config_override(
                    reports_dir,
                    {"unified_model": {
                        "name": "override",
                        "base_url": "https://example.test/v1",
                        "api_key": "override-do-not-persist",
                    }},
                )

            payload = yaml.safe_load(override.read_text(encoding="utf-8"))
            serialized = override.read_text(encoding="utf-8")
            self.assertNotIn("do-not-persist", serialized)
            self.assertNotIn("override-do-not-persist", serialized)
            self.assertNotIn("api_key", payload["unified_model"])
            self.assertEqual(
                "HARMONY_SUITE_AUTOTEST_OVERRIDE_API_KEY",
                payload["unified_model"]["api_key_env"],
            )

    def test_execution_record_keeps_result_review_setting(self):
        async def _mock_run_batch(self_inner, task_id, *args, **kwargs):
            record = self_inner._executions[task_id]
            record["status"] = "completed"
            event = self_inner._completion_events[task_id]
            event.set()

        with tempfile.TemporaryDirectory() as tmp:
            intents = Path(tmp) / "testcase-gen" / "test_intents.json"
            intents.parent.mkdir(parents=True)
            intents.write_text(
                json.dumps({"independent_intents": [{"id": "case-1", "steps": "open"}]}),
                encoding="utf-8",
            )
            service = TestExecutionService()
            with patch.object(TestExecutionService, "_run_batch", _mock_run_batch):
                result = __import__("asyncio").run(
                    service.start_execution(
                        "task-review-setting",
                        tmp,
                        task_output_path=tmp,
                        enable_result_review=False,
                    )
                )
            self.assertEqual("started", result["status"])
            self.assertFalse(service._executions["task-review-setting"]["enable_result_review"])
    def test_display_reason_preserves_original_failure_before_review_reason(self):
        service = TestExecutionService()
        self.assertEqual(
            "AutoTest失败",
            service._display_reason({
                "status": "FAIL",
                "reason": "AutoTest失败",
                "review_reason": "审查观察",
            }),
        )

    def test_display_reason_uses_review_observation_when_original_reason_is_empty(self):
        service = TestExecutionService()
        self.assertEqual(
            "审查观察",
            service._display_reason({
                "status": "FAIL",
                "reason": "",
                "root_cause": {"observation": "审查观察"},
            }),
        )

    def test_report_detail_merges_review_metadata_without_replacing_raw_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_root = Path(tmp) / "task-output"
            report_root = output_root / "test_execution" / "reports" / "run-1"
            report_root.mkdir(parents=True)
            (report_root / "task_results.jsonl").write_text(
                json.dumps({
                    "exec_index": 1,
                    "uuid": "case-1",
                    "case_name": "登录",
                    "status": "FAIL",
                    "reason": "设备断开",
                    "report_dir": str(report_root / "case-1"),
                }, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            (report_root / "review").mkdir()
            (report_root / "review" / "review-summary.json").write_text(
                json.dumps({
                    "review_status": "completed",
                    "cases": [{
                        "uuid": "case-1",
                        "review_status": "completed",
                        "review_signal": "real_fail_signal",
                        "root_cause": {"observation": "服务端返回错误"},
                        "evidence_package_path": "review/evidence-packages/case-1.json",
                    }],
                }, ensure_ascii=False),
                encoding="utf-8",
            )

            detail = TestExecutionService().get_report_detail(
                "task-1", "", "run-1", task_output_path=str(output_root)
            )

        self.assertIsNotNone(detail)
        case = detail["cases"][0]
        self.assertEqual("FAIL", case["status"])
        self.assertEqual("设备断开", case["reason"])
        self.assertEqual("设备断开", case["original_reason"])
        self.assertEqual("completed", case["review_status"])
        self.assertEqual("real_fail_signal", case["review_signal"])
        self.assertEqual("服务端返回错误", case["review_reason"])
        self.assertEqual("设备断开", case["display_reason"])
        self.assertEqual("review/review-summary.json", detail["review_summary_path"])

    def test_review_artifact_relative_path_rejects_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            reports_dir = Path(tmp) / "reports" / "run-1"
            (reports_dir / "review").mkdir(parents=True)
            service = TestExecutionService()
            self.assertEqual(
                "review/review-summary.json",
                service._review_relative_path(reports_dir, "review/review-summary.json"),
            )
            self.assertIsNone(
                service._review_relative_path(reports_dir, "../outside.json"),
            )

    def test_review_artifact_reads_only_files_under_review_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_root = Path(tmp) / "task-output"
            reports_dir = output_root / "test_execution" / "reports" / "run-1"
            review_dir = reports_dir / "review"
            review_dir.mkdir(parents=True)
            report = review_dir / "test-result-review-report.md"
            report.write_text("# review", encoding="utf-8")
            outside = reports_dir / "outside.txt"
            outside.write_text("secret", encoding="utf-8")
            service = TestExecutionService()

            result = service.get_review_artifact(
                "task-1", "", "run-1", "review/test-result-review-report.md",
                task_output_path=str(output_root),
            )
            escaped = service.get_review_artifact(
                "task-1", "", "run-1", "review/../outside.txt",
                task_output_path=str(output_root),
            )

        self.assertEqual((b"# review", "text/markdown; charset=utf-8"), result)
        self.assertIsNone(escaped)

    def test_review_artifact_rejects_execution_directory_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_root = Path(tmp) / "task-output"
            reports_root = output_root / "test_execution" / "reports"
            escaped_review = output_root / "outside" / "review"
            escaped_review.mkdir(parents=True)
            (escaped_review / "secret.md").write_text("secret", encoding="utf-8")
            service = TestExecutionService()

            result = service.get_review_artifact(
                "task-1",
                "",
                "../../outside",
                "review/secret.md",
                task_output_path=str(output_root),
            )

        self.assertIsNone(result)

    def test_report_readers_reject_execution_directory_escape(self):
        service = TestExecutionService()
        with tempfile.TemporaryDirectory() as tmp:
            output_root = Path(tmp) / "task-output"
            reports_root = output_root / "test_execution" / "reports"
            reports_root.mkdir(parents=True)
            escaped_dir = output_root / "test_execution" / "outside"
            case_dir = escaped_dir / "case-1"
            case_dir.mkdir(parents=True)
            (escaped_dir / "task_results.jsonl").write_text(
                json.dumps({"uuid": "case-1", "status": "FAIL", "reason": "outside"}) + "\n",
                encoding="utf-8",
            )
            (case_dir / "case.html").write_text("<html>outside</html>", encoding="utf-8")
            (case_dir / "image.png").write_bytes(b"outside")

            self.assertIsNone(
                service.get_report_detail(
                    "task-1", "", "../outside", task_output_path=str(output_root)
                )
            )
            self.assertIsNone(
                service.get_case_html(
                    "task-1", "", "../outside", "case-1", task_output_path=str(output_root)
                )
            )
            self.assertIsNone(
                service.get_case_asset(
                    "task-1", "", "../outside", "case-1", "image.png",
                    task_output_path=str(output_root),
                )
            )

    def test_case_readers_reject_case_directory_escape(self):
        service = TestExecutionService()
        with tempfile.TemporaryDirectory() as tmp:
            output_root = Path(tmp) / "task-output"
            reports_root = output_root / "test_execution" / "reports"
            exec_dir = reports_root / "run-1"
            exec_dir.mkdir(parents=True)
            sibling = reports_root / "sibling"
            sibling.mkdir()
            (sibling / "case.html").write_text("<html>sibling</html>", encoding="utf-8")
            (sibling / "image.png").write_bytes(b"sibling")

            self.assertIsNone(
                service.get_case_html(
                    "task-1", "", "run-1", "../sibling", task_output_path=str(output_root)
                )
            )
            self.assertIsNone(
                service.get_case_asset(
                    "task-1", "", "run-1", "../sibling", "image.png",
                    task_output_path=str(output_root),
                )
            )

    def test_execution_status_from_task_reads_case_exec_node(self):
        task = SimpleNamespace(
            target_project_path="",
            pipeline=SimpleNamespace(nodes=[SimpleNamespace(
                id="case-exec",
                status="running",
                stdout_lines=["[1/2] 结果: ✓ PASS"],
                error_message=None,
                started_at=None,
                ended_at=None,
            )]),
        )

        with tempfile.TemporaryDirectory() as tmp:
            status = TestExecutionService().get_execution_status_from_task(
                "task-case-exec",
                "",
                task,
                task_output_path=tmp,
            )

        self.assertIsNotNone(status)
        self.assertEqual("running", status["status"])
        self.assertEqual(1, status["total_cases"])
        self.assertEqual(1, status["progress"]["pass"])

    def test_empty_reports_path_does_not_read_current_directory(self):
        service = TestExecutionService()
        with patch.object(service, "_load_review_summary") as load_summary, patch.object(
            service, "_load_review_status"
        ) as load_status:
            fields = service._review_status_fields(Path(""))

        self.assertFalse(fields["review_enabled"])
        self.assertIsNone(fields["review_status"])
        load_summary.assert_not_called()
        load_status.assert_not_called()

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

    def test_resolve_autotest_batch_script_prefers_repository_entrypoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            autotest_dir = Path(tmp) / "AutoTestAgent-master"
            autotest_dir.mkdir()
            root_script = autotest_dir / "batch.py"
            root_script.write_text("", encoding="utf-8")
            (autotest_dir / "AutoTest").mkdir()
            (autotest_dir / "AutoTest" / "batch.py").write_text("", encoding="utf-8")

            self.assertEqual(root_script, resolve_autotest_batch_script(autotest_dir))

    def test_resolve_autotest_batch_script_keeps_legacy_nested_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            autotest_dir = Path(tmp) / "AutoTestAgent-master"
            legacy_script = autotest_dir / "AutoTest" / "batch.py"
            legacy_script.parent.mkdir(parents=True)
            legacy_script.write_text("", encoding="utf-8")

            self.assertEqual(legacy_script, resolve_autotest_batch_script(autotest_dir))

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
