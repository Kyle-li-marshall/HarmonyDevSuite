from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from models.models import Pipeline, PipelineNode, Scenario, TaskRequest
from services.pipeline_service import PipelineService
from services.scenario_service import ScenarioService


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

    def test_unlisted_catalog_scenario_is_hidden_but_still_resolvable(self):
        listed = Scenario(
            id="listed",
            name="Listed",
            icon="x",
            color="#000000",
            description="Listed",
            category="test",
            group="test",
            pipeline=Pipeline(),
        )
        unlisted = Scenario(
            id="unlisted",
            name="Unlisted",
            icon="x",
            color="#000000",
            description="Unlisted",
            category="test",
            group="test",
            enabled=False,
            listed=False,
            availability_reason="temporarily withdrawn",
            pipeline=Pipeline(),
        )
        service = ScenarioService()
        service._scenarios = {listed.id: listed, unlisted.id: unlisted}
        service._loaded = True

        self.assertEqual([listed], service.list_scenarios())
        self.assertEqual([listed], service.list_groups()[0]["scenarios"])
        self.assertEqual(unlisted, service.get_scenario("unlisted"))


if __name__ == "__main__":
    unittest.main()
