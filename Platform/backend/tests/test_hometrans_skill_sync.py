import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[3]
BUNDLE = ROOT / "Skills/android-to-arkts-official/_hometrans"
MANIFEST = BUNDLE / "manifest.json"


class HomeTransSkillSyncTests(unittest.TestCase):
    def test_manifest_pins_non_test_codegen_capabilities(self):
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual("0.1.17", data["version"])
        self.assertEqual("7327a5c", data["commit"])
        self.assertEqual(
            [
                "hmos-batch-ui-align",
                "hmos-convert-pipeline",
                "hmos-fix-build-errors",
                "hmos-resources-convert",
                "hmos-spec-generate",
            ],
            data["skills"],
        )
        self.assertEqual(
            [
                "build-fixer",
                "code-reviewer",
                "logic-coder",
                "logic-context-builder",
                "review-fixer",
            ],
            data["agents"],
        )

    def test_manifest_and_bundle_exclude_test_capabilities(self):
        serialized = MANIFEST.read_text(encoding="utf-8")
        for excluded in ("hmos-integration-test", "self-tester", "self-test-fixer"):
            self.assertNotIn(excluded, serialized)
        self.assertFalse((BUNDLE / "agents/self-tester.md").exists())
        self.assertFalse((BUNDLE / "agents/self-test-fixer.md").exists())

    def test_manifest_entries_exist(self):
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
        skills_root = ROOT / "Skills/android-to-arkts-official"
        for skill in data["skills"]:
            self.assertTrue((skills_root / skill / "SKILL.md").is_file(), skill)
        for agent in data["agents"]:
            self.assertTrue((BUNDLE / "agents" / f"{agent}.md").is_file(), agent)
        self.assertTrue((BUNDLE / "agents/scripts/platform_query.mjs").is_file())
        self.assertTrue((BUNDLE / "agents/scripts/hmos-precheck/index.mjs").is_file())


if __name__ == "__main__":
    unittest.main()
