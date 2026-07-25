"""The single read/write boundary for persisted task facts."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import tempfile
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from models.models import TaskExecution
from services.task_directory_service import TaskDirectoryService
from utils.safe_path import UnsafeAssetNameError, validate_path_segment

logger = logging.getLogger(__name__)

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows uses the in-process lock.
    fcntl = None


class StaleSnapshotError(RuntimeError):
    """The caller tried to replace a newer canonical snapshot."""

    def __init__(self, task_id: str, incoming: int, disk: int):
        self.task_id = task_id
        self.incoming_revision = incoming
        self.disk_revision = disk
        super().__init__(
            f"Stale snapshot for {task_id}: incoming revision {incoming} "
            f"!= disk revision {disk}; refusing to overwrite canonical state"
        )


class CorruptCanonicalError(RuntimeError):
    """A canonical snapshot exists but cannot be safely version-checked."""

    def __init__(self, task_id: str):
        self.task_id = task_id
        super().__init__(
            f"Canonical task.json for {task_id} is corrupt; refusing to overwrite"
        )


class FileTaskRepository:
    """Own task snapshots, revisions, atomic replacement and quarantine."""

    def __init__(
        self,
        data_dir: Path,
        directory_service: Optional[TaskDirectoryService] = None,
    ) -> None:
        self._directory = directory_service or TaskDirectoryService(data_dir)
        self._tasks: dict[str, TaskExecution] = {}
        self._write_locks: dict[str, threading.Lock] = {}
        self._write_locks_guard = threading.Lock()

    @property
    def data_dir(self) -> Path:
        return self._directory.data_dir

    @property
    def directory_service(self) -> TaskDirectoryService:
        return self._directory

    @property
    def tasks(self) -> dict[str, TaskExecution]:
        """Compatibility-visible live map; the repository remains its owner."""
        return self._tasks

    @property
    def write_locks(self) -> dict[str, threading.Lock]:
        return self._write_locks

    def tasks_root(self) -> Path:
        return self._directory.tasks_root

    def quarantine_root(self) -> Path:
        return self._directory.quarantine_root

    def task_dir(self, task_id: str) -> Path:
        return self._directory.task_dir(task_id)

    def task_json_path(self, task_id: str) -> Path:
        return self._directory.task_json_path(task_id)

    def legacy_task_json_path(self, task_id: str) -> Path:
        return self._directory.legacy_task_json_path(task_id)

    def ensure_task_dir(self, task: TaskExecution) -> Path:
        return self._directory.ensure_task_dir(task)

    def task_write_lock(self, task_id: str) -> threading.Lock:
        validate_path_segment(task_id)
        with self._write_locks_guard:
            return self._write_locks.setdefault(task_id, threading.Lock())

    def get(self, task_id: str) -> Optional[TaskExecution]:
        try:
            validate_path_segment(task_id)
        except UnsafeAssetNameError:
            return None
        cached = self._tasks.get(task_id)
        if cached is not None:
            return cached

        canonical_dir = self.task_dir(task_id)
        if canonical_dir.exists():
            loaded = self._load_task_json(self.task_json_path(task_id), task_id)
        else:
            loaded = self._load_task_json(
                self.legacy_task_json_path(task_id),
                task_id,
            )
        if loaded is not None:
            self._tasks[task_id] = loaded
        return loaded

    def require(self, task_id: str) -> TaskExecution:
        task = self.get(task_id)
        if task is None:
            raise KeyError(task_id)
        return task

    def save(self, task: TaskExecution) -> None:
        """CAS the revision and atomically replace the canonical task.json."""
        self._directory.validate_task_paths(task)
        task_dir = self.ensure_task_dir(task)
        with self.task_write_lock(task.id):
            with self._canonical_file_lock(task_dir):
                incoming_revision = task.revision or 0
                disk_revision = self.read_disk_revision(task.id)
                if (
                    disk_revision is not None
                    and incoming_revision != disk_revision
                ):
                    raise StaleSnapshotError(
                        task.id,
                        incoming_revision,
                        disk_revision,
                    )
                new_revision = (
                    disk_revision
                    if disk_revision is not None
                    else incoming_revision
                ) + 1
                snapshot = task.model_copy(deep=True)
                snapshot.revision = new_revision
                payload = snapshot.model_dump_json(indent=2)
                path = self.task_json_path(task.id)
                tmp_fd, tmp_path = tempfile.mkstemp(
                    prefix=f".{task.id}.",
                    suffix=".json.tmp",
                    dir=str(task_dir),
                )
                try:
                    with os.fdopen(tmp_fd, "w", encoding="utf-8") as stream:
                        stream.write(payload)
                        stream.flush()
                        os.fsync(stream.fileno())
                    os.replace(tmp_path, path)
                    self._fsync_directory(task_dir)
                except BaseException:
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass
                    raise

                task.revision = new_revision
                self._tasks[task.id] = task
                legacy_path = self.legacy_task_json_path(task.id)
                if legacy_path.exists():
                    try:
                        legacy_path.unlink()
                    except OSError:
                        logger.warning(
                            "Failed to remove legacy task snapshot %s",
                            legacy_path,
                        )

    async def save_async(self, task: TaskExecution) -> None:
        await asyncio.to_thread(self.save, task)

    def load_all(
        self,
        recover: Optional[Callable[[TaskExecution], None]] = None,
    ) -> list[TaskExecution]:
        """Scan canonical and legacy layouts; canonical directories win."""
        loaded: list[TaskExecution] = []
        loaded_ids: set[str] = set()
        canonical_ids: set[str] = set()
        tasks_root = self.tasks_root()
        if tasks_root.exists():
            canonical_ids = {
                path.name for path in tasks_root.iterdir() if path.is_dir()
            }
            for task_id in sorted(canonical_ids):
                task = self._load_task_json(
                    tasks_root / task_id / "task.json",
                    task_id,
                )
                if task is None:
                    continue
                if recover is not None:
                    recover(task)
                self._tasks[task.id] = task
                loaded.append(task)
                loaded_ids.add(task.id)

        for path in sorted(self.data_dir.glob("task-*.json")):
            task_id = path.stem
            if task_id in canonical_ids or task_id in loaded_ids:
                continue
            task = self._load_task_json(path, task_id)
            if task is None:
                continue
            if recover is not None:
                recover(task)
            self._tasks[task.id] = task
            loaded.append(task)
            loaded_ids.add(task.id)
        return loaded

    def delete(self, task_id: str) -> None:
        validate_path_segment(task_id)
        if task_id not in self._tasks and self.get(task_id) is None:
            raise ValueError(f"Task {task_id} not found")
        self._directory.delete_all_task_files(task_id)
        self._tasks.pop(task_id, None)
        self.forget_lock(task_id)

    def list_all(self) -> list[TaskExecution]:
        return list(self._tasks.values())

    def read_disk_revision(self, task_id: str) -> Optional[int]:
        """Validate the whole canonical model before trusting its revision."""
        path = self.task_json_path(task_id)
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise CorruptCanonicalError(task_id)
            revision = data.get("revision", 0)
            if not isinstance(revision, int) or revision < 0:
                raise CorruptCanonicalError(task_id)
            schema_version = data.get("schema_version", 1)
            if not isinstance(schema_version, int) or schema_version < 1:
                raise CorruptCanonicalError(task_id)
            task = TaskExecution(**data)
            if task.id != task_id:
                raise CorruptCanonicalError(task_id)
            return task.revision
        except CorruptCanonicalError:
            raise
        except Exception as exc:
            raise CorruptCanonicalError(task_id) from exc

    def forget(self, task_id: str, *, delete_files: bool = False) -> None:
        """Forget a failed, not-yet-admitted task and optional partial files."""
        validate_path_segment(task_id)
        if delete_files:
            self._directory.delete_all_task_files(task_id)
        self._tasks.pop(task_id, None)
        self.forget_lock(task_id)

    def forget_lock(self, task_id: str) -> None:
        with self._write_locks_guard:
            self._write_locks.pop(task_id, None)

    def _load_task_json(
        self,
        path: Path,
        expected_id: str,
    ) -> Optional[TaskExecution]:
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("task.json root must be a JSON object")
            revision = data.get("revision", 0)
            if not isinstance(revision, int) or revision < 0:
                raise ValueError(
                    f"revision must be non-negative int, got {revision!r}"
                )
            schema_version = data.get("schema_version", 1)
            if not isinstance(schema_version, int) or schema_version < 1:
                raise ValueError(
                    "schema_version must be a positive integer, "
                    f"got {schema_version!r}"
                )
            task = TaskExecution(**data)
            if task.id != expected_id:
                raise ValueError(
                    f"payload id {task.id!r} != expected {expected_id!r}"
                )
            return task
        except Exception as exc:
            self._quarantine_corrupt_file(path, expected_id, exc)
            return None

    def _quarantine_corrupt_file(
        self,
        path: Path,
        task_id: str,
        exc: Exception,
    ) -> None:
        quarantine = self.quarantine_root()
        quarantine.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
        destination = quarantine / f"{task_id}.{path.name}.{stamp}.bad"
        counter = 0
        while destination.exists():
            counter += 1
            destination = quarantine / (
                f"{task_id}.{path.name}.{stamp}.{counter}.bad"
            )
        try:
            shutil.move(str(path), str(destination))
            logger.error(
                "Quarantined corrupt task file %s: %s; moved to %s",
                path,
                exc,
                destination,
            )
        except OSError:
            logger.exception("Failed to quarantine corrupt task file %s", path)

    @staticmethod
    def _fsync_directory(path: Path) -> None:
        """Persist the rename metadata where the platform supports directory fsync."""
        flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
        try:
            fd = os.open(path, flags)
        except OSError:
            return
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    @staticmethod
    @contextmanager
    def _canonical_file_lock(task_dir: Path):
        """Serialize CAS across repository instances and local processes."""
        lock_path = task_dir / ".task-json.lock"
        descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            if fcntl is not None:
                fcntl.flock(descriptor, fcntl.LOCK_EX)
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(descriptor, fcntl.LOCK_UN)
            os.close(descriptor)
