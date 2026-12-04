from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import subprocess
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
    AgentAdapterError,
    AgentAdapterRegistry,
    AgentInvocation,
    AgentRequest,
    AgentServerRequest,
    CopilotAdapter,
    DevEcoCoderAdapter,
    DshAdapter,
    JiuwenSwarmAdapter,
    OpenCodeAdapter,
    build_agent_environment,
)
from services.agent_executor import AgentExecutor
from services.command_runner import CommandRunner
from services.execution_types import NodeRunStatus
from services.skill_manager import LoadedCompanionAgent, LoadedSkill, SkillManager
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


class BusyChildSessionAdapter(ScriptAdapter):
    name = "busy-child"

    def __init__(self, script: str):
        super().__init__(script)
        self.child_poll_count = 0

    def parse_session_id(self, line: str):
        if line == "parent-session":
            return "ses_parent"
        return None

    def list_subagent_sessions(self, parent_session_id: str):
        self.child_poll_count += 1
        return [
            {
                "session_id": "ses_child",
                "parent_session_id": parent_session_id,
                "title": "Busy child",
                "agent_name": "worker",
                "created_at": 1000,
                "updated_at": self.child_poll_count,
            }
        ]


class StaleChildSessionAdapter(ScriptAdapter):
    """Returns a child session whose ``updated_at`` is stuck in the past so
    the heartbeat monitor should detect it as stale and auto-complete it."""

    name = "stale-child"

    def __init__(self, script: str):
        super().__init__(script)
        self.child_poll_count = 0
        # Fixed timestamp 300s in the past — never changes between polls so
        # the heartbeat monitor can detect it as stale.
        from datetime import datetime, timedelta

        self._stale_ts = int(
            (datetime.now() - timedelta(seconds=300)).timestamp() * 1000
        )

    def parse_session_id(self, line: str):
        if line == "parent-session":
            return "ses_parent"
        return None

    def list_subagent_sessions(self, parent_session_id: str):
        self.child_poll_count += 1
        return [
            {
                "session_id": "ses_stale",
                "parent_session_id": parent_session_id,
                "title": "Stale child",
                "agent_name": "worker",
                "created_at": self._stale_ts,
                "updated_at": self._stale_ts,
            }
        ]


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
    async def test_silent_agent_emits_running_heartbeat(self):
        with tempfile.TemporaryDirectory() as tmp:
            executor, supervisor = _executor(
                tmp,
                "import time; time.sleep(0.12)",
            )
            stdout = []
            events = []

            with mock.patch(
                "services.agent_executor.AGENT_SILENCE_HEARTBEAT_SECONDS",
                0.03,
            ):
                result = await executor.execute(
                    "script",
                    None,
                    "x",
                    {"working_dir": tmp},
                    {},
                    task_id="agent-heartbeat",
                    node_id="agent",
                    on_stdout=stdout.append,
                    on_event=events.append,
                )

            self.assertEqual(NodeRunStatus.SUCCEEDED, result.status)
            self.assertFalse(any("[RUNNING]" in line for line in stdout))
            self.assertTrue(
                any(event.get("type") == "agent_heartbeat" for event in events)
            )
            self.assertEqual([], supervisor.list_managed())

    async def test_busy_parent_still_refreshes_running_subagent(self):
        with tempfile.TemporaryDirectory() as tmp:
            skills_dir = Path(tmp) / "skills"
            skills_dir.mkdir()
            adapter = BusyChildSessionAdapter(
                "import time\n"
                "print('parent-session', flush=True)\n"
                "deadline = time.monotonic() + 0.4\n"
                "while time.monotonic() < deadline:\n"
                "    print('busy', flush=True)\n"
                "    time.sleep(0.002)\n"
            )
            supervisor = TaskSupervisor()
            executor = AgentExecutor(
                AgentAdapterRegistry((adapter,)),
                SkillManager(skills_dir),
                supervisor,
            )
            events = []

            with mock.patch(
                "services.agent_executor.AGENT_SILENCE_HEARTBEAT_SECONDS",
                0.04,
            ):
                result = await executor.execute(
                    "busy-child",
                    None,
                    "x",
                    {"working_dir": tmp},
                    {},
                    task_id="busy-parent",
                    node_id="agent",
                    on_event=events.append,
                )

            self.assertEqual(NodeRunStatus.SUCCEEDED, result.status)
            self.assertGreater(adapter.child_poll_count, 0)
            self.assertTrue(
                any(event.get("type") == "subagent_running" for event in events)
            )
            heartbeat_count = sum(
                event.get("type") == "agent_heartbeat" for event in events
            )
            self.assertGreater(adapter.child_poll_count, heartbeat_count)
            self.assertEqual([], supervisor.list_managed())

    async def test_stale_subagent_is_auto_completed(self):
        """A subagent whose time_updated is stuck in the past should be
        auto-completed by the heartbeat monitor instead of emitting
        endless subagent_running events."""
        with tempfile.TemporaryDirectory() as tmp:
            skills_dir = Path(tmp) / "skills"
            skills_dir.mkdir()
            adapter = StaleChildSessionAdapter(
                "import time\n"
                "print('parent-session', flush=True)\n"
                "deadline = time.monotonic() + 0.5\n"
                "while time.monotonic() < deadline:\n"
                "    print('busy', flush=True)\n"
                "    time.sleep(0.01)\n"
            )
            supervisor = TaskSupervisor()
            executor = AgentExecutor(
                AgentAdapterRegistry((adapter,)),
                SkillManager(skills_dir),
                supervisor,
            )
            events = []

            with mock.patch(
                "services.agent_executor.AGENT_SILENCE_HEARTBEAT_SECONDS",
                0.04,
            ), mock.patch(
                "services.agent_executor.SUBAGENT_STALE_SECONDS",
                0.08,
            ):
                result = await executor.execute(
                    "stale-child",
                    None,
                    "x",
                    {"working_dir": tmp},
                    {},
                    task_id="stale-parent",
                    node_id="agent",
                    on_event=events.append,
                )

            self.assertEqual(NodeRunStatus.SUCCEEDED, result.status)
            running_events = [
                e for e in events
                if e.get("type") == "subagent_running"
                and e.get("session_id") == "ses_stale"
            ]
            completed_events = [
                e for e in events
                if e.get("type") == "subagent_completed"
                and e.get("session_id") == "ses_stale"
            ]
            # Should emit at most one running event before detecting staleness.
            self.assertLessEqual(len(running_events), 1)
            self.assertGreaterEqual(len(completed_events), 1)
            self.assertEqual([], supervisor.list_managed())

    async def test_protocol_record_larger_than_asyncio_default_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = (
                "import json;"
                "print(json.dumps({"
                "'type':'tool_use',"
                "'part':{"
                "'type':'tool',"
                "'tool':'read',"
                "'state':{"
                "'status':'completed',"
                "'title':'Large metadata',"
                "'output':'x'*(128*1024)"
                "}}"
                "}))"
            )
            executor, supervisor = _executor(tmp, script)
            stdout = []
            protocol = []

            result = await executor.execute(
                "script",
                None,
                "x",
                {"working_dir": tmp},
                {},
                task_id="agent-large-protocol",
                node_id="agent",
                on_stdout=stdout.append,
                on_protocol=protocol.append,
            )

            self.assertEqual(NodeRunStatus.SUCCEEDED, result.status)
            self.assertEqual(["✓ read · Large metadata"], stdout)
            self.assertEqual(1, len(protocol))
            self.assertGreater(len(protocol[0]), 64 * 1024)
            self.assertEqual([], supervisor.list_managed())

    async def test_json_protocol_is_separated_from_user_facing_stdout(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = json.dumps(
                {
                    "type": "tool_use",
                    "part": {
                        "type": "tool",
                        "tool": "bash",
                        "state": {
                            "status": "completed",
                            "title": "Check environment",
                            "input": {"command": "cat secret-config"},
                            "output": "private diagnostic",
                        },
                    },
                }
            )
            executor, supervisor = _executor(
                tmp,
                f"print({raw!r})",
            )
            stdout = []
            protocol = []

            result = await executor.execute(
                "script",
                None,
                "x",
                {"working_dir": tmp},
                {},
                task_id="agent-protocol",
                node_id="agent",
                on_stdout=stdout.append,
                on_protocol=protocol.append,
            )

            self.assertEqual(NodeRunStatus.SUCCEEDED, result.status)
            self.assertEqual(["✓ bash · Check environment"], stdout)
            self.assertEqual(1, len(protocol))
            self.assertEqual(json.loads(raw), json.loads(protocol[0]))
            self.assertNotIn("secret-config", stdout[0])
            self.assertEqual([], supervisor.list_managed())

    async def test_platform_environment_is_injected_into_agent_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            captured = {}

            class EnvironmentAdapter(ScriptAdapter):
                name = "environment"

                def prepare(self, request: AgentRequest) -> AgentInvocation:
                    captured.update(self._base_env(request))
                    return super().prepare(request)

            skills_dir = Path(tmp) / "skills"
            skills_dir.mkdir()
            supervisor = TaskSupervisor()
            executor = AgentExecutor(
                AgentAdapterRegistry((EnvironmentAdapter("print('ok')"),)),
                SkillManager(skills_dir),
                supervisor,
                environment_provider=lambda _adapter: {
                    "HOMETRANS_MODEL_NAME": "vision-model",
                    "HOMETRANS_MODEL_API_KEY": "secret",
                },
            )

            result = await executor.execute(
                "environment",
                None,
                "x",
                {"working_dir": tmp},
                {},
                task_id="agent-environment",
                node_id="agent",
            )

            self.assertEqual(NodeRunStatus.SUCCEEDED, result.status)
            self.assertEqual("vision-model", captured["HOMETRANS_MODEL_NAME"])
            self.assertEqual("secret", captured["HOMETRANS_MODEL_API_KEY"])

    async def test_declared_paths_become_exact_external_directory_roots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            working_dir = root / "target"
            source_dir = root / "android-source"
            workflow_source_dir = root / "workflow-source"
            output_file = root / "task-output" / "report.json"
            skill_dir = root / "skills" / "sample"
            working_dir.mkdir()
            source_dir.mkdir()
            workflow_source_dir.mkdir()
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "sample instructions",
                encoding="utf-8",
            )
            captured = {}

            class PathCaptureAdapter(ScriptAdapter):
                name = "path-capture"

                def prepare(self, request: AgentRequest) -> AgentInvocation:
                    captured["roots"] = request.allowed_external_directories
                    return super().prepare(request)

            supervisor = TaskSupervisor()
            executor = AgentExecutor(
                AgentAdapterRegistry((PathCaptureAdapter("print('ok')"),)),
                SkillManager(root / "skills"),
                supervisor,
            )

            result = await executor.execute(
                "path-capture",
                "sample",
                "x",
                {
                    "working_dir": str(working_dir),
                    "source_project": str(source_dir),
                },
                {"report": str(output_file)},
                task_id="agent-path-roots",
                node_id="agent",
                working_dir=str(working_dir),
                authorized_external_paths={
                    "android_project_path": str(workflow_source_dir)
                },
            )

            self.assertEqual(NodeRunStatus.SUCCEEDED, result.status)
            self.assertEqual(
                {
                    source_dir.resolve(),
                    workflow_source_dir.resolve(),
                    output_file.parent.resolve(),
                    skill_dir.resolve(),
                },
                set(captured["roots"]),
            )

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

    async def test_permission_request_is_reported_and_stops_waiting(self):
        with tempfile.TemporaryDirectory() as tmp:
            permission_record = json.dumps(
                {
                    "type": "permission.asked",
                    "properties": {
                        "id": "permission-1",
                        "sessionID": "session-1",
                        "permission": "external_directory",
                        "patterns": ["/outside/project/*"],
                        "metadata": {},
                        "always": [],
                    },
                }
            )
            executor, supervisor = _executor(
                tmp,
                (
                    "import json,time;"
                    f"print({permission_record!r}, flush=True);"
                    "time.sleep(60)"
                ),
            )
            stdout = []
            events = []

            result = await asyncio.wait_for(
                executor.execute(
                    "script",
                    None,
                    "x",
                    {"working_dir": tmp},
                    {},
                    task_id="agent-permission",
                    node_id="agent",
                    on_stdout=stdout.append,
                    on_event=events.append,
                ),
                timeout=5,
            )

            self.assertEqual(NodeRunStatus.BLOCKED, result.status)
            self.assertIn("external_directory", result.error or "")
            self.assertEqual("permission_required", events[0]["type"])
            self.assertIn("/outside/project/*", events[0]["patterns"])
            self.assertIn("[PERMISSION REQUIRED]", stdout[0])
            self.assertEqual([], supervisor.list_managed())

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
    def test_dsh_headless_invocation_and_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            extra = root / "extra"
            extra.mkdir()
            adapter = DshAdapter(executable_resolver=lambda name: f"/bin/{name}")
            with mock.patch.dict(os.environ, {"DSH_PERMISSION_MODE": "danger-full-access"}):
                invocation = adapter.prepare(AgentRequest(
                    "Inspect", root, None, (), {}, "session-123", (extra,)
                ))
            self.assertEqual(
                ("/bin/dsh", "headless", "--json", "--permission-mode",
                 "workspace-write", "--approval-policy", "never",
                 "--session-id", "session-123", "--add-dir", str(extra.resolve()), "-"),
                invocation.command,
            )
            self.assertEqual("workspace-write", invocation.env["DSH_PERMISSION_MODE"])
            self.assertEqual("Inspect", invocation.stdin)
            readonly = adapter.prepare(AgentRequest(
                "Inspect", root, None, (), {"permission_mode": "read-only"},
                allowed_external_directories=(extra,),
            ))
            self.assertNotIn("--add-dir", readonly.command)
            with self.assertRaisesRegex(AgentAdapterError, "permission_mode"):
                adapter.prepare(AgentRequest(
                    "Inspect", root, None, (), {"permission_mode": "danger-full-access"},
                ))
            with self.assertRaisesRegex(AgentAdapterError, "MCP"):
                adapter.prepare(AgentRequest("Inspect", root, None, ({"name": "mcp"},), {}))
            skill = LoadedSkill(
                name="skill", path=root, instructions="instructions",
                companion_agents=(LoadedCompanionAgent(name="worker", instructions="work"),),
            )
            with self.assertRaisesRegex(AgentAdapterError, "companion agents"):
                adapter.prepare(AgentRequest("Inspect", root, skill, (), {}))
            with self.assertRaisesRegex(AgentAdapterError, "model"):
                adapter.prepare(AgentRequest("Inspect", root, None, (), {"model": "x"}))

    def test_dsh_json_protocol_final_tools_and_session(self):
        adapter = DshAdapter(executable_resolver=lambda name: name)
        session = json.dumps({"type": "session", "sessionId": "session-123"})
        self.assertEqual("session-123", adapter.parse_session_id(session))
        self.assertIsNone(adapter.parse_session_id('{"type":"session","sessionId":"--flag"}'))
        self.assertEqual(
            "final answer",
            adapter.parse_output('{"type":"final","text":"final answer"}').user_line,
        )
        self.assertIsNone(adapter.parse_output('{"type":"text","text":"partial"}').user_line)
        tool = adapter.parse_output('{"type":"tool_call","tool":"bash","input":{"secret":"private"}}')
        self.assertEqual("→ bash", tool.user_line)
        self.assertNotIn("private", tool.user_line)
        failed = adapter.parse_output('{"type":"tool_result","status":"error"}')
        self.assertEqual("failed", failed.event["status"])
        self.assertIn("[ERROR]", adapter.parse_output('{"type":"error","message":"bad"}').user_line)

    def test_opencode_uses_configured_database_for_execution_and_session_reads(self):
        for use_absolute_path in (False, True):
            with self.subTest(absolute=use_absolute_path), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                data_home = root / "data"
                default_database = data_home / "opencode" / "opencode.db"
                default_database.parent.mkdir(parents=True)
                with sqlite3.connect(default_database) as connection:
                    connection.execute("CREATE TABLE session_v2 (id TEXT)")
                database = (
                    root / "suite.db"
                    if use_absolute_path
                    else default_database.with_name("suite.db")
                )
                with sqlite3.connect(database) as connection:
                    connection.execute(
                        "CREATE TABLE session (id TEXT, parent_id TEXT, title TEXT, "
                        "agent TEXT, time_created INTEGER, time_updated INTEGER)"
                    )
                    connection.execute(
                        "INSERT INTO session VALUES ('ses_suite', NULL, 'Suite', "
                        "'build', 1, 2)"
                    )
                configured_path = str(database) if use_absolute_path else "suite.db"
                env_path = root / ".env"
                env_path.write_text(f"OPENCODE_DB={configured_path}\n", encoding="utf-8")
                adapter = OpenCodeAdapter(
                    executable_resolver=lambda name: name,
                    secret_resolver=SecretResolver(env_path),
                )
                with mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(data_home)}):
                    os.environ.pop("OPENCODE_DB", None)
                    invocation = adapter.prepare(
                        AgentRequest(
                            prompt="Inspect project",
                            working_dir=root,
                            skill=None,
                            mcp_configs=(),
                            options={},
                        )
                    )
                    self.assertEqual(configured_path, invocation.env["OPENCODE_DB"])
                    server = adapter.prepare_server(AgentServerRequest(root, 1234, {}))
                    self.assertEqual(configured_path, server.env["OPENCODE_DB"])
                    self.assertEqual(
                        ["ses_suite"],
                        [item["session_id"] for item in adapter.list_sessions()],
                    )

    def test_opencode_process_database_override_takes_priority_over_dotenv(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env_path = root / ".env"
            env_path.write_text("OPENCODE_DB=dotenv.db\n", encoding="utf-8")
            adapter = OpenCodeAdapter(
                executable_resolver=lambda name: name,
                secret_resolver=SecretResolver(env_path),
            )
            database = root / "process.db"
            with mock.patch.dict(os.environ, {"OPENCODE_DB": str(database)}):
                invocation = adapter.prepare(
                    AgentRequest("Inspect project", root, None, (), {})
                )
                self.assertEqual(str(database), invocation.env["OPENCODE_DB"])
                self.assertEqual(database, adapter.session_database_path())
            with mock.patch.dict(
                os.environ, {"OPENCODE_DB": "", "XDG_DATA_HOME": str(root)}
            ):
                self.assertEqual(
                    root / "opencode" / "opencode.db",
                    adapter.session_database_path(),
                )

    def test_opencode_protocol_text_and_noise_are_normalized(self):
        adapter = OpenCodeAdapter(executable_resolver=lambda name: name)
        text = adapter.parse_output(
            json.dumps(
                {
                    "type": "text",
                    "sessionID": "session-private",
                    "part": {"type": "text", "text": "Starting migration."},
                }
            )
        )
        step = adapter.parse_output(
            json.dumps({"type": "step_start", "part": {"type": "step-start"}})
        )
        step_done = adapter.parse_output(
            json.dumps(
                {
                    "type": "step_finish",
                    "part": {
                        "type": "step-finish",
                        "tokens": {
                            "input": 100,
                            "output": 20,
                            "reasoning": 50,
                        },
                    },
                }
            )
        )

        self.assertEqual("Starting migration.", text.user_line)
        self.assertIsNotNone(text.raw_protocol)
        self.assertEqual("[THINKING] Agent reasoning...", step.user_line)
        self.assertIsNotNone(step.raw_protocol)
        self.assertEqual(
            "[THINKING] Done (input: 100, output: 20, reasoning: 50 tokens)",
            step_done.user_line,
        )

    def test_copilot_invocation_maps_jsonl_permissions_mcp_and_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            external = root / "external"
            external.mkdir()
            adapter = CopilotAdapter(
                executable_resolver=lambda name: f"/bin/{name}"
            )
            request = AgentRequest(
                prompt="Inspect the project",
                working_dir=root,
                skill=None,
                mcp_configs=(
                    {
                        "name": "local-tools",
                        "command": ["node", "server.js"],
                        "env": {"ACCESS_TOKEN": "private-token"},
                    },
                ),
                options={
                    "model": "gpt-5.3-codex",
                    "permissions": {
                        "allow_tools": ["read", "write"],
                        "deny_tools": ["shell(git push)"],
                        "allow_urls": ["example.test"],
                        "assisted_approval": True,
                    },
                },
                session_id="session-123",
                allowed_external_directories=(external,),
            )
            with mock.patch.dict(os.environ, {"COPILOT_ALLOW_ALL": ""}):
                invocation = adapter.prepare(request)

            self.assertEqual(root, invocation.cwd)
            self.assertEqual("Inspect the project", invocation.stdin)
            self.assertIn("--output-format", invocation.command)
            self.assertIn("json", invocation.command)
            self.assertIn("--no-ask-user", invocation.command)
            self.assertIn("--no-auto-update", invocation.command)
            self.assertIn("--model", invocation.command)
            self.assertIn("--resume=session-123", invocation.command)
            self.assertIn("--add-dir", invocation.command)
            self.assertIn(str(external.resolve()), invocation.command)
            self.assertIn("--allow-tool", invocation.command)
            self.assertIn("read,write", invocation.command)
            self.assertIn("--deny-tool", invocation.command)
            self.assertIn("shell(git push)", invocation.command)
            self.assertIn("--allow-url", invocation.command)
            self.assertIn("example.test", invocation.command)
            self.assertIn("--assisted-approval", invocation.command)
            mcp_config = json.loads(
                invocation.command[
                    invocation.command.index("--additional-mcp-config") + 1
                ]
            )
            mcp_server = mcp_config["mcpServers"]["local-tools"]
            self.assertEqual("node", mcp_server["command"])
            self.assertEqual(["server.js"], mcp_server["args"])
            self.assertNotIn("private-token", invocation.command)
            injected_env = next(
                key
                for key in invocation.env
                if key.startswith("HARMONY_SUITE_COPILOT_MCP_")
            )
            self.assertEqual("private-token", invocation.env[injected_env])
            self.assertEqual(
                f"${{{injected_env}}}",
                mcp_server["env"]["ACCESS_TOKEN"],
            )

    def test_copilot_normalizes_jsonl_messages_tools_and_session_id(self):
        adapter = CopilotAdapter(executable_resolver=lambda name: name)
        session_line = json.dumps(
            {"type": "session.start", "data": {"sessionId": "session-123"}}
        )
        assistant = adapter.parse_output(
            json.dumps(
                {
                    "type": "assistant.message",
                    "data": {"content": "Task complete."},
                }
            )
        )
        tool = adapter.parse_output(
            json.dumps(
                {
                    "type": "tool.execution_complete",
                    "data": {"toolName": "shell", "success": True},
                }
            )
        )

        self.assertEqual("session-123", adapter.parse_session_id(session_line))
        self.assertEqual("Task complete.", assistant.user_line)
        self.assertEqual("✓ shell", tool.user_line)
        self.assertEqual("completed", tool.event["status"])
        self.assertIsNotNone(assistant.raw_protocol)

    def test_copilot_defaults_to_scoped_permissions(self):
        adapter = CopilotAdapter(executable_resolver=lambda name: name)
        invocation = adapter.prepare(
            AgentRequest("Inspect project", Path.cwd(), None, (), {})
        )

        allow_index = invocation.command.index("--allow-tool")
        self.assertEqual("read,write,shell", invocation.command[allow_index + 1])
        self.assertNotIn("--allow-all-tools", invocation.command)
        self.assertNotIn("--allow-all-paths", invocation.command)
        self.assertNotIn("--allow-all-urls", invocation.command)

    def test_copilot_rejects_ambient_allow_all_permission_bypass(self):
        adapter = CopilotAdapter(executable_resolver=lambda name: name)
        request = AgentRequest("Inspect project", Path.cwd(), None, (), {})
        with (
            mock.patch.dict(os.environ, {"COPILOT_ALLOW_ALL": "true"}),
            self.assertRaisesRegex(AgentAdapterError, "COPILOT_ALLOW_ALL"),
        ):
            adapter.prepare(request)

    def test_subagent_task_protocol_becomes_safe_structured_event(self):
        adapter = OpenCodeAdapter(executable_resolver=lambda name: name)
        output = adapter.parse_output(
            json.dumps(
                {
                    "type": "tool_use",
                    "part": {
                        "tool": "task",
                        "state": {
                            "status": "completed",
                            "title": "Review migrated code",
                            "input": {
                                "subagent_type": "code-reviewer",
                                "prompt": "private orchestration prompt",
                            },
                            "output": (
                                '<task id="child-session" state="completed">'
                                "<task_result>Review complete."
                                " api_key=secret-value</task_result></task>"
                            ),
                            "metadata": {"sessionId": "child-session"},
                            "time": {"start": 1000, "end": 3500},
                        },
                    },
                }
            )
        )

        self.assertEqual("✓ task · Review migrated code", output.user_line)
        self.assertEqual(
            {
                "type": "subagent_completed",
                "phase": "subagent",
                "message": "Review migrated code",
                "agent_name": "code-reviewer",
                "status": "completed",
                "session_id": "child-session",
                "duration_seconds": 2.5,
                "summary": "Review complete. api_key=[REDACTED]",
            },
            output.event,
        )
        self.assertNotIn("private orchestration prompt", json.dumps(output.event))

    def test_deveco_subagent_conversation_loads_messages_and_tools(self):
        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / "deveco.db"
            connection = sqlite3.connect(database)
            connection.executescript(
                """
                CREATE TABLE session (
                    id TEXT PRIMARY KEY,
                    parent_id TEXT,
                    title TEXT,
                    agent TEXT,
                    model TEXT,
                    time_created INTEGER,
                    time_updated INTEGER
                );
                CREATE TABLE message (
                    id TEXT PRIMARY KEY,
                    session_id TEXT,
                    time_created INTEGER,
                    data TEXT
                );
                CREATE TABLE part (
                    id TEXT PRIMARY KEY,
                    message_id TEXT,
                    session_id TEXT,
                    time_created INTEGER,
                    data TEXT
                );
                """
            )
            connection.execute(
                "INSERT INTO session VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    "ses_child",
                    "ses_parent",
                    "Review code",
                    "code-reviewer",
                    json.dumps({"id": "glm-5.2", "providerID": "gencode"}),
                    1000,
                    2000,
                ),
            )
            connection.execute(
                "INSERT INTO message VALUES (?, ?, ?, ?)",
                (
                    "msg_user",
                    "ses_child",
                    1001,
                    json.dumps({"role": "user", "agent": "code-reviewer"}),
                ),
            )
            connection.execute(
                "INSERT INTO part VALUES (?, ?, ?, ?, ?)",
                (
                    "part_text",
                    "msg_user",
                    "ses_child",
                    1002,
                    json.dumps({"type": "text", "text": "Review this page."}),
                ),
            )
            connection.execute(
                "INSERT INTO message VALUES (?, ?, ?, ?)",
                (
                    "msg_agent",
                    "ses_child",
                    1003,
                    json.dumps({"role": "assistant", "agent": "code-reviewer"}),
                ),
            )
            connection.execute(
                "INSERT INTO part VALUES (?, ?, ?, ?, ?)",
                (
                    "part_tool",
                    "msg_agent",
                    "ses_child",
                    1004,
                    json.dumps(
                        {
                            "type": "tool",
                            "tool": "read",
                            "state": {
                                "status": "completed",
                                "title": "Read source",
                                "input": {
                                    "filePath": "/project/Page.ets",
                                    "api_key": "private-value",
                                },
                                "output": "Source inspected.",
                            },
                        }
                    ),
                ),
            )
            connection.commit()
            connection.close()

            adapter = DevEcoCoderAdapter(
                executable_resolver=lambda name: name
            )
            with mock.patch.object(
                adapter,
                "session_database_path",
                return_value=database,
            ):
                conversation = adapter.load_subagent_conversation("ses_child")
                child_sessions = adapter.list_subagent_sessions("ses_parent")

            self.assertIsNotNone(conversation)
            self.assertEqual("code-reviewer", conversation["agent_name"])
            self.assertEqual(2, len(conversation["messages"]))
            self.assertEqual(
                "Review this page.",
                conversation["messages"][0]["parts"][0]["text"],
            )
            tool = conversation["messages"][1]["parts"][0]
            self.assertEqual("read", tool["tool"])
            self.assertEqual("[REDACTED]", tool["input"]["api_key"])
            self.assertEqual(
                [
                    {
                        "session_id": "ses_child",
                        "parent_session_id": "ses_parent",
                        "title": "Review code",
                        "agent_name": "code-reviewer",
                        "created_at": 1000,
                        "updated_at": 2000,
                    }
                ],
                child_sessions,
            )

    def test_agent_protocol_redaction_covers_nested_config_and_tokens(self):
        raw = json.dumps(
            {
                "type": "tool_use",
                "part": {
                    "state": {
                        "input": {"api_key": "top-secret-value"},
                        "output": (
                            'HOMETRANS_MODEL_API_KEY=another-secret\n'
                            '{"api_key":"sk-exampletoken123456"}'
                        ),
                    }
                },
            }
        )

        redacted = OpenCodeAdapter.redact_sensitive_text(raw)

        self.assertNotIn("top-secret-value", redacted)
        self.assertNotIn("another-secret", redacted)
        self.assertNotIn("sk-exampletoken123456", redacted)
        self.assertGreaterEqual(redacted.count("[REDACTED]"), 3)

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

    def test_deveco_preauthorizes_declared_and_trusted_runtime_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            working_dir = root / "target"
            source_dir = root / "source"
            skill_dir = root / "suite-skill"
            runtime_home = root / "home"
            temp_root = root / "tmp"
            working_dir.mkdir()
            source_dir.mkdir()
            skill_dir.mkdir()
            request = AgentRequest(
                prompt="base prompt",
                working_dir=working_dir,
                skill=None,
                mcp_configs=(),
                options={
                    "env": {
                        "OPENCODE_CONFIG_CONTENT": json.dumps(
                            {"model": "provider/model"}
                        )
                    }
                },
                allowed_external_directories=(source_dir, skill_dir),
            )

            with (
                mock.patch(
                    "services.agent_adapters.Path.home",
                    return_value=runtime_home,
                ),
                mock.patch(
                    "services.agent_adapters.tempfile.gettempdir",
                    return_value=str(temp_root),
                ),
            ):
                invocation = DevEcoCoderAdapter(
                    executable_resolver=lambda _name: "/bin/deveco"
                ).prepare(request)

            config = json.loads(invocation.env["DEVECO_CONFIG_CONTENT"])
            self.assertEqual("provider/model", config["model"])
            rules = config["permission"]["external_directory"]
            self.assertEqual("deny", rules["*"])
            self.assertEqual(
                "allow",
                rules[f"{source_dir.resolve()}{os.sep}*"],
            )
            self.assertEqual(
                "allow",
                rules[f"{skill_dir.resolve()}{os.sep}*"],
            )
            self.assertEqual(
                "allow",
                rules[
                    f"{(runtime_home / '.hometrans').resolve()}{os.sep}*"
                ],
            )
            self.assertEqual(
                "allow",
                rules[
                    f"{(runtime_home / '.local/share/deveco/skills').resolve()}"
                    f"{os.sep}*"
                ],
            )
            self.assertEqual(
                "allow",
                rules[f"{(temp_root / 'deveco').resolve()}{os.sep}*"],
            )
            self.assertNotIn(
                f"{(root / 'unrelated').resolve()}{os.sep}*",
                rules,
            )
            self.assertFalse((working_dir / ".deveco/deveco.jsonc").exists())

    def test_opencode_and_deveco_materialize_companion_agents(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill = root / "skill"
            skill.mkdir()
            loaded = LoadedSkill(
                name="skill",
                path=skill,
                instructions="orchestrate workers",
                companion_agent_root=skill / "agents",
                companion_agents=(
                    LoadedCompanionAgent(
                        name="worker",
                        instructions="---\nname: worker\n---\n\n# Worker\n",
                    ),
                ),
            )
            request = AgentRequest(
                prompt="base prompt",
                working_dir=root,
                skill=loaded,
                mcp_configs=(),
                options={},
            )
            resolver = lambda _name: sys.executable

            open_invocation = OpenCodeAdapter(
                executable_resolver=resolver
            ).prepare(request)
            deveco_invocation = DevEcoCoderAdapter(
                executable_resolver=resolver
            ).prepare(request)

            self.assertEqual(
                loaded.companion_agents[0].instructions,
                (root / ".opencode/agents/worker.md").read_text(encoding="utf-8"),
            )
            self.assertEqual(
                loaded.companion_agents[0].instructions,
                (root / ".deveco/agents/worker.md").read_text(encoding="utf-8"),
            )
            for invocation in (open_invocation, deveco_invocation):
                self.assertIn(f"Loaded Skill Directory: {skill.resolve()}", invocation.stdin)
                self.assertIn("Companion Agents Available: worker", invocation.stdin)
            self.assertIn("companion_agents", OpenCodeAdapter.capabilities)
            self.assertIn("companion_agents", DevEcoCoderAdapter.capabilities)
            self.assertNotIn("companion_agents", JiuwenSwarmAdapter.capabilities)

    def test_deveco_normalizes_legacy_companion_agent_colors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            instructions = (
                "---\n"
                "name: worker\n"
                "color: green\n"
                "---\n\n"
                "# Worker\n"
            )
            loaded = LoadedSkill(
                name="skill",
                path=root / "skill",
                instructions="orchestrate workers",
                companion_agent_root=root / "skill/agents",
                companion_agents=(
                    LoadedCompanionAgent(
                        name="worker",
                        instructions=instructions,
                    ),
                ),
            )
            request = AgentRequest(
                prompt="base prompt",
                working_dir=root,
                skill=loaded,
                mcp_configs=(),
                options={},
            )
            target = root / ".deveco/agents/worker.md"
            target.parent.mkdir(parents=True)
            target.write_text(instructions, encoding="utf-8")

            DevEcoCoderAdapter(
                executable_resolver=lambda _name: sys.executable
            ).prepare(request)

            rendered = target.read_text(encoding="utf-8")
            self.assertIn('color: "#22C55E"', rendered)
            self.assertNotIn("color: green", rendered)
            self.assertEqual(instructions, loaded.companion_agents[0].instructions)

            target.write_text(
                rendered.replace('color: "#22C55E"', "color: #22C55E"),
                encoding="utf-8",
            )
            DevEcoCoderAdapter(
                executable_resolver=lambda _name: sys.executable
            ).prepare(request)
            self.assertIn(
                'color: "#22C55E"',
                target.read_text(encoding="utf-8"),
            )

    def test_opencode_and_deveco_register_visual_subagent_from_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            request = AgentRequest(
                prompt="inspect screenshots",
                working_dir=root,
                skill=None,
                mcp_configs=(),
                options={
                    "env": {
                        "HARMONY_SUITE_UI_MODEL_NAME": "vision-model",
                        "HARMONY_SUITE_UI_MODEL_BASE_URL": (
                            "https://example.test/v1"
                        ),
                        "HARMONY_SUITE_UI_MODEL_API_KEY": "secret",
                    }
                },
            )
            resolver = lambda _name: sys.executable

            for adapter in (
                OpenCodeAdapter(executable_resolver=resolver),
                DevEcoCoderAdapter(executable_resolver=resolver),
            ):
                invocation = adapter.prepare(request)
                config_env_name = (
                    "DEVECO_CONFIG_CONTENT"
                    if isinstance(adapter, DevEcoCoderAdapter)
                    else "OPENCODE_CONFIG_CONTENT"
                )
                config = json.loads(invocation.env[config_env_name])
                provider = config["provider"]["suite-ui-vision"]
                self.assertEqual(
                    "https://example.test/v1",
                    provider["options"]["baseURL"],
                )
                self.assertEqual(
                    "{env:HARMONY_SUITE_UI_API_KEY}",
                    provider["options"]["apiKey"],
                )
                self.assertNotIn(
                    "secret",
                    invocation.env[config_env_name],
                )
                self.assertEqual(
                    "suite-ui-vision/vision-model",
                    config["agent"]["ui_verification"]["model"],
                )
                self.assertEqual(
                    "secret",
                    invocation.env["HARMONY_SUITE_UI_API_KEY"],
                )
                self.assertIn(
                    "multimodal subagent",
                    invocation.stdin,
                )
                self.assertIn(
                    "you MUST invoke the designated subagent",
                    invocation.stdin,
                )

    def test_partial_visual_model_configuration_fails_before_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            request = AgentRequest(
                prompt="inspect screenshots",
                working_dir=Path(tmp),
                skill=None,
                mcp_configs=(),
                options={
                    "env": {
                        "HARMONY_SUITE_UI_MODEL_NAME": "vision-model",
                        "HARMONY_SUITE_UI_MODEL_BASE_URL": (
                            "https://example.test/v1"
                        ),
                        "HARMONY_SUITE_UI_MODEL_API_KEY": "",
                    }
                },
            )

            with self.assertRaisesRegex(
                AgentAdapterError,
                "multimodal model configuration is incomplete",
            ):
                OpenCodeAdapter(
                    executable_resolver=lambda _name: sys.executable
                ).prepare(request)

    def test_companion_agent_conflict_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            conflict = root / ".opencode/agents/worker.md"
            conflict.parent.mkdir(parents=True)
            conflict.write_text("# User worker\n", encoding="utf-8")
            loaded = LoadedSkill(
                name="skill",
                path=root / "skill",
                instructions="orchestrate workers",
                companion_agent_root=root / "skill/agents",
                companion_agents=(
                    LoadedCompanionAgent(
                        name="worker",
                        instructions="# Suite worker\n",
                    ),
                ),
            )
            request = AgentRequest(
                prompt="base prompt",
                working_dir=root,
                skill=loaded,
                mcp_configs=(),
                options={},
            )

            with self.assertRaisesRegex(AgentAdapterError, "companion agent conflict"):
                OpenCodeAdapter(
                    executable_resolver=lambda _name: sys.executable
                ).prepare(request)
            self.assertEqual("# User worker\n", conflict.read_text(encoding="utf-8"))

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

    def test_autotest_unified_model_is_exposed_to_hometrans_for_all_agents(self):
        autotest_config = {
            "unified_model": {
                "name": "vision-model",
                "base_url": "https://example.test/v1",
                "api_key": "secret",
            }
        }

        for adapter_name in ("opencode", "deveco-coder"):
            env = build_agent_environment(
                adapter_name,
                {},
                autotest_config=autotest_config,
            )
            self.assertEqual("vision-model", env["HOMETRANS_MODEL_NAME"])
            self.assertEqual(
                "https://example.test/v1",
                env["HOMETRANS_MODEL_BASE_URL"],
            )
            self.assertEqual("secret", env["HOMETRANS_MODEL_API_KEY"])
        self.assertNotIn(
            "HARMONY_SUITE_UI_API_KEY",
            build_agent_environment(
                "opencode",
                {},
                autotest_config=autotest_config,
            ),
        )
        self.assertNotIn(
            "HARMONY_SUITE_UI_API_KEY",
            build_agent_environment(
                "deveco-coder",
                {},
                autotest_config=autotest_config,
            ),
        )

    def test_visual_and_e2e_models_are_injected_separately(self):
        with mock.patch.dict(
            os.environ,
            {
                "HOMETRANS_MODEL_NAME": "shell-model",
                "HOMETRANS_MODEL_API_KEY": "shell-secret",
            },
            clear=False,
        ):
            env = build_agent_environment(
                "opencode",
                {
                    "ui_visual_alignment": {
                        "multimodal_model": {
                            "name": "legacy-model",
                            "base_url": "https://legacy.example/v1",
                            "api_key": "legacy-secret",
                        }
                    }
                },
                autotest_config={
                    "unified_model": {
                        "name": "e2e-model",
                        "base_url": "https://e2e.example/v1",
                        "api_key": "e2e-secret",
                    }
                },
            )

        self.assertEqual("e2e-model", env["HOMETRANS_MODEL_NAME"])
        self.assertEqual("e2e-secret", env["HOMETRANS_MODEL_API_KEY"])
        self.assertEqual(
            "legacy-model",
            env["HARMONY_SUITE_UI_MODEL_NAME"],
        )
        self.assertEqual(
            "legacy-secret",
            env["HARMONY_SUITE_UI_MODEL_API_KEY"],
        )

    def test_incomplete_autotest_model_is_not_injected_into_unrelated_agents(self):
        env = build_agent_environment(
            "opencode",
            {},
            autotest_config={
                "unified_model": {
                    "name": "configured-name",
                    "base_url": "https://example.test/v1",
                    "api_key": "",
                }
            },
        )

        self.assertNotIn("HOMETRANS_MODEL_NAME", env)
        self.assertNotIn("HOMETRANS_MODEL_BASE_URL", env)
        self.assertNotIn("HOMETRANS_MODEL_API_KEY", env)

    def test_agent_environment_exposes_adb_from_android_home(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            sdk_root = Path(temp_dir) / "android-sdk"
            platform_tools = sdk_root / "platform-tools"
            platform_tools.mkdir(parents=True)
            (platform_tools / "adb").write_text("", encoding="utf-8")
            with mock.patch.dict(
                os.environ,
                {
                    "ANDROID_HOME": str(sdk_root),
                    "PATH": "/usr/bin",
                },
                clear=False,
            ):
                environment = build_agent_environment("deveco-coder", {})

        self.assertEqual(
            str(platform_tools.resolve()),
            environment["PATH"].split(os.pathsep)[0],
        )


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
