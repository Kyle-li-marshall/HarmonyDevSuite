"""TaskRuntimeRegistry: 当前进程的运行时句柄（不持久化）。

步骤 8 渐进迁移：当前委托 PipelineService 的运行时状态字典，
后续逐步将 _running_async_tasks、_running_processes、_stdout_buffers、
_ws_subscribers、_sse_queues 迁移到此类。

数据归属：
- asyncio Task、Popen、stdout ring buffer、WS/SSE 订阅者 → 本类 (内存)
- 这些数据绝不写入 task.json
"""
from __future__ import annotations

import asyncio
from typing import Dict, List

from models.models import ProcessInfo


class TaskRuntimeRegistry:
    """当前进程的运行时句柄注册表 (步骤 8 facade)。

    持有：
    - asyncio Task（按 task_id）
    - Popen 进程（按 "{task_id}:{pid}"）
    - stdout ring buffer（按 task_id → {node_id: [lines]}）
    - WebSocket 订阅者（按 task_id）
    - SSE 队列（按 task_id → {subscriber_id: Queue}）

    不持久化：重启后全部清空。持久化事实由 FileTaskRepository 管理。
    """

    def __init__(self) -> None:
        self._async_tasks: Dict[str, asyncio.Task] = {}
        self._processes: Dict[str, ProcessInfo] = {}
        self._stdout_buffers: Dict[str, Dict[str, List[str]]] = {}
        self._ws_subscribers: Dict[str, list] = {}
        self._sse_queues: Dict[str, Dict[str, asyncio.Queue]] = {}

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

    def cleanup_task(self, task_id: str) -> None:
        self._async_tasks.pop(task_id, None)
        keys_to_remove = [k for k in self._processes if k.startswith(f"{task_id}:")]
        for k in keys_to_remove:
            self._processes.pop(k, None)
        self._stdout_buffers.pop(task_id, None)
        self._ws_subscribers.pop(task_id, None)
        self._sse_queues.pop(task_id, None)
