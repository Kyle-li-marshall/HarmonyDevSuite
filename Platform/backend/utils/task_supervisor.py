"""Unified lifecycle ownership for background tasks and subprocesses."""
from __future__ import annotations

import asyncio
import inspect
import logging
import os
import signal
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Awaitable, Callable, Coroutine, Optional, Sequence, Union

logger = logging.getLogger(__name__)

COMPLETED = "completed"
FAILED = "failed"
CANCELLED = "cancelled"
TIMED_OUT = "timed_out"
KILLED = "killed"
SHUTDOWN_INTERRUPTED = "shutdown_interrupted"

TASK_STATUS_BY_OUTCOME = {
    COMPLETED: "completed",
    FAILED: "failed",
    CANCELLED: "cancelled",
    TIMED_OUT: "failed",
    KILLED: "cancelled",
    SHUTDOWN_INTERRUPTED: "interrupted",
}


@dataclass
class ManagedTask:
    task_id: str
    node_id: Optional[str]
    name: str
    created_at: datetime
    owner: str
    asyncio_task: Optional[asyncio.Task] = None
    process: Optional[subprocess.Popen] = None
    pid: Optional[int] = None
    process_group_id: Optional[int] = None
    descendant_process_group_ids: set[int] = field(default_factory=set)
    cancel_requested: bool = False
    outcome: Optional[str] = None
    finished_at: Optional[datetime] = None
    error: Optional[str] = None
    metadata: Optional[dict[str, Any]] = None


ProcessRemovedCallback = Callable[
    [str, int, str, str, datetime], Optional[Awaitable[None]]
]


class TaskSupervisor:
    """Lifecycle controller over handles owned by TaskRuntimeRegistry."""

    def __init__(self, runtime_registry=None) -> None:
        if runtime_registry is None:
            from services.task_runtime_registry import TaskRuntimeRegistry

            runtime_registry = TaskRuntimeRegistry()
        self._runtime_registry = runtime_registry
        self._accepting = True
        self._process_removed_callbacks: list[ProcessRemovedCallback] = []

    def set_process_removed_callback(
        self, callback: Optional[ProcessRemovedCallback]
    ) -> None:
        """Register a single owner of process-exit notifications.

        ``PipelineService`` uses this to broadcast ``process_update`` when
        a subprocess leaves the registry, so the frontend process list does
        not retain stale entries after a parallel sibling finishes early.
        This is the only notification path; no second process table is
        maintained (AGENTS.md §6.3).
        """
        if callback is None:
            self._process_removed_callbacks = []
        else:
            self._process_removed_callbacks = [callback]

    @property
    def runtime_registry(self):
        return self._runtime_registry

    @property
    def _managed(self) -> dict[str, list[ManagedTask]]:
        """Compatibility view; TaskRuntimeRegistry owns the live mapping."""
        return self._runtime_registry.managed_tasks

    @property
    def is_accepting(self) -> bool:
        return self._accepting

    def stop_accepting(self) -> None:
        self._accepting = False

    def submit(
        self,
        task_id: str,
        coro_factory: Union[
            Coroutine[Any, Any, Any],
            Callable[[], Coroutine[Any, Any, Any]],
        ],
        *,
        node_id: Optional[str] = None,
        name: str = "",
        owner: str = "pipeline",
    ) -> asyncio.Task:
        if not self._accepting:
            if asyncio.iscoroutine(coro_factory):
                coro_factory.close()
            raise RuntimeError(
                f"TaskSupervisor is shutting down; refusing new task for {task_id}"
            )

        try:
            coro = (
                coro_factory()
                if callable(coro_factory) and not asyncio.iscoroutine(coro_factory)
                else coro_factory
            )
        except Exception:
            logger.exception("Failed to create coroutine for task %s", task_id)
            raise
        if not asyncio.iscoroutine(coro):
            raise TypeError("coro_factory must return a coroutine")

        managed = ManagedTask(
            task_id=task_id,
            node_id=node_id,
            name=name or getattr(coro_factory, "__name__", "") or "anonymous",
            created_at=datetime.now(),
            owner=owner,
        )
        try:
            task = asyncio.create_task(coro, name=f"{task_id}:{managed.name}")
        except Exception:
            coro.close()
            raise
        managed.asyncio_task = task
        self._managed.setdefault(task_id, []).append(managed)
        task.add_done_callback(
            lambda finished, record=managed: self._collect_task_result(record, finished)
        )
        return task

    def _collect_task_result(
        self,
        managed: ManagedTask,
        task: asyncio.Task,
    ) -> None:
        managed.finished_at = datetime.now()
        if task.cancelled():
            managed.outcome = (
                SHUTDOWN_INTERRUPTED if not self._accepting else CANCELLED
            )
        else:
            try:
                exc = task.exception()
            except asyncio.CancelledError:
                managed.outcome = CANCELLED
            else:
                if exc is None:
                    managed.outcome = COMPLETED
                else:
                    managed.outcome = FAILED
                    managed.error = f"{type(exc).__name__}: {exc}"
                    logger.error(
                        "Background task %s (task_id=%s, owner=%s) failed: %s",
                        managed.name,
                        managed.task_id,
                        managed.owner,
                        managed.error,
                    )
        self._remove_record(managed)

    def register_process(
        self,
        task_id: str,
        process: subprocess.Popen,
        *,
        node_id: Optional[str] = None,
        name: str = "",
        owner: str = "pipeline",
        metadata: Optional[dict[str, Any]] = None,
    ) -> ManagedTask:
        managed = ManagedTask(
            task_id=task_id,
            node_id=node_id,
            name=name or f"process-{process.pid}",
            created_at=datetime.now(),
            owner=owner,
            process=process,
            pid=process.pid,
            process_group_id=self._resolve_process_group(process.pid),
            metadata=dict(metadata or {}),
        )
        if not self._accepting:
            managed.outcome = SHUTDOWN_INTERRUPTED
            managed.finished_at = datetime.now()
            self._kill_process(managed)
            return managed
        self._managed.setdefault(task_id, []).append(managed)
        return managed

    def register_pid(
        self,
        task_id: str,
        pid: int,
        *,
        node_id: Optional[str] = None,
        name: str = "",
        owner: str = "agent",
        metadata: Optional[dict[str, Any]] = None,
    ) -> ManagedTask:
        existing = self.get_process(task_id, pid)
        if existing:
            return existing
        managed = ManagedTask(
            task_id=task_id,
            node_id=node_id,
            name=name or f"process-{pid}",
            created_at=datetime.now(),
            owner=owner,
            pid=pid,
            process_group_id=self._resolve_process_group(pid),
            metadata=dict(metadata or {}),
        )
        if not self._accepting:
            managed.outcome = SHUTDOWN_INTERRUPTED
            managed.finished_at = datetime.now()
            self._kill_process(managed)
            return managed
        self._managed.setdefault(task_id, []).append(managed)
        return managed

    def get_process(self, task_id: str, pid: int) -> Optional[ManagedTask]:
        return next(
            (
                item
                for item in self._managed.get(task_id, [])
                if item.pid == pid
            ),
            None,
        )

    def is_process_running(self, task_id: str, pid: int) -> bool:
        managed = self.get_process(task_id, pid)
        return bool(managed and self._process_alive(managed))

    def unregister_process(
        self,
        task_id: str,
        pid: int,
        outcome: str = COMPLETED,
    ) -> None:
        managed = self.get_process(task_id, pid)
        if not managed:
            return
        managed.outcome = outcome
        managed.finished_at = datetime.now()
        self._remove_record(managed)
        self._notify_process_removed(task_id, pid, outcome, managed)

    def _notify_process_removed(
        self,
        task_id: str,
        pid: int,
        outcome: str,
        managed: ManagedTask,
    ) -> None:
        if not self._process_removed_callbacks or pid is None:
            return
        started_at = managed.created_at or datetime.now()
        owner = managed.owner or "pipeline"
        for callback in self._process_removed_callbacks:
            try:
                result = callback(task_id, pid, outcome, owner, started_at)
            except Exception:
                logger.exception(
                    "process_removed_callback failed for task %s pid %s",
                    task_id,
                    pid,
                )
                continue
            if inspect.isawaitable(result):
                self._schedule_process_removed_awaitable(result, task_id, pid)

    @staticmethod
    def _schedule_process_removed_awaitable(
        awaitable, task_id: str, pid: int
    ) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            # No running loop: close the awaitable silently. Sync callers
            # (e.g. shutdown paths) do not need broadcast delivery.
            close = getattr(awaitable, "close", None)
            if callable(close):
                close(awaitable)
            return

        async def _runner():
            try:
                await awaitable
            except Exception:
                logger.exception(
                    "process_removed_callback failed for task %s pid %s",
                    task_id,
                    pid,
                )

        loop.create_task(_runner())

    def _remove_record(self, managed: ManagedTask) -> None:
        records = self._managed.get(managed.task_id)
        if not records:
            return
        try:
            records.remove(managed)
        except ValueError:
            return
        if not records:
            self._managed.pop(managed.task_id, None)

    def list_managed(self, task_id: Optional[str] = None) -> list[ManagedTask]:
        if task_id is not None:
            return list(self._managed.get(task_id, []))
        return [item for records in self._managed.values() for item in records]

    def get_async_task(self, task_id: str) -> Optional[asyncio.Task]:
        for managed in reversed(self._managed.get(task_id, [])):
            if managed.asyncio_task and not managed.asyncio_task.done():
                return managed.asyncio_task
        return None

    async def wait(self, task_id: str, timeout: Optional[float] = None) -> None:
        tasks = [
            item.asyncio_task
            for item in self._managed.get(task_id, [])
            if item.asyncio_task and not item.asyncio_task.done()
        ]
        if not tasks:
            return
        done, pending = await asyncio.wait(tasks, timeout=timeout)
        for task in done:
            if not task.cancelled():
                task.exception()
        if pending:
            raise asyncio.TimeoutError

    async def cancel(
        self,
        task_id: str,
        timeout: float = 3.0,
        *,
        orphan_command_markers: Sequence[str] = (),
    ) -> None:
        records = list(self._managed.get(task_id, []))
        await self._cancel_records(records, timeout=timeout, shutdown=False)
        await self._cancel_orphan_processes(
            orphan_command_markers,
            timeout=timeout,
        )

    async def cancel_processes(self, task_id: str, timeout: float = 3.0) -> None:
        records = [
            item for item in self._managed.get(task_id, []) if item.pid is not None
        ]
        await self._cancel_records(records, timeout=timeout, shutdown=False)

    async def terminate_process(
        self,
        task_id: str,
        pid: int,
        timeout: float = 3.0,
    ) -> bool:
        managed = self.get_process(task_id, pid)
        if not managed:
            return False
        await self._cancel_records([managed], timeout=timeout, shutdown=False)
        return True

    async def shutdown(self, timeout: float = 10.0) -> None:
        self.stop_accepting()
        records = self.list_managed()
        await self._cancel_records(records, timeout=timeout, shutdown=True)

    async def _cancel_records(
        self,
        records: list[ManagedTask],
        *,
        timeout: float,
        shutdown: bool,
    ) -> None:
        tasks: list[asyncio.Task] = []
        process_records: list[ManagedTask] = []
        for managed in records:
            task = managed.asyncio_task
            if task and not task.done():
                managed.cancel_requested = True
                task.cancel()
                tasks.append(task)
            if managed.pid and self._process_alive(managed):
                self._terminate_process(managed)
                process_records.append(managed)

        deadline = asyncio.get_running_loop().time() + max(timeout, 0.0)
        if tasks:
            remaining = max(0.0, deadline - asyncio.get_running_loop().time())
            done, pending = await asyncio.wait(tasks, timeout=remaining)
            for task in done:
                if not task.cancelled():
                    task.exception()
            for task in pending:
                matching = next(
                    (item for item in records if item.asyncio_task is task),
                    None,
                )
                if matching:
                    matching.outcome = TIMED_OUT
                    matching.finished_at = datetime.now()
                logger.warning("Async task did not stop after cancellation: %s", task)

        while process_records and asyncio.get_running_loop().time() < deadline:
            process_records = [
                item for item in process_records if self._process_alive(item)
            ]
            if process_records:
                await asyncio.sleep(0.05)

        for managed in process_records:
            self._kill_process(managed)
            managed.outcome = KILLED
            managed.finished_at = datetime.now()

        kill_deadline = asyncio.get_running_loop().time() + min(max(timeout, 0.0), 1.0)
        while process_records and asyncio.get_running_loop().time() < kill_deadline:
            process_records = [
                item for item in process_records if self._process_alive(item)
            ]
            if process_records:
                await asyncio.sleep(0.05)

        for managed in records:
            task = managed.asyncio_task
            if task and task.done():
                if not task.cancelled():
                    task.exception()
                self._remove_record(managed)
            if managed.process is not None:
                await self._reap_process(managed.process)
            if managed.pid and not self._process_alive(managed):
                if managed.outcome is None:
                    managed.outcome = (
                        SHUTDOWN_INTERRUPTED if shutdown else CANCELLED
                    )
                    managed.finished_at = datetime.now()
                self._remove_record(managed)

    async def _cancel_orphan_processes(
        self,
        command_markers: Sequence[str],
        *,
        timeout: float,
    ) -> None:
        """Terminate detached task children no longer present in the PID tree.

        An agent can launch ``nohup ... &`` and let the child become adopted by
        PID 1 before cancellation. Process ancestry can no longer associate
        that child with the task, so cancellation additionally matches the
        canonical task directory in the detached process command line.
        """
        markers = tuple(
            marker
            for marker in {
                str(marker).strip()
                for marker in command_markers
            }
            if marker
        )
        if not markers or sys.platform == "win32":
            return
        records = await asyncio.to_thread(
            self._discover_processes_by_command_markers,
            markers,
        )
        if not records:
            return

        for managed in records:
            self._terminate_process(managed)
        deadline = asyncio.get_running_loop().time() + max(timeout, 0.0)
        pending = records
        while pending and asyncio.get_running_loop().time() < deadline:
            pending = [
                managed
                for managed in pending
                if self._process_alive(managed)
            ]
            if pending:
                await asyncio.sleep(0.05)
        for managed in pending:
            self._kill_process(managed)

        kill_deadline = (
            asyncio.get_running_loop().time()
            + min(max(timeout, 0.0), 1.0)
        )
        while pending and asyncio.get_running_loop().time() < kill_deadline:
            pending = [
                managed
                for managed in pending
                if self._process_alive(managed)
            ]
            if pending:
                await asyncio.sleep(0.05)
        if pending:
            logger.warning(
                "Detached task processes remained after cancellation: %s",
                [managed.pid for managed in pending],
            )

    @staticmethod
    def _discover_processes_by_command_markers(
        command_markers: Sequence[str],
    ) -> list[ManagedTask]:
        if sys.platform == "win32":
            return []
        try:
            result = subprocess.run(
                ["ps", "-ww", "-axo", "pid,pgid,command"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return []

        current_pid = os.getpid()
        current_group = os.getpgrp()
        records: list[ManagedTask] = []
        seen_targets: set[tuple[str, int]] = set()
        for raw_line in result.stdout.splitlines()[1:]:
            parts = raw_line.strip().split(None, 2)
            if len(parts) != 3:
                continue
            try:
                pid = int(parts[0])
                pgid = int(parts[1])
            except ValueError:
                continue
            command = parts[2]
            if (
                pid <= 1
                or pid == current_pid
                or not any(marker in command for marker in command_markers)
            ):
                continue
            target = (
                ("pid", pid)
                if pgid <= 1 or pgid == current_group
                else ("pgid", pgid)
            )
            if target in seen_targets:
                continue
            seen_targets.add(target)
            records.append(
                ManagedTask(
                    task_id="detached-task-process",
                    node_id=None,
                    name="detached-task-process",
                    created_at=datetime.now(),
                    owner="orphan-cleanup",
                    pid=pid,
                    process_group_id=(
                        None
                        if target[0] == "pid"
                        else pgid
                    ),
                )
            )
        return records

    @staticmethod
    def _resolve_process_group(pid: int) -> Optional[int]:
        if sys.platform == "win32":
            return None
        try:
            return os.getpgid(pid)
        except (ProcessLookupError, PermissionError, OSError):
            return None

    @staticmethod
    def _process_alive(managed: ManagedTask) -> bool:
        if managed.process is not None:
            if managed.process.poll() is None:
                return True
            if (
                managed.process_group_id is None
                or managed.process_group_id == os.getpgrp()
            ):
                return TaskSupervisor._descendant_processes_alive(managed)
            try:
                os.killpg(managed.process_group_id, 0)
                return True
            except PermissionError:
                return True
            except (ProcessLookupError, OSError):
                return TaskSupervisor._descendant_processes_alive(managed)
        if not managed.pid:
            return False
        if (
            managed.process_group_id is not None
            and managed.process_group_id != os.getpgrp()
        ):
            try:
                os.killpg(managed.process_group_id, 0)
                return True
            except PermissionError:
                return True
            except (ProcessLookupError, OSError):
                return TaskSupervisor._descendant_processes_alive(managed)
        try:
            os.kill(managed.pid, 0)
            return True
        except PermissionError:
            return True
        except (ProcessLookupError, OSError):
            return TaskSupervisor._descendant_processes_alive(managed)

    @staticmethod
    def _descendant_processes_alive(managed: ManagedTask) -> bool:
        if sys.platform == "win32":
            return False
        current_group = os.getpgrp()
        for pgid in managed.descendant_process_group_ids:
            if pgid == current_group:
                continue
            try:
                os.killpg(pgid, 0)
                return True
            except PermissionError:
                return True
            except (ProcessLookupError, OSError):
                continue
        return False

    @staticmethod
    def _discover_descendant_process_groups(root_pid: int) -> set[int]:
        """Snapshot process groups below a managed process before its parent exits."""
        if sys.platform == "win32":
            return set()
        try:
            result = subprocess.run(
                ["ps", "-axo", "pid=,ppid=,pgid="],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return set()
        children: dict[int, list[tuple[int, int]]] = {}
        for raw_line in result.stdout.splitlines():
            parts = raw_line.split()
            if len(parts) != 3:
                continue
            try:
                pid, ppid, pgid = (int(part) for part in parts)
            except ValueError:
                continue
            children.setdefault(ppid, []).append((pid, pgid))

        groups: set[int] = set()
        pending = [root_pid]
        seen = {root_pid}
        while pending:
            parent = pending.pop()
            for child_pid, child_pgid in children.get(parent, []):
                if child_pid in seen:
                    continue
                seen.add(child_pid)
                pending.append(child_pid)
                if child_pgid > 0:
                    groups.add(child_pgid)
        groups.discard(os.getpgrp())
        return groups

    @staticmethod
    async def _reap_process(process: subprocess.Popen) -> None:
        try:
            await asyncio.wait_for(asyncio.to_thread(process.wait), timeout=2.0)
        except (asyncio.TimeoutError, subprocess.TimeoutExpired):
            logger.warning("Process %s could not be reaped", process.pid)
        for stream in (process.stdout, process.stderr):
            if stream is not None and not stream.closed:
                stream.close()

    @staticmethod
    def _terminate_process(managed: ManagedTask) -> None:
        TaskSupervisor._signal_process(managed, force=False)

    @staticmethod
    def _kill_process(managed: ManagedTask) -> None:
        TaskSupervisor._signal_process(managed, force=True)

    @staticmethod
    def _signal_process(managed: ManagedTask, *, force: bool) -> None:
        pid = managed.pid
        if not pid:
            return
        if sys.platform == "win32":
            try:
                subprocess.run(
                    ["taskkill", "/T", "/PID", str(pid), *(["/F"] if force else [])],
                    capture_output=True,
                    timeout=3,
                    check=False,
                )
            except subprocess.SubprocessError:
                pass
            return

        pgid = managed.process_group_id
        if pgid is None:
            try:
                pgid = os.getpgid(pid)
            except (ProcessLookupError, PermissionError, OSError):
                pgid = None
        managed.descendant_process_group_ids.update(
            TaskSupervisor._discover_descendant_process_groups(pid)
        )
        sig = signal.SIGKILL if force else signal.SIGTERM
        descendant_groups = managed.descendant_process_group_ids - (
            {pgid} if pgid is not None else set()
        )
        for descendant_pgid in sorted(descendant_groups):
            try:
                os.killpg(descendant_pgid, sig)
            except (ProcessLookupError, PermissionError, OSError):
                continue
        try:
            if pgid is None or pgid == os.getpgrp():
                os.kill(pid, sig)
            else:
                os.killpg(pgid, sig)
        except (ProcessLookupError, PermissionError, OSError):
            return

    def cleanup_task(self, task_id: str) -> None:
        self._runtime_registry.cleanup_task(task_id)
