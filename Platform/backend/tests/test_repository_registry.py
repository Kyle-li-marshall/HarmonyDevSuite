"""Step 8 acceptance tests for persistent/runtime ownership boundaries."""
from __future__ import annotations

import sys
import tempfile
import threading
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import (
    GateRetryState, Pipeline, PipelineNode, TaskExecution, TaskStatus, ProcessInfo,
)
from services.file_task_repository import FileTaskRepository, StaleSnapshotError
from services.task_runtime_registry import TaskRuntimeRegistry


def _task(tid="task-repo-aaaa"):
    return TaskExecution(
        id=tid, scenario_id="s", scenario_name="s", status=TaskStatus.CREATED,
        pipeline=Pipeline(nodes=[PipelineNode(id="n1", name="n1")]),
        android_project_path="/tmp/src", target_project_path="/tmp/tgt",
    )


class TestFileTaskRepository(unittest.TestCase):

    def test_save_and_get_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = FileTaskRepository(Path(tmp) / "data")
            t = _task("task-roundtrip")
            t.pipeline.nodes[0].session_id = "session-persisted"
            t.gate_retry_states["n1"] = GateRetryState(
                current_round=2,
                max_rounds=3,
                status="running",
                last_error="json gate failed",
                feedback_path="/tmp/gate-feedback.json",
            )
            repo.save(t)
            self.assertEqual(t.revision, 1)
            loaded = repo.get("task-roundtrip")
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.id, "task-roundtrip")
            self.assertEqual(loaded.schema_version, 4)
            self.assertEqual(
                loaded.pipeline.nodes[0].session_id,
                "session-persisted",
            )
            self.assertEqual(
                loaded.gate_retry_states["n1"].current_round,
                2,
            )

    def test_runtime_registry_not_in_task_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = FileTaskRepository(Path(tmp) / "data")
            reg = TaskRuntimeRegistry()
            reg.register_async_task("task-sep", object())  # mock task handle
            reg.get_stdout_buffer("task-sep")["n1"] = ["line1"]
            t = _task("task-sep")
            repo.save(t)
            import json
            data = json.loads(repo.task_json_path("task-sep").read_text())
            self.assertNotIn("async_tasks", data)
            self.assertNotIn("stdout_buffers", data)
            self.assertNotIn("ws_subscribers", data)

    def test_revision_via_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = FileTaskRepository(Path(tmp) / "data")
            self.assertIsNone(repo.read_disk_revision("task-missing"))
            t = _task("task-rev2")
            repo.save(t)
            self.assertEqual(repo.read_disk_revision("task-rev2"), 1)

    def test_stale_repository_snapshot_cannot_overwrite_newer_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            first = FileTaskRepository(data_dir)
            second = FileTaskRepository(data_dir)
            current = _task("task-conflict")
            first.save(current)
            stale = second.get("task-conflict").model_copy(deep=True)
            current.status = TaskStatus.COMPLETED
            first.save(current)

            stale.status = TaskStatus.FAILED
            with self.assertRaises(StaleSnapshotError):
                second.save(stale)

            fresh_reader = FileTaskRepository(data_dir)
            persisted = fresh_reader.get("task-conflict")
            self.assertEqual(persisted.status, TaskStatus.COMPLETED)
            self.assertEqual(persisted.revision, 2)

    def test_concurrent_repository_instances_have_one_cas_winner(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            seed = FileTaskRepository(data_dir)
            seed.save(_task("task-race"))
            first = FileTaskRepository(data_dir)
            second = FileTaskRepository(data_dir)
            first_task = first.get("task-race")
            second_task = second.get("task-race")
            first_task.status = TaskStatus.COMPLETED
            second_task.status = TaskStatus.FAILED
            barrier = threading.Barrier(2)
            outcomes = []

            def save(repository, task):
                barrier.wait()
                try:
                    repository.save(task)
                    outcomes.append("saved")
                except StaleSnapshotError:
                    outcomes.append("stale")

            threads = [
                threading.Thread(target=save, args=(first, first_task)),
                threading.Thread(target=save, args=(second, second_task)),
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()

            self.assertCountEqual(outcomes, ["saved", "stale"])
            persisted = FileTaskRepository(data_dir).get("task-race")
            self.assertEqual(persisted.revision, 2)

    def test_repository_instances_and_legacy_delete_are_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            first_dir = Path(tmp) / "first"
            second_dir = Path(tmp) / "second"
            first = FileTaskRepository(first_dir)
            second = FileTaskRepository(second_dir)
            legacy = _task("task-legacy")
            legacy_path = first.legacy_task_json_path(legacy.id)
            legacy_path.parent.mkdir(parents=True, exist_ok=True)
            legacy_path.write_text(legacy.model_dump_json(indent=2), encoding="utf-8")

            first.load_all()
            self.assertEqual([task.id for task in first.list_all()], [legacy.id])
            self.assertEqual(second.list_all(), [])
            self.assertEqual(first.get(legacy.id).id, legacy.id)
            first.delete(legacy.id)
            self.assertFalse(legacy_path.exists())
            self.assertIsNone(first.get(legacy.id))
            self.assertEqual(second.list_all(), [])


class TestTaskRuntimeRegistry(unittest.TestCase):

    def test_register_and_cleanup(self):
        reg = TaskRuntimeRegistry()
        reg.register_async_task("task-rt", object())
        reg.get_stdout_buffer("task-rt")["n1"] = ["line"]
        reg.get_ws_subscribers("task-rt").append(object())
        reg.register_process("task-rt:123", ProcessInfo(
            pid=123, task_id="task-rt", agent_type="skill", status="running"
        ))
        self.assertIsNotNone(reg.get_async_task("task-rt"))
        self.assertEqual(len(reg.get_stdout_buffer("task-rt")["n1"]), 1)
        self.assertEqual(len(reg.get_ws_subscribers("task-rt")), 1)
        reg.cleanup_task("task-rt")
        self.assertIsNone(reg.get_async_task("task-rt"))
        self.assertEqual(len(reg.get_stdout_buffer("task-rt")), 0)
        self.assertEqual(len(reg.get_ws_subscribers("task-rt")), 0)
        self.assertIsNone(reg.get_process("task-rt:123"))

    def test_two_registries_isolated(self):
        r1 = TaskRuntimeRegistry()
        r2 = TaskRuntimeRegistry()
        r1.register_async_task("t1", object())
        self.assertIsNotNone(r1.get_async_task("t1"))
        self.assertIsNone(r2.get_async_task("t1"))


if __name__ == "__main__":
    unittest.main()
