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
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            )
            self.assertEqual(completed.returncode, 2)
            payload = json.loads(result.read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "blocked")
            self.assertIn("AutoTest.batch not found", payload["blocking_reason"])
            self.assertTrue(progress.exists())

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
