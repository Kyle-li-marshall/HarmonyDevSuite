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
from services.migrate_validate_loop import MigrateValidateLoopService
import services.pipeline_service as pipeline_service_module
from services.pipeline_service import PipelineService


def valid_contract():
    return {
        "schemaVersion": "2.0", "scope": {},
        "sourceEvidence": [{"id": "src.entry", "path": "Entry.kt", "kind": "kotlin"}],
        "targetCapabilities": {
            "modules": ["composeApp"], "sourceSets": ["commonMain"],
            "requiredTargets": ["android"],
            "buildCommands": {"android": "./gradlew compileKotlinAndroid"},
            "resourceSystem": "compose-resources", "navigationSystem": "target-navigation",
        },
        "uiContract": {"criticalLayoutContracts": []}, "behaviorContracts": [], "dependencyDecisions": [],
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


def valid_ledger():
    return {
        "schemaVersion": "2.0",
        "contractRef": "migration_contract.json",
        "layoutMappings": [],
        "platformImplementations": [],
        "entries": [{
            "acceptanceId": "ac.entry",
            "sliceId": "slice.entry",
            "status": "implemented",
            "targets": [{"file": "Feature.kt", "symbol": "Feature", "sourceSet": "commonMain"}],
            "productionWiring": {"implementationKind": "production", "binding": "FeatureRepository->RealRepository"},
            "testRefs": ["FeatureTest.kt"],
            "gateEvidence": ["logs/tests/feature.log"],
        }],
    }


def validation_result(passed: bool):
    if not passed:
        return {
            "schemaVersion": "2.0", "contractRef": "migration_contract.json",
            "ledgerRef": "implementation_ledger.json", "finalStatus": "FAIL",
            "acceptedDifferences": [],
            "layoutResults": [],
            "platformCapabilityResults": [],
            "checks": [], "acceptanceResults": [],
        }
    return {
        "schemaVersion": "2.0", "contractRef": "migration_contract.json",
        "ledgerRef": "implementation_ledger.json", "finalStatus": "PASS",
        "acceptedDifferences": [],
        "layoutResults": [],
        "platformCapabilityResults": [],
        "checks": [{
            "id": "check.entry", "acceptanceIds": ["ac.entry"], "kind": "test",
            "command": "./gradlew test", "executed": True, "exitCode": 0,
            "logPath": "logs/tests/feature.log",
        }],
        "acceptanceResults": [{
            "acceptanceId": "ac.entry", "status": "PASS",
            "evidenceIds": ["check.entry"], "ownerSlice": "slice.entry",
        }],
    }


class FakeLoopRunner:
    def __init__(self, verdicts: list[str], *, change_production_each_run: bool = True):
        self.verdicts = verdicts
        self.change_production_each_run = change_production_each_run
        self.calls: list[list[str]] = []
        self.display_rounds: list[tuple[str, int]] = []
        self.prompts: list[tuple[str, str]] = []
        self.validation_round = 0

    def build_e2e_prompt(self, nodes, android_path, target_path, output_path):
        return f"single node: {nodes[0].id}"

    def _feature_selection_block(self, prompt):
        return ""

    async def run_e2e(self, nodes, android_path, target_path, output_path, custom_prompt=None):
        self.calls.append([node.id for node in nodes])
        self.display_rounds.append((nodes[0].id, nodes[0].display_round))
        self.prompts.append((nodes[0].id, custom_prompt or ""))
        artifact_root = Path(output_path) / ".a2c" / "kmp-migration"
        if nodes[0].id == "incremental-migrate":
            artifact_root.mkdir(parents=True, exist_ok=True)
            (artifact_root / "implementation_ledger.json").write_text(
                json.dumps(valid_ledger()), encoding="utf-8"
            )
            target_file = Path(target_path) / "Feature.kt"
            target_file.parent.mkdir(parents=True, exist_ok=True)
            target_file.write_text(
                "class Feature { val migrationRun = "
                f"{len(self.calls) if self.change_production_each_run else 1} }}",
                encoding="utf-8",
            )
        if nodes[0].id == "validate":
            self.validation_round += 1
            round_num = self.validation_round
            round_root = MigrateValidateLoopService.round_root(artifact_root, round_num)
            round_root.mkdir(parents=True, exist_ok=True)
            verdict = self.verdicts[min(round_num - 1, len(self.verdicts) - 1)]
            issues = []
            if verdict == "NEEDS_MIGRATION_FIX":
                issues.append({"id": "UI-001", "type": "ui_mismatch", "severity": "blocker"})
            (round_root / "validation_gap_report.json").write_text(
                json.dumps({"schemaVersion": 1, "taskId": "task-loop", "round": round_num,
                            "verdict": verdict, "blockingIssues": issues}), encoding="utf-8")
            (round_root / "validation_gap_report.md").write_text("report", encoding="utf-8")
            (round_root / "validation_report.json").write_text("{}", encoding="utf-8")
            (artifact_root / "validation_result.json").write_text(
                json.dumps(validation_result(verdict == "PASSED")), encoding="utf-8"
            )
        yield "__PID__:1:e2e"
        for node in nodes:
            yield f"__SKILL__:{node.skill or node.id}"
            yield f"{node.id} done"


class ArtifactGateRecoveryRunner(FakeLoopRunner):
    def __init__(self, failing_node_id: str):
        super().__init__(["PASSED"])
        self.failing_node_id = failing_node_id

    @staticmethod
    def _artifact_round(prompt: str) -> int:
        marker = "Current artifact round: "
        return int(prompt.split(marker, 1)[1].split(" ", 1)[0])

    async def run_e2e(self, nodes, android_path, target_path, output_path, custom_prompt=None):
        node = nodes[0]
        prompt = custom_prompt or ""
        round_num = self._artifact_round(prompt)
        self.calls.append([node.id])
        self.display_rounds.append((node.id, node.display_round))
        self.prompts.append((node.id, prompt))
        artifact_root = Path(output_path) / ".a2c" / "kmp-migration"
        artifact_root.mkdir(parents=True, exist_ok=True)

        if node.id == "incremental-migrate":
            ledger = {} if self.failing_node_id == node.id and round_num == 1 else valid_ledger()
            (artifact_root / "implementation_ledger.json").write_text(
                json.dumps(ledger), encoding="utf-8"
            )
            target_file = Path(target_path) / "Feature.kt"
            target_file.parent.mkdir(parents=True, exist_ok=True)
            target_file.write_text(
                f"class Feature {{ val migrationRound = {round_num} }}",
                encoding="utf-8",
            )

        if node.id == "validate":
            round_root = MigrateValidateLoopService.round_root(artifact_root, round_num)
            round_root.mkdir(parents=True, exist_ok=True)
            (round_root / "validation_gap_report.json").write_text(
                json.dumps({
                    "schemaVersion": 1,
                    "taskId": "task-loop",
                    "round": round_num,
                    "verdict": "PASSED",
                    "blockingIssues": [],
                }),
                encoding="utf-8",
            )
            result = (
                {}
                if self.failing_node_id == node.id and round_num == 1
                else validation_result(True)
            )
            (artifact_root / "validation_result.json").write_text(
                json.dumps(result), encoding="utf-8"
            )

        yield "__PID__:1:e2e"
        yield f"__SKILL__:{node.skill or node.id}"
        yield f"{node.id} done"


class InvalidGapReportRecoveryRunner(ArtifactGateRecoveryRunner):
    def __init__(self):
        super().__init__("none")

    async def run_e2e(self, nodes, android_path, target_path, output_path, custom_prompt=None):
        node = nodes[0]
        prompt = custom_prompt or ""
        round_num = self._artifact_round(prompt)
        if node.id != "validate":
            async for line in super().run_e2e(
                nodes, android_path, target_path, output_path, custom_prompt
            ):
                yield line
            return

        self.calls.append([node.id])
        self.display_rounds.append((node.id, node.display_round))
        self.prompts.append((node.id, prompt))
        artifact_root = Path(output_path) / ".a2c/kmp-migration"
        round_root = MigrateValidateLoopService.round_root(artifact_root, round_num)
        round_root.mkdir(parents=True, exist_ok=True)
        gap_payload = (
            "{not-json"
            if round_num == 1
            else json.dumps({
                "schemaVersion": 1,
                "taskId": "task-loop",
                "round": round_num,
                "verdict": "PASSED",
                "blockingIssues": [],
            })
        )
        (round_root / "validation_gap_report.json").write_text(
            gap_payload, encoding="utf-8"
        )
        (artifact_root / "validation_result.json").write_text(
            json.dumps(validation_result(True)), encoding="utf-8"
        )
        yield "__PID__:1:e2e"
        yield f"__SKILL__:{node.skill or node.id}"
        yield f"{node.id} done"


class FakePipelineRunner:
    def __init__(self, *args, **kwargs):
        self.calls: list[list[str]] = []

    def build_e2e_prompt(self, nodes, android_path, target_path, output_path):
        return f"single node: {nodes[0].id}"

    def _feature_selection_block(self, prompt):
        return ""

    async def run_e2e(self, nodes, android_path, target_path, output_path, custom_prompt=None):
        self.calls.append([node.id for node in nodes])
        if any(node.id == "diff-analyze" for node in nodes):
            artifact_root = Path(output_path) / ".a2c" / "kmp-migration"
            artifact_root.mkdir(parents=True, exist_ok=True)
            (artifact_root / "migration_contract.json").write_text(
                json.dumps(valid_contract()), encoding="utf-8"
            )
        if any(node.id == "incremental-migrate" for node in nodes):
            artifact_root = Path(output_path) / ".a2c" / "kmp-migration"
            artifact_root.mkdir(parents=True, exist_ok=True)
            (artifact_root / "implementation_ledger.json").write_text(
                json.dumps(valid_ledger()), encoding="utf-8"
            )
            target_file = Path(target_path) / "Feature.kt"
            target_file.parent.mkdir(parents=True, exist_ok=True)
            target_file.write_text(
                f"class Feature {{ val migrationRun = {len(self.calls)} }}",
                encoding="utf-8",
            )
        if any(node.id == "test-design" for node in nodes):
            design = Path(output_path) / ".a2c" / "kmp-migration" / "testcase-gen"
            design.mkdir(parents=True, exist_ok=True)
            payload = '{"independent_intents":[]}'
            (design / "test_intents.json").write_text(payload, encoding="utf-8")
            (design / "test_intents_en.json").write_text(payload, encoding="utf-8")
        if any(node.id == "validate" for node in nodes):
            artifact_root = Path(output_path) / ".a2c" / "kmp-migration"
            round_root = MigrateValidateLoopService.round_root(artifact_root, 1)
            round_root.mkdir(parents=True, exist_ok=True)
            (round_root / "validation_gap_report.json").write_text(
                json.dumps({
                    "round": 1,
                    "scope": "设置 > 完成 (reCAPTCHA Done action / menu_item_done)",
                    "verdict": "PASSED",
                    "blockingIssues": [],
                }),
                encoding="utf-8",
            )
            (round_root / "validation_gap_report.md").write_text("report", encoding="utf-8")
            (round_root / "validation_report.json").write_text("{}", encoding="utf-8")
            (artifact_root / "validation_result.json").write_text(
                json.dumps(validation_result(True)), encoding="utf-8"
            )
        yield "__PID__:1:e2e"
        for node in nodes:
            yield f"__SKILL__:{node.skill or node.id}"
            yield f"{node.id} done"


class ConcurrentPipelineRunner(FakePipelineRunner):
    def __init__(self):
        super().__init__()
        self.test_design_active = False
        self.test_design_started = None
        self.loop_started = None
        self.branches_overlapped = False
        self.loop_round = 0

    async def run_e2e(self, nodes, android_path, target_path, output_path, custom_prompt=None):
        if self.test_design_started is None:
            self.test_design_started = asyncio.Event()
            self.loop_started = asyncio.Event()
        node_ids = [node.id for node in nodes]
        if node_ids == ["test-design"]:
            self.test_design_active = True
            self.test_design_started.set()
            try:
                await asyncio.wait_for(self.loop_started.wait(), timeout=0.05)
            except asyncio.TimeoutError:
                pass
            finally:
                self.test_design_active = False
        elif "validate" in node_ids:
            await asyncio.wait_for(self.test_design_started.wait(), timeout=0.05)
            self.branches_overlapped = self.branches_overlapped or self.test_design_active
            self.loop_started.set()

            self.calls.append(node_ids)
            self.loop_round += 1
            verdict = "NEEDS_MIGRATION_FIX" if self.loop_round == 1 else "PASSED"
            artifact_root = Path(output_path) / ".a2c" / "kmp-migration"
            round_root = MigrateValidateLoopService.round_root(artifact_root, self.loop_round)
            round_root.mkdir(parents=True, exist_ok=True)
            (round_root / "validation_gap_report.json").write_text(
                json.dumps({
                    "round": self.loop_round,
                    "verdict": verdict,
                    "blockingIssues": (
                        [{"id": "UI-001", "type": "ui_mismatch", "severity": "blocker"}]
                        if verdict != "PASSED"
                        else []
                    ),
                }),
                encoding="utf-8",
            )
            (round_root / "validation_gap_report.md").write_text("report", encoding="utf-8")
            (round_root / "validation_report.json").write_text("{}", encoding="utf-8")
            (artifact_root / "validation_result.json").write_text(
                json.dumps(validation_result(verdict == "PASSED")), encoding="utf-8"
            )
            yield "__PID__:1:e2e"
            for node in nodes:
                yield f"__SKILL__:{node.skill or node.id}"
                yield f"{node.id} done"
            return

        async for output in super().run_e2e(
            nodes, android_path, target_path, output_path, custom_prompt
        ):
            yield output


class PipelineMigrateValidateLoopTests(unittest.TestCase):
    def setUp(self):
        self._test_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._test_loop)

    def tearDown(self):
        if not self._test_loop.is_closed():
            self._test_loop.close()

    def _write_required_artifacts(self, artifact_root: Path):
        artifact_root.mkdir(parents=True, exist_ok=True)
        (artifact_root / "migration_contract.json").write_text(
            json.dumps(valid_contract()), encoding="utf-8"
        )
        (artifact_root / "implementation_ledger.json").write_text(
            json.dumps(valid_ledger()), encoding="utf-8"
        )
        (artifact_root / "validation_result.json").write_text(
            json.dumps(validation_result(True)), encoding="utf-8"
        )
        for relative in [
            "nodes/phase1/source_analysis_report.md",
            "nodes/phase2/dependency_resolution.json",
            "reports/migration-report.md",
        ]:
            path = artifact_root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{}" if path.suffix == ".json" else "ok", encoding="utf-8")

    def test_persisting_failed_kmp_task_always_writes_handoff_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_root = root / "output"
            failed_node = PipelineNode(
                id="analyze",
                name="需求分析",
                skill="android-project-analyst-team",
                status=NodeStatus.FAILED,
                error_message="analysis agent exited unexpectedly",
            )
            task = TaskExecution(
                id="task-failed-report",
                scenario_id="full-migration-android-to-kmp",
                status=TaskStatus.FAILED,
                pipeline=Pipeline(nodes=[failed_node]),
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
                assets_output_path=str(output_root),
                report_language="zh",
            )
            service = PipelineService(root / "data")

            service._persist_task(task)

            report_path = output_root / ".a2c" / "kmp-migration" / "reports" / "migration-report.md"
            self.assertTrue(report_path.is_file())
            markdown = report_path.read_text(encoding="utf-8")
            self.assertIn("analysis agent exited unexpectedly", markdown)
            self.assertIn("尚无可读取的 loop 轮次产物", markdown)

    def test_validate_gap_reruns_migrate_then_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_root = root / "target" / "test_pipeline_outputs" / "task-loop"
            artifact_root = output_root / ".a2c" / "kmp-migration"
            self._write_required_artifacts(artifact_root)
            migrate_node = PipelineNode(
                id="incremental-migrate",
                name="增量迁移实现",
                skill="android-to-kmp-migrator-team",
            )
            validate_node = PipelineNode(
                id="validate",
                name="代码验证",
                skill="kmp-test-validator-team",
            )
            task = TaskExecution(
                id="task-loop",
                scenario_id="incremental-android-to-kmp",
                status=TaskStatus.RUNNING,
                pipeline=Pipeline(nodes=[migrate_node, validate_node]),
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
                assets_output_path=str(output_root),
            )
            service = PipelineService(root / "data")
            service._tasks[task.id] = task
            service._stdout_buffers[task.id] = {migrate_node.id: [], validate_node.id: []}
            runner = FakeLoopRunner(["NEEDS_MIGRATION_FIX", "PASSED"])

            async def run_loop():
                service._sse_queues[task.id] = {
                    migrate_node.id: asyncio.Queue(),
                    validate_node.id: asyncio.Queue(),
                }
                return await service._run_migrate_validate_edge_loop(
                    task.id,
                    task,
                    migrate_node,
                    validate_node,
                    runner,
                    max_rounds=3,
                    prompt_override="",
                )

            result = asyncio.run(run_loop())
            fix_request = MigrateValidateLoopService.round_root(artifact_root, 2) / "migration_fix_request.json"
            fix_request_exists = fix_request.is_file()
            round_1 = MigrateValidateLoopService.round_root(artifact_root, 1)
            round_2 = MigrateValidateLoopService.round_root(artifact_root, 2)
            round_1_migrate_log = (round_1 / "migrate.log").read_text(encoding="utf-8")
            round_1_validate_log = (round_1 / "validate.log").read_text(encoding="utf-8")
            round_2_validate_log = (round_2 / "validate.log").read_text(encoding="utf-8")
            round_1_state = json.loads((round_1 / "round-state.json").read_text(encoding="utf-8"))
            round_2_state = json.loads((round_2 / "round-state.json").read_text(encoding="utf-8"))

        self.assertTrue(result)
        self.assertEqual(
            [["incremental-migrate"], ["validate"], ["incremental-migrate"], ["validate"]],
            runner.calls,
        )
        self.assertEqual(
            [("incremental-migrate", 0), ("validate", 0), ("incremental-migrate", 1), ("validate", 1)],
            runner.display_rounds,
        )
        self.assertEqual(NodeStatus.COMPLETED, migrate_node.status)
        self.assertEqual(NodeStatus.COMPLETED, validate_node.status)
        self.assertTrue(fix_request_exists)
        validate_prompts = [prompt for node_id, prompt in runner.prompts if node_id == "validate"]
        self.assertIn("artifact round 1", validate_prompts[0])
        self.assertIn("round-1/validation_gap_report.json", validate_prompts[0])
        self.assertIn("artifact round 2", validate_prompts[1])
        self.assertIn("round-2/validation_gap_report.json", validate_prompts[1])
        self.assertIn("must not increment", validate_prompts[1])
        self.assertIn("incremental-migrate done", round_1_migrate_log)
        self.assertIn("fix request:", round_1_migrate_log)
        self.assertIn("round 1 (attempt 1/3)", round_1_validate_log)
        self.assertNotIn("round 2 (attempt 2/3)", round_1_validate_log)
        self.assertIn("round 2 (attempt 2/3)", round_2_validate_log)
        self.assertEqual("needs_migration_fix", round_1_state["status"])
        self.assertEqual("rerun_migrate", round_1_state["action"])
        self.assertEqual(2, round_1_state["nextRound"])
        self.assertEqual("passed", round_2_state["status"])
        self.assertEqual("PASSED", round_2_state["verdict"])
        self.assertEqual("validate.log", round_2_state["nodes"]["validate"]["log"])

    def test_loop_recovers_migrate_and_validate_artifact_gate_failures(self):
        for failing_node_id in ("incremental-migrate", "validate"):
            with self.subTest(failing_node_id=failing_node_id), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                output_root = root / "target/test_pipeline_outputs/task-loop"
                artifact_root = output_root / ".a2c/kmp-migration"
                self._write_required_artifacts(artifact_root)
                migrate_node = PipelineNode(
                    id="incremental-migrate",
                    name="增量迁移实现",
                    skill="android-to-kmp-migrator-team",
                )
                validate_node = PipelineNode(
                    id="validate",
                    name="代码验证",
                    skill="kmp-test-validator-team",
                )
                task = TaskExecution(
                    id="task-loop",
                    scenario_id="incremental-android-to-kmp",
                    status=TaskStatus.RUNNING,
                    pipeline=Pipeline(nodes=[migrate_node, validate_node]),
                    android_project_path=str(root / "android"),
                    target_project_path=str(root / "target"),
                    assets_output_path=str(output_root),
                )
                service = PipelineService(root / "data")
                service._tasks[task.id] = task
                service._stdout_buffers[task.id] = {
                    migrate_node.id: [],
                    validate_node.id: [],
                }
                runner = ArtifactGateRecoveryRunner(failing_node_id)

                async def run_loop():
                    service._sse_queues[task.id] = {
                        migrate_node.id: asyncio.Queue(),
                        validate_node.id: asyncio.Queue(),
                    }
                    return await service._run_migrate_validate_edge_loop(
                        task.id,
                        task,
                        migrate_node,
                        validate_node,
                        runner,
                        max_rounds=2,
                        prompt_override="",
                    )

                result = asyncio.run(run_loop())
                first_report = MigrateValidateLoopService().load_gap_report(
                    MigrateValidateLoopService.round_root(artifact_root, 1)
                )
                second_state = json.loads(
                    (
                        MigrateValidateLoopService.round_root(artifact_root, 2)
                        / "round-state.json"
                    ).read_text(encoding="utf-8")
                )
                owner_log_name = (
                    "migrate.log"
                    if failing_node_id == "incremental-migrate"
                    else "validate.log"
                )
                first_round_owner_log = (
                    MigrateValidateLoopService.round_root(artifact_root, 1)
                    / owner_log_name
                ).read_text(encoding="utf-8")

                self.assertTrue(result)
                self.assertEqual(TaskStatus.RUNNING, task.status)
                self.assertEqual("NEEDS_MIGRATION_FIX", first_report.verdict)
                self.assertEqual("artifact_contract", first_report.blockingIssues[0].type)
                self.assertEqual("passed", second_state["status"])
                self.assertIn(
                    "queued as recoverable migrate/validate loop issue",
                    first_round_owner_log,
                )

    def test_loop_recovers_invalid_validation_gap_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_root = root / "target/test_pipeline_outputs/task-loop"
            artifact_root = output_root / ".a2c/kmp-migration"
            self._write_required_artifacts(artifact_root)
            migrate_node = PipelineNode(
                id="incremental-migrate",
                name="增量迁移实现",
                skill="android-to-kmp-migrator-team",
            )
            validate_node = PipelineNode(
                id="validate",
                name="代码验证",
                skill="kmp-test-validator-team",
            )
            task = TaskExecution(
                id="task-loop",
                scenario_id="incremental-android-to-kmp",
                status=TaskStatus.RUNNING,
                pipeline=Pipeline(nodes=[migrate_node, validate_node]),
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
                assets_output_path=str(output_root),
            )
            service = PipelineService(root / "data")
            service._tasks[task.id] = task
            service._stdout_buffers[task.id] = {
                migrate_node.id: [],
                validate_node.id: [],
            }
            runner = InvalidGapReportRecoveryRunner()

            async def run_loop():
                service._sse_queues[task.id] = {
                    migrate_node.id: asyncio.Queue(),
                    validate_node.id: asyncio.Queue(),
                }
                return await service._run_migrate_validate_edge_loop(
                    task.id,
                    task,
                    migrate_node,
                    validate_node,
                    runner,
                    max_rounds=2,
                    prompt_override="",
                )

            result = asyncio.run(run_loop())
            first_report = MigrateValidateLoopService().load_gap_report(
                MigrateValidateLoopService.round_root(artifact_root, 1)
            )
            second_state = json.loads(
                (
                    MigrateValidateLoopService.round_root(artifact_root, 2)
                    / "round-state.json"
                ).read_text(encoding="utf-8")
            )

        self.assertTrue(result)
        self.assertEqual(TaskStatus.RUNNING, task.status)
        self.assertEqual("NEEDS_MIGRATION_FIX", first_report.verdict)
        self.assertEqual(
            "validation_report_contract",
            first_report.blockingIssues[0].type,
        )
        self.assertEqual("passed", second_state["status"])
        self.assertEqual(2, runner.calls.count(["incremental-migrate"]))
        self.assertEqual(2, runner.calls.count(["validate"]))

    def test_hap_compilation_failure_reruns_migrate_then_passes(self):
        class PackagingLoopService(PipelineService):
            def __init__(self, data_dir):
                super().__init__(data_dir)
                self.packaging_results = iter([(False, "compileKotlinOhosArm64 failed"), (True, "generated")])

            async def _generate_harmony_hap_package(self, task_id, task, validate_node):
                return next(self.packaging_results)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_root = root / "target" / "test_pipeline_outputs" / "task-loop"
            artifact_root = output_root / ".a2c" / "kmp-migration"
            (root / "target" / "harmonyApp").mkdir(parents=True)
            self._write_required_artifacts(artifact_root)
            migrate_node = PipelineNode(id="incremental-migrate", name="增量迁移实现", skill="android-to-kmp-migrator-team")
            validate_node = PipelineNode(id="validate", name="代码验证", skill="kmp-test-validator-team")
            task = TaskExecution(
                id="task-loop", scenario_id="incremental-android-to-kmp", status=TaskStatus.RUNNING,
                pipeline=Pipeline(nodes=[migrate_node, validate_node]),
                android_project_path=str(root / "android"), target_project_path=str(root / "target"),
                assets_output_path=str(output_root),
            )
            service = PackagingLoopService(root / "data")
            service._tasks[task.id] = task
            service._stdout_buffers[task.id] = {migrate_node.id: [], validate_node.id: []}
            runner = FakeLoopRunner(["PASSED", "PASSED"])

            async def run_loop():
                service._sse_queues[task.id] = {migrate_node.id: asyncio.Queue(), validate_node.id: asyncio.Queue()}
                return await service._run_migrate_validate_edge_loop(
                    task.id, task, migrate_node, validate_node, runner, max_rounds=3, prompt_override=""
                )

            result = asyncio.run(run_loop())
            first_report = MigrateValidateLoopService().load_gap_report(
                MigrateValidateLoopService.round_root(artifact_root, 1)
            )

        self.assertTrue(result)
        self.assertEqual(2, runner.calls.count(["incremental-migrate"]))
        self.assertEqual("NEEDS_MIGRATION_FIX", first_report.verdict)
        self.assertTrue(any(issue.type == "hap_packaging_failure" for issue in first_report.blockingIssues))

    def test_resume_from_validate_failure_prepares_next_loop_round(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_root = root / "target/test_pipeline_outputs/task-loop"
            artifact_root = output_root / ".a2c/kmp-migration"
            round_1 = MigrateValidateLoopService.round_root(artifact_root, 1)
            round_1.mkdir(parents=True)
            (round_1 / "validation_gap_report.json").write_text(
                json.dumps({
                    "round": 1,
                    "verdict": "NEEDS_MIGRATION_FIX",
                    "blockingIssues": [
                        {
                            "id": "CODE-001",
                            "type": "missing_production_binding",
                            "severity": "blocker",
                        },
                        {
                            "id": "DEP-001",
                            "type": "contract_authorized_dependency_blocker",
                            "severity": "blocker",
                        },
                    ],
                }),
                encoding="utf-8",
            )
            analyze_node = PipelineNode(
                id="analyze",
                name="分析",
                status=NodeStatus.COMPLETED,
            )
            migrate_node = PipelineNode(
                id="migrate",
                name="迁移",
                skill="android-to-kmp-migrator-team",
                status=NodeStatus.COMPLETED,
            )
            validate_node = PipelineNode(
                id="validate",
                name="验证",
                skill="kmp-test-validator-team",
                status=NodeStatus.FAILED,
                loop_back_to="migrate",
                max_rounds=3,
                error_message=(
                    "HarmonyOS HAP packaging gate failed: "
                    "module.json5 requestPermissions.reason must match resource pattern"
                ),
            )
            task = TaskExecution(
                id="task-loop",
                scenario_id="full-migration-android-to-kmp-validate-loop",
                status=TaskStatus.FAILED,
                pipeline=Pipeline(nodes=[analyze_node, migrate_node, validate_node]),
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
                assets_output_path=str(output_root),
            )
            service = PipelineService(root / "data")

            resume_nodes = service._prepare_migrate_validate_resume(
                task,
                [validate_node],
            )
            request = json.loads(
                (
                    MigrateValidateLoopService.round_root(artifact_root, 2)
                    / "migration_fix_request.json"
                ).read_text(encoding="utf-8")
            )

        self.assertEqual(["migrate", "validate"], [node.id for node in resume_nodes])
        self.assertEqual(1, service._migrate_validate_resume_round_offsets[task.id])
        self.assertEqual(
            ["CODE-001", "hap-packaging-round-1"],
            [issue["id"] for issue in request["blockingIssues"]],
        )

    def test_resume_interrupted_migrate_reuses_existing_remediation_round(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_root = root / "target/test_pipeline_outputs/task-loop"
            artifact_root = output_root / ".a2c/kmp-migration"
            round_2 = MigrateValidateLoopService.round_root(artifact_root, 2)
            round_2.mkdir(parents=True)
            (round_2 / "migration_fix_request.json").write_text(
                json.dumps({
                    "round": 2,
                    "sourceValidationRound": 1,
                    "blockingIssues": [{"id": "CODE-001", "type": "missing_production_binding"}],
                }),
                encoding="utf-8",
            )
            (round_2 / "round-state.json").write_text(
                json.dumps({"round": 2, "status": "running", "phase": "migrate"}),
                encoding="utf-8",
            )
            analyze_node = PipelineNode(id="analyze", name="分析", status=NodeStatus.COMPLETED)
            migrate_node = PipelineNode(
                id="migrate",
                name="迁移",
                skill="android-to-kmp-migrator-team",
                status=NodeStatus.FAILED,
            )
            validate_node = PipelineNode(
                id="validate",
                name="验证",
                skill="kmp-test-validator-team",
                status=NodeStatus.FAILED,
                loop_back_to="migrate",
                max_rounds=2,
            )
            task = TaskExecution(
                id="task-loop",
                scenario_id="full-migration-android-to-kmp-validate-loop",
                status=TaskStatus.FAILED,
                pipeline=Pipeline(nodes=[analyze_node, migrate_node, validate_node]),
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
                assets_output_path=str(output_root),
            )
            service = PipelineService(root / "data")

            resume_nodes = service._prepare_migrate_validate_resume(
                task,
                [migrate_node, validate_node],
            )

        self.assertEqual(["migrate", "validate"], [node.id for node in resume_nodes])
        self.assertEqual(1, service._migrate_validate_resume_round_offsets[task.id])

    def test_resumed_loop_preserves_configured_total_round_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_root = root / "target/test_pipeline_outputs/task-loop"
            artifact_root = output_root / ".a2c/kmp-migration"
            self._write_required_artifacts(artifact_root)
            migrate_node = PipelineNode(
                id="incremental-migrate",
                name="迁移",
                skill="android-to-kmp-migrator-team",
                max_rounds=2,
            )
            validate_node = PipelineNode(
                id="validate",
                name="验证",
                skill="kmp-test-validator-team",
                loop_back_to="incremental-migrate",
                max_rounds=2,
            )
            task = TaskExecution(
                id="task-loop",
                scenario_id="full-migration-android-to-kmp-validate-loop",
                status=TaskStatus.RUNNING,
                pipeline=Pipeline(nodes=[migrate_node, validate_node]),
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
                assets_output_path=str(output_root),
            )
            service = PipelineService(root / "data")
            service._tasks[task.id] = task
            service._stdout_buffers[task.id] = {"incremental-migrate": [], "validate": []}
            service._sse_queues[task.id] = {
                "incremental-migrate": asyncio.Queue(),
                "validate": asyncio.Queue(),
            }
            runner = FakeLoopRunner(["PASSED"])
            runner.validation_round = 1

            result = asyncio.run(service._run_migrate_validate_edge_loop(
                task.id,
                task,
                migrate_node,
                validate_node,
                runner,
                max_rounds=1,
                prompt_override="",
                round_offset=1,
            ))

        self.assertTrue(result)
        self.assertEqual(2, migrate_node.max_rounds)
        self.assertEqual(2, validate_node.max_rounds)
        validate_prompt = next(prompt for node_id, prompt in runner.prompts if node_id == "validate")
        self.assertIn("artifact round 2", validate_prompt)

    def test_hap_environment_failure_defers_without_consuming_fix_round(self):
        class PackagingLoopService(PipelineService):
            async def _generate_harmony_hap_package(self, task_id, task, validate_node):
                return False, "missing hvigorw.js: /Applications/DevEco-Studio.app/hvigorw.js"

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_root = root / "target" / "test_pipeline_outputs" / "task-loop"
            artifact_root = output_root / ".a2c" / "kmp-migration"
            (root / "target" / "harmonyApp").mkdir(parents=True)
            self._write_required_artifacts(artifact_root)
            migrate_node = PipelineNode(
                id="incremental-migrate",
                name="增量迁移实现",
                skill="android-to-kmp-migrator-team",
            )
            validate_node = PipelineNode(
                id="validate",
                name="代码验证",
                skill="kmp-test-validator-team",
            )
            task = TaskExecution(
                id="task-loop",
                scenario_id="incremental-android-to-kmp",
                status=TaskStatus.RUNNING,
                pipeline=Pipeline(nodes=[migrate_node, validate_node]),
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
                assets_output_path=str(output_root),
            )
            service = PackagingLoopService(root / "data")
            service._tasks[task.id] = task
            service._stdout_buffers[task.id] = {
                migrate_node.id: [],
                validate_node.id: [],
            }
            runner = FakeLoopRunner(["PASSED"])

            async def run_loop():
                service._sse_queues[task.id] = {
                    migrate_node.id: asyncio.Queue(),
                    validate_node.id: asyncio.Queue(),
                }
                return await service._run_migrate_validate_edge_loop(
                    task.id,
                    task,
                    migrate_node,
                    validate_node,
                    runner,
                    max_rounds=3,
                    prompt_override="",
                )

            result = asyncio.run(run_loop())
            report = MigrateValidateLoopService().load_gap_report(
                MigrateValidateLoopService.round_root(artifact_root, 1)
            )
            fix_request_exists = (
                MigrateValidateLoopService.round_root(artifact_root, 2)
                / "migration_fix_request.json"
            ).exists()
            round_state = json.loads(
                (
                    MigrateValidateLoopService.round_root(artifact_root, 1)
                    / "round-state.json"
                ).read_text(encoding="utf-8")
            )

        self.assertTrue(result)
        self.assertEqual("BLOCKED", report.verdict)
        self.assertEqual("completed_with_unverified_runtime", round_state["status"])
        self.assertEqual("complete_with_unverified_runtime", round_state["action"])
        self.assertEqual(TaskStatus.RUNNING, task.status)
        self.assertEqual(1, runner.calls.count(["incremental-migrate"]))
        self.assertFalse(fix_request_exists)

    def test_report_only_remediation_cannot_close_code_owned_gap(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_root = root / "target/test_pipeline_outputs/task-loop"
            artifact_root = output_root / ".a2c/kmp-migration"
            self._write_required_artifacts(artifact_root)
            migrate_node = PipelineNode(
                id="incremental-migrate",
                name="增量迁移实现",
                skill="android-to-kmp-migrator-team",
            )
            validate_node = PipelineNode(
                id="validate",
                name="代码验证",
                skill="kmp-test-validator-team",
            )
            task = TaskExecution(
                id="task-loop",
                scenario_id="incremental-android-to-kmp",
                status=TaskStatus.RUNNING,
                pipeline=Pipeline(nodes=[migrate_node, validate_node]),
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
                assets_output_path=str(output_root),
            )
            service = PipelineService(root / "data")
            service._tasks[task.id] = task
            service._stdout_buffers[task.id] = {
                migrate_node.id: [],
                validate_node.id: [],
            }
            runner = FakeLoopRunner(
                ["NEEDS_MIGRATION_FIX", "PASSED"],
                change_production_each_run=False,
            )

            async def run_loop():
                service._sse_queues[task.id] = {
                    migrate_node.id: asyncio.Queue(),
                    validate_node.id: asyncio.Queue(),
                }
                return await service._run_migrate_validate_edge_loop(
                    task.id,
                    task,
                    migrate_node,
                    validate_node,
                    runner,
                    max_rounds=2,
                    prompt_override="",
                )

            result = asyncio.run(run_loop())
            round_2 = MigrateValidateLoopService.round_root(artifact_root, 2)
            report = MigrateValidateLoopService().load_gap_report(round_2)
            code_change_evidence = json.loads(
                (round_2 / "code_change_evidence.json").read_text(encoding="utf-8")
            )
            round_state = json.loads(
                (round_2 / "round-state.json").read_text(encoding="utf-8")
            )

        self.assertTrue(result)
        self.assertIn(
            "no_production_code_change",
            {issue.type for issue in report.blockingIssues},
        )
        self.assertEqual([], code_change_evidence["changedProductionSources"])
        self.assertEqual("completed_with_remaining_gaps", round_state["status"])

    def test_validate_gap_completes_partial_when_rounds_exhausted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_root = root / "target" / "test_pipeline_outputs" / "task-loop"
            artifact_root = output_root / ".a2c" / "kmp-migration"
            self._write_required_artifacts(artifact_root)
            migrate_node = PipelineNode(id="incremental-migrate", name="增量迁移实现", skill="android-to-kmp-migrator-team")
            validate_node = PipelineNode(id="validate", name="代码验证", skill="kmp-test-validator-team")
            task = TaskExecution(
                id="task-loop",
                scenario_id="incremental-android-to-kmp",
                status=TaskStatus.RUNNING,
                pipeline=Pipeline(nodes=[migrate_node, validate_node]),
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
                assets_output_path=str(output_root),
            )
            service = PipelineService(root / "data")
            service._tasks[task.id] = task
            service._stdout_buffers[task.id] = {migrate_node.id: [], validate_node.id: []}
            runner = FakeLoopRunner(["NEEDS_MIGRATION_FIX", "NEEDS_MIGRATION_FIX"])

            async def run_loop():
                service._sse_queues[task.id] = {
                    migrate_node.id: asyncio.Queue(),
                    validate_node.id: asyncio.Queue(),
                }
                return await service._run_migrate_validate_edge_loop(
                    task.id,
                    task,
                    migrate_node,
                    validate_node,
                    runner,
                    max_rounds=2,
                    prompt_override="",
                )

            result = asyncio.run(run_loop())
            round_state = json.loads(
                (
                    MigrateValidateLoopService.round_root(artifact_root, 2)
                    / "round-state.json"
                ).read_text(encoding="utf-8")
            )

        self.assertTrue(result)
        self.assertEqual(NodeStatus.COMPLETED, validate_node.status)
        self.assertEqual(TaskStatus.RUNNING, task.status)
        self.assertEqual("completed_with_remaining_gaps", round_state["status"])
        self.assertEqual("complete_partial", round_state["action"])

    def test_test_design_runs_concurrently_with_migrate_validate_loop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_root = root / "target" / "test_pipeline_outputs" / "task-loop"
            artifact_root = output_root / ".a2c" / "kmp-migration"
            self._write_required_artifacts(artifact_root)
            nodes = [
                PipelineNode(id="scope-bind", name="功能范围选择与源码绑定"),
                PipelineNode(
                    id="diff-analyze",
                    name="差异分析",
                    skill="android-project-analyst-team",
                    depends_on=["scope-bind"],
                ),
                PipelineNode(
                    id="incremental-migrate",
                    name="增量迁移实现",
                    skill="android-to-kmp-migrator-team",
                    depends_on=["diff-analyze"],
                ),
                PipelineNode(
                    id="validate",
                    name="代码验证",
                    skill="kmp-test-validator-team",
                    depends_on=["incremental-migrate"],
                    loop_back_to="incremental-migrate",
                    max_rounds=3,
                ),
                PipelineNode(
                    id="test-design",
                    name="测试用例生成",
                    skill="testcase-gen",
                    depends_on=["diff-analyze"],
                ),
            ]
            task = TaskExecution(
                id="task-loop",
                scenario_id="incremental-android-to-kmp",
                status=TaskStatus.RUNNING,
                pipeline=Pipeline(nodes=nodes),
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
                assets_output_path=str(output_root),
            )
            service = PipelineService(root / "data")
            service._tasks[task.id] = task

            async def pass_gate(*args, **kwargs):
                return True

            async def noop(*args, **kwargs):
                return None

            service._enforce_harmony_hap_packaging_gate = pass_gate
            service._enforce_benchmark_artifact_gate = noop
            fake_runner = ConcurrentPipelineRunner()
            original_runner = pipeline_service_module.AgentRunner
            pipeline_service_module.AgentRunner = lambda *args, **kwargs: fake_runner
            try:
                asyncio.run(service._run_pipeline_e2e(task.id))
            finally:
                pipeline_service_module.AgentRunner = original_runner

            call_ids = fake_runner.calls

        self.assertIn(["test-design"], call_ids)
        self.assertTrue(fake_runner.branches_overlapped, call_ids)
        self.assertEqual(1, call_ids.count(["test-design"]))
        self.assertEqual(2, call_ids.count(["incremental-migrate"]))
        self.assertEqual(2, call_ids.count(["validate"]))


if __name__ == "__main__":
    unittest.main()
