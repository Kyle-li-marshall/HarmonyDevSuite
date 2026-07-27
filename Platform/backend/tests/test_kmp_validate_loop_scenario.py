from __future__ import annotations

from pathlib import Path
import sys
import unittest


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.scenario_catalog import ScenarioCatalog


SCENARIO_ID = "full-migration-android-to-kmp-validate-loop"


class KmpValidateWorkflowContractTests(unittest.TestCase):
    def test_has_only_three_declarative_nodes(self):
        scenario = ScenarioCatalog(BACKEND_ROOT / "config").get(SCENARIO_ID)
        self.assertIsNotNone(scenario)
        nodes = scenario["pipeline"]["nodes"]

        self.assertEqual(
            ["analyze", "migrate", "validate"],
            [node["id"] for node in nodes],
        )
        self.assertEqual(
            [[], ["analyze"], ["migrate"]],
            [node.get("depends_on", []) for node in nodes],
        )
        self.assertTrue(all(node["type"] == "agent" for node in nodes))
        self.assertTrue(all("execution_mode" not in node for node in nodes))
        self.assertTrue(all("loop_back_to" not in node for node in nodes))
        self.assertTrue(all("max_rounds" not in node for node in nodes))
        self.assertFalse(any(node.get("skill") == "testcase-gen" for node in nodes))


if __name__ == "__main__":
    unittest.main()
