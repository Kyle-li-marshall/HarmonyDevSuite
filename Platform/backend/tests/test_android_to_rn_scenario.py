from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import sys
import tempfile
import unittest


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import PipelineNode
from services.execution_types import NodeRunResult, NodeRunStatus
from services.scenario_catalog import ScenarioCatalog
from services.workflow_compiler import WorkflowCompiler
from services.workflow_engine import WorkflowEngine, WorkflowNodeStatus


SCENARIO_ID = "full-migration-android-to-rn"
EXPECTED_NODES = ["spec", "implement", "audit", "bugfix", "report"]
EXPECTED_SKILLS = {
    "spec": "harmony-migration-spec",
    "implement": "harmony-migration-implement",
    "audit": "harmony-migration-audit",
    "bugfix": "harmony-migration-bugfix",
}
# Must match pipeline_service._declarative_workflow_definition.
ALLOWED_KEYS = {
    "id", "name", "type", "description", "depends_on",
    "inputs", "outputs", "prompt", "agent", "command",
    "gates", "timeout", "remediation",
}


def _serialize_node(raw: dict) -> dict:
    node = PipelineNode(**raw)
    dumped = node.model_dump(mode="python", exclude_none=True)
    return {
        key: value
        for key, value in dumped.items()
        if key in ALLOWED_KEYS
    }


class AndroidToRnScenarioContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = ScenarioCatalog(BACKEND_ROOT / "config")
        cls.catalog.load()
        cls.scenario = cls.catalog.get(SCENARIO_ID)
        cls.nodes = {
            node["id"]: _serialize_node(node)
            for node in cls.scenario["pipeline"]["nodes"]
        }

    def test_scenario_source_is_versioned_yaml(self):
        source = self.catalog.source_for(SCENARIO_ID)
        self.assertEqual(
            BACKEND_ROOT
            / "config"
            / "scenarios"
            / "full-migration"
            / "full-migration-android-to-rn.yaml",
            source,
        )
        self.assertTrue(source.is_file())
        # Scenario IDs must stay unique across the whole catalog.
        all_ids = [entry["id"] for entry in self.catalog.list_all()]
        self.assertEqual(1, all_ids.count(SCENARIO_ID))

    def test_pipeline_forms_the_sdd_linear_dag(self):
        self.assertEqual(EXPECTED_NODES, list(self.nodes))
        self.assertEqual(
            [[], ["spec"], ["implement"], ["audit"], ["bugfix"]],
            [
                self.nodes[node_id].get("depends_on", [])
                for node_id in EXPECTED_NODES
            ],
        )
        self.assertEqual(
            {"agent", "command"},
            {node["type"] for node in self.nodes.values()},
        )
        self.assertEqual("command", self.nodes["report"]["type"])

    def test_agent_nodes_reference_the_rn_migration_skills(self):
        for node_id, expected_skill in EXPECTED_SKILLS.items():
            node = self.nodes[node_id]
            agent = node.get("agent", {})
            self.assertEqual(
                "${workflow.inputs.%s_skill}" % node_id,
                agent.get("skill"),
                node_id,
            )
        # Defaults must point at the android-to-rn skill package.
        inputs = self.scenario["pipeline"]["inputs"]
        for node_id, expected_skill in EXPECTED_SKILLS.items():
            declared = inputs[f"{node_id}_skill"]
            self.assertEqual("text", declared["type"])
            self.assertTrue(declared["required"])
            self.assertEqual(expected_skill, declared["default"])
            self.assertEqual(
                "skill-select", declared.get("ui", {}).get("component")
            )
        for node_id in EXPECTED_SKILLS:
            node = self.nodes[node_id]
            self.assertEqual(
                ["skill", "structured_events"],
                node["agent"].get("requires", []),
                node_id,
            )

    def test_audit_remediation_loops_back_to_implement(self):
        remediation = self.nodes["audit"].get("remediation")
        self.assertIsNotNone(remediation)
        self.assertEqual("implement", remediation["back_to"])
        self.assertEqual(3, remediation["max_rounds"])
        # back_to must be an ancestor of the controller node.
        self.assertIn("implement", self.nodes["audit"]["depends_on"])

        decision = remediation["decision"]
        self.assertEqual("result", decision["output"])
        self.assertEqual("/verdict", decision["json_pointer"])
        outcomes = decision["outcomes"]
        self.assertEqual(
            {"succeeded", "remediate", "blocked", "failed"}, set(outcomes)
        )
        values = [
            value
            for group in outcomes.values()
            for value in group
        ]
        self.assertEqual(len(values), len(set(values)))
        self.assertEqual(
            ["PASSED"], outcomes["succeeded"]
        )
        self.assertEqual(
            ["NEEDS_MIGRATION_FIX"], outcomes["remediate"]
        )

    def test_implement_declares_optional_remediation_feedback(self):
        feedback = self.nodes["implement"]["inputs"].get("remediation_feedback")
        self.assertIsNotNone(feedback)
        self.assertEqual("${remediation.feedback}", feedback["path"])
        self.assertEqual("json", feedback["type"])
        self.assertFalse(feedback["required"])

    def test_every_node_gates_a_truthful_json_result(self):
        for node_id, node in self.nodes.items():
            outputs = node.get("outputs", {})
            self.assertIn("result", outputs, node_id)
            quick_gates = node.get("gates", {}).get("quick", [])
            result_gate = next(
                (
                    gate
                    for gate in quick_gates
                    if gate["path"] == "${outputs.result}"
                ),
                None,
            )
            self.assertIsNotNone(result_gate, node_id)
            gate_types = {
                gate["type"]
                for gate in quick_gates
                if gate["path"] == "${outputs.result}"
            }
            self.assertEqual(
                {"file_exists", "json_valid"},
                gate_types & {"file_exists", "json_valid"},
                node_id,
            )

    def test_output_paths_stay_inside_the_task_directory(self):
        for node_id, node in self.nodes.items():
            for output in node.get("outputs", {}).values():
                path = output["path"]
                self.assertFalse(path.startswith("/"), node_id)
                self.assertNotIn("..", Path(path).parts, node_id)

    def test_compiler_accepts_the_full_workflow(self):
        workflow = {
            "inputs": self.scenario["pipeline"]["inputs"],
            "nodes": [
                self.nodes[node_id] for node_id in EXPECTED_NODES
            ],
        }
        errors = WorkflowCompiler(
            schema_path=BACKEND_ROOT / "config" / "workflow.schema.json"
        ).compile(workflow)
        self.assertEqual([], errors)


class _RecordingMigrationExecutor:
    """Record real workflow requests; supply outputs without invoking an agent."""

    def __init__(self, verdicts):
        self.verdicts = iter(verdicts)
        self.calls = []

    def supports_capability(self, _adapter, _capability):
        return False

    async def execute(self, *args, node_id, output_paths=None, **kwargs):
        if len(args) == 5:
            _, skill, prompt, _, output_paths = args
            self.calls.append((node_id, skill, prompt))
        else:
            self.calls.append((node_id, None, args[0]))
        payload = {"verdict": next(self.verdicts)} if node_id == "audit" else {}
        for name, raw_path in output_paths.items():
            path = Path(raw_path)
            if name == "result":
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(payload), encoding="utf-8")
            else:
                path.mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        return NodeRunResult(
            NodeRunStatus.SUCCEEDED, now, now, 0, dict(output_paths), None
        )


class AndroidToRnWorkflowExecutionTests(unittest.IsolatedAsyncioTestCase):
    async def run_workflow(self, mode, verdicts):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        scenario = ScenarioCatalog(BACKEND_ROOT / "config").get(SCENARIO_ID)
        workflow = {
            "inputs": scenario["pipeline"]["inputs"],
            "nodes": [_serialize_node(node) for node in scenario["pipeline"]["nodes"]],
        }
        source, target = root / "android", root / "rn"
        source.mkdir()
        target.mkdir()
        task_dir = root / "task"
        task_dir.mkdir()
        inputs = {
            key: value.get("default", "")
            for key, value in workflow["inputs"].items()
        }
        inputs.update({
            "android_project_path": str(source),
            "target_project_path": str(target),
            "agent_adapter": "recording",
            "validation_mode": mode,
            "python_executable": sys.executable,
            "platform_root": str(BACKEND_ROOT.parents[1]),
            "task_dir": str(task_dir),
        })
        executor = _RecordingMigrationExecutor(verdicts)
        engine = WorkflowEngine(WorkflowCompiler(), executor, executor)
        result = await engine.execute(
            workflow, task_id="rn-contract", task_dir=task_dir,
            workflow_inputs=inputs,
        )
        return result, executor.calls

    async def test_validation_mode_reaches_implementation_audit_and_bugfix(self):
        for mode in ("full", "code-only"):
            with self.subTest(mode=mode):
                result, calls = await self.run_workflow(mode, ["PASSED"])
                self.assertTrue(result.succeeded, result.errors)
                requests = {node_id: (skill, prompt) for node_id, skill, prompt in calls}
                for node_id in ("implement", "audit", "bugfix"):
                    skill, prompt = requests[node_id]
                    self.assertEqual(EXPECTED_SKILLS[node_id], skill)
                    self.assertIn(f"validation_mode: {mode}\n", prompt)
                    self.assertNotIn("${", prompt)
                audit_prompt = requests["audit"][1]
                self.assertIn("acceptance_scope", audit_prompt)
                self.assertIn("unverified_items", audit_prompt)
                self.assertIn("PASSED requires the prescribed behavior and device evidence", audit_prompt)
                self.assertIn("PASSED covers code-and-build only", audit_prompt)
                self.assertIn("source requirement table requires explicit user", audit_prompt)
                for _, _, prompt in calls:
                    self.assertNotIn("stash baseline", prompt)
                    self.assertNotIn("local code as the only source of truth", prompt)
                    self.assertNotIn("MIGRATION_LOG.md", prompt)

    async def test_missing_validation_evidence_blocks_without_repeating_implementation(self):
        result, calls = await self.run_workflow("full", ["BLOCKED"])
        self.assertEqual(WorkflowNodeStatus.BLOCKED, result.statuses["audit"])
        self.assertEqual(WorkflowNodeStatus.SKIPPED, result.statuses["bugfix"])
        self.assertEqual(WorkflowNodeStatus.SKIPPED, result.statuses["report"])
        self.assertEqual(["spec", "implement", "audit"], [call[0] for call in calls])

    async def test_code_gap_remediates_then_runs_downstream(self):
        result, calls = await self.run_workflow("code-only", ["NEEDS_MIGRATION_FIX", "PASSED"])
        self.assertTrue(result.succeeded, result.errors)
        self.assertEqual(
            ["spec", "implement", "audit", "implement", "audit", "bugfix", "report"],
            [call[0] for call in calls],
        )
        for node_id, _, prompt in calls:
            if node_id in {"implement", "audit"}:
                self.assertIn("validation_mode: code-only\n", prompt)

    async def test_failed_audit_does_not_start_bugfix(self):
        result, calls = await self.run_workflow("full", ["FAILED"])
        self.assertEqual(WorkflowNodeStatus.FAILED, result.statuses["audit"])
        self.assertEqual(WorkflowNodeStatus.SKIPPED, result.statuses["bugfix"])
        self.assertEqual(["spec", "implement", "audit"], [call[0] for call in calls])


if __name__ == "__main__":
    unittest.main()
