from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[3]
_SPEC = importlib.util.spec_from_file_location(
    "prepare_autotest_cases",
    PROJECT_ROOT / "scripts" / "prepare_autotest_cases.py",
)
assert _SPEC and _SPEC.loader
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)


class AutoTestCasePreparationTests(unittest.TestCase):
    def test_build_test_cases_uses_existing_task_input_fields(self):
        cases = _MODULE.build_test_cases(
            {
                "single_test_case": "打开首页",
                "batch_test_cases": "点击登录\n检查首页标题",
                "workflow_inputs": {},
            }
        )

        self.assertEqual(
            [case["uuid"] for case in cases],
            ["user-case-1", "user-case-2", "user-case-3"],
        )
        self.assertEqual(
            [case["test_steps"] for case in cases],
            ["打开首页", "点击登录", "检查首页标题"],
        )

    def test_build_test_cases_normalizes_explicit_json_array(self):
        cases = _MODULE.build_test_cases(
            {
                "single_test_case": "",
                "batch_test_cases": "",
                "workflow_inputs": {
                    "test_cases": [
                        {"id": "TC-1", "name": "登录", "steps": ["输入账号", "点击登录"]},
                        "检查登录结果",
                    ],
                },
            }
        )

        self.assertEqual("TC-1", cases[0]["uuid"])
        self.assertEqual("登录", cases[0]["case_name"])
        self.assertEqual("输入账号，点击登录", cases[0]["test_steps"])
        self.assertEqual("user-case-2", cases[1]["uuid"])
        self.assertEqual("检查登录结果", cases[1]["test_steps"])

    def test_build_test_cases_keeps_independent_and_dependent_intents(self):
        cases = _MODULE.build_test_cases(
            {
                "single_test_case": "",
                "batch_test_cases": "",
                "workflow_inputs": {
                    "test_cases": {
                        "independent_intents": [
                            {"id": "I-1", "steps": "打开首页"},
                        ],
                        "dependent_intents": [
                            {"id": "D-1", "steps": "打开详情页"},
                        ],
                    },
                },
            }
        )

        self.assertEqual(["I-1", "D-1"], [case["uuid"] for case in cases])

    def test_write_prepared_cases_keeps_output_inside_task_directory(self):
        with __import__("tempfile").TemporaryDirectory() as tmp:
            task_dir = Path(tmp)
            output = task_dir / "workspace" / "test_execution" / "testcases.jsonl"
            reports = task_dir / "workspace" / "test_execution" / "reports" / "run"

            stats = _MODULE.prepare_task_inputs(
                task_dir,
                output,
                reports,
                {
                    "single_test_case": "打开首页",
                    "batch_test_cases": "",
                    "workflow_inputs": {},
                },
            )

            self.assertEqual({"total": 1}, stats)
            self.assertTrue(output.is_file())
            self.assertTrue(reports.is_dir())
            self.assertEqual(
                "打开首页",
                json.loads(output.read_text(encoding="utf-8").splitlines()[0])["test_steps"],
            )
