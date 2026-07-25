"""ScenarioCatalog: static YAML scenario loading and querying.

Step 9A: loads scenario YAML files from config/scenarios/ directory
structure. Currently delegates to the existing scenarios.yaml; full
split into per-scenario files happens gradually.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
import logging

logger = logging.getLogger(__name__)

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


class ScenarioCatalog:
    """Loads, validates, and queries static scenario YAML files.

    Directory layout (target):
      config/scenarios/<group>/<scenario>.yaml
      config/scenarios.yaml (root includes entry, backward compat)

    Current: reads the monolithic scenarios.yaml. Gradual migration
    will split into per-scenario files.
    """

    def __init__(self, config_dir: Path = CONFIG_DIR) -> None:
        self._config_dir = config_dir
        self._scenarios: Dict[str, dict] = {}
        self._groups: Dict[str, List[str]] = {}

    def load(self) -> None:
        """Load all scenario definitions from YAML files."""
        self._scenarios.clear()
        self._groups.clear()
        # Load from split directory if it exists
        scenarios_dir = self._config_dir / "scenarios"
        if scenarios_dir.is_dir():
            for yaml_file in sorted(scenarios_dir.rglob("*.yaml")):
                self._load_file(yaml_file)
        # Load from monolithic file for backward compat
        mono_path = self._config_dir / "scenarios.yaml"
        if mono_path.exists():
            self._load_file(mono_path)

    def _load_file(self, path: Path) -> None:
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except Exception as exc:
            logger.error("Failed to load scenario file %s: %s", path, exc)
            return
        for scenario_data in data.get("scenarios", []):
            sid = scenario_data.get("id")
            if not sid:
                continue
            if sid in self._scenarios:
                logger.warning("Duplicate scenario ID %s from %s; overwriting", sid, path)
            self._scenarios[sid] = scenario_data
            group = scenario_data.get("group") or scenario_data.get("category") or "ungrouped"
            self._groups.setdefault(group, []).append(sid)

    def get(self, scenario_id: str) -> Optional[dict]:
        return self._scenarios.get(scenario_id)

    def list_all(self) -> List[dict]:
        return list(self._scenarios.values())

    def list_groups(self) -> Dict[str, List[str]]:
        return dict(self._groups)

    def is_enabled(self, scenario_id: str) -> bool:
        s = self._scenarios.get(scenario_id)
        return bool(s and s.get("enabled", True))
