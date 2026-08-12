"""Strict catalog for repository-owned static workflow YAML files."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Mapping, Optional

import yaml

from services.workflow_compiler import WorkflowCompiler

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


class ScenarioCatalogError(ValueError):
    pass


class ScenarioCatalog:
    """Load static scenarios atomically and reject ambiguous definitions."""

    def __init__(
        self,
        config_dir: Path = CONFIG_DIR,
        compiler: Optional[WorkflowCompiler] = None,
    ) -> None:
        self._config_dir = Path(config_dir)
        self._compiler = compiler or WorkflowCompiler()
        self._scenarios: Dict[str, dict] = {}
        self._groups: Dict[str, List[str]] = {}
        self._sources: Dict[str, Path] = {}
        self._loaded = False

    def load(self) -> None:
        root = self._config_dir / "scenarios.yaml"
        if not root.is_file():
            raise ScenarioCatalogError(
                f"Scenario catalog entry not found: {root}"
            )
        root_data = self._read_yaml(root)
        unexpected = set(root_data) - {"version", "includes"}
        if unexpected:
            raise ScenarioCatalogError(
                "scenarios.yaml may only contain version and includes; "
                f"found: {', '.join(sorted(map(str, unexpected)))}"
            )
        includes = root_data.get("includes")
        if not isinstance(includes, list) or not includes:
            raise ScenarioCatalogError(
                "scenarios.yaml includes must be a non-empty list"
            )
        files: List[Path] = []
        for pattern in includes:
            if not isinstance(pattern, str) or not pattern.strip():
                raise ScenarioCatalogError(
                    "scenario include patterns must be non-empty strings"
                )
            files.extend(self._expand_include(pattern))

        scenarios: Dict[str, dict] = {}
        groups: Dict[str, List[str]] = {}
        sources: Dict[str, Path] = {}
        for path in dict.fromkeys(files):
            data = self._read_yaml(path)
            entries = data.get("scenarios")
            if entries is None and data.get("scenario") is not None:
                entries = [data["scenario"]]
            if not isinstance(entries, list):
                raise ScenarioCatalogError(
                    f"{path}: expected 'scenario' or 'scenarios'"
                )
            for entry in entries:
                if not isinstance(entry, dict):
                    raise ScenarioCatalogError(f"{path}: scenario must be an object")
                self._validate_scenario(entry, path)
                scenario_id = entry["id"]
                if scenario_id in scenarios:
                    raise ScenarioCatalogError(
                        f"duplicate scenario id {scenario_id!r}: "
                        f"{sources[scenario_id]} and {path}"
                    )
                scenarios[scenario_id] = entry
                sources[scenario_id] = path
                group = entry.get("group") or entry.get("category") or "ungrouped"
                groups.setdefault(str(group), []).append(scenario_id)
        if not scenarios:
            raise ScenarioCatalogError("scenario catalog contains no scenarios")

        self._scenarios = scenarios
        self._groups = groups
        self._sources = sources
        self._loaded = True

    def _expand_include(self, pattern: str) -> List[Path]:
        normalized = pattern.replace("\\", "/")
        if Path(normalized).is_absolute() or ".." in Path(normalized).parts:
            raise ScenarioCatalogError(f"unsafe scenario include: {pattern!r}")
        matches = sorted(
            path.resolve()
            for path in self._config_dir.glob(normalized)
            if path.is_file() and path.suffix in {".yaml", ".yml"}
        )
        config_root = self._config_dir.resolve()
        for path in matches:
            try:
                path.relative_to(config_root)
            except ValueError as exc:
                raise ScenarioCatalogError(
                    f"scenario include escapes config directory: {path}"
                ) from exc
        if not matches:
            raise ScenarioCatalogError(
                f"scenario include matched no files: {pattern!r}"
            )
        return matches

    @staticmethod
    def _read_yaml(path: Path) -> Mapping:
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as exc:
            raise ScenarioCatalogError(f"failed to load {path}: {exc}") from exc
        if not isinstance(data, Mapping):
            raise ScenarioCatalogError(f"{path}: YAML root must be an object")
        return data

    def _validate_scenario(self, scenario: dict, path: Path) -> None:
        required = ("id", "name", "icon", "color", "description", "category")
        missing = [name for name in required if not scenario.get(name)]
        if missing:
            raise ScenarioCatalogError(
                f"{path}: scenario is missing fields: {', '.join(missing)}"
            )
        scenario_id = str(scenario["id"])
        if "enabled" in scenario and not isinstance(scenario["enabled"], bool):
            raise ScenarioCatalogError(
                f"{path}: scenario {scenario_id} enabled must be a boolean"
            )
        if "listed" in scenario and not isinstance(scenario["listed"], bool):
            raise ScenarioCatalogError(
                f"{path}: scenario {scenario_id} listed must be a boolean"
            )
        if scenario.get("listed") is False and scenario.get("enabled", True):
            raise ScenarioCatalogError(
                f"{path}: unlisted scenario {scenario_id} must be disabled"
            )
        if (
            scenario.get("enabled") is False
            and not str(scenario.get("availability_reason") or "").strip()
        ):
            raise ScenarioCatalogError(
                f"{path}: disabled scenario {scenario_id} requires "
                "availability_reason"
            )
        pipeline = scenario.get("pipeline")
        if not isinstance(pipeline, dict):
            raise ScenarioCatalogError(
                f"{path}: scenario {scenario_id} requires pipeline"
            )
        if pipeline.get("custom") or scenario_id in {"mixed", "custom-orchestrate"}:
            raise ScenarioCatalogError(
                f"{path}: runtime-defined workflow {scenario_id!r} is disabled"
            )
        errors = self._compiler.compile(pipeline)
        if errors:
            raise ScenarioCatalogError(
                f"{path}: scenario {scenario_id} is invalid: "
                + "; ".join(errors)
            )

    def _ensure_loaded(self) -> None:
        if not self._loaded:
            self.load()

    def get(self, scenario_id: str) -> Optional[dict]:
        self._ensure_loaded()
        return self._scenarios.get(scenario_id)

    def list_all(self) -> List[dict]:
        self._ensure_loaded()
        return list(self._scenarios.values())

    def list_groups(self) -> Dict[str, List[str]]:
        self._ensure_loaded()
        return {
            group: list(scenario_ids)
            for group, scenario_ids in self._groups.items()
        }

    def source_for(self, scenario_id: str) -> Optional[Path]:
        self._ensure_loaded()
        return self._sources.get(scenario_id)

    def is_enabled(self, scenario_id: str) -> bool:
        self._ensure_loaded()
        scenario = self._scenarios.get(scenario_id)
        return bool(scenario and scenario.get("enabled", True))
