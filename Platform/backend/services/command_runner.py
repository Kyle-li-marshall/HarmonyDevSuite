"""Execution boundary for trusted local workflow commands."""
from __future__ import annotations

import asyncio
import inspect
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Awaitable, Callable, Mapping, Optional

from services.execution_types import NodeRunResult, NodeRunStatus
from utils.task_supervisor import TaskSupervisor

LineCallback = Callable[[str], Optional[Awaitable[None]]]


async def _emit(callback: Optional[LineCallback], text: str) -> None:
    if callback is None:
        return
    for line in text.splitlines():
        result = callback(line)
        if inspect.isawaitable(result):
            await result


class CommandRunner:
    def __init__(
        self,
        task_supervisor: TaskSupervisor,
        secret_resolver=None,
    ) -> None:
        self._supervisor = task_supervisor
        self._secrets = secret_resolver

    def _build_env(self, extra: Optional[Mapping[str, str]]) -> dict[str, str]:
        """Build the subprocess environment, injecting secrets from ``.env``.

        Mirrors AgentAdapter._base_env: process environment wins, then
        secrets resolved via SecretResolver (root ``.env``) are added for
        any key not already set. This keeps command nodes able to reach
        tokens (e.g. FIGMA_ACCESS_TOKEN) configured only in ``.env``.
        """
        env = os.environ.copy()
        if self._secrets is not None:
            # Reload .env each time so secrets saved via the config API
            # (which writes through a different SecretResolver instance)
            # are picked up without restarting the backend process.
            self._secrets.reload()
            for key in self._secrets.known_keys():
                if key in env and env[key]:
                    continue
                resolved = self._secrets.resolve(key)
                if resolved:
                    env[key] = resolved
        if extra:
            env.update({str(k): str(v) for k, v in extra.items()})
        # Force Python subprocesses to stream stdout/stderr line-by-line
        # instead of block-buffering when writing to a pipe.
        env.setdefault("PYTHONUNBUFFERED", "1")
        # Force UTF-8 for child process stdout/stderr so non-ASCII text
        # (Chinese errors, structured output) survives the pipe on Windows,
        # where the default OEM code page (cp936/GBK) would mangle it before
        # our UTF-8 decoder reads the bytes.
        env.setdefault("PYTHONUTF8", "1")
        env.setdefault("PYTHONIOENCODING", "utf-8")
        return env

    async def execute(
        self,
        command: str,
        *,
        task_id: str,
        node_id: str,
        cwd: Optional[str] = None,
        timeout: Optional[float] = None,
        env: Optional[Mapping[str, str]] = None,
        output_paths: Optional[Mapping[str, str]] = None,
        on_stdout: Optional[LineCallback] = None,
        on_stderr: Optional[LineCallback] = None,
    ) -> NodeRunResult:
        started_at = datetime.now()
        process = None
        stdout = b""
        stderr = b""
        exit_code = None
        status = NodeRunStatus.FAILED
        error = None
        working_dir = Path(cwd or ".").resolve()
        if not working_dir.is_dir():
            return NodeRunResult(
                status,
                started_at,
                datetime.now(),
                None,
                dict(output_paths or {}),
                f"Command working directory not found: {working_dir}",
            )
        merged_env = self._build_env(env)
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
        try:
            process = await self._spawn(
                command,
                task_id,
                node_id,
                cwd=str(working_dir),
                env=merged_env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                **process_group,
            )

            async def _read_stdout():
                nonlocal stdout
                while True:
                    line_bytes = await process.stdout.readline()
                    if not line_bytes:
                        break
                    line = line_bytes.decode("utf-8", errors="replace").rstrip("\n\r")
                    stdout += line_bytes
                    await _emit(on_stdout, line)

            async def _read_stderr():
                nonlocal stderr
                while True:
                    line_bytes = await process.stderr.readline()
                    if not line_bytes:
                        break
                    line = line_bytes.decode("utf-8", errors="replace").rstrip("\n\r")
                    stderr += line_bytes
                    await _emit(on_stderr, line)

            stdout_task = asyncio.create_task(_read_stdout())
            stderr_task = asyncio.create_task(_read_stderr())
            try:
                if timeout is None:
                    await process.wait()
                else:
                    await asyncio.wait_for(process.wait(), timeout=max(timeout, 0))
            except (asyncio.TimeoutError, asyncio.CancelledError):
                # Cancel readers before terminating so they unblock promptly.
                stdout_task.cancel()
                stderr_task.cancel()
                await asyncio.gather(stdout_task, stderr_task, return_exceptions=True)
                raise
            await asyncio.gather(stdout_task, stderr_task)
            exit_code = process.returncode
            status = (
                NodeRunStatus.SUCCEEDED
                if exit_code == 0
                else NodeRunStatus.FAILED
            )
            if status == NodeRunStatus.FAILED:
                error = f"Command exited with code {exit_code}"
        except asyncio.TimeoutError:
            status = NodeRunStatus.TIMED_OUT
            error = f"Command timed out after {timeout}s"
            if process is not None:
                await self._terminate(task_id, process)
                exit_code = process.returncode
        except asyncio.CancelledError:
            status = NodeRunStatus.CANCELLED
            error = "Command execution cancelled"
            if process is not None:
                await self._terminate(task_id, process)
                exit_code = process.returncode
            raise
        except OSError as exc:
            error = f"{type(exc).__name__}: {exc}"
        finally:
            if process is not None:
                self._supervisor.unregister_process(
                    task_id,
                    process.pid,
                    status.value,
                )
        return NodeRunResult(
            status,
            started_at,
            datetime.now(),
            exit_code,
            dict(output_paths or {}),
            error,
        )

    async def _spawn(
        self,
        command: str,
        task_id: str,
        node_id: str,
        **kwargs,
    ) -> asyncio.subprocess.Process:
        spawn_task = asyncio.create_task(
            asyncio.create_subprocess_shell(command, **kwargs)
        )
        try:
            process = await asyncio.shield(spawn_task)
        except asyncio.CancelledError:
            process = await spawn_task
            self._supervisor.register_pid(
                task_id,
                process.pid,
                node_id=node_id,
                name="workflow-command",
                owner="command",
            )
            await self._terminate(task_id, process)
            self._supervisor.unregister_process(
                task_id,
                process.pid,
                NodeRunStatus.CANCELLED.value,
            )
            raise
        self._supervisor.register_pid(
            task_id,
            process.pid,
            node_id=node_id,
            name="workflow-command",
            owner="command",
        )
        return process

    async def _terminate(
        self,
        task_id: str,
        process: asyncio.subprocess.Process,
    ) -> None:
        terminated = await self._supervisor.terminate_process(
            task_id,
            process.pid,
        )
        if not terminated and process.returncode is None:
            process.kill()
        try:
            await asyncio.wait_for(process.wait(), timeout=3)
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()
