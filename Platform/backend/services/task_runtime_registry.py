"""Current-process handles, buffers and subscribers; never persisted."""
from __future__ import annotations

import asyncio
import threading
from typing import Any, Dict, List

from models.models import ProcessInfo


class TaskRuntimeRegistry:
    """Single owner of all non-recoverable state for one application."""

    def __init__(self) -> None:
        self._async_tasks: Dict[str, asyncio.Task] = {}
        self._managed_tasks: Dict[str, list[Any]] = {}
        self._processes: Dict[str, ProcessInfo] = {}
        self._stdout_buffers: Dict[str, Dict[str, List[str]]] = {}
        self._ws_subscribers: Dict[str, list] = {}
        self._sse_queues: Dict[str, Dict[str, asyncio.Queue]] = {}
        self._resources: Dict[str, Any] = {}
        self._resource_lock = threading.RLock()

    @property
    def managed_tasks(self) -> Dict[str, list[Any]]:
        return self._managed_tasks

    @property
    def processes(self) -> Dict[str, ProcessInfo]:
        return self._processes

    @property
    def stdout_buffers(self) -> Dict[str, Dict[str, List[str]]]:
        return self._stdout_buffers

    @property
    def ws_subscribers(self) -> Dict[str, list]:
        return self._ws_subscribers

    @property
    def sse_queues(self) -> Dict[str, Dict[str, asyncio.Queue]]:
        return self._sse_queues

    def register_async_task(self, task_id: str, task: asyncio.Task) -> None:
        self._async_tasks[task_id] = task

    def get_async_task(self, task_id: str):
        return self._async_tasks.get(task_id)

    def remove_async_task(self, task_id: str) -> None:
        self._async_tasks.pop(task_id, None)

    def register_process(self, key: str, info: ProcessInfo) -> None:
        self._processes[key] = info

    def get_process(self, key: str):
        return self._processes.get(key)

    def remove_process(self, key: str) -> None:
        self._processes.pop(key, None)

    def get_stdout_buffer(self, task_id: str) -> Dict[str, List[str]]:
        return self._stdout_buffers.setdefault(task_id, {})

    def get_ws_subscribers(self, task_id: str) -> list:
        return self._ws_subscribers.setdefault(task_id, [])

    def get_sse_queues(self, task_id: str) -> Dict[str, asyncio.Queue]:
        return self._sse_queues.setdefault(task_id, {})

    def get_or_create_resource(self, key: str, factory):
        """Own a process-local resource that must be closed on shutdown."""
        with self._resource_lock:
            resource = self._resources.get(key)
            if resource is None:
                resource = factory()
                self._resources[key] = resource
            return resource

    def get_resource(self, key: str):
        with self._resource_lock:
            return self._resources.get(key)

    def close_resources(self) -> None:
        with self._resource_lock:
            resources = list(self._resources.values())
            self._resources.clear()
        for resource in resources:
            close = (
                getattr(resource, "stop_all", None)
                or getattr(resource, "close", None)
                or getattr(resource, "stop", None)
            )
            if callable(close):
                close()

    def cleanup_task(self, task_id: str) -> None:
        self._async_tasks.pop(task_id, None)
        self._managed_tasks.pop(task_id, None)
        keys_to_remove = [k for k in self._processes if k.startswith(f"{task_id}:")]
        for k in keys_to_remove:
            self._processes.pop(k, None)
        self._stdout_buffers.pop(task_id, None)
        self._ws_subscribers.pop(task_id, None)
        self._sse_queues.pop(task_id, None)
