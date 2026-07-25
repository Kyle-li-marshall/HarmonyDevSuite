"""Step 8 tests: FileTaskRepository and TaskRuntimeRegistry.

Covers the separation of persistent task facts (task.json) from
current-process runtime handles (asyncio Task, Popen, buffers).

Repository delegates to PipelineService for now (facade pattern);
Registry is a standalone in-memory store.
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import (
    Pipeline, PipelineNode, TaskExecution, TaskStatus, ProcessInfo,
)
from services.pipeline_service import PipelineService
from services.file_task_repository import FileTaskRepository
from services.task_runtime_registry import TaskRuntimeRegistry
from datetime import datetime


def _task(tid="task-repo-aaaa"):
    return TaskExecution(
        id=tid, scenario_id="s", scenario_name="s", status=TaskStatus.CREATED,
        pipeline=Pipeline(nodes=[PipelineNode(id="n1", name="n1")]),
        android_project_path="/tmp/src", target_project_path="/tmp/tgt",
    )


class TestFileTaskRepository(unittest.TestCase):

    def test_save_and_get_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            ps = PipelineService(Path(tmp) / "data")
            repo = FileTaskRepository(ps)
            t = _task("task-roundtrip")
            repo.save(t)
            self.assertEqual(t.revision, 1)
            loaded = repo.get("task-roundtrip")
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.id, "task-roundtrip")

    def test_runtime_registry_not_in_task_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            ps = PipelineService(Path(tmp) / "data")
            repo = FileTaskRepository(ps)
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
            ps = PipelineService(Path(tmp) / "data")
            repo = FileTaskRepository(ps)
            self.assertIsNone(repo.read_disk_revision("task-missing"))
            t = _task("task-rev2")
            repo.save(t)
            self.assertEqual(repo.read_disk_revision("task-rev2"), 1)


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
