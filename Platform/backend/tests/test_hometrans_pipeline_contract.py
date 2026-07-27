from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = ROOT / "Platform/backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.scenario_catalog import ScenarioCatalog


ALLOWED_SKILLS = {
    "hmos-spec-generate",
    "hmos-batch-ui-align",
    "hmos-convert-pipeline",
    "hmos-fix-build-errors",
    "workflow-generalist",
}


def scenario_by_id(scenario_id: str) -> dict:
    scenario = ScenarioCatalog(BACKEND_ROOT / "config").get(scenario_id)
    if scenario is None:
        raise AssertionError(f"missing static scenario: {scenario_id}")
    return scenario


class HomeTransPipelineContractTests(unittest.TestCase):
    def assert_serial_hometrans_nodes(self, scenario: dict, expected_ids: list[str]) -> None:
        nodes = scenario["pipeline"]["nodes"]
        self.assertEqual(expected_ids, [node["id"] for node in nodes])
        for index, node in enumerate(nodes):
            expected_dependencies = [] if index == 0 else [nodes[index - 1]["id"]]
            self.assertEqual(expected_dependencies, node.get("depends_on", []))
            self.assertFalse(node.get("loop_back_to"))
            self.assertFalse(node.get("is_loop", False))
            self.assertIsNone(node.get("subagent_type"))
            self.assertIn(node["type"], {"agent", "command"})
            skill = node.get("agent", {}).get("skill")
            if skill:
                self.assertIn(skill, ALLOWED_SKILLS)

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
            [
                node.get("agent", {}).get("skill")
                for node in scenario["pipeline"]["nodes"]
            ],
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
                "workflow-generalist",
                "hmos-spec-generate",
                "hmos-batch-ui-align",
                "hmos-convert-pipeline",
                "hmos-fix-build-errors",
                None,
            ],
            [
                node.get("agent", {}).get("skill")
                for node in scenario["pipeline"]["nodes"]
            ],
        )


if __name__ == "__main__":
    unittest.main()
