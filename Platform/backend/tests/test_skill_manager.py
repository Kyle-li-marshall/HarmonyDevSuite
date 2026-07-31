"""Step 11 tests: authoritative Skill discovery and loading."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.skill_manager import SkillCatalogError, SkillManager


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
            loaded = sm.resolve("skill-a")
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.name, "skill-a")
            self.assertEqual(loaded.path, skill1.resolve())
            self.assertEqual(loaded.instructions, "# Skill A\n")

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

    def test_loads_declared_companion_agents_from_canonical_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            group = sd / "migration"
            skill = group / "orchestrator"
            agents = group / "_bundle" / "agents"
            skill.mkdir(parents=True)
            agents.mkdir(parents=True)
            (skill / "SKILL.md").write_text("# Orchestrator\n", encoding="utf-8")
            (agents / "worker.md").write_text(
                "---\nname: worker\n---\n\n# Worker\n",
                encoding="utf-8",
            )
            (skill / "companion-agents.json").write_text(
                json.dumps(
                    {
                        "version": 1,
                        "root": "../_bundle/agents",
                        "agents": ["worker"],
                    }
                ),
                encoding="utf-8",
            )

            sm = SkillManager(sd)
            sm.load()
            loaded = sm.require("orchestrator")

            self.assertEqual(["worker"], [agent.name for agent in loaded.companion_agents])
            self.assertIn("# Worker", loaded.companion_agents[0].instructions)
            self.assertEqual(agents.resolve(), loaded.companion_agent_root)

    def test_companion_agent_manifest_cannot_escape_skills_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            skill = sd / "orchestrator"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("# Orchestrator\n", encoding="utf-8")
            (skill / "companion-agents.json").write_text(
                json.dumps(
                    {
                        "version": 1,
                        "root": "../../outside",
                        "agents": ["worker"],
                    }
                ),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(
                SkillCatalogError,
                "companion agent root escapes Skills directory",
            ):
                SkillManager(sd).load()

    def test_reference_material_is_not_misidentified_as_a_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            reference = sd / "group" / "skill" / "references" / "api"
            reference.mkdir(parents=True)
            (reference / "SKILL.md").write_text(
                "# API documentation\n",
                encoding="utf-8",
            )
            sm = SkillManager(sd)
            sm.load()
            self.assertNotIn("api", sm.list_all())

    def test_duplicate_names_fail_without_replacing_previous_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            original = sd / "original"
            original.mkdir(parents=True)
            (original / "SKILL.md").write_text("# Original\n", encoding="utf-8")
            sm = SkillManager(sd)
            sm.load()

            first = sd / "group-a" / "duplicate"
            second = sd / "group-b" / "duplicate"
            first.mkdir(parents=True)
            second.mkdir(parents=True)
            (first / "SKILL.md").write_text("# First\n", encoding="utf-8")
            (second / "SKILL.md").write_text("# Second\n", encoding="utf-8")

            with self.assertRaisesRegex(
                SkillCatalogError,
                "Duplicate Skill name 'duplicate'",
            ):
                sm.load()
            self.assertEqual(
                sm.resolve("original").instructions,
                "# Original\n",
            )

    def test_hidden_dirs_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            hidden = sd / ".hidden"
            hidden.mkdir(parents=True)
            (hidden / "SKILL.md").write_text("# Hidden\n", encoding="utf-8")
            sm = SkillManager(sd)
            sm.load()
            self.assertNotIn(".hidden", sm.list_all())

    def test_hidden_parent_dirs_are_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            hidden = sd / "group" / ".cache" / "hidden"
            hidden.mkdir(parents=True)
            (hidden / "SKILL.md").write_text("# Hidden\n", encoding="utf-8")
            sm = SkillManager(sd)
            sm.load()
            self.assertNotIn("hidden", sm.list_all())

    def test_no_skills_dir(self):
        sm = SkillManager(Path("/nonexistent/path"))
        sm.load()
        self.assertEqual(sm.list_all(), [])
        self.assertIsNone(sm.resolve("anything"))


if __name__ == "__main__":
    unittest.main()
