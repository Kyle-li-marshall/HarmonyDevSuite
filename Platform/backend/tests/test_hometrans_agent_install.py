from pathlib import Path
import tempfile
import unittest


BACKEND_ROOT = Path(__file__).resolve().parents[1]
import sys

if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.agent_runner import AgentRunner


class HomeTransAgentInstallTests(unittest.TestCase):
    def test_convert_pipeline_installs_non_test_agents_and_scripts(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target"
            execution = Path(tmp) / "execution"
            runner = AgentRunner()
            runner._setup_target_skills(
                str(target),
                [str(execution)],
                required_skills=["hmos-convert-pipeline"],
            )

            for root in (target, execution):
                self.assertTrue(
                    (root / ".opencode/skills/hmos-convert-pipeline/SKILL.md").is_file()
                )
                agents = root / ".opencode/agents"
                for name in (
                    "build-fixer",
                    "code-reviewer",
                    "logic-coder",
                    "logic-context-builder",
                    "review-fixer",
                ):
                    self.assertTrue((agents / f"{name}.md").is_file(), name)
                self.assertTrue((agents / "scripts/platform_query.mjs").is_file())
                self.assertTrue((agents / "scripts/hmos-precheck/index.mjs").is_file())
                self.assertFalse((agents / "self-tester.md").exists())
                self.assertFalse((agents / "self-test-fixer.md").exists())

    def test_non_pipeline_skill_does_not_install_conversion_agents(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target"
            AgentRunner()._setup_target_skills(
                str(target), required_skills=["hmos-spec-generate"]
            )
            self.assertFalse((target / ".opencode/agents").exists())

    def test_batch_ui_skill_also_installs_its_resource_dependency(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target"
            AgentRunner()._setup_target_skills(
                str(target), required_skills=["hmos-batch-ui-align"]
            )
            self.assertTrue(
                (target / ".opencode/skills/hmos-resources-convert/SKILL.md").is_file()
            )


if __name__ == "__main__":
    unittest.main()
