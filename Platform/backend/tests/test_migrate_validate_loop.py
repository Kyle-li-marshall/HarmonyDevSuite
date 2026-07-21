from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import Pipeline, TaskExecution
from services.migrate_validate_loop import (
    MigrateValidateLoopService,
    ValidationGapIssue,
    ValidationGapReport,
    ValidationGapReportInvalid,
    ValidationGapReportMissing,
)


class MigrateValidateLoopServiceTests(unittest.TestCase):
    def test_failure_report_lists_completed_partial_and_persistent_blockers(self):
        with tempfile.TemporaryDirectory() as tmp:
            artifact_root = Path(tmp) / ".a2c" / "kmp-migration"
            artifact_root.mkdir(parents=True)
            (artifact_root / "migration_contract.json").write_text(
                json.dumps({"acceptanceItems": [{"id": "AC-1"}, {"id": "AC-2"}, {"id": "AC-3"}]}),
                encoding="utf-8",
            )
            (artifact_root / "implementation_ledger.json").write_text(
                json.dumps({
                    "entries": [
                        {
                            "acceptanceId": "AC-1",
                            "sliceId": "feed",
                            "status": "implemented",
                            "targets": [{"file": "FeedScreen.kt"}],
                            "productionWiring": {"binding": "FeedRepository->KtorFeedRepository"},
                        },
                        {"acceptanceId": "AC-2", "sliceId": "settings", "status": "partial"},
                        {
                            "acceptanceId": "AC-3",
                            "sliceId": "rtc",
                            "status": "blocked",
                            "reason": "Harmony WebRTC production binding unavailable",
                        },
                    ],
                }),
                encoding="utf-8",
            )
            (artifact_root / "validation_result.json").write_text(
                json.dumps({"finalStatus": "FAIL", "checks": [], "acceptanceResults": []}),
                encoding="utf-8",
            )
            for round_num in (1, 2):
                round_root = MigrateValidateLoopService.round_root(artifact_root, round_num)
                round_root.mkdir(parents=True)
                (round_root / "round-state.json").write_text(
                    json.dumps({"status": "failed", "phase": "validate", "error": "gap remains"}),
                    encoding="utf-8",
                )
                (round_root / "validation_gap_report.json").write_text(
                    json.dumps({
                        "round": round_num,
                        "verdict": "NEEDS_MIGRATION_FIX",
                        "blockingIssues": [{
                            "id": "UI-001",
                            "type": "ui_mismatch",
                            "severity": "blocker",
                            "actual": "Toolbar actions are missing",
                        }],
                    }),
                    encoding="utf-8",
                )
            reports_root = artifact_root / "reports"
            reports_root.mkdir()
            (reports_root / "migration-report.md").write_text("# Agent migration detail\n", encoding="utf-8")
            task = TaskExecution(
                id="task-report",
                scenario_id="full-migration-android-to-kmp",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(Path(tmp) / "android"),
                target_project_path=str(Path(tmp) / "target"),
                report_language="zh",
            )

            service = MigrateValidateLoopService("zh")
            report_path = service.write_failure_migration_report(task, artifact_root, "remediation exhausted")
            service.write_failure_migration_report(task, artifact_root, "remediation exhausted")
            markdown = report_path.read_text(encoding="utf-8")

        self.assertIn("# 迁移状态报告（失败交接）", markdown)
        self.assertIn("AC-1", markdown)
        self.assertIn("FeedRepository->KtorFeedRepository", markdown)
        self.assertIn("AC-2", markdown)
        self.assertIn("Harmony WebRTC production binding unavailable", markdown)
        self.assertIn("UI-001", markdown)
        self.assertIn("| 1, 2 |", markdown)
        self.assertIn("# Agent migration detail", markdown)
        self.assertEqual(1, markdown.count("## 迁移阶段原始明细"))

    def test_required_phase_artifacts_are_only_the_three_canonical_fact_sources(self):
        self.assertEqual(
            {
                "migration_contract": ["migration_contract.json"],
                "implementation_ledger": ["implementation_ledger.json"],
                "validation_result": ["validation_result.json"],
            },
            MigrateValidateLoopService.REQUIRED_PHASE_ARTIFACTS,
        )

    def test_missing_gap_report_returns_missing_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = MigrateValidateLoopService()
            with self.assertRaises(ValidationGapReportMissing):
                service.load_gap_report(Path(tmp))

    def test_invalid_gap_report_returns_invalid_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            round_root = Path(tmp)
            (round_root / "validation_gap_report.json").write_text("{not-json", encoding="utf-8")

            with self.assertRaises(ValidationGapReportInvalid):
                MigrateValidateLoopService().load_gap_report(round_root)

    def test_loads_valid_gap_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            round_root = Path(tmp)
            (round_root / "validation_gap_report.json").write_text(
                json.dumps({
                    "schemaVersion": 1,
                    "taskId": "task-a",
                    "round": 1,
                    "verdict": "NEEDS_MIGRATION_FIX",
                    "blockingIssues": [
                        {"id": "UI-001", "type": "ui_mismatch", "severity": "blocker"}
                    ],
                }),
                encoding="utf-8",
            )

            report = MigrateValidateLoopService().load_gap_report(round_root)

        self.assertEqual("NEEDS_MIGRATION_FIX", report.verdict)
        self.assertEqual("UI-001", report.blockingIssues[0].id)

    def test_loads_agent_gap_report_with_string_summary_and_extra_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            round_root = Path(tmp)
            (round_root / "validation_gap_report.json").write_text(
                json.dumps({
                    "schemaVersion": "1.0",
                    "taskId": "task-a",
                    "round": 1,
                    "verdict": "PASSED",
                    "summary": "All feature leaves, build, tests, and HAP packaging pass.",
                    "buildResults": {
                        "commonMetadataCompile": "PASSED",
                        "hapPackaging": "PASSED",
                    },
                    "featureParityChecks": [
                        {"featureKey": "feed-show-watched", "status": "PASS"}
                    ],
                    "blockingIssues": [],
                }),
                encoding="utf-8",
            )

            report = MigrateValidateLoopService().load_gap_report(round_root)

        self.assertEqual("PASSED", report.verdict)
        self.assertEqual("All feature leaves, build, tests, and HAP packaging pass.", report.summary)
        dumped = report.model_dump()
        self.assertEqual("PASSED", dumped["buildResults"]["hapPackaging"])
        self.assertEqual("feed-show-watched", dumped["featureParityChecks"][0]["featureKey"])

    def test_loads_agent_gap_report_with_string_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            round_root = Path(tmp)
            (round_root / "validation_gap_report.json").write_text(
                json.dumps({
                    "round": 1,
                    "scope": "设置 > 完成 (reCAPTCHA Done action / menu_item_done)",
                    "verdict": "PASSED",
                    "summary": "Scoped fast validation passed.",
                    "blockingIssues": [],
                }),
                encoding="utf-8",
            )

            report = MigrateValidateLoopService().load_gap_report(round_root)

        self.assertEqual("PASSED", report.verdict)
        self.assertEqual(
            {"description": "设置 > 完成 (reCAPTCHA Done action / menu_item_done)"},
            report.scope,
        )

    def test_loads_multiple_validation_log_artifact_refs(self):
        with tempfile.TemporaryDirectory() as tmp:
            round_root = Path(tmp)
            (round_root / "validation_gap_report.json").write_text(
                json.dumps({
                    "round": 1,
                    "verdict": "PASSED",
                    "blockingIssues": [],
                    "artifactRefs": {
                        "contract": "migration_contract.json",
                        "validateLogs": ["compile.log", "tests.log", "hap.log"],
                    },
                }),
                encoding="utf-8",
            )

            service = MigrateValidateLoopService()
            report = service.load_gap_report(round_root)
            markdown = service.render_gap_report_markdown(report)

        self.assertEqual("migration_contract.json", report.artifactRefs["contract"])
        self.assertEqual(
            ["compile.log", "tests.log", "hap.log"],
            report.artifactRefs["validateLogs"],
        )
        self.assertIn("  - `compile.log`", markdown)
        self.assertIn("  - `hap.log`", markdown)

    def test_normalizes_string_accepted_differences_from_agent_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            round_root = Path(tmp)
            (round_root / "validation_gap_report.json").write_text(
                json.dumps({
                    "round": 1,
                    "verdict": "PASSED",
                    "acceptedDifferences": [
                        "OHOS applyAppLocale is a documented no-op",
                        {"description": "Player reset is out of scope", "status": "accepted"},
                    ],
                }),
                encoding="utf-8",
            )

            report = MigrateValidateLoopService().load_gap_report(round_root)

        self.assertEqual(
            {"description": "OHOS applyAppLocale is a documented no-op"},
            report.acceptedDifferences[0],
        )
        self.assertEqual("accepted", report.acceptedDifferences[1]["status"])

    def test_loads_agent_gap_report_with_scalar_issue_array_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            round_root = Path(tmp)
            (round_root / "validation_gap_report.json").write_text(
                json.dumps({
                    "round": 1,
                    "verdict": "BLOCKED",
                    "blockingIssues": [
                        {
                            "id": "BLK-001",
                            "type": "environment",
                            "severity": "medium",
                            "suggestedFixScope": "Reconfigure signing config.",
                            "rerunRequired": False,
                        }
                    ],
                }),
                encoding="utf-8",
            )

            report = MigrateValidateLoopService().load_gap_report(round_root)

        self.assertEqual(["Reconfigure signing config."], report.blockingIssues[0].suggestedFixScope)
        self.assertEqual([], report.blockingIssues[0].rerunRequired)

    def test_legacy_gap_summary_becomes_non_empty_fix_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            artifact_root = Path(tmp)
            round_root = MigrateValidateLoopService.round_root(artifact_root, 1)
            round_root.mkdir(parents=True)
            (round_root / "validation_gap_report.json").write_text(
                json.dumps({
                    "round": 1,
                    "verdict": "NEEDS_MIGRATION_FIX",
                    "gapSummary": [
                        {
                            "gapId": "BLK-001",
                            "severity": "critical",
                            "acceptanceIds": ["AC-002"],
                            "responsibleLayer": "data/domain",
                            "userImpact": "OHOS repository always returns 404.",
                        },
                        {
                            "gapId": "BLK-002",
                            "severity": "medium",
                            "responsibleLayer": "environment",
                            "userImpact": "DevEco Studio is unavailable.",
                        },
                    ],
                }),
                encoding="utf-8",
            )

            service = MigrateValidateLoopService()
            report = service.load_gap_report(round_root)
            request_path = service.write_fix_request(
                report,
                MigrateValidateLoopService.round_root(artifact_root, 2),
            )
            request = json.loads(request_path.read_text(encoding="utf-8"))

        self.assertEqual(["BLK-001"], [item["id"] for item in request["blockingIssues"]])
        self.assertEqual("environment_prerequisite", report.blockingIssues[1].type)

    def test_gaps_alias_continues_loop_and_excludes_external_blockers_from_fix_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            artifact_root = Path(tmp)
            round_root = MigrateValidateLoopService.round_root(artifact_root, 1)
            round_root.mkdir(parents=True)
            (round_root / "validation_gap_report.json").write_text(
                json.dumps({
                    "round": 1,
                    "verdict": "NEEDS_MIGRATION_FIX",
                    "gaps": [
                        {
                            "id": "CODE-001",
                            "type": "missing_production_binding",
                            "severity": "high",
                            "contractRef": "platformCapabilityDecisions:audio",
                            "targetRef": [
                                "composeApp/src/ohosMain/kotlin/AudioCapturer.ohos.kt",
                                "composeApp/src/ohosMain/kotlin/AudioRenderer.ohos.kt",
                            ],
                            "actual": "The OHOS actual only flips local state.",
                            "suggestedFixScope": [
                                "composeApp/src/ohosMain/kotlin/AudioCapturer.ohos.kt",
                            ],
                            "rerunRequired": ["incremental-migrate", "validate"],
                        },
                        {
                            "id": "ENV-001",
                            "type": "environment_blocker",
                            "severity": "blocker",
                            "actual": "No HarmonyOS device is connected.",
                            "rerunRequired": ["validate"],
                        },
                        {
                            "id": "DEP-001",
                            "type": "external_dependency_blocker",
                            "severity": "blocker",
                            "actual": "A HarmonyOS WebRTC implementation is unavailable.",
                            "rerunRequired": [],
                        },
                    ],
                }),
                encoding="utf-8",
            )

            service = MigrateValidateLoopService()
            report = service.load_gap_report(round_root)
            decision = service.decide(report, round_num=1, max_rounds=3)
            request_path = service.write_fix_request(
                report,
                MigrateValidateLoopService.round_root(artifact_root, 2),
            )
            request = json.loads(request_path.read_text(encoding="utf-8"))

        self.assertEqual("NEEDS_MIGRATION_FIX", report.verdict)
        self.assertEqual(
            ["CODE-001", "ENV-001", "DEP-001"],
            [issue.id for issue in report.blockingIssues],
        )
        self.assertEqual("rerun_migrate", decision.action)
        self.assertEqual(
            ["CODE-001"],
            [issue["id"] for issue in request["blockingIssues"]],
        )
        self.assertNotIn("gaps", report.model_dump())

    def test_needs_fix_without_actionable_issues_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            round_root = MigrateValidateLoopService.round_root(Path(tmp), 1)
            round_root.mkdir(parents=True)
            (round_root / "validation_gap_report.json").write_text(
                json.dumps({
                    "round": 1,
                    "verdict": "NEEDS_MIGRATION_FIX",
                    "blockingIssues": [],
                }),
                encoding="utf-8",
            )

            with self.assertRaises(ValidationGapReportInvalid):
                MigrateValidateLoopService().load_gap_report(round_root)

    def test_environment_only_needs_fix_completes_with_unverified_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            round_root = MigrateValidateLoopService.round_root(Path(tmp), 1)
            round_root.mkdir(parents=True)
            (round_root / "validation_gap_report.json").write_text(
                json.dumps({
                    "round": 1,
                    "verdict": "NEEDS_MIGRATION_FIX",
                    "blockingIssues": [{
                        "id": "ENV-001",
                        "type": "environment",
                        "severity": "blocker",
                        "evidence": "missing hvigorw.js",
                    }],
                }),
                encoding="utf-8",
            )

            report = MigrateValidateLoopService().load_gap_report(round_root)
            decision = MigrateValidateLoopService().decide(
                report, round_num=1, max_rounds=3
            )

        self.assertEqual("BLOCKED", report.verdict)
        self.assertEqual("continue", decision.action)
        self.assertIn("completed_with_unverified_runtime", decision.reason)

    def test_blocked_report_with_code_owned_issue_becomes_repairable(self):
        with tempfile.TemporaryDirectory() as tmp:
            round_root = MigrateValidateLoopService.round_root(Path(tmp), 1)
            round_root.mkdir(parents=True)
            (round_root / "validation_gap_report.json").write_text(
                json.dumps({
                    "round": 1,
                    "verdict": "BLOCKED",
                    "blockingIssues": [
                        {
                            "id": "ENV-001",
                            "type": "environment",
                            "severity": "blocker",
                            "evidence": "No Harmony device",
                        },
                        {
                            "id": "LOGIC-001",
                            "type": "logic_mismatch",
                            "severity": "blocker",
                            "evidence": "Connect discards URL and token",
                        },
                    ],
                }),
                encoding="utf-8",
            )

            service = MigrateValidateLoopService()
            report = service.load_gap_report(round_root)
            decision = service.decide(report, round_num=1, max_rounds=3)

        self.assertEqual("NEEDS_MIGRATION_FIX", report.verdict)
        self.assertEqual("rerun_migrate", decision.action)

    def test_write_gap_report_artifacts_writes_json_for_ai_and_markdown_for_humans(self):
        with tempfile.TemporaryDirectory() as tmp:
            round_root = Path(tmp)
            report = ValidationGapReport(
                taskId="task-a",
                round=2,
                verdict="NEEDS_MIGRATION_FIX",
                summary="Scoped validation found one migration gap.",
                blockingIssues=[
                    ValidationGapIssue(
                        id="UI-001",
                        type="ui_mismatch",
                        severity="blocker",
                        targetRef="composeApp/src/commonMain/kotlin/SearchScreen.kt",
                        evidence="Search toolbar does not strip rich text spans.",
                        expected="Plain text query",
                        actual="Annotated input retained",
                        rerunRequired=["incremental-migrate", "validate"],
                    )
                ],
            )
            report = report.model_copy(update={
                "buildResults": {
                    "commonMetadataCompile": "PASSED",
                    "hapPackaging": "PASSED",
                },
            })

            json_path, md_path = MigrateValidateLoopService().write_gap_report_artifacts(report, round_root)

            json_data = json.loads(json_path.read_text(encoding="utf-8"))
            markdown = md_path.read_text(encoding="utf-8")

        self.assertEqual("NEEDS_MIGRATION_FIX", json_data["verdict"])
        self.assertIn("# Validation Gap Report", markdown)
        self.assertIn("NEEDS_MIGRATION_FIX", markdown)
        self.assertIn("Scoped validation found one migration gap.", markdown)
        self.assertIn("UI-001", markdown)
        self.assertIn("hapPackaging", markdown)

    def test_decide_passed_continues(self):
        report = ValidationGapReport(verdict="PASSED")
        decision = MigrateValidateLoopService().decide(report, round_num=1, max_rounds=3)

        self.assertEqual("continue", decision.action)

    def test_production_snapshot_ignores_tests_and_detects_source_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            production = target / "composeApp/src/commonMain/kotlin/Feature.kt"
            test = target / "composeApp/src/commonTest/kotlin/FeatureTest.kt"
            production.parent.mkdir(parents=True)
            test.parent.mkdir(parents=True)
            production.write_text("class Feature", encoding="utf-8")
            test.write_text("class FeatureTest", encoding="utf-8")

            before = MigrateValidateLoopService.production_source_snapshot(target)
            production.write_text("class Feature { fun connect() = Unit }", encoding="utf-8")
            test.write_text("class FeatureTest { fun updated() = Unit }", encoding="utf-8")
            after = MigrateValidateLoopService.production_source_snapshot(target)

        self.assertEqual(
            ["composeApp/src/commonMain/kotlin/Feature.kt"],
            MigrateValidateLoopService.changed_production_sources(before, after),
        )

    def test_fix_request_requires_production_change_for_logic_not_report_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            logic_request = root / "logic.json"
            logic_request.write_text(
                json.dumps({
                    "blockingIssues": [{
                        "id": "LOGIC-001",
                        "type": "logic_mismatch",
                        "severity": "blocker",
                    }]
                }),
                encoding="utf-8",
            )
            report_request = root / "report.json"
            report_request.write_text(
                json.dumps({
                    "blockingIssues": [{
                        "id": "REPORT-001",
                        "type": "report_target_mismatch",
                        "severity": "blocker",
                    }]
                }),
                encoding="utf-8",
            )

            self.assertTrue(
                MigrateValidateLoopService.fix_request_requires_production_change(logic_request)
            )
            self.assertFalse(
                MigrateValidateLoopService.fix_request_requires_production_change(report_request)
            )

    def test_needs_fix_before_max_round_reruns_migrate(self):
        report = ValidationGapReport(
            verdict="NEEDS_MIGRATION_FIX",
            blockingIssues=[ValidationGapIssue(id="UI-001", type="ui_mismatch", severity="blocker")],
        )
        decision = MigrateValidateLoopService().decide(report, round_num=1, max_rounds=3)

        self.assertEqual("rerun_migrate", decision.action)

    def test_needs_fix_at_max_round_completes_partial(self):
        report = ValidationGapReport(
            verdict="NEEDS_MIGRATION_FIX",
            blockingIssues=[ValidationGapIssue(id="LOGIC-001", type="logic_mismatch", severity="blocker")],
        )
        decision = MigrateValidateLoopService().decide(report, round_num=3, max_rounds=3)

        self.assertEqual("complete_partial", decision.action)
        self.assertIn("remediation_exhausted", decision.reason)

    def test_fix_request_normalizes_platform_route_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            round_root = Path(tmp) / "round-2"
            report = ValidationGapReport(
                round=1,
                verdict="NEEDS_MIGRATION_FIX",
                blockingIssues=[ValidationGapIssue(
                    id="CAMERA-ROUTE",
                    type="ohos_capi_route_not_closed",
                    severity="high",
                    contractRef=(
                        "platformCapabilityDecisions pcd-camera-capture "
                        "selectedRoute=ohos_capi"
                    ),
                    expected="Re-route the selected route to arkts_bridge",
                    suggestedFixScope=[
                        "migration_contract.json (pcd-camera-capture selectedRoute)",
                        "harmonyApp/entry/src/main/ets/pages/Index.ets",
                    ],
                )],
            )

            request_path = MigrateValidateLoopService().write_fix_request(
                report, round_root
            )
            request = json.loads(request_path.read_text(encoding="utf-8"))

        self.assertEqual(
            "contract_route_revision_required",
            request["blockingIssues"][0]["type"],
        )
        self.assertEqual(
            "contract target-route reconciliation",
            request["blockingIssues"][0]["responsibleLayer"],
        )

    def test_missing_phase_contracts_become_blockers(self):
        with tempfile.TemporaryDirectory() as tmp:
            blockers = MigrateValidateLoopService().required_phase_artifact_blockers(Path(tmp))

        ids = {issue.id for issue in blockers}
        self.assertEqual({
            "missing-migration-contract",
            "missing-implementation-ledger",
            "missing-validation-result",
        }, ids)

    def test_required_phase_contracts_pass_when_files_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            artifact_root = Path(tmp)
            for candidates in MigrateValidateLoopService.REQUIRED_PHASE_ARTIFACTS.values():
                path = artifact_root / candidates[0]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("{}" if path.suffix == ".json" else "ok", encoding="utf-8")

            blockers = MigrateValidateLoopService().required_phase_artifact_blockers(artifact_root)

        self.assertEqual([], blockers)

    def test_deterministic_blockers_detect_missing_artifact_refs_and_target_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifact_root = root / "out" / ".a2c" / "kmp-migration"
            artifact_root.mkdir(parents=True)
            task = TaskExecution(
                id="task-a",
                scenario_id="incremental-android-to-kmp",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
            )
            report = ValidationGapReport(
                verdict="PASSED",
                artifactRefs={"uiTree": "missing-ui-tree.json"},
                blockingIssues=[
                    ValidationGapIssue(
                        id="REPORT-001",
                        type="report_target_mismatch",
                        severity="blocker",
                        targetRef="composeApp/src/commonMain/kotlin/Missing.kt",
                    )
                ],
            )

            blockers = MigrateValidateLoopService().deterministic_blockers(task, artifact_root, report)

        blocker_types = {issue.type for issue in blockers}
        self.assertIn("missing_contract", blocker_types)
        self.assertIn("report_target_mismatch", blocker_types)

    def test_deterministic_blockers_detect_placeholder_logic_and_missing_resources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_root = root / "target"
            source_file = target_root / "composeApp" / "src" / "commonMain" / "kotlin" / "FeedRepository.kt"
            source_file.parent.mkdir(parents=True)
            source_file.write_text("class StubRepository { fun items() = emptyList<String>() }", encoding="utf-8")
            artifact_root = root / "out" / ".a2c" / "kmp-migration"
            phase2 = artifact_root / "nodes" / "phase2"
            phase2.mkdir(parents=True)
            (phase2 / "logic_fill_status.json").write_text('{"status":"PARTIAL"}', encoding="utf-8")
            (phase2 / "resource_fill_status.json").write_text(
                '{"missing_resources":[{"name":"ic_filter"}]}',
                encoding="utf-8",
            )
            task = TaskExecution(
                id="task-a",
                scenario_id="incremental-android-to-kmp",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(root / "android"),
                target_project_path=str(target_root),
            )

            blockers = MigrateValidateLoopService().deterministic_blockers(
                task,
                artifact_root,
                ValidationGapReport(verdict="PASSED"),
            )

        blocker_types = {issue.type for issue in blockers}
        self.assertIn("placeholder_data", blocker_types)
        self.assertIn("logic_incomplete", blocker_types)
        self.assertIn("missing_resource", blocker_types)

    def test_deterministic_blockers_detect_noop_and_boolean_only_capabilities(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_root = root / "target"
            capability = target_root / "composeApp/src/ohosMain/kotlin/AudioCapability.kt"
            capability.parent.mkdir(parents=True)
            capability.write_text(
                "\n".join([
                    "object RpcTransport { object Noop }",
                    "class AudioCapability {",
                    "  var microphoneEnabled = false",
                    "  fun setMicrophoneEnabled(enabled: Boolean) { microphoneEnabled = enabled }",
                    "}",
                ]),
                encoding="utf-8",
            )
            artifact_root = root / "out/.a2c/kmp-migration"
            artifact_root.mkdir(parents=True)
            task = TaskExecution(
                id="task-a",
                scenario_id="full-migration-android-to-kmp-validate-loop",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(root / "android"),
                target_project_path=str(target_root),
            )

            blockers = MigrateValidateLoopService().deterministic_blockers(
                task,
                artifact_root,
                ValidationGapReport(verdict="PASSED"),
            )

        placeholder = next(item for item in blockers if item.type == "placeholder_data")
        self.assertIn("AudioCapability.kt", placeholder.evidence)

    def test_deterministic_blockers_reject_implemented_ledger_entry_with_missing_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_root = root / "target"
            target_root.mkdir()
            artifact_root = root / "out" / ".a2c" / "kmp-migration"
            artifact_root.mkdir(parents=True)
            (artifact_root / "implementation_ledger.json").write_text(
                json.dumps({
                    "entries": [{
                        "acceptanceId": "AC-001",
                        "status": "implemented",
                        "targets": [{"file": "composeApp/src/commonMain/Missing.kt"}],
                    }],
                }),
                encoding="utf-8",
            )
            task = TaskExecution(
                id="task-a",
                scenario_id="incremental-android-to-kmp",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(root / "android"),
                target_project_path=str(target_root),
            )

            blockers = MigrateValidateLoopService().deterministic_blockers(
                task,
                artifact_root,
                ValidationGapReport(verdict="PASSED"),
            )

        issue = next(
            item for item in blockers
            if item.type == "ledger_evidence_mismatch"
        )
        self.assertEqual("AC-001", issue.contractRef)
        self.assertIn("Missing.kt", issue.targetRef)

    def test_deterministic_blockers_detect_fixed_404_repository_response(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_root = root / "target"
            repository = (
                target_root
                / "composeApp/src/ohosMain/kotlin/example/WeatherRepository.ohos.kt"
            )
            repository.parent.mkdir(parents=True)
            repository.write_text(
                "\n".join([
                    "class WeatherRepository {",
                    "  suspend fun load(): WeatherResponse {",
                    '    return WeatherResponse(code = "404")',
                    "  }",
                    "}",
                ]),
                encoding="utf-8",
            )
            artifact_root = root / "out" / ".a2c" / "kmp-migration"
            artifact_root.mkdir(parents=True)
            (artifact_root / "implementation_ledger.json").write_text(
                json.dumps({
                    "entries": [{
                        "acceptanceId": "AC-WEATHER",
                        "status": "implemented",
                        "targets": [{
                            "file": "composeApp/src/ohosMain/kotlin/example/WeatherRepository.ohos.kt"
                        }],
                    }],
                }),
                encoding="utf-8",
            )
            task = TaskExecution(
                id="task-a",
                scenario_id="incremental-android-to-kmp",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(root / "android"),
                target_project_path=str(target_root),
            )

            blockers = MigrateValidateLoopService().deterministic_blockers(
                task,
                artifact_root,
                ValidationGapReport(verdict="PASSED"),
            )

        self.assertIn("placeholder_data", {item.type for item in blockers})

    def test_deterministic_blockers_scan_arkts_bridge_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_root = root / "target"
            bridge = target_root / "harmonyApp/entry/src/main/ets/bridge/LocationBridge.ets"
            bridge.parent.mkdir(parents=True)
            bridge.write_text("export function bindLocation() { TODO() }", encoding="utf-8")
            artifact_root = root / "out/.a2c/kmp-migration"
            artifact_root.mkdir(parents=True)
            (artifact_root / "implementation_ledger.json").write_text(
                json.dumps({
                    "entries": [],
                    "platformImplementations": [{
                        "capabilityDecisionId": "cap.location",
                        "targets": [{"file": "harmonyApp/entry/src/main/ets/bridge/LocationBridge.ets"}],
                    }],
                }),
                encoding="utf-8",
            )
            task = TaskExecution(
                id="task-a",
                scenario_id="incremental-android-to-kmp",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(root / "android"),
                target_project_path=str(target_root),
            )

            blockers = MigrateValidateLoopService().deterministic_blockers(
                task,
                artifact_root,
                ValidationGapReport(verdict="PASSED"),
            )

        self.assertIn("placeholder_data", {item.type for item in blockers})

    def test_platform_route_without_real_arkts_target_returns_to_incremental_migrate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_root = root / "target"
            target_root.mkdir()
            artifact_root = root / "out/.a2c/kmp-migration"
            artifact_root.mkdir(parents=True)
            (artifact_root / "migration_contract.json").write_text(
                json.dumps({
                    "platformCapabilityDecisions": [{
                        "id": "cap.location",
                        "selectedRoute": "arkts_bridge",
                    }],
                }),
                encoding="utf-8",
            )
            (artifact_root / "implementation_ledger.json").write_text(
                json.dumps({
                    "entries": [],
                    "platformImplementations": [{
                        "capabilityDecisionId": "cap.location",
                        "status": "implemented",
                        "route": "arkts_bridge",
                        "targets": [{
                            "file": "composeApp/src/ohosMain/kotlin/location/LocationBridge.kt"
                        }],
                    }],
                }),
                encoding="utf-8",
            )
            task = TaskExecution(
                id="task-a",
                scenario_id="incremental-android-to-kmp",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(root / "android"),
                target_project_path=str(target_root),
            )

            blockers = MigrateValidateLoopService().deterministic_blockers(
                task,
                artifact_root,
                ValidationGapReport(verdict="PASSED"),
            )

        issue = next(item for item in blockers if item.type == "platform_capability_incomplete")
        self.assertEqual("harmony-arkts-bridge", issue.responsibleLayer)
        self.assertEqual(["incremental-migrate", "validate"], issue.rerunRequired)

    def test_full_platform_route_gap_returns_to_full_migrate_node(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_root = root / "target"
            target_root.mkdir()
            artifact_root = root / "out/.a2c/kmp-migration"
            artifact_root.mkdir(parents=True)
            (artifact_root / "migration_contract.json").write_text(
                json.dumps({
                    "platformCapabilityDecisions": [{
                        "id": "cap.storage",
                        "selectedRoute": "ohos_capi",
                    }],
                }),
                encoding="utf-8",
            )
            (artifact_root / "implementation_ledger.json").write_text(
                json.dumps({"entries": [], "platformImplementations": []}),
                encoding="utf-8",
            )
            task = TaskExecution(
                id="task-a",
                scenario_id="full-migration-android-to-kmp",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(root / "android"),
                target_project_path=str(target_root),
            )

            blockers = MigrateValidateLoopService().deterministic_blockers(
                task,
                artifact_root,
                ValidationGapReport(verdict="PASSED"),
            )

        issue = next(item for item in blockers if item.type == "platform_capability_incomplete")
        self.assertEqual("harmony-capi", issue.responsibleLayer)
        self.assertEqual(["migrate", "validate"], issue.rerunRequired)

    def test_pass_requires_clause_matched_validation_evidence_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_root = root / "target"
            target_root.mkdir()
            artifact_root = root / "out/.a2c/kmp-migration"
            artifact_root.mkdir(parents=True)
            (artifact_root / "migration_contract.json").write_text(
                json.dumps({
                    "acceptanceItems": [{
                        "id": "ACC-UI",
                        "kind": "ui-render",
                        "validation": [
                            "ui-runtime: tapping follow updates the visible subscribed state",
                        ],
                    }],
                    "platformCapabilityDecisions": [],
                }),
                encoding="utf-8",
            )
            generic_result = {
                "checks": [{
                    "id": "check-build",
                    "acceptanceIds": ["ACC-UI"],
                    "kind": "build",
                    "executed": True,
                    "exitCode": 0,
                    "logPath": "build.log",
                }],
                "acceptanceResults": [{
                    "acceptanceId": "ACC-UI",
                    "status": "PASS",
                    "evidenceIds": ["check-build"],
                }],
            }
            (artifact_root / "validation_result.json").write_text(
                json.dumps(generic_result),
                encoding="utf-8",
            )
            task = TaskExecution(
                id="task-a",
                scenario_id="full-migration-android-to-kmp-validate-loop",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(root / "android"),
                target_project_path=str(target_root),
            )
            service = MigrateValidateLoopService()

            generic_blockers = service.deterministic_blockers(
                task,
                artifact_root,
                ValidationGapReport(verdict="PASSED"),
            )

            targeted_result = {
                "checks": [{
                    "id": "check-ui-follow",
                    "acceptanceIds": ["ACC-UI"],
                    "kind": "ui-runtime",
                    "executed": True,
                    "exitCode": 0,
                    "logPath": "ui-follow.log",
                    "validationRefs": ["ACC-UI#validation[0]"],
                }],
                "acceptanceResults": [{
                    "acceptanceId": "ACC-UI",
                    "status": "PASS",
                    "evidenceIds": ["check-ui-follow"],
                }],
            }
            (artifact_root / "validation_result.json").write_text(
                json.dumps(targeted_result),
                encoding="utf-8",
            )
            targeted_blockers = service.deterministic_blockers(
                task,
                artifact_root,
                ValidationGapReport(verdict="PASSED"),
            )

        generic_issue = next(
            item
            for item in generic_blockers
            if item.type == "acceptance_evidence_mismatch"
        )
        self.assertEqual("ACC-UI", generic_issue.contractRef)
        self.assertEqual(["migrate", "validate"], generic_issue.rerunRequired)
        self.assertNotIn(
            "acceptance_evidence_mismatch",
            {item.type for item in targeted_blockers},
        )

    def test_placeholder_blockers_respect_scope_binding_target_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_root = root / "target"
            in_scope_file = target_root / "composeApp" / "src" / "commonMain" / "kotlin" / "SearchScreen.kt"
            out_of_scope_file = target_root / "composeApp" / "src" / "commonMain" / "kotlin" / "channel" / "ChannelRepository.kt"
            in_scope_file.parent.mkdir(parents=True)
            out_of_scope_file.parent.mkdir(parents=True)
            in_scope_file.write_text("class SearchScreen { fun query() = listOf(\"ok\") }", encoding="utf-8")
            out_of_scope_file.write_text("class StubRepository { fun channels() = emptyList<String>() }", encoding="utf-8")
            artifact_root = root / "out" / ".a2c" / "kmp-migration"
            preflight = artifact_root / "nodes" / "preflight"
            preflight.mkdir(parents=True)
            (preflight / "scope_binding.json").write_text(
                json.dumps({
                    "targetProjectFiles": [
                        {"path": "composeApp/src/commonMain/kotlin/SearchScreen.kt"},
                    ],
                }),
                encoding="utf-8",
            )
            task = TaskExecution(
                id="task-a",
                scenario_id="incremental-android-to-kmp",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(root / "android"),
                target_project_path=str(target_root),
            )

            blockers = MigrateValidateLoopService().deterministic_blockers(
                task,
                artifact_root,
                ValidationGapReport(verdict="PASSED"),
            )

        blocker_types = {issue.type for issue in blockers}
        self.assertNotIn("placeholder_data", blocker_types)

    def test_placeholder_blockers_still_detect_in_scope_placeholder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_root = root / "target"
            in_scope_file = target_root / "composeApp" / "src" / "commonMain" / "kotlin" / "SearchScreen.kt"
            in_scope_file.parent.mkdir(parents=True)
            in_scope_file.write_text("class StubRepository { fun results() = emptyList() }", encoding="utf-8")
            artifact_root = root / "out" / ".a2c" / "kmp-migration"
            preflight = artifact_root / "nodes" / "preflight"
            preflight.mkdir(parents=True)
            (preflight / "scope_binding.json").write_text(
                json.dumps({
                    "targetProjectFiles": [
                        {"path": "composeApp/src/commonMain/kotlin/SearchScreen.kt"},
                    ],
                }),
                encoding="utf-8",
            )
            task = TaskExecution(
                id="task-a",
                scenario_id="incremental-android-to-kmp",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(root / "android"),
                target_project_path=str(target_root),
            )

            blockers = MigrateValidateLoopService().deterministic_blockers(
                task,
                artifact_root,
                ValidationGapReport(verdict="PASSED"),
            )

        blocker_types = {issue.type for issue in blockers}
        self.assertIn("placeholder_data", blocker_types)

    def test_unavailable_production_binding_routes_back_to_incremental_migrate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_root = root / "target"
            binding_file = (
                target_root
                / "composeApp/src/ohosMain/kotlin/example/AppDependencies.ohos.kt"
            )
            binding_file.parent.mkdir(parents=True)
            binding_file.write_text(
                "class BlockedInfoRepository { fun load(): Nothing = "
                'throw NotImplementedError("extractor unavailable") }',
                encoding="utf-8",
            )
            artifact_root = root / "out" / ".a2c" / "kmp-migration"
            artifact_root.mkdir(parents=True)
            for name in ("migration_contract.json", "implementation_ledger.json", "validation_result.json"):
                (artifact_root / name).write_text("{}", encoding="utf-8")
            task = TaskExecution(
                id="task-a",
                scenario_id="incremental-android-to-kmp",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(root / "android"),
                target_project_path=str(target_root),
            )

            report = MigrateValidateLoopService().with_deterministic_blockers(
                task,
                artifact_root,
                ValidationGapReport(verdict="BLOCKED"),
            )

        issue = next(item for item in report.blockingIssues if item.type == "production_unavailable_binding")
        self.assertEqual("NEEDS_MIGRATION_FIX", report.verdict)
        self.assertEqual(["incremental-migrate", "validate"], issue.rerunRequired)

    def test_placeholder_blockers_do_not_flag_legitimate_empty_list_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_root = root / "target"
            in_scope_file = target_root / "composeApp" / "src" / "commonMain" / "kotlin" / "SearchScreen.kt"
            in_scope_file.parent.mkdir(parents=True)
            in_scope_file.write_text(
                "\n".join([
                    "class SearchScreen {",
                    "  var suggestions: List<String> = emptyList()",
                    "  fun clearSuggestions() { suggestions = emptyList() }",
                    "}",
                ]),
                encoding="utf-8",
            )
            artifact_root = root / "out" / ".a2c" / "kmp-migration"
            preflight = artifact_root / "nodes" / "preflight"
            preflight.mkdir(parents=True)
            (preflight / "scope_binding.json").write_text(
                json.dumps({
                    "targetProjectFiles": [
                        {"path": "composeApp/src/commonMain/kotlin/SearchScreen.kt"},
                    ],
                }),
                encoding="utf-8",
            )
            task = TaskExecution(
                id="task-a",
                scenario_id="incremental-android-to-kmp",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(root / "android"),
                target_project_path=str(target_root),
            )

            blockers = MigrateValidateLoopService().deterministic_blockers(
                task,
                artifact_root,
                ValidationGapReport(verdict="PASSED"),
            )

        blocker_types = {issue.type for issue in blockers}
        self.assertNotIn("placeholder_data", blocker_types)


if __name__ == "__main__":
    unittest.main()
