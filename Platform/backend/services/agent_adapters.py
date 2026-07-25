"""Coding-agent protocol adapters without workflow-specific knowledge."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Optional

from utils.secret_resolver import SecretResolver


class AgentAdapterError(RuntimeError):
    pass


class AgentUnavailableError(AgentAdapterError):
    pass


class AgentCapabilityError(AgentAdapterError):
    pass


@dataclass(frozen=True)
class AgentRequest:
    prompt: str
    working_dir: Path
    skill_path: Optional[Path]
    mcp_configs: tuple[Mapping[str, Any], ...]
    options: Mapping[str, Any]


@dataclass(frozen=True)
class AgentInvocation:
    command: tuple[str, ...]
    cwd: Path
    env: Mapping[str, str]
    stdin: str


class AgentAdapter:
    name = ""
    capabilities: frozenset[str] = frozenset()

    def __init__(
        self,
        *,
        executable_resolver: Callable[[str], Optional[str]] = shutil.which,
        secret_resolver: Optional[SecretResolver] = None,
    ) -> None:
        self._which = executable_resolver
        self._secrets = secret_resolver or SecretResolver(None)

    def prepare(self, request: AgentRequest) -> AgentInvocation:
        raise NotImplementedError

    def parse_event(self, line: str) -> Optional[dict[str, Any]]:
        try:
            value = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            return None
        if not isinstance(value, dict):
            return None
        if value.get("type") == "progress" or {
            "phase",
            "message",
        }.issubset(value):
            return value
        return None

    def _require_executable(self, name: str) -> str:
        executable = self._which(name)
        if not executable:
            raise AgentUnavailableError(f"Agent executable not found: {name}")
        return executable

    def _prompt_with_skill(self, request: AgentRequest) -> str:
        if request.skill_path is None:
            return request.prompt
        instructions = (request.skill_path / "SKILL.md").read_text(
            encoding="utf-8"
        )
        return (
            f"{request.prompt}\n\n"
            f"Loaded Skill: {request.skill_path.name}\n"
            f"{instructions}"
        )

    def _base_env(self, request: AgentRequest) -> dict[str, str]:
        env = os.environ.copy()
        configured_env = request.options.get("env")
        if isinstance(configured_env, Mapping):
            for key, value in configured_env.items():
                if str(key).endswith("_env"):
                    resolved = self._secrets.resolve(str(value))
                    if resolved:
                        env[str(key)[:-4]] = resolved
                elif value is not None:
                    env[str(key)] = str(value)
        return env

    @staticmethod
    def _process_group_kwargs() -> dict[str, Any]:
        if sys.platform == "win32":
            return {
                "creationflags": getattr(
                    subprocess,
                    "CREATE_NEW_PROCESS_GROUP",
                    0,
                )
            }
        return {"start_new_session": True}


class OpenCodeAdapter(AgentAdapter):
    name = "opencode"
    capabilities = frozenset({"skill", "mcp", "structured_events"})

    def prepare(self, request: AgentRequest) -> AgentInvocation:
        executable = self._require_executable("opencode")
        command = [
            executable,
            "run",
            "--format",
            "json",
            "--dir",
            str(request.working_dir),
            "--dangerously-skip-permissions",
        ]
        model = request.options.get("model")
        if model:
            command.extend(["--model", str(model)])
        self._materialize_mcp_config(request)
        return AgentInvocation(
            tuple(command),
            request.working_dir,
            self._base_env(request),
            self._prompt_with_skill(request),
        )

    def _materialize_mcp_config(self, request: AgentRequest) -> None:
        if not request.mcp_configs:
            return
        config_dir = request.working_dir / ".opencode"
        config_dir.mkdir(parents=True, exist_ok=True)
        config_path = config_dir / "opencode.json"
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            config = {}
        if not isinstance(config, dict):
            config = {}
        mcp = config.get("mcp")
        if not isinstance(mcp, dict):
            mcp = {}
        for index, raw in enumerate(request.mcp_configs):
            name = str(raw.get("name") or raw.get("key") or f"mcp-{index}")
            command = raw.get("command")
            if isinstance(command, str):
                command = [command, *(raw.get("args") or [])]
            if not isinstance(command, list) or not command:
                continue
            mcp[name] = {
                "type": "local",
                "command": [str(part) for part in command],
                "enabled": bool(raw.get("enabled", True)),
            }
        config["mcp"] = mcp
        temporary = config_path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(config, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(temporary, config_path)


class DevEcoCoderAdapter(AgentAdapter):
    name = "deveco-coder"
    capabilities = frozenset({"skill", "structured_events"})

    def prepare(self, request: AgentRequest) -> AgentInvocation:
        executable = self._require_executable("deveco")
        command = (
            executable,
            "run",
            "--format",
            "json",
            "--dir",
            str(request.working_dir),
            "--dangerously-skip-permissions",
        )
        return AgentInvocation(
            command,
            request.working_dir,
            self._base_env(request),
            self._prompt_with_skill(request),
        )


class JiuwenSwarmAdapter(AgentAdapter):
    name = "jiuwenswarm"
    capabilities = frozenset({"skill", "structured_events"})

    def prepare(self, request: AgentRequest) -> AgentInvocation:
        conda = self._require_executable("conda")
        command = (
            conda,
            "run",
            "-n",
            str(request.options.get("environment") or "jiuwenclaw"),
            "jiuwenswarm-start",
            "run",
            "--format",
            "json",
            "--dir",
            str(request.working_dir),
        )
        return AgentInvocation(
            command,
            request.working_dir,
            self._base_env(request),
            self._prompt_with_skill(request),
        )


class AgentAdapterRegistry:
    """Per-application registry; no process-global adapter instances."""

    def __init__(self, adapters: Iterable[AgentAdapter] = ()) -> None:
        self._adapters: dict[str, AgentAdapter] = {}
        for adapter in adapters:
            self.register(adapter)

    @classmethod
    def with_defaults(
        cls,
        *,
        secret_resolver: Optional[SecretResolver] = None,
        executable_resolver: Callable[[str], Optional[str]] = shutil.which,
    ) -> "AgentAdapterRegistry":
        kwargs = {
            "secret_resolver": secret_resolver,
            "executable_resolver": executable_resolver,
        }
        return cls(
            (
                OpenCodeAdapter(**kwargs),
                DevEcoCoderAdapter(**kwargs),
                JiuwenSwarmAdapter(**kwargs),
            )
        )

    def register(self, adapter: AgentAdapter) -> None:
        if not adapter.name:
            raise ValueError("AgentAdapter.name must not be empty")
        if adapter.name in self._adapters:
            raise ValueError(f"Duplicate AgentAdapter: {adapter.name}")
        self._adapters[adapter.name] = adapter

    def get(self, name: str) -> AgentAdapter:
        try:
            return self._adapters[name]
        except KeyError as exc:
            raise AgentAdapterError(f"Unknown AgentAdapter: {name}") from exc

    def list_names(self) -> list[str]:
        return sorted(self._adapters)
