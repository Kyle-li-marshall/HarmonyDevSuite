"""Step 11 tests: authoritative Skill discovery and loading."""
from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.skill_manager import (
    SkillCatalogError,
    SkillManager,
    SkillPullError,
    SOURCE_METADATA_FILE,
    _filesystem_path,
    _remove_tree,
)
from routes import skills as skill_routes


class TestSkillManager(unittest.TestCase):

    @unittest.skipUnless(sys.platform == "win32", "Windows path format")
    def test_filesystem_path_converts_unc_for_long_paths(self):
        with mock.patch("services.skill_manager.Path.resolve", return_value=r"\\server\share\Skills"):
            self.assertEqual(
                r"\\?\UNC\server\share\Skills",
                _filesystem_path(Path("unused")),
            )

    def test_remove_tree_retries_read_only_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "read-only-tree"
            tree.mkdir()
            item = tree / "SKILL.md"
            item.write_text("# Test\n", encoding="utf-8")
            item.chmod(0o444)
            _remove_tree(tree)
            self.assertFalse(tree.exists())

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

    def test_list_route_supports_symlinked_skills_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "Skills"
            skill = target / "migration" / "android-to-arkts"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("# ArkTS\n", encoding="utf-8")
            link = root / ".skills"
            try:
                link.symlink_to(target, target_is_directory=True)
            except OSError as exc:
                self.skipTest(f"symlinks are unavailable: {exc}")

            manager = SkillManager(link)
            manager.load()
            with mock.patch.object(skill_routes, "SKILLS_DIR", link):
                payload = asyncio.run(skill_routes.list_skills(manager))

            self.assertEqual(
                payload["categories"]["migration"]["skills"][0]["name"],
                "android-to-arkts",
            )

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
                "companion agent root escapes .skills directory",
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

    # --- Source tracking tests ---

    def test_source_defaults_to_local(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            skill = sd / "my-skill"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("# Local\n", encoding="utf-8")
            sm = SkillManager(sd)
            sm.load()
            loaded = sm.require("my-skill")
            self.assertEqual("local", loaded.source)

    def test_source_inferred_from_matrix_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            skill = sd / "matrix" / "remote-skill"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("# Remote\n", encoding="utf-8")
            sm = SkillManager(sd)
            sm.load()
            loaded = sm.require("remote-skill")
            self.assertEqual("matrix", loaded.source)

    def test_source_inferred_from_modelscope_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            skill = sd / "modelscope" / "ms-skill"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("# MS\n", encoding="utf-8")
            sm = SkillManager(sd)
            sm.load()
            loaded = sm.require("ms-skill")
            self.assertEqual("modelscope", loaded.source)

    def test_source_metadata_file_overrides_directory_inference(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            skill = sd / "matrix" / "tagged-skill"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("# Tagged\n", encoding="utf-8")
            (skill / SOURCE_METADATA_FILE).write_text(
                json.dumps({"platform": "modelscope"}),
                encoding="utf-8",
            )
            sm = SkillManager(sd)
            sm.load()
            loaded = sm.require("tagged-skill")
            self.assertEqual("modelscope", loaded.source)

    def test_source_metadata_with_invalid_json_falls_back_to_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            skill = sd / "matrix" / "broken-meta"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("# Broken\n", encoding="utf-8")
            (skill / SOURCE_METADATA_FILE).write_text(
                "{invalid json",
                encoding="utf-8",
            )
            sm = SkillManager(sd)
            sm.load()
            loaded = sm.require("broken-meta")
            self.assertEqual("matrix", loaded.source)

    # --- Pull validation tests ---

    def test_pull_rejects_unknown_platform(self):
        with tempfile.TemporaryDirectory() as tmp:
            sm = SkillManager(Path(tmp) / "Skills")
            sm.load()
            with self.assertRaisesRegex(SkillPullError, "Unsupported remote platform"):
                sm.pull_skill("gitlab", "test", "https://gitcode.com/x/y")

    def test_pull_rejects_invalid_skill_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            sm = SkillManager(Path(tmp) / "Skills")
            sm.load()
            with self.assertRaisesRegex(SkillPullError, "Invalid skill name"):
                sm.pull_skill("matrix", "../escape", "https://gitcode.com/x/y")

    def test_pull_rejects_non_https_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            sm = SkillManager(Path(tmp) / "Skills")
            sm.load()
            with self.assertRaisesRegex(SkillPullError, "must use HTTPS"):
                sm.pull_skill("matrix", "test", "http://gitcode.com/x/y")

    def test_pull_rejects_untrusted_domain(self):
        with tempfile.TemporaryDirectory() as tmp:
            sm = SkillManager(Path(tmp) / "Skills")
            sm.load()
            with self.assertRaisesRegex(SkillPullError, "not trusted"):
                sm.pull_skill("matrix", "test", "https://evil.com/x/y")

    def test_pull_returns_existing_when_already_pulled_from_same_platform(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            existing = sd / "matrix" / "existing"
            existing.mkdir(parents=True)
            (existing / "SKILL.md").write_text("# Existing\n", encoding="utf-8")
            sm = SkillManager(sd)
            sm.load()

            def fake_clone(repo, dest, **kwargs):
                self.fail("Should not clone when skill already exists")

            with mock.patch.object(
                SkillManager, "_clone_repository", staticmethod(fake_clone)
            ):
                pulled = sm.pull_skill(
                    "matrix", "existing", "https://gitcode.com/x/y"
                )
            self.assertEqual("existing", pulled.name)
            self.assertEqual("matrix", pulled.source)

    # --- Pull with mocked git clone ---

    def test_clone_rejects_failed_checkout_even_when_git_directory_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "partial-clone"
            (dest / ".git").mkdir(parents=True)
            process = mock.Mock()
            process.stderr = iter(["fatal: Filename too long\n"])
            process.returncode = 1
            with mock.patch(
                "services.skill_manager.subprocess.Popen", return_value=process
            ) as popen:
                with self.assertRaisesRegex(SkillPullError, "Git clone failed"):
                    SkillManager._clone_repository(
                        "https://gitcode.com/org/repo", dest
                    )
            self.assertIn("core.longpaths=true", popen.call_args.args[0])

    def test_pull_copies_skill_and_writes_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            sm = SkillManager(sd)
            sm.load()

            fake_repo = Path(tmp) / "fake-repo"
            skill_content = fake_repo / "pulled-skill"
            skill_content.mkdir(parents=True)
            (skill_content / "SKILL.md").write_text(
                "# Pulled\n", encoding="utf-8"
            )
            (skill_content / "references").mkdir()
            (skill_content / "references" / "guide.md").write_text(
                "# Guide\n", encoding="utf-8"
            )
            git_object = skill_content / ".git" / "objects" / "read-only"
            git_object.parent.mkdir(parents=True)
            git_object.write_text("git object", encoding="utf-8")
            git_object.chmod(0o444)

            def fake_clone(repo, dest, **kwargs):
                import shutil
                shutil.copytree(str(fake_repo), str(dest), dirs_exist_ok=True)

            with mock.patch.object(
                SkillManager, "_clone_repository", staticmethod(fake_clone)
            ):
                pulled = sm.pull_skill(
                    "matrix",
                    "pulled-skill",
                    "https://gitcode.com/org/repo",
                    remote_id="abc123",
                )

            self.assertEqual("pulled-skill", pulled.name)
            self.assertEqual("matrix", pulled.source)
            target = sd / "matrix" / "pulled-skill"
            self.assertTrue((target / "SKILL.md").exists())
            self.assertTrue((target / "references" / "guide.md").exists())
            meta = json.loads(
                (target / SOURCE_METADATA_FILE).read_text(encoding="utf-8")
            )
            self.assertEqual("matrix", meta["platform"])
            self.assertEqual("abc123", meta["remote_id"])
            self.assertEqual(
                "https://gitcode.com/org/repo", meta["repository"]
            )
            self.assertFalse((target / ".git").exists())

    @unittest.skipUnless(sys.platform == "win32", "Windows long-path behavior")
    def test_pull_copies_deep_remote_skill_tree_on_windows(self):
        import shutil

        tmp = Path(tempfile.mkdtemp())
        try:
            sd = tmp / "Skills"
            sm = SkillManager(sd)
            sm.load()

            fake_repo = tmp / "fake-repo"
            skill_content = fake_repo / "deep-skill"
            skill_content.mkdir(parents=True)
            (skill_content / "SKILL.md").write_text("# Deep\n", encoding="utf-8")
            deep_file = skill_content
            for index in range(9):
                deep_file /= f"dependency-segment-{index:02d}-with-a-long-name"
            deep_file /= "payload.txt"
            Path(_filesystem_path(deep_file.parent)).mkdir(parents=True)
            Path(_filesystem_path(deep_file)).write_text("payload", encoding="utf-8")
            self.assertGreater(len(str(deep_file)), 260)

            def fake_clone(repo, dest, **kwargs):
                import shutil
                shutil.copytree(
                    _filesystem_path(fake_repo),
                    _filesystem_path(dest),
                    dirs_exist_ok=True,
                )

            with mock.patch.object(
                SkillManager, "_clone_repository", staticmethod(fake_clone)
            ):
                pulled = sm.pull_skill(
                    "matrix",
                    "deep-skill",
                    "https://gitcode.com/org/repo",
                )

            installed = pulled.path.relative_to(sd) / deep_file.relative_to(skill_content)
            self.assertEqual(
                "payload",
                Path(_filesystem_path(sd / installed)).read_text(encoding="utf-8"),
            )
        finally:
            shutil.rmtree(_filesystem_path(tmp), ignore_errors=True)

    def test_pull_returns_existing_if_already_pulled(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            skill = sd / "matrix" / "already-here"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("# Here\n", encoding="utf-8")
            (skill / SOURCE_METADATA_FILE).write_text(
                json.dumps({"platform": "matrix"}),
                encoding="utf-8",
            )
            sm = SkillManager(sd)
            sm.load()

            def fake_clone(repo, dest, **kwargs):
                self.fail("Should not clone when skill already exists")

            with mock.patch.object(
                SkillManager, "_clone_repository", staticmethod(fake_clone)
            ):
                pulled = sm.pull_skill(
                    "matrix",
                    "already-here",
                    "https://gitcode.com/org/repo",
                )
            self.assertEqual("matrix", pulled.source)

    def test_pull_force_overwrites_existing_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            skill = sd / "matrix" / "overwrite-me"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("# Old\n", encoding="utf-8")
            (skill / SOURCE_METADATA_FILE).write_text(
                json.dumps({"platform": "matrix"}),
                encoding="utf-8",
            )
            sm = SkillManager(sd)
            sm.load()

            # Skill loaded with old content
            loaded = sm.resolve("overwrite-me")
            self.assertIsNotNone(loaded)

            fake_repo = Path(tmp) / "fake-repo"
            new_content = fake_repo / "overwrite-me"
            new_content.mkdir(parents=True)
            (new_content / "SKILL.md").write_text(
                "# New Version\n", encoding="utf-8"
            )

            def fake_clone(repo, dest, **kwargs):
                import shutil
                shutil.copytree(str(fake_repo), str(dest), dirs_exist_ok=True)

            with mock.patch.object(
                SkillManager, "_clone_repository", staticmethod(fake_clone)
            ):
                pulled = sm.pull_skill(
                    "matrix",
                    "overwrite-me",
                    "https://gitcode.com/org/repo",
                    force=True,
                )

            self.assertEqual("overwrite-me", pulled.name)
            self.assertEqual("matrix", pulled.source)
            # New content should have replaced old
            self.assertEqual(
                "# New Version\n",
                (skill / "SKILL.md").read_text(encoding="utf-8"),
            )

    def test_pull_fails_when_no_skill_md_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "Skills"
            sm = SkillManager(sd)
            sm.load()

            fake_repo = Path(tmp) / "fake-repo"

            def fake_clone(repo, dest, **kwargs):
                dest.mkdir(parents=True, exist_ok=True)
                (dest / "README.md").write_text("no skill", encoding="utf-8")

            with mock.patch.object(
                SkillManager, "_clone_repository", staticmethod(fake_clone)
            ):
                with self.assertRaisesRegex(
                    SkillPullError, "No SKILL.md found"
                ):
                    sm.pull_skill(
                        "matrix",
                        "no-skill",
                        "https://gitcode.com/org/repo",
                    )


if __name__ == "__main__":
    unittest.main()
