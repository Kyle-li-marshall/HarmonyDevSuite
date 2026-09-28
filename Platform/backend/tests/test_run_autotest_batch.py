from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT_PATH = REPO_ROOT / "scripts" / "run_autotest_batch.py"
AUTOTEST_ROOT = REPO_ROOT / "SubAgents" / "AutoTestAgent-master"


def _load_wrapper():
    spec = importlib.util.spec_from_file_location("run_autotest_batch", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class TestRunAutotestBatch(unittest.TestCase):
    def test_parses_inline_user_context_and_excludes_tail_metadata(self) -> None:
        wrapper = _load_wrapper()
        prompt = (
            "Node objective:\nrun tests\n\n"
            "User context: device_sn: DEVICE-1\n"
            "single_test_case: 用例描述：登录\n测试步骤：\n1、启动应用\n\n"
            "Memory playback: true\nProgress file: progress.log\n"
            "Write a truthful JSON result to: result.json\n"
        )
        parsed = wrapper._parse_prompt(prompt)
        self.assertEqual(parsed["device"], "DEVICE-1")
        self.assertTrue(parsed["memory_playback"])
        self.assertEqual(len(parsed["cases"]), 1)
        self.assertEqual(parsed["cases"][0]["case_name"], "登录")
        self.assertEqual(
            parsed["cases"][0]["test_steps"],
            "用例描述：登录\n测试步骤：\n1、启动应用",
        )

    def test_parses_single_case_prompt(self) -> None:
        wrapper = _load_wrapper()
        prompt = (
            "Node objective:\nrun tests\n\n"
            "User context:\ndevice_sn: DEVICE-1\n"
            "single_test_case: 用例描述：登录\n测试步骤：\n1、启动应用\n\n"
            "Memory playback: true\nProgress file: progress.log\n"
        )
        parsed = wrapper._parse_prompt(prompt)
        self.assertEqual(parsed["device"], "DEVICE-1")
        self.assertTrue(parsed["memory_playback"])
        self.assertEqual(len(parsed["cases"]), 1)
        self.assertIn("测试步骤", parsed["cases"][0]["test_steps"])
        self.assertNotIn("Memory playback", parsed["cases"][0]["test_steps"])

    def test_parses_batch_case_prompt(self) -> None:
        wrapper = _load_wrapper()
        prompt = (
            "User context:\ndevice_sn: DEVICE-1\nbatch_test_cases:\n"
            "case one\ncase two\n\nMemory playback: false\n"
        )
        parsed = wrapper._parse_prompt(prompt)
        self.assertEqual(
            [case["test_steps"] for case in parsed["cases"]],
            ["case one", "case two"],
        )

    def test_parses_markdown_batch_case_prompt(self) -> None:
        wrapper = _load_wrapper()
        prompt = (
            "User context:\ndevice_sn: DEVICE-1\nbatch_test_cases:\n"
            "## 用例描述：会员only顶部提示文案\n\n"
            "测试步骤：\n1、启动腾讯视频\n预期结果：显示会员提示\n\n"
            "---\n\n"
            "## 用例描述：包月单点顶部提示文案\n\n"
            "测试步骤：\n1、启动腾讯视频\n预期结果：显示包月提示\n\n"
            "Memory playback: false\n"
        )
        parsed = wrapper._parse_prompt(prompt)

        self.assertEqual(len(parsed["cases"]), 2)
        self.assertEqual(
            [case["case_name"] for case in parsed["cases"]],
            ["会员only顶部提示文案", "包月单点顶部提示文案"],
        )
        self.assertIn("预期结果：显示会员提示", parsed["cases"][0]["test_steps"])
        self.assertIn("预期结果：显示包月提示", parsed["cases"][1]["test_steps"])

    def test_case_name_uses_description_without_path_suffix(self) -> None:
        wrapper = _load_wrapper()
        steps = (
            "用例描述：会员only顶部提示文案\n"
            "测试步骤：\n1、启动腾讯视频\n2、执行一段非常长的操作描述\n"
        )
        self.assertEqual(wrapper._case_name(steps), "会员only顶部提示文案")

    def test_detects_report_missing_from_task_results(self) -> None:
        wrapper = _load_wrapper()
        with tempfile.TemporaryDirectory() as temp:
            report_dir = Path(temp)
            self.assertFalse(wrapper._has_report_missing(report_dir))
            results = report_dir / "task_results.jsonl"
            results.write_text(
                json.dumps({"report_status": "generated"}) + "\n"
                + json.dumps({"report_status": "report_missing"}) + "\n",
                encoding="utf-8",
            )
            self.assertTrue(wrapper._has_report_missing(report_dir))
            results.write_text("{invalid json}\n", encoding="utf-8")
            self.assertFalse(wrapper._has_report_missing(report_dir))

    def test_generates_batch_summary_html_from_task_results(self) -> None:
        wrapper = _load_wrapper()
        with tempfile.TemporaryDirectory() as temp:
            report_dir = Path(temp)
            first_report = report_dir / "user-case-1" / "run-1.html"
            second_report = report_dir / "user-case-2" / "run-2.html"
            first_report.parent.mkdir(parents=True)
            second_report.parent.mkdir(parents=True)
            first_report.write_text("first", encoding="utf-8")
            second_report.write_text("second", encoding="utf-8")
            (report_dir / "task_results.jsonl").write_text(
                json.dumps({
                    "uuid": "user-case-1",
                    "case_name": "会员only顶部提示文案",
                    "html_path": "user-case-1/run-1.html",
                    "duration_seconds": 1.5,
                    "status": "FAIL",
                }, ensure_ascii=False) + "\n"
                + json.dumps({
                    "uuid": "user-case-2",
                    "case_name": "包月单点顶部提示文案",
                    "html_path": "user-case-2/run-2.html",
                    "duration_seconds": 2.5,
                    "status": "PASS",
                }, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )

            output = wrapper._generate_summary_html(
                report_dir,
                {"total_cases": 2, "pass_count": 1, "fail_count": 1, "unknown_count": 0},
            )

            self.assertEqual(output, report_dir / "index.html")
            content = output.read_text(encoding="utf-8")
            self.assertIn("总用例数", content)
            self.assertIn("会员only顶部提示文案", content)
            self.assertIn("包月单点顶部提示文案", content)
            self.assertIn('href="user-case-1/run-1.html"', content)
            self.assertIn('href="user-case-2/run-2.html"', content)

    def test_loads_jsonl_and_raw_test_case_file(self) -> None:
        wrapper = _load_wrapper()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            jsonl = root / "cases.jsonl"
            jsonl.write_text(
                json.dumps({"test_steps": "step one"}, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            raw = root / "case.txt"
            raw.write_text("step one\nstep two", encoding="utf-8")
            self.assertEqual(wrapper._load_testcases(jsonl)[0]["test_steps"], "step one")
            self.assertEqual(
                wrapper._load_testcases(raw)[0]["test_steps"],
                "step one\nstep two",
            )

    def test_loads_markdown_test_case_file_as_blocks(self) -> None:
        wrapper = _load_wrapper()
        with tempfile.TemporaryDirectory() as temp:
            markdown = Path(temp) / "cases.md"
            markdown.write_text(
                "## 用例描述：会员only顶部提示文案\n\n"
                "测试步骤：\n1、启动腾讯视频\n预期结果：显示会员提示\n\n"
                "---\n\n"
                "## 用例描述：包月单点顶部提示文案\n\n"
                "测试步骤：\n1、启动腾讯视频\n预期结果：显示包月提示\n",
                encoding="utf-8",
            )

            cases = wrapper._load_testcases(markdown)

            self.assertEqual(len(cases), 2)
            self.assertEqual(
                [case["case_name"] for case in cases],
                ["会员only顶部提示文案", "包月单点顶部提示文案"],
            )
            self.assertIn("预期结果：显示包月提示", cases[1]["test_steps"])

    def test_injects_declared_api_keys_without_command_exposure(self) -> None:
        wrapper = _load_wrapper()
        with tempfile.TemporaryDirectory() as temp:
            env_file = Path(temp) / ".env"
            env_file.write_text(
                "AUTOTEST_EXECUTE_MODEL_API_KEY=execute-key\n",
                encoding="utf-8",
            )
            env: dict[str, str] = {}
            config = {
                "execute_model": {"api_key_env": "AUTOTEST_EXECUTE_MODEL_API_KEY"},
                "decision_model": [{"api_key_env": "AUTOTEST_DECISION_MODEL_API_KEY"}],
            }
            missing = wrapper._inject_api_keys(config, env, env_path=env_file)
            self.assertEqual(missing, ["AUTOTEST_DECISION_MODEL_API_KEY"])
            self.assertEqual(env["AUTOTEST_EXECUTE_MODEL_API_KEY"], "execute-key")

    def test_missing_autotest_batch_still_writes_result(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            prompt = root / "prompt.md"
            prompt.write_text(
                "User context:\nsingle_test_case: step\n\nMemory playback: false\n",
                encoding="utf-8",
            )
            progress = root / "progress.log"
            result = root / "result.json"
            completed = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_PATH),
                    "--task-dir",
                    str(root / "reports"),
                    "--prompt-file",
                    str(prompt),
                    "--work-dir",
                    str(root / "missing-autotest"),
                    "--progress-file",
                    str(progress),
                    "--result",
                    str(result),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
            self.assertEqual(completed.returncode, 2)
            payload = json.loads(result.read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "blocked")
            self.assertIn("AutoTest.batch not found", payload["blocking_reason"])
            self.assertTrue(progress.exists())

    def test_missing_user_context_is_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            prompt = root / "prompt.md"
            prompt.write_text(
                "Node objective:\nrun tests\n\nsingle_test_case: step\n",
                encoding="utf-8",
            )
            progress = root / "progress.log"
            result = root / "result.json"
            completed = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_PATH),
                    "--task-dir",
                    str(root / "reports"),
                    "--prompt-file",
                    str(prompt),
                    "--work-dir",
                    str(AUTOTEST_ROOT),
                    "--progress-file",
                    str(progress),
                    "--result",
                    str(result),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
            self.assertEqual(completed.returncode, 2)
            payload = json.loads(result.read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "blocked")
            self.assertEqual(payload["test_status"], "unknown")
            self.assertIn("prompt is missing User context", payload["blocking_reason"])

    def test_finalizes_batch_result_contract(self) -> None:
        wrapper = _load_wrapper()

        failed_process_result = {"status": "running", "test_status": "unknown"}
        failed_process_exit = wrapper._finalize_batch_result(
            failed_process_result,
            1,
            {"total_cases": 1, "fail_count": 1},
            report_missing=False,
            total_cases=1,
        )
        self.assertEqual(failed_process_exit, 1)
        self.assertEqual(failed_process_result["status"], "failed")
        self.assertEqual(failed_process_result["test_status"], "failed")

        missing_summary_result = {"status": "running", "test_status": "unknown"}
        missing_summary_exit = wrapper._finalize_batch_result(
            missing_summary_result,
            0,
            {},
            report_missing=False,
            total_cases=2,
        )
        self.assertEqual(missing_summary_exit, 1)
        self.assertEqual(missing_summary_result["status"], "failed")
        self.assertEqual(missing_summary_result["test_status"], "failed")
        self.assertEqual(missing_summary_result["total_cases"], 2)

        missing_report_result = {"status": "running", "test_status": "unknown"}
        missing_report_exit = wrapper._finalize_batch_result(
            missing_report_result,
            0,
            {"total_cases": 1, "fail_count": 1, "unknown_count": 0},
            report_missing=True,
            total_cases=1,
        )
        self.assertEqual(missing_report_exit, 1)
        self.assertEqual(missing_report_result["status"], "failed")
        self.assertEqual(missing_report_result["test_status"], "failed")

        failed_cases_result = {"status": "running", "test_status": "unknown"}
        failed_cases_exit = wrapper._finalize_batch_result(
            failed_cases_result,
            0,
            {"total_cases": 2, "fail_count": 1, "unknown_count": 0},
            report_missing=False,
            total_cases=2,
        )
        self.assertEqual(failed_cases_exit, 0)
        self.assertEqual(failed_cases_result["status"], "succeeded")
        self.assertEqual(failed_cases_result["test_status"], "failed")

    def test_config_manager_resolves_api_key_env(self) -> None:
        sys.path.insert(0, str(AUTOTEST_ROOT))
        try:
            from AutoTest.common.config import ConfigManager

            with tempfile.TemporaryDirectory() as temp:
                config = Path(temp) / "config.yaml"
                config.write_text(
                    "execute_model:\n"
                    "  name: model\n"
                    "  api_key_env: AUTOTEST_TEST_API_KEY\n"
                    "decision_model:\n"
                    "  - name: decision\n"
                    "    api_key_env: AUTOTEST_TEST_API_KEY\n",
                    encoding="utf-8",
                )
                with mock.patch.dict(os.environ, {"AUTOTEST_TEST_API_KEY": "resolved"}):
                    manager = ConfigManager()
                    manager.load_file_config(str(config))
                    effective = manager.get_effective_config()
                self.assertEqual(effective.execute_api_key, "resolved")
                self.assertEqual(effective.decision_api_key, "resolved")
                self.assertEqual(effective.decision_models[0]["api_key"], "resolved")
        finally:
            sys.path.remove(str(AUTOTEST_ROOT))


if __name__ == "__main__":
    unittest.main()
