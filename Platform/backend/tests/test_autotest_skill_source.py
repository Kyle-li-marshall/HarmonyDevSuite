from pathlib import Path
import unittest

import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class AutoTestSkillSourceTests(unittest.TestCase):
    def test_checked_in_autotest_skill_bridge_contains_result_review_contract(self):
        skill_path = PROJECT_ROOT / "Skills" / "autotest-agent" / "SKILL.md"
        content = skill_path.read_text(encoding="utf-8")

        self.assertIn("run_autotest_batch.py", content)
        self.assertIn("--enable-result-review", content)
        self.assertIn("--disable-result-review", content)
        self.assertIn("workflow.inputs.enable_result_review", content)
        self.assertIn("UNKNOWN", content)
        self.assertIn('"${inputs.testcases}"', content)
        self.assertIn('"${inputs.reports_dir}"', content)


    def test_e2e_execution_prompt_wires_boolean_input_to_autotest_skill(self):
        scenario_path = (
            PROJECT_ROOT
            / "Platform"
            / "backend"
            / "config"
            / "scenarios"
            / "e2e-test"
            / "e2e-test-execution.yaml"
        )
        scenario = yaml.safe_load(scenario_path.read_text(encoding="utf-8"))
        pipeline = scenario["scenario"]["pipeline"]
        review_input = pipeline["inputs"]["enable_result_review"]
        self.assertEqual("file", pipeline["inputs"]["test_cases"]["type"])
        case_exec = next(node for node in pipeline["nodes"] if node["id"] == "case-exec")
        prepare = next(node for node in pipeline["nodes"] if node["id"] == "prepare-cases")

        self.assertEqual(
            {
                "type": "boolean",
                "required": False,
                "default": True,
                "ui": {
                    "label": "启用结果审查",
                    "description": "测试执行完成后，对全部 PASS、FAIL、UNKNOWN 用例进行结果审查",
                },
            },
            review_input,
        )
        self.assertIn("${workflow.inputs.enable_result_review}", case_exec["prompt"])
        self.assertEqual("command", prepare["type"])
        self.assertIn("prepare_autotest_cases.py", prepare["command"])
        self.assertIn("prepare-cases", case_exec["depends_on"])
        self.assertIn("${workflow.inputs.device_sn}", case_exec["prompt"])
        self.assertEqual(
            "${nodes.prepare-cases.outputs.testcases}",
            case_exec["inputs"]["testcases"]["path"],
        )
        self.assertEqual(
            "${nodes.prepare-cases.outputs.reports_dir}",
            case_exec["inputs"]["reports_dir"]["path"],
        )
