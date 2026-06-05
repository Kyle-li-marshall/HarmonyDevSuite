from __future__ import annotations
import yaml
from pathlib import Path
from models.models import Scenario, Pipeline, PipelineNode

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


class ScenarioService:
    _scenarios: dict[str, Scenario] = {}
    _loaded: bool = False

    def load(self):
        path = CONFIG_DIR / "scenarios.yaml"
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        for s in data.get("scenarios", []):
            pipeline_data = s.pop("pipeline", {})
            nodes = [PipelineNode(**n) for n in pipeline_data.get("nodes", [])]
            pipeline = Pipeline(
                nodes=nodes,
                custom=pipeline_data.get("custom", False),
                available_skills=pipeline_data.get("available_skills", []),
                available_subagents=pipeline_data.get("available_subagents", []),
            )
            scenario = Scenario(**s, pipeline=pipeline)
            self._scenarios[scenario.id] = scenario
        self._loaded = True

    def list_scenarios(self) -> list[Scenario]:
        if not self._loaded:
            self.load()
        return list(self._scenarios.values())

    def get_scenario(self, scenario_id: str) -> Scenario | None:
        if not self._loaded:
            self.load()
        return self._scenarios.get(scenario_id)