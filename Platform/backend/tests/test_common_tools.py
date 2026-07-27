from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from tools.deveco import (
    clean_process_output,
    deveco_mcp_entry,
    resolve_emulator,
    resolve_mcp_config,
)
from tools.files import atomic_write_json_object
from tools.git import clone_repository
from tools.figma import AnchorFigmaTool, FigmaToolError, parse_figma_reference
from utils.task_supervisor import TaskSupervisor


class GitToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_local_clone_is_supervised_and_leaves_no_runtime_handle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            subprocess.run(
                ["git", "init", str(source)],
                check=True,
                capture_output=True,
            )
            (source / "README.md").write_text("fixture\n", encoding="utf-8")
            subprocess.run(
                ["git", "-C", str(source), "add", "README.md"],
                check=True,
                capture_output=True,
            )
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(source),
                    "-c",
                    "user.name=Test",
                    "-c",
                    "user.email=test@example.invalid",
                    "commit",
                    "-m",
                    "fixture",
                ],
                check=True,
                capture_output=True,
            )
            target = root / "target"
            supervisor = TaskSupervisor()

            result = await clone_repository(
                str(source),
                target,
                supervisor=supervisor,
                task_id="git-task",
                node_id="clone",
            )

            self.assertEqual(0, result.returncode)
            self.assertEqual("fixture\n", (target / "README.md").read_text())
            self.assertEqual([], supervisor.list_managed("git-task"))


class _FakeMcpClient:
    def __init__(self):
        self.calls = []

    async def call_tool_by_key(
        self,
        configs,
        key,
        tool,
        arguments,
        **kwargs,
    ):
        self.calls.append((configs, key, tool, arguments, kwargs))
        return {"tool": tool}


class FigmaToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_parses_reference_and_calls_typed_anchor_tools(self):
        reference = parse_figma_reference(
            "https://www.figma.com/design/AbC123/Test?node-id=8-5742"
        )
        self.assertEqual("AbC123", reference.file_key)
        self.assertEqual("8:5742", reference.api_node_id)
        client = _FakeMcpClient()
        tool = AnchorFigmaTool(client)
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            await tool.convert_to_jsx([], reference, workspace)
            await tool.fetch_screenshot([], reference, workspace)
        self.assertEqual(
            ["figma_to_code_convert", "figma_to_code_fetch_screenshot"],
            [call[2] for call in client.calls],
        )

    async def test_rejects_url_without_file_key(self):
        with self.assertRaises(FigmaToolError):
            parse_figma_reference("https://www.figma.com/community")


class DevEcoToolTests(unittest.TestCase):
    def test_resolves_config_without_mutating_binding(self):
        original = {
            "key": "deveco-mcp-local",
            "env": {"DEVECO_PATH": "/opt/deveco"},
        }
        resolved = resolve_mcp_config([original], Path("/tmp/project"))

        self.assertEqual("/tmp/project", resolved["env"]["PROJECT_PATH"])
        self.assertNotIn("PROJECT_PATH", original["env"])
        entry = deveco_mcp_entry(
            "/tmp/project",
            environment={"DEVECO_PATH": "/opt/deveco"},
        )
        self.assertEqual("/opt/deveco", entry["environment"]["DEVECO_PATH"])

    def test_resolves_explicit_emulator_and_cleans_probe_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            emulator = Path(tmp) / "Emulator"
            emulator.write_text("", encoding="utf-8")
            resolved = resolve_emulator(
                environment={"EMULATOR_PATH": str(emulator)},
                executable_resolver=lambda _: None,
            )
        self.assertEqual(emulator.resolve(), resolved)
        self.assertEqual("failed now", clean_process_output("\x1b[31mfailed\x1b[0m\n now"))


class FileToolTests(unittest.TestCase):
    def test_atomic_json_replaces_complete_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "nested" / "config.json"
            atomic_write_json_object(target, {"before": True})
            atomic_write_json_object(target, {"after": True})
            self.assertEqual('{\n  "after": true\n}\n', target.read_text())


if __name__ == "__main__":
    unittest.main()
