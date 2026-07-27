"""Regression tests for SecretResolver (SEC-03).

Covers the priority chain (process env > .env > None), atomic writes,
reload semantics, source reporting, and the rule that secrets are never
echoed through the diagnostics API.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from utils.secret_resolver import SecretResolver


class TestSecretResolver(unittest.TestCase):
    def setUp(self):
        # Snapshot and clear any process env var that could interfere.
        self._saved_env = {}
        for key in ("UI_VISUAL_MODEL_API_KEY", "FIGMA_ACCESS_TOKEN", "TEST_SECRET"):
            if key in os.environ:
                self._saved_env[key] = os.environ[key]
                del os.environ[key]

    def tearDown(self):
        # Restore.
        for key, value in self._saved_env.items():
            os.environ[key] = value
        for key in ("UI_VISUAL_MODEL_API_KEY", "FIGMA_ACCESS_TOKEN", "TEST_SECRET"):
            if key not in self._saved_env:
                os.environ.pop(key, None)

    def test_returns_none_when_no_env_and_no_dotenv(self):
        resolver = SecretResolver(Path("/tmp/does-not-exist.env"))
        self.assertIsNone(resolver.resolve("TEST_SECRET"))
        self.assertFalse(resolver.is_configured("TEST_SECRET"))
        self.assertIsNone(resolver.source("TEST_SECRET"))

    def test_returns_none_for_empty_env_var(self):
        os.environ["TEST_SECRET"] = ""
        resolver = SecretResolver(Path("/tmp/does-not-exist.env"))
        self.assertIsNone(resolver.resolve("TEST_SECRET"))
        self.assertFalse(resolver.is_configured("TEST_SECRET"))

    def test_returns_none_for_empty_dotenv_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text("TEST_SECRET=\n", encoding="utf-8")
            resolver = SecretResolver(env_path)
            self.assertIsNone(resolver.resolve("TEST_SECRET"))
            self.assertFalse(resolver.is_configured("TEST_SECRET"))

    def test_dotenv_value_resolved(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text("TEST_SECRET=abc123\n", encoding="utf-8")
            resolver = SecretResolver(env_path)
            self.assertEqual(resolver.resolve("TEST_SECRET"), "abc123")
            self.assertTrue(resolver.is_configured("TEST_SECRET"))
            self.assertEqual(resolver.source("TEST_SECRET"), "dotenv")

    def test_process_env_takes_priority_over_dotenv(self):
        os.environ["TEST_SECRET"] = "from_process"
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text("TEST_SECRET=from_dotenv\n", encoding="utf-8")
            resolver = SecretResolver(env_path)
            self.assertEqual(resolver.resolve("TEST_SECRET"), "from_process")
            self.assertEqual(resolver.source("TEST_SECRET"), "process_env")

    def test_quoted_values_unwrapped(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text(
                'TEST_SECRET="double quoted"\nOTHER=\'single quoted\'\n',
                encoding="utf-8",
            )
            resolver = SecretResolver(env_path)
            self.assertEqual(resolver.resolve("TEST_SECRET"), "double quoted")
            self.assertEqual(resolver.resolve("OTHER"), "single quoted")

    def test_comments_and_blank_lines_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text(
                "# this is a comment\n\nTEST_SECRET=abc\n# another\n",
                encoding="utf-8",
            )
            resolver = SecretResolver(env_path)
            self.assertEqual(resolver.resolve("TEST_SECRET"), "abc")

    def test_malformed_lines_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text(
                "NO_EQUALS_HERE\nTEST_SECRET=abc\n",
                encoding="utf-8",
            )
            resolver = SecretResolver(env_path)
            self.assertEqual(resolver.resolve("TEST_SECRET"), "abc")

    def test_set_writes_new_key_atomically(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            resolver = SecretResolver(env_path)
            resolver.set("TEST_SECRET", "new_value")
            self.assertTrue(env_path.exists())
            self.assertEqual(env_path.read_text(encoding="utf-8"), "TEST_SECRET=new_value\n")
            self.assertEqual(resolver.resolve("TEST_SECRET"), "new_value")

    def test_set_updates_existing_key_preserving_others(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text(
                "FIRST_KEY=one\nTEST_SECRET=old\nTHIRD_KEY=three\n",
                encoding="utf-8",
            )
            resolver = SecretResolver(env_path)
            resolver.set("TEST_SECRET", "new_value")
            content = env_path.read_text(encoding="utf-8")
            self.assertIn("FIRST_KEY=one", content)
            self.assertIn("TEST_SECRET=new_value", content)
            self.assertNotIn("TEST_SECRET=old", content)
            self.assertIn("THIRD_KEY=three", content)

    def test_set_creates_parent_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / "nested" / "dir" / ".env"
            resolver = SecretResolver(env_path)
            resolver.set("TEST_SECRET", "x")
            self.assertTrue(env_path.exists())

    def test_set_file_permissions_are_0600(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            resolver = SecretResolver(env_path)
            resolver.set("TEST_SECRET", "x")
            mode = env_path.stat().st_mode & 0o777
            self.assertEqual(mode, 0o600)

    def test_reload_picks_up_new_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text("TEST_SECRET=old\n", encoding="utf-8")
            resolver = SecretResolver(env_path)
            self.assertEqual(resolver.resolve("TEST_SECRET"), "old")
            # External edit.
            env_path.write_text("TEST_SECRET=new\n", encoding="utf-8")
            # Cache returns old until reload.
            self.assertEqual(resolver.resolve("TEST_SECRET"), "old")
            resolver.reload()
            self.assertEqual(resolver.resolve("TEST_SECRET"), "new")

    def test_source_returns_none_when_unset(self):
        resolver = SecretResolver(Path("/tmp/does-not-exist.env"))
        self.assertIsNone(resolver.source("TEST_SECRET"))

    def test_source_does_not_leak_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text("TEST_SECRET=super-secret-value\n", encoding="utf-8")
            resolver = SecretResolver(env_path)
            src = resolver.source("TEST_SECRET")
            self.assertNotIn("super-secret-value", src)
            self.assertEqual(src, "dotenv")

    def test_known_keys_returns_sorted_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text(
                "BETA=2\nALPHA=1\nGAMMA=3\n",
                encoding="utf-8",
            )
            resolver = SecretResolver(env_path)
            self.assertEqual(list(resolver.known_keys()), ["ALPHA", "BETA", "GAMMA"])

    def test_set_with_empty_name_raises(self):
        resolver = SecretResolver(Path("/tmp/x"))
        with self.assertRaises(ValueError):
            resolver.set("", "value")

    def test_set_without_env_path_raises(self):
        resolver = SecretResolver(None)
        with self.assertRaises(RuntimeError):
            resolver.set("X", "y")

    def test_set_with_non_string_value_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            resolver = SecretResolver(Path(tmp) / ".env")
            with self.assertRaises(TypeError):
                resolver.set("X", 123)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
