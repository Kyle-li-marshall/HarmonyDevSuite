from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = ROOT / "Platform/backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.scenario_catalog import ScenarioCatalog
from services.workflow_compiler import WorkflowCompiler


# Cangjie node order declared in full-migration-android-to-cangjie.yaml.
EXPECTED_NODE_IDS = [
    "ui-migrate",
    "spec-generate",
    "logic-dev",
    "logic-coding",
    "build",
    "review-loop",
    "test-loop",
]

# depends_on must stay as the path2 design: ui-migrate/spec-generate parallel
# (depends_on:[]), logic-dev depends_on:[] (cross-task ui-migrate dependency
# removed — backend rewrites it to [ui-migrate] in full-chain mode), and the
# in-task downstream chain (logic-coding→logic-dev→... ) preserved for topology.
EXPECTED_DEPENDENCIES = {
    "ui-migrate": [],
    "spec-generate": [],
    "logic-dev": [],
    "logic-coding": ["logic-dev"],
    "build": ["logic-coding"],
    "review-loop": ["build"],
    "test-loop": ["review-loop"],
}

EXPECTED_SKILL_DEFAULTS = {
    "ui-migrate_skill": "hmos-cj-batch-ui-align",
    "spec-generate_skill": "hmos-cj-spec-generate",
    "logic-dev_skill": "hmos-cj-convert-pipeline",
    "logic-coding_skill": "hmos-cj-convert-pipeline",
    "build_skill": "hmos-cj-fix-build-errors",
    "review-loop_skill": "hmos-cj-integration-test",
    "test-loop_skill": "hmos-cj-convert-pipeline",
}


def scenario_by_id(scenario_id: str) -> dict:
    scenario = ScenarioCatalog(BACKEND_ROOT / "config").get(scenario_id)
    if scenario is None:
        raise AssertionError(f"missing static scenario: {scenario_id}")
    return scenario


def _node(workflow: dict, node_id: str) -> dict:
    return next(node for node in workflow["nodes"] if node["id"] == node_id)


class CangjiePipelineContractTests(unittest.TestCase):
    def assert_complete_cangjie_pipeline(self, scenario: dict) -> None:
        workflow = scenario["pipeline"]
        inputs = workflow["inputs"]

        # pipeline.inputs must declare the spec + downstream contract inputs.
        self.assertTrue(inputs["requirement_description_file"]["required"])
        self.assertEqual("file", inputs["requirement_description_file"]["type"])
        self.assertIn("标题行+描述", inputs["requirement_description_file"]["ui"]["description"])
        self.assertIn("圆形播放封面", inputs["requirement_description_file"]["ui"]["example"])

        # selected_spec_file: required:false at the workflow layer. The spec is
        # only mandatory when logic-coding runs (or its downstream, which
        # dependency_closure pulls in); that conditionality is enforced by the
        # backend _validate_cangjie_spec_for_logic_coding gate + frontend
        # needCangjieSpec, not by a blanket workflow-layer required:true (which
        # would block ui-migrate+spec-generate-only submissions).
        self.assertFalse(inputs["selected_spec_file"]["required"])
        self.assertEqual("file", inputs["selected_spec_file"]["type"])

        # ui_migrate_result_path: type:text required:false default:'' (path2:
        # user fills in segmented mode; backend injects in full-chain mode).
        self.assertEqual("text", inputs["ui_migrate_result_path"]["type"])
        self.assertFalse(inputs["ui_migrate_result_path"]["required"])
        self.assertEqual("", inputs["ui_migrate_result_path"]["default"])

        self.assertEqual("2", inputs["max_review_rounds"]["default"])
        self.assertEqual("2", inputs["max_test_rounds"]["default"])
        self.assertEqual("false", inputs["skip_test"]["default"])

        nodes = workflow["nodes"]
        self.assertEqual(EXPECTED_NODE_IDS, [node["id"] for node in nodes])

        # Cangjie skills must keep the hmos-cj-* prefix (guard against drift
        # back to the ArkTS hmos-* skills).
        for skill_input, default in EXPECTED_SKILL_DEFAULTS.items():
            self.assertEqual(default, inputs[skill_input]["default"])

        # depends_on explicit table (see EXPECTED_DEPENDENCIES comment).
        for node in nodes:
            self.assertEqual(
                EXPECTED_DEPENDENCIES[node["id"]],
                node.get("depends_on", []),
            )
            self.assertIn(node["type"], {"agent", "command"})

        # No assemble-specs node — the user explicitly rejects spec-merge; spec
        # files are surfaced for manual single-select instead.
        self.assertNotIn("assemble-specs", [node["id"] for node in nodes])

        # spec-generate: directory output + underscore-field prompt + gates.
        spec_node = _node(workflow, "spec-generate")
        self.assertEqual("directory", spec_node["outputs"]["specs"]["type"])
        self.assertTrue(spec_node["outputs"]["specs"]["required"])
        self.assertEqual(
            "${workflow.inputs.requirement_description_file}",
            spec_node["inputs"]["requirement_description"]["path"],
        )
        for key in (
            "requirement_description_file:",
            "android_project_dir:",
            "spec_output_dir:",
        ):
            self.assertIn(key, spec_node["prompt"])
        gate_types = [gate["type"] for gate in spec_node["gates"]["quick"]]
        self.assertIn("directory_exists", gate_types)
        self.assertIn("glob", gate_types)

        # logic-dev: cross-task ui-migrate input is a plain workflow.input (no
        # ${nodes.ui-migrate} reference — that would trip _validate_references
        # non-upstream since depends_on:[] removes ui-migrate from ancestors).
        logic_dev = _node(workflow, "logic-dev")
        self.assertEqual(
            "${workflow.inputs.ui_migrate_result_path}",
            logic_dev["inputs"]["ui_migrate_result"]["path"],
        )
        self.assertNotIn(
            "${nodes.ui-migrate",
            logic_dev["inputs"]["ui_migrate_result"]["path"],
        )

        # logic-coding: in-task logic-dev reference is preserved (logic-dev is an
        # ancestor, so ${nodes.logic-dev} compiles); spec via workflow.input;
        # assets directory output + ARG3 spec_file_path prompt.
        logic_coding = _node(workflow, "logic-coding")
        self.assertEqual(
            "${nodes.logic-dev.outputs.result}",
            logic_coding["inputs"]["logic_dev_result"]["path"],
        )
        self.assertEqual("directory", logic_coding["outputs"]["assets"]["type"])
        self.assertTrue(logic_coding["outputs"]["assets"]["required"])
        self.assertIn(
            "spec_file_path: ${workflow.inputs.selected_spec_file}",
            logic_coding["prompt"],
        )
        for arg_marker in (
            "1 android_project_dir:",
            "3 spec_file_path:",
            "4 assets_output_path:",
            "7 max_rounds_review:",
            "8 max_rounds_test:",
            "9 skip_test:",
        ):
            self.assertIn(arg_marker, logic_coding["prompt"])

        # Backend gate guard: _validate_cangjie_spec_for_logic_coding must exist
        # on PipelineService (selected_spec_file is required:false at the
        # workflow layer; the backend gate is the authoritative enforcement
        # when logic-coding is in the run set). Guards against accidental
        # deletion/rename.
        from services.pipeline_service import PipelineService
        self.assertTrue(hasattr(PipelineService, "_validate_cangjie_spec_for_logic_coding"))
        self.assertTrue(callable(getattr(PipelineService, "_validate_cangjie_spec_for_logic_coding")))

        # codegraph MCP root-cause fix guard (issue #13): the global opencode
        # config enables codegraph for every node; parallel non-consumer nodes
        # then deadlock on the SQLite db. The fix injects a project-level
        # enabled:false override into non-consumer nodes' agent.mcp. Guard the
        # method + the skill allowlist exist so accidental deletion/rename is
        # caught.
        self.assertTrue(hasattr(PipelineService, "_disable_cangjie_codegraph_for_non_consumer_nodes"))
        self.assertTrue(callable(getattr(PipelineService, "_disable_cangjie_codegraph_for_non_consumer_nodes")))
        from services.agent_adapters import CANGJIE_CODEGRAPH_SKILLS
        self.assertIn("hmos-cj-spec-generate", CANGJIE_CODEGRAPH_SKILLS)
        self.assertIn("hmos-cj-convert-pipeline", CANGJIE_CODEGRAPH_SKILLS)
        # Non-consumer skills (the ones that get codegraph disabled) must NOT
        # be in the allowlist.
        for non_consumer in ("hmos-cj-batch-ui-align", "hmos-cj-fix-build-errors", "hmos-cj-integration-test"):
            self.assertNotIn(non_consumer, CANGJIE_CODEGRAPH_SKILLS)

    def test_full_migration_exposes_complete_cangjie_flow(self):
        self.assert_complete_cangjie_pipeline(
            scenario_by_id("full-migration-android-to-cangjie")
        )

    def test_compiles_in_full_chain_and_segmented_modes(self):
        compiler = WorkflowCompiler()
        workflow = scenario_by_id("full-migration-android-to-cangjie")["pipeline"]
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary_root = Path(temporary_directory)
            android_project = temporary_root / "android"
            target_project = temporary_root / "harmony"
            task_directory = temporary_root / "task"
            requirements = temporary_root / "REQ.txt"
            spec_file = temporary_root / "feat-SPEC.md"
            for directory in (android_project, target_project, task_directory):
                directory.mkdir()
            requirements.write_text("REQ-001: migrate the settings page\n")
            spec_file.write_text("# spec\n")

            common_inputs = {
                "android_project_path": str(android_project),
                "target_project_path": str(target_project),
                "requirement_description_file": str(requirements),
                "selected_spec_file": str(spec_file),
                "ui_migrate_result_path": "",
                "max_review_rounds": "2",
                "max_test_rounds": "2",
                "skip_test": "false",
                "python_executable": sys.executable,
                "platform_root": str(ROOT),
                "task_dir": str(task_directory),
                "agent_adapter": "opencode",
                "ui-migrate_skill": "hmos-cj-batch-ui-align",
                "spec-generate_skill": "hmos-cj-spec-generate",
                "logic-dev_skill": "hmos-cj-convert-pipeline",
                "logic-coding_skill": "hmos-cj-convert-pipeline",
                "build_skill": "hmos-cj-fix-build-errors",
                "review-loop_skill": "hmos-cj-integration-test",
                "test-loop_skill": "hmos-cj-convert-pipeline",
            }

            # Full-chain mode: select ui-migrate + downstream (logic-dev keeps
            # depends_on:[] in the YAML; backend rewrites it at runtime).
            full_chain = compiler.compile(
                workflow,
                selected_node_ids=[
                    "ui-migrate",
                    "spec-generate",
                    "logic-dev",
                    "logic-coding",
                ],
                workflow_inputs=common_inputs,
            )
            self.assertEqual([], full_chain)

            # Segmented mode: select only the downstream chain, hand-fill
            # ui_migrate_result_path from a prior run.
            segmented = compiler.compile(
                workflow,
                selected_node_ids=["logic-dev", "logic-coding"],
                workflow_inputs={
                    **common_inputs,
                    "ui_migrate_result_path": str(requirements),
                },
            )
            self.assertEqual([], segmented)


if __name__ == "__main__":
    unittest.main()
