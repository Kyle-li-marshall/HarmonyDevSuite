import json
from pathlib import Path
import sys
import tempfile
import unittest


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.agent_runner import AgentRunner


class HomeTransScopeBindingTests(unittest.TestCase):
    def test_hometrans_selection_and_binding_use_hometrans_artifact_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            android = root / "android"
            target = root / "target"
            output = root / "output"
            source = android / "app/src/main/java/example/HomeActivity.kt"
            source.parent.mkdir(parents=True)
            source.write_text("class HomeActivity", encoding="utf-8")

            selection = {
                "selectedPaths": ["首页"],
                "expandedFeatures": [
                    {
                        "path": "首页",
                        "name": "首页",
                        "source_file": "app/src/main/java/example/HomeActivity.kt",
                    }
                ],
                "featureCount": 1,
            }
            prompt = (
                "FEATURE TREE SELECTION (UI SELECTED SCOPE):\n"
                f"```json\n{json.dumps(selection, ensure_ascii=False)}\n```"
            )

            runner = AgentRunner()
            materialized = runner._materialize_feature_scope_selection(
                str(target), str(output), prompt, artifact_family="hometrans"
            )
            self.assertIsNotNone(materialized)
            bound = runner._materialize_scope_binding(
                str(android), str(target), str(output), artifact_family="hometrans"
            )
            self.assertIsNotNone(bound)

            artifact_root = output / ".a2c/hometrans"
            self.assertTrue(
                (artifact_root / "nodes/preflight/feature_scope_selection.json").is_file()
            )
            binding_path = artifact_root / "scope_binding.json"
            self.assertTrue(binding_path.is_file())
            binding = json.loads(binding_path.read_text(encoding="utf-8"))
            self.assertEqual("hometrans", binding["targetPipeline"])
            self.assertNotIn("KMP", binding_path.read_text(encoding="utf-8"))
            self.assertFalse((output / ".a2c/kmp-migration").exists())


if __name__ == "__main__":
    unittest.main()
