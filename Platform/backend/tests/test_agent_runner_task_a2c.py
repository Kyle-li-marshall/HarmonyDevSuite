from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import PipelineNode
from services.agent_runner import AgentRunner


class AgentRunnerTaskA2CTests(unittest.TestCase):
    def test_kmp_prompt_uses_task_private_a2c_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            android_root = root / "android"
            target_root = root / "target"
            output_root = target_root / "test_pipeline_outputs" / "task-a"
            nodes = [
                PipelineNode(id="feature-scope", name="Feature scope"),
                PipelineNode(id="scope-bind", name="Scope bind"),
                PipelineNode(
                    id="diff-analyze",
                    name="Analyze",
                    skill="android-project-analyst-team",
                ),
            ]

            prompt = AgentRunner().build_e2e_prompt(
                nodes,
                str(android_root),
                str(target_root),
                str(output_root),
            )

        private_root = f"{output_root}/.a2c/kmp-migration"
        shared_root = f"{target_root}/.a2c/kmp-migration"
        self.assertIn(f"Canonical KMP artifact root:\n  {private_root}", prompt)
        self.assertIn(
            f"Canonical KMP orchestration artifacts MUST be written under: {private_root}",
            prompt,
        )
        self.assertIn(
            f"canonical: {private_root}/nodes/preflight/feature_scope_selection.json",
            prompt,
        )
        self.assertNotIn(f"Canonical KMP artifact root:\n  {shared_root}", prompt)
        self.assertNotIn(
            f"canonical: {shared_root}/nodes/preflight/feature_scope_selection.json",
            prompt,
        )

    def test_preflight_materialization_writes_task_private_a2c_only(self):
        custom_prompt = """
FEATURE TREE SELECTION (UI SELECTED SCOPE):
```json
{
  "selectedPaths": ["Home > Feed"],
  "expandedFeatures": [
    {
      "path": "Home > Feed",
      "name": "Feed",
      "source_file": "app/src/main/java/com/example/FeedFragment.kt"
    }
  ],
  "sourceFiles": ["app/src/main/java/com/example/FeedFragment.kt"],
  "featureCount": 1
}
```
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            android_root = root / "android"
            source_file = android_root / "app" / "src" / "main" / "java" / "com" / "example" / "FeedFragment.kt"
            source_file.parent.mkdir(parents=True)
            source_file.write_text("class FeedFragment\n", encoding="utf-8")
            target_root = root / "target"
            output_root = target_root / "test_pipeline_outputs" / "task-a"

            runner = AgentRunner()
            runner._materialize_feature_scope_selection(
                str(target_root),
                str(output_root),
                custom_prompt,
            )
            runner._materialize_scope_binding(
                str(android_root),
                str(target_root),
                str(output_root),
            )

            private_preflight = output_root / ".a2c" / "kmp-migration" / "nodes" / "preflight"
            shared_preflight = target_root / ".a2c" / "kmp-migration" / "nodes" / "preflight"

            self.assertTrue((private_preflight / "feature_scope_selection.json").is_file())
            self.assertTrue((private_preflight / "scope_binding.json").is_file())
            self.assertTrue((output_root / "source_analysis" / "feature_scope_selection.json").is_file())
            self.assertTrue((output_root / "source_analysis" / "scope_binding.json").is_file())
            self.assertFalse((shared_preflight / "feature_scope_selection.json").exists())
            self.assertFalse((shared_preflight / "scope_binding.json").exists())

    def test_validate_prompt_requires_gap_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_root = root / "target" / "test_pipeline_outputs" / "task-a"
            prompt = AgentRunner().build_e2e_prompt(
                [PipelineNode(id="validate", name="代码验证", skill="kmp-test-validator-team")],
                str(root / "android"),
                str(root / "target"),
                str(output_root),
            )

        self.assertIn("VALIDATION GAP REPORT CONTRACT", prompt)
        self.assertIn("validation_gap_report.json", prompt)
        self.assertIn("PASSED | NEEDS_MIGRATION_FIX | BLOCKED | FAILED", prompt)

    def test_migrate_prompt_includes_fix_mode_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_root = root / "target" / "test_pipeline_outputs" / "task-a"
            prompt = AgentRunner().build_e2e_prompt(
                [PipelineNode(id="incremental-migrate", name="增量迁移实现", skill="android-to-kmp-migrator-team")],
                str(root / "android"),
                str(root / "target"),
                str(output_root),
            )

        self.assertIn("MIGRATION FIX MODE", prompt)
        self.assertIn("migration_fix_request.json", prompt)
        self.assertIn("migration_fix_report.json", prompt)
        self.assertIn("Do not expand scope beyond", prompt)


if __name__ == "__main__":
    unittest.main()
