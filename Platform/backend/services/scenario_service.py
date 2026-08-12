"""Typed public view over the strict static ScenarioCatalog."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from models.models import Pipeline, PipelineNode, Scenario
from services.scenario_catalog import CONFIG_DIR, ScenarioCatalog


class ScenarioService:
    def __init__(
        self,
        config_dir: Path = CONFIG_DIR,
        catalog: Optional[ScenarioCatalog] = None,
    ) -> None:
        self._catalog = catalog or ScenarioCatalog(config_dir)
        self._scenarios: Dict[str, Scenario] = {}
        self._loaded = False

    @property
    def catalog(self) -> ScenarioCatalog:
        return self._catalog

    def load(self) -> None:
        self._catalog.load()
        scenarios: Dict[str, Scenario] = {}
        for raw in self._catalog.list_all():
            pipeline_data = raw["pipeline"]
            nodes = []
            for raw_node in pipeline_data.get("nodes", []):
                node = dict(raw_node)
                agent = node.get("agent")
                if isinstance(agent, dict):
                    # ``PipelineNode.skill`` remains a public DTO compatibility
                    # field. Static YAML has one authoritative declaration:
                    # ``agent.skill``.
                    node["skill"] = agent.get("skill")
                nodes.append(PipelineNode(**node))
            pipeline = Pipeline(
                nodes=nodes,
                inputs=pipeline_data.get("inputs", {}),
                custom=False,
                available_skills=pipeline_data.get("available_skills", []),
                available_subagents=pipeline_data.get(
                    "available_subagents",
                    [],
                ),
            )
            metadata = {
                key: value
                for key, value in raw.items()
                if key != "pipeline"
            }
            scenario = Scenario(**metadata, pipeline=pipeline)
            scenarios[scenario.id] = scenario
        self._scenarios = scenarios
        self._loaded = True

    def _ensure_loaded(self) -> None:
        if not self._loaded:
            self.load()

    def list_groups(self) -> List[dict]:
        self._ensure_loaded()
        groups: Dict[str, dict] = {}
        for scenario in self._scenarios.values():
            if not scenario.listed:
                continue
            group = scenario.group or scenario.category
            groups.setdefault(
                group,
                {
                    "group": group,
                    "category": scenario.category,
                    "scenarios": [],
                },
            )["scenarios"].append(scenario)
        return list(groups.values())

    def list_scenarios(self) -> List[Scenario]:
        self._ensure_loaded()
        return [
            scenario
            for scenario in self._scenarios.values()
            if scenario.listed
        ]

    def get_scenario(self, scenario_id: str) -> Optional[Scenario]:
        self._ensure_loaded()
        return self._scenarios.get(scenario_id)
