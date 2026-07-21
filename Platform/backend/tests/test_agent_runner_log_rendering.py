from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.agent_runner import AgentRunner


class FixedTimeAgentRunner(AgentRunner):
    def _ts(self) -> str:
        return "15:24:41"


class ToolUseRenderingTests(unittest.TestCase):
    def setUp(self):
        self.runner = FixedTimeAgentRunner()

    def render(self, tool: str, state: dict) -> list[str]:
        event = {
            "type": "tool_use",
            "part": {"type": "tool", "tool": tool, "state": state},
        }
        return list(self.runner._format_opencode_event(event, json.dumps(event)))

    def test_read_event_shows_file_and_short_content(self):
        lines = self.render("read", {
            "status": "completed",
            "input": {"filePath": "/workspace/SKILL.md"},
            "output": "# Analyst\nAnalyze the Android source project.",
        })

        self.assertEqual(lines[0], "[15:24:41] 🔧 Read · completed")
        self.assertIn("  │ File: /workspace/SKILL.md", lines)
        self.assertIn("  │ # Analyst", lines)
        self.assertIn("  │ Analyze the Android source project.", lines)
        self.assertFalse(any("\"type\": \"tool_use\"" in line for line in lines))

    def test_tool_specific_inputs_are_labeled(self):
        cases = [
            ("bash", {"command": "./gradlew test"}, "Command: ./gradlew test"),
            ("grep", {"pattern": "Navigation", "path": "composeApp/src"}, "Pattern: Navigation"),
            ("write", {"filePath": "/workspace/App.kt", "content": "fun App() = Unit"}, "File: /workspace/App.kt"),
            ("skill", {"name": "android-project-analyst-team"}, "Skill: android-project-analyst-team"),
        ]

        for tool, tool_input, expected in cases:
            with self.subTest(tool=tool):
                lines = self.render(tool, {"status": "completed", "input": tool_input})
                self.assertTrue(any(expected in line for line in lines), lines)

    def test_failed_event_shows_error(self):
        lines = self.render("read", {
            "status": "failed",
            "input": {"filePath": "/workspace/missing.md"},
            "error": "File not found",
        })

        self.assertEqual(lines[0], "[15:24:41] 🔧 Read · failed")
        self.assertIn("  │ ✗ File not found", lines)

    def test_long_output_keeps_head_and_tail_with_size_summary(self):
        output = "\n".join(f"line {number}" for number in range(1, 46))
        lines = self.render("bash", {
            "status": "completed",
            "input": {"command": "generate-output"},
            "output": output,
        })

        self.assertIn("  │ line 1", lines)
        self.assertIn("  │ line 30", lines)
        self.assertNotIn("  │ line 31", lines)
        self.assertIn("  │ … 5 lines omitted …", lines)
        self.assertIn("  │ line 36", lines)
        self.assertIn("  │ line 45", lines)
        self.assertTrue(any("45 lines" in line and "bytes" in line for line in lines), lines)

    def test_long_single_line_output_is_bounded(self):
        output = "x" * 20000
        lines = self.render("bash", {
            "status": "completed",
            "input": {"command": "emit-minified-json"},
            "output": output,
        })

        rendered = "\n".join(lines)
        self.assertLess(len(rendered), 13000)
        self.assertIn("characters omitted", rendered)
        self.assertIn("20000 bytes", rendered)

    def test_sensitive_inputs_are_redacted_recursively(self):
        lines = self.render("custom", {
            "status": "completed",
            "input": {
                "url": "https://example.test",
                "headers": {"Authorization": "Bearer secret-value"},
                "api_key": "sk-secret",
            },
        })

        rendered = "\n".join(lines)
        self.assertNotIn("secret-value", rendered)
        self.assertNotIn("sk-secret", rendered)
        self.assertGreaterEqual(rendered.count("[REDACTED]"), 2)

    def test_rendered_skill_line_remains_detectable(self):
        lines = self.render("skill", {
            "status": "completed",
            "input": {"name": "android-project-analyst-team"},
        })

        detected = [
            self.runner._detect_skill(line, ["android-project-analyst-team"])
            for line in lines
        ]

        self.assertIn("android-project-analyst-team", detected)


class StderrLogFilteringTests(unittest.TestCase):
    def setUp(self):
        self.runner = FixedTimeAgentRunner()

    def test_suppresses_known_initialization_info(self):
        noisy_lines = [
            'timestamp="2026-07-14 15:24:29" level=INFO run=abc message=loading path=/Users/me/.deveco/deveco.json',
            'timestamp="2026-07-14 15:24:29" level=INFO run=abc message=loading path=/Users/me/.deveco/deveco.jsonc',
            'timestamp="2026-07-14 15:24:29" level=INFO run=abc message="all LSPs are disabled"',
            'timestamp="2026-07-14 15:24:29" level=INFO run=abc message="all formatters are disabled"',
            'timestamp="2026-07-14 15:24:29" level=INFO run=abc message=init',
        ]

        for line in noisy_lines:
            with self.subTest(line=line):
                self.assertIsNone(self.runner._normalize_opencode_stderr(line))

    def test_removes_embedded_timestamp_from_meaningful_log(self):
        line = 'timestamp="2026-07-14 15:24:29" level=WARN run=abc message="retrying connection"'

        normalized = self.runner._normalize_opencode_stderr(line)

        self.assertEqual(normalized, 'level=WARN run=abc message="retrying connection"')

    def test_does_not_suppress_warning_with_noise_like_message(self):
        line = 'timestamp="2026-07-14 15:24:29" level=WARN run=abc message=init'

        normalized = self.runner._normalize_opencode_stderr(line)

        self.assertEqual(normalized, 'level=WARN run=abc message=init')


class MergedStreamLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_returns_when_stdout_and_stderr_reach_eof(self):
        class FinishedProcess:
            def __init__(self):
                self.stdout = asyncio.StreamReader()
                self.stderr = asyncio.StreamReader()

        proc = FinishedProcess()
        proc.stdout.feed_eof()
        proc.stderr.feed_eof()

        async def collect_output():
            return [
                line
                async for line in FixedTimeAgentRunner()._stream_opencode_merged(proc)
            ]

        lines = await asyncio.wait_for(collect_output(), timeout=1)

        self.assertEqual(lines, [])


if __name__ == "__main__":
    unittest.main()
