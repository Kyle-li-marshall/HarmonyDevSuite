"""Contract tests for the d2c-figma-to-arkui scenario after splitting
screenshot/layout-tree capture into a dedicated ``arkui-capture`` node.

These tests assert the declarative workflow contract only — they do not
execute agents or emulators. They guard:

* The catalog loads the scenario and the node ordering/dependencies are as
  designed.
* ``arkui-capture`` sits between ``ui-generate`` and ``fidelity-score``.
* ``fidelity-score`` receives the three required screenshot+layout-tree
  pairs (Figma reference, React reference, HarmonyOS implementation).
* The remediation back-edge still targets ``ui-generate`` and the repair
  region now spans ``arkui-capture``.
"""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.scenario_catalog import ScenarioCatalog

SCENARIO_ID = "d2c-figma-to-arkui"


def _node(scenario: dict, node_id: str) -> dict:
    for node in scenario["pipeline"]["nodes"]:
        if node["id"] == node_id:
            return node
    raise AssertionError(f"node {node_id} not found in scenario {SCENARIO_ID}")


class D2CFigmaToArkUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenario = ScenarioCatalog(BACKEND_ROOT / "config").get(SCENARIO_ID)
        cls.assertIsNotNone(cls.scenario, f"scenario {SCENARIO_ID} not found")

    def test_node_ids_and_order(self):
        nodes = self.scenario["pipeline"]["nodes"]
        self.assertEqual(
            [
                "figma-fetch",
                "react-preview",
                "harmony-shell",
                "ui-generate",
                "arkui-capture",
                "fidelity-score",
                "verify",
            ],
            [node["id"] for node in nodes],
        )

    def test_arkui_capture_sits_between_ui_generate_and_fidelity_score(self):
        arkui = _node(self.scenario, "arkui-capture")
        self.assertEqual(arkui["depends_on"], ["ui-generate", "harmony-shell"])
        self.assertEqual(arkui["type"], "agent")
        self.assertEqual(arkui["agent"]["skill"], "arkui-capture")

        fidelity = _node(self.scenario, "fidelity-score")
        self.assertEqual(fidelity["depends_on"], ["arkui-capture"])

    def test_arkui_capture_outputs_are_declared(self):
        arkui = _node(self.scenario, "arkui-capture")
        outputs = {name: spec for name, spec in arkui["outputs"].items()}
        for required in (
            "result",
            "screenshot",
            "layout_tree",
            "contact_sheet",
            "rounds_manifest",
        ):
            self.assertIn(required, outputs)
            self.assertTrue(
                outputs[required]["required"],
                f"{required} output must be required",
            )
        self.assertTrue(
            all(
                str(spec["path"]).startswith("nodes/arkui-capture/")
                for spec in outputs.values()
            ),
            "arkui-capture outputs must live inside the node directory",
        )

    def test_arkui_capture_receives_remediation_feedback(self):
        arkui = _node(self.scenario, "arkui-capture")
        feedback = arkui["inputs"].get("remediation_feedback")
        self.assertIsNotNone(feedback)
        self.assertEqual(feedback["path"], "${remediation.feedback}")
        self.assertFalse(feedback["required"])

    def test_fidelity_score_receives_three_screenshot_layout_pairs(self):
        fidelity = _node(self.scenario, "fidelity-score")
        inputs = fidelity["inputs"]

        expected = {
            "reference_preview": (
                "${nodes.figma-fetch.outputs.preview}",
                "file",
                True,
            ),
            "reference_layout_tree": (
                "${nodes.figma-fetch.outputs.metadata}",
                "json",
                True,
            ),
            "react_screenshot": (
                "${nodes.react-preview.outputs.screenshot}",
                "file",
                True,
            ),
            "react_layout_tree": (
                "${nodes.react-preview.outputs.layout_tree}",
                "json",
                True,
            ),
            "impl_screenshot": (
                "${nodes.arkui-capture.outputs.screenshot}",
                "file",
                True,
            ),
            "impl_layout_tree": (
                "${nodes.arkui-capture.outputs.layout_tree}",
                "json",
                True,
            ),
        }
        for name, (path, type_, required) in expected.items():
            self.assertIn(name, inputs, f"missing input {name}")
            spec = inputs[name]
            self.assertEqual(spec["path"], path)
            self.assertEqual(spec["type"], type_)
            self.assertEqual(spec["required"], required)

        # contact sheet is optional (used later, not required this pass)
        self.assertIn("impl_contact_sheet", inputs)
        self.assertFalse(inputs["impl_contact_sheet"]["required"])

    def test_fidelity_score_no_longer_directly_consumes_shell_or_generate(self):
        fidelity = _node(self.scenario, "fidelity-score")
        inputs = fidelity["inputs"]
        self.assertNotIn("shell_project", inputs)
        self.assertNotIn("ui_generate_result", inputs)
        self.assertNotIn("preview", inputs)

    def test_verify_remediation_back_to_ui_generate(self):
        verify = _node(self.scenario, "verify")
        remediation = verify["remediation"]
        self.assertEqual(remediation["back_to"], "ui-generate")
        self.assertEqual(remediation["max_rounds"], 3)


if __name__ == "__main__":
    unittest.main()
