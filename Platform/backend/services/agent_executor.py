"""Unified execution boundary for local coding agents."""
from __future__ import annotations

import asyncio
import inspect
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable, Mapping, Optional, Sequence

from services.agent_adapters import (
    AgentAdapterError,
    AgentAdapterRegistry,
    AgentCapabilityError,
    AgentRequest,
)
from services.execution_types import NodeRunResult, NodeRunStatus
from services.skill_manager import SkillManager
from utils.task_supervisor import TaskSupervisor

LineCallback = Callable[[str], Optional[Awaitable[None]]]
EventCallback = Callable[[dict[str, Any]], Optional[Awaitable[None]]]


async def _call(callback, value) -> None:
    if callback is None:
        return
    result = callback(value)
    if inspect.isawaitable(result):
        await result


class AgentExecutor:
    def __init__(
        self,
        registry: AgentAdapterRegistry,
        skill_manager: SkillManager,
        task_supervisor: TaskSupervisor,
    ) -> None:
        self._registry = registry
        self._skills = skill_manager
        self._supervisor = task_supervisor

    async def execute(
        self,
        agent_adapter_name: str,
        skill: Optional[str],
        prompt: str,
        inputs: Mapping[str, str],
        output_paths: Mapping[str, str],
        *,
        task_id: str,
        node_id: str,
        working_dir: Optional[str] = None,
        timeout: Optional[float] = None,
        required_capabilities: Sequence[str] = (),
        mcp_configs: Sequence[Mapping[str, Any]] = (),
        options: Optional[Mapping[str, Any]] = None,
        on_stdout: Optional[LineCallback] = None,
        on_stderr: Optional[LineCallback] = None,
        on_event: Optional[EventCallback] = None,
    ) -> NodeRunResult:
        started_at = datetime.now()
        try:
            adapter = self._registry.get(agent_adapter_name)
            missing = set(required_capabilities) - set(adapter.capabilities)
            if missing:
                raise AgentCapabilityError(
                    f"Adapter {agent_adapter_name} lacks capabilities: "
                    f"{', '.join(sorted(missing))}"
                )
            loaded_skill = None
            if skill:
                if "skill" not in adapter.capabilities:
                    raise AgentCapabilityError(
                        f"Adapter {agent_adapter_name} does not support skills"
                    )
                loaded_skill = self._skills.resolve(skill)
                if loaded_skill is None:
                    raise AgentAdapterError(f"Skill not found: {skill}")
            cwd = Path(working_dir or inputs.get("working_dir") or ".").resolve()
            if not cwd.is_dir():
                raise AgentAdapterError(f"Agent working directory not found: {cwd}")
            request = AgentRequest(
                prompt=prompt,
                working_dir=cwd,
                skill=loaded_skill,
                mcp_configs=tuple(mcp_configs),
                options=dict(options or {}),
            )
            invocation = adapter.prepare(request)
        except (AgentAdapterError, OSError, ValueError) as exc:
            return NodeRunResult(
                NodeRunStatus.FAILED,
                started_at,
                datetime.now(),
                None,
                dict(output_paths),
                str(exc),
            )

        process = None
        stdout = b""
        stderr = b""
        status = NodeRunStatus.FAILED
        exit_code = None
        error = None
        try:
            process = await self._spawn(
                invocation,
                task_id,
                node_id,
                agent_adapter_name,
                cwd=str(invocation.cwd),
                env=dict(invocation.env),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                **adapter._process_group_kwargs(),
            )
            communicate = process.communicate(invocation.stdin.encode("utf-8"))
            if timeout is None:
                stdout, stderr = await communicate
            else:
                stdout, stderr = await asyncio.wait_for(
                    communicate,
                    timeout=max(timeout, 0),
                )
            exit_code = process.returncode
            status = (
                NodeRunStatus.SUCCEEDED
                if exit_code == 0
                else NodeRunStatus.FAILED
            )
            if status == NodeRunStatus.FAILED:
                error = f"Agent exited with code {exit_code}"
        except asyncio.TimeoutError:
            status = NodeRunStatus.TIMED_OUT
            error = f"Agent timed out after {timeout}s"
            if process is not None:
                await self._terminate(task_id, process)
                exit_code = process.returncode
        except asyncio.CancelledError:
            status = NodeRunStatus.CANCELLED
            error = "Agent execution cancelled"
            if process is not None:
                await self._terminate(task_id, process)
                exit_code = process.returncode
            raise
        except (OSError, ValueError) as exc:
            status = NodeRunStatus.FAILED
            error = f"{type(exc).__name__}: {exc}"
        finally:
            if process is not None:
                self._supervisor.unregister_process(
                    task_id,
                    process.pid,
                    status.value,
                )

        stdout_text = stdout.decode("utf-8", errors="replace")
        stderr_text = stderr.decode("utf-8", errors="replace")
        for line in stdout_text.splitlines():
            event = adapter.parse_event(line)
            if event is not None:
                await _call(on_event, event)
            else:
                await _call(on_stdout, line)
        for line in stderr_text.splitlines():
            await _call(on_stderr, line)
        return NodeRunResult(
            status,
            started_at,
            datetime.now(),
            exit_code,
            dict(output_paths),
            error,
        )

    async def _spawn(
        self,
        invocation,
        task_id: str,
        node_id: str,
        adapter_name: str,
        **kwargs,
    ) -> asyncio.subprocess.Process:
        spawn_task = asyncio.create_task(
            asyncio.create_subprocess_exec(*invocation.command, **kwargs)
        )
        try:
            process = await asyncio.shield(spawn_task)
        except asyncio.CancelledError:
            process = await spawn_task
            self._supervisor.register_pid(
                task_id,
                process.pid,
                node_id=node_id,
                name=f"agent-{adapter_name}",
                owner="agent",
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
            name=f"agent-{adapter_name}",
            owner="agent",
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
