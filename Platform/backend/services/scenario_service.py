from __future__ import annotations
from typing import Optional, List, Dict, Any
import yaml
from pathlib import Path
from models.models import Scenario, Pipeline, PipelineNode

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


class ScenarioService:
    def __init__(self, config_dir: Path = CONFIG_DIR) -> None:
        self._config_dir = config_dir
        self._scenarios: Dict[str, Scenario] = {}
        self._loaded = False

    def load(self):
        self._scenarios.clear()
        path = self._config_dir / "scenarios.yaml"
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        for s in data.get("scenarios", []):
            pipeline_data = s.get("pipeline", {})
            s_copy = {k: v for k, v in s.items() if k != "pipeline"}
            nodes = [PipelineNode(**n) for n in pipeline_data.get("nodes", [])]
            pipeline = Pipeline(
                nodes=nodes,
                custom=pipeline_data.get("custom", False),
                available_skills=pipeline_data.get("available_skills", []),
                available_subagents=pipeline_data.get("available_subagents", []),
            )
            scenario = Scenario(**s_copy, pipeline=pipeline)
            self._scenarios[scenario.id] = scenario
        self._loaded = True

    def list_groups(self) -> List[dict]:
        """Return distinct groups with their scenarios."""
        if not self._loaded:
            self.load()
        groups: Dict[str, dict] = {}
        for s in self._scenarios.values():
            g = s.group or s.category
            if g not in groups:
                groups[g] = {"group": g, "category": s.category, "scenarios": []}
            groups[g]["scenarios"].append(s)
        return list(groups.values())

    def list_scenarios(self) -> List[Scenario]:
        if not self._loaded:
            self.load()
        return list(self._scenarios.values())

    def get_scenario(self, scenario_id: str) -> Optional[Scenario]:
        if not self._loaded:
            self.load()
        return self._scenarios.get(scenario_id)
