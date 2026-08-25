"""Unified execution boundary for local coding agents."""
from __future__ import annotations

import asyncio
import inspect
import os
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
EnvironmentProvider = Callable[[str], Mapping[str, str]]

# Coding-agent JSONL records can embed complete tool results. Keep the stream
# bounded, but allow records substantially larger than asyncio's 64 KiB
# default so a legitimate tool response does not abort the whole workflow.
AGENT_STREAM_READER_LIMIT = 8 * 1024 * 1024
AGENT_SILENCE_HEARTBEAT_SECONDS = 60.0
# When a subagent's time_updated has not changed for this many seconds, we
# consider it stale: the agent process likely finished the subagent call but
# never emitted a completion event on stdout. Treating it as completed avoids
# an endless stream of ``subagent_running`` heartbeats that block the node.
SUBAGENT_STALE_SECONDS = 120.0
PERMISSION_REQUIRED_EVENT = "permission_required"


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
        environment_provider: Optional[EnvironmentProvider] = None,
    ) -> None:
        self._registry = registry
        self._skills = skill_manager
        self._supervisor = task_supervisor
        self._environment_provider = environment_provider

    def supports_capability(
        self,
        agent_adapter_name: str,
        capability: str,
    ) -> bool:
        adapter = self._registry.get(agent_adapter_name)
        return capability in adapter.capabilities

    async def load_subagent_conversation(
        self,
        agent_adapter_name: str,
        session_id: str,
    ) -> Optional[dict[str, Any]]:
        adapter = self._registry.get(agent_adapter_name)
        return await asyncio.to_thread(
            adapter.load_subagent_conversation,
            session_id,
        )

    async def list_sessions(
        self,
        agent_adapter_name: str,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        adapter = self._registry.get(agent_adapter_name)
        return await asyncio.to_thread(
            adapter.list_sessions,
            limit,
        )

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
        authorized_external_paths: Optional[Mapping[str, Any]] = None,
        timeout: Optional[float] = None,
        required_capabilities: Sequence[str] = (),
        mcp_configs: Sequence[Mapping[str, Any]] = (),
        options: Optional[Mapping[str, Any]] = None,
        on_stdout: Optional[LineCallback] = None,
        on_stderr: Optional[LineCallback] = None,
        on_event: Optional[EventCallback] = None,
        on_protocol: Optional[LineCallback] = None,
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
            request_options = dict(options or {})
            provided_env: dict[str, str] = {}
            if self._environment_provider is not None:
                provided_env.update(
                    self._environment_provider(agent_adapter_name) or {}
                )
            if scenario_id is not None:
                configured_root = (
                    provided_env.get("SUITE_ROOT")
                    or os.environ.get("SUITE_ROOT")
                )
                suite_root = (
                    Path(configured_root).expanduser().resolve()
                    if configured_root
                    else Path(__file__).resolve().parents[3]
                )
                provided_env.update(
                    build_agent_environment(
                        agent_adapter_name,
                        runtime_config or {},
                        suite_root=suite_root,
                        scenario_id=scenario_id,
                    )
                )
            explicit_env = request_options.get("env")
            if isinstance(explicit_env, Mapping):
                provided_env.update(explicit_env)
            if provided_env:
                request_options["env"] = provided_env
            request = AgentRequest(
                prompt=prompt,
                working_dir=cwd,
                skill=loaded_skill,
                mcp_configs=tuple(mcp_configs),
                options=request_options,
                session_id=session_id,
                allowed_external_directories=self._allowed_external_directories(
                    cwd,
                    loaded_skill,
                    inputs,
                    output_paths,
                    authorized_external_paths,
                ),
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
        heartbeat_task = None
        permission_termination_task = None
        permission_error: Optional[str] = None
        extracted_sid: Optional[str] = None
        completed_child_sessions: set[str] = set()
        stale_notified: set[str] = set()
        observed_child_updates: dict[str, Any] = {}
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
                limit=AGENT_STREAM_READER_LIMIT,
                **adapter._process_group_kwargs(),
            )
            if invocation.stdin:
                process.stdin.write(invocation.stdin.encode("utf-8"))
                await process.stdin.drain()
            if process.stdin:
                process.stdin.close()

            loop = asyncio.get_running_loop()
            started_monotonic = loop.time()
            last_activity = started_monotonic
            last_heartbeat = started_monotonic

            async def _read_stdout():
                nonlocal extracted_sid
                nonlocal last_activity
                nonlocal permission_error
                nonlocal permission_termination_task
                while True:
                    line_bytes = await process.stdout.readline()
                    if not line_bytes:
                        break
                    last_activity = loop.time()
                    line = line_bytes.decode("utf-8", errors="replace").rstrip("\n\r")
                    output = adapter.parse_output(line)
                    if output.raw_protocol is not None:
                        await _call(
                            on_protocol,
                            adapter.redact_sensitive_text(output.raw_protocol),
                        )
                    if output.event is not None:
                        child_session_id = str(
                            output.event.get("session_id") or ""
                        ).strip()
                        child_status = str(
                            output.event.get("status") or ""
                        ).strip().lower()
                        if (
                            child_session_id
                            and child_status
                            in {"completed", "success", "failed", "error"}
                        ):
                            completed_child_sessions.add(child_session_id)
                        await _call(on_event, output.event)
                    if output.user_line is not None:
                        await _call(
                            on_stdout,
                            adapter.redact_sensitive_text(output.user_line),
                        )
                    if (
                        output.event is not None
                        and output.event.get("type")
                        == PERMISSION_REQUIRED_EVENT
                    ):
                        permission_error = str(
                            output.event.get("message")
                            or "Agent requires additional permission"
                        )
                        permission_termination_task = asyncio.create_task(
                            self._terminate(task_id, process)
                        )
                        break
                    if extracted_sid is None:
                        extracted_sid = adapter.parse_session_id(line)
                        if extracted_sid is not None:
                            await _call(on_session, extracted_sid)

            async def _read_stderr():
                nonlocal last_activity
                while True:
                    line_bytes = await process.stderr.readline()
                    if not line_bytes:
                        break
                    last_activity = loop.time()
                    line = line_bytes.decode("utf-8", errors="replace").rstrip("\n\r")
                    await _call(on_stderr, line)

            async def _monitor_agent_progress():
                nonlocal last_heartbeat
                interval = max(float(AGENT_SILENCE_HEARTBEAT_SECONDS), 0.01)
                while process.returncode is None:
                    await asyncio.sleep(interval)
                    if process.returncode is not None:
                        break
                    now = loop.time()
                    elapsed = now - started_monotonic
                    if extracted_sid:
                        try:
                            child_sessions = await asyncio.to_thread(
                                adapter.list_subagent_sessions,
                                extracted_sid,
                            )
                        except (OSError, ValueError, RuntimeError):
                            child_sessions = []
                        now_ms = datetime.now().timestamp() * 1000
                        stale_threshold_ms = now_ms - (
                            SUBAGENT_STALE_SECONDS * 1000
                        )
                        for child in child_sessions:
                            child_session_id = str(
                                child.get("session_id") or ""
                            ).strip()
                            if (
                                not child_session_id
                                or child_session_id in completed_child_sessions
                                or child_session_id in stale_notified
                            ):
                                continue
                            updated_at = child.get("updated_at")
                            prev_updated_at = observed_child_updates.get(
                                child_session_id
                            )
                            if prev_updated_at == updated_at:
                                # time_updated unchanged since last poll
                                if (
                                    isinstance(updated_at, (int, float))
                                    and float(updated_at) < stale_threshold_ms
                                ):
                                    # Subagent has been idle beyond the stale
                                    # threshold: its parent session moved on
                                    # but no completion event arrived on
                                    # stdout.  Synthesize a completion event so
                                    # downstream consumers stop waiting.
                                    completed_child_sessions.add(
                                        child_session_id
                                    )
                                    stale_notified.add(child_session_id)
                                    created_at = child.get("created_at")
                                    duration_seconds = None
                                    if isinstance(
                                        created_at, (int, float)
                                    ) and isinstance(
                                        updated_at, (int, float)
                                    ):
                                        duration_seconds = round(
                                            max(
                                                float(updated_at)
                                                - float(created_at),
                                                0.0,
                                            )
                                            / 1000,
                                            1,
                                        )
                                    title = str(
                                        child.get("title")
                                        or child.get("agent_name")
                                        or "subagent"
                                    )
                                    await _call(
                                        on_event,
                                        {
                                            "type": "subagent_completed",
                                            "phase": "subagent",
                                            "message": title,
                                            "agent_name": str(
                                                child.get("agent_name")
                                                or "subagent"
                                            ),
                                            "status": "completed",
                                            "session_id": child_session_id,
                                            "parent_session_id": extracted_sid,
                                            "duration_seconds": duration_seconds,
                                            "summary": (
                                                "Subagent session went stale; "
                                                "auto-completed by heartbeat "
                                                "monitor."
                                            ),
                                        },
                                    )
                                continue
                            observed_child_updates[child_session_id] = updated_at
                            created_at = child.get("created_at")
                            duration_seconds = None
                            if isinstance(created_at, (int, float)):
                                duration_seconds = round(
                                    max(now_ms - float(created_at), 0.0) / 1000,
                                    1,
                                )
                            title = str(
                                child.get("title")
                                or child.get("agent_name")
                                or "subagent"
                            )
                            await _call(
                                on_event,
                                {
                                    "type": "subagent_running",
                                    "phase": "subagent",
                                    "message": title,
                                    "agent_name": str(
                                        child.get("agent_name") or "subagent"
                                    ),
                                    "status": "running",
                                    "session_id": child_session_id,
                                    "parent_session_id": extracted_sid,
                                    "duration_seconds": duration_seconds,
                                    "summary": None,
                                },
                            )
                    silence = now - last_activity
                    if silence < interval or now - last_heartbeat < interval:
                        continue
                    message = (
                        "Agent process is still active; waiting for the current "
                        "tool or subagent to return."
                    )
                    await _call(
                        on_event,
                        {
                            "type": "agent_heartbeat",
                            "phase": "execution",
                            "message": message,
                            "elapsed_seconds": round(elapsed, 1),
                            "silence_seconds": round(silence, 1),
                        },
                    )
                    last_heartbeat = now

            stdout_task = asyncio.create_task(_read_stdout())
            stderr_task = asyncio.create_task(_read_stderr())
            if on_stdout is not None or on_event is not None:
                heartbeat_task = asyncio.create_task(_monitor_agent_progress())

            # Generic progress file tailer: if the node declares a "progress"
            # output of type "file", tail it and push new lines through
            # on_stdout so they appear in the frontend Log tab in real time.
            progress_tail_task: Optional[asyncio.Task] = None
            progress_path_str = output_paths.get("progress", "")
            if progress_path_str and on_stdout is not None:
                progress_path = Path(progress_path_str)

                async def _tail_progress_file(
                    path: Path,
                    pid: int,
                ) -> None:
                    """Tail a progress file and push lines through on_stdout."""
                    import os as _os

                    while not path.exists():
                        # Stop if the agent process has exited
                        if process.returncode is not None:
                            return
                        await asyncio.sleep(1)
                    with open(path, "r", encoding="utf-8", errors="replace") as f:
                        while True:
                            line = f.readline()
                            if line:
                                text = line.rstrip("\n\r")
                                if text:
                                    await _call(on_stdout, text)
                            else:
                                if process.returncode is not None:
                                    # Drain any remaining content
                                    remaining = f.read()
                                    for tail_line in remaining.splitlines():
                                        if tail_line:
                                            await _call(on_stdout, tail_line)
                                    return
                                await asyncio.sleep(0.5)

                progress_tail_task = asyncio.create_task(
                    _tail_progress_file(progress_path, process.pid)
                )
            if timeout is None:
                await process.wait()
            else:
                await asyncio.wait_for(process.wait(), timeout=max(timeout, 0))
            await asyncio.gather(stdout_task, stderr_task)
            if permission_termination_task is not None:
                await permission_termination_task
            exit_code = process.returncode
            if permission_error is not None:
                status = NodeRunStatus.BLOCKED
                error = permission_error
            else:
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
            if progress_tail_task is not None:
                progress_tail_task.cancel()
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
            if progress_tail_task is not None:
                progress_tail_task.cancel()
            if process is not None:
                await self._terminate(task_id, process)
                exit_code = process.returncode
            raise
        except (OSError, ValueError) as exc:
            status = NodeRunStatus.FAILED
            error = f"{type(exc).__name__}: {exc}"
        finally:
            if progress_tail_task is not None:
                progress_tail_task.cancel()
                await asyncio.gather(progress_tail_task, return_exceptions=True)
            if heartbeat_task is not None:
                heartbeat_task.cancel()
                await asyncio.gather(heartbeat_task, return_exceptions=True)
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

    @staticmethod
    def _allowed_external_directories(
        working_dir: Path,
        skill,
        inputs: Mapping[str, Any],
        output_paths: Mapping[str, str],
        authorized_external_paths: Optional[Mapping[str, Any]] = None,
    ) -> tuple[Path, ...]:
        """Collect exact external roots already authorized by workflow inputs."""
        working_root = working_dir.expanduser().resolve()
        candidates: list[Path] = []

        def add_path(value: Any, *, output: bool = False) -> None:
            if isinstance(value, Mapping):
                for nested in value.values():
                    add_path(nested, output=output)
                return
            if isinstance(value, (list, tuple, set)):
                for nested in value:
                    add_path(nested, output=output)
                return
            if not isinstance(value, (str, os.PathLike)):
                return
            raw = str(value).strip()
            if not raw:
                return
            path = Path(raw).expanduser()
            if not path.is_absolute():
                return
            resolved = path.resolve(strict=False)
            root = resolved.parent if output or resolved.is_file() else resolved
            if root == Path(root.anchor):
                return
            try:
                root.relative_to(working_root)
                return
            except ValueError:
                pass
            candidates.append(root)

        add_path(inputs)
        add_path(authorized_external_paths or {})
        add_path(output_paths, output=True)
        if skill is not None:
            add_path(skill.path)
            if skill.companion_agent_root is not None:
                add_path(skill.companion_agent_root)

        roots: list[Path] = []
        for candidate in sorted(set(candidates), key=lambda item: (len(item.parts), str(item))):
            if any(
                candidate == root or candidate.is_relative_to(root)
                for root in roots
            ):
                continue
            roots.append(candidate)
        return tuple(roots)

    async def continue_session(
        self,
        agent_adapter_name: str,
        session_id: str,
        message: str,
        *,
        task_id: str,
        node_id: str,
        working_dir: Optional[str] = None,
        authorized_external_paths: Optional[Mapping[str, Any]] = None,
        timeout: Optional[float] = None,
        output_paths: Optional[Mapping[str, str]] = None,
        options: Optional[Mapping[str, Any]] = None,
        on_stdout: Optional[LineCallback] = None,
        on_stderr: Optional[LineCallback] = None,
        on_event: Optional[EventCallback] = None,
        on_protocol: Optional[LineCallback] = None,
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
            authorized_external_paths=authorized_external_paths,
            timeout=timeout,
            required_capabilities=("session_continue",),
            options=options,
            on_stdout=on_stdout,
            on_stderr=on_stderr,
            on_event=on_event,
            on_protocol=on_protocol,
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
