from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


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
    def __init__(
        self,
        target_root: Path,
        mutate_source=False,
        command_line="",
        output_root: Path | None = None,
    ):
        self.target_root = target_root
        self.mutate_source = mutate_source
        self.command_line = command_line
        self.output_root = output_root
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
        if self.output_root:
            contract = self.output_root / ".a2c/kmp-migration/migration_contract.json"
            contract.parent.mkdir(parents=True, exist_ok=True)
            contract.write_text(json.dumps(valid_migration_contract()), encoding="utf-8")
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


class NodeLocalArtifactRunner(PromptRunner):
    def __init__(self):
        self.calls = 0

    async def run_e2e(self, nodes, android_path, target_path, output_path, custom_prompt=None):
        self.calls += 1
        node = nodes[0]
        node_root = (
            Path(output_path)
            / node.id
            / ".a2c/kmp-migration"
        )
        node_local = node_root / "migration_contract.json"
        node_local.parent.mkdir(parents=True, exist_ok=True)
        contract = valid_migration_contract()
        contract["migrationTopology"] = {
            "orderedSliceIds": ["slice.entry"],
            "layers": [["slice.entry"]],
            "cycles": [],
        }
        contract["contractShards"] = [{
            "id": "shard.entry",
            "path": "contract-shards/slice.entry.json",
            "sliceIds": ["slice.entry"],
        }]
        shard = node_root / "contract-shards/slice.entry.json"
        shard.parent.mkdir(parents=True)
        shard.write_text(
            json.dumps({
                "behaviorContracts": [{
                    "id": "behavior.entry",
                    "sliceId": "slice.entry",
                    "sourceEvidenceIds": ["src.entry"],
                    "trigger": "app-entry",
                    "inputs": ["route"],
                    "callEdges": [{"from": "App.start", "to": "Feature.open"}],
                    "dataFlows": [{"source": "route", "sink": "Feature.open.route"}],
                    "expectedResult": "feature opens",
                    "validation": ["static-call-chain"],
                }]
            }),
            encoding="utf-8",
        )
        node_local.write_text(
            json.dumps(contract, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        yield "__SKILL__:android-project-analyst-team"
        yield "analysis wrote a node-local canonical artifact"


class ContractMutatingImplementationRunner(PromptRunner):
    async def run_e2e(self, nodes, android_path, target_path, output_path, custom_prompt=None):
        contract = Path(output_path) / ".a2c/kmp-migration/migration_contract.json"
        contract.write_text('{"rewrittenBy":"migrate"}', encoding="utf-8")
        shard = Path(output_path) / ".a2c/kmp-migration/contract-shards/slice.entry.json"
        if shard.is_file():
            shard.write_text('{"rewrittenBy":"migrate"}', encoding="utf-8")
        yield "__SKILL__:android-to-kmp-migrator-team"
        yield "implementation rewrote upstream contract"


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
        self.assertIn("scope_mode=selected_feature", prompt)
        self.assertNotIn("scope_mode=full_project", prompt)
        self.assertIn("不得修改目标工程源码", prompt)
        self.assertNotIn("PHASE 2 IMPLEMENT EVERYTHING", prompt)

    def test_analysis_skill_receives_explicit_scope_mode_for_full_and_selected_scenarios(self):
        full_node = PipelineNode(
            id="analyze",
            name="全量分析",
            skill="android-project-analyst-team",
        )
        full_prompt = PipelineService._build_node_scoped_prompt(
            AgentRunner(),
            full_node,
            "/android",
            "/target",
            "/output",
            "",
            "full-migration-android-to-kmp-validate-loop",
        )

        selected_node = PipelineNode(
            id="diff-analyze",
            name="范围分析",
            skill="android-project-analyst-team",
        )
        selected_prompt = PipelineService._build_node_scoped_prompt(
            AgentRunner(),
            selected_node,
            "/android",
            "/target",
            "/output",
            "FEATURE TREE SELECTION",
            "incremental-android-to-kmp",
        )

        self.assertIn("ANDROID ANALYSIS SCOPE INPUT", full_prompt)
        self.assertIn("scope_mode=full_project", full_prompt)
        self.assertNotIn("scope_mode=selected_feature", full_prompt)
        self.assertIn("all included Gradle modules", full_prompt)
        self.assertIn("legacy View/XML features", full_prompt)
        self.assertIn("scope_mode=selected_feature", selected_prompt)
        self.assertNotIn("scope_mode=full_project", selected_prompt)
        self.assertIn("scope binding or explicit feature selection", selected_prompt)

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

        for scenario_id in PipelineService.FULL_KMP_SCENARIO_IDS:
            with self.subTest(scenario_id=scenario_id):
                prompt = PipelineService._build_node_scoped_prompt(
                    AgentRunner(),
                    node,
                    "/android",
                    "/target",
                    "/output",
                    "",
                    scenario_id,
                )

                self.assertIn("FULL KMP MIGRATION EXECUTION PROFILE", prompt)
                self.assertIn("full-project migration", prompt)
                self.assertNotIn("STRICT SCOPED INCREMENTAL EXECUTION", prompt)
                self.assertNotIn("KMP INCREMENTAL IMPLEMENTATION ORDER", prompt)
                self.assertNotIn(
                    "  - /output/.a2c/kmp-migration/nodes/preflight/scope_binding.json",
                    prompt,
                )
                self.assertIn("decision=bounded_port", prompt)
                self.assertIn("allowedBy=user_instruction", prompt)
                self.assertIn("dependency DAG", prompt)
                self.assertIn("contract-shards/*.json", prompt)
                self.assertIn("primary output is working KMP/Harmony production code", prompt)

    def test_product_kmp_prompts_require_harmony_production_capability_routes(self):
        scenarios_and_nodes = (
            (
                "full-migration-android-to-kmp",
                PipelineNode(id="migrate", name="全量迁移", skill="android-to-kmp-migrator-team"),
            ),
            (
                "full-migration-android-to-kmp-validate-loop",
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
        self.assertIn("never write the three canonical KMP facts below /output/migrate/.a2c", migrate_prompt)
        self.assertNotIn(
            "All artifacts MUST land under the per-step subdirectory",
            migrate_prompt,
        )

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

    def test_diff_source_mutation_does_not_fail_node_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = MutatingRunner(
                root / "target",
                mutate_source=True,
                output_root=root / "output",
            )
            task, node, _ = self._run_diff(root, runner)
        self.assertEqual(NodeStatus.COMPLETED, node.status)
        self.assertEqual(TaskStatus.RUNNING, task.status)
        self.assertFalse(any(
            "analysis_phase_source_mutation" in line
            for line in node.stdout_lines
        ))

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
            shared_contract_root = (
                root / "target" / AgentRunner.KMP_SHARED_ASSET_PATH / "contracts"
            )
        self.assertEqual(2, runner.calls)
        self.assertEqual(NodeStatus.COMPLETED, node.status)
        self.assertEqual(TaskStatus.RUNNING, task.status)
        self.assertTrue(any("artifact-gate" in line for line in node.stdout_lines))
        self.assertIn(
            str(shared_contract_root / "migration_contract.schema.json"),
            runner.prompts[-1],
        )
        self.assertIn(
            f"{shared_contract_root / 'validate_migration_artifacts.py'} --kind contract",
            runner.prompts[-1],
        )
        self.assertNotIn(
            ".opencode/skills/kmp-migration-orchestrator",
            runner.prompts[-1],
        )
        self.assertIn("do not copy, replace, or invoke a global/user-installed validator", runner.prompts[-1])

    def test_artifact_validation_preserves_each_validator_error_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            task = TaskExecution(
                id="task-errors",
                scenario_id="incremental-android-to-kmp",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
                assets_output_path=str(root / "output"),
            )
            artifact = root / "output/.a2c/kmp-migration/implementation_ledger.json"
            artifact.parent.mkdir(parents=True)
            artifact.write_text("{}", encoding="utf-8")
            completed = type("Completed", (), {
                "returncode": 1,
                "stderr": "ERROR: first semantic error\nERROR: final semantic error",
                "stdout": "",
            })()
            with patch("services.pipeline_service.subprocess.run", return_value=completed):
                errors = PipelineService(root / "data")._canonical_artifact_validation_errors(
                    task,
                    artifact,
                    "implementation_ledger.json",
                )

        self.assertEqual(2, len(errors))
        self.assertIn("first semantic error", errors[0])
        self.assertIn("final semantic error", errors[1])

    def test_diff_promotes_valid_node_local_contract_without_agent_rewrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = NodeLocalArtifactRunner()
            task, node, _ = self._run_diff(root, runner)
            source = (
                root
                / "output/diff-analyze/.a2c/kmp-migration/migration_contract.json"
            )
            canonical = root / "output/.a2c/kmp-migration/migration_contract.json"
            canonical_shard = (
                root
                / "output/.a2c/kmp-migration/contract-shards/slice.entry.json"
            )
            source_bytes = source.read_bytes()
            canonical_bytes = canonical.read_bytes()
            canonical_shard_exists = canonical_shard.is_file()
            repair_request = (
                root
                / "output/.a2c/kmp-migration/loops/artifact-repair/"
                "diff-analyze/artifact_fix_request.json"
            )
            repair_request_exists = repair_request.exists()

        self.assertEqual(1, runner.calls)
        self.assertEqual(source_bytes, canonical_bytes)
        self.assertTrue(canonical_shard_exists)
        self.assertFalse(repair_request_exists)
        self.assertEqual(NodeStatus.COMPLETED, node.status)
        self.assertEqual(TaskStatus.RUNNING, task.status)
        self.assertTrue(any("promoted valid node-local artifact" in line for line in node.stdout_lines))

    def test_full_contract_rejects_unauthorized_source_derived_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            contract = valid_migration_contract()
            contract["dependencyDecisions"] = [{
                "id": "dep.rss",
                "dependency": "Rome RSS",
                "sourceEvidenceIds": ["src.entry"],
                "compatibility": "jvm_only",
                "decision": "blocked",
                "reason": "No catalog entry",
                "alternativesChecked": [{
                    "kind": "catalog",
                    "candidate": "Rome RSS",
                    "outcome": "unavailable",
                    "evidence": "catalog lookup",
                }],
                "acceptanceIds": ["ac.entry"],
                "migrationFallback": {
                    "kind": "source_derived",
                    "acceptanceIds": ["ac.entry"],
                    "sourceEvidenceIds": ["src.entry"],
                    "preservedCapabilities": ["render"],
                    "missingCapabilities": ["live RSS"],
                    "userImpact": "Seed data only",
                    "replacementBoundary": "RssPort",
                    "replacementRequired": True,
                },
            }]
            task = TaskExecution(
                id="task-full",
                scenario_id="full-migration-android-to-kmp-validate-loop",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
                assets_output_path=str(root / "output"),
            )
            path = root / "output/.a2c/kmp-migration/migration_contract.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(contract), encoding="utf-8")
            errors = PipelineService(root / "data")._canonical_artifact_validation_errors(
                task,
                path,
                "migration_contract.json",
            )
            contract["dependencyDecisions"][0]["migrationFallback"]["allowedBy"] = (
                "user_instruction"
            )
            path.write_text(json.dumps(contract), encoding="utf-8")
            authorized_errors = PipelineService(
                root / "data-authorized"
            )._canonical_artifact_validation_errors(
                task,
                path,
                "migration_contract.json",
            )

        self.assertTrue(any(
            "full_project_source_derived_fallback_not_authorized" in error
            for error in errors
        ))
        self.assertFalse(any(
            "full_project_source_derived_fallback_not_authorized" in error
            for error in authorized_errors
        ))

    def test_migrate_cannot_rewrite_analysis_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            node = PipelineNode(
                id="migrate",
                name="全量迁移",
                skill="android-to-kmp-migrator-team",
            )
            task = TaskExecution(
                id="task-contract-boundary",
                scenario_id="full-migration-android-to-kmp-validate-loop",
                status=TaskStatus.RUNNING,
                pipeline=Pipeline(nodes=[node]),
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
                assets_output_path=str(root / "output"),
            )
            contract_path = root / "output/.a2c/kmp-migration/migration_contract.json"
            contract_path.parent.mkdir(parents=True)
            contract = valid_migration_contract()
            contract["contractShards"] = [{
                "id": "shard.entry",
                "path": "contract-shards/slice.entry.json",
                "sliceIds": ["slice.entry"],
            }]
            original = json.dumps(
                contract,
                ensure_ascii=False,
                indent=2,
            ).encode("utf-8")
            contract_path.write_bytes(original)
            shard_path = (
                contract_path.parent / "contract-shards/slice.entry.json"
            )
            shard_path.parent.mkdir(parents=True)
            original_shard = b'{"behaviorContracts":[]}'
            shard_path.write_bytes(original_shard)
            service = PipelineService(root / "data")
            service._tasks[task.id] = task
            service._stdout_buffers[task.id] = {node.id: []}
            service._sse_queues[task.id] = {node.id: asyncio.Queue()}

            asyncio.run(service._run_single_e2e_node(
                task.id,
                task,
                ContractMutatingImplementationRunner(),
                node,
                {node.id: node, node.skill: node},
                "",
                [],
            ))
            restored = contract_path.read_bytes()
            restored_shard = shard_path.read_bytes()

        self.assertEqual(original, restored)
        self.assertEqual(original_shard, restored_shard)
        self.assertEqual(NodeStatus.FAILED, node.status)
        self.assertEqual(TaskStatus.FAILED, task.status)
        self.assertIn("upstream_contract_mutation", node.error_message or "")

    def test_loop_restores_unauthorized_contract_edit_without_failing_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            migrate = PipelineNode(
                id="migrate",
                name="全量迁移",
                skill="android-to-kmp-migrator-team",
            )
            validate = PipelineNode(
                id="validate",
                name="验证",
                skill="kmp-test-validator-team",
            )
            task = TaskExecution(
                id="task-contract-recovery",
                scenario_id="full-migration-android-to-kmp-validate-loop",
                status=TaskStatus.RUNNING,
                pipeline=Pipeline(nodes=[migrate, validate]),
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
                assets_output_path=str(root / "output"),
            )
            contract_path = root / "output/.a2c/kmp-migration/migration_contract.json"
            contract_path.parent.mkdir(parents=True)
            original = json.dumps(valid_migration_contract()).encode("utf-8")
            contract_path.write_bytes(original)
            service = PipelineService(root / "data")
            service._tasks[task.id] = task
            service._stdout_buffers[task.id] = {migrate.id: [], validate.id: []}
            service._sse_queues[task.id] = {
                migrate.id: asyncio.Queue(),
                validate.id: asyncio.Queue(),
            }
            round_root = contract_path.parent / "loops/migrate-validate/round-1"
            service._begin_migrate_validate_round(
                task.id,
                task,
                round_root,
                1,
                1,
                3,
                migrate,
                validate,
            )

            asyncio.run(service._run_single_e2e_node(
                task.id,
                task,
                ContractMutatingImplementationRunner(),
                migrate,
                {migrate.id: migrate, migrate.skill: migrate},
                "",
                [],
            ))
            context = service._migrate_validate_round_contexts[task.id]
            restored = contract_path.read_bytes()

        self.assertEqual(original, restored)
        self.assertEqual(NodeStatus.COMPLETED, migrate.status)
        self.assertEqual(TaskStatus.RUNNING, task.status)
        self.assertEqual(
            "contract_boundary_restored",
            context["contract_boundary_issue"]["type"],
        )

    def test_controlled_route_amendment_requires_matching_fix_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            before = valid_migration_contract()
            before["platformCapabilityDecisions"] = [{
                "id": "pcd-camera",
                "target": "ohosArm64",
                "capability": "camera capture",
                "sourceEvidenceIds": ["src.entry"],
                "acceptanceIds": ["ac.entry"],
                "selectedRoute": "ohos_capi",
                "alternativesChecked": [],
                "sdkEvidence": {},
                "implementationPlan": {"productionBinding": "native camera"},
                "runtimeChecks": ["camera-smoke"],
                "runtimeVerificationRequired": True,
            }]
            after = json.loads(json.dumps(before))
            decision = after["platformCapabilityDecisions"][0]
            decision["selectedRoute"] = "arkts_bridge"
            decision["implementationPlan"] = {"productionBinding": "ArkTS CameraKit"}
            fix_request = root / "migration_fix_request.json"
            fix_request.write_text(json.dumps({
                "blockingIssues": [{
                    "id": "CAMERA-ROUTE",
                    "type": "contract_route_revision_required",
                    "contractRef": "platformCapabilityDecisions pcd-camera selectedRoute",
                    "expected": "Re-route camera to ArkTS",
                }],
            }), encoding="utf-8")

            allowed, details = PipelineService._controlled_contract_route_amendment(
                json.dumps(before).encode("utf-8"),
                json.dumps(after).encode("utf-8"),
                fix_request,
            )
            after["acceptanceItems"][0]["validation"] = ["different behavior"]
            rejected, rejected_details = PipelineService._controlled_contract_route_amendment(
                json.dumps(before).encode("utf-8"),
                json.dumps(after).encode("utf-8"),
                fix_request,
            )

        self.assertTrue(allowed, details)
        self.assertEqual(["pcd-camera"], details["changedDecisionIds"])
        self.assertFalse(rejected)
        self.assertIn("outside platformCapabilityDecisions", rejected_details["reason"])


if __name__ == "__main__":
    unittest.main()
