from __future__ import annotations

import unittest
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import yaml

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.benchmark_score_service import BenchmarkScoreService
from services.scenario_catalog import ScenarioCatalog


class BenchmarkIncrementalNodeTests(unittest.TestCase):
    def test_benchmark_reuses_incremental_nodes_without_loop_or_test_nodes(self):
        catalog = ScenarioCatalog(BACKEND_ROOT / "config")
        scenario = catalog.get("full-migration-android-to-kmp-benchmark")
        self.assertIsNotNone(
            scenario,
            "benchmark scenario must be present in the compiled static catalog",
        )
        nodes = scenario["pipeline"]["nodes"]

        self.assertEqual([
            "benchmark-prepare",
            "scope-bind",
            "diff-analyze",
            "incremental-migrate",
            "validate",
            "benchmark-artifact-normalize",
            "benchmark-score",
        ], [node["id"] for node in nodes])
        self.assertEqual({
            "benchmark-prepare": [],
            "scope-bind": ["benchmark-prepare"],
            "diff-analyze": ["scope-bind"],
            "incremental-migrate": ["diff-analyze"],
            "validate": ["incremental-migrate"],
            "benchmark-artifact-normalize": ["validate"],
            "benchmark-score": ["benchmark-artifact-normalize"],
        }, {node["id"]: node.get("depends_on", []) for node in nodes})
        self.assertTrue(
            all(node["type"] in {"agent", "command"} for node in nodes)
        )
        self.assertTrue(all("loop_back_to" not in node for node in nodes))
        self.assertFalse(
            {"test-design", "test-execution", "report"}.intersection(
                node["id"] for node in nodes
            )
        )

    def test_benchmark_prepare_materializes_scope_selection_for_scope_bind(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            output = root / "target" / "test_pipeline_outputs" / "task-a"
            source_file = source / "app/src/main/java/example/AccountsFragment.kt"
            source_file.parent.mkdir(parents=True)
            source_file.write_text("class AccountsFragment", encoding="utf-8")
            task = SimpleNamespace(
                android_project_path=str(source),
                assets_output_path=str(output),
            )
            benchmark = {
                "scope": {
                    "name": "accounts_list",
                    "entry_points": [
                        "app/src/main/java/example/AccountsFragment.kt",
                        "feature/accounts/src/commonMain/example/AccountsScreen.kt",
                    ],
                },
            }

            written = BenchmarkScoreService().materialize_benchmark_scope_selection(
                task,
                benchmark,
            )

            canonical = (
                output / ".a2c/kmp-migration/nodes/preflight/feature_scope_selection.json"
            )
            selection = yaml.safe_load(canonical.read_text(encoding="utf-8"))

        self.assertIn(canonical.resolve(), [Path(path).resolve() for path in written])
        self.assertEqual("benchmark-contract", selection["selectionMode"])
        self.assertEqual(
            ["app/src/main/java/example/AccountsFragment.kt"],
            selection["sourceFiles"],
        )
        self.assertEqual(1, selection["featureCount"])


if __name__ == "__main__":
    unittest.main()
