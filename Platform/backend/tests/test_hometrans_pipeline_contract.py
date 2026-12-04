from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = ROOT / "Platform/backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.scenario_catalog import ScenarioCatalog
from services.agent_adapters import AgentAdapterRegistry
from services.skill_manager import SkillManager
from services.workflow_compiler import WorkflowCompiler


# manual REQ: linear chain, spec-generate reads the workflow input (incremental-android-to-arkts)
MANUAL_NODE_IDS = [
    "ui-migrate",
    "ui-align",
    "spec-generate",
    "assemble-specs",
    "testcase-generate",
    "migrate",
    "report",
]
MANUAL_SKILL_REFS = [
    "${workflow.inputs.ui-migrate_skill}",
    "${workflow.inputs.ui-align_skill}",
    "${workflow.inputs.spec-generate_skill}",
    None,
    "${workflow.inputs.testcase-generate_skill}",
    "${workflow.inputs.migrate_skill}",
    None,
]
MANUAL_SKILL_DEFAULTS = {
    "ui-migrate_skill": "hmos-batch-ui-align",
    "ui-align_skill": "hmos-incremental-ui-align",
    "spec-generate_skill": "hmos-spec-generate",
    "testcase-generate_skill": "hmos-test-case-generation",
    "migrate_skill": "hmos-convert-pipeline",
}

# code-driven REQ: a req-generate node runs in parallel with ui-migrate (full-migration-android-to-arkts)
CODE_DRIVEN_NODE_IDS = [
    "ui-migrate",
    "ui-align",
    "req-generate",
    "spec-generate",
    "assemble-specs",
    "testcase-generate",
    "migrate",
    "report",
]
CODE_DRIVEN_SKILL_REFS = [
    "${workflow.inputs.ui-migrate_skill}",
    "${workflow.inputs.ui-align_skill}",
    "${workflow.inputs.req-generate_skill}",
    "${workflow.inputs.spec-generate_skill}",
    None,
    "${workflow.inputs.testcase-generate_skill}",
    "${workflow.inputs.migrate_skill}",
    None,
]
CODE_DRIVEN_SKILL_DEFAULTS = {
    "ui-migrate_skill": "hmos-batch-ui-align",
    "ui-align_skill": "hmos-incremental-ui-align",
    "req-generate_skill": "hmos-req-generate",
    "spec-generate_skill": "hmos-spec-generate",
    "testcase-generate_skill": "hmos-test-case-generation",
    "migrate_skill": "hmos-convert-pipeline",
}
CODE_DRIVEN_DEPENDENCIES = {
    "ui-migrate": [],
    "ui-align": ["ui-migrate"],
    "req-generate": [],
    "spec-generate": ["req-generate", "ui-align"],
    "assemble-specs": ["spec-generate"],
    "testcase-generate": ["assemble-specs"],
    "migrate": ["testcase-generate"],
    "report": ["migrate"],
}


def scenario_by_id(scenario_id: str) -> dict:
    scenario = ScenarioCatalog(BACKEND_ROOT / "config").get(scenario_id)
    if scenario is None:
        raise AssertionError(f"missing static scenario: {scenario_id}")
    return scenario


class HomeTransPipelineContractTests(unittest.TestCase):
    def test_dsh_is_not_offered_for_scenarios_requiring_unsupported_capabilities(self):
        scenarios = ScenarioCatalog(BACKEND_ROOT / "config").list_all()
        offered = [s for s in scenarios if "dsh" in s.get("supported_agents", [])]
        self.assertTrue(offered)
        for scenario in offered:
            for node in scenario.get("pipeline", {}).get("nodes", []):
                agent = node.get("agent") or {}
                self.assertFalse(
                    {"mcp", "companion_agents"} & set(agent.get("requires") or ()),
                    scenario["id"],
                )
                self.assertFalse(agent.get("mcp"), scenario["id"])
        self.assertNotIn(
            "dsh", scenario_by_id("full-migration-android-to-arkts")["supported_agents"]
        )
        self.assertNotIn(
            "dsh", scenario_by_id("dfx-hyperstartup-adaptation")["supported_agents"]
        )

    def _assert_common_contract(self, scenario: dict) -> None:
        self.assertEqual(
            ["opencode", "copilot", "deveco-coder"],
            scenario["supported_agents"],
        )
        workflow = scenario["pipeline"]
        inputs = workflow["inputs"]
        requirement_ui = inputs["requirement_description_file"]["ui"]
        self.assertIn("标题行+描述", requirement_ui["description"])
        self.assertEqual(
            "查看 HomeTrans REQ.txt 示例",
            requirement_ui["example_label"],
        )
        self.assertIn("圆形播放封面", requirement_ui["example"])
        self.assertIn("\n\n设置-歌词", requirement_ui["example"])
        self.assertEqual("full", inputs["validation_mode"]["default"])
        self.assertEqual(
            ["full", "codegen-only"],
            [option["value"] for option in inputs["validation_mode"]["ui"]["options"]],
        )
        self.assertEqual(
            {
                "capability": "ui-multimodal-model",
                "when": "full",
            },
            inputs["validation_mode"]["ui"]["runtime_requirement"],
        )
        self.assertEqual("2", inputs["max_review_rounds"]["default"])
        self.assertEqual("2", inputs["max_test_rounds"]["default"])

        nodes = workflow["nodes"]
        for node in nodes:
            self.assertIn(node["type"], {"agent", "command"})
        self.assertIn(
            "validation_mode=codegen-only",
            next(node for node in nodes if node["id"] == "ui-align")["prompt"],
        )
        spec_node = next(node for node in nodes if node["id"] == "spec-generate")
        self.assertEqual("directory", spec_node["outputs"]["specs"]["type"])
        self.assertTrue(spec_node["outputs"]["specs"]["required"])

        testcase_node = next(
            node for node in nodes if node["id"] == "testcase-generate"
        )
        self.assertIn(
            "companion_agents",
            testcase_node["agent"]["requires"],
        )
        self.assertEqual(
            "${nodes.assemble-specs.outputs.spec_bundle}",
            testcase_node["inputs"]["spec_bundle"]["path"],
        )

        migrate_node = next(node for node in nodes if node["id"] == "migrate")
        self.assertIn("companion_agents", migrate_node["agent"]["requires"])
        self.assertEqual(
            "${nodes.assemble-specs.outputs.spec_bundle}",
            migrate_node["inputs"]["spec_bundle"]["path"],
        )
        self.assertEqual(
            "${nodes.testcase-generate.outputs.test_case}",
            migrate_node["inputs"]["test_case"]["path"],
        )
        self.assertIn(
            "skip_test=false",
            migrate_node["prompt"],
        )
        self.assertIn(
            "skip_test=true",
            migrate_node["prompt"],
        )
        self.assertTrue(migrate_node["outputs"]["pipeline_manifest"]["required"])
        self.assertTrue(migrate_node["outputs"]["assets"]["required"])

    def test_full_migration_exposes_code_driven_req_flow(self) -> None:
        scenario = scenario_by_id("full-migration-android-to-arkts")
        self._assert_common_contract(scenario)
        workflow = scenario["pipeline"]
        inputs = workflow["inputs"]
        nodes = workflow["nodes"]
        # code-driven REQ: the workflow input is optional; req-generate produces REQ.txt
        self.assertFalse(inputs["requirement_description_file"]["required"])
        self.assertEqual(CODE_DRIVEN_NODE_IDS, [node["id"] for node in nodes])
        self.assertEqual(
            CODE_DRIVEN_SKILL_REFS,
            [node.get("agent", {}).get("skill") for node in nodes],
        )
        for input_name, expected_default in CODE_DRIVEN_SKILL_DEFAULTS.items():
            self.assertEqual(expected_default, inputs[input_name]["default"])
        for node in nodes:
            self.assertEqual(
                CODE_DRIVEN_DEPENDENCIES[node["id"]],
                node.get("depends_on", []),
            )
        req_node = next(node for node in nodes if node["id"] == "req-generate")
        self.assertEqual("agent", req_node["type"])
        self.assertEqual("directory", req_node["outputs"]["req"]["type"])
        self.assertTrue(req_node["outputs"]["req"]["required"])
        self.assertTrue(req_node["outputs"]["result"]["required"])
        self.assertIn("${outputs.req}/REQ.txt", req_node["prompt"])
        # manual override: req-generate consumes the optional workflow input
        # and the prompt routes between copy-through and full generation
        self.assertEqual(
            {"android_project", "manual_requirement"},
            set(req_node["inputs"]),
        )
        self.assertFalse(req_node["inputs"]["manual_requirement"]["required"])
        self.assertEqual(
            "${workflow.inputs.requirement_description_file}",
            req_node["inputs"]["manual_requirement"]["path"],
        )
        self.assertIn("manual-req-file", req_node["prompt"])
        self.assertIn("${inputs.manual_requirement}", req_node["prompt"])
        spec_node = next(node for node in nodes if node["id"] == "spec-generate")
        self.assertEqual(
            "${nodes.req-generate.outputs.req}/REQ.txt",
            spec_node["inputs"]["requirement_description"]["path"],
        )

    def test_incremental_migration_exposes_manual_req_flow(self) -> None:
        scenario = scenario_by_id("incremental-android-to-arkts")
        self._assert_common_contract(scenario)
        workflow = scenario["pipeline"]
        inputs = workflow["inputs"]
        nodes = workflow["nodes"]
        # manual REQ: the workflow input is required and spec-generate reads it
        self.assertTrue(inputs["requirement_description_file"]["required"])
        self.assertEqual(MANUAL_NODE_IDS, [node["id"] for node in nodes])
        self.assertEqual(
            MANUAL_SKILL_REFS,
            [node.get("agent", {}).get("skill") for node in nodes],
        )
        for input_name, expected_default in MANUAL_SKILL_DEFAULTS.items():
            self.assertEqual(expected_default, inputs[input_name]["default"])
        for index, node in enumerate(nodes):
            expected_dependencies = [] if index == 0 else [nodes[index - 1]["id"]]
            self.assertEqual(expected_dependencies, node.get("depends_on", []))
        spec_node = next(node for node in nodes if node["id"] == "spec-generate")
        self.assertEqual(
            "${workflow.inputs.requirement_description_file}",
            spec_node["inputs"]["requirement_description"]["path"],
        )

    def test_supported_adapters_compile_and_jiuwen_is_rejected(self) -> None:
        registry = AgentAdapterRegistry.with_defaults(
            executable_resolver=lambda name: f"/bin/{name}"
        )
        compiler = WorkflowCompiler(
            adapter_registry=registry,
            skill_manager=SkillManager(ROOT / "Skills"),
            schema_path=BACKEND_ROOT / "config/workflow.schema.json",
        )
        workflow = scenario_by_id("full-migration-android-to-arkts")["pipeline"]
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary_root = Path(temporary_directory)
            android_project = temporary_root / "android"
            target_project = temporary_root / "harmony"
            task_directory = temporary_root / "task"
            requirements = temporary_root / "REQ.txt"
            for directory in (android_project, target_project, task_directory):
                directory.mkdir()
            requirements.write_text("REQ-001: migrate the settings page\n")

            common_inputs = {
                "android_project_path": str(android_project),
                "target_project_path": str(target_project),
                "requirement_description_file": str(requirements),
                "validation_mode": "full",
                "max_review_rounds": "2",
                "max_test_rounds": "2",
                "python_executable": "/usr/bin/python3",
                "platform_root": str(ROOT),
                "task_dir": str(task_directory),
                "ui-migrate_skill": "hmos-batch-ui-align",
                "ui-align_skill": "hmos-incremental-ui-align",
                "req-generate_skill": "hmos-req-generate",
                "spec-generate_skill": "hmos-spec-generate",
                "testcase-generate_skill": "hmos-test-case-generation",
                "migrate_skill": "hmos-convert-pipeline",
            }
            for adapter in ("opencode", "copilot", "deveco-coder"):
                self.assertEqual(
                    [],
                    compiler.compile(
                        workflow,
                        workflow_inputs={
                            **common_inputs,
                            "agent_adapter": adapter,
                        },
                    ),
                )
            errors = compiler.compile(
                workflow,
                workflow_inputs={
                    **common_inputs,
                    "agent_adapter": "jiuwenswarm",
                },
            )
            self.assertTrue(any("companion_agents" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
