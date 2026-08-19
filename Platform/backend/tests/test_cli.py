"""Unit tests for CLI infrastructure (container, output, parser).

These tests verify that the CLI module can:
1. Build and initialise an ApplicationContainer without FastAPI
2. Parse command-line arguments correctly
3. Format output in JSON and text modes
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


class TestCLIContainer(unittest.TestCase):
    """Test cli/container.py — build_container and init_container."""

    def test_build_container_creates_application_container(self):
        from cli.container import build_container
        from application import ApplicationContainer

        with tempfile.TemporaryDirectory() as tmp:
            container = build_container(data_dir=Path(tmp) / "data")
            self.assertIsInstance(container, ApplicationContainer)
            self.assertTrue(container.settings.data_dir.exists())

    def test_build_container_with_custom_skills_dir(self):
        from cli.container import build_container

        with tempfile.TemporaryDirectory() as tmp:
            skills_dir = Path(tmp) / "custom_skills"
            skills_dir.mkdir()
            container = build_container(
                data_dir=Path(tmp) / "data",
                skills_dir=skills_dir,
            )
            self.assertEqual(container.settings.skills_dir, skills_dir)

    def test_init_container_loads_skills_and_scenarios(self):
        from cli.container import build_container, init_container

        with tempfile.TemporaryDirectory() as tmp:
            container = build_container(data_dir=Path(tmp) / "data")
            init_container(container)
            # SkillManager should be loaded (even if no skills found)
            self.assertTrue(container.skill_manager._loaded)
            # ScenarioService should be loaded
            self.assertTrue(container.scenario_service._loaded)


class TestCLIOutput(unittest.TestCase):
    """Test cli/output.py — JSON and text formatting."""

    def test_print_json_outputs_valid_json(self):
        from cli.output import print_json

        buf = io.StringIO()
        with patch("sys.stdout", buf):
            print_json({"key": "value"})
        data = json.loads(buf.getvalue())
        self.assertEqual(data, {"key": "value"})

    def test_print_json_ok_envelope(self):
        from cli.output import print_json_ok

        buf = io.StringIO()
        with patch("sys.stdout", buf):
            print_json_ok({"task_id": "test-123"})
        data = json.loads(buf.getvalue())
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["data"]["task_id"], "test-123")

    def test_print_json_error_envelope(self):
        from cli.output import print_json_error

        buf = io.StringIO()
        with patch("sys.stdout", buf):
            print_json_error("TEST_ERROR", "something went wrong")
        data = json.loads(buf.getvalue())
        self.assertEqual(data["error"]["code"], "TEST_ERROR")
        self.assertEqual(data["error"]["message"], "something went wrong")

    def test_log_outputs_to_stderr(self):
        from cli.output import log

        buf = io.StringIO()
        with patch("sys.stderr", buf):
            log("test message")
        self.assertIn("test message", buf.getvalue())

    def test_print_table_handles_empty(self):
        from cli.output import print_table

        buf = io.StringIO()
        with patch("sys.stdout", buf):
            print_table([], [("id", "ID")])
        self.assertIn("empty", buf.getvalue().lower())

    def test_print_table_formats_rows(self):
        from cli.output import print_table

        buf = io.StringIO()
        with patch("sys.stdout", buf):
            print_table(
                [{"id": "a", "name": "Alpha"}, {"id": "b", "name": "Beta"}],
                [("id", "ID"), ("name", "Name")],
            )
        output = buf.getvalue()
        self.assertIn("ID", output)
        self.assertIn("Name", output)
        self.assertIn("Alpha", output)
        self.assertIn("Beta", output)


class TestCLIParser(unittest.TestCase):
    """Test cli/__main__.py — argument parser structure."""

    def test_parser_has_required_commands(self):
        from cli.__main__ import build_parser

        parser = build_parser()

        # Test scenario command
        args = parser.parse_args(["scenario", "list"])
        self.assertEqual(args.command, "scenario")
        self.assertEqual(args.subcommand, "list")

        # Test task command
        args = parser.parse_args(["task", "list"])
        self.assertEqual(args.command, "task")
        self.assertEqual(args.subcommand, "list")

        # Test skill command
        args = parser.parse_args(["skill", "list"])
        self.assertEqual(args.command, "skill")

        # Test agent command
        args = parser.parse_args(["agent", "list"])
        self.assertEqual(args.command, "agent")

        # Test init command
        args = parser.parse_args(["init"])
        self.assertEqual(args.command, "init")
        self.assertFalse(args._needs_container)

        # Test version command
        args = parser.parse_args(["version"])
        self.assertEqual(args.command, "version")
        self.assertFalse(args._needs_container)

        # Test serve command
        args = parser.parse_args(["serve"])
        self.assertEqual(args.command, "serve")
        self.assertFalse(args._needs_container)

    def test_parser_supports_json_flag(self):
        from cli.__main__ import build_parser

        parser = build_parser()
        args = parser.parse_args(["--json", "scenario", "list"])
        self.assertTrue(args.json)

    def test_parser_task_create_args(self):
        from cli.__main__ import build_parser

        parser = build_parser()
        args = parser.parse_args([
            "task", "create",
            "--scenario", "dfx-jscrash",
            "--agent", "opencode",
            "--source", "/path/to/src",
            "--target", "/path/to/dst",
            "--device", "DEVICE123",
            "--input", "key=value",
            "--language", "en",
        ])
        self.assertEqual(args.scenario, "dfx-jscrash")
        self.assertEqual(args.agent, "opencode")
        self.assertEqual(args.source, "/path/to/src")
        self.assertEqual(args.target, "/path/to/dst")
        self.assertEqual(args.device, "DEVICE123")
        self.assertEqual(args.input, ["key=value"])
        self.assertEqual(args.language, "en")

    def test_parser_task_start_args(self):
        from cli.__main__ import build_parser

        parser = build_parser()
        args = parser.parse_args([
            "task", "start", "task-abc123",
            "--timeout", "3600",
        ])
        self.assertEqual(args.task_id, "task-abc123")
        self.assertEqual(args.timeout, 3600.0)
        self.assertFalse(args.no_follow)

    def test_task_create_needs_container_and_init(self):
        from cli.__main__ import build_parser

        parser = build_parser()
        args = parser.parse_args([
            "task", "create",
            "--scenario", "test",
            "--agent", "opencode",
            "--source", "/src",
            "--target", "/dst",
        ])
        self.assertTrue(getattr(args, "_needs_container", False))
        self.assertTrue(getattr(args, "_needs_init", False))


class TestCLITaskInputParsing(unittest.TestCase):
    """Test task.py workflow input parsing."""

    def test_parse_workflow_inputs_basic(self):
        from cli.commands.task import _parse_workflow_inputs

        result = _parse_workflow_inputs(["key=value", "name=test"])
        self.assertEqual(result, {"key": "value", "name": "test"})

    def test_parse_workflow_inputs_type_inference(self):
        from cli.commands.task import _parse_workflow_inputs

        result = _parse_workflow_inputs([
            "str_val=hello",
            "int_val=42",
            "bool_true=true",
            "bool_false=false",
        ])
        self.assertEqual(result["str_val"], "hello")
        self.assertEqual(result["int_val"], 42)
        self.assertTrue(result["bool_true"])
        self.assertFalse(result["bool_false"])

    def test_parse_workflow_inputs_empty(self):
        from cli.commands.task import _parse_workflow_inputs

        result = _parse_workflow_inputs([])
        self.assertEqual(result, {})

    def test_parse_workflow_inputs_no_equals(self):
        from cli.commands.task import _parse_workflow_inputs

        result = _parse_workflow_inputs(["invalid"])
        self.assertEqual(result, {})


class TestCLIVersion(unittest.TestCase):
    """Test the version command."""

    def test_version_command_outputs_version(self):
        from cli.__main__ import build_parser

        parser = build_parser()
        args = parser.parse_args(["version"])

        buf = io.StringIO()
        with patch("sys.stdout", buf):
            import types

            ns = types.SimpleNamespace(json=False)
            # cmd_version reads args.json
            args.json = False
            result = args._func(args, None)
        self.assertEqual(result, 0)
        self.assertIn("1.0.1", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
