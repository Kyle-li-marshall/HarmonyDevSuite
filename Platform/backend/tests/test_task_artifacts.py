from __future__ import annotations

import sys
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime, timedelta
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import Pipeline, PipelineNode, TaskExecution
from routes.tasks import _build_declared_task_artifacts, _build_task_artifacts


class TaskArtifactTests(unittest.TestCase):
    def test_declarative_directory_outputs_are_exposed_recursively(self):
        with tempfile.TemporaryDirectory() as tmp:
            task_root = Path(tmp) / "tasks" / "task-arkts"
            workspace = task_root / "workspace"
            evidence = (
                task_root
                / "nodes"
                / "ui-migrate"
                / "outputs"
                / "evidence"
            )
            evidence.mkdir(parents=True)
            workspace.mkdir()
            (evidence / "page-0001.png").write_bytes(b"png")
            (evidence / "migration-report.md").write_text(
                "# report\n",
                encoding="utf-8",
            )
            (evidence / "Generated.ets").write_text(
                "@Entry struct Generated {}",
                encoding="utf-8",
            )
            task = TaskExecution(
                id="task-arkts",
                scenario_id="full-migration-android-to-arkts",
                pipeline=Pipeline(
                    nodes=[
                        PipelineNode(
                            id="ui-migrate",
                            name="UI迁移",
                            type="agent",
                            outputs={
                                "evidence": {
                                    "path": (
                                        "nodes/ui-migrate/outputs/evidence"
                                    ),
                                    "type": "directory",
                                    "label": "UI迁移证据",
                                }
                            },
                        )
                    ]
                ),
                android_project_path=str(Path(tmp) / "android"),
                target_project_path=str(Path(tmp) / "harmony"),
                assets_output_path=str(workspace),
                started_at=datetime.now() - timedelta(minutes=1),
            )

            artifacts = _build_declared_task_artifacts(task)["artifacts"][
                "ui-migrate"
            ]

        paths = {artifact["path"] for artifact in artifacts}
        self.assertIn(
            "nodes/ui-migrate/outputs/evidence/page-0001.png",
            paths,
        )
        self.assertIn(
            "nodes/ui-migrate/outputs/evidence/migration-report.md",
            paths,
        )
        self.assertNotIn(
            "nodes/ui-migrate/outputs/evidence/Generated.ets",
            paths,
        )
        self.assertEqual(
            {"UI迁移证据"},
            {artifact["label"] for artifact in artifacts},
        )

    def test_canonical_kmp_facts_are_exposed_on_their_pipeline_nodes(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            private_root = target_root / "test_pipeline_outputs" / "task-a"
            artifact_root = private_root / ".a2c" / "kmp-migration"
            artifact_root.mkdir(parents=True)
            for name in (
                "migration_contract.json",
                "implementation_ledger.json",
                "validation_result.json",
            ):
                (artifact_root / name).write_text("{}", encoding="utf-8")

            task = TaskExecution(
                id="task-a",
                pipeline=Pipeline(
                    nodes=[
                        PipelineNode(id="diff-analyze", name="差异分析", description=""),
                        PipelineNode(id="incremental-migrate", name="增量迁移实现", description=""),
                        PipelineNode(id="validate", name="代码验证", description=""),
                    ]
                ),
                android_project_path=str(target_root / "android"),
                target_project_path=str(target_root),
                assets_output_path=str(private_root),
                started_at=datetime.now(),
            )

            artifacts = _build_task_artifacts(task)["artifacts"]

        self.assertEqual(
            ["Migration contract"],
            [item["label"] for item in artifacts["diff-analyze"]],
        )
        self.assertIn(
            ".a2c/kmp-migration/migration_contract.json",
            {item["path"] for item in artifacts["diff-analyze"]},
        )
        self.assertIn(
            ".a2c/kmp-migration/implementation_ledger.json",
            {item["path"] for item in artifacts["incremental-migrate"]},
        )
        self.assertIn(
            ".a2c/kmp-migration/validation_result.json",
            {item["path"] for item in artifacts["validate"]},
        )

    def test_archived_task_exposes_node_artifacts_when_original_project_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            history_root = Path(tmp) / "outputs"
            intent = history_root / "testcase_design" / "test_intents.json"
            result = history_root / "test_execution" / "reports" / "run-1" / "summary.json"
            intent.parent.mkdir(parents=True)
            result.parent.mkdir(parents=True)
            intent.write_text('{"statistics":{"total":15}}', encoding="utf-8")
            result.write_text('{"total_cases":15}', encoding="utf-8")
            task = TaskExecution(
                id="task-archived",
                pipeline=Pipeline(nodes=[
                    PipelineNode(id="test-design", name="测试用例生成", status="completed"),
                    PipelineNode(id="test-execution", name="自动化测试执行", status="completed"),
                ]),
                android_project_path="/missing/android",
                target_project_path="/missing/target",
                started_at=datetime.now(),
            )

            with patch("routes.tasks._task_history_output_root", return_value=history_root):
                artifacts = _build_task_artifacts(task)

        self.assertEqual(str(history_root), artifacts["target_root"])
        self.assertIn("testcase_design/test_intents.json", {
            item["path"] for item in artifacts["artifacts"]["test-design"]
        })
        self.assertIn("test_execution/reports/run-1/summary.json", {
            item["path"] for item in artifacts["artifacts"]["test-execution"]
        })

    def test_failed_validate_node_does_not_scan_project_for_build_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            task = TaskExecution(
                id="task-failed",
                pipeline=Pipeline(nodes=[PipelineNode(
                    id="validate",
                    name="代码验证",
                    status="failed",
                )]),
                android_project_path=str(target_root / "android"),
                target_project_path=str(target_root),
                started_at=datetime.now(),
            )

            with patch("routes.tasks._collect_build_outputs") as collect_build_outputs:
                _build_task_artifacts(task)

        collect_build_outputs.assert_not_called()

    def test_completed_validate_node_collects_build_output_from_known_output_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            hap = target_root / "harmonyApp" / "build" / "default" / "outputs" / "default" / "entry-signed.hap"
            hap.parent.mkdir(parents=True)
            hap.write_text("hap", encoding="utf-8")
            task = TaskExecution(
                id="task-completed",
                pipeline=Pipeline(nodes=[PipelineNode(
                    id="validate",
                    name="代码验证",
                    status="completed",
                )]),
                android_project_path=str(target_root / "android"),
                target_project_path=str(target_root),
                started_at=datetime.now() - timedelta(minutes=1),
            )

            artifacts = _build_task_artifacts(task)["artifacts"]["validate"]

        self.assertIn("harmonyApp/build/default/outputs/default/entry-signed.hap", {
            artifact["path"] for artifact in artifacts
        })

    def test_validate_artifacts_include_canonical_validation_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            report_path = target_root / ".a2c" / "kmp-migration" / "reports" / "validation-report.md"
            gate_audit_path = target_root / ".a2c" / "kmp-migration" / "nodes" / "phase3" / "gate-audit.md"
            report_path.parent.mkdir(parents=True)
            gate_audit_path.parent.mkdir(parents=True)
            report_path.write_text("# validation\n", encoding="utf-8")
            gate_audit_path.write_text("# gate\n", encoding="utf-8")

            task = TaskExecution(
                id="task-test",
                pipeline=Pipeline(
                    nodes=[
                        PipelineNode(
                            id="validate",
                            name="代码验证",
                            description="",
                        )
                    ]
                ),
                android_project_path=str(target_root / "android"),
                target_project_path=str(target_root),
                started_at=datetime.now(),
            )

            artifacts = _build_task_artifacts(task)["artifacts"]["validate"]

        artifact_paths = {artifact["path"] for artifact in artifacts}
        self.assertIn(".a2c/kmp-migration/reports/validation-report.md", artifact_paths)
        self.assertIn(".a2c/kmp-migration/nodes/phase3/gate-audit.md", artifact_paths)

    def test_artifacts_prefer_task_private_a2c_over_shared_target_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            shared_report = target_root / ".a2c" / "kmp-migration" / "reports" / "validation-report.md"
            private_report = (
                target_root
                / "test_pipeline_outputs"
                / "task-a"
                / ".a2c"
                / "kmp-migration"
                / "reports"
                / "validation-report.md"
            )
            shared_report.parent.mkdir(parents=True)
            private_report.parent.mkdir(parents=True)
            shared_report.write_text("# shared stale validation\n", encoding="utf-8")
            private_report.write_text("# task private validation\n", encoding="utf-8")

            task = TaskExecution(
                id="task-a",
                pipeline=Pipeline(
                    nodes=[
                        PipelineNode(
                            id="validate",
                            name="代码验证",
                            description="",
                        )
                    ]
                ),
                android_project_path=str(target_root / "android"),
                target_project_path=str(target_root),
                assets_output_path=str(target_root / "test_pipeline_outputs" / "task-a"),
                started_at=datetime.now(),
            )

            artifacts = _build_task_artifacts(task)["artifacts"]["validate"]

        artifact_paths = [artifact["path"] for artifact in artifacts]
        self.assertIn(".a2c/kmp-migration/reports/validation-report.md", artifact_paths)

    def test_migrate_validate_loop_artifacts_are_exposed_on_existing_nodes(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            loop_root = (
                target_root
                / "test_pipeline_outputs"
                / "task-a"
                / ".a2c"
                / "kmp-migration"
                / "loops"
                / "migrate-validate"
            )
            round_1 = loop_root / "round-1"
            round_2 = loop_root / "round-2"
            round_1.mkdir(parents=True)
            round_2.mkdir(parents=True)
            (round_1 / "validation_gap_report.json").write_text('{"verdict":"NEEDS_MIGRATION_FIX"}', encoding="utf-8")
            (round_1 / "validation_report.json").write_text('{"status":"partial"}', encoding="utf-8")
            (round_1 / "migrate.log").write_text("migrate output", encoding="utf-8")
            (round_1 / "validate.log").write_text("validate output", encoding="utf-8")
            (round_1 / "round-state.json").write_text('{"status":"needs_migration_fix"}', encoding="utf-8")
            (round_2 / "migration_fix_request.json").write_text('{"round":2}', encoding="utf-8")
            (round_2 / "migration_fix_report.json").write_text('{"fixedIssues":[]}', encoding="utf-8")

            task = TaskExecution(
                id="task-a",
                pipeline=Pipeline(
                    nodes=[
                        PipelineNode(id="incremental-migrate", name="增量迁移实现", description=""),
                        PipelineNode(id="validate", name="代码验证", description=""),
                    ]
                ),
                android_project_path=str(target_root / "android"),
                target_project_path=str(target_root),
                assets_output_path=str(target_root / "test_pipeline_outputs" / "task-a"),
                started_at=datetime.now(),
            )

            artifacts = _build_task_artifacts(task)["artifacts"]

        migrate_paths = {artifact["path"] for artifact in artifacts["incremental-migrate"]}
        validate_paths = {artifact["path"] for artifact in artifacts["validate"]}
        self.assertIn(
            ".a2c/kmp-migration/loops/migrate-validate/round-2/migration_fix_request.json",
            migrate_paths,
        )
        self.assertIn(
            ".a2c/kmp-migration/loops/migrate-validate/round-2/migration_fix_report.json",
            migrate_paths,
        )
        self.assertIn(
            ".a2c/kmp-migration/loops/migrate-validate/round-1/validation_gap_report.json",
            validate_paths,
        )
        self.assertIn(
            ".a2c/kmp-migration/loops/migrate-validate/round-1/validation_report.json",
            validate_paths,
        )
        self.assertIn(
            ".a2c/kmp-migration/loops/migrate-validate/round-1/migrate.log",
            migrate_paths,
        )
        self.assertIn(
            ".a2c/kmp-migration/loops/migrate-validate/round-1/validate.log",
            validate_paths,
        )
        self.assertIn(
            ".a2c/kmp-migration/loops/migrate-validate/round-1/round-state.json",
            validate_paths,
        )

    def test_full_migrate_node_exposes_loop_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            private_root = target_root / "test_pipeline_outputs" / "task-full"
            round_root = (
                private_root
                / ".a2c"
                / "kmp-migration"
                / "loops"
                / "migrate-validate"
                / "round-1"
            )
            round_root.mkdir(parents=True)
            (round_root / "migrate.log").write_text("full migration output", encoding="utf-8")
            task = TaskExecution(
                id="task-full",
                pipeline=Pipeline(
                    nodes=[
                        PipelineNode(id="migrate", name="方案设计与迁移实现", description=""),
                        PipelineNode(id="validate", name="代码验证", description=""),
                    ]
                ),
                android_project_path=str(target_root / "android"),
                target_project_path=str(target_root),
                assets_output_path=str(private_root),
                started_at=datetime.now(),
            )

            migrate_paths = {
                artifact["path"]
                for artifact in _build_task_artifacts(task)["artifacts"]["migrate"]
            }

        self.assertIn(
            ".a2c/kmp-migration/loops/migrate-validate/round-1/migrate.log",
            migrate_paths,
        )

    def test_task_private_artifacts_do_not_fallback_to_shared_loop_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            shared_loop_report = (
                target_root
                / ".a2c"
                / "kmp-migration"
                / "loops"
                / "migrate-validate"
                / "round-1"
                / "validation_gap_report.json"
            )
            private_root = target_root / "test_pipeline_outputs" / "task-a"
            shared_loop_report.parent.mkdir(parents=True)
            private_root.mkdir(parents=True)
            shared_loop_report.write_text('{"verdict":"STALE"}', encoding="utf-8")

            task = TaskExecution(
                id="task-a",
                pipeline=Pipeline(
                    nodes=[
                        PipelineNode(id="validate", name="代码验证", description=""),
                    ]
                ),
                android_project_path=str(target_root / "android"),
                target_project_path=str(target_root),
                assets_output_path=str(private_root),
                started_at=datetime.now(),
            )

            artifacts = _build_task_artifacts(task)["artifacts"]["validate"]

        artifact_paths = {artifact["path"] for artifact in artifacts}
        self.assertNotIn(
            ".a2c/kmp-migration/loops/migrate-validate/round-1/validation_gap_report.json",
            artifact_paths,
        )

    def test_declarative_node_only_exposes_declared_outputs(self):
        """Only declared node outputs are surfaced as artifacts; process files
        and remediation attempt snapshots remain on disk but are not listed."""
        with tempfile.TemporaryDirectory() as tmp:
            task_root = Path(tmp) / "tasks" / "task-d2c"
            workspace = task_root / "workspace"
            workspace.mkdir(parents=True)
            node_dir = task_root / "nodes" / "layout-eval"
            outputs = node_dir / "outputs"
            outputs.mkdir(parents=True)
            (outputs / "metrics.json").write_text('{"score":80}', encoding="utf-8")
            # Process files that should NOT appear as artifacts
            (node_dir / "prompt.md").write_text("prompt", encoding="utf-8")
            (node_dir / "stdout.log").write_text("log", encoding="utf-8")
            (node_dir / "stderr.log").write_text("err", encoding="utf-8")
            (node_dir / "events.jsonl").write_text("{}", encoding="utf-8")
            # Attempt snapshots that should NOT appear as artifacts
            r1 = node_dir / "attempts" / "1" / "outputs"
            r1.mkdir(parents=True)
            (r1 / "metrics.json").write_text('{"score":60}', encoding="utf-8")
            (r1.parent / "prompt.md").write_text("round 1 prompt", encoding="utf-8")

            task = TaskExecution(
                id="task-d2c",
                scenario_id="d2c-figma-to-arkui",
                pipeline=Pipeline(
                    nodes=[
                        PipelineNode(
                            id="layout-eval",
                            name="布局树评测",
                            type="command",
                            outputs={
                                "metrics": {
                                    "path": "nodes/layout-eval/outputs/metrics.json",
                                    "type": "json",
                                }
                            },
                        )
                    ]
                ),
                android_project_path=str(Path(tmp) / "android"),
                target_project_path=str(Path(tmp) / "harmony"),
                assets_output_path=str(workspace),
                started_at=datetime.now() - timedelta(minutes=5),
            )

            artifacts = _build_declared_task_artifacts(task)["artifacts"][
                "layout-eval"
            ]

        paths = {artifact["path"] for artifact in artifacts}
        # Only the declared output should be present
        self.assertIn("nodes/layout-eval/outputs/metrics.json", paths)
        # Process files and attempt snapshots should NOT appear
        self.assertNotIn("nodes/layout-eval/prompt.md", paths)
        self.assertNotIn("nodes/layout-eval/stdout.log", paths)
        self.assertNotIn("nodes/layout-eval/stderr.log", paths)
        self.assertNotIn("nodes/layout-eval/events.jsonl", paths)
        self.assertNotIn("nodes/layout-eval/attempts/1/outputs/metrics.json", paths)
        self.assertNotIn("nodes/layout-eval/attempts/1/prompt.md", paths)

    def test_task_private_artifacts_exclude_build_outputs_from_before_task_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            stale_hap = target_root / "harmonyApp" / "build" / "default" / "outputs" / "default" / "entry-default-signed.hap"
            private_root = target_root / "test_pipeline_outputs" / "task-a"
            stale_hap.parent.mkdir(parents=True)
            private_root.mkdir(parents=True)
            stale_hap.write_text("stale hap", encoding="utf-8")

            task = TaskExecution(
                id="task-a",
                pipeline=Pipeline(
                    nodes=[
                        PipelineNode(id="validate", name="代码验证", description=""),
                    ]
                ),
                android_project_path=str(target_root / "android"),
                target_project_path=str(target_root),
                assets_output_path=str(private_root),
                started_at=datetime.now() + timedelta(minutes=5),
            )

            artifacts = _build_task_artifacts(task)["artifacts"]["validate"]

        artifact_paths = {artifact["path"] for artifact in artifacts}
        self.assertNotIn(
            "harmonyApp/build/default/outputs/default/entry-default-signed.hap",
            artifact_paths,
        )

    def test_case_execution_exposes_result_review_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            task_root = Path(tmp) / "tasks" / "task-e2e"
            workspace = task_root / "workspace"
            workspace.mkdir(parents=True)
            node_output = task_root / "nodes" / "case-exec" / "outputs"
            node_output.mkdir(parents=True)
            (node_output / "result.json").write_text("{}", encoding="utf-8")
            review_root = task_root / "test_execution" / "reports" / "run-1" / "review"
            review_root.mkdir(parents=True)
            (review_root / "review-summary.json").write_text("{}", encoding="utf-8")
            (review_root / "test-result-review-report.md").write_text("# review", encoding="utf-8")
            evidence = review_root / "evidence-packages" / "case-1.json"
            evidence.parent.mkdir()
            evidence.write_text("{}", encoding="utf-8")

            task = TaskExecution(
                id="task-e2e",
                scenario_id="e2e-test-execution",
                pipeline=Pipeline(nodes=[PipelineNode(
                    id="case-exec",
                    name="用例执行",
                    type="agent",
                    outputs={"result": {"path": "nodes/case-exec/outputs/result.json", "type": "json"}},
                )]),
                android_project_path=str(Path(tmp) / "android"),
                target_project_path=str(Path(tmp) / "harmony"),
                assets_output_path=str(workspace),
            )

            artifacts = _build_declared_task_artifacts(task)["artifacts"]["case-exec"]

        paths = {artifact["path"] for artifact in artifacts}
        self.assertIn("nodes/case-exec/outputs/result.json", paths)
        self.assertIn("test_execution/reports/run-1/review/review-summary.json", paths)
        self.assertIn("test_execution/reports/run-1/review/test-result-review-report.md", paths)
        self.assertIn("test_execution/reports/run-1/review/evidence-packages/case-1.json", paths)

    def test_static_case_execution_exposes_workspace_review_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            task_root = Path(tmp) / "tasks" / "task-e2e"
            workspace = task_root / "workspace"
            workspace.mkdir(parents=True)
            review_root = workspace / "test_execution" / "reports" / "run-1" / "review"
            review_root.mkdir(parents=True)
            (review_root / "review-summary.json").write_text("{}", encoding="utf-8")
            evidence = review_root / "evidence-packages" / "case-1.json"
            evidence.parent.mkdir()
            evidence.write_text("{}", encoding="utf-8")

            task = TaskExecution(
                id="task-e2e",
                scenario_id="e2e-test-execution",
                pipeline=Pipeline(nodes=[PipelineNode(
                    id="case-exec",
                    name="用例执行",
                    type="agent",
                    outputs={"result": {"path": "nodes/case-exec/outputs/result.json", "type": "json"}},
                )]),
                android_project_path=str(Path(tmp) / "android"),
                target_project_path=str(Path(tmp) / "harmony"),
                assets_output_path=str(workspace),
            )

            artifacts = _build_declared_task_artifacts(task)["artifacts"]["case-exec"]

        paths = {artifact["path"] for artifact in artifacts}
        self.assertIn("workspace/test_execution/reports/run-1/review/review-summary.json", paths)
        self.assertIn("workspace/test_execution/reports/run-1/review/evidence-packages/case-1.json", paths)


if __name__ == "__main__":
    unittest.main()
