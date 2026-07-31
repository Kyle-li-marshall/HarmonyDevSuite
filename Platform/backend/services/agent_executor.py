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
    build_agent_environment,
)
from services.execution_types import NodeRunResult, NodeRunStatus
from services.skill_manager import SkillManager
from utils.task_supervisor import TaskSupervisor

LineCallback = Callable[[str], Optional[Awaitable[None]]]
EventCallback = Callable[[dict[str, Any]], Optional[Awaitable[None]]]
SessionCallback = Callable[[str], Optional[Awaitable[None]]]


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

    def supports_capability(
        self,
        agent_adapter_name: str,
        capability: str,
    ) -> bool:
        adapter = self._registry.get(agent_adapter_name)
        return capability in adapter.capabilities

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
        on_session: Optional[SessionCallback] = None,
        session_id: Optional[str] = None,
        scenario_id: Optional[str] = None,
        runtime_config: Optional[Mapping[str, Any]] = None,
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
            if (
                session_id is not None
                and "session_continue" not in adapter.capabilities
            ):
                raise AgentCapabilityError(
                    f"Adapter {agent_adapter_name} does not support session continuation"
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
            merged_options: dict[str, Any] = dict(options or {})
            # Inject scenario-aware agent environment (e.g. Cangjie migration
            # env vars) when a scenario context is provided. Non-Cangjie scenarios
            # and callers that omit these args are unaffected (build_agent_environment
            # returns base env with no Cangjie vars when scenario_id is None/unknown).
            if scenario_id is not None:
                import os as _os
                suite_root = Path(_os.environ.get("SUITE_ROOT") or cwd.parents[-1])
                env = build_agent_environment(
                    agent_adapter_name,
                    runtime_config or {},
                    suite_root=suite_root,
                    scenario_id=scenario_id,
                )
                prior_env = merged_options.get("env")
                if not isinstance(prior_env, Mapping):
                    prior_env = {}
                merged_options["env"] = {**env, **dict(prior_env)}
            request = AgentRequest(
                prompt=prompt,
                working_dir=cwd,
                skill=loaded_skill,
                mcp_configs=tuple(mcp_configs),
                options=merged_options,
                session_id=session_id,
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
        stdout_task = None
        stderr_task = None
        extracted_sid: Optional[str] = None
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
            if invocation.stdin:
                process.stdin.write(invocation.stdin.encode("utf-8"))
                await process.stdin.drain()
            if process.stdin:
                process.stdin.close()

            async def _read_stdout():
                nonlocal extracted_sid
                while True:
                    line_bytes = await process.stdout.readline()
                    if not line_bytes:
                        break
                    line = line_bytes.decode("utf-8", errors="replace").rstrip("\n\r")
                    event = adapter.parse_event(line)
                    if event is not None:
                        await _call(on_event, event)
                    else:
                        await _call(on_stdout, line)
                    if extracted_sid is None:
                        extracted_sid = adapter.parse_session_id(line)
                        if extracted_sid is not None:
                            await _call(on_session, extracted_sid)

            async def _read_stderr():
                while True:
                    line_bytes = await process.stderr.readline()
                    if not line_bytes:
                        break
                    line = line_bytes.decode("utf-8", errors="replace").rstrip("\n\r")
                    await _call(on_stderr, line)

            stdout_task = asyncio.create_task(_read_stdout())
            stderr_task = asyncio.create_task(_read_stderr())
            if timeout is None:
                await process.wait()
            else:
                await asyncio.wait_for(process.wait(), timeout=max(timeout, 0))
            await asyncio.gather(stdout_task, stderr_task)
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
            if stdout_task:
                stdout_task.cancel()
            if stderr_task:
                stderr_task.cancel()
            if process is not None:
                await self._terminate(task_id, process)
                exit_code = process.returncode
        except asyncio.CancelledError:
            status = NodeRunStatus.CANCELLED
            error = "Agent execution cancelled"
            if stdout_task:
                stdout_task.cancel()
            if stderr_task:
                stderr_task.cancel()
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
        return NodeRunResult(
            status,
            started_at,
            datetime.now(),
            exit_code,
            dict(output_paths),
            error,
            session_id=extracted_sid or session_id,
        )

    async def continue_session(
        self,
        agent_adapter_name: str,
        session_id: str,
        message: str,
        *,
        task_id: str,
        node_id: str,
        working_dir: Optional[str] = None,
        timeout: Optional[float] = None,
        output_paths: Optional[Mapping[str, str]] = None,
        options: Optional[Mapping[str, Any]] = None,
        on_stdout: Optional[LineCallback] = None,
        on_stderr: Optional[LineCallback] = None,
        on_event: Optional[EventCallback] = None,
        on_session: Optional[SessionCallback] = None,
        scenario_id: Optional[str] = None,
        runtime_config: Optional[Mapping[str, Any]] = None,
    ) -> NodeRunResult:
        """Continue an agent session with a follow-up message."""
        return await self.execute(
            agent_adapter_name,
            None,
            message,
            {},
            output_paths or {},
            task_id=task_id,
            node_id=node_id,
            working_dir=working_dir,
            timeout=timeout,
            required_capabilities=("session_continue",),
            options=options,
            on_stdout=on_stdout,
            on_stderr=on_stderr,
            on_event=on_event,
            on_session=on_session,
            session_id=session_id,
            scenario_id=scenario_id,
            runtime_config=runtime_config,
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
