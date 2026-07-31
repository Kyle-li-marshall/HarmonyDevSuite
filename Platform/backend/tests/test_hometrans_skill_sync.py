import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[3]
BUNDLE = ROOT / "Skills/android-to-arkts-official/_hometrans"
MANIFEST = BUNDLE / "manifest.json"


class HomeTransSkillSyncTests(unittest.TestCase):
    def test_manifest_pins_complete_upstream_capabilities(self):
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual("0.1.17", data["version"])
        self.assertEqual("f63b88570289e74cb78319a9f8e83e36d3e37b6c", data["commit"])
        self.assertEqual(
            [
                "hmos-batch-ui-align",
                "hmos-convert-pipeline",
                "hmos-fix-build-errors",
                "hmos-incremental-ui-align",
                "hmos-integration-test",
                "hmos-resources-convert",
                "hmos-spec-generate",
                "hmos-test-case-generation",
            ],
            data["skills"],
        )
        self.assertEqual(
            [
                "code-reviewer",
                "logic-coder",
                "logic-context-builder",
                "self-test-fixer",
                "self-tester",
                "test-case-generation-generator",
                "test-case-generation-validator",
            ],
            data["agents"],
        )
        self.assertEqual(["general-purpose"], data["adapter_shims"])

    def test_manifest_entries_exist(self):
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
        skills_root = ROOT / "Skills/android-to-arkts-official"
        for skill in data["skills"]:
            self.assertTrue((skills_root / skill / "SKILL.md").is_file(), skill)
        for agent in data["agents"]:
            self.assertTrue((BUNDLE / "agents" / f"{agent}.md").is_file(), agent)
        for shim in data["adapter_shims"]:
            self.assertTrue((BUNDLE / "agents" / f"{shim}.md").is_file(), shim)
        self.assertTrue((BUNDLE / "agents/scripts/platform_query.mjs").is_file())
        self.assertTrue((BUNDLE / "agents/scripts/hmos-precheck/index.mjs").is_file())
        self.assertTrue(
            (BUNDLE / "tools/bfs-crawl/android_viewtree_bfs_crawler.ts").is_file()
        )

    def test_orchestrator_skills_declare_their_companion_agents(self):
        skills_root = ROOT / "Skills/android-to-arkts-official"
        expected = {
            "hmos-batch-ui-align": ["general-purpose"],
            "hmos-convert-pipeline": [
                "code-reviewer",
                "logic-coder",
                "logic-context-builder",
                "self-test-fixer",
                "self-tester",
            ],
            "hmos-integration-test": ["self-test-fixer", "self-tester"],
            "hmos-test-case-generation": [
                "test-case-generation-generator",
                "test-case-generation-validator",
            ],
        }
        for skill, agent_names in expected.items():
            manifest = json.loads(
                (skills_root / skill / "companion-agents.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(1, manifest["version"])
            self.assertEqual("../_hometrans/agents", manifest["root"])
            self.assertEqual(agent_names, manifest["agents"])

    def test_batch_ui_crawler_must_remain_in_foreground(self):
        instructions = (
            ROOT
            / "Skills/android-to-arkts-official/hmos-batch-ui-align/SKILL.md"
        ).read_text(encoding="utf-8")

        self.assertIn("Run this command in the foreground", instructions)
        for detached_launcher in ("`nohup`", "`&`", "`disown`"):
            self.assertIn(detached_launcher, instructions)


if __name__ == "__main__":
    unittest.main()
