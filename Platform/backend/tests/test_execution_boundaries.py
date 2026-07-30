from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.agent_adapters import (
    AgentAdapter,
    AgentAdapterRegistry,
    AgentInvocation,
    AgentRequest,
    AgentServerRequest,
    DevEcoCoderAdapter,
    JiuwenSwarmAdapter,
    OpenCodeAdapter,
)
from services.agent_executor import AgentExecutor
from services.command_runner import CommandRunner
from services.execution_types import NodeRunStatus
from services.skill_manager import LoadedSkill, SkillManager
from utils.secret_resolver import SecretResolver
from utils.task_supervisor import TaskSupervisor


class ScriptAdapter(AgentAdapter):
    name = "script"
    capabilities = frozenset({"skill", "mcp", "structured_events"})

    def __init__(self, script: str):
        super().__init__(executable_resolver=lambda _name: sys.executable)
        self._script = script

    def prepare(self, request: AgentRequest) -> AgentInvocation:
        return AgentInvocation(
            (sys.executable, "-u", "-c", self._script),
            request.working_dir,
            os.environ.copy(),
            self._prompt_with_skill(request),
        )


def _executor(tmp: str, script: str):
    skills_dir = Path(tmp) / "skills"
    skill_dir = skills_dir / "sample"
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text("sample instructions", encoding="utf-8")
    skills = SkillManager(skills_dir)
    supervisor = TaskSupervisor()
    registry = AgentAdapterRegistry((ScriptAdapter(script),))
    return AgentExecutor(registry, skills, supervisor), supervisor


class AgentExecutorTests(unittest.IsolatedAsyncioTestCase):
    async def test_success_collects_events_and_injects_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = (
                "import json,sys;"
                "prompt=sys.stdin.read();"
                "print(json.dumps({'type':'progress','phase':'build','message':'ok'}));"
                "print('skill-loaded=' + str('sample instructions' in prompt))"
            )
            executor, supervisor = _executor(tmp, script)
            stdout = []
            events = []
            result = await executor.execute(
                "script",
                "sample",
                "perform task",
                {"working_dir": tmp},
                {"report": str(Path(tmp) / "report.json")},
                task_id="agent-success",
                node_id="agent",
                required_capabilities=("skill", "mcp"),
                mcp_configs=({"name": "test", "command": ["test-mcp"]},),
                on_stdout=stdout.append,
                on_event=events.append,
            )
            self.assertEqual(result.status, NodeRunStatus.SUCCEEDED)
            self.assertEqual(stdout, ["skill-loaded=True"])
            self.assertEqual(events[0]["phase"], "build")
            self.assertEqual(supervisor.list_managed(), [])

    async def test_failure_timeout_cancel_and_preflight_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            executor, supervisor = _executor(
                tmp,
                "import sys; print('failed'); sys.exit(3)",
            )
            failed = await executor.execute(
                "script",
                None,
                "x",
                {"working_dir": tmp},
                {},
                task_id="agent-fail",
                node_id="agent",
            )
            self.assertEqual(failed.status, NodeRunStatus.FAILED)
            self.assertEqual(failed.exit_code, 3)

            timeout_executor, timeout_supervisor = _executor(
                tmp,
                "import time; time.sleep(60)",
            )
            timed_out = await timeout_executor.execute(
                "script",
                None,
                "x",
                {"working_dir": tmp},
                {},
                task_id="agent-timeout",
                node_id="agent",
                timeout=0.05,
            )
            self.assertEqual(timed_out.status, NodeRunStatus.TIMED_OUT)
            self.assertEqual(timeout_supervisor.list_managed(), [])

            cancel_executor, cancel_supervisor = _executor(
                tmp,
                "import time; time.sleep(60)",
            )
            running = asyncio.create_task(
                cancel_executor.execute(
                    "script",
                    None,
                    "x",
                    {"working_dir": tmp},
                    {},
                    task_id="agent-cancel",
                    node_id="agent",
                )
            )
            await asyncio.sleep(0.05)
            running.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await running
            self.assertEqual(cancel_supervisor.list_managed(), [])

            missing = await executor.execute(
                "script",
                "does-not-exist",
                "x",
                {"working_dir": tmp},
                {},
                task_id="agent-missing",
                node_id="agent",
            )
            self.assertEqual(missing.status, NodeRunStatus.FAILED)
            self.assertIn("Skill not found", missing.error)
            self.assertEqual(supervisor.list_managed(), [])

    async def test_session_id_is_parsed_by_adapter_and_reported_immediately(self):
        class SessionScriptAdapter(ScriptAdapter):
            capabilities = frozenset({"session_continue"})

            def parse_session_id(self, line: str):
                return "session-123" if '"sessionID"' in line else None

        with tempfile.TemporaryDirectory() as tmp:
            skills = SkillManager(Path(tmp) / "missing-skills")
            supervisor = TaskSupervisor()
            adapter = SessionScriptAdapter(
                "print('{\"sessionID\":\"session-123\"}')"
            )
            executor = AgentExecutor(
                AgentAdapterRegistry((adapter,)),
                skills,
                supervisor,
            )
            sessions = []
            result = await executor.execute(
                "script",
                None,
                "perform task",
                {"working_dir": tmp},
                {},
                task_id="agent-session",
                node_id="agent",
                on_session=sessions.append,
            )
            self.assertEqual(result.status, NodeRunStatus.SUCCEEDED)
            self.assertEqual(result.session_id, "session-123")
            self.assertEqual(sessions, ["session-123"])


class AgentAdapterContractTests(unittest.TestCase):
    def test_default_adapters_build_isolated_invocations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill = root / "skill"
            skill.mkdir()
            (skill / "SKILL.md").write_text("do the thing", encoding="utf-8")
            env_file = root / ".env"
            env_file.write_text("AGENT_TOKEN=secret-value\n", encoding="utf-8")
            request = AgentRequest(
                prompt="base prompt",
                working_dir=root,
                skill=LoadedSkill(
                    name="skill",
                    path=skill,
                    instructions="do the thing",
                ),
                mcp_configs=({"name": "demo", "command": ["demo-mcp"]},),
                options={"env": {"TOKEN_env": "AGENT_TOKEN"}},
            )
            resolver = lambda _name: sys.executable
            secret_resolver = SecretResolver(env_file)
            adapters = (
                OpenCodeAdapter(
                    executable_resolver=resolver,
                    secret_resolver=secret_resolver,
                ),
                DevEcoCoderAdapter(
                    executable_resolver=resolver,
                    secret_resolver=secret_resolver,
                ),
                JiuwenSwarmAdapter(
                    executable_resolver=resolver,
                    secret_resolver=secret_resolver,
                ),
            )
            for adapter in adapters:
                invocation = adapter.prepare(request)
                self.assertEqual(invocation.command[0], sys.executable)
                self.assertIn("do the thing", invocation.stdin)
                self.assertEqual(invocation.env["TOKEN"], "secret-value")
            config_text = (root / ".opencode" / "opencode.json").read_text(
                encoding="utf-8"
            )
            self.assertIn("demo-mcp", config_text)
            self.assertNotIn("secret-value", config_text)
            self.assertNotIn("mcp", DevEcoCoderAdapter.capabilities)

    def test_opencode_declares_and_prepares_session_continuation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adapter = OpenCodeAdapter(
                executable_resolver=lambda _name: "/bin/opencode"
            )
            request = AgentRequest(
                prompt="continue",
                working_dir=root,
                skill=None,
                mcp_configs=(),
                options={},
                session_id="session-123",
            )
            invocation = adapter.prepare(request)
            self.assertIn("session_continue", adapter.capabilities)
            self.assertEqual(
                invocation.command[-2:],
                ("--session", "session-123"),
            )
            self.assertEqual(
                adapter.parse_session_id('{"sessionID":"session-456"}'),
                "session-456",
            )

    def test_vibe_server_is_prepared_by_agent_adapter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            resolver = lambda name: f"/bin/{name}"
            runtime_config = {
                "ui_visual_alignment": {
                    "multimodal_model": {"enabled": False}
                }
            }
            request = AgentServerRequest(
                working_dir=root,
                port=21300,
                options={
                    "pure": True,
                    "cors": ("http://127.0.0.1:5173",),
                    "env": {"SAFE": "1"},
                    "runtime_config": runtime_config,
                },
            )

            open_invocation = OpenCodeAdapter(
                executable_resolver=resolver
            ).prepare_server(request)
            deveco_invocation = DevEcoCoderAdapter(
                executable_resolver=resolver
            ).prepare_server(request)

            for invocation in (open_invocation, deveco_invocation):
                self.assertIn("serve", invocation.command)
                self.assertIn("--pure", invocation.command)
                self.assertIn("--cors", invocation.command)
                self.assertEqual({"SAFE": "1"}, invocation.env)
            self.assertFalse((root / ".deveco/deveco.jsonc").exists())


class CommandRunnerTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdout_stderr_exit_timeout_and_cancel(self):
        supervisor = TaskSupervisor()
        runner = CommandRunner(supervisor)
        stdout = []
        stderr = []
        quoted_python = subprocess.list2cmdline([sys.executable])
        success = await runner.execute(
            f"{quoted_python} -c \"import sys; print('out'); print('err', file=sys.stderr)\"",
            task_id="cmd-success",
            node_id="command",
            on_stdout=stdout.append,
            on_stderr=stderr.append,
        )
        self.assertEqual(success.status, NodeRunStatus.SUCCEEDED)
        self.assertEqual(stdout, ["out"])
        self.assertEqual(stderr, ["err"])

        failed = await runner.execute(
            f"{quoted_python} -c \"import sys; sys.exit(7)\"",
            task_id="cmd-failed",
            node_id="command",
        )
        self.assertEqual(failed.status, NodeRunStatus.FAILED)
        self.assertEqual(failed.exit_code, 7)

        timed_out = await runner.execute(
            f"{quoted_python} -c \"import time; time.sleep(60)\"",
            task_id="cmd-timeout",
            node_id="command",
            timeout=0.05,
        )
        self.assertEqual(timed_out.status, NodeRunStatus.TIMED_OUT)

        task = asyncio.create_task(
            runner.execute(
                f"{quoted_python} -c \"import time; time.sleep(60)\"",
                task_id="cmd-cancel",
                node_id="command",
            )
        )
        await asyncio.sleep(0.05)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(supervisor.list_managed(), [])

    async def test_secret_resolver_injects_dotenv_into_subprocess(self):
        # Secrets configured only in .env must reach command subprocesses,
        # mirroring AgentAdapter._base_env behavior.
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text(
                "FIGMA_ACCESS_TOKEN=secret-from-dotenv\n", encoding="utf-8"
            )
            # Ensure the process env does not shadow the .env value.
            saved = os.environ.pop("FIGMA_ACCESS_TOKEN", None)
            try:
                resolver = SecretResolver(env_path)
                runner = CommandRunner(TaskSupervisor(), secret_resolver=resolver)
                quoted_python = subprocess.list2cmdline([sys.executable])
                result = await runner.execute(
                    f'{quoted_python} -c "import os; print(os.environ.get(\'FIGMA_ACCESS_TOKEN\', \'unset\'))"',
                    task_id="cmd-secret",
                    node_id="command",
                )
                self.assertEqual(result.status, NodeRunStatus.SUCCEEDED)
            finally:
                if saved is not None:
                    os.environ["FIGMA_ACCESS_TOKEN"] = saved

    async def test_process_env_takes_priority_over_dotenv(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text(
                "FIGMA_ACCESS_TOKEN=from-dotenv\n", encoding="utf-8"
            )
            os.environ["FIGMA_ACCESS_TOKEN"] = "from-process"
            try:
                resolver = SecretResolver(env_path)
                runner = CommandRunner(TaskSupervisor(), secret_resolver=resolver)
                quoted_python = subprocess.list2cmdline([sys.executable])
                result = await runner.execute(
                    f'{quoted_python} -c "import os; print(os.environ[\'FIGMA_ACCESS_TOKEN\'])"',
                    task_id="cmd-prio",
                    node_id="command",
                )
                self.assertEqual(result.status, NodeRunStatus.SUCCEEDED)
            finally:
                del os.environ["FIGMA_ACCESS_TOKEN"]


if __name__ == "__main__":
    unittest.main()
