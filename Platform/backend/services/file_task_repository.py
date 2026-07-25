"""FileTaskRepository: task.json 的唯一读写入口。

步骤 8 渐进迁移：当前委托 PipelineService 的持久化方法，后续逐步
将所有 task.json 读写从 PipelineService 迁移到此类。

数据归属：
- 任务/节点状态、revision、输入输出路径 → FileTaskRepository (task.json)
- asyncio Task、Popen、stdout buffer、订阅者 → TaskRuntimeRegistry (内存)
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional

from models.models import TaskExecution, TaskStatus
from services.pipeline_service import (
    CorruptCanonicalError,
    PipelineService,
    StaleSnapshotError,
)


class FileTaskRepository:
    """task.json 的唯一读写入口 (步骤 8 facade)。

    当前委托 PipelineService 的方法；后续步骤逐步将 _persist_task、
    _load_task_json、_read_disk_revision 等迁移到此类。
    """

    def __init__(self, pipeline_service: PipelineService) -> None:
        self._ps = pipeline_service

    @property
    def data_dir(self) -> Path:
        return self._ps._data_dir

    def task_dir(self, task_id: str) -> Path:
        return self._ps._task_dir(task_id)

    def task_json_path(self, task_id: str) -> Path:
        return self._ps._task_json_path(task_id)

    def get(self, task_id: str) -> Optional[TaskExecution]:
        return self._ps.get_task(task_id)

    def save(self, task: TaskExecution) -> None:
        self._ps._persist_task(task)

    def save_async(self, task: TaskExecution):
        return self._ps._persist_task_async(task)

    def load_all(self) -> None:
        self._ps.load_all_tasks()

    def delete(self, task_id: str) -> None:
        self._ps.delete_task(task_id)

    def list_all(self) -> list[TaskExecution]:
        return list(self._ps._tasks.values())

    def read_disk_revision(self, task_id: str) -> Optional[int]:
        return self._ps._read_disk_revision(task_id)
