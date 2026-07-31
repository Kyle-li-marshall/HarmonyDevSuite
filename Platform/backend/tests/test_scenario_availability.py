from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from models.models import Pipeline, PipelineNode, Scenario, TaskRequest
from services.pipeline_service import PipelineService


class _ScenarioService:
    def __init__(self, scenario: Scenario) -> None:
        self._scenario = scenario

    def get_scenario(self, _scenario_id: str) -> Scenario:
        return self._scenario


class ScenarioAvailabilityTests(unittest.TestCase):
    def test_disabled_catalog_scenario_cannot_create_task(self):
        scenario = Scenario(
            id="disabled",
            name="Disabled",
            icon="x",
            color="#000000",
            description="Disabled",
            category="test",
            enabled=False,
            availability_reason="not accepted",
            pipeline=Pipeline(
                nodes=[
                    PipelineNode(
                        id="node",
                        name="Node",
                        type="command",
                        command="true",
                    )
                ]
            ),
        )
        with tempfile.TemporaryDirectory() as tmp:
            service = PipelineService(Path(tmp))
            with self.assertRaisesRegex(ValueError, "not accepted"):
                service.create_task(
                    TaskRequest(
                        scenario_id="disabled",
                        android_project_path="/tmp/source",
                        target_project_path="/tmp/target",
                        coding_agent_type="opencode",
                    ),
                    _ScenarioService(scenario),
                )
            self.assertEqual([], service.list_tasks())


if __name__ == "__main__":
    unittest.main()
