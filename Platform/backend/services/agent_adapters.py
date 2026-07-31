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

from services.skill_manager import LoadedSkill
from tools.files import atomic_write_json_object, read_jsonc_object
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
    skill: Optional[LoadedSkill]
    mcp_configs: tuple[Mapping[str, Any], ...]
    options: Mapping[str, Any]
    session_id: Optional[str] = None


@dataclass(frozen=True)
class AgentInvocation:
    command: tuple[str, ...]
    cwd: Path
    env: Mapping[str, str]
    stdin: str


@dataclass(frozen=True)
class AgentServerRequest:
    working_dir: Path
    port: int
    options: Mapping[str, Any]


DEVECO_UI_PROVIDER_ID = "suite-ui-vision"
DEVECO_UI_API_KEY_ENV = "HARMONY_SUITE_UI_API_KEY"

# Scenario ids whose nodes run the Cangjie (仓颉) migration chain. Only these
# trigger Cangjie env injection in build_agent_environment(); all other
# scenarios keep their subprocess env untouched (zero impact on KMP/ArkTS).
CANGJIE_SCENARIO_IDS: frozenset[str] = frozenset({"full-migration-android-to-cangjie"})


def build_agent_environment(
    adapter_name: str,
    runtime_config: Mapping[str, Any],
    *,
    suite_root: Optional[Path] = None,
    scenario_id: Optional[str] = None,
) -> dict[str, str]:
    env = {
        **os.environ,
        "PYTHONUNBUFFERED": "1",
        "NODE_NO_BUFFER": "1",
        "FORCE_COLOR": "0",
    }
    if suite_root is not None:
        env["SUITE_ROOT"] = str(suite_root)
    if adapter_name == "deveco-coder":
        model = (
            (runtime_config.get("ui_visual_alignment") or {}).get(
                "multimodal_model"
            )
            or {}
        )
        api_key = str(model.get("api_key") or "").strip()
        if bool(model.get("enabled", True)) and api_key:
            env[DEVECO_UI_API_KEY_ENV] = api_key
    if scenario_id in CANGJIE_SCENARIO_IDS:
        env.update(_cangjie_env(runtime_config, suite_root))
    return env


def _cangjie_env(
    runtime_config: Mapping[str, Any],
    suite_root: Optional[Path],
) -> dict[str, str]:
    """Inject Cangjie migration env vars when running a Cangjie scenario.

    The single injection point that frees the Cangjie chain from ~/.hometrans /
    `ht init`: Cangjie skills/agents read these via os.environ. Returns an
    empty dict for non-Cangjie scenarios so KMP/ArkTS pipelines keep their env
    untouched (the caller gates this on CANGJIE_SCENARIO_IDS, but the guard is
    repeated here for direct callers). Secret values are resolved from .env by
    environment_config_service._inject_secrets before this runs, so reading the
    literal field here never touches a stored secret.
    """
    cfg = runtime_config.get("cangjie") or {}
    env: dict[str, str] = {}
    if v := cfg.get("deveco_home"):
        env["DEVECO_HOME"] = v
    if v := cfg.get("deveco_cangjie_path"):
        env["DEVECO_CANGJIE_PATH"] = v
        # build_cangjie.sh (incremental-ui-align Step 4) only reads
        # DEVECO_CANGJIE_HOME, not _PATH — inject both from the same config
        # value so build.py (PATH) and build_cangjie.sh (HOME) both resolve.
        env["DEVECO_CANGJIE_HOME"] = v
    if v := cfg.get("cangjie_stdx_path"):
        env["CANGJIE_STDX_PATH"] = v
    if v := cfg.get("context7_api_key"):
        env["CONTEXT7_API_KEY"] = v
    if v := cfg.get("autotest_api_key"):
        env["TEST_API_KEY"] = v
    if v := cfg.get("hometrans_tool_path"):
        env["HOMETRANS_TOOL_PATH"] = v
    if v := cfg.get("plugin_root"):
        env["HOMETRANS_PLUGIN_ROOT"] = v
    elif suite_root is not None:
        # Default to the platform's Cangjie agents root so opencode can
        # discover self-tester etc. via HOMETRANS_PLUGIN_ROOT/agents/<name>.md
        # without requiring the user to configure plugin_root manually.
        env["HOMETRANS_PLUGIN_ROOT"] = str(
            suite_root / "SubAgents" / "hometrans-cj"
        )
    # UI migration env (batch-ui-align / incremental-ui-align phone-agent navigation)
    if v := cfg.get("glm_api_key"):
        env["GLM_API_KEY"] = v
    if v := cfg.get("glm_base_url"):
        env["GLM_BASE_URL"] = v
    if v := cfg.get("glm_model_name"):
        env["GLM_MODEL_NAME"] = v
    if v := cfg.get("adb_path"):
        env["ADB_PATH"] = v
    if v := cfg.get("gradle_java_home"):
        # Override JAVA_HOME for the agent subprocess only (not the global system
        # env), so Android Gradle builds run by the agent in opencode bash can
        # use a Gradle-compatible JDK even when the system JAVA_HOME is an
        # incompatible one. hmos-fix-build-errors/build.py (cangjie step 6 build)
        # manages its own JDK via DEVECO_HOME/jbr and does NOT read this env.
        env["JAVA_HOME"] = v
    # self_test_runner.py reads ~/.hometrans/config.json by default but honors
    # HOMETRANS_CONFIG env first — point it at the platform-generated config so
    # the Cangjie self-test stage never depends on `ht init`.
    if suite_root is not None:
        env["HOMETRANS_CONFIG"] = str(
            suite_root / "Platform" / "backend" / "data" / "hometrans-config.json"
        )
    return env


def sync_deveco_ui_verification_config(
    project_root: Path,
    runtime_config: Mapping[str, Any],
) -> tuple[str, Optional[Path]]:
    """Merge the Suite-owned visual provider into DevEco project config."""
    root = Path(project_root).expanduser()
    config_path = root / ".deveco" / "deveco.jsonc"
    model = (
        (runtime_config.get("ui_visual_alignment") or {}).get(
            "multimodal_model"
        )
        or {}
    )
    enabled = bool(model.get("enabled", True))
    model_name = str(model.get("name") or "").strip()
    base_url = str(model.get("base_url") or "").strip()
    api_key = str(model.get("api_key") or "").strip()
    complete = enabled and bool(model_name and base_url and api_key)

    if config_path.exists():
        try:
            config = read_jsonc_object(config_path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError(
                f"cannot merge DevEco UI model config at {config_path}: {exc}"
            ) from exc
    else:
        if not complete:
            return "skipped", None
        config = {}

    provider = config.get("provider")
    if not isinstance(provider, dict):
        provider = {}
        config["provider"] = provider
    agents = config.get("agent")
    if not isinstance(agents, dict):
        agents = {}
        config["agent"] = agents

    if not complete:
        changed = provider.pop(DEVECO_UI_PROVIDER_ID, None) is not None
        ui_verification = agents.get("ui_verification")
        if (
            isinstance(ui_verification, dict)
            and str(ui_verification.get("model") or "").startswith(
                f"{DEVECO_UI_PROVIDER_ID}/"
            )
        ):
            agents.pop("ui_verification", None)
            changed = True
        if not provider:
            config.pop("provider", None)
        if not agents:
            config.pop("agent", None)
        if changed:
            atomic_write_json_object(config_path, config)
            return "removed", config_path
        return "skipped", None

    try:
        temperature = float(model.get("temperature", 0.1))
    except (TypeError, ValueError):
        temperature = 0.1
    try:
        max_tokens = int(model.get("max_tokens", 4096))
    except (TypeError, ValueError):
        max_tokens = 4096

    provider[DEVECO_UI_PROVIDER_ID] = {
        "npm": "@ai-sdk/openai-compatible",
        "name": "HarmonyAINativeSUITE UI Vision",
        "options": {
            "baseURL": base_url,
            "apiKey": f"{{env:{DEVECO_UI_API_KEY_ENV}}}",
        },
        "models": {
            model_name: {
                "name": model_name,
                "modalities": {
                    "input": ["text", "image"],
                    "output": ["text"],
                },
                "options": {
                    "temperature": temperature,
                    "maxTokens": max_tokens,
                },
            },
        },
    }
    agents["ui_verification"] = {
        "mode": "subagent",
        "model": f"{DEVECO_UI_PROVIDER_ID}/{model_name}",
        "hidden": True,
    }
    config.setdefault("$schema", "https://opencode.ai/config.json")
    atomic_write_json_object(config_path, config)
    return "configured", config_path


class AgentAdapter:
    name = ""
    display_name = ""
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

    def prepare_server(self, request: AgentServerRequest) -> AgentInvocation:
        raise AgentCapabilityError(
            f"AgentAdapter {self.name} does not support an embedded server"
        )

    def is_available(self) -> bool:
        return bool(self._which(self.executable_name()))

    def executable_name(self) -> str:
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

    def parse_session_id(self, line: str) -> Optional[str]:
        """Extract a resumable session id from adapter-specific output."""
        return None

    def _require_executable(self, name: str) -> str:
        executable = self._which(name)
        if not executable:
            raise AgentUnavailableError(f"Agent executable not found: {name}")
        return executable

    def _prompt_with_skill(self, request: AgentRequest) -> str:
        if request.skill is None:
            return request.prompt
        return (
            f"{request.prompt}\n\n"
            f"Loaded Skill: {request.skill.name}\n"
            f"{request.skill.instructions}"
        )

    def _base_env(self, request: AgentRequest) -> dict[str, str]:
        env = os.environ.copy()
        # Force UTF-8 for child process stdout/stderr so non-ASCII text
        # (Chinese errors, structured events) survives the pipe on Windows,
        # where the default OEM code page (cp936/GBK) would mangle it before
        # our UTF-8 decoder in AgentExecutor reads the bytes.
        env.setdefault("PYTHONUTF8", "1")
        env.setdefault("PYTHONIOENCODING", "utf-8")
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
    display_name = "OpenCode"
    capabilities = frozenset(
        {"skill", "mcp", "structured_events", "session_continue"}
    )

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
        if request.session_id:
            command.extend(["--session", request.session_id])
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

    def executable_name(self) -> str:
        return "opencode"

    def parse_session_id(self, line: str) -> Optional[str]:
        try:
            value = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            return None
        if not isinstance(value, Mapping):
            return None
        session_id = value.get("sessionID")
        if not isinstance(session_id, str) or not session_id.strip():
            return None
        return session_id.strip()

    def prepare_server(self, request: AgentServerRequest) -> AgentInvocation:
        command = [self._require_executable("opencode"), "serve"]
        if bool(request.options.get("pure")):
            command.append("--pure")
        command.extend(
            [
                "--port",
                str(request.port),
                "--hostname",
                "127.0.0.1",
            ]
        )
        for origin in request.options.get("cors") or ():
            command.extend(["--cors", str(origin)])
        env = dict(request.options.get("env") or os.environ)
        return AgentInvocation(
            tuple(command),
            request.working_dir,
            env,
            "",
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
    display_name = "DevEco Code"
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

    def executable_name(self) -> str:
        return "deveco"

    def prepare_server(self, request: AgentServerRequest) -> AgentInvocation:
        runtime_config = request.options.get("runtime_config")
        if not isinstance(runtime_config, Mapping):
            runtime_config = {}
        sync_deveco_ui_verification_config(
            request.working_dir,
            runtime_config,
        )
        command = [self._require_executable("deveco"), "serve"]
        if bool(request.options.get("pure")):
            command.append("--pure")
        command.extend(
            [
                "--port",
                str(request.port),
                "--hostname",
                "127.0.0.1",
            ]
        )
        for origin in request.options.get("cors") or ():
            command.extend(["--cors", str(origin)])
        env = dict(request.options.get("env") or os.environ)
        return AgentInvocation(
            tuple(command),
            request.working_dir,
            env,
            "",
        )


class JiuwenSwarmAdapter(AgentAdapter):
    name = "jiuwenswarm"
    display_name = "JiuwenSwarm"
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

    def executable_name(self) -> str:
        return "conda"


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
