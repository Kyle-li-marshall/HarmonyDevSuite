"""Step 9 tests: ScenarioCatalog, WorkflowCompiler, WorkflowEngine."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.scenario_catalog import ScenarioCatalog
from services.workflow_compiler import WorkflowCompiler
from services.workflow_engine import WorkflowEngine, WorkflowNodeStatus


class TestScenarioCatalog(unittest.TestCase):

    def test_load_from_yaml(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config"
            cfg.mkdir()
            (cfg / "scenarios.yaml").write_text(
                "scenarios:\n  - id: test-scenario\n    name: Test\n    category: test\n",
                encoding="utf-8",
            )
            cat = ScenarioCatalog(cfg)
            cat.load()
            self.assertIsNotNone(cat.get("test-scenario"))
            self.assertIn("test", cat.list_groups())

    def test_load_from_split_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config"
            sdir = cfg / "scenarios" / "migration"
            sdir.mkdir(parents=True)
            (sdir / "android.yaml").write_text(
                "scenarios:\n  - id: android-migrate\n    name: Android\n    group: migration\n",
                encoding="utf-8",
            )
            cat = ScenarioCatalog(cfg)
            cat.load()
            self.assertIsNotNone(cat.get("android-migrate"))
            self.assertIn("migration", cat.list_groups())

    def test_is_enabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config"
            cfg.mkdir()
            (cfg / "scenarios.yaml").write_text(
                "scenarios:\n  - id: enabled\n    name: E\n  - id: disabled\n    name: D\n    enabled: false\n",
                encoding="utf-8",
            )
            cat = ScenarioCatalog(cfg)
            cat.load()
            self.assertTrue(cat.is_enabled("enabled"))
            self.assertFalse(cat.is_enabled("disabled"))


class TestWorkflowCompiler(unittest.TestCase):

    def test_valid_workflow(self):
        wf = {"nodes": [
            {"id": "analyze", "type": "agent"},
            {"id": "migrate", "type": "agent", "depends_on": ["analyze"]},
        ]}
        errors = WorkflowCompiler().compile(wf)
        self.assertEqual(errors, [])

    def test_duplicate_node_id(self):
        wf = {"nodes": [
            {"id": "n1", "type": "agent"},
            {"id": "n1", "type": "agent"},
        ]}
        errors = WorkflowCompiler().compile(wf)
        self.assertTrue(any("duplicate" in e for e in errors))

    def test_invalid_node_type(self):
        wf = {"nodes": [{"id": "n1", "type": "benchmark"}]}
        errors = WorkflowCompiler().compile(wf)
        self.assertTrue(any("type" in e for e in errors))

    def test_cycle_detected(self):
        wf = {"nodes": [
            {"id": "a", "type": "agent", "depends_on": ["b"]},
            {"id": "b", "type": "agent", "depends_on": ["a"]},
        ]}
        errors = WorkflowCompiler().compile(wf)
        self.assertTrue(any("cycle" in e.lower() for e in errors))

    def test_empty_workflow(self):
        errors = WorkflowCompiler().compile({"nodes": []})
        self.assertTrue(len(errors) > 0)


class TestWorkflowEngine(unittest.TestCase):

    def test_all_nodes_ready_without_selection(self):
        nodes = [{"id": "a", "type": "agent"}, {"id": "b", "type": "command"}]
        statuses = WorkflowEngine().prepare_nodes(nodes)
        self.assertEqual(statuses["a"], WorkflowNodeStatus.READY)
        self.assertEqual(statuses["b"], WorkflowNodeStatus.READY)

    def test_pending_with_dependencies(self):
        nodes = [
            {"id": "a", "type": "agent"},
            {"id": "b", "type": "agent", "depends_on": ["a"]},
        ]
        statuses = WorkflowEngine().prepare_nodes(nodes)
        self.assertEqual(statuses["a"], WorkflowNodeStatus.READY)
        self.assertEqual(statuses["b"], WorkflowNodeStatus.PENDING)

    def test_selected_subset_includes_closure(self):
        nodes = [
            {"id": "a", "type": "agent"},
            {"id": "b", "type": "agent", "depends_on": ["a"]},
            {"id": "c", "type": "agent"},
        ]
        statuses = WorkflowEngine().prepare_nodes(nodes, selected_node_ids=["b"])
        self.assertEqual(statuses["a"], WorkflowNodeStatus.READY)
        self.assertEqual(statuses["b"], WorkflowNodeStatus.READY)
        self.assertEqual(statuses["c"], WorkflowNodeStatus.SKIPPED)

    def test_check_preconditions(self):
        nodes = [{"id": "a", "type": "agent"}, {"id": "b", "type": "agent", "depends_on": ["a"]}]
        engine = WorkflowEngine()
        statuses = {"a": WorkflowNodeStatus.SUCCEEDED, "b": WorkflowNodeStatus.PENDING}
        self.assertTrue(engine.check_preconditions("b", nodes, statuses))
        statuses["a"] = WorkflowNodeStatus.FAILED
        self.assertFalse(engine.check_preconditions("b", nodes, statuses))


if __name__ == "__main__":
    unittest.main()
