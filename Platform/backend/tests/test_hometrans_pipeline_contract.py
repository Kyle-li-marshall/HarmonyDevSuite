from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[3]
SCENARIOS = ROOT / "Platform/backend/config/scenarios.yaml"
ALLOWED_SKILLS = {
    "hmos-spec-generate",
    "hmos-batch-ui-align",
    "hmos-convert-pipeline",
    "hmos-fix-build-errors",
}


def scenario_by_id(scenario_id: str) -> dict:
    data = yaml.safe_load(SCENARIOS.read_text(encoding="utf-8"))
    return next(item for item in data["scenarios"] if item["id"] == scenario_id)


class HomeTransPipelineContractTests(unittest.TestCase):
    def assert_serial_hometrans_nodes(self, scenario: dict, expected_ids: list[str]) -> None:
        nodes = scenario["pipeline"]["nodes"]
        self.assertEqual(expected_ids, [node["id"] for node in nodes])
        for node in nodes:
            self.assertFalse(node.get("depends_on"))
            self.assertFalse(node.get("loop_back_to"))
            self.assertFalse(node.get("is_loop", False))
            self.assertIsNone(node.get("subagent_type"))
            if node.get("skill"):
                self.assertIn(node["skill"], ALLOWED_SKILLS)

        serialized = repr(scenario)
        self.assertNotIn("AutoTestAgent", serialized)
        self.assertNotIn("hmos-integration-test", serialized)
        self.assertNotIn("android-to-arkts-ks", serialized)
        self.assertNotIn("android-to-kmp", serialized)

    def test_full_migration_uses_serial_hometrans_codegen_nodes(self):
        scenario = scenario_by_id("full-migration-android-to-arkts")
        self.assert_serial_hometrans_nodes(
            scenario,
            ["analyze", "ui-migrate", "migrate", "validate", "report"],
        )
        self.assertEqual(
            [
                "hmos-spec-generate",
                "hmos-batch-ui-align",
                "hmos-convert-pipeline",
                "hmos-fix-build-errors",
                None,
            ],
            [node.get("skill") for node in scenario["pipeline"]["nodes"]],
        )

    def test_incremental_migration_uses_serial_hometrans_codegen_nodes(self):
        scenario = scenario_by_id("incremental-android-to-arkts")
        self.assert_serial_hometrans_nodes(
            scenario,
            [
                "scope-bind",
                "diff-analyze",
                "ui-migrate",
                "incremental-migrate",
                "validate",
                "report",
            ],
        )
        self.assertEqual(
            [
                None,
                "hmos-spec-generate",
                "hmos-batch-ui-align",
                "hmos-convert-pipeline",
                "hmos-fix-build-errors",
                None,
            ],
            [node.get("skill") for node in scenario["pipeline"]["nodes"]],
        )


if __name__ == "__main__":
    unittest.main()
