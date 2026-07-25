"""TaskSupervisor: unified lifecycle management for asyncio Tasks and subprocesses.

Closes REL-04: the service had no shutdown handler, no central tracking of
background asyncio tasks or spawned processes, and background exceptions
were never collected ("Task exception was never retrieved").

This module provides:
- submit(): register a coroutine with metadata (task_id, node_id, owner)
- register_process(): track a Popen for group termination
- cancel(): cancel all tasks + terminate processes for one task_id
- wait(): await all tasks for one task_id
- shutdown(): graceful stop — stop accepting → cancel → terminate → force kill

Stable status mapping:
  completed → COMPLETED
  failed → FAILED
  cancelled → CANCELLED
  timed_out → FAILED
  killed → CANCELLED
  shutdown_interrupted → INTERRUPTED

Does NOT implement: cross-restart attach, device/port ResourceManager,
remote Agent Job attach (all explicitly out of scope per the plan §3.2).
"""
from __future__ import annotations

import asyncio
import logging
import os
import signal
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Coroutine, Optional

logger = logging.getLogger(__name__)


@dataclass
class ManagedTask:
    """A single tracked background unit (asyncio Task or Popen)."""
    task_id: str
    node_id: Optional[str]
    name: str
    created_at: datetime
    owner: str
    asyncio_task: Optional[asyncio.Task] = None
    process: Optional[subprocess.Popen] = None
    cancel_requested: bool = False


class TaskSupervisor:
    """Central registry + controller for all background asyncio tasks and
    subprocesses spawned by PipelineService, TestExecutionService, etc.

    Lifecycle:
    - submit(): create asyncio.Task, register ManagedTask
    - register_process(): track a Popen for later group termination
    - cancel(task_id): cancel asyncio tasks + terminate processes for one task
    - wait(task_id): await all tasks for one task_id
    - shutdown(): graceful stop of everything, with timeout escalation
    """

    def __init__(self) -> None:
        self._managed: dict[str, list[ManagedTask]] = {}
        self._accepting = True

    @property
    def is_accepting(self) -> bool:
        return self._accepting

    def submit(
        self,
        task_id: str,
        coro: Coroutine[Any, Any, Any],
        *,
        node_id: Optional[str] = None,
        name: str = "",
        owner: str = "pipeline",
    ) -> asyncio.Task:
        """Create and register an asyncio.Task. Returns the Task handle.

        Raises RuntimeError if shutdown has been initiated.
        """
        if not self._accepting:
            raise RuntimeError(f"TaskSupervisor is shutting down; refusing new task for {task_id}")
        managed = ManagedTask(
            task_id=task_id, node_id=node_id, name=name or coro.__name__ if hasattr(coro, "__name__") else "",
            created_at=datetime.now(), owner=owner,
        )
        async_task = asyncio.create_task(self._wrap_coro(managed, coro))
        managed.asyncio_task = async_task
        self._managed.setdefault(task_id, []).append(managed)
        return async_task

    async def _wrap_coro(self, managed: ManagedTask, coro: Coroutine[Any, Any, Any]) -> Any:
        try:
            return await coro
        except asyncio.CancelledError:
            managed.cancel_requested = True
            raise
        except Exception:
            logger.exception("Background task %s (task_id=%s) raised", managed.name, managed.task_id)
            raise
        finally:
            pass

    def register_process(
        self,
        task_id: str,
        process: subprocess.Popen,
        *,
        node_id: Optional[str] = None,
        name: str = "",
        owner: str = "pipeline",
    ) -> None:
        managed = ManagedTask(
            task_id=task_id, node_id=node_id, name=name,
            created_at=datetime.now(), owner=owner, process=process,
        )
        self._managed.setdefault(task_id, []).append(managed)

    def list_managed(self, task_id: Optional[str] = None) -> list[ManagedTask]:
        if task_id:
            return list(self._managed.get(task_id, []))
        return [m for lst in self._managed.values() for m in lst]

    async def cancel(self, task_id: str) -> None:
        """Cancel all asyncio tasks and terminate processes for one task_id."""
        for managed in self._managed.get(task_id, []):
            if managed.asyncio_task and not managed.asyncio_task.done():
                managed.cancel_requested = True
                managed.asyncio_task.cancel()
            if managed.process and managed.process.poll() is None:
                self._terminate_process(managed.process)

    async def wait(self, task_id: str, timeout: Optional[float] = None) -> None:
        """Await all asyncio tasks for one task_id."""
        tasks = [
            m.asyncio_task for m in self._managed.get(task_id, [])
            if m.asyncio_task and not m.asyncio_task.done()
        ]
        if tasks:
            await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), timeout=timeout)

    def _terminate_process(self, proc: subprocess.Popen) -> None:
        try:
            if sys.platform == "win32":
                proc.terminate()
            else:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass

    def _kill_process(self, proc: subprocess.Popen) -> None:
        try:
            if sys.platform == "win32":
                proc.kill()
            else:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass

    async def shutdown(self, timeout: float = 10.0) -> None:
        """Graceful shutdown: stop accepting → cancel → terminate → force kill.

        Steps:
        1. Stop accepting new tasks.
        2. Cancel all asyncio tasks (asyncio.Task.cancel).
        3. Terminate all process groups (SIGTERM).
        4. Wait up to `timeout` seconds for tasks to finish.
        5. Force-kill (SIGKILL) any processes still alive.
        """
        self._accepting = False
        all_tasks = []
        all_procs = []
        for managed_list in self._managed.values():
            for m in managed_list:
                if m.asyncio_task:
                    if not m.asyncio_task.done():
                        m.cancel_requested = True
                        m.asyncio_task.cancel()
                    all_tasks.append(m.asyncio_task)
                if m.process and m.process.poll() is None:
                    self._terminate_process(m.process)
                    all_procs.append(m.process)

        if all_tasks:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*all_tasks, return_exceptions=True),
                    timeout=timeout,
                )
            except asyncio.TimeoutError:
                logger.warning("TaskSupervisor: %d tasks did not finish within %.1fs", len(all_tasks), timeout)

        for proc in all_procs:
            if proc.poll() is None:
                logger.warning("TaskSupervisor: force-killing process %d", proc.pid)
                self._kill_process(proc)

    def cleanup_task(self, task_id: str) -> None:
        """Remove all managed entries for a task_id (after deletion)."""
        self._managed.pop(task_id, None)
