from __future__ import annotations

import asyncio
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
    def test_scope_bind_materializes_selection_and_finishes_without_agent(self):
        custom_prompt = '''
FEATURE TREE SELECTION (UI SELECTED SCOPE):
```json
{"selectedPaths":["Home > Feed"],"expandedFeatures":[{"path":"Home > Feed","source_file":"app/src/main/java/Feed.kt"}]}
```
'''
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            android = root / "android"
            source = android / "app/src/main/java/Feed.kt"
            source.parent.mkdir(parents=True)
            source.write_text("class Feed", encoding="utf-8")
            target = root / "target"
            target.mkdir()
            output = target / "test_pipeline_outputs/task-a"
            runner = AgentRunner()
            runner._agent_available = lambda: (True, "/unused/agent")

            async def collect():
                return [line async for line in runner.run_e2e(
                    [PipelineNode(id="scope-bind", name="Scope bind")],
                    str(android), str(target), str(output), custom_prompt,
                )]

            lines = asyncio.run(collect())

            preflight = output / ".a2c/kmp-migration/nodes/preflight"
            self.assertTrue((preflight / "feature_scope_selection.json").is_file())
            self.assertTrue((preflight / "scope_binding.json").is_file())
            self.assertTrue(
                (output / ".a2c/kmp-migration/source_analysis/scope_binding.json").is_file()
            )
            self.assertFalse(any("Launching:" in line for line in lines))
            self.assertIn("platform-only pre-flight completed", "\n".join(lines))

    def test_scope_bind_fails_fast_when_feature_selection_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            android = root / "android"
            target = root / "target"
            android.mkdir()
            target.mkdir()
            runner = AgentRunner()
            runner._agent_available = lambda: (True, "/unused/agent")

            async def collect():
                return [line async for line in runner.run_e2e(
                    [PipelineNode(id="scope-bind", name="Scope bind")],
                    str(android), str(target), str(target / "outputs/task-a"), "",
                )]

            with self.assertRaisesRegex(RuntimeError, "Feature scope selection is missing"):
                asyncio.run(collect())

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
            self.assertTrue(
                (
                    output_root
                    / ".a2c/kmp-migration/source_analysis/feature_scope_selection.json"
                ).is_file()
            )
            self.assertTrue(
                (
                    output_root
                    / ".a2c/kmp-migration/source_analysis/scope_binding.json"
                ).is_file()
            )
            self.assertFalse((shared_preflight / "feature_scope_selection.json").exists())
            self.assertFalse((shared_preflight / "scope_binding.json").exists())

    def test_scope_binding_does_not_fallback_to_legacy_shared_a2c(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            android_root = root / "android"
            source_file = android_root / "app/src/main/java/com/example/Legacy.kt"
            source_file.parent.mkdir(parents=True)
            source_file.write_text("class Legacy\n", encoding="utf-8")
            target_root = root / "target"
            output_root = target_root / "test_pipeline_outputs" / "task-a"
            legacy_selection = (
                target_root
                / ".a2c/kmp-migration/nodes/preflight/feature_scope_selection.json"
            )
            legacy_selection.parent.mkdir(parents=True)
            legacy_selection.write_text(
                '{"selectedPaths":["Legacy"],'
                '"sourceFiles":["app/src/main/java/com/example/Legacy.kt"]}',
                encoding="utf-8",
            )

            result = AgentRunner()._materialize_scope_binding(
                str(android_root),
                str(target_root),
                str(output_root),
            )

            private_preflight = (
                output_root / ".a2c/kmp-migration/nodes/preflight"
            )
            self.assertIsNone(result)
            self.assertFalse((private_preflight / "scope_binding.json").exists())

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

        self.assertIn("VALIDATION RESULT CONTRACT", prompt)
        self.assertIn("validation_gap_report.json", prompt)
        self.assertIn("PASSED | NEEDS_MIGRATION_FIX | BLOCKED | FAILED", prompt)
        self.assertIn("top-level blockingIssues JSON array", prompt)
        self.assertIn("Do not use gaps or gapSummary as a substitute", prompt)
        self.assertIn("contract_route_revision_required", prompt)
        self.assertIn("smallest target-route reconciliation", prompt)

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
        self.assertNotIn("migration_fix_report.json", prompt)
        self.assertIn("records changed production sources automatically", prompt)
        self.assertIn("Do not expand scope beyond", prompt)
        self.assertIn("contract_route_revision_required", prompt)
        self.assertIn("The control plane audits this amendment", prompt)

    def test_agent_workspace_is_task_private_with_project_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            android_root = root / "NewPipe"
            target_root = root / "newpipe-kmp"
            output_root = target_root / "test_pipeline_outputs" / "task-a"
            android_root.mkdir()
            target_root.mkdir()

            workspace = AgentRunner()._prepare_agent_workspace(
                str(android_root),
                str(target_root),
                str(output_root),
            )

            workspace_root = (output_root / "agent_workspace").resolve()
            self.assertEqual(str(workspace_root), workspace.execution_dir)
            self.assertEqual(str(workspace_root / "android_source"), workspace.android_path)
            self.assertEqual(str(workspace_root / "target_project"), workspace.target_path)
            self.assertEqual(android_root.resolve(), (workspace_root / "android_source").resolve())
            self.assertEqual(target_root.resolve(), (workspace_root / "target_project").resolve())

    def test_kmp_prompt_forbids_global_scans(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_root = root / "target" / "test_pipeline_outputs" / "task-a"
            workspace_root = (output_root / "agent_workspace").resolve()
            prompt = AgentRunner().build_e2e_prompt(
                [PipelineNode(id="diff-analyze", name="差异分析", skill="android-project-analyst-team")],
                str(workspace_root / "android_source"),
                str(workspace_root / "target_project"),
                str(output_root),
                str(workspace_root),
            )

        self.assertIn("TASK WORKSPACE BOUNDARY", prompt)
        self.assertIn("Do not run glob/find/search from `/`, `/Users`, or `/Users/bytedance`", prompt)
        self.assertIn("./android_source", prompt)
        self.assertIn("./target_project", prompt)

    def test_workspace_alias_replacement_preserves_task_output_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            android_root = root / "NewPipe"
            target_root = root / "newpipe-kmp"
            output_root = target_root / "test_pipeline_outputs" / "task-a"
            workspace = AgentRunner()._prepare_agent_workspace(
                str(android_root),
                str(target_root),
                str(output_root),
            )
            workspace_root = Path(workspace.execution_dir)
            prompt = (
                f"Android source project: {android_root}\n"
                f"Target project: {target_root}\n"
                f"Output directory: {output_root}\n"
                f"Canonical KMP artifact root: {output_root}/.a2c/kmp-migration\n"
            )

            fixed = AgentRunner._apply_workspace_aliases_to_prompt(
                prompt,
                str(android_root),
                str(android_root),
                str(target_root),
                workspace,
                str(output_root),
            )

        self.assertIn(f"Android source project: {workspace_root}/android_source", fixed)
        self.assertIn(f"Target project: {workspace_root}/target_project", fixed)
        self.assertIn(f"Output directory: {output_root}", fixed)
        self.assertIn(f"Canonical KMP artifact root: {output_root}/.a2c/kmp-migration", fixed)
        self.assertNotIn(f"{workspace_root}/target_project/test_pipeline_outputs", fixed)


if __name__ == "__main__":
    unittest.main()
