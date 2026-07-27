"""Canonical on-disk directory layout for one-task-one-directory storage."""
from __future__ import annotations

import shutil
import stat
from pathlib import Path
from typing import Iterable

from models.models import PipelineNode, TaskExecution
from utils.safe_path import validate_path_segment


class TaskDirectoryService:
    """Own path construction and directory lifecycle, but not task JSON I/O."""

    TASKS_SUBDIR = "tasks"
    QUARANTINE_SUBDIR = "quarantine"
    TASK_SUBDIRS = ("workspace", "nodes", "reports", "tmp")

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)

    @property
    def tasks_root(self) -> Path:
        return self.data_dir / self.TASKS_SUBDIR

    @property
    def quarantine_root(self) -> Path:
        return self.data_dir / self.QUARANTINE_SUBDIR

    def task_dir(self, task_id: str) -> Path:
        validate_path_segment(task_id)
        return self.tasks_root / task_id

    def task_json_path(self, task_id: str) -> Path:
        return self.task_dir(task_id) / "task.json"

    def legacy_task_json_path(self, task_id: str) -> Path:
        validate_path_segment(task_id)
        return self.data_dir / f"{task_id}.json"

    @staticmethod
    def iter_nodes(task: TaskExecution) -> Iterable[PipelineNode]:
        for node in task.pipeline.nodes:
            yield node

    def validate_task_paths(self, task: TaskExecution) -> None:
        validate_path_segment(task.id)
        for node in self.iter_nodes(task):
            validate_path_segment(node.id)

    def ensure_task_dir(self, task: TaskExecution) -> Path:
        """Validate every segment before creating any directory."""
        self.validate_task_paths(task)
        task_dir = self.task_dir(task.id)
        task_dir.mkdir(parents=True, exist_ok=True)
        for name in self.TASK_SUBDIRS:
            (task_dir / name).mkdir(exist_ok=True)
        nodes_root = task_dir / "nodes"
        for node in self.iter_nodes(task):
            node_dir = nodes_root / node.id
            (node_dir / "outputs").mkdir(parents=True, exist_ok=True)
            (node_dir / "gates").mkdir(exist_ok=True)
            (node_dir / "attempts").mkdir(exist_ok=True)
        (task_dir / "task.log").touch(exist_ok=True)
        return task_dir

    @staticmethod
    def node_attempt_dir(node_dir: Path, attempt_round: int) -> Path:
        if attempt_round < 1:
            raise ValueError(f"attempt_round must be >= 1, got {attempt_round}")
        attempt_dir = node_dir / "attempts" / str(attempt_round)
        attempt_dir.mkdir(parents=True, exist_ok=True)
        return attempt_dir

    @staticmethod
    def _on_rmtree_error(func, path, _exc_info) -> None:
        try:
            Path(path).chmod(stat.S_IWRITE | stat.S_IREAD)
            func(path)
        except Exception:
            pass

    def delete_canonical_dir(self, task_id: str) -> None:
        path = self.task_dir(task_id)
        if path.exists():
            shutil.rmtree(path, onexc=self._on_rmtree_error)

    def delete_all_task_files(self, task_id: str) -> None:
        self.delete_canonical_dir(task_id)
        self.legacy_task_json_path(task_id).unlink(missing_ok=True)
