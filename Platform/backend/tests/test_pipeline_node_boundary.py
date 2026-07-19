from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import NodeStatus, Pipeline, PipelineNode, TaskExecution, TaskStatus
from services.pipeline_service import PipelineService
from services.agent_runner import AgentRunner


def valid_migration_contract():
    return {
        "schemaVersion": "2.0",
        "scope": {},
        "sourceEvidence": [{"id": "src.entry", "path": "Entry.kt", "kind": "kotlin"}],
        "targetCapabilities": {
            "modules": ["composeApp"],
            "sourceSets": ["commonMain"],
            "requiredTargets": ["android"],
            "buildCommands": {"android": "./gradlew compileKotlinAndroid"},
            "resourceSystem": "compose-resources",
            "navigationSystem": "target-navigation",
        },
        "uiContract": {"criticalLayoutContracts": []},
        "behaviorContracts": [],
        "dependencyDecisions": [],
        "platformContracts": [],
        "platformCapabilityDecisions": [],
        "slices": [{
            "id": "slice.entry", "dependsOn": [],
            "acceptanceIds": ["ac.entry"], "gates": ["android-compile"],
        }],
        "acceptanceItems": [{
            "id": "ac.entry", "kind": "behavior",
            "sourceEvidenceIds": ["src.entry"], "validation": ["android-compile"],
        }],
    }


class PromptRunner:
    def build_e2e_prompt(self, nodes, android_path, target_path, output_path):
        return f"generated single node: {nodes[0].id}"

    def _feature_selection_block(self, prompt):
        return "FEATURE TREE SELECTION\nselectedPaths: [首页]" if "FEATURE TREE SELECTION" in prompt else ""


class MutatingRunner(PromptRunner):
    def __init__(self, target_root: Path, mutate_source=False, command_line=""):
        self.target_root = target_root
        self.mutate_source = mutate_source
        self.command_line = command_line
        self.custom_prompt = None

    async def run_e2e(self, nodes, android_path, target_path, output_path, custom_prompt=None):
        self.custom_prompt = custom_prompt
        yield "__SKILL__:android-project-analyst-team"
        if self.mutate_source:
            path = self.target_root / "composeApp/src/commonMain/kotlin/App.kt"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("changed", encoding="utf-8")
        if self.command_line:
            yield self.command_line
        yield "analysis completed"


class ArtifactRepairRunner(PromptRunner):
    def __init__(self, output_root: Path):
        self.output_root = output_root
        self.calls = 0
        self.prompts = []

    async def run_e2e(self, nodes, android_path, target_path, output_path, custom_prompt=None):
        self.calls += 1
        self.prompts.append(custom_prompt or "")
        yield "__SKILL__:android-project-analyst-team"
        if self.calls == 2:
            root = self.output_root / ".a2c/kmp-migration"
            files = ["migration_contract.json"]
            for rel in files:
                path = root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                if rel == "migration_contract.json":
                    path.write_text(json.dumps(valid_migration_contract()), encoding="utf-8")
                else:
                    path.write_text("{}" if path.suffix == ".json" else "complete", encoding="utf-8")
        yield "analysis artifacts done"


class PipelineNodeBoundaryTests(unittest.TestCase):
    def setUp(self):
        self._test_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._test_loop)

    def tearDown(self):
        if not self._test_loop.is_closed():
            self._test_loop.close()

    def test_diff_prompt_is_single_node_scoped_and_keeps_selection(self):
        service = PipelineService(Path(tempfile.gettempdir()) / "boundary-data")
        node = PipelineNode(id="diff-analyze", name="差异分析", skill="android-project-analyst-team")
        full_prompt = "PHASE 2 IMPLEMENT EVERYTHING\nFEATURE TREE SELECTION"

        prompt = service._build_node_scoped_prompt(
            PromptRunner(), node, "/android", "/target", "/output", full_prompt
        )

        self.assertIn("CURRENT NODE EXECUTION BOUNDARY", prompt)
        self.assertIn("diff-analyze", prompt)
        self.assertIn("FEATURE TREE SELECTION", prompt)
        self.assertIn("不得修改目标工程源码", prompt)
        self.assertNotIn("PHASE 2 IMPLEMENT EVERYTHING", prompt)

    def test_real_diff_prompt_omits_implementation_and_hap_sections(self):
        node = PipelineNode(id="diff-analyze", name="差异分析", skill="android-project-analyst-team")
        prompt = PipelineService._build_node_scoped_prompt(
            AgentRunner(), node, "/android", "/target", "/output", ""
        )
        self.assertNotIn("KMP INCREMENTAL IMPLEMENTATION ORDER", prompt)
        self.assertNotIn("HARMONYOS HAP PACKAGING GATE", prompt)
        self.assertNotIn("KMP FOUNDATION LIBRARY DEPENDENCY CONTRACT", prompt)

    def test_full_migration_prompt_does_not_require_incremental_scope_binding(self):
        node = PipelineNode(
            id="migrate",
            name="全量迁移",
            skill="android-to-kmp-migrator-team",
        )

        prompt = PipelineService._build_node_scoped_prompt(
            AgentRunner(),
            node,
            "/android",
            "/target",
            "/output",
            "",
            "full-migration-android-to-kmp",
        )

        self.assertIn("FULL KMP MIGRATION EXECUTION PROFILE", prompt)
        self.assertIn("full-project migration", prompt)
        self.assertNotIn("STRICT SCOPED INCREMENTAL EXECUTION", prompt)
        self.assertNotIn("KMP INCREMENTAL IMPLEMENTATION ORDER", prompt)
        self.assertNotIn(
            "  - /output/.a2c/kmp-migration/nodes/preflight/scope_binding.json",
            prompt,
        )

    def test_product_kmp_prompts_require_harmony_production_capability_routes(self):
        scenarios_and_nodes = (
            (
                "full-migration-android-to-kmp",
                PipelineNode(id="migrate", name="全量迁移", skill="android-to-kmp-migrator-team"),
            ),
            (
                "incremental-android-to-kmp",
                PipelineNode(
                    id="incremental-migrate",
                    name="增量迁移",
                    skill="android-to-kmp-migrator-team",
                ),
            ),
        )

        for scenario_id, node in scenarios_and_nodes:
            with self.subTest(scenario_id=scenario_id):
                prompt = PipelineService._build_node_scoped_prompt(
                    PromptRunner(),
                    node,
                    "/android",
                    "/target",
                    "/output",
                    "",
                    scenario_id,
                )
                self.assertIn("HARMONYOS PRODUCTION CAPABILITY ROUTING", prompt)
                self.assertIn("OHOS C API", prompt)
                self.assertIn("ArkTS Bridge", prompt)
                self.assertIn("platformImplementations", prompt)

    def test_incremental_prompt_requires_reuse_of_existing_kmp_capabilities(self):
        node = PipelineNode(
            id="incremental-migrate",
            name="增量迁移",
            skill="android-to-kmp-migrator-team",
        )

        prompt = PipelineService._build_node_scoped_prompt(
            PromptRunner(),
            node,
            "/android",
            "/target",
            "/output",
            "",
            "incremental-android-to-kmp",
        )

        self.assertIn("INCREMENTAL TARGET REUSE CONTRACT", prompt)
        self.assertIn("Select reuse_existing", prompt)
        self.assertIn("Do not create a parallel repository", prompt)
        self.assertIn("modify no existing production file unless", prompt)

    def test_benchmark_prompt_does_not_receive_product_capability_override(self):
        node = PipelineNode(
            id="incremental-migrate",
            name="Bench迁移",
            skill="android-to-kmp-migrator-team",
        )

        prompt = PipelineService._build_node_scoped_prompt(
            PromptRunner(),
            node,
            "/android",
            "/target",
            "/output",
            "",
            "full-migration-android-to-kmp-benchmark",
        )

        self.assertNotIn("HARMONYOS PRODUCTION CAPABILITY ROUTING", prompt)

    def test_full_node_ids_still_receive_canonical_kmp_inputs_and_outputs(self):
        migrate_prompt = AgentRunner().build_e2e_prompt(
            [PipelineNode(id="migrate", name="全量迁移", skill="android-to-kmp-migrator-team")],
            "/android",
            "/target",
            "/output",
        )
        validate_prompt = AgentRunner().build_e2e_prompt(
            [PipelineNode(id="validate", name="验证", skill="kmp-test-validator-team")],
            "/android",
            "/target",
            "/output",
        )

        self.assertIn("/output/.a2c/kmp-migration/migration_contract.json", migrate_prompt)
        self.assertIn("/output/.a2c/kmp-migration/implementation_ledger.json", migrate_prompt)
        self.assertIn("/output/.a2c/kmp-migration/implementation_ledger.json", validate_prompt)
        self.assertIn("/output/.a2c/kmp-migration/validation_result.json", validate_prompt)

    def test_single_diff_agent_uses_only_analysis_skill_and_scope_contract(self):
        node = PipelineNode(id="diff-analyze", name="差异分析", skill="android-project-analyst-team")

        prompt = AgentRunner().build_e2e_prompt(
            [node], "/android", "/target", "/output", "/output/agent_workspace"
        )

        self.assertIn("SINGLE KMP NODE EXECUTION CONTRACT", prompt)
        self.assertIn("Allowed skill: android-project-analyst-team", prompt)
        self.assertIn("/output/.a2c/kmp-migration/nodes/preflight/scope_binding.json", prompt)
        self.assertIn("Required outputs for this node", prompt)
        self.assertIn("/output/.a2c/kmp-migration/migration_contract.json", prompt)
        self.assertNotIn("/output/.a2c/kmp-migration/spec/prd.md", prompt)
        self.assertNotIn("/output/.a2c/kmp-migration/nodes/phase1/ui_tree.json", prompt)
        self.assertIn("shared contract assets", prompt)
        self.assertNotIn("governing migration contract", prompt)
        self.assertNotIn("Phase 2", prompt)
        self.assertNotIn("Phase 3", prompt)

    def test_isolated_kmp_nodes_receive_task_local_shared_asset_paths(self):
        nodes = (
            PipelineNode(id="diff-analyze", name="差异分析", skill="android-project-analyst-team"),
            PipelineNode(id="incremental-migrate", name="增量迁移", skill="android-to-kmp-migrator-team"),
            PipelineNode(id="validate", name="验证", skill="kmp-test-validator-team"),
        )

        for node in nodes:
            with self.subTest(node=node.id):
                prompt = AgentRunner().build_e2e_prompt(
                    [node], "/android", "/target", "/output", "/output/agent_workspace"
                )
                shared = "/output/agent_workspace/.a2c/agent-assets/kmp-shared"
                self.assertIn(f"KMP shared contracts: {shared}/contracts", prompt)
                self.assertIn(
                    f"KMP foundation knowledge: {shared}/foundation-knowledge",
                    prompt,
                )

    def test_migration_agent_consumes_phase1_contracts_without_orchestrator(self):
        node = PipelineNode(id="incremental-migrate", name="增量迁移", skill="android-to-kmp-migrator-team")

        prompt = AgentRunner().build_e2e_prompt([node], "/android", "/target", "/output")

        self.assertIn("Allowed skill: android-to-kmp-migrator-team", prompt)
        self.assertIn("/output/.a2c/kmp-migration/migration_contract.json", prompt)
        self.assertIn("/output/.a2c/kmp-migration/implementation_ledger.json", prompt)
        self.assertNotIn("/output/.a2c/kmp-migration/nodes/phase1/ui_tree.json", prompt)
        self.assertNotIn("mock or fixture repository", prompt)
        self.assertIn("accepted_fixture", prompt)
        self.assertIn("source_derived_fallback", prompt)
        self.assertIn("productionReadiness: blocked_by_dependency", prompt)
        self.assertIn("dependencyDecisionId", prompt)
        self.assertIn("shared contract assets", prompt)
        self.assertNotIn("governing migration contract", prompt)

    def test_validation_agent_consumes_phase1_and_phase2_contracts(self):
        node = PipelineNode(id="validate", name="验证", skill="kmp-test-validator-team")

        prompt = AgentRunner().build_e2e_prompt([node], "/android", "/target", "/output")

        self.assertIn("Allowed skill: kmp-test-validator-team", prompt)
        self.assertIn("/output/.a2c/kmp-migration/migration_contract.json", prompt)
        self.assertIn("/output/.a2c/kmp-migration/implementation_ledger.json", prompt)
        self.assertIn("/output/.a2c/kmp-migration/validation_result.json", prompt)
        self.assertNotIn("/output/.a2c/kmp-migration/nodes/phase1/ui_parity_matrix.json", prompt)
        self.assertNotIn("/output/.a2c/kmp-migration/nodes/phase2/logic_fill_status.json", prompt)
        self.assertIn("shared contract assets", prompt)
        self.assertNotIn("governing migration contract", prompt)

    def test_incremental_prompt_defines_behavioral_fixture_ui_continuity(self):
        nodes = [
            PipelineNode(id="diff-analyze", name="差异分析", skill="android-project-analyst-team"),
            PipelineNode(id="incremental-migrate", name="增量迁移", skill="android-to-kmp-migrator-team"),
            PipelineNode(id="validate", name="验证", skill="kmp-test-validator-team"),
        ]

        prompt = AgentRunner().build_e2e_prompt(nodes, "/android", "/target", "/output")

        self.assertIn(
            "reuse_existing, replace_with_foundation_library, wrap_with_expect_actual, "
            "accepted_fixture, out_of_scope, or blocked",
            prompt,
        )
        self.assertIn("behavior-preserving fixture", prompt)
        self.assertIn("replacementBoundary", prompt)
        self.assertIn("notEvaluatedChecks", prompt)
        self.assertIn(
            "must not replace the migrated UI with a primary technical unavailable/error screen",
            prompt,
        )
        self.assertIn("migrationFallback.kind=source_derived", prompt)
        self.assertIn("Never bind a BlockedRepository", prompt)

    def test_pipeline_artifact_gate_requires_canonical_migration_facts(self):
        self.assertEqual(
            {"migration-contract": ["migration_contract.json"]},
            PipelineService._node_artifact_requirements("diff-analyze"),
        )
        self.assertEqual(
            {"implementation-ledger": ["implementation_ledger.json"]},
            PipelineService._node_artifact_requirements("incremental-migrate"),
        )
        self.assertEqual(
            {"validation-result": ["validation_result.json"]},
            PipelineService._node_artifact_requirements("validate"),
        )
        self.assertEqual(
            {"migration-contract": ["migration_contract.json"]},
            PipelineService._node_artifact_requirements(
                "analyze", "android-project-analyst-team"
            ),
        )
        self.assertEqual(
            {"implementation-ledger": ["implementation_ledger.json"]},
            PipelineService._node_artifact_requirements(
                "migrate", "android-to-kmp-migrator-team"
            ),
        )

    def test_testcase_agent_generates_chinese_and_english_artifacts_in_one_run(self):
        node = PipelineNode(id="test-design", name="测试用例生成", skill="testcase-gen")

        prompt = AgentRunner().build_e2e_prompt([node], "/android", "/target", "/output")

        self.assertIn("/output/testcase-gen/test_intents.json", prompt)
        self.assertIn("/output/testcase-gen/test_intents_en.json", prompt)
        self.assertIn("same agent execution", prompt)

    def _run_diff(
        self,
        root: Path,
        runner: MutatingRunner,
        scenario_id: str = "incremental-android-to-kmp",
    ):
        node = PipelineNode(id="diff-analyze", name="差异分析", skill="android-project-analyst-team")
        task = TaskExecution(
            id="task-boundary", scenario_id=scenario_id,
            status=TaskStatus.RUNNING, pipeline=Pipeline(nodes=[node]),
            android_project_path=str(root / "android"), target_project_path=str(root / "target"),
            assets_output_path=str(root / "output"),
        )
        service = PipelineService(root / "data")
        service._tasks[task.id] = task
        service._stdout_buffers[task.id] = {node.id: []}
        service._sse_queues[task.id] = {node.id: asyncio.Queue()}
        asyncio.run(service._run_single_e2e_node(
            task.id, task, runner, node, {node.id: node, node.skill: node},
            "FULL PIPELINE\nFEATURE TREE SELECTION", [],
        ))
        return task, node, runner

    def test_benchmark_diff_uses_incremental_node_scoped_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = MutatingRunner(root / "target", mutate_source=True)
            _, _, runner = self._run_diff(
                root,
                runner,
                scenario_id="full-migration-android-to-kmp-benchmark",
            )

        self.assertIn("CURRENT NODE EXECUTION BOUNDARY", runner.custom_prompt or "")
        self.assertIn("diff-analyze", runner.custom_prompt or "")
        self.assertNotIn("FULL PIPELINE", runner.custom_prompt or "")

    def test_diff_source_mutation_fails_node_and_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = MutatingRunner(root / "target", mutate_source=True)
            task, node, _ = self._run_diff(root, runner)
        self.assertEqual(NodeStatus.FAILED, node.status)
        self.assertEqual(TaskStatus.FAILED, task.status)
        self.assertIn("composeApp/src/commonMain/kotlin/App.kt", node.error_message or "")

    def test_diff_forbidden_build_command_fails_node_and_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = MutatingRunner(
                root / "target",
                command_line=(
                    '[tool_use] {"type":"tool_use","part":{"type":"tool","tool":"bash",'
                    '"state":{"input":{"command":"./gradlew assembleDebug"},"output":""}}}'
                ),
            )
            task, node, _ = self._run_diff(root, runner)
        self.assertEqual(NodeStatus.FAILED, node.status)
        self.assertIn("analysis_phase_command_violation", node.error_message or "")

    def test_diff_repairs_missing_artifacts_once_before_completing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = ArtifactRepairRunner(root / "output")
            task, node, _ = self._run_diff(root, runner)
        self.assertEqual(2, runner.calls)
        self.assertEqual(NodeStatus.COMPLETED, node.status)
        self.assertEqual(TaskStatus.RUNNING, task.status)
        self.assertTrue(any("artifact-gate" in line for line in node.stdout_lines))
        self.assertIn("migration_contract.schema.json", runner.prompts[-1])
        self.assertIn("validate_migration_artifacts.py --kind contract", runner.prompts[-1])


if __name__ == "__main__":
    unittest.main()
