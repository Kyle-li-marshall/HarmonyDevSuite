from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = ROOT / "Platform/backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.scenario_catalog import ScenarioCatalog
from services.agent_adapters import AgentAdapterRegistry
from services.workflow_compiler import WorkflowCompiler


class DfxPerformanceScenarioContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = ScenarioCatalog(BACKEND_ROOT / "config")
        cls.compiler = WorkflowCompiler(
            schema_path=BACKEND_ROOT / "config/workflow.schema.json"
        )
        cls.adapters = AgentAdapterRegistry.with_defaults(
            executable_resolver=lambda _name: "test-executable"
        )

    def _scenario(self, scenario_id: str) -> dict:
        scenario = self.catalog.get(scenario_id)
        self.assertIsNotNone(scenario, f"missing static scenario: {scenario_id}")
        return scenario

    def _assert_independent_single_node(self, scenario: dict, node_id: str) -> dict:
        self.assertEqual("dfx-performance", scenario["group"])
        nodes = scenario["pipeline"]["nodes"]
        self.assertEqual([node_id], [node["id"] for node in nodes])
        self.assertEqual([], nodes[0]["depends_on"])
        self.assertEqual("agent", nodes[0]["type"])
        self.assertEqual([], self.compiler.compile(scenario["pipeline"]))
        requirements = set(nodes[0]["agent"]["requires"])
        for adapter_name in scenario["supported_agents"]:
            self.assertTrue(
                requirements <= set(self.adapters.get(adapter_name).capabilities),
                f"{adapter_name} lacks {requirements}",
            )
        return nodes[0]

    def test_hyperstartup_is_an_independent_matrix_skill_scenario(self):
        scenario = self._scenario("dfx-hyperstartup-adaptation")
        node = self._assert_independent_single_node(
            scenario, "hyperstartup-adaptation"
        )
        inputs = scenario["pipeline"]["inputs"]
        self.assertEqual(
            "hmos-hyperstartup-adaptation",
            inputs["hyperstartup-adaptation_skill"]["default"],
        )
        self.assertTrue(inputs["harmony_project_path"]["required"])
        self.assertFalse(inputs["device_id"]["required"])
        self.assertEqual(
            {"skill", "mcp", "structured_events"},
            set(node["agent"]["requires"]),
        )
        self.assertEqual(
            {"adaptation_report", "adaptation_summary", "process_log"},
            set(node["outputs"]),
        )

    def test_mem_optimize_is_an_independent_npm_skill_scenario(self):
        scenario = self._scenario("dfx-memory-optimize")
        node = self._assert_independent_single_node(scenario, "memory-optimize")
        inputs = scenario["pipeline"]["inputs"]
        self.assertEqual("mem-optimize", inputs["memory-optimize_skill"]["default"])
        self.assertTrue(inputs["memory_evidence_path"]["required"])
        self.assertFalse(inputs["source_project_path"]["required"])
        self.assertEqual(
            {"optimization_report", "optimization_items"}, set(node["outputs"])
        )
        self.assertEqual(
            "${workflow.inputs.memory-optimize_skill}", node["agent"]["skill"]
        )
        self.assertFalse(any("${nodes." in value["path"] for value in node["inputs"].values()))


if __name__ == "__main__":
    unittest.main()
