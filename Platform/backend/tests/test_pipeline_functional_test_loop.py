from __future__ import annotations

import asyncio
import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import Pipeline, PipelineNode, TaskExecution, TaskStatus
from services.pipeline_service import PipelineService


class FakeTestExecutionService:
    def __init__(self, results):
        self.results = list(results)
        self.selected_ids_calls = []
        self.current = None
        self.event = asyncio.Event()

    async def start_execution(self, task_id, android_path, selected_ids, **kwargs):
        self.selected_ids_calls.append(selected_ids)
        self.current = self.results.pop(0)
        self.event = asyncio.Event()
        self.event.set()

    def get_completion_event(self, task_id):
        return self.event

    def get_functional_result(self, task_id):
        return self.current


class RecordingPipelineService(PipelineService):
    def __init__(self, data_dir):
        super().__init__(data_dir)
        self.small_loop_prompts = []
        self.broadcasts = []

    async def _broadcast_ws(self, task_id, message):
        self.broadcasts.append(message)

    async def _run_migrate_validate_edge_loop(
        self, task_id, task, migrate_node, validate_node, runner, max_rounds, prompt_override,
        round_offset=0,
    ):
        self.small_loop_prompts.append(prompt_override)
        return True


class PipelineFunctionalTestLoopTests(unittest.TestCase):
    def test_existing_full_result_enters_fix_loop_without_rerunning_full_suite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nodes = [
                PipelineNode(id="incremental-migrate", name="增量迁移实现"),
                PipelineNode(id="validate", name="代码验证"),
                PipelineNode(id="test-execution", name="自动化测试执行", execution_mode="direct"),
            ]
            task = TaskExecution(
                id="task-test",
                scenario_id="incremental-android-to-kmp",
                status=TaskStatus.RUNNING,
                pipeline=Pipeline(nodes=nodes),
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
                assets_output_path=str(root / "output"),
            )
            service = RecordingPipelineService(root / "data")
            service._tasks[task.id] = task
            tests = FakeTestExecutionService([
                {"status": "PASSED", "failed_case_ids": [], "cases": []},
                {"status": "PASSED", "failed_case_ids": [], "cases": []},
            ])
            existing = {
                "status": "FUNCTIONAL_FAILURE",
                "failed_case_ids": ["INT004"],
                "cases": [{"uuid": "INT004", "status": "FAIL", "reason": "页面错误"}],
                "reports_dir": str(root / "historical-report"),
            }

            result = asyncio.run(service._run_functional_test_remediation_loop(
                task.id, task, tests, object(), nodes[0], nodes[1], max_rounds=3,
                prompt_override="global contract", initial_result=existing,
            ))

        self.assertTrue(result)
        self.assertEqual([["INT004"], None], tests.selected_ids_calls)
        self.assertEqual(1, len(service.small_loop_prompts))

    def test_full_failure_runs_fix_loop_selected_regression_then_final_full(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nodes = [
                PipelineNode(id="incremental-migrate", name="增量迁移实现"),
                PipelineNode(id="validate", name="代码验证"),
                PipelineNode(id="test-execution", name="自动化测试执行", execution_mode="direct"),
            ]
            task = TaskExecution(
                id="task-test",
                scenario_id="incremental-android-to-kmp",
                status=TaskStatus.RUNNING,
                pipeline=Pipeline(nodes=nodes),
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
                assets_output_path=str(root / "output"),
            )
            service = RecordingPipelineService(root / "data")
            service._tasks[task.id] = task
            tests = FakeTestExecutionService([
                {
                    "status": "FUNCTIONAL_FAILURE",
                    "failed_case_ids": ["INT001"],
                    "cases": [{"uuid": "INT001", "status": "FAIL", "reason": "页面错误"}],
                    "reports_dir": str(root / "reports-1"),
                },
                {"status": "PASSED", "failed_case_ids": [], "cases": []},
                {"status": "PASSED", "failed_case_ids": [], "cases": []},
            ])

            result = asyncio.run(service._run_functional_test_remediation_loop(
                task.id, task, tests, object(), nodes[0], nodes[1], max_rounds=3,
                prompt_override="global contract",
            ))

        self.assertTrue(result)
        self.assertEqual([None, ["INT001"], None], tests.selected_ids_calls)
        self.assertEqual(1, len(service.small_loop_prompts))
        self.assertIn("functional_fix_request.json", service.small_loop_prompts[0])
        self.assertIn("functional-test-failure-analyzer/SKILL.md", service.small_loop_prompts[0])
        self.assertIn("functional_failure_analysis.json", service.small_loop_prompts[0])
        self.assertEqual(1, nodes[2].current_round)
        self.assertEqual(3, nodes[2].max_rounds)
        self.assertTrue(any(
            event.get("type") == "functional_test_round_changed"
            and event.get("round") == 1
            and event.get("max_rounds") == 3
            for event in service.broadcasts
        ))
        self.assertTrue(any("[functional-test-loop] round 1/3" in line for line in nodes[2].stdout_lines))


if __name__ == "__main__":
    unittest.main()
