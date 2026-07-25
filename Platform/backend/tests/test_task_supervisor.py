"""Step 6 regression tests: TaskSupervisor lifecycle and graceful shutdown.

Covers REL-04: no shutdown handler, no central tracking, background
exceptions not collected, no force-kill escalation.

Tests run without fastapi/starlette — only asyncio + subprocess.
"""
from __future__ import annotations

import asyncio
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from utils.task_supervisor import ManagedTask, TaskSupervisor


class TestTaskSupervisorSubmitAndWait(unittest.TestCase):

    def test_submit_and_wait_completes(self):
        async def _run():
            sup = TaskSupervisor()
            async def coro():
                await asyncio.sleep(0.01)
                return 42
            task = sup.submit("task-1", coro(), name="test", owner="pipeline")
            await sup.wait("task-1", timeout=2.0)
            self.assertTrue(task.done())
            self.assertEqual(task.result(), 42)
            managed = sup.list_managed("task-1")
            self.assertEqual(len(managed), 1)
            self.assertEqual(managed[0].name, "test")
            self.assertEqual(managed[0].owner, "pipeline")
        asyncio.run(_run())

    def test_submit_collects_exceptions(self):
        async def _run():
            sup = TaskSupervisor()
            async def boom():
                raise ValueError("kaboom")
            task = sup.submit("task-err", boom(), name="err")
            await sup.wait("task-err", timeout=2.0)
            self.assertTrue(task.done())
            self.assertTrue(task.cancelled() or isinstance(task.exception(), ValueError))
        asyncio.run(_run())

    def test_refuses_after_shutdown(self):
        async def _run():
            sup = TaskSupervisor()
            await sup.shutdown()
            self.assertFalse(sup.is_accepting)
            with self.assertRaises(RuntimeError):
                sup.submit("task-x", asyncio.sleep(0))
        asyncio.run(_run())

    def test_cancel_cancels_running_task(self):
        async def _run():
            sup = TaskSupervisor()
            cancelled = asyncio.Event()
            async def long():
                try:
                    await asyncio.sleep(100)
                except asyncio.CancelledError:
                    cancelled.set()
                    raise
            task = sup.submit("task-cancel", long(), name="long")
            await asyncio.sleep(0.05)
            await sup.cancel("task-cancel")
            await asyncio.gather(task, return_exceptions=True)
            self.assertTrue(cancelled.is_set() or task.cancelled())
        asyncio.run(_run())


class TestTaskSupervisorProcessManagement(unittest.TestCase):

    def _make_process(self, sleep_seconds=10):
        if sys.platform == "win32":
            return subprocess.Popen(["ping", "-n", str(sleep_seconds), "127.0.0.1"])
        return subprocess.Popen(
            ["sleep", str(sleep_seconds)],
            start_new_session=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    def test_register_and_terminate_process(self):
        sup = TaskSupervisor()
        proc = self._make_process(30)
        try:
            sup.register_process("task-proc", proc, name="test-proc")
            managed = sup.list_managed("task-proc")
            self.assertEqual(len(managed), 1)
            self.assertIsNotNone(managed[0].process)
            self.assertIsNone(proc.poll())
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()

    def test_cancel_terminates_process(self):
        async def _run():
            sup = TaskSupervisor()
            proc = self._make_process(30)
            sup.register_process("task-proc2", proc, name="p")
            await asyncio.sleep(0.01)
            self.assertIsNone(proc.poll())
            await sup.cancel("task-proc2")
            await asyncio.sleep(0.1)
            self.assertIsNotNone(proc.poll(), "process must be terminated after cancel")
        asyncio.run(_run())


class TestTaskSupervisorShutdown(unittest.TestCase):

    def test_shutdown_cancels_all_tasks(self):
        async def _run():
            sup = TaskSupervisor()
            async def long():
                await asyncio.sleep(100)
            for i in range(3):
                sup.submit(f"task-shutdown-{i}", long(), name=f"t{i}")
            await asyncio.sleep(0)  # let tasks start
            await sup.shutdown(timeout=2.0)
            for i in range(3):
                managed = sup.list_managed(f"task-shutdown-{i}")
                for m in managed:
                    if m.asyncio_task:
                        self.assertTrue(m.asyncio_task.done(),
                                        f"task {m.name} not done after shutdown")
        asyncio.run(_run())

    def test_shutdown_force_kills_processes(self):
        async def _run():
            sup = TaskSupervisor()
            if sys.platform == "win32":
                proc = subprocess.Popen(["ping", "-n", "60", "127.0.0.1"])
            else:
                proc = subprocess.Popen(
                    ["sleep", "60"], start_new_session=True,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            sup.register_process("task-kill", proc, name="stubborn")
            with patch.object(sup, "_terminate_process"):
                await sup.shutdown(timeout=1.0)
            await asyncio.sleep(0.1)
            self.assertIsNotNone(proc.poll(), "process must be force-killed")
        asyncio.run(_run())

    def test_shutdown_no_exceptions_retrieved(self):
        import warnings
        async def _run():
            sup = TaskSupervisor()
            async def boom():
                raise RuntimeError("bg error")
            sup.submit("task-exc", boom(), name="exc")
            await asyncio.sleep(0)  # let task start
            with warnings.catch_warnings():
                warnings.simplefilter("error", RuntimeWarning)
                await sup.shutdown(timeout=2.0)
        asyncio.run(_run())

    def test_cleanup_task_removes_entries(self):
        sup = TaskSupervisor()
        sup._managed["task-cleanup"] = [ManagedTask("task-cleanup", None, "t", datetime.now(), "p")]
        self.assertEqual(len(sup.list_managed("task-cleanup")), 1)
        sup.cleanup_task("task-cleanup")
        self.assertEqual(len(sup.list_managed("task-cleanup")), 0)


if __name__ == "__main__":
    unittest.main()
