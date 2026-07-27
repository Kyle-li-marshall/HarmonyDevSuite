"""Scenario-agnostic Git operations with supervised process cleanup."""
from __future__ import annotations

import asyncio
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from utils.task_supervisor import TaskSupervisor


class GitToolError(RuntimeError):
    pass


@dataclass(frozen=True)
class GitCommandResult:
    stdout: str
    stderr: str
    returncode: int


async def clone_repository(
    repository: str,
    target: Path,
    *,
    timeout: float = 120,
    supervisor: Optional[TaskSupervisor] = None,
    task_id: Optional[str] = None,
    node_id: Optional[str] = None,
) -> GitCommandResult:
    """Clone a repository into a new explicit target directory."""
    executable = shutil.which("git")
    if not executable:
        raise GitToolError("Git executable was not found")
    destination = Path(target).expanduser().resolve()
    if destination.exists():
        raise GitToolError(f"Git clone target already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)

    process = None
    outcome = "failed"
    try:
        process_group = (
            {
                "creationflags": getattr(
                    subprocess,
                    "CREATE_NEW_PROCESS_GROUP",
                    0,
                )
            }
            if sys.platform == "win32"
            else {"start_new_session": True}
        )
        process = await asyncio.create_subprocess_exec(
            executable,
            "clone",
            repository,
            str(destination),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            **process_group,
        )
        if supervisor is not None and task_id:
            supervisor.register_pid(
                task_id,
                process.pid,
                node_id=node_id,
                name="git-clone",
                owner="command",
            )
        try:
            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=max(timeout, 0),
            )
        except asyncio.TimeoutError as exc:
            outcome = "timed_out"
            await _terminate(process, supervisor, task_id)
            raise GitToolError(
                f"Git clone timed out after {timeout}s: {repository}"
            ) from exc
        if process.returncode != 0:
            detail = stderr.decode("utf-8", errors="replace").strip()
            raise GitToolError(
                f"Git clone failed with code {process.returncode}: "
                f"{detail or repository}"
            )
        outcome = "completed"
        return GitCommandResult(
            stdout.decode("utf-8", errors="replace"),
            stderr.decode("utf-8", errors="replace"),
            process.returncode,
        )
    except asyncio.CancelledError:
        outcome = "cancelled"
        if process is not None:
            await _terminate(process, supervisor, task_id)
        raise
    finally:
        if supervisor is not None and task_id and process is not None:
            supervisor.unregister_process(task_id, process.pid, outcome)
        if outcome != "completed" and destination.exists():
            shutil.rmtree(destination)


async def _terminate(
    process: asyncio.subprocess.Process,
    supervisor: Optional[TaskSupervisor],
    task_id: Optional[str],
) -> None:
    if process.returncode is not None:
        return
    terminated = bool(
        supervisor is not None
        and task_id
        and await supervisor.terminate_process(task_id, process.pid)
    )
    if not terminated and process.returncode is None:
        process.kill()
    await process.wait()
