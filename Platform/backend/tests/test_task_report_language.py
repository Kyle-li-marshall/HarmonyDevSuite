from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import Pipeline, PipelineNode, Scenario, TaskRequest
from services.pipeline_service import PipelineService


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
            PipelineNode(
                id="analyze",
                name="Analyze",
                type="command",
                command="true",
            ),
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

    def test_static_tasks_persist_report_language(self):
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

        self.assertEqual(standard.report_language, "en")
if __name__ == "__main__":
    unittest.main()
