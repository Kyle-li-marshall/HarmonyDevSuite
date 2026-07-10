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


class FakeLoopRunner:
    def __init__(self, verdicts: list[str]):
        self.verdicts = verdicts
        self.calls: list[list[str]] = []

    async def run_e2e(self, nodes, android_path, target_path, output_path, custom_prompt=None):
        self.calls.append([node.id for node in nodes])
        artifact_root = Path(output_path) / ".a2c" / "kmp-migration"
        round_num = len(self.calls)
        round_root = MigrateValidateLoopService.round_root(artifact_root, round_num)
        round_root.mkdir(parents=True, exist_ok=True)
        verdict = self.verdicts[min(round_num - 1, len(self.verdicts) - 1)]
        issues = []
        if verdict == "NEEDS_MIGRATION_FIX":
            issues.append({"id": "UI-001", "type": "ui_mismatch", "severity": "blocker"})
        (round_root / "validation_gap_report.json").write_text(
            json.dumps({
                "schemaVersion": 1,
                "taskId": "task-loop",
                "round": round_num,
                "verdict": verdict,
                "blockingIssues": issues,
            }),
            encoding="utf-8",
        )
        yield "__PID__:1:e2e"
        for node in nodes:
            yield f"__SKILL__:{node.skill or node.id}"
            yield f"{node.id} done"


class FakePipelineRunner:
    def __init__(self, *args, **kwargs):
        self.calls: list[list[str]] = []

    async def run_e2e(self, nodes, android_path, target_path, output_path, custom_prompt=None):
        self.calls.append([node.id for node in nodes])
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
        yield "__PID__:1:e2e"
        for node in nodes:
            yield f"__SKILL__:{node.skill or node.id}"
            yield f"{node.id} done"


class PipelineMigrateValidateLoopTests(unittest.TestCase):
    def _write_required_artifacts(self, artifact_root: Path):
        for candidates in MigrateValidateLoopService.REQUIRED_PHASE_ARTIFACTS.values():
            path = artifact_root / candidates[0]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{}" if path.suffix == ".json" else "ok", encoding="utf-8")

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

        self.assertTrue(result)
        self.assertEqual(
            [["incremental-migrate", "validate"], ["incremental-migrate", "validate"]],
            runner.calls,
        )
        self.assertEqual(NodeStatus.COMPLETED, migrate_node.status)
        self.assertEqual(NodeStatus.COMPLETED, validate_node.status)
        self.assertTrue(fix_request_exists)

    def test_validate_gap_fails_when_rounds_exhausted(self):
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

        self.assertFalse(result)
        self.assertEqual(NodeStatus.FAILED, validate_node.status)
        self.assertEqual(TaskStatus.FAILED, task.status)
        self.assertIn("remediation_exhausted", validate_node.error_message or "")

    def test_test_design_runs_before_validate_loop_blocks_post_nodes(self):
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
            fake_runner = FakePipelineRunner()
            original_runner = pipeline_service_module.AgentRunner
            pipeline_service_module.AgentRunner = lambda *args, **kwargs: fake_runner
            try:
                asyncio.run(service._run_pipeline_e2e(task.id))
            finally:
                pipeline_service_module.AgentRunner = original_runner

            call_ids = fake_runner.calls

        self.assertIn(["test-design"], call_ids)
        self.assertLess(
            call_ids.index(["test-design"]),
            call_ids.index(["incremental-migrate", "validate"]),
        )


if __name__ == "__main__":
    unittest.main()
