"""Step 9 acceptance tests for the static catalog/compiler/engine."""
from __future__ import annotations

import json
import inspect
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import yaml
from fastapi import HTTPException

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.agent_executor import AgentExecutor
from services.command_runner import CommandRunner
from services.execution_types import NodeRunResult, NodeRunStatus
from services.scenario_catalog import ScenarioCatalog, ScenarioCatalogError
from services.skill_manager import SkillManager
from services.workflow_compiler import WorkflowCompiler
from services.workflow_compiler import WorkflowValidationError
from services.workflow_engine import (
    GATE_AUTO_FIX_PROMPT,
    REMEDIATION_CONTINUE_PROMPT,
    WorkflowEngine,
    WorkflowExecutionResult,
    WorkflowNodeStatus,
)


def _scenario_yaml(scenario_id: str, *, enabled: bool = True) -> str:
    return f"""
scenario:
  id: {scenario_id}
  name: Test
  icon: T
  color: '#000000'
  description: Test workflow
  category: test
  group: test
  enabled: {str(enabled).lower()}
  availability_reason: {"null" if enabled else "test fixture disabled"}
  pipeline:
    inputs:
      agent_adapter:
        type: text
        required: true
    nodes:
      - id: run
        type: agent
        agent:
          adapter: "${{workflow.inputs.agent_adapter}}"
        outputs:
          result:
            path: nodes/run/outputs/result.json
            type: json
            required: true
        prompt: "Write ${{outputs.result}}"
"""


def _agent_node(node_id: str, *, dependencies=(), inputs=None):
    return {
        "id": node_id,
        "type": "agent",
        "agent": {"adapter": "fake"},
        "depends_on": list(dependencies),
        "inputs": inputs or {},
        "outputs": {
            "result": {
                "path": f"nodes/{node_id}/outputs/result.json",
                "type": "json",
                "required": True,
            }
        },
        "prompt": "inputs=${inputs.source} output=${outputs.result}"
        if inputs
        else "output=${outputs.result}",
        "gates": {
            "quick": [
                {"type": "json_valid", "path": "${outputs.result}"},
            ]
        },
    }


class TestScenarioCatalog(unittest.TestCase):
    def test_loads_includes_and_tracks_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp)
            split = config / "scenarios" / "test"
            split.mkdir(parents=True)
            scenario_path = split / "one.yaml"
            scenario_path.write_text(_scenario_yaml("one"), encoding="utf-8")
            (config / "scenarios.yaml").write_text(
                "version: 1\nincludes:\n  - scenarios/**/*.yaml\n",
                encoding="utf-8",
            )
            catalog = ScenarioCatalog(config)
            catalog.load()
            self.assertEqual(catalog.get("one")["name"], "Test")
            self.assertEqual(catalog.source_for("one"), scenario_path.resolve())
            self.assertEqual(catalog.list_groups(), {"test": ["one"]})

    def test_duplicate_id_is_fatal_and_load_is_atomic(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp)
            split = config / "scenarios"
            split.mkdir()
            (split / "one.yaml").write_text(_scenario_yaml("same"), encoding="utf-8")
            (config / "scenarios.yaml").write_text(
                "version: 1\nincludes:\n  - scenarios/**/*.yaml\n",
                encoding="utf-8",
            )
            catalog = ScenarioCatalog(config)
            catalog.load()
            self.assertEqual("Test", catalog.get("same")["name"])
            (split / "two.yaml").write_text(_scenario_yaml("same"), encoding="utf-8")
            with self.assertRaisesRegex(ScenarioCatalogError, "duplicate"):
                catalog.load()
            self.assertEqual("Test", catalog.get("same")["name"])

    def test_dynamic_workflow_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp)
            split = config / "scenarios"
            split.mkdir()
            dynamic = _scenario_yaml("mixed").replace(
                "pipeline:\n",
                "pipeline:\n    custom: true\n",
            )
            (split / "mixed.yaml").write_text(dynamic, encoding="utf-8")
            (config / "scenarios.yaml").write_text(
                "version: 1\nincludes:\n  - scenarios/**/*.yaml\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ScenarioCatalogError, "disabled"):
                ScenarioCatalog(config).load()

    def test_is_enabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp)
            split = config / "scenarios"
            split.mkdir()
            (split / "enabled.yaml").write_text(
                _scenario_yaml("enabled"),
                encoding="utf-8",
            )
            (split / "disabled.yaml").write_text(
                _scenario_yaml("disabled", enabled=False),
                encoding="utf-8",
            )
            (config / "scenarios.yaml").write_text(
                "version: 1\nincludes:\n  - scenarios/**/*.yaml\n",
                encoding="utf-8",
            )
            catalog = ScenarioCatalog(config)
            catalog.load()
            self.assertTrue(catalog.is_enabled("enabled"))
            self.assertFalse(catalog.is_enabled("disabled"))

    def test_unlisted_scenario_must_also_be_disabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp)
            split = config / "scenarios"
            split.mkdir()
            scenario_yaml = _scenario_yaml("hidden").replace(
                "  pipeline:\n",
                "  listed: false\n  pipeline:\n",
            )
            (split / "hidden.yaml").write_text(
                scenario_yaml,
                encoding="utf-8",
            )
            (config / "scenarios.yaml").write_text(
                "version: 1\nincludes:\n  - scenarios/**/*.yaml\n",
                encoding="utf-8",
            )

            with self.assertRaisesRegex(
                ScenarioCatalogError,
                "unlisted scenario hidden must be disabled",
            ):
                ScenarioCatalog(config).load()

    def test_monolithic_root_definition_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp)
            (config / "scenarios.yaml").write_text(
                _scenario_yaml("legacy"),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ScenarioCatalogError, "only contain"):
                ScenarioCatalog(config).load()

    def test_production_catalog_is_fully_split_static_and_resolvable(self):
        config_dir = BACKEND_ROOT / "config"
        root_data = yaml.safe_load(
            (config_dir / "scenarios.yaml").read_text(encoding="utf-8")
        )
        self.assertEqual({"version", "includes"}, set(root_data))
        self.assertEqual(["scenarios/**/*.yaml"], root_data["includes"])

        catalog = ScenarioCatalog(config_dir)
        scenarios = catalog.list_all()
        self.assertEqual(24, len(scenarios))
        self.assertEqual(
            len(scenarios),
            len({catalog.source_for(scenario["id"]) for scenario in scenarios}),
        )
        self.assertNotIn("mixed", {scenario["id"] for scenario in scenarios})
        self.assertNotIn(
            "custom-orchestrate",
            {scenario["id"] for scenario in scenarios},
        )

        skill_manager = SkillManager(BACKEND_ROOT.parents[1] / "Skills")
        for scenario in scenarios:
            source = catalog.source_for(scenario["id"])
            self.assertIsNotNone(source)
            self.assertEqual(f"{scenario['id']}.yaml", source.name)
            self.assertTrue(source.is_relative_to(config_dir / "scenarios"))
            self.assertEqual(
                {"scenario"},
                set(yaml.safe_load(source.read_text(encoding="utf-8"))),
            )
            for node in scenario["pipeline"]["nodes"]:
                self.assertNotIn("execution_mode", node)
                self.assertNotIn("subagent_type", node)
                self.assertNotIn("loop_back_to", node)
                self.assertIn(node["type"], {"agent", "command"})
                if node["type"] == "agent":
                    skill = node["agent"].get("skill")
                    self.assertTrue(skill, f"{scenario['id']}/{node['id']}")
                    self.assertNotIn("skill", node)
                    # skill can be a literal name or a
                    # ${workflow.inputs.<name>} reference; resolve the
                    # latter from the declared default before checking.
                    resolved_skill = skill
                    if skill.startswith("${workflow.inputs.") and skill.endswith("}"):
                        input_name = skill[len("${workflow.inputs."):-1]
                        input_spec = scenario["pipeline"]["inputs"].get(input_name, {})
                        resolved_skill = input_spec.get("default", "")
                    self.assertTrue(
                        resolved_skill and skill_manager.is_available(resolved_skill),
                        f"unresolvable skill {resolved_skill!r} (from {skill!r}) in "
                        f"{scenario['id']}/{node['id']}",
                    )
                else:
                    self.assertTrue(node.get("command"))
                    self.assertTrue(node.get("outputs"))

    def test_machine_readable_contract_covers_runtime_vocabulary(self):
        schema = json.loads(
            (BACKEND_ROOT / "config/workflow.schema.json").read_text(
                encoding="utf-8"
            )
        )
        definitions = schema["$defs"]
        self.assertEqual(
            {"agent", "command"},
            set(
                definitions["nodeBase"]["properties"]["type"]["enum"]
            ),
        )
        self.assertEqual(
            {
                "file_exists",
                "directory_exists",
                "glob",
                "non_empty_file",
                "json_valid",
            },
            set(
                definitions["quickGate"]["properties"]["type"]["enum"]
            ),
        )
        self.assertIn(
            "ui",
            definitions["workflowInput"]["properties"],
        )
        self.assertEqual(
            definitions["gateAutoFix"]["properties"]["max_rounds"]["default"],
            3,
        )
        self.assertIn(
            "auto_fix",
            definitions["gates"]["properties"],
        )
        self.assertIn("boolean", definitions["workflowInput"]["properties"]["type"]["enum"])

    def test_production_compiler_enforces_machine_readable_schema(self):
        compiler = WorkflowCompiler(
            schema_path=BACKEND_ROOT / "config/workflow.schema.json",
        )
        workflow = {
            "inputs": {},
            "nodes": [
                {
                    **_agent_node("agent"),
                    "unexpected": True,
                }
            ],
        }
        errors = compiler.compile(workflow)
        self.assertTrue(
            any(
                error.startswith("schema nodes.0:")
                and "unexpected" in error
                for error in errors
            ),
            errors,
        )

    def test_declarative_runtime_has_no_production_scenario_branches(self):
        from services.pipeline_service import PipelineService

        catalog = ScenarioCatalog(BACKEND_ROOT / "config")
        scenario_ids = {scenario["id"] for scenario in catalog.list_all()}
        runtime_source = "\n".join(
            (
                inspect.getsource(WorkflowCompiler),
                inspect.getsource(WorkflowEngine),
                inspect.getsource(AgentExecutor),
                inspect.getsource(CommandRunner),
                inspect.getsource(PipelineService._run_declarative_workflow),
            )
        )
        self.assertNotIn("execution_mode", runtime_source)
        for scenario_id in scenario_ids:
            self.assertNotIn(scenario_id, runtime_source)


class TestWorkflowCompiler(unittest.TestCase):
    def test_boolean_workflow_input_accepts_false_and_rejects_non_boolean(self):
        compiler = WorkflowCompiler()
        workflow = {
            "inputs": {
                "enable_result_review": {
                    "type": "boolean",
                    "required": False,
                    "default": True,
                },
            },
            "nodes": [_agent_node("agent")],
        }
        self.assertEqual(
            [],
            compiler.compile(workflow, workflow_inputs={"enable_result_review": False}),
        )
        errors = compiler.compile(
            workflow,
            workflow_inputs={"enable_result_review": "false"},
        )
        self.assertTrue(any("boolean" in error for error in errors), errors)

    def test_valid_workflow_and_dependency_closure(self):
        analyze = _agent_node("analyze")
        migrate = _agent_node(
            "migrate",
            dependencies=["analyze"],
            inputs={
                "source": {
                    "path": "${nodes.analyze.outputs.result}",
                    "type": "json",
                }
            },
        )
        workflow = {"nodes": [analyze, migrate]}
        compiler = WorkflowCompiler()
        self.assertEqual(compiler.compile(workflow), [])
        self.assertEqual(
            compiler.dependency_closure(workflow, ["migrate"]),
            {"analyze", "migrate"},
        )

    def test_rejects_duplicate_unknown_dependency_and_cycle(self):
        duplicate = [_agent_node("same"), _agent_node("same")]
        self.assertTrue(
            any("duplicate" in error for error in WorkflowCompiler().compile({"nodes": duplicate}))
        )
        unknown = _agent_node("node", dependencies=["missing"])
        self.assertTrue(
            any("unknown dependency" in error for error in WorkflowCompiler().compile({"nodes": [unknown]}))
        )
        a = _agent_node("a", dependencies=["b"])
        b = _agent_node("b", dependencies=["a"])
        self.assertTrue(
            any("cycle" in error for error in WorkflowCompiler().compile({"nodes": [a, b]}))
        )

    def test_rejects_non_upstream_reference_and_type_mismatch(self):
        first = _agent_node("first")
        second = _agent_node(
            "second",
            inputs={
                "source": {
                    "path": "${nodes.first.outputs.result}",
                    "type": "directory",
                }
            },
        )
        errors = WorkflowCompiler().compile({"nodes": [first, second]})
        self.assertTrue(any("non-upstream" in error for error in errors))
        self.assertTrue(any("expects directory" in error for error in errors))

    def test_rejects_output_escape_and_missing_agent_command_config(self):
        escaped = _agent_node("escaped")
        escaped["outputs"]["result"]["path"] = "../../outside.json"
        no_agent = {"id": "agent", "type": "agent"}
        no_command = {"id": "command", "type": "command"}
        errors = WorkflowCompiler().compile(
            {"nodes": [escaped, no_agent, no_command]}
        )
        self.assertTrue(any("escapes" in error for error in errors))
        self.assertTrue(any("agent config" in error for error in errors))
        self.assertTrue(any("command string" in error for error in errors))

    def test_resolves_selected_adapter_and_rejects_missing_capability(self):
        class Registry:
            @staticmethod
            def get(_name):
                return SimpleNamespace(capabilities=frozenset())

        node = _agent_node("agent")
        node["agent"] = {
            "adapter": "${workflow.inputs.agent_adapter}",
            "skill": "test-skill",
            "requires": ["structured_events"],
        }
        workflow = {
            "inputs": {
                "agent_adapter": {"type": "text", "required": True},
            },
            "nodes": [node],
        }
        errors = WorkflowCompiler(Registry()).compile(
            workflow,
            workflow_inputs={"agent_adapter": "limited"},
        )
        self.assertTrue(any("limited lacks capabilities" in error for error in errors))
        self.assertTrue(any("skill" in error for error in errors))

    def test_rejects_missing_skill_during_compile(self):
        with tempfile.TemporaryDirectory() as tmp:
            skills = SkillManager(Path(tmp) / "missing-skills")
            node = _agent_node("agent")
            node["agent"] = {
                "adapter": "fake",
                "skill": "missing-skill",
                "requires": ["skill"],
            }
            errors = WorkflowCompiler(
                skill_manager=skills,
            ).compile({"nodes": [node]})
            self.assertIn(
                "node agent: Skill not found: missing-skill",
                errors,
            )

    def test_gate_auto_fix_defaults_to_three_and_validates_override(self):
        node = _agent_node("agent")
        self.assertEqual(WorkflowCompiler().compile({"nodes": [node]}), [])

        node["gates"]["auto_fix"] = {"max_rounds": 5}
        self.assertEqual(WorkflowCompiler().compile({"nodes": [node]}), [])

        node["gates"]["auto_fix"] = {"max_rounds": 0}
        errors = WorkflowCompiler().compile({"nodes": [node]})
        self.assertTrue(any("range 1..10" in error for error in errors))

        node["gates"]["auto_fix"] = {"max_rounds": True}
        errors = WorkflowCompiler().compile({"nodes": [node]})
        self.assertTrue(any("must be an integer" in error for error in errors))


class _FakeAgentExecutor:
    def __init__(self):
        self.calls = []

    async def execute(
        self,
        _adapter,
        _skill,
        _prompt,
        _inputs,
        output_paths,
        *,
        node_id,
        on_stdout=None,
        on_event=None,
        **_kwargs,
    ):
        self.calls.append(node_id)
        if on_stdout:
            await on_stdout(f"ran {node_id}")
        if on_event:
            await on_event(
                {
                    "type": "progress",
                    "phase": "execute",
                    "message": node_id,
                    "progress": 100,
                }
            )
        for name, raw_path in output_paths.items():
            path = Path(raw_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            if name == "verdict":
                value = {"passed": True, "reason": "verified"}
            else:
                value = {"status": "ok", "node": node_id}
            path.write_text(json.dumps(value), encoding="utf-8")
        now = datetime.now()
        return NodeRunResult(
            NodeRunStatus.SUCCEEDED,
            now,
            now,
            0,
            dict(output_paths),
            None,
        )


class _GateFixAgentExecutor:
    def __init__(self, valid_on_round=None):
        self.valid_on_round = valid_on_round
        self.round = 0
        self.initial_calls = []
        self.continue_calls = []

    def supports_capability(self, _adapter, capability):
        return capability == "session_continue"

    async def _run(
        self,
        node_id,
        prompt,
        output_paths,
        *,
        on_session=None,
    ):
        self.round += 1
        if on_session:
            callback_result = on_session(f"session-{node_id}")
            if inspect.isawaitable(callback_result):
                await callback_result
        for raw_path in output_paths.values():
            path = Path(raw_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            if self.valid_on_round == self.round:
                path.write_text('{"status":"fixed"}', encoding="utf-8")
            else:
                path.write_text("not-json", encoding="utf-8")
        now = datetime.now()
        return NodeRunResult(
            NodeRunStatus.SUCCEEDED,
            now,
            now,
            0,
            dict(output_paths),
            None,
            session_id=f"session-{node_id}",
        )

    async def execute(
        self,
        _adapter,
        _skill,
        prompt,
        _inputs,
        output_paths,
        *,
        node_id,
        on_session=None,
        **_kwargs,
    ):
        self.initial_calls.append((node_id, prompt))
        return await self._run(
            node_id,
            prompt,
            output_paths,
            on_session=on_session,
        )

    async def continue_session(
        self,
        _adapter,
        session_id,
        message,
        *,
        node_id,
        output_paths,
        on_session=None,
        **_kwargs,
    ):
        self.continue_calls.append((node_id, session_id, message))
        return await self._run(
            node_id,
            message,
            output_paths,
            on_session=on_session,
        )


class _ProcessCrashRecoveryExecutor:
    def __init__(self, *, recover=True, has_session=True, supports_continue=True):
        self.recover = recover
        self.has_session = has_session
        self.supports_continue = supports_continue
        self.execute_calls = []
        self.continue_calls = []

    def supports_capability(self, _adapter, capability):
        return capability == "session_continue" and self.supports_continue

    async def execute(
        self,
        _adapter,
        _skill,
        _prompt,
        _inputs,
        output_paths,
        *,
        node_id,
        on_session=None,
        **_kwargs,
    ):
        self.execute_calls.append(node_id)
        sid = f"session-{node_id}" if self.has_session else None
        if sid and on_session:
            cb = on_session(sid)
            if inspect.isawaitable(cb):
                await cb
        now = datetime.now()
        return NodeRunResult(
            NodeRunStatus.FAILED,
            now,
            now,
            1,
            dict(output_paths),
            "Agent exited with code 1",
            session_id=sid,
        )

    async def continue_session(
        self,
        _adapter,
        session_id,
        message,
        *,
        node_id,
        output_paths,
        on_session=None,
        **_kwargs,
    ):
        self.continue_calls.append((node_id, session_id, message))
        now = datetime.now()
        if self.recover:
            for raw_path in output_paths.values():
                path = Path(raw_path)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('{"status":"recovered"}', encoding="utf-8")
            return NodeRunResult(
                NodeRunStatus.SUCCEEDED,
                now,
                now,
                0,
                dict(output_paths),
                None,
                session_id=session_id,
            )
        return NodeRunResult(
            NodeRunStatus.FAILED,
            now,
            now,
            1,
            dict(output_paths),
            "Agent exited with code 1",
            session_id=session_id,
        )


class _FakeCommandRunner:
    async def execute(self, _command, *, output_paths, on_stdout=None, **_kwargs):
        if on_stdout:
            await on_stdout("command ran")
        for raw_path in output_paths.values():
            path = Path(raw_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{"status":"ok"}', encoding="utf-8")
        now = datetime.now()
        return NodeRunResult(
            NodeRunStatus.SUCCEEDED,
            now,
            now,
            0,
            dict(output_paths),
            None,
        )


class TestWorkflowEngine(unittest.IsolatedAsyncioTestCase):
    async def test_executes_agent_command_logs_events_outputs_and_gates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            source.mkdir()
            first = _agent_node(
                "first",
                inputs={
                    "source": {
                        "path": "${workflow.inputs.source}",
                        "type": "directory",
                    }
                },
            )
            command = {
                "id": "report",
                "type": "command",
                "depends_on": ["first"],
                "inputs": {
                    "source": {
                        "path": "${nodes.first.outputs.result}",
                        "type": "json",
                    }
                },
                "outputs": {
                    "result": {
                        "path": "nodes/report/outputs/result.json",
                        "type": "json",
                        "required": True,
                    }
                },
                "prompt": "report ${inputs.source}",
                "command": "write ${outputs.result}",
                "gates": {
                    "quick": [
                        {"type": "json_valid", "path": "${outputs.result}"}
                    ]
                },
            }
            workflow = {
                "inputs": {"source": {"required": True}},
                "nodes": [first, command],
            }
            engine = WorkflowEngine(
                WorkflowCompiler(),
                _FakeAgentExecutor(),
                _FakeCommandRunner(),
            )
            result = await engine.execute(
                workflow,
                task_id="task-test",
                task_dir=root / "task",
                workflow_inputs={"source": str(source)},
            )
            self.assertTrue(result.succeeded)
            self.assertEqual(result.statuses["report"], WorkflowNodeStatus.SUCCEEDED)
            self.assertTrue((root / "task/nodes/first/prompt.md").is_file())
            self.assertTrue((root / "task/nodes/first/stdout.log").is_file())
            self.assertTrue((root / "task/nodes/first/stderr.log").is_file())
            self.assertTrue((root / "task/nodes/first/events.jsonl").is_file())
            self.assertTrue(
                (root / "task/nodes/first/gates/preconditions.json").is_file()
            )
            self.assertTrue(
                (root / "task/nodes/first/gates/execution.json").is_file()
            )
            self.assertTrue((root / "task/nodes/first/gates/quick.json").is_file())
            self.assertTrue((root / "task/nodes/first/gates/model.json").is_file())
            self.assertTrue((root / "task/nodes/report/command.sh").is_file())

    async def test_agent_process_crash_recovers_via_continue(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workflow = {"inputs": {}, "nodes": [_agent_node("crash")]}
            executor = _ProcessCrashRecoveryExecutor(recover=True)
            engine = WorkflowEngine(
                WorkflowCompiler(), executor, _FakeCommandRunner()
            )
            result = await engine.execute(
                workflow,
                task_id="task-test",
                task_dir=root / "task",
                workflow_inputs={},
            )
            self.assertEqual(
                result.statuses["crash"], WorkflowNodeStatus.SUCCEEDED
            )
            self.assertEqual(len(executor.continue_calls), 1)
            self.assertEqual(executor.continue_calls[0][2], "继续执行")

    async def test_agent_process_crash_continue_failure_fails_node(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workflow = {"inputs": {}, "nodes": [_agent_node("crash")]}
            executor = _ProcessCrashRecoveryExecutor(recover=False)
            engine = WorkflowEngine(
                WorkflowCompiler(), executor, _FakeCommandRunner()
            )
            result = await engine.execute(
                workflow,
                task_id="task-test",
                task_dir=root / "task",
                workflow_inputs={},
            )
            self.assertEqual(
                result.statuses["crash"], WorkflowNodeStatus.FAILED
            )
            self.assertEqual(len(executor.continue_calls), 1)

    async def test_agent_process_crash_without_continue_support_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workflow = {"inputs": {}, "nodes": [_agent_node("crash")]}
            executor = _ProcessCrashRecoveryExecutor(supports_continue=False)
            engine = WorkflowEngine(
                WorkflowCompiler(), executor, _FakeCommandRunner()
            )
            result = await engine.execute(
                workflow,
                task_id="task-test",
                task_dir=root / "task",
                workflow_inputs={},
            )
            self.assertEqual(
                result.statuses["crash"], WorkflowNodeStatus.FAILED
            )
            self.assertEqual(len(executor.continue_calls), 0)

    async def test_agent_process_crash_without_session_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workflow = {"inputs": {}, "nodes": [_agent_node("crash")]}
            executor = _ProcessCrashRecoveryExecutor(has_session=False)
            engine = WorkflowEngine(
                WorkflowCompiler(), executor, _FakeCommandRunner()
            )
            result = await engine.execute(
                workflow,
                task_id="task-test",
                task_dir=root / "task",
                workflow_inputs={},
            )
            self.assertEqual(
                result.statuses["crash"], WorkflowNodeStatus.FAILED
            )
            self.assertEqual(len(executor.continue_calls), 0)

    async def test_missing_input_blocks_only_branch_and_skips_downstream(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            blocked = _agent_node(
                "blocked",
                inputs={
                    "source": {
                        "path": "${workflow.inputs.missing}",
                        "type": "file",
                    }
                },
            )
            downstream = _agent_node("downstream", dependencies=["blocked"])
            independent = _agent_node("independent")
            workflow = {
                "inputs": {"missing": {"required": True}},
                "nodes": [blocked, downstream, independent],
            }
            agent = _FakeAgentExecutor()
            engine = WorkflowEngine(
                WorkflowCompiler(),
                agent,
                _FakeCommandRunner(),
            )
            missing = root / "does-not-exist"
            result = await engine.execute(
                workflow,
                task_id="task-test",
                task_dir=root / "task",
                workflow_inputs={"missing": str(missing)},
            )
            self.assertEqual(result.statuses["blocked"], WorkflowNodeStatus.BLOCKED)
            self.assertEqual(result.statuses["downstream"], WorkflowNodeStatus.SKIPPED)
            self.assertEqual(result.statuses["independent"], WorkflowNodeStatus.SUCCEEDED)
            self.assertEqual(agent.calls, ["independent"])
            blocked_dir = root / "task/nodes/blocked"
            self.assertTrue((blocked_dir / "stdout.log").is_file())
            self.assertTrue((blocked_dir / "stderr.log").is_file())
            self.assertTrue((blocked_dir / "events.jsonl").is_file())
            preconditions = json.loads(
                (blocked_dir / "gates/preconditions.json").read_text()
            )
            self.assertFalse(preconditions["passed"])
            self.assertFalse((blocked_dir / "prompt.md").exists())

    async def test_parallel_fast_node_reports_succeeded_before_slow_sibling_finishes(self):
        """A node that completes early in a parallel wave must notify its
        terminal status immediately, rather than being held back until the
        whole ``asyncio.gather`` wave returns. This is the regression guard
        for the "鸿蒙壳工程 stays running while Figma 解析 still executes"
        defect: parallel siblings should reflect their real terminal status
        as soon as they finish.
        """
        import asyncio

        fast = _agent_node("fast")
        slow = _agent_node("slow")
        workflow = {"inputs": {}, "nodes": [fast, slow]}

        fast_succeeded_seen_by_slow = asyncio.Event()

        class ParallelExecutor(_FakeAgentExecutor):
            async def execute(self, *args, **kwargs):
                node_id = kwargs["node_id"]
                if node_id == "slow":
                    # Slow yields once so fast can run to completion and
                    # notify its terminal status. If the old batched-
                    # notification behavior is restored, fast's SUCCEEDED
                    # will not have been delivered yet at this point.
                    await asyncio.sleep(0)
                    await asyncio.sleep(0)
                    if not fast_succeeded_seen_by_slow.is_set():
                        raise AssertionError(
                            "fast node did not report SUCCEEDED before "
                            "slow finished; terminal notification is still "
                            "batched behind asyncio.gather"
                        )
                return await super().execute(*args, **kwargs)

        agent = ParallelExecutor()
        engine = WorkflowEngine(
            WorkflowCompiler(), agent, _FakeCommandRunner()
        )

        async def on_status(node_id, status, _error):
            if (
                node_id == "fast"
                and status == WorkflowNodeStatus.SUCCEEDED
            ):
                fast_succeeded_seen_by_slow.set()

        with tempfile.TemporaryDirectory() as tmp:
            await engine.execute(
                workflow,
                task_id="task-test",
                task_dir=Path(tmp),
                workflow_inputs={},
                on_status=on_status,
            )

        self.assertTrue(fast_succeeded_seen_by_slow.is_set())

    async def test_required_output_gate_fails_truthful_empty_success(self):
        class EmptyAgent(_FakeAgentExecutor):
            async def execute(
                self,
                _adapter,
                _skill,
                _prompt,
                _inputs,
                output_paths,
                *,
                node_id,
                **_kwargs,
            ):
                self.calls.append(node_id)
                now = datetime.now()
                return NodeRunResult(
                    NodeRunStatus.SUCCEEDED,
                    now,
                    now,
                    0,
                    dict(output_paths),
                    None,
                )

        node = _agent_node("empty")
        downstream = _agent_node("downstream", dependencies=["empty"])
        engine = WorkflowEngine(
            WorkflowCompiler(),
            EmptyAgent(),
            _FakeCommandRunner(),
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = await engine.execute(
                {"nodes": [node, downstream]},
                task_id="task-test",
                task_dir=root,
                workflow_inputs={},
            )
            execution = json.loads(
                (root / "nodes/empty/gates/execution.json").read_text()
            )
            quick = json.loads(
                (root / "nodes/empty/gates/quick.json").read_text()
            )
        self.assertEqual(WorkflowNodeStatus.FAILED, result.statuses["empty"])
        self.assertEqual(WorkflowNodeStatus.SKIPPED, result.statuses["downstream"])
        self.assertTrue(execution["passed"])
        self.assertFalse(quick["results"][0]["passed"])

    async def test_gate_failure_continues_same_session_until_default_third_round(self):
        node = _agent_node("fixable")
        executor = _GateFixAgentExecutor(valid_on_round=3)
        states = []
        engine = WorkflowEngine(
            WorkflowCompiler(),
            executor,
            _FakeCommandRunner(),
        )
        with tempfile.TemporaryDirectory() as tmp:
            task_dir = Path(tmp)
            result = await engine.execute(
                {"nodes": [node]},
                task_id="task-test",
                task_dir=task_dir,
                workflow_inputs={},
                on_gate_retry=lambda state: states.append(dict(state)),
            )

            self.assertTrue(result.succeeded)
            self.assertEqual(len(executor.initial_calls), 1)
            self.assertEqual(len(executor.continue_calls), 2)
            self.assertTrue(
                all(
                    session_id == "session-fixable"
                    for _node_id, session_id, _message in executor.continue_calls
                )
            )
            prompt_suffix = GATE_AUTO_FIX_PROMPT.split("{feedback}", 1)[0]
            for _node_id, _session_id, message in executor.continue_calls:
                self.assertIn(prompt_suffix, message)
                self.assertIn('"passed": false', message)
                self.assertIn('"json_valid"', message)

            state = result.gate_retry_states["fixable"]
            self.assertEqual(state.current_round, 3)
            self.assertEqual(state.max_rounds, 3)
            self.assertEqual(state.status, "succeeded")
            self.assertEqual(
                [(item["round"], item["status"]) for item in states],
                [(2, "running"), (3, "running"), (3, "succeeded")],
            )
            for gate_round in ("1", "2"):
                self.assertTrue(
                    (
                        task_dir
                        / "nodes"
                        / "fixable"
                        / "attempts"
                        / "1"
                        / "gate-attempts"
                        / gate_round
                        / "gate-feedback.json"
                    ).is_file()
                )

    async def test_gate_auto_fix_honors_yaml_round_limit(self):
        node = _agent_node("exhausted")
        node["gates"]["auto_fix"] = {"max_rounds": 2}
        executor = _GateFixAgentExecutor()
        engine = WorkflowEngine(
            WorkflowCompiler(),
            executor,
            _FakeCommandRunner(),
        )
        with tempfile.TemporaryDirectory() as tmp:
            result = await engine.execute(
                {"nodes": [node]},
                task_id="task-test",
                task_dir=Path(tmp),
                workflow_inputs={},
            )

        self.assertEqual(
            result.statuses["exhausted"],
            WorkflowNodeStatus.FAILED,
        )
        self.assertIn(
            "gate_auto_fix_exhausted",
            result.errors["exhausted"],
        )
        self.assertEqual(len(executor.continue_calls), 1)
        state = result.gate_retry_states["exhausted"]
        self.assertEqual(state.current_round, 2)
        self.assertEqual(state.status, "exhausted")

    async def test_interrupted_gate_auto_fix_restores_feedback_and_session(self):
        node = _agent_node("resumed")
        executor = _GateFixAgentExecutor(valid_on_round=1)
        engine = WorkflowEngine(
            WorkflowCompiler(),
            executor,
            _FakeCommandRunner(),
        )
        with tempfile.TemporaryDirectory() as tmp:
            task_dir = Path(tmp)
            feedback_path = (
                task_dir
                / "nodes"
                / "resumed"
                / "attempts"
                / "1"
                / "gate-attempts"
                / "1"
                / "gate-feedback.json"
            )
            feedback_path.parent.mkdir(parents=True)
            feedback_path.write_text(
                '{"error":"previous gate failure"}',
                encoding="utf-8",
            )
            result = await engine.execute(
                {"nodes": [node]},
                task_id="task-test",
                task_dir=task_dir,
                workflow_inputs={},
                node_session_ids={"resumed": "session-resumed"},
                initial_gate_retry_states={
                    "resumed": {
                        "current_round": 2,
                        "max_rounds": 3,
                        "status": "running",
                        "last_error": "previous gate failure",
                        "feedback_path": str(feedback_path),
                    }
                },
            )

        self.assertTrue(result.succeeded)
        self.assertEqual(executor.initial_calls, [])
        self.assertEqual(len(executor.continue_calls), 1)
        self.assertIn(
            "previous gate failure",
            executor.continue_calls[0][2],
        )
        self.assertEqual(
            result.gate_retry_states["resumed"].current_round,
            2,
        )

    async def test_resume_reuses_only_nodes_with_current_gate_evidence(self):
        first = _agent_node("first")
        second = _agent_node("second", dependencies=["first"])
        agent = _FakeAgentExecutor()
        engine = WorkflowEngine(
            WorkflowCompiler(),
            agent,
            _FakeCommandRunner(),
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            initial = await engine.execute(
                {"nodes": [first, second]},
                task_id="task-test",
                task_dir=root,
                workflow_inputs={},
            )
            self.assertTrue(initial.succeeded)

            agent.calls.clear()
            resumed = await engine.execute(
                {"nodes": [first, second]},
                task_id="task-test",
                task_dir=root,
                workflow_inputs={},
                completed_node_ids=["first"],
            )
            self.assertTrue(resumed.succeeded)
            self.assertEqual(["second"], agent.calls)

            (root / "nodes/first/outputs/result.json").write_text(
                "not-json",
                encoding="utf-8",
            )
            agent.calls.clear()
            rerun = await engine.execute(
                {"nodes": [first, second]},
                task_id="task-test",
                task_dir=root,
                workflow_inputs={},
                completed_node_ids=["first"],
            )
            self.assertTrue(rerun.succeeded)
            self.assertEqual(["first", "second"], agent.calls)

    async def test_resume_can_preserve_partial_outputs_for_started_node(self):
        node = _agent_node("resumed")

        class ResumeAwareAgent(_FakeAgentExecutor):
            def __init__(self):
                super().__init__()
                self.preexisting_output = None

            async def execute(self, *args, **kwargs):
                output_paths = (
                    kwargs["output_paths"]
                    if "output_paths" in kwargs
                    else args[4]
                )
                output_path = Path(output_paths["result"])
                if output_path.exists():
                    self.preexisting_output = output_path.read_text(
                        encoding="utf-8"
                    )
                return await super().execute(*args, **kwargs)

        agent = ResumeAwareAgent()
        engine = WorkflowEngine(
            WorkflowCompiler(),
            agent,
            _FakeCommandRunner(),
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            partial = root / "nodes/resumed/outputs/result.json"
            partial.parent.mkdir(parents=True)
            partial.write_text('{"status":"partial"}', encoding="utf-8")

            result = await engine.execute(
                {"nodes": [node]},
                task_id="task-test",
                task_dir=root,
                workflow_inputs={},
                preserve_output_node_ids=["resumed"],
            )

            self.assertTrue(result.succeeded, result.errors)
            self.assertEqual('{"status":"partial"}', agent.preexisting_output)

    async def test_selected_subset_starts_dependency_before_selected_node(self):
        first = _agent_node("first")
        second = _agent_node("second", dependencies=["first"])
        engine = WorkflowEngine(
            WorkflowCompiler(),
            _FakeAgentExecutor(),
            _FakeCommandRunner(),
        )
        with tempfile.TemporaryDirectory() as tmp:
            result = await engine.execute(
                {"nodes": [first, second]},
                task_id="task-test",
                task_dir=Path(tmp),
                workflow_inputs={},
                selected_node_ids=["second"],
            )
        self.assertEqual(result.statuses["first"], WorkflowNodeStatus.SUCCEEDED)
        self.assertEqual(result.statuses["second"], WorkflowNodeStatus.SUCCEEDED)

    async def test_model_gate_writes_and_requires_structured_verdict(self):
        node = _agent_node("evaluated")
        node["gates"]["model"] = {
            "enabled": True,
            "adapter": "fake",
            "prompt": "Evaluate ${outputs.result}",
        }
        agent = _FakeAgentExecutor()
        engine = WorkflowEngine(
            WorkflowCompiler(),
            agent,
            _FakeCommandRunner(),
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = await engine.execute(
                {"nodes": [node]},
                task_id="task-test",
                task_dir=root,
                workflow_inputs={},
            )
            verdict = json.loads(
                (root / "nodes/evaluated/gates/model-verdict.json").read_text()
            )
        self.assertTrue(result.succeeded)
        self.assertTrue(verdict["passed"])
        self.assertEqual(agent.calls, ["evaluated", "evaluated-model-gate"])


class TestProductionDeclarativeWiring(unittest.IsolatedAsyncioTestCase):
    async def test_removed_dynamic_routes_always_return_gone(self):
        from routes.tasks import create_custom_task, preview_prompt

        for endpoint in (create_custom_task, preview_prompt):
            with self.assertRaises(HTTPException) as raised:
                await endpoint(object())
            self.assertEqual(410, raised.exception.status_code)

    async def test_legacy_untyped_task_is_read_only(self):
        from application import ApplicationContainer
        from models.models import (
            Pipeline,
            PipelineNode,
            TaskExecution,
            TaskStatus,
        )

        with tempfile.TemporaryDirectory() as tmp:
            container = ApplicationContainer(Path(tmp) / "data")
            task = TaskExecution(
                id="task-legacy",
                scenario_id="d2c-figma-to-arkui",
                scenario_name="Legacy D2C",
                status=TaskStatus.FAILED,
                pipeline=Pipeline(
                    nodes=[PipelineNode(id="figma-fetch", name="Figma fetch")]
                ),
                android_project_path="/tmp/source",
                target_project_path="/tmp/target",
            )
            container.task_repository.save(task)

            with self.assertRaisesRegex(
                ValueError,
                "read-only",
            ):
                await container.pipeline_service.start_task(task.id)
            with self.assertRaisesRegex(
                ValueError,
                "read-only",
            ):
                await container.pipeline_service.resume_from_failed(task.id)
            self.assertEqual([], container.task_supervisor.list_managed(task.id))

    async def test_static_catalog_task_uses_workflow_engine_not_legacy_runner(self):
        from application import ApplicationContainer
        from models.models import TaskRequest, TaskStatus

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            target = root / "target"
            source.mkdir()
            target.mkdir()
            container = ApplicationContainer(root / "data")
            container.scenario_service.load()
            task = container.pipeline_service.create_task(
                TaskRequest(
                    scenario_id="dfx-jscrash",
                    android_project_path=str(source),
                    target_project_path=str(target),
                    coding_agent_type="opencode",
                ),
                container.scenario_service,
            )
            self.assertEqual(task.pipeline.nodes[0].type, "agent")
            called = []

            async def execute(_workflow, **kwargs):
                called.append(kwargs["task_id"])
                callback = kwargs["on_status"]
                node_id = task.pipeline.nodes[0].id
                self.assertEqual(kwargs["node_session_ids"], {})
                self.assertEqual(kwargs["initial_gate_retry_states"], {})
                await callback(node_id, WorkflowNodeStatus.RUNNING, None)
                await kwargs["on_session"](node_id, "session-persisted")
                await kwargs["on_gate_retry"](
                    {
                        "node_id": node_id,
                        "round": 2,
                        "max_rounds": 3,
                        "status": "running",
                        "error": "json gate failed",
                        "feedback_path": None,
                    }
                )
                await callback(node_id, WorkflowNodeStatus.SUCCEEDED, None)
                return WorkflowExecutionResult(
                    {node_id: WorkflowNodeStatus.SUCCEEDED},
                    {},
                )

            original_execute = container.workflow_engine.execute
            container.workflow_engine.execute = execute
            try:
                await container.pipeline_service.start_task(task.id)
                for _ in range(100):
                    if task.status != TaskStatus.RUNNING:
                        break
                    await __import__("asyncio").sleep(0.01)
            finally:
                container.workflow_engine.execute = original_execute
            self.assertEqual(called, [task.id])
            self.assertEqual(task.status, TaskStatus.COMPLETED)
            self.assertEqual(
                container.task_repository.require(task.id).pipeline.nodes[0].session_id,
                "session-persisted",
            )
            self.assertEqual(
                container.task_repository.require(
                    task.id
                ).gate_retry_states[task.pipeline.nodes[0].id].current_round,
                2,
            )

    async def test_missing_skill_preflight_keeps_task_and_nodes_not_running(self):
        from application import ApplicationContainer
        from models.models import NodeStatus, TaskRequest, TaskStatus

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            target = root / "target"
            source.mkdir()
            target.mkdir()
            container = ApplicationContainer(root / "data")
            container.scenario_service.load()
            task = container.pipeline_service.create_task(
                TaskRequest(
                    scenario_id="dfx-jscrash",
                    android_project_path=str(source),
                    target_project_path=str(target),
                    coding_agent_type="opencode",
                ),
                container.scenario_service,
            )
            missing_skills = SkillManager(root / "missing-skills")
            missing_skills.load()
            container.workflow_compiler._skills = missing_skills

            with self.assertRaisesRegex(
                WorkflowValidationError,
                "Skill not found",
            ):
                await container.pipeline_service.start_task(task.id)

            persisted = container.task_repository.require(task.id)
            self.assertEqual(persisted.status, TaskStatus.CREATED)
            self.assertTrue(
                all(node.status == NodeStatus.PENDING for node in persisted.pipeline.nodes)
            )
            self.assertEqual(
                container.task_supervisor.list_managed(task.id),
                [],
            )

    async def test_static_task_resume_stays_on_workflow_engine(self):
        from application import ApplicationContainer
        from models.models import NodeStatus, TaskRequest, TaskStatus

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            target = root / "target"
            source.mkdir()
            target.mkdir()
            container = ApplicationContainer(root / "data")
            container.scenario_service.load()
            task = container.pipeline_service.create_task(
                TaskRequest(
                    scenario_id="full-migration-android-to-kmp-validate-loop",
                    android_project_path=str(source),
                    target_project_path=str(target),
                    coding_agent_type="opencode",
                ),
                container.scenario_service,
            )
            task.pipeline.nodes[0].status = NodeStatus.SUCCEEDED
            task.pipeline.nodes[1].status = NodeStatus.FAILED
            task.pipeline.nodes[1].session_id = "session-resume"
            task.pipeline.nodes[1].started_at = datetime.now()
            task.pipeline.nodes[2].status = NodeStatus.SKIPPED
            task.status = TaskStatus.FAILED
            container.pipeline_service.save_task(task)
            captured = []
            captured_sessions = []
            captured_preserved_outputs = []

            async def execute(workflow, **kwargs):
                captured.append(list(kwargs["completed_node_ids"]))
                captured_sessions.append(dict(kwargs["node_session_ids"]))
                captured_preserved_outputs.append(
                    list(kwargs["preserve_output_node_ids"])
                )
                return WorkflowExecutionResult(
                    {
                        node["id"]: WorkflowNodeStatus.SUCCEEDED
                        for node in workflow["nodes"]
                    },
                    {},
                )

            original_execute = container.workflow_engine.execute
            container.workflow_engine.execute = execute
            try:
                await container.pipeline_service.resume_from_failed(task.id)
                for _ in range(100):
                    if task.status != TaskStatus.RUNNING:
                        break
                    await __import__("asyncio").sleep(0.01)
            finally:
                container.workflow_engine.execute = original_execute
            self.assertEqual([["analyze"]], captured)
            self.assertEqual(
                [{"migrate": "session-resume"}],
                captured_sessions,
            )
            self.assertEqual([["migrate"]], captured_preserved_outputs)
            self.assertEqual(TaskStatus.COMPLETED, task.status)
            self.assertFalse(
                hasattr(container.pipeline_service, "_run_pipeline_e2e")
            )


class _VerdictAgentExecutor:
    """Write a sequence of verdicts to the validate output; pass through migrate."""

    def __init__(self, verdict_sequence):
        self.verdict_sequence = list(verdict_sequence)
        self.calls = []

    async def execute(
        self,
        _adapter,
        _skill,
        _prompt,
        _inputs,
        output_paths,
        *,
        node_id,
        on_stdout=None,
        on_event=None,
        **_kwargs,
    ):
        self.calls.append(node_id)
        if on_stdout:
            await on_stdout(f"ran {node_id}")
        for name, raw_path in output_paths.items():
            path = Path(raw_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            if name == "result" and node_id == "validate":
                verdict = self.verdict_sequence.pop(0)
                value = {"verdict": verdict}
            else:
                value = {"status": "ok", "node": node_id}
            path.write_text(json.dumps(value), encoding="utf-8")
        now = datetime.now()
        return NodeRunResult(
            NodeRunStatus.SUCCEEDED,
            now,
            now,
            0,
            dict(output_paths),
            None,
        )


class _ContinuableVerdictAgentExecutor:
    def __init__(self, verdict_sequence):
        self.verdict_sequence = list(verdict_sequence)
        self.initial_calls = []
        self.continue_calls = []

    def supports_capability(self, _adapter, capability):
        return capability == "session_continue"

    async def _complete(
        self,
        node_id,
        output_paths,
        *,
        session_id,
        on_session=None,
    ):
        if on_session:
            callback_result = on_session(session_id)
            if inspect.isawaitable(callback_result):
                await callback_result
        for name, raw_path in output_paths.items():
            path = Path(raw_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            if name == "result" and node_id == "validate":
                value = {"verdict": self.verdict_sequence.pop(0)}
            else:
                value = {"status": "ok", "node": node_id}
            path.write_text(json.dumps(value), encoding="utf-8")
        now = datetime.now()
        return NodeRunResult(
            NodeRunStatus.SUCCEEDED,
            now,
            now,
            0,
            dict(output_paths),
            None,
            session_id=session_id,
        )

    async def execute(
        self,
        _adapter,
        _skill,
        prompt,
        _inputs,
        output_paths,
        *,
        node_id,
        on_session=None,
        **_kwargs,
    ):
        session_id = f"session-{node_id}"
        self.initial_calls.append((node_id, prompt))
        return await self._complete(
            node_id,
            output_paths,
            session_id=session_id,
            on_session=on_session,
        )

    async def continue_session(
        self,
        _adapter,
        session_id,
        message,
        *,
        node_id,
        output_paths,
        on_session=None,
        **_kwargs,
    ):
        self.continue_calls.append((node_id, session_id, message))
        return await self._complete(
            node_id,
            output_paths,
            session_id=session_id,
            on_session=on_session,
        )


def _remediation_workflow(max_rounds=3):
    return {
        "inputs": {},
        "nodes": [
            {
                "id": "migrate",
                "name": "migrate",
                "type": "agent",
                "depends_on": [],
                "inputs": {
                    "remediation_feedback": {
                        "path": "${remediation.feedback}",
                        "type": "json",
                        "required": False,
                    }
                },
                "outputs": {
                    "result": {
                        "path": "nodes/migrate/outputs/result.json",
                        "type": "json",
                        "required": True,
                    }
                },
                "agent": {"adapter": "opencode", "skill": "x", "requires": ["skill"]},
                "prompt": "migrate ${inputs.remediation_feedback}",
            },
            {
                "id": "validate",
                "name": "validate",
                "type": "agent",
                "depends_on": ["migrate"],
                "inputs": {
                    "migrate_result": {
                        "path": "${nodes.migrate.outputs.result}",
                        "type": "json",
                        "required": True,
                    }
                },
                "outputs": {
                    "result": {
                        "path": "nodes/validate/outputs/result.json",
                        "type": "json",
                        "required": True,
                    }
                },
                "agent": {"adapter": "opencode", "skill": "x", "requires": ["skill"]},
                "prompt": "validate",
                "remediation": {
                    "back_to": "migrate",
                    "label": "fix",
                    "max_rounds": max_rounds,
                    "decision": {
                        "output": "result",
                        "json_pointer": "/verdict",
                        "outcomes": {
                            "succeeded": ["PASSED"],
                            "remediate": ["NEEDS_FIX"],
                            "blocked": ["BLOCKED"],
                            "failed": ["FAILED"],
                        },
                    },
                },
            },
        ],
    }


class TestWorkflowEngineRemediation(unittest.IsolatedAsyncioTestCase):
    async def _run(self, executor, max_rounds=3):
        with tempfile.TemporaryDirectory() as tmp:
            engine = WorkflowEngine(
                compiler=WorkflowCompiler(),
                agent_executor=executor,
                command_runner=_FakeCommandRunner(),
            )
            task_dir = Path(tmp)
            (task_dir / "nodes" / "migrate" / "outputs").mkdir(parents=True)
            (task_dir / "nodes" / "migrate" / "gates").mkdir(parents=True)
            (task_dir / "nodes" / "migrate" / "attempts").mkdir(parents=True)
            (task_dir / "nodes" / "validate" / "outputs").mkdir(parents=True)
            (task_dir / "nodes" / "validate" / "gates").mkdir(parents=True)
            (task_dir / "nodes" / "validate" / "attempts").mkdir(parents=True)
            return await engine.execute(
                _remediation_workflow(max_rounds=max_rounds),
                task_id="t",
                task_dir=task_dir,
                workflow_inputs={},
            )

    async def test_verdict_passed_completes_in_one_round(self):
        result = await self._run(_VerdictAgentExecutor(["PASSED"]))
        self.assertEqual(
            result.statuses["validate"], WorkflowNodeStatus.SUCCEEDED
        )
        self.assertEqual(
            result.statuses["migrate"], WorkflowNodeStatus.SUCCEEDED
        )
        state = result.remediation_states["validate"]
        self.assertEqual(state.current_round, 1)
        self.assertEqual(state.status, "succeeded")

    async def test_verdict_remediate_then_passed_advances_round(self):
        result = await self._run(_VerdictAgentExecutor(["NEEDS_FIX", "PASSED"]))
        self.assertEqual(
            result.statuses["validate"], WorkflowNodeStatus.SUCCEEDED
        )
        state = result.remediation_states["validate"]
        self.assertEqual(state.current_round, 2)
        self.assertEqual(state.status, "succeeded")
        self.assertEqual(
            result.statuses.get("migrate"), WorkflowNodeStatus.SUCCEEDED
        )

    async def test_verdict_remediate_until_exhausted_fails(self):
        result = await self._run(
            _VerdictAgentExecutor(["NEEDS_FIX", "NEEDS_FIX", "NEEDS_FIX"]),
            max_rounds=3,
        )
        self.assertEqual(
            result.statuses["validate"], WorkflowNodeStatus.FAILED
        )
        self.assertIn("remediation_exhausted", result.errors.get("validate", ""))
        state = result.remediation_states["validate"]
        self.assertEqual(state.status, "exhausted")
        self.assertEqual(state.current_round, 3)

    async def test_verdict_blocked_marks_controller_blocked(self):
        result = await self._run(_VerdictAgentExecutor(["BLOCKED"]))
        self.assertEqual(
            result.statuses["validate"], WorkflowNodeStatus.BLOCKED
        )
        state = result.remediation_states["validate"]
        self.assertEqual(state.status, "blocked")

    async def test_unknown_verdict_fails_with_invalid_marker(self):
        result = await self._run(_VerdictAgentExecutor(["WAT"]))
        self.assertEqual(
            result.statuses["validate"], WorkflowNodeStatus.FAILED
        )
        self.assertIn(
            "remediation_decision_invalid",
            result.errors.get("validate", ""),
        )

    async def test_attempt_snapshots_persist_each_round(self):
        with tempfile.TemporaryDirectory() as tmp:
            task_dir = Path(tmp)
            for nid in ("migrate", "validate"):
                for sub in ("outputs", "gates", "attempts"):
                    (task_dir / "nodes" / nid / sub).mkdir(parents=True)
            executor = _VerdictAgentExecutor(["NEEDS_FIX", "PASSED"])
            engine = WorkflowEngine(
                compiler=WorkflowCompiler(),
                agent_executor=executor,
                command_runner=_FakeCommandRunner(),
            )
            await engine.execute(
                _remediation_workflow(max_rounds=3),
                task_id="t",
                task_dir=task_dir,
                workflow_inputs={},
            )
            migrate_attempts = sorted(
                p.name for p in (task_dir / "nodes/migrate/attempts").iterdir()
            )
            validate_attempts = sorted(
                p.name for p in (task_dir / "nodes/validate/attempts").iterdir()
            )
            self.assertEqual(migrate_attempts, ["1", "2"])
            self.assertEqual(validate_attempts, ["1", "2"])
            for round_n in ("1", "2"):
                attempt = task_dir / "nodes/validate/attempts" / round_n
                self.assertTrue((attempt / "outputs/result.json").is_file())
                self.assertTrue((attempt / "prompt.md").is_file())

    async def test_continuable_agents_reuse_per_node_sessions_with_feedback_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            task_dir = Path(tmp)
            executor = _ContinuableVerdictAgentExecutor(
                ["NEEDS_FIX", "PASSED"]
            )
            persisted_sessions = []
            engine = WorkflowEngine(
                compiler=WorkflowCompiler(),
                agent_executor=executor,
                command_runner=_FakeCommandRunner(),
            )
            result = await engine.execute(
                _remediation_workflow(max_rounds=3),
                task_id="t",
                task_dir=task_dir,
                workflow_inputs={},
                on_session=lambda node_id, session_id: persisted_sessions.append(
                    (node_id, session_id)
                ),
            )

            self.assertTrue(result.succeeded)
            self.assertEqual(
                result.node_session_ids,
                {
                    "migrate": "session-migrate",
                    "validate": "session-validate",
                },
            )
            self.assertCountEqual(
                persisted_sessions,
                [
                    ("migrate", "session-migrate"),
                    ("validate", "session-validate"),
                ],
            )
            self.assertEqual(
                [(node_id, session_id) for node_id, session_id, _ in executor.continue_calls],
                [
                    ("migrate", "session-migrate"),
                    ("validate", "session-validate"),
                ],
            )

            feedback_path = (
                task_dir
                / "nodes"
                / "validate"
                / "attempts"
                / "1"
                / "remediation-feedback.json"
            )
            feedback = json.loads(feedback_path.read_text(encoding="utf-8"))
            self.assertEqual(
                feedback["inputs"]["migrate_result"]["content"],
                {"status": "ok", "node": "migrate"},
            )
            self.assertEqual(
                feedback["outputs"]["result"]["content"],
                {"verdict": "NEEDS_FIX"},
            )
            self.assertEqual(feedback["verdict"], "NEEDS_FIX")

            expected_suffix = REMEDIATION_CONTINUE_PROMPT.split(
                "{feedback}",
                1,
            )[0]
            for node_id, _session_id, message in executor.continue_calls:
                self.assertIn(expected_suffix, message)
                self.assertIn('"NEEDS_FIX"', message)
                self.assertIn('"status": "ok"', message)
                self.assertEqual(
                    (
                        task_dir
                        / "nodes"
                        / node_id
                        / "attempts"
                        / "2"
                        / "prompt.md"
                    ).read_text(encoding="utf-8"),
                    message,
                )

    async def test_interrupted_remediation_restores_round_feedback_and_sessions(self):
        with tempfile.TemporaryDirectory() as tmp:
            task_dir = Path(tmp)
            feedback_path = (
                task_dir
                / "nodes"
                / "validate"
                / "attempts"
                / "1"
                / "remediation-feedback.json"
            )
            feedback_path.parent.mkdir(parents=True)
            feedback_path.write_text(
                '{"verdict":"NEEDS_FIX","inputs":{"metric":84}}',
                encoding="utf-8",
            )
            executor = _ContinuableVerdictAgentExecutor(["PASSED"])
            engine = WorkflowEngine(
                compiler=WorkflowCompiler(),
                agent_executor=executor,
                command_runner=_FakeCommandRunner(),
            )
            result = await engine.execute(
                _remediation_workflow(max_rounds=3),
                task_id="t",
                task_dir=task_dir,
                workflow_inputs={},
                node_session_ids={
                    "migrate": "session-migrate",
                    "validate": "session-validate",
                },
                initial_remediation_states={
                    "validate": {
                        "back_to": "migrate",
                        "current_round": 2,
                        "max_rounds": 3,
                        "status": "running",
                        "last_verdict": "NEEDS_FIX",
                        "feedback_path": str(feedback_path),
                    }
                },
            )

            self.assertTrue(result.succeeded)
            self.assertEqual(executor.initial_calls, [])
            self.assertEqual(
                [
                    (node_id, session_id)
                    for node_id, session_id, _message in executor.continue_calls
                ],
                [
                    ("migrate", "session-migrate"),
                    ("validate", "session-validate"),
                ],
            )
            self.assertEqual(
                result.remediation_states["validate"].current_round,
                2,
            )


if __name__ == "__main__":
    unittest.main()
