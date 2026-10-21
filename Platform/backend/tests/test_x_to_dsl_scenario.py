from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest


BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import PipelineNode
from services.execution_types import NodeRunResult, NodeRunStatus
from services.scenario_catalog import ScenarioCatalog
from services.skill_manager import SkillManager
from services.workflow_compiler import WorkflowCompiler
from services.workflow_engine import WorkflowEngine


SCENARIO_ID = "full-migration-x-to-dsl"
EXPECTED_NODES = ["migrate", "report"]
EXPECTED_SKILL = "source-sdd-orchestrator"
INSTALLED_SKILLS_ROOT = REPO_ROOT / ".skills"
SKILLS_GROUP_DIR = INSTALLED_SKILLS_ROOT / "Skills"
CORE_SKILLS = (
    "source-sdd-orchestrator",
    "source-sdd-analyzer",
    "sdd-implementer",
    "sdd-validator",
    "code-knowledge-query",
    "knowledge-source-onboarder",
)
REPO_LEVEL_SCRIPTS = (
    "validate_artifacts.mjs",
    "migration_plan.py",
    "freeze_resources.py",
    "state_coverage.mjs",
    "replay_bundle.py",
    "knowledge_workspace.py",
    "delivery_identity.mjs",
)
USER_INPUTS = (
    "source_project_path",
    "target_project_path",
    "target_profile_file",
    "migration_scope",
    "knowledge_sources",
    "max_remediation_rounds",
)
INJECTED_INPUTS = (
    "agent_adapter",
    "custom_prompt",
    "python_executable",
    "platform_root",
    "task_dir",
)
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


class XToDslScenarioContractTests(unittest.TestCase):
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
            / "full-migration-x-to-dsl.yaml",
            source,
        )
        self.assertTrue(source.is_file())
        # Scenario IDs must stay unique across the whole catalog.
        all_ids = [entry["id"] for entry in self.catalog.list_all()]
        self.assertEqual(1, all_ids.count(SCENARIO_ID))

    def test_pipeline_is_an_orchestrator_node_plus_deterministic_report(self):
        self.assertEqual(EXPECTED_NODES, list(self.nodes))
        self.assertEqual(
            {"agent", "command"},
            {node["type"] for node in self.nodes.values()},
        )
        self.assertEqual("agent", self.nodes["migrate"]["type"])
        self.assertEqual([], self.nodes["migrate"]["depends_on"])
        self.assertEqual("command", self.nodes["report"]["type"])
        self.assertEqual(["migrate"], self.nodes["report"]["depends_on"])

    def test_orchestrator_agent_node_references_the_skill_input(self):
        agent = self.nodes["migrate"]["agent"]
        self.assertEqual(
            "${workflow.inputs.orchestrator_skill}", agent.get("skill")
        )
        self.assertEqual(
            "${workflow.inputs.agent_adapter}", agent.get("adapter")
        )
        self.assertEqual(
            ["skill", "structured_events"], agent.get("requires", [])
        )
        declared = self.scenario["pipeline"]["inputs"]["orchestrator_skill"]
        self.assertEqual("text", declared["type"])
        self.assertTrue(declared["required"])
        self.assertEqual(EXPECTED_SKILL, declared["default"])
        self.assertEqual(
            "skill-select", declared.get("ui", {}).get("component")
        )

    def test_target_profile_is_a_required_file_input(self):
        declared = self.scenario["pipeline"]["inputs"]["target_profile_file"]
        self.assertEqual("file", declared["type"])
        self.assertTrue(declared["required"])
        ui = declared.get("ui", {})
        self.assertIn("language", ui.get("example", ""))
        node_input = self.nodes["migrate"]["inputs"]["target_profile"]
        self.assertEqual(
            "${workflow.inputs.target_profile_file}", node_input["path"]
        )
        self.assertEqual("file", node_input["type"])
        self.assertTrue(node_input["required"])

    def test_user_inputs_carry_ui_and_injected_inputs_do_not(self):
        inputs = self.scenario["pipeline"]["inputs"]
        for name in USER_INPUTS:
            self.assertIn(name, inputs)
            self.assertIn("label", inputs[name].get("ui", {}), name)
        for name in INJECTED_INPUTS:
            self.assertIn(name, inputs)
            self.assertNotIn("ui", inputs[name], name)

    def test_every_node_gates_a_truthful_json_result(self):
        for node_id, node in self.nodes.items():
            outputs = node.get("outputs", {})
            self.assertIn("result", outputs, node_id)
            quick_gates = node.get("gates", {}).get("quick", [])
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

    def test_work_dir_output_is_gated_as_directory(self):
        outputs = self.nodes["migrate"]["outputs"]
        self.assertEqual("directory", outputs["work"]["type"])
        self.assertTrue(outputs["work"]["required"])
        quick_gates = self.nodes["migrate"]["gates"]["quick"]
        self.assertIn(
            {"type": "directory_exists", "path": "${outputs.work}"},
            quick_gates,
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


class XToDslSkillPackageContractTests(unittest.TestCase):
    """The source-sdd skills ship a repo-level layout the SKILL.md relies on."""

    def test_six_core_skills_are_installed_under_the_skills_group(self):
        for name in CORE_SKILLS:
            skill_md = SKILLS_GROUP_DIR / name / "SKILL.md"
            self.assertTrue(skill_md.is_file(), skill_md)

    def test_repo_level_gate_scripts_are_installed(self):
        for script in REPO_LEVEL_SCRIPTS:
            path = INSTALLED_SKILLS_ROOT / "scripts" / script
            self.assertTrue(path.is_file(), path)

    def test_shared_contracts_examples_and_knowledge_assets_are_installed(self):
        contracts = INSTALLED_SKILLS_ROOT / "shared" / "contracts"
        for schema in (
            "target-profile.schema.json",
            "manifest.schema.json",
            "knowledge-query.schema.json",
        ):
            self.assertTrue(
                (contracts / schema).is_file(), contracts / schema
            )
        example = INSTALLED_SKILLS_ROOT / "examples" / "target-profile.web.json"
        payload = json.loads(example.read_text(encoding="utf-8"))
        for key in ("language", "platform"):
            self.assertIn(key, payload)
        self.assertTrue(
            (INSTALLED_SKILLS_ROOT / "knowledge" / "knowledge-sources.yaml")
            .is_file()
        )

    def test_skill_manager_resolves_all_core_skills_without_duplicates(self):
        manager = SkillManager(INSTALLED_SKILLS_ROOT)
        manager.load()
        for name in CORE_SKILLS:
            self.assertTrue(manager.is_available(name), name)
        loaded = {skill.name for skill in manager.loaded_skills()}
        self.assertEqual(set(CORE_SKILLS), loaded & set(CORE_SKILLS))

    def test_orchestrator_package_root_references_resolve(self):
        skill_md = SKILLS_GROUP_DIR / EXPECTED_SKILL / "SKILL.md"
        content = skill_md.read_text(encoding="utf-8")
        # `<skill-dir>/../..` resolves to the installed package root.
        repo_refs = set(re.findall(r"<skill-dir>/\.\./\.\./([A-Za-z0-9_./-]+)", content))
        repo_refs.update(
            re.findall(
                r"<repo>/((?:scripts|shared|examples|knowledge|Skills)/[A-Za-z0-9_./-]+)",
                content,
            )
        )
        self.assertTrue(repo_refs)
        for ref in repo_refs:
            target = INSTALLED_SKILLS_ROOT / ref.rstrip("/")
            self.assertTrue(target.exists(), target)

    def test_orchestrator_relative_docs_links_resolve(self):
        skill_dir = SKILLS_GROUP_DIR / EXPECTED_SKILL
        content = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        links = re.findall(r"\]\((?!https?://)([^)#\s]+)\)", content)
        self.assertTrue(links)
        for link in links:
            target = (skill_dir / link).resolve()
            self.assertTrue(target.exists(), target)


class _RecordingMigrationExecutor:
    """Record real workflow requests; supply outputs without invoking an agent."""

    def __init__(self):
        self.calls = []

    def supports_capability(self, _adapter, _capability):
        return False

    async def execute(self, *args, node_id, output_paths=None, **kwargs):
        if len(args) == 5:
            _, skill, prompt, _, output_paths = args
            self.calls.append((node_id, skill, prompt))
        else:
            self.calls.append((node_id, None, args[0]))
        for name, raw_path in output_paths.items():
            path = Path(raw_path)
            if name == "result":
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({}), encoding="utf-8")
            else:
                path.mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        return NodeRunResult(
            NodeRunStatus.SUCCEEDED, now, now, 0, dict(output_paths), None
        )


class XToDslWorkflowExecutionTests(unittest.IsolatedAsyncioTestCase):
    async def run_workflow(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        scenario = ScenarioCatalog(BACKEND_ROOT / "config").get(SCENARIO_ID)
        workflow = {
            "inputs": scenario["pipeline"]["inputs"],
            "nodes": [_serialize_node(node) for node in scenario["pipeline"]["nodes"]],
        }
        source, target = root / "source", root / "target"
        source.mkdir()
        target.mkdir()
        profile = root / "target-profile.json"
        profile.write_text(
            json.dumps({"language": "javascript", "platform": "web"}),
            encoding="utf-8",
        )
        task_dir = root / "task"
        task_dir.mkdir()
        inputs = {
            key: value.get("default", "")
            for key, value in workflow["inputs"].items()
        }
        inputs.update({
            "source_project_path": str(source),
            "target_project_path": str(target),
            "target_profile_file": str(profile),
            "agent_adapter": "recording",
            "python_executable": sys.executable,
            "platform_root": str(BACKEND_ROOT.parents[1]),
            "task_dir": str(task_dir),
        })
        executor = _RecordingMigrationExecutor()
        engine = WorkflowEngine(WorkflowCompiler(), executor, executor)
        result = await engine.execute(
            workflow, task_id="x-to-dsl-contract", task_dir=task_dir,
            workflow_inputs=inputs,
        )
        return result, executor.calls, root, task_dir

    async def test_orchestrator_prompt_receives_resolved_paths(self):
        result, calls, root, task_dir = await self.run_workflow()
        self.assertTrue(result.succeeded, result.errors)
        self.assertEqual(
            ["migrate", "report"], [call[0] for call in calls]
        )
        skill, prompt = calls[0][1], calls[0][2]
        self.assertEqual(EXPECTED_SKILL, skill)
        self.assertNotIn("${", prompt)
        self.assertIn(f"source-project-path: {root / 'source'}\n", prompt)
        self.assertIn(f"target-project-path: {root / 'target'}\n", prompt)
        self.assertIn(f"target-profile: {root / 'target-profile.json'}\n", prompt)
        self.assertIn("max-remediation-rounds: 2\n", prompt)
        work_dir = (task_dir / "nodes" / "migrate" / "outputs" / "work").resolve()
        self.assertIn(f"work-dir: {work_dir}\n", prompt)

    async def test_report_node_consumes_the_migrate_result(self):
        result, calls, _root, task_dir = await self.run_workflow()
        self.assertTrue(result.succeeded, result.errors)
        report = calls[1]
        self.assertEqual("report", report[0])
        self.assertIn(
            "write_workflow_report.py",
            report[2],
        )
        self.assertTrue(
            (task_dir / "nodes" / "report" / "outputs" / "result.json").is_file()
        )


if __name__ == "__main__":
    unittest.main()
