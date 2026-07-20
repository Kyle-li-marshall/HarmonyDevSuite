from __future__ import annotations

from pathlib import Path

import yaml


BACKEND_ROOT = Path(__file__).resolve().parents[1]
SCENARIOS_PATH = BACKEND_ROOT / "config" / "scenarios.yaml"
SCENARIO_ID = "full-migration-android-to-kmp-validate-loop"


def test_full_kmp_validate_loop_scenario_has_only_three_migration_nodes():
    data = yaml.safe_load(SCENARIOS_PATH.read_text(encoding="utf-8"))
    scenario = next(
        item for item in data["scenarios"] if item["id"] == SCENARIO_ID
    )
    nodes = scenario["pipeline"]["nodes"]

    assert [node["id"] for node in nodes] == ["analyze", "migrate", "validate"]
    assert all(node.get("execution_mode") != "direct" for node in nodes)
    assert not any(node.get("skill") == "testcase-gen" for node in nodes)

    validate = nodes[-1]
    assert validate["depends_on"] == ["migrate"]
    assert validate["loop_back_to"] == "migrate"
    assert validate["max_rounds"] == 3
