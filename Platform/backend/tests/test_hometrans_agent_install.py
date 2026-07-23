from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


BACKEND_ROOT = Path(__file__).resolve().parents[1]
import sys

if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.agent_runner import AgentRunner
from models.models import CodingAgentType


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

    def test_kmp_analysis_installs_shared_assets_for_both_agent_types(self):
        for agent_type in (CodingAgentType.OPENCODE, CodingAgentType.DEVECO_CODER):
            with self.subTest(agent_type=agent_type), tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / "target"
                execution = Path(tmp) / "execution"

                AgentRunner(coding_agent_type=agent_type)._setup_target_skills(
                    str(target),
                    [str(execution)],
                    required_skills=["android-project-analyst-team"],
                )

                for root in (target, execution):
                    shared = root / ".a2c/agent-assets/kmp-shared"
                    self.assertTrue((shared / "contracts/migration_contract.schema.json").is_file())
                    self.assertTrue((shared / "contracts/validate_migration_artifacts.py").is_file())
                    self.assertTrue(
                        (shared / "foundation-knowledge/harmonyos-kmp-foundation-libraries.md").is_file()
                    )
                    self.assertTrue(
                        (shared / "foundation-knowledge/foundation-api-knowledge/index.json").is_file()
                    )
                    self.assertTrue(
                        (shared / "foundation-knowledge/external-capabilities/index.json").is_file()
                    )

    def test_kmp_migrator_installs_portable_mpcore_back_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target"
            AgentRunner()._setup_target_skills(
                str(target), required_skills=["android-to-kmp-migrator-team"]
            )

            reference = (
                target
                / ".opencode/skills/android-to-kmp-migrator-team/references/mpcore-back-navigation.md"
            )
            self.assertTrue(reference.is_file())
            content = reference.read_text(encoding="utf-8")
            self.assertIn("system.navigation.back", content)
            self.assertNotIn("AndroidStudioProjects/", content)
            self.assertNotIn("/Users/", content)

    def test_skill_installation_reports_link_and_copy_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target"
            with patch("services.agent_runner.os.symlink", side_effect=OSError("no symlink")), patch(
                "services.agent_runner.shutil.copytree", side_effect=OSError("no copy")
            ):
                with self.assertRaisesRegex(RuntimeError, "android-project-analyst-team"):
                    AgentRunner()._setup_target_skills(
                        str(target), required_skills=["android-project-analyst-team"]
                    )


if __name__ == "__main__":
    unittest.main()
