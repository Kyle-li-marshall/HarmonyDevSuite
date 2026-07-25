"""Step 11 tests: SkillManager discovery and resolution."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.skill_manager import SkillManager


class TestSkillManager(unittest.TestCase):

    def test_load_and_resolve(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            skill1 = sd / "skill-a"
            skill1.mkdir(parents=True)
            (skill1 / "SKILL.md").write_text("# Skill A\n", encoding="utf-8")
            sm = SkillManager(sd)
            sm.load()
            self.assertIn("skill-a", sm.list_all())
            p = sm.resolve("skill-a")
            self.assertIsNotNone(p)
            self.assertTrue((p / "SKILL.md").exists())

    def test_resolve_missing_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            sm = SkillManager(Path(tmp) / "Skills")
            sm.load()
            self.assertIsNone(sm.resolve("nonexistent"))

    def test_grouped_skill_discovered(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            group = sd / "migration"
            skill = group / "android-to-kmp"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("# KMP\n", encoding="utf-8")
            sm = SkillManager(sd)
            sm.load()
            self.assertIn("android-to-kmp", sm.list_all())
            self.assertTrue(sm.is_available("android-to-kmp"))

    def test_hidden_dirs_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            hidden = sd / ".hidden"
            hidden.mkdir(parents=True)
            (hidden / "SKILL.md").write_text("# Hidden\n", encoding="utf-8")
            sm = SkillManager(sd)
            sm.load()
            self.assertNotIn(".hidden", sm.list_all())

    def test_no_skills_dir(self):
        sm = SkillManager(Path("/nonexistent/path"))
        sm.load()
        self.assertEqual(sm.list_all(), [])
        self.assertIsNone(sm.resolve("anything"))


if __name__ == "__main__":
    unittest.main()
