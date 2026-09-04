from __future__ import annotations

import json
import importlib.util
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from AutoTest.common.config import ConfigManager
from AutoTest.result_reviewer import review_batch
from AutoTest.result_reviewer.review_batch import _load_review_model, review_results
import batch as batch_module

_WRAPPER_SPEC = importlib.util.spec_from_file_location(
    "run_autotest_batch",
    PROJECT_ROOT / "scripts" / "run_autotest_batch.py",
)
assert _WRAPPER_SPEC and _WRAPPER_SPEC.loader
wrapper_module = importlib.util.module_from_spec(_WRAPPER_SPEC)
_WRAPPER_SPEC.loader.exec_module(wrapper_module)


class ResultReviewBatchTests(unittest.TestCase):
    def test_default_review_model_merges_local_config_overlay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base_path = root / "config.yaml"
            base_path.write_text(
                "unified_model:\n"
                "  name: base-model\n"
                "  base_url: https://base.example/v1\n",
                encoding="utf-8",
            )
            (root / "config.local.yaml").write_text(
                "unified_model:\n"
                "  name: local-model\n"
                "  api_key_env: RESULT_REVIEW_LOCAL_KEY\n",
                encoding="utf-8",
            )
            import os

            old_key = os.environ.get("RESULT_REVIEW_LOCAL_KEY")
            os.environ["RESULT_REVIEW_LOCAL_KEY"] = "local-secret"
            try:
                with patch.object(review_batch, "DEFAULT_CONFIG_PATH", base_path):
                    model = _load_review_model()
            finally:
                if old_key is None:
                    os.environ.pop("RESULT_REVIEW_LOCAL_KEY", None)
                else:
                    os.environ["RESULT_REVIEW_LOCAL_KEY"] = old_key

            self.assertEqual("local-model", model["name"])
            self.assertEqual("https://base.example/v1", model["base_url"])
            self.assertEqual("local-secret", model["api_key"])

    def test_review_model_does_not_use_literal_api_key_from_yaml(self):
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.yaml"
            config_path.write_text(
                "unified_model:\n"
                "  name: review-model\n"
                "  base_url: https://example.test/v1\n"
                "  api_key: literal-secret\n",
                encoding="utf-8",
            )
            import os

            with patch.dict(
                os.environ,
                {"HMOS_LLM_API_KEY": "", "OPENAI_API_KEY": ""},
                clear=False,
            ):
                model = _load_review_model(str(config_path))

            self.assertEqual("", model["api_key"])

    def test_review_model_resolves_api_key_from_declared_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.yaml"
            config_path.write_text(
                "unified_model:\n"
                "  name: review-model\n"
                "  base_url: https://example.test/v1\n"
                "  api_key_env: RESULT_REVIEW_TEST_KEY\n",
                encoding="utf-8",
            )
            old = __import__("os").environ.get("RESULT_REVIEW_TEST_KEY")
            __import__("os").environ["RESULT_REVIEW_TEST_KEY"] = "secret-from-env"
            try:
                model = _load_review_model(str(config_path))
            finally:
                if old is None:
                    __import__("os").environ.pop("RESULT_REVIEW_TEST_KEY", None)
                else:
                    __import__("os").environ["RESULT_REVIEW_TEST_KEY"] = old
            self.assertEqual("secret-from-env", model["api_key"])

    def test_config_manager_resolves_api_key_env_for_all_model_shapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.yaml"
            config_path.write_text(
                "execute_model:\n"
                "  - name: execute\n"
                "    base_url: https://execute.test/v1\n"
                "    api_key_env: EXECUTE_TEST_KEY\n"
                "decision_model:\n"
                "  name: decision\n"
                "  base_url: https://decision.test/v1\n"
                "  api_key_env: DECISION_TEST_KEY\n"
                "verify_model:\n"
                "  name: verify\n"
                "  base_url: https://verify.test/v1\n"
                "  api_key_env: VERIFY_TEST_KEY\n",
                encoding="utf-8",
            )
            import os
            env_names = {
                "EXECUTE_TEST_KEY": "execute-secret",
                "DECISION_TEST_KEY": "decision-secret",
                "VERIFY_TEST_KEY": "verify-secret",
            }
            old = {name: os.environ.get(name) for name in env_names}
            os.environ.update(env_names)
            try:
                config = ConfigManager()
                config.load_file_config(str(config_path))
                loaded = config.get_effective_config()
            finally:
                for name, value in old.items():
                    if value is None:
                        os.environ.pop(name, None)
                    else:
                        os.environ[name] = value
            self.assertEqual("execute-secret", loaded.execute_api_key)
            self.assertEqual("decision-secret", loaded.decision_api_key)
            self.assertEqual("verify-secret", loaded.verify_api_key)

    def test_config_manager_merges_sibling_local_config_by_default_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = root / "config.yaml"
            config_path.write_text(
                "execute_model:\n"
                "  name: base-execute\n"
                "  base_url: https://base.example/v1\n",
                encoding="utf-8",
            )
            (root / "config.local.yaml").write_text(
                "execute_model:\n"
                "  name: local-execute\n"
                "  api_key_env: CONFIG_MANAGER_LOCAL_KEY\n",
                encoding="utf-8",
            )
            import os

            old_key = os.environ.get("CONFIG_MANAGER_LOCAL_KEY")
            os.environ["CONFIG_MANAGER_LOCAL_KEY"] = "config-local-secret"
            try:
                config = ConfigManager()
                config.load_file_config(str(config_path))
                loaded = config.get_effective_config()
            finally:
                if old_key is None:
                    os.environ.pop("CONFIG_MANAGER_LOCAL_KEY", None)
                else:
                    os.environ["CONFIG_MANAGER_LOCAL_KEY"] = old_key

            self.assertEqual("local-execute", loaded.execute_model_name)
            self.assertEqual("https://base.example/v1", loaded.execute_base_url)
            self.assertEqual("config-local-secret", loaded.execute_api_key)

    def _write_results(self, root: Path) -> None:
        cases = []
        for index, status in enumerate(("PASS", "FAIL", "UNKNOWN"), 1):
            case_dir = root / f"case-{index}"
            case_dir.mkdir()
            (case_dir / "agent.log").write_text("case evidence", encoding="utf-8")
            cases.append({
                "exec_index": index,
                "uuid": f"case-{index}",
                "case_name": f"用例 {index}",
                "status": status,
                "reason": "原始失败原因" if status == "FAIL" else "",
                "report_dir": str(case_dir),
                "duration_seconds": 1.0,
            })
        (root / "task_results.jsonl").write_text(
            "".join(json.dumps(case, ensure_ascii=False) + "\n" for case in cases),
            encoding="utf-8",
        )

    def test_reviews_pass_fail_and_unknown_without_overwriting_original_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_results(root)
            calls: list[str] = []

            def reviewer(case_dir, output_dir, original):
                calls.append(original["uuid"])
                return {
                    "uuid": original["uuid"],
                    "original_status": original["status"],
                    "review_signal": "real_fail_signal" if original["status"] == "FAIL" else "credible_pass",
                    "root_cause": {"observation": "审查观察"},
                }

            summary = review_results(root, reviewer=reviewer)
            self.assertEqual(["case-1", "case-2"], calls)
            self.assertEqual(3, summary["total_cases"])
            self.assertEqual("completed", summary["review_status"])

            by_uuid = {case["uuid"]: case for case in summary["cases"]}
            self.assertEqual("PASS", by_uuid["case-1"]["original_status"])
            self.assertEqual("FAIL", by_uuid["case-2"]["original_status"])
            self.assertEqual("原始失败原因", by_uuid["case-2"]["original_reason"])
            self.assertEqual("UNKNOWN", by_uuid["case-3"]["original_status"])
            self.assertEqual("unknown_signal", by_uuid["case-3"]["review_signal"])
            self.assertEqual("completed", by_uuid["case-3"]["review_status"])
            self.assertTrue((root / "review" / "review-summary.json").exists())
            self.assertTrue((root / "review" / "test-result-review-report.md").exists())

    def test_disabled_review_does_not_create_review_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_results(root)
            result = review_results(root, enabled=False, reviewer=lambda *_: self.fail("not called"))

            self.assertEqual("disabled", result["review_status"])
            self.assertEqual([], result["cases"])
            self.assertFalse((root / "review").exists())

    def test_reviewer_failure_keeps_original_failure_and_records_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_results(root)

            def reviewer(case_dir, output_dir, original):
                if original["status"] == "FAIL":
                    raise RuntimeError("审查模型不可用")
                return {"review_signal": "credible_pass"}

            summary = review_results(root, reviewer=reviewer)
            failed = next(case for case in summary["cases"] if case["uuid"] == "case-2")
            self.assertEqual("FAIL", failed["original_status"])
            self.assertEqual("原始失败原因", failed["original_reason"])
            self.assertEqual("failed", failed["review_status"])
            self.assertEqual("审查模型不可用", failed["review_error"])
            self.assertEqual("failed", summary["review_status"])

    def test_default_reviewer_setup_failure_still_records_every_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_results(root)
            with patch(
                "AutoTest.result_reviewer.review_batch._build_default_reviewer",
                side_effect=ValueError("缺少审查模型密钥"),
            ):
                summary = review_results(root)

            self.assertEqual(3, summary["total_cases"])
            self.assertEqual(3, len(summary["cases"]))
            self.assertEqual("failed", summary["review_status"])
            self.assertEqual(
                {"case-1", "case-2", "case-3"},
                {case["uuid"] for case in summary["cases"]},
            )
            self.assertTrue((root / "review" / "review-summary.json").exists())

    def test_execute_batch_persists_review_metadata_in_summary_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            testcases = root / "testcases.jsonl"
            testcases.write_text(
                json.dumps({
                    "uuid": "case-1",
                    "case_name": "登录",
                    "test_steps": "打开应用",
                }, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            reports_dir = root / "reports"
            with patch.object(batch_module, "AutoTestBackend") as backend_factory, patch(
                "AutoTest.result_reviewer.review_batch.review_results",
                return_value={"review_status": "completed"},
            ), patch("builtins.print"):
                backend_factory.return_value.execute_case.return_value = SimpleNamespace(returncode=0)
                backend_factory.return_value.check_result.return_value = ("PASS", "")
                batch_module.execute_batch(
                    task_dir=str(reports_dir),
                    testcases=str(testcases),
                    category="intent-test",
                    work_dir=str(root),
                )

            persisted = json.loads((reports_dir / "summary.json").read_text(encoding="utf-8"))

        self.assertEqual("completed", persisted["review_status"])
        self.assertEqual("review/review-summary.json", persisted["review_summary_path"])

    def test_wrapper_passes_explicit_result_review_switch(self):
        class FakeProcess:
            returncode = 0

            class _Stdout:
                @staticmethod
                def readline():
                    return b""

            stdout = _Stdout()

            def wait(self):
                return self.returncode

        for flag, expected in (
            (None, "--enable-result-review"),
            ("--disable-result-review", "--disable-result-review"),
        ):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                autotest_dir = root / "AutoTestAgent-master"
                (autotest_dir / "AutoTest").mkdir(parents=True)
                (autotest_dir / "AutoTest" / "batch.py").write_text("", encoding="utf-8")
                args = [
                    "run_autotest_batch.py",
                    "--task-dir", str(root / "reports"),
                    "--testcases", str(root / "testcases.jsonl"),
                    "--work-dir", str(autotest_dir),
                    "--progress-file", str(root / "progress.log"),
                    "--result", str(root / "result.json"),
                ]
                if flag:
                    args.append(flag)
                with patch.object(wrapper_module.sys, "argv", args), patch(
                    "builtins.print"
                ), patch.object(
                    wrapper_module.subprocess, "Popen", return_value=FakeProcess()
                ) as popen:
                    self.assertEqual(0, wrapper_module.main())

                command = popen.call_args.args[0]
                self.assertIn(expected, command)

    def test_wrapper_prefers_repository_root_batch_entrypoint(self):
        class FakeProcess:
            returncode = 0

            class _Stdout:
                @staticmethod
                def readline():
                    return b""

            stdout = _Stdout()

            def wait(self):
                return self.returncode

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            autotest_dir = root / "AutoTestAgent-master"
            autotest_dir.mkdir(parents=True)
            batch_script = autotest_dir / "batch.py"
            batch_script.write_text("", encoding="utf-8")
            args = [
                "run_autotest_batch.py",
                "--task-dir", str(root / "reports"),
                "--testcases", str(root / "testcases.jsonl"),
                "--work-dir", str(autotest_dir),
                "--progress-file", str(root / "progress.log"),
                "--result", str(root / "result.json"),
            ]
            with patch.object(wrapper_module.sys, "argv", args), patch(
                "builtins.print"
            ), patch.object(
                wrapper_module.subprocess, "Popen", return_value=FakeProcess()
            ) as popen:
                self.assertEqual(0, wrapper_module.main())

            command = popen.call_args.args[0]
            self.assertEqual(str(batch_script), command[1])


if __name__ == "__main__":
    unittest.main()
