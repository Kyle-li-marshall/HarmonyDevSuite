from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import CustomTaskRequest, Pipeline, PipelineNode, Scenario, TaskRequest
from services.agent_runner import AgentRunner
from services.pipeline_service import PipelineService
from routes.tasks import PromptPreviewRequest
from services.benchmark_score_service import BenchmarkScoreService
from services.migrate_validate_loop import MigrateValidateLoopService, ValidationGapReport


class ScenarioStub:
    def __init__(self, scenario: Scenario):
        self.scenario = scenario

    def get_scenario(self, scenario_id: str):
        return self.scenario if scenario_id == self.scenario.id else None


def sample_scenario() -> Scenario:
    return Scenario(
        id="language-test",
        name="Language test",
        icon="test",
        color="#000",
        description="test",
        category="test",
        pipeline=Pipeline(nodes=[
            PipelineNode(id="analyze", name="Analyze", skill="android-project-analyst-team"),
        ]),
    )


class TaskLanguageModelTests(unittest.TestCase):
    def test_requests_default_to_chinese_and_normalize_invalid_values(self):
        base = {
            "scenario_id": "language-test",
            "android_project_path": "/android",
            "target_project_path": "/target",
        }

        self.assertEqual(TaskRequest(**base).report_language, "zh")
        self.assertEqual(TaskRequest(**base, report_language="en").report_language, "en")
        self.assertEqual(TaskRequest(**base, report_language="EN-us").report_language, "en")
        self.assertEqual(TaskRequest(**base, report_language="fr").report_language, "zh")

    def test_standard_and_custom_tasks_persist_report_language(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            service = PipelineService(root / "data")
            scenario = sample_scenario()
            standard = service.create_task(TaskRequest(
                scenario_id=scenario.id,
                android_project_path=str(root / "android"),
                target_project_path=str(root / "target"),
                report_language="en",
            ), ScenarioStub(scenario))
            custom = service.create_custom_task(CustomTaskRequest(
                android_project_path=str(root / "android"),
                target_project_path=str(root / "custom-target"),
                nodes=scenario.pipeline.nodes,
                report_language="en",
            ))

        self.assertEqual(standard.report_language, "en")
        self.assertEqual(custom.report_language, "en")

    def test_prompt_preview_request_normalizes_report_language(self):
        request = PromptPreviewRequest(
            android_project_path="/android",
            target_project_path="/target",
            nodes=sample_scenario().pipeline.nodes,
            report_language="en-US",
        )

        self.assertEqual(request.report_language, "en")


class AgentReportLanguagePromptTests(unittest.TestCase):
    def build_prompt(self, language: str) -> str:
        runner = AgentRunner(report_language=language)
        return runner.build_e2e_prompt(
            [PipelineNode(id="analyze", name="Analyze", skill="android-project-analyst-team")],
            "/android",
            "/target",
            "/output",
        )

    def test_chinese_task_requires_chinese_markdown_prose(self):
        prompt = self.build_prompt("zh")

        self.assertIn("REPORT LANGUAGE CONTRACT", prompt)
        self.assertIn("中文", prompt)
        self.assertIn("Markdown", prompt)
        self.assertIn("JSON keys", prompt)

    def test_english_task_requires_english_markdown_prose(self):
        prompt = self.build_prompt("en")

        self.assertIn("REPORT LANGUAGE CONTRACT", prompt)
        self.assertIn("English", prompt)
        self.assertNotIn("所有面向用户的 Markdown 报告必须使用中文", prompt)


class PlatformMarkdownLanguageTests(unittest.TestCase):
    def test_validation_gap_report_headings_follow_task_language(self):
        report = ValidationGapReport(verdict="PASSED", summary="complete")

        chinese = MigrateValidateLoopService(report_language="zh").render_gap_report_markdown(report)
        english = MigrateValidateLoopService(report_language="en").render_gap_report_markdown(report)

        self.assertIn("# 验证差距报告", chinese)
        self.assertIn("## 摘要", chinese)
        self.assertIn("# Validation Gap Report", english)
        self.assertIn("## Summary", english)

    def test_benchmark_summary_headings_follow_task_language(self):
        report = {
            "task_id": "task-language",
            "benchmark_id": "sample",
            "status": "PASS",
            "score": 100,
            "checks": {},
            "dimension_scores": {},
        }
        service = BenchmarkScoreService()

        chinese = service._summary_markdown(report, "zh")
        english = service._summary_markdown(report, "en")

        self.assertIn("# KMP 迁移 Benchmark 评分摘要", chinese)
        self.assertIn("# KMP Migration Benchmark Score Summary", english)
        self.assertIn("- Task:", english)

    def test_benchmark_normalized_report_copy_follows_task_language(self):
        service = BenchmarkScoreService()

        chinese = service._normalized_report_copy("zh")
        english = service._normalized_report_copy("en")

        self.assertEqual(chinese["migration_title"], "# KMP 迁移报告")
        self.assertEqual(english["migration_title"], "# KMP Migration Report")
        self.assertEqual(english["known_differences"], "## Known Differences")


if __name__ == "__main__":
    unittest.main()
