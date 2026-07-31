"""Step 5 regression tests: atomic task.json persistence, restart semantics,
quarantine, legacy compat, path-traversal defence, and strict CAS revision.

Covers REL-01 (class-level state pollution), REL-02 (non-atomic overwrite,
silent corrupt-file swallow), REL-03 (faked terminal states on restart).
High-information-density: each test merges related assertions.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import (
    NodeStatus, Pipeline, PipelineNode, TaskExecution, TaskStatus,
)
from services.pipeline_service import PipelineService
from utils.safe_path import UnsafeAssetNameError


def _task(task_id="task-aaaaaaaa", status=TaskStatus.CREATED,
          scenario_name="test", nodes=None):
    return TaskExecution(
        id=task_id, scenario_id="test-scenario", scenario_name=scenario_name,
        status=status, pipeline=Pipeline(nodes=nodes or [PipelineNode(id="n1", name="n1")]),
        android_project_path="/tmp/src", target_project_path="/tmp/tgt",
        assets_output_path="/tmp/out",
    )

def _svc(tmp):
    return PipelineService(Path(tmp) / "data")


class TestStep5Persistence(unittest.TestCase):

    def test_instance_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = _svc(tmp), _svc(tmp)
            a._tasks["t1"] = _task("t1")
            b._tasks["t2"] = _task("t2")
            self.assertNotIn("t1", b._tasks)
            self.assertNotIn("t2", a._tasks)
            self.assertIsNot(a._task_write_lock("s"), b._task_write_lock("s"))

    def test_persist_new_layout_with_node_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = _svc(tmp)
            parent = PipelineNode(id="parent", name="parent")
            child = PipelineNode(id="child", name="child")
            task = _task("task-layout", nodes=[parent, child])
            svc._persist_task(task)
            td = svc._task_dir("task-layout")
            for sub in ("workspace", "nodes", "reports", "tmp", "task.log", "task.json"):
                self.assertTrue((td / sub).exists() or (td / sub).is_dir(), f"missing {sub}")
            for nid in ("parent", "child"):
                self.assertTrue((td / "nodes" / nid / "outputs").is_dir())
                self.assertTrue((td / "nodes" / nid / "gates").is_dir())
            self.assertFalse(svc._legacy_task_json_path("task-layout").exists())

    def test_revision_monotonic_rollback_and_concurrent(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = _svc(tmp)
            t = _task("task-rev")
            svc._persist_task(t)
            self.assertEqual(t.revision, 1)
            # Pre-write failure: _ensure_task_dir raises, revision unchanged
            with patch.object(
                svc.task_repository,
                "ensure_task_dir",
                side_effect=OSError("disk full"),
            ):
                with self.assertRaises(OSError):
                    svc._persist_task(t)
            self.assertEqual(t.revision, 1, "pre-write failure must not change revision")
            self.assertEqual(json.loads(svc._task_json_path("task-rev").read_text())["revision"], 1)
            # Post-write failure: os.replace raises, revision unchanged
            with patch("services.file_task_repository.os.replace", side_effect=OSError):
                with self.assertRaises(OSError):
                    svc._persist_task(t)
            self.assertEqual(t.revision, 1, "post-write failure must not change revision")
            # Concurrent writes
            svc._persist_task(t)
            base = t.revision
            barrier = threading.Barrier(8)
            errors = []
            def writer():
                try:
                    barrier.wait()
                    for _ in range(10):
                        svc._persist_task(t)
                except BaseException as e:
                    errors.append(e)
            ts = [threading.Thread(target=writer) for _ in range(8)]
            for th in ts: th.start()
            for th in ts: th.join()
            self.assertFalse(errors)
            self.assertEqual(json.loads(svc._task_json_path("task-rev").read_text())["revision"], base + 80)

    def test_stale_snapshot_lt_and_gt_rejected(self):
        from services.pipeline_service import StaleSnapshotError
        with tempfile.TemporaryDirectory() as tmp:
            svc = _svc(tmp)
            t = _task("task-stale")
            svc._tasks[t.id] = t
            svc._persist_task(t)
            svc._persist_task(t)  # disk=2
            stale = _task("task-stale")
            stale.revision = 1
            with self.assertRaises(StaleSnapshotError):
                svc._persist_task(stale)
            self.assertEqual(stale.revision, 1, "object unchanged on rejection")
            t.revision = 99
            with self.assertRaises(StaleSnapshotError):
                svc._persist_task(t)
            self.assertEqual(t.revision, 99)
            self.assertEqual(json.loads(svc._task_json_path("task-stale").read_text())["revision"], 2)

    def test_corrupt_canonical_persist_rejected(self):
        from services.pipeline_service import CorruptCanonicalError
        with tempfile.TemporaryDirectory() as tmp:
            svc = _svc(tmp)
            t = _task("task-corrupt")
            svc._persist_task(t)
            jp = svc._task_json_path("task-corrupt")
            original = jp.read_text(encoding="utf-8")
            for bad in ("corrupt", "{}", '{"id":"task-corrupt","revision":0}',
                        '{"id":"task-min","revision":0}'):
                with self.subTest(bad=bad):
                    jp.write_text(bad, encoding="utf-8")
                    with self.assertRaises(CorruptCanonicalError):
                        svc._persist_task(t)
                    jp.write_text(original, encoding="utf-8")

    def test_first_write_no_canonical(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = _svc(tmp)
            t = _task("task-first")
            t.revision = 0
            svc._persist_task(t)
            self.assertEqual(t.revision, 1)
            self.assertTrue(svc._task_json_path("task-first").exists())

    def test_quarantine_includes_task_id_no_collision(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = _svc(tmp)
            for i in range(3):
                td = svc._task_dir(f"task-q{i}")
                td.mkdir(parents=True, exist_ok=True)
                (td / "task.json").write_text("bad", encoding="utf-8")
            svc.load_all_tasks()
            q = list(svc._quarantine_root().glob("*.bad"))
            self.assertEqual(len(q), 3)
            for p in q:
                self.assertIn("task-q", p.name)
            self.assertEqual(len({p.name for p in q}), 3)

    def test_canonical_wins_and_corrupt_no_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = _svc(tmp)
            # canonical COMPLETED, legacy FAILED -> canonical wins
            c = _task("task-dual", status=TaskStatus.COMPLETED)
            svc._task_dir("task-dual").mkdir(parents=True, exist_ok=True)
            (svc._task_dir("task-dual") / "task.json").write_text(c.model_dump_json(indent=2), encoding="utf-8")
            l = _task("task-dual", status=TaskStatus.FAILED)
            lp = svc._legacy_task_json_path("task-dual")
            lp.parent.mkdir(parents=True, exist_ok=True)
            lp.write_text(l.model_dump_json(indent=2), encoding="utf-8")
            svc.load_all_tasks()
            self.assertEqual(svc._tasks["task-dual"].status, TaskStatus.COMPLETED)
            # canonical dir exists but task.json missing -> no legacy fallback
            svc._tasks.clear()
            svc._task_dir("task-missing-json").mkdir(parents=True, exist_ok=True)
            lp2 = svc._legacy_task_json_path("task-missing-json")
            lp2.parent.mkdir(parents=True, exist_ok=True)
            lp2.write_text(_task("task-missing-json", status=TaskStatus.COMPLETED).model_dump_json(indent=2), encoding="utf-8")
            svc.load_all_tasks()
            self.assertNotIn("task-missing-json", svc._tasks)
            self.assertIsNone(svc.get_task("task-missing-json"))
            # mismatch: task-wrong/task.json has id=task-real; legacy task-real.json loads normally
            svc._tasks.clear()
            mismatched = svc._task_dir("task-wrong")
            mismatched.mkdir(parents=True, exist_ok=True)
            (mismatched / "task.json").write_text(_task("task-real").model_dump_json(indent=2), encoding="utf-8")
            real_legacy = svc._legacy_task_json_path("task-real")
            real_legacy.parent.mkdir(parents=True, exist_ok=True)
            real_legacy.write_text(_task("task-real", status=TaskStatus.COMPLETED).model_dump_json(indent=2), encoding="utf-8")
            svc.load_all_tasks()
            self.assertNotIn("task-wrong", svc._tasks, "mismatched canonical must not load")
            self.assertIn("task-real", svc._tasks, "legitimate legacy for task-real must load")
            self.assertEqual(svc._tasks["task-real"].status, TaskStatus.COMPLETED)

    def test_legacy_compat_and_migration_deletes_flat(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = _svc(tmp)
            t = _task("task-leg", status=TaskStatus.COMPLETED)
            lp = svc._legacy_task_json_path("task-leg")
            lp.parent.mkdir(parents=True, exist_ok=True)
            lp.write_text(t.model_dump_json(indent=2), encoding="utf-8")
            svc.load_all_tasks()
            self.assertIn("task-leg", svc._tasks)
            # get_task reads legacy when no canonical dir exists
            self.assertIsNotNone(svc.get_task("task-leg"))
            # migration: persist deletes flat file
            svc._persist_task(svc._tasks["task-leg"])
            self.assertFalse(lp.exists())
            self.assertTrue(svc._task_json_path("task-leg").exists())

    def test_running_becomes_interrupted_no_fake_terminal(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = _svc(tmp)
            for name, expect_interrupted in [("功能清单树生成", True), ("other", True)]:
                with self.subTest(name=name):
                    tid = f"task-run-{name[:4]}"
                    node = PipelineNode(id="n1", name="n1", status=NodeStatus.IN_PROGRESS)
                    t = _task(tid, status=TaskStatus.RUNNING, scenario_name=name, nodes=[node])
                    t.started_at = datetime.now()
                    lp = svc._legacy_task_json_path(tid)
                    lp.parent.mkdir(parents=True, exist_ok=True)
                    lp.write_text(t.model_dump_json(indent=2), encoding="utf-8")
                    svc.load_all_tasks()
                    loaded = svc._tasks[tid]
                    self.assertEqual(loaded.status, TaskStatus.INTERRUPTED)
                    self.assertEqual(loaded.pipeline.nodes[0].status, NodeStatus.INTERRUPTED,
                                     "in-progress node must be marked interrupted, not faked as failed/completed")

    # ── static create_task / fidelity ────────────────────────────────

    def _scenario(self, sid="test-scenario"):
        from models.models import Scenario
        s = Scenario(id=sid, name=sid, icon="t", color="#000", description="t",
                     category="t", pipeline=Pipeline(nodes=[
                         PipelineNode(
                             id="n1",
                             name="n1",
                             type="command",
                             command="true",
                         )
                     ]))
        return s

    def _req(self, sid="test-scenario", target=None, custom_prompt=None):
        from models.models import TaskRequest
        return TaskRequest(scenario_id=sid, android_project_path="/tmp/src",
                           target_project_path=target or f"/tmp/tgt-{uuid4()}",
                           coding_agent_type="opencode",
                           custom_prompt=custom_prompt)

    def test_create_task_assets_inside_task_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = _svc(tmp)
            req = self._req(target=f"/tmp/tgt-{uuid4()}")
            task = svc.create_task(req, _MockScenario(self._scenario()))
            td = svc._task_dir(task.id)
            self.assertTrue(str(task.assets_output_path).startswith(str(td)))
            self.assertFalse(Path(req.target_project_path, "test_pipeline_outputs", task.id).exists())
            self.assertTrue((td / "nodes" / "n1" / "outputs").is_dir())

    def test_runtime_requirement_blocks_full_mode_before_task_creation(self):
        scenario = self._scenario()
        scenario.pipeline.inputs = {
            "validation_mode": {
                "type": "text",
                "default": "full",
                "ui": {
                    "runtime_requirement": {
                        "capability": "ui-multimodal-model",
                        "when": "full",
                    }
                },
            }
        }
        with tempfile.TemporaryDirectory() as tmp:
            service = PipelineService(
                Path(tmp) / "data",
                runtime_capability_checker=lambda _capability: (
                    False,
                    "configure the multimodal model",
                ),
            )
            with self.assertRaisesRegex(
                ValueError,
                "configure the multimodal model",
            ):
                service.create_task(
                    self._req(target=f"/tmp/tgt-{uuid4()}"),
                    _MockScenario(scenario),
                )
            self.assertEqual([], service.list_tasks())

    def test_runtime_requirement_does_not_block_codegen_only(self):
        scenario = self._scenario()
        scenario.pipeline.inputs = {
            "validation_mode": {
                "type": "text",
                "default": "full",
                "ui": {
                    "runtime_requirement": {
                        "capability": "ui-multimodal-model",
                        "when": "full",
                    }
                },
            }
        }
        with tempfile.TemporaryDirectory() as tmp:
            service = PipelineService(
                Path(tmp) / "data",
                runtime_capability_checker=lambda _capability: (
                    False,
                    "configure the multimodal model",
                ),
            )
            request = self._req(target=f"/tmp/tgt-{uuid4()}")
            request.workflow_inputs["validation_mode"] = "codegen-only"
            task = service.create_task(request, _MockScenario(scenario))

            self.assertEqual("codegen-only", task.workflow_inputs["validation_mode"])

    def test_static_scenarios_do_not_create_adapter_private_workspaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = _svc(tmp)
            for sid in ("eval-ui-fidelity", "d2c-figma-to-arkui"):
                with self.subTest(sid=sid):
                    ext = Path(tmp) / f"ext-{sid}"
                    ext.mkdir()
                    req = self._req(sid=sid, custom_prompt=f"FIGMA_SCREENSHOT:{ext}/figma.png")
                    s = self._scenario(sid)
                    task = svc.create_task(req, _MockScenario(s))
                    td = svc._task_dir(task.id)
                    self.assertTrue(str(task.assets_output_path).startswith(str(td)))
                    self.assertFalse((ext / task.id).exists(), "must not create external workspace/task-id")
                    self.assertFalse(
                        (td / "workspace" / ".opencode").exists(),
                        "static workflow creation must not bootstrap an "
                        "adapter- or scenario-specific workspace",
                    )

    def test_create_failure_no_ghost_entries(self):
        """Persist failure must leave no runtime dict entries, no task dir."""
        with tempfile.TemporaryDirectory() as tmp:
            svc = _svc(tmp)
            # Pre-existing task must not be touched by cleanup
            existing = svc.create_task(self._req(target=f"/tmp/tgt-{uuid4()}"),
                                       _MockScenario(self._scenario()))
            existing_id = existing.id
            # Normal create_task with _persist_task failure
            with patch.object(svc, "_persist_task", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    svc.create_task(self._req(target=f"/tmp/tgt2-{uuid4()}"),
                                    _MockScenario(self._scenario()))
            ghost_keys = [k for k in svc._tasks if k != existing_id]
            self.assertEqual(ghost_keys, [], "no ghost _tasks entries")
            self.assertEqual([k for k in svc._stdout_buffers if k != existing_id], [])
            self.assertEqual([k for k in svc._sse_queues if k != existing_id], [])
            self.assertEqual([k for k in svc._task_write_locks if k != existing_id], [])
            # No task dirs created for failed tasks
            for d in svc._tasks_root().iterdir():
                self.assertEqual(d.name, existing_id)

    def test_delete_new_and_legacy_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = _svc(tmp)
            # new layout
            req = self._req(target=f"/tmp/tgt-{uuid4()}")
            task = svc.create_task(req, _MockScenario(self._scenario()))
            td = svc._task_dir(task.id)
            self.assertTrue(td.exists())
            svc.delete_task(task.id)
            self.assertFalse(td.exists())
            self.assertNotIn(task.id, svc._tasks)
            # legacy
            t = _task("task-del-leg", status=TaskStatus.COMPLETED)
            t.assets_output_path = str(Path(tmp) / "out" / "task-del-leg")
            Path(t.assets_output_path).mkdir(parents=True, exist_ok=True)
            lp = svc._legacy_task_json_path("task-del-leg")
            lp.parent.mkdir(parents=True, exist_ok=True)
            lp.write_text(t.model_dump_json(indent=2), encoding="utf-8")
            svc._tasks[t.id] = t
            svc.delete_task("task-del-leg")
            self.assertFalse(lp.exists())

    # ── Path traversal defence ────────────────────────────────────────

    _BAD = ["../bad", "../../etc", "foo/bar", "foo\\bar", "/abs", ".", "..",
            "n\x00ull", "../../../../escaped-node"]

    def test_malicious_node_ids_no_side_effects(self):
        for bad in self._BAD:
            with self.subTest(bad=bad):
                with tempfile.TemporaryDirectory() as tmp:
                    svc = _svc(tmp)
                    t = _task("task-trav", nodes=[PipelineNode(id=bad, name=bad)])
                    with self.assertRaises((UnsafeAssetNameError, ValueError)):
                        svc._persist_task(t)
                    self.assertNotIn("task-trav", svc._tasks)
                    self.assertFalse(svc._task_dir("task-trav").exists(),
                                     "no directory created before validation failure")
                    # nothing outside tasks root
                    tr = svc._tasks_root()
                    if tr.exists():
                        for p in tr.rglob("*"):
                            self.assertTrue(p.resolve().is_relative_to(tr.resolve()))

    def test_malicious_node_id_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = _svc(tmp)
            bad = PipelineNode(id="../../escaped-deep", name="deep")
            t = _task("task-deep", nodes=[bad])
            with self.assertRaises((UnsafeAssetNameError, ValueError)):
                svc._persist_task(t)
            self.assertFalse(svc._task_dir("task-deep").exists())
            legit = PipelineNode(id="gp2", name="gp2")
            t2 = _task("task-deep-ok", nodes=[legit])
            svc._persist_task(t2)
            td = svc._task_dir("task-deep-ok")
            for nid in ("gp2",):
                self.assertTrue((td / "nodes" / nid / "outputs").is_dir())

    def test_task_id_traversal_in_get_delete(self):
        for bad in ("../etc", "..", "../../foo"):
            with self.subTest(bad=bad):
                with tempfile.TemporaryDirectory() as tmp:
                    svc = _svc(tmp)
                    self.assertIsNone(svc.get_task(bad))
                    with self.assertRaises((UnsafeAssetNameError, ValueError)):
                        svc.delete_task(bad)

    def test_dir_name_mismatch_quarantined(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = _svc(tmp)
            t = _task("task-real-id")
            mismatched = svc._tasks_root() / "task-wrong-dir"
            mismatched.mkdir(parents=True, exist_ok=True)
            (mismatched / "task.json").write_text(t.model_dump_json(indent=2), encoding="utf-8")
            svc.load_all_tasks()
            self.assertNotIn("task-real-id", svc._tasks, "mismatched canonical must not load under payload id")
            self.assertNotIn("task-wrong-dir", svc._tasks, "mismatched canonical must not load under dir name")
            self.assertTrue(list(svc._quarantine_root().glob("task-wrong-dir.*.bad")),
                            "mismatched canonical must be quarantined")
            # legacy task-real-id.json loads normally since canonical tasks/task-real-id does not exist
            lp = svc._legacy_task_json_path("task-real-id")
            lp.parent.mkdir(parents=True, exist_ok=True)
            lp.write_text(t.model_dump_json(indent=2), encoding="utf-8")
            svc.load_all_tasks()
            self.assertIn("task-real-id", svc._tasks)


class _MockScenario:
    def __init__(self, s):
        self._s = s
    def get_scenario(self, sid):
        return self._s if sid == self._s.id else None


if __name__ == "__main__":
    unittest.main()
