"""Tests for AgentAdapter.extract_diagnostics and per-part timestamp logic."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.agent_adapters import (
    AgentAdapter,
    AgentAdapterRegistry,
    OpenCodeAdapter,
)


class TestBaseAdapterDiagnostics(unittest.TestCase):
    """Base AgentAdapter.extract_diagnostics returns empty list."""

    def test_base_returns_empty(self):
        adapter = AgentAdapter()
        result = adapter.extract_diagnostics("ses_test123")
        self.assertEqual(result, [])


class TestOpenCodeDiagnostics(unittest.TestCase):
    """OpenCodeAdapter.extract_diagnostics extracts WARN/ERROR from log."""

    def _make_log(self, tmpdir: Path, session_id: str, lines: list[str]) -> Path:
        log_dir = tmpdir / "opencode" / "log"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / "opencode.log"
        log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return log_path

    def _make_adapter(self, tmpdir: Path) -> OpenCodeAdapter:
        adapter = OpenCodeAdapter()
        adapter._log_path = lambda: tmpdir / "opencode" / "log" / "opencode.log"
        return adapter

    def test_no_log_file_returns_empty(self):
        adapter = OpenCodeAdapter()
        # Point to non-existent path
        adapter._log_path = lambda: Path("/nonexistent/opencode.log")
        result = adapter.extract_diagnostics("ses_test")
        self.assertEqual(result, [])

    def test_run_id_mapping_and_filter(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            session_id = "ses_abc123"
            lines = [
                f'timestamp=2026-08-28T00:33:23Z level=INFO run=94079c4c '
                f'message=created id={session_id}',
                f'timestamp=2026-08-28T00:33:25Z level=WARN run=94079c4c '
                f'message="failed to list snapshot files" '
                f'diffStderr="error: bad signature"',
                f'timestamp=2026-08-28T00:33:26Z level=ERROR run=other123 '
                f'message="unrelated error"',
                f'timestamp=2026-08-28T00:33:27Z level=WARN run=94079c4c '
                f'message="cleanup failed"',
            ]
            self._make_log(tmpdir, session_id, lines)
            adapter = self._make_adapter(tmpdir)
            result = adapter.extract_diagnostics(session_id)

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["level"], "warn")
        self.assertIn("snapshot", result[0]["message"])
        self.assertEqual(result[1]["level"], "warn")
        self.assertIn("cleanup", result[1]["message"])

    def test_time_bounds_filter(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            session_id = "ses_tbound"
            lines = [
                f'timestamp=2026-08-28T00:30:00Z level=INFO run=aaa111 '
                f'message=created id={session_id}',
                f'timestamp=2026-08-28T00:31:00Z level=WARN run=aaa111 '
                f'message="before bound"',
                f'timestamp=2026-08-28T00:35:00Z level=WARN run=aaa111 '
                f'message="in bound"',
                f'timestamp=2026-08-28T00:40:00Z level=WARN run=aaa111 '
                f'message="after bound"',
            ]
            self._make_log(tmpdir, session_id, lines)
            adapter = self._make_adapter(tmpdir)
            # Bound: 00:32 to 00:38 UTC = 08:32 to 08:38 +08:00
            result = adapter.extract_diagnostics(
                session_id,
                started_at="2026-08-28T08:32:00+08:00",
                finished_at="2026-08-28T08:38:00+08:00",
            )

        self.assertEqual(len(result), 1)
        self.assertIn("in bound", result[0]["message"])

    def test_escaped_quotes_in_message(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            session_id = "ses_escape"
            # message contains escaped quotes: \\"path\\"
            lines = [
                f'timestamp=2026-08-28T00:33:23Z level=INFO run=bbb222 '
                f'message=created id={session_id}',
                f'timestamp=2026-08-28T00:33:25Z level=ERROR run=bbb222 '
                f'message="error in \\"path\\" not found"',
            ]
            self._make_log(tmpdir, session_id, lines)
            adapter = self._make_adapter(tmpdir)
            result = adapter.extract_diagnostics(session_id)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["level"], "error")
        # Raw line is returned verbatim (no field parsing), so escaped
        # quotes appear exactly as written in the log.
        self.assertIn('error in \\"path\\" not found', result[0]["message"])

    def test_no_run_id_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            session_id = "ses_norun"
            lines = [
                f'timestamp=2026-08-28T00:33:25Z level=WARN run=ccc333 '
                f'message="some warning"',
            ]
            self._make_log(tmpdir, session_id, lines)
            adapter = self._make_adapter(tmpdir)
            result = adapter.extract_diagnostics(session_id)

        self.assertEqual(result, [])

    def test_naive_bounds_do_not_raise_and_filter(self):
        """Naive started_at/finished_at must not crash against aware log ts.

        Log timestamps carry a Z suffix (aware UTC).  Passing naive bounds
        previously raised TypeError on comparison; now bounds are
        normalized to aware UTC first.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            session_id = "ses_naive"
            lines = [
                f'timestamp=2026-08-28T00:30:00Z level=INFO run=ddd444 '
                f'message=created id={session_id}',
                f'timestamp=2026-08-28T00:31:00Z level=WARN run=ddd444 '
                f'message="outside"',
                f'timestamp=2026-08-28T00:35:00Z level=WARN run=ddd444 '
                f'message="inside"',
            ]
            self._make_log(tmpdir, session_id, lines)
            adapter = self._make_adapter(tmpdir)
            # Naive bounds covering 00:35 UTC (naive values are treated
            # as UTC deterministically, since production trace-meta.json
            # timestamps always carry an explicit offset).
            result = adapter.extract_diagnostics(
                session_id,
                started_at="2026-08-28T00:34:00",
                finished_at="2026-08-28T00:36:00",
            )

        self.assertEqual(len(result), 1)
        self.assertIn("inside", result[0]["message"])

    def test_session_id_prefix_no_collision(self):
        """ses_abc must not collect run ids from ses_abcdef lines."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            lines = [
                f'timestamp=2026-08-28T00:30:00Z level=INFO run=aaa111 '
                f'message=created id=ses_abcdef',
                f'timestamp=2026-08-28T00:30:05Z level=ERROR run=aaa111 '
                f'message="belongs to abcdef"',
                f'timestamp=2026-08-28T00:31:00Z level=INFO run=bbb222 '
                f'message=created id=ses_abc',
                f'timestamp=2026-08-28T00:31:05Z level=WARN run=bbb222 '
                f'message="belongs to abc"',
            ]
            self._make_log(tmpdir, "ses_abc", lines)
            adapter = self._make_adapter(tmpdir)
            result = adapter.extract_diagnostics("ses_abc")

        self.assertEqual(len(result), 1)
        self.assertIn("belongs to abc", result[0]["message"])


class TestRegistryDiagnosticsFallback(unittest.TestCase):
    """Registry with defaults has extract_diagnostics on OpenCode adapter."""

    def test_registry_get_opencode_has_method(self):
        registry = AgentAdapterRegistry.with_defaults()
        adapter = registry.get("opencode")
        self.assertTrue(hasattr(adapter, "extract_diagnostics"))

    def test_other_adapters_return_empty(self):
        registry = AgentAdapterRegistry.with_defaults()
        for name in ("copilot", "deveco-coder", "jiuwenswarm"):
            adapter = registry.get(name)
            result = adapter.extract_diagnostics("ses_test")
            self.assertEqual(result, [], f"{name} should return empty")


if __name__ == "__main__":
    unittest.main()
