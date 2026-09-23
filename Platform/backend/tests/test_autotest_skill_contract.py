from __future__ import annotations

import unittest
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL_PATH = REPO_ROOT / ".skills" / "autotest-agent" / "SKILL.md"
SCENARIO_PATH = (
    REPO_ROOT
    / "Platform"
    / "backend"
    / "config"
    / "scenarios"
    / "e2e-test"
    / "e2e-test-execution.yaml"
)


class TestAutotestSkillContract(unittest.TestCase):
    def test_skill_declares_wrapper_protocol(self) -> None:
        content = SKILL_PATH.read_text(encoding="utf-8")
        self.assertIn("scripts/run_autotest_batch.py", content)
        self.assertIn("--prompt-file", content)
        self.assertIn("--progress-file", content)
        self.assertIn("--result", content)
        self.assertIn("Do not inspect", content)
        self.assertNotIn("Platform/backend/services", content)

    def test_scenario_prompt_exposes_wrapper_paths(self) -> None:
        scenario = yaml.safe_load(SCENARIO_PATH.read_text(encoding="utf-8"))
        nodes = scenario["scenario"]["pipeline"]["nodes"]
        case_exec = next(node for node in nodes if node["id"] == "case-exec")
        prompt = case_exec["prompt"]
        self.assertIn("Platform root: ${workflow.inputs.platform_root}", prompt)
        self.assertIn(
            "Python executable: ${workflow.inputs.python_executable}",
            prompt,
        )
        self.assertIn("Task directory: ${workflow.inputs.task_dir}", prompt)


if __name__ == "__main__":
    unittest.main()
