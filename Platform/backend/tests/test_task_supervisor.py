"""Step 6 acceptance tests for background-task and process supervision."""
from __future__ import annotations

import asyncio
import json
import os
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import warnings
from pathlib import Path
from unittest.mock import AsyncMock, patch

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import Pipeline, PipelineNode, TaskExecution, TaskStatus
from utils.task_supervisor import (
    CANCELLED,
    COMPLETED,
    FAILED,
    KILLED,
    SHUTDOWN_INTERRUPTED,
    TASK_STATUS_BY_OUTCOME,
    TIMED_OUT,
    TaskSupervisor,
)


class TestProductionTaskWiring(unittest.TestCase):
    def test_test_execution_batch_uses_same_supervisor(self):
        from services.test_execution_service import TestExecutionService

        async def run():
            with tempfile.TemporaryDirectory() as tmp:
                supervisor = TaskSupervisor()
                service = TestExecutionService(task_supervisor=supervisor)
                output = Path(tmp) / "canonical"
                output.mkdir()
                started = asyncio.Event()
                release = asyncio.Event()

                async def batch(*_args, **_kwargs):
                    started.set()
                    await release.wait()

                with patch.object(service, "_run_batch", side_effect=batch):
                    result = await service.start_execution_from_testcases(
                        task_id="task-test",
                        android_path="/tmp/android",
                        single_test_case="Open app",
                        device_sn_override="dummy",
                        task_output_path=str(output),
                    )
                    self.assertEqual(result["status"], "started")
                    await started.wait()
                    managed = supervisor.list_managed("task-test")
                    self.assertEqual(len(managed), 1)
                    self.assertEqual(managed[0].owner, "test-execution")
                    release.set()
                    await supervisor.wait("task-test", timeout=2)

        asyncio.run(run())

    def test_missing_autotest_directory_finishes_without_unbound_cleanup(self):
        from services import test_execution_service as module
        from services.test_execution_service import TestExecutionService

        async def run():
            service = TestExecutionService()
            task_id = "missing-autotest"
            service._executions[task_id] = {
                "status": "running",
                "ended_at": None,
                "stdout_lines": [],
            }
            service._completion_events[task_id] = asyncio.Event()
            with tempfile.TemporaryDirectory() as tmp:
                missing = Path(tmp) / "does-not-exist"
                with patch.object(module, "AUTOTEST_WORK_DIR", missing):
                    await service._run_batch(
                        task_id,
                        Path(tmp) / "cases.jsonl",
                        Path(tmp) / "reports",
                    )
            self.assertEqual(service._executions[task_id]["status"], "failed")

        asyncio.run(run())

    def test_mcp_command_uses_supervisor_and_closes_session(self):
        from tools.mcp import McpStdioClient

        async def run():
            supervisor = TaskSupervisor()
            server = "\n".join(
                [
                    "import json, sys",
                    "for line in sys.stdin:",
                    "    request = json.loads(line)",
                    "    if request.get('id') is None:",
                    "        continue",
                    "    method = request.get('method')",
                    "    result = {'tools': []} if method == 'tools/list' else {}",
                    "    print(json.dumps({'jsonrpc': '2.0', 'id': request['id'], 'result': result}), flush=True)",
                ]
            )
            client = McpStdioClient(
                task_supervisor=supervisor,
                task_id="mcp-task",
                node_id="figma-fetch",
            )
            call = asyncio.create_task(
                client.call_tools(
                    [sys.executable, "-u", "-c", server],
                    [{"tool_name": "__list__", "timeout": 3}],
                )
            )
            deadline = time.monotonic() + 2
            while (
                not supervisor.list_managed("mcp-task")
                and time.monotonic() < deadline
            ):
                await asyncio.sleep(0.01)
            managed = supervisor.list_managed("mcp-task")
            self.assertEqual(len(managed), 1)
            self.assertEqual(managed[0].owner, "command")
            results = await call
            self.assertEqual(results, [{"tools": [], "tool_names": []}])
            self.assertEqual(supervisor.list_managed("mcp-task"), [])

        asyncio.run(run())


class TestSupervisorLifecycle(unittest.TestCase):
    def test_cancel_reaps_coroutine_and_process(self):
        async def run():
            supervisor = TaskSupervisor()
            proc = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(60)"],
                start_new_session=sys.platform != "win32",
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            supervisor.register_process("cancel", proc, owner="command")
            cancelled = asyncio.Event()

            async def background():
                try:
                    await asyncio.sleep(60)
                except asyncio.CancelledError:
                    cancelled.set()
                    raise

            supervisor.submit("cancel", background, owner="agent")
            await asyncio.sleep(0)
            await supervisor.cancel("cancel")
            self.assertTrue(cancelled.is_set())
            self.assertIsNotNone(proc.poll())
            self.assertEqual(supervisor.list_managed("cancel"), [])

        asyncio.run(run())

    @unittest.skipIf(sys.platform == "win32", "Unix process-group assertion")
    def test_parent_and_child_process_group_are_terminated(self):
        async def run():
            supervisor = TaskSupervisor()
            with tempfile.TemporaryDirectory() as tmp:
                child_pid_file = Path(tmp) / "child.pid"
                parent_code = (
                    "import pathlib,subprocess,sys,time;"
                    "p=subprocess.Popen([sys.executable,'-c',"
                    "'import time; time.sleep(60)']);"
                    f"pathlib.Path({str(child_pid_file)!r}).write_text(str(p.pid));"
                    "time.sleep(60)"
                )
                parent = subprocess.Popen(
                    [sys.executable, "-c", parent_code],
                    start_new_session=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                supervisor.register_process("tree", parent, owner="agent")
                deadline = time.monotonic() + 3
                while not child_pid_file.exists() and time.monotonic() < deadline:
                    await asyncio.sleep(0.02)
                self.assertTrue(child_pid_file.exists())
                child_pid = int(child_pid_file.read_text())

                await supervisor.cancel("tree", timeout=1)
                self.assertIsNotNone(parent.poll())

                deadline = time.monotonic() + 2
                while time.monotonic() < deadline:
                    try:
                        state = subprocess.run(
                            ["ps", "-o", "stat=", "-p", str(child_pid)],
                            capture_output=True,
                            text=True,
                            check=False,
                        ).stdout.strip()
                    except OSError:
                        state = ""
                    if not state or state.startswith("Z"):
                        break
                    await asyncio.sleep(0.05)
                self.assertTrue(not state or state.startswith("Z"))

        asyncio.run(run())

    @unittest.skipIf(sys.platform == "win32", "Unix detached-process assertion")
    def test_detached_descendant_process_group_is_terminated(self):
        async def run():
            supervisor = TaskSupervisor()
            with tempfile.TemporaryDirectory() as tmp:
                child_pid_file = Path(tmp) / "detached-child.pid"
                parent_code = (
                    "import pathlib,subprocess,sys,time;"
                    "p=subprocess.Popen([sys.executable,'-c',"
                    "'import time; time.sleep(60)'],start_new_session=True);"
                    f"pathlib.Path({str(child_pid_file)!r}).write_text(str(p.pid));"
                    "time.sleep(60)"
                )
                parent = subprocess.Popen(
                    [sys.executable, "-c", parent_code],
                    start_new_session=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                supervisor.register_process("detached-tree", parent, owner="agent")
                deadline = time.monotonic() + 3
                while not child_pid_file.exists() and time.monotonic() < deadline:
                    await asyncio.sleep(0.02)
                self.assertTrue(child_pid_file.exists())
                child_pid = int(child_pid_file.read_text())
                self.assertNotEqual(os.getpgid(parent.pid), os.getpgid(child_pid))

                await supervisor.cancel("detached-tree", timeout=1)
                self.assertIsNotNone(parent.poll())

                deadline = time.monotonic() + 2
                state = ""
                while time.monotonic() < deadline:
                    state = subprocess.run(
                        ["ps", "-o", "stat=", "-p", str(child_pid)],
                        capture_output=True,
                        text=True,
                        check=False,
                    ).stdout.strip()
                    if not state or state.startswith("Z"):
                        break
                    await asyncio.sleep(0.05)
                self.assertTrue(not state or state.startswith("Z"))
                self.assertEqual(supervisor.list_managed("detached-tree"), [])

        asyncio.run(run())

    @unittest.skipIf(sys.platform == "win32", "Unix nohup-process assertion")
    def test_cancel_reaps_reparented_nohup_process_by_task_directory(self):
        async def run():
            supervisor = TaskSupervisor()
            with tempfile.TemporaryDirectory() as tmp:
                task_dir = Path(tmp) / "tasks" / "task-nohup"
                task_dir.mkdir(parents=True)
                child_code = "import time; time.sleep(60)"
                launcher = (
                    "nohup "
                    f"{shlex.quote(sys.executable)} "
                    f"-c {shlex.quote(child_code)} "
                    f"{shlex.quote(str(task_dir))} "
                    ">/dev/null 2>&1 & echo $!"
                )
                result = subprocess.run(
                    ["/bin/sh", "-c", launcher],
                    capture_output=True,
                    text=True,
                    timeout=3,
                    check=True,
                    start_new_session=True,
                )
                child_pid = int(result.stdout.strip())
                try:
                    deadline = time.monotonic() + 2
                    while time.monotonic() < deadline:
                        command = subprocess.run(
                            ["ps", "-p", str(child_pid), "-o", "command="],
                            capture_output=True,
                            text=True,
                            check=False,
                        ).stdout
                        if str(task_dir) in command:
                            break
                        await asyncio.sleep(0.02)
                    self.assertIn(str(task_dir), command)

                    await supervisor.cancel(
                        "task-nohup",
                        timeout=1,
                        orphan_command_markers=(str(task_dir),),
                    )

                    deadline = time.monotonic() + 2
                    state = ""
                    while time.monotonic() < deadline:
                        state = subprocess.run(
                            ["ps", "-o", "stat=", "-p", str(child_pid)],
                            capture_output=True,
                            text=True,
                            check=False,
                        ).stdout.strip()
                        if not state or state.startswith("Z"):
                            break
                        await asyncio.sleep(0.05)
                    self.assertTrue(not state or state.startswith("Z"))
                finally:
                    try:
                        os.kill(child_pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass

        asyncio.run(run())

    def test_timeout_escalates_to_force_kill_and_reaps(self):
        async def run():
            supervisor = TaskSupervisor()
            proc = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(60)"],
                start_new_session=sys.platform != "win32",
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            record = supervisor.register_process("kill", proc)
            with patch.object(supervisor, "_terminate_process"):
                await supervisor.shutdown(timeout=0.1)
            self.assertIsNotNone(proc.poll())
            self.assertEqual(record.outcome, KILLED)
            self.assertEqual(supervisor.list_managed(), [])

        asyncio.run(run())

    def test_normal_shutdown_leaves_no_managed_async_tasks(self):
        async def run():
            supervisor = TaskSupervisor()
            cancelled = asyncio.Event()

            async def background():
                try:
                    await asyncio.sleep(60)
                finally:
                    cancelled.set()

            task = supervisor.submit("shutdown", background)
            await asyncio.sleep(0)
            await supervisor.shutdown(timeout=1)
            self.assertTrue(task.done())
            self.assertTrue(cancelled.is_set())
            self.assertEqual(supervisor.list_managed(), [])

        asyncio.run(run())

    def test_shutdown_rejects_new_coroutines_without_runtime_warning(self):
        async def run():
            supervisor = TaskSupervisor()
            await supervisor.shutdown()

            async def noop():
                return None

            with warnings.catch_warnings():
                warnings.simplefilter("error", RuntimeWarning)
                with self.assertRaises(RuntimeError):
                    supervisor.submit("closed-coroutine", noop())
                with self.assertRaises(RuntimeError):
                    supervisor.submit("closed-factory", noop)

        asyncio.run(run())

    def test_process_registered_during_shutdown_is_killed_immediately(self):
        async def run():
            supervisor = TaskSupervisor()
            await supervisor.shutdown()
            proc = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(60)"],
                start_new_session=sys.platform != "win32",
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            record = supervisor.register_process("late-process", proc)
            await asyncio.to_thread(proc.wait, timeout=3)
            self.assertEqual(record.outcome, SHUTDOWN_INTERRUPTED)
            self.assertEqual(supervisor.list_managed(), [])

        asyncio.run(run())

    def test_background_exception_is_collected(self):
        async def run():
            supervisor = TaskSupervisor()

            async def boom():
                raise RuntimeError("background failure")

            task = supervisor.submit("exception", boom)
            with self.assertRaises(RuntimeError):
                await task
            await asyncio.sleep(0)
            self.assertTrue(task.done())
            self.assertIsInstance(task.exception(), RuntimeError)
            self.assertEqual(supervisor.list_managed(), [])

        asyncio.run(run())

    def test_stable_outcome_mapping(self):
        self.assertEqual(
            TASK_STATUS_BY_OUTCOME,
            {
                COMPLETED: "completed",
                FAILED: "failed",
                CANCELLED: "cancelled",
                TIMED_OUT: "failed",
                KILLED: "cancelled",
                SHUTDOWN_INTERRUPTED: "interrupted",
            },
        )

    def test_unregister_process_invokes_removed_callback(self):
        """When a subprocess leaves the registry (e.g. an agent finishes
        early while a parallel sibling keeps running), the process-removed
        callback must fire so PipelineService can broadcast ``process_update``
        and the frontend process list does not retain stale entries.
        """

        async def run():
            supervisor = TaskSupervisor()
            seen: list[tuple] = []

            async def on_removed(task_id, pid, outcome, owner, started_at):
                seen.append((task_id, pid, outcome, owner))

            supervisor.set_process_removed_callback(on_removed)
            proc = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(60)"],
                start_new_session=sys.platform != "win32",
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                supervisor.register_pid(
                    "task-parallel",
                    proc.pid,
                    node_id="fast",
                    name="agent-fake",
                    owner="agent",
                )
                supervisor.unregister_process(
                    "task-parallel", proc.pid, COMPLETED
                )
                # The callback is scheduled on the running loop; yield so the
                # created task can complete before we assert.
                await asyncio.sleep(0)
                await asyncio.sleep(0)
                self.assertEqual(len(seen), 1)
                task_id, pid, outcome, owner = seen[0]
                self.assertEqual(task_id, "task-parallel")
                self.assertEqual(pid, proc.pid)
                self.assertEqual(outcome, COMPLETED)
                self.assertEqual(owner, "agent")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()

        asyncio.run(run())

    def test_unregister_process_closes_async_callback_without_running_loop(self):
        """Synchronous worker threads must not turn successful process exits
        into request failures when the removal callback is asynchronous.
        """
        supervisor = TaskSupervisor()

        async def on_removed(_task_id, _pid, _outcome, _owner, _started_at):
            return None

        supervisor.set_process_removed_callback(on_removed)
        proc = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(60)"],
            start_new_session=sys.platform != "win32",
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            supervisor.register_pid(
                "threaded-command",
                proc.pid,
                name="homegraph-status",
                owner="homegraph",
            )
            supervisor.unregister_process(
                "threaded-command",
                proc.pid,
                COMPLETED,
            )
            self.assertEqual([], supervisor.list_managed("threaded-command"))
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


class TestGracefulShutdown(unittest.TestCase):
    def test_pipeline_cancel_supplies_canonical_task_directory_marker(self):
        from application import ApplicationContainer

        async def run():
            with tempfile.TemporaryDirectory() as tmp:
                container = ApplicationContainer(Path(tmp) / "data")
                task = TaskExecution(
                    id="cancel-marker-task",
                    scenario_id="s",
                    scenario_name="s",
                    status=TaskStatus.RUNNING,
                    pipeline=Pipeline(
                        nodes=[
                            PipelineNode(
                                id="n",
                                name="n",
                                type="agent",
                            )
                        ]
                    ),
                    android_project_path="/tmp/src",
                    target_project_path="/tmp/target",
                )
                container.pipeline_service._tasks[task.id] = task
                container.task_repository.ensure_task_dir(task)

                with patch.object(
                    container.task_supervisor,
                    "cancel",
                    new_callable=AsyncMock,
                ) as cancel:
                    await container.pipeline_service.cancel_task(task.id)

                cancel.assert_awaited_once_with(
                    task.id,
                    orphan_command_markers=(
                        str(container.task_repository.task_dir(task.id).resolve()),
                    ),
                )

        asyncio.run(run())

    def test_marks_interrupted_then_cancels_then_persists(self):
        from application import ApplicationContainer, graceful_shutdown

        async def run():
            with tempfile.TemporaryDirectory() as tmp:
                container = ApplicationContainer(Path(tmp) / "data")
                task = TaskExecution(
                    id="shutdown-task",
                    scenario_id="s",
                    scenario_name="s",
                    status=TaskStatus.RUNNING,
                    pipeline=Pipeline(nodes=[PipelineNode(id="n", name="n")]),
                    android_project_path="/tmp/src",
                    target_project_path="/tmp/target",
                )
                container.pipeline_service._tasks[task.id] = task
                events = []
                original_stop = container.task_supervisor.stop_accepting
                original_shutdown = container.task_supervisor.shutdown
                original_persist = container.task_repository.save

                def stop():
                    events.append("stop")
                    original_stop()

                async def shutdown(timeout):
                    self.assertEqual(task.status, TaskStatus.INTERRUPTED)
                    events.append("cancel")
                    await original_shutdown(timeout)

                def persist(value):
                    events.append("persist")
                    original_persist(value)

                async def background():
                    await asyncio.sleep(60)

                container.task_supervisor.submit(task.id, background)
                process = subprocess.Popen(
                    [sys.executable, "-c", "import time; time.sleep(60)"],
                    start_new_session=sys.platform != "win32",
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                process_record = container.task_supervisor.register_process(
                    task.id,
                    process,
                    owner="command",
                )
                with (
                    patch.object(container.task_supervisor, "stop_accepting", stop),
                    patch.object(container.task_supervisor, "shutdown", shutdown),
                    patch.object(container.task_supervisor, "_terminate_process"),
                    patch.object(container.task_repository, "save", persist),
                ):
                    await graceful_shutdown(container, timeout=0.1)

                self.assertLess(events.index("stop"), events.index("cancel"))
                self.assertLess(events.index("cancel"), events.index("persist"))
                self.assertIsNotNone(process.poll())
                self.assertEqual(process_record.outcome, KILLED)
                persisted = json.loads(
                    container.task_repository.task_json_path(task.id).read_text()
                )
                self.assertEqual(persisted["status"], "interrupted")
                self.assertEqual(container.task_supervisor.list_managed(), [])

        asyncio.run(run())

    def test_application_containers_do_not_share_supervisors(self):
        from application import ApplicationContainer

        with tempfile.TemporaryDirectory() as tmp:
            first = ApplicationContainer(Path(tmp) / "first")
            second = ApplicationContainer(Path(tmp) / "second")
            self.assertIsNot(first.task_supervisor, second.task_supervisor)
            self.assertIs(
                first.task_supervisor,
                first.pipeline_service.task_supervisor,
            )
            self.assertIs(
                first.task_supervisor,
                first.test_execution_service.task_supervisor,
            )


if __name__ == "__main__":
    unittest.main()
