"""Coding-agent protocol adapters without workflow-specific knowledge."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Optional

from services.skill_manager import LoadedSkill
from tools.agent_session_store import (
    list_agent_child_sessions,
    list_agent_sessions,
    load_agent_session_conversation,
)
from tools.files import atomic_write_json_object, atomic_write_text, read_jsonc_object
from tools.opencode import opencode_environment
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
    allowed_external_directories: tuple[Path, ...] = ()


@dataclass(frozen=True)
class AgentInvocation:
    command: tuple[str, ...]
    cwd: Path
    env: Mapping[str, str]
    stdin: str


@dataclass(frozen=True)
class AgentOutput:
    """One adapter-normalized stdout record.

    `raw_protocol` is retained for diagnostics, while `user_line` is safe to
    show in the normal task log without exposing complete tool inputs/outputs.
    """

    user_line: Optional[str] = None
    event: Optional[dict[str, Any]] = None
    raw_protocol: Optional[str] = None


@dataclass(frozen=True)
class AgentServerRequest:
    working_dir: Path
    port: int
    options: Mapping[str, Any]


DEVECO_UI_PROVIDER_ID = "suite-ui-vision"
DEVECO_UI_API_KEY_ENV = "HARMONY_SUITE_UI_API_KEY"
HOMETRANS_MODEL_ENV_FIELDS = {
    "name": "HOMETRANS_MODEL_NAME",
    "base_url": "HOMETRANS_MODEL_BASE_URL",
    "api_key": "HOMETRANS_MODEL_API_KEY",
}
AUTOTEST_MODEL_API_KEY_ENVS = {
    "execute_model": "AUTOTEST_EXECUTE_MODEL_API_KEY",
    "decision_model": "AUTOTEST_DECISION_MODEL_API_KEY",
    "unified_model": "AUTOTEST_UNIFIED_MODEL_API_KEY",
    "verify_model": "AUTOTEST_VERIFY_MODEL_API_KEY",
    "dom_model": "AUTOTEST_DOM_MODEL_API_KEY",
    "xmind_convert_model": "AUTOTEST_XMIND_CONVERT_MODEL_API_KEY",
}
UI_MODEL_ENV_FIELDS = {
    "name": "HARMONY_SUITE_UI_MODEL_NAME",
    "base_url": "HARMONY_SUITE_UI_MODEL_BASE_URL",
    "api_key": "HARMONY_SUITE_UI_MODEL_API_KEY",
}
DEVECO_COMPANION_COLOR_HEX = {
    "red": "#EF4444",
    "green": "#22C55E",
    "blue": "#3B82F6",
    "cyan": "#06B6D4",
}
SENSITIVE_FIELD_NAMES = frozenset(
    {
        "api_key",
        "apikey",
        "access_token",
        "token",
        "secret",
        "password",
        "authorization",
    }
)
SENSITIVE_ASSIGNMENT_RE = re.compile(
    r"(?i)((?:api[_-]?key|access[_-]?token|secret|password|"
    r"authorization|[A-Z0-9_]+_API_KEY)\s*[=:]\s*[\"']?)"
    r"([^\"'\s,}\\]+)"
)
SENSITIVE_TOKEN_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b")


def _prepend_android_platform_tools(environment: dict[str, str]) -> None:
    """Expose adb to agent subprocesses when the desktop shell omits it."""
    candidates: list[Path] = []
    for variable in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        configured = str(environment.get(variable) or "").strip()
        if configured:
            candidates.append(Path(configured).expanduser() / "platform-tools")
    candidates.append(
        Path.home() / "Library" / "Android" / "sdk" / "platform-tools"
    )

    current_entries = [
        entry
        for entry in environment.get("PATH", "").split(os.pathsep)
        if entry
    ]
    for candidate in candidates:
        resolved = candidate.resolve()
        if not (resolved / "adb").is_file():
            continue
        value = str(resolved)
        if value not in current_entries:
            current_entries.insert(0, value)
        environment["PATH"] = os.pathsep.join(current_entries)
        return

# Scenario ids whose nodes run the Cangjie (仓颉) migration chain. Only these
# trigger Cangjie env injection in build_agent_environment(); all other
# scenarios keep their subprocess env untouched (zero impact on KMP/ArkTS).
CANGJIE_SCENARIO_IDS: frozenset[str] = frozenset({"full-migration-android-to-cangjie"})

# Cangjie skills that actually consume the codegraph MCP server (either via
# the mcp__codegraph__codegraph_explore tool or the codegraph CLI). Only nodes
# whose skill is in this set should let opencode load the global codegraph MCP
# server; all other Cangjie nodes (ui-migrate/build/review-loop) inject a
# project-level override disabling it, so parallel node starts don't all open
# the same SQLite db and deadlock ("database is locked", see issue #13).
# TODO(evolve): replace this hardcoded allowlist with frontmatter inference —
# parse each SKILL.md's `allowed-tools` (mcp__codegraph__*) / body `codegraph`
# references in skill_manager and expose as LoadedSkill.allowed_tools, then
# judge per-skill instead of by name here. hmos-cj-convert-pipeline currently
# lacks the allowed-tools frontmatter entry (it references codegraph only in
# body prose), so a pure frontmatter rule would mis-judge it — until that
# skill's frontmatter is amended, the allowlist below is authoritative.
CANGJIE_CODEGRAPH_SKILLS: frozenset[str] = frozenset({
    "hmos-cj-spec-generate",
    "hmos-cj-convert-pipeline",
})


def _inject_autotest_model_api_keys(
    environment: dict[str, str],
    autotest_config: Optional[Mapping[str, Any]],
) -> None:
    """Expose resolved AutoTest model keys to commands launched by an Agent."""
    for env_name in AUTOTEST_MODEL_API_KEY_ENVS.values():
        environment.pop(env_name, None)

    if not isinstance(autotest_config, Mapping):
        return

    for section_name, default_env in AUTOTEST_MODEL_API_KEY_ENVS.items():
        section = autotest_config.get(section_name)
        entries = section if isinstance(section, list) else [section]
        for entry in entries:
            if not isinstance(entry, Mapping):
                continue
            env_name = str(entry.get("api_key_env") or default_env).strip()
            api_key = str(entry.get("api_key") or "").strip()
            if env_name and api_key:
                environment[env_name] = api_key


def build_agent_environment(
    adapter_name: str,
    runtime_config: Mapping[str, Any],
    *,
    autotest_config: Optional[Mapping[str, Any]] = None,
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
    _prepend_android_platform_tools(env)
    # Suite-launched agents use two explicit model sources: platform AutoTest
    # for E2E and runtime.ui_visual_alignment for screenshot interpretation.
    # Clear inherited model variables first so the two profiles cannot mix
    # with shell-level HomeTrans overrides or with each other.
    model_env_names = (
        *HOMETRANS_MODEL_ENV_FIELDS.values(),
        *UI_MODEL_ENV_FIELDS.values(),
        DEVECO_UI_API_KEY_ENV,
    )
    if isinstance(autotest_config, Mapping):
        model_env_names += tuple(AUTOTEST_MODEL_API_KEY_ENVS.values())
    for env_name in model_env_names:
        env.pop(env_name, None)
    if isinstance(autotest_config, Mapping):
        _inject_autotest_model_api_keys(env, autotest_config)
    e2e_model = (
        (autotest_config or {}).get("unified_model")
        if isinstance(autotest_config, Mapping)
        else {}
    ) or {}
    complete_e2e_model = isinstance(e2e_model, Mapping) and all(
        str(e2e_model.get(field) or "").strip()
        for field in HOMETRANS_MODEL_ENV_FIELDS
    )
    if complete_e2e_model:
        for field, env_name in HOMETRANS_MODEL_ENV_FIELDS.items():
            value = str(e2e_model.get(field) or "").strip()
            env[env_name] = value

    visual_model = (
        (runtime_config.get("ui_visual_alignment") or {}).get(
            "multimodal_model"
        )
        or {}
    )
    complete_visual_model = (
        isinstance(visual_model, Mapping)
        and bool(visual_model.get("enabled", True))
        and all(
            str(visual_model.get(field) or "").strip()
            for field in UI_MODEL_ENV_FIELDS
        )
    )
    if complete_visual_model:
        for field, env_name in UI_MODEL_ENV_FIELDS.items():
            env[env_name] = str(visual_model.get(field) or "").strip()
    if adapter_name == "deveco-coder" and complete_visual_model:
        api_key = str(visual_model.get("api_key") or "").strip()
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
    """Merge the Suite-owned visual alignment model into DevEco config."""
    root = Path(project_root).expanduser()
    config_path = root / ".deveco" / "deveco.jsonc"
    model = (
        (runtime_config.get("ui_visual_alignment") or {}).get(
            "multimodal_model"
        )
        or {}
    )
    if not isinstance(model, Mapping):
        model = {}
    model_name = str(model.get("name") or "").strip()
    base_url = str(model.get("base_url") or "").strip()
    api_key = str(model.get("api_key") or "").strip()
    complete = bool(model.get("enabled", True)) and bool(
        model_name and base_url and api_key
    )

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

    def parse_output(self, line: str) -> AgentOutput:
        """Separate agent protocol records from concise user-facing output."""
        try:
            value = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            return AgentOutput(user_line=line)
        if not isinstance(value, dict):
            return AgentOutput(user_line=line)

        event = self.parse_event(line)
        if event is not None:
            return AgentOutput(event=event, raw_protocol=line)

        event_type = str(value.get("type") or "").strip().lower()
        if event_type in {"permission.asked", "permission.updated"}:
            properties = value.get("properties")
            if not isinstance(properties, Mapping):
                properties = {}
            permission = str(
                properties.get("permission")
                or properties.get("type")
                or "external access"
            ).strip()
            raw_patterns = properties.get("patterns") or properties.get("pattern")
            if isinstance(raw_patterns, str):
                patterns = [raw_patterns]
            elif isinstance(raw_patterns, list):
                patterns = [
                    str(pattern)
                    for pattern in raw_patterns
                    if str(pattern).strip()
                ]
            else:
                patterns = []
            target = ", ".join(patterns) or "an undeclared resource"
            message = (
                f"Agent permission required: {permission} for {target}. "
                "The request was stopped instead of waiting indefinitely."
            )
            return AgentOutput(
                user_line=f"[PERMISSION REQUIRED] {permission}: {target}",
                event={
                    "type": "permission_required",
                    "phase": "permission",
                    "message": message,
                    "permission": permission,
                    "patterns": patterns,
                    "request_id": properties.get("id"),
                },
                raw_protocol=line,
            )
        part = value.get("part")
        if not isinstance(part, Mapping):
            part = {}

        if event_type == "text":
            text = str(part.get("text") or value.get("text") or "").strip()
            if not text:
                return AgentOutput(raw_protocol=line)
            try:
                nested = json.loads(text)
            except (json.JSONDecodeError, TypeError):
                nested = None
            if isinstance(nested, dict) and (
                nested.get("type") == "progress"
                or {"phase", "message"}.issubset(nested)
            ):
                return AgentOutput(event=nested, raw_protocol=line)
            return AgentOutput(user_line=text, raw_protocol=line)

        if event_type == "tool_use":
            tool = str(part.get("tool") or value.get("tool") or "tool").strip()
            state = part.get("state")
            if not isinstance(state, Mapping):
                state = {}
            status = str(state.get("status") or "running").strip().lower()
            title = str(
                state.get("title")
                or state.get("description")
                or part.get("title")
                or ""
            ).strip()
            marker = {
                "completed": "✓",
                "success": "✓",
                "failed": "✗",
                "error": "✗",
                "running": "→",
                "pending": "→",
            }.get(status, "•")
            summary = f"{marker} {tool}"
            if title:
                summary += f" · {title}"
            event = None
            if tool == "task":
                state_input = state.get("input")
                if not isinstance(state_input, Mapping):
                    state_input = {}
                metadata = state.get("metadata")
                if not isinstance(metadata, Mapping):
                    metadata = {}
                timing = state.get("time")
                if not isinstance(timing, Mapping):
                    timing = {}
                agent_name = str(
                    state_input.get("subagent_type")
                    or state_input.get("agent")
                    or "subagent"
                ).strip()
                session_id = str(
                    metadata.get("sessionId")
                    or metadata.get("sessionID")
                    or ""
                ).strip()
                raw_result = str(state.get("output") or "").strip()
                task_result = re.search(
                    r"<task_result>\s*(.*?)\s*</task_result>",
                    raw_result,
                    flags=re.DOTALL,
                )
                result_text = (
                    task_result.group(1).strip()
                    if task_result is not None
                    else raw_result
                )
                result_text = self.redact_sensitive_text(result_text)
                start_ms = timing.get("start")
                end_ms = timing.get("end")
                duration_seconds = None
                if isinstance(start_ms, (int, float)) and isinstance(
                    end_ms,
                    (int, float),
                ):
                    duration_seconds = round(
                        max(float(end_ms) - float(start_ms), 0.0) / 1000,
                        3,
                    )
                event = {
                    "type": f"subagent_{status or 'updated'}",
                    "phase": "subagent",
                    "message": title or agent_name,
                    "agent_name": agent_name,
                    "status": status or "updated",
                    "session_id": session_id or None,
                    "duration_seconds": duration_seconds,
                    "summary": result_text or None,
                }
            return AgentOutput(
                user_line=summary,
                event=event,
                raw_protocol=line,
            )

        if event_type in {"error", "failed"}:
            error = value.get("error")
            if isinstance(error, Mapping):
                message = error.get("message") or error.get("name")
            else:
                message = error
            message = str(message or value.get("message") or "Agent error").strip()
            return AgentOutput(
                user_line=f"[ERROR] {message}",
                raw_protocol=line,
            )

        if event_type == "step_start":
            return AgentOutput(
                user_line="[THINKING] Agent reasoning...",
                raw_protocol=line,
            )

        if event_type == "step_finish":
            part = value.get("part") or {}
            if not isinstance(part, Mapping):
                part = {}
            tokens = part.get("tokens") or {}
            if not isinstance(tokens, Mapping):
                tokens = {}
            input_t = tokens.get("input", 0)
            output_t = tokens.get("output", 0)
            reasoning_t = tokens.get("reasoning", 0)
            return AgentOutput(
                user_line=(
                    f"[THINKING] Done (input: {input_t}, output: {output_t}, "
                    f"reasoning: {reasoning_t} tokens)"
                ),
                raw_protocol=line,
            )

        # Other unknown protocol records are useful for diagnosis but too
        # noisy for the normal user log.
        return AgentOutput(raw_protocol=line)

    @classmethod
    def redact_sensitive_text(cls, text: str) -> str:
        def redact_value(value: Any) -> Any:
            if isinstance(value, Mapping):
                return {
                    str(key): (
                        "[REDACTED]"
                        if str(key).strip().lower() in SENSITIVE_FIELD_NAMES
                        else redact_value(item)
                    )
                    for key, item in value.items()
                }
            if isinstance(value, list):
                return [redact_value(item) for item in value]
            if isinstance(value, str):
                redacted = SENSITIVE_ASSIGNMENT_RE.sub(
                    r"\1[REDACTED]",
                    value,
                )
                return SENSITIVE_TOKEN_RE.sub("[REDACTED]", redacted)
            return value

        try:
            payload = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            payload = None
        if payload is not None:
            return json.dumps(
                redact_value(payload),
                ensure_ascii=False,
                separators=(",", ":"),
            )
        redacted = SENSITIVE_ASSIGNMENT_RE.sub(r"\1[REDACTED]", text)
        return SENSITIVE_TOKEN_RE.sub("[REDACTED]", redacted)

    def parse_session_id(self, line: str) -> Optional[str]:
        """Extract a resumable session id from adapter-specific output."""
        return None

    def session_database_path(self) -> Optional[Path]:
        """Return this adapter's local session database, when supported."""
        return None

    def load_subagent_conversation(
        self,
        session_id: str,
    ) -> Optional[dict[str, Any]]:
        database_path = self.session_database_path()
        if database_path is None:
            return None
        return load_agent_session_conversation(
            database_path,
            session_id,
            redact_text=self.redact_sensitive_text,
        )

    def list_subagent_sessions(
        self,
        parent_session_id: str,
    ) -> list[dict[str, Any]]:
        database_path = self.session_database_path()
        if database_path is None:
            return []
        return list_agent_child_sessions(
            database_path,
            parent_session_id,
        )

    def list_sessions(self, limit: int = 100) -> list[dict[str, Any]]:
        database_path = self.session_database_path()
        if database_path is None:
            return []
        return list_agent_sessions(database_path, limit=limit)

    def extract_diagnostics(
        self,
        session_id: str,
        *,
        started_at: Optional[str] = None,
        finished_at: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Return adapter-specific diagnostic entries (WARN/ERROR) for a session.

        Each entry: {"level": "WARN"|"ERROR", "message": str, "timestamp": str|None}.
        Base implementation returns empty list; adapters with internal
        logs (e.g. OpenCode) override to surface snapshot failures, retries, etc.
        """
        return []

    def _require_executable(self, name: str) -> str:
        executable = self._which(name)
        if not executable:
            raise AgentUnavailableError(f"Agent executable not found: {name}")
        return executable

    def _prompt_with_skill(self, request: AgentRequest) -> str:
        if request.skill is None:
            return request.prompt
        details = [
            f"{request.prompt}\n\n"
            f"Loaded Skill: {request.skill.name}\n"
            f"Loaded Skill Directory: {request.skill.path.resolve()}\n"
        ]
        if request.skill.companion_agents:
            details.append(
                "Companion Agents Available: "
                + ", ".join(agent.name for agent in request.skill.companion_agents)
                + "\n"
            )
            if request.skill.companion_agent_root is not None:
                details.append(
                    "Companion Agent Source Directory: "
                    f"{request.skill.companion_agent_root.resolve()}\n"
                    "When the Skill refers to agents/scripts in its repository, "
                    "use the scripts directory under this source directory.\n"
                )
        details.append(request.skill.instructions)
        return "".join(details)

    @staticmethod
    def _inject_ui_verification_agent(
        environment: dict[str, str],
        *,
        config_env_name: str = "OPENCODE_CONFIG_CONTENT",
    ) -> bool:
        """Register the configured visual model as an OpenCode-style subagent."""
        model_name = environment.get("HARMONY_SUITE_UI_MODEL_NAME", "").strip()
        base_url = environment.get("HARMONY_SUITE_UI_MODEL_BASE_URL", "").strip()
        api_key = environment.get("HARMONY_SUITE_UI_MODEL_API_KEY", "").strip()
        configured = [bool(model_name), bool(base_url), bool(api_key)]
        if not any(configured):
            return False
        if not all(configured):
            raise AgentAdapterError(
                "multimodal model configuration is incomplete; name, "
                "base URL and API key are all required"
            )

        raw_config = environment.get(config_env_name, "").strip()
        if raw_config:
            try:
                config = json.loads(raw_config)
            except json.JSONDecodeError as exc:
                raise AgentAdapterError(
                    f"{config_env_name} must be a JSON object"
                ) from exc
            if not isinstance(config, dict):
                raise AgentAdapterError(
                    f"{config_env_name} must be a JSON object"
                )
        else:
            config = {}

        provider = config.get("provider")
        if not isinstance(provider, dict):
            provider = {}
        else:
            provider = dict(provider)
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
                        "temperature": 0.1,
                        "maxTokens": 4096,
                    },
                }
            },
        }
        config["provider"] = provider

        agents = config.get("agent")
        if not isinstance(agents, dict):
            agents = {}
        else:
            agents = dict(agents)
        agents["ui_verification"] = {
            "mode": "subagent",
            "model": f"{DEVECO_UI_PROVIDER_ID}/{model_name}",
            "hidden": True,
        }
        config["agent"] = agents
        environment[DEVECO_UI_API_KEY_ENV] = api_key
        environment[config_env_name] = json.dumps(
            config,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return True

    @staticmethod
    def _normalize_deveco_companion_agent(instructions: str) -> str:
        """Adapt legacy companion frontmatter to DevEco's current schema."""
        if not instructions.startswith("---\n"):
            return instructions
        end = instructions.find("\n---", 4)
        if end < 0:
            return instructions
        frontmatter = instructions[:end]

        def replace_color(match: re.Match[str]) -> str:
            raw = match.group(1).lower()
            color = DEVECO_COMPANION_COLOR_HEX.get(raw, match.group(1))
            return f'color: "{color}"'

        normalized = re.sub(
            r"(?m)^color:\s*(red|green|blue|cyan)\s*$",
            replace_color,
            frontmatter,
        )
        return normalized + instructions[end:]

    @staticmethod
    def _materialize_companion_agents(
        request: AgentRequest,
        config_directory: str,
        *,
        filename_suffix: str = ".md",
        instructions_transform: Optional[Callable[[str], str]] = None,
    ) -> None:
        skill = request.skill
        if skill is None or not skill.companion_agents:
            return
        working_root = request.working_dir.resolve()
        agents_dir = request.working_dir / config_directory / "agents"
        agents_dir.mkdir(parents=True, exist_ok=True)
        try:
            agents_dir.resolve().relative_to(working_root)
        except ValueError as exc:
            raise AgentAdapterError(
                f"companion agent directory escapes working directory: {agents_dir}"
            ) from exc
        for agent in skill.companion_agents:
            target = agents_dir / f"{agent.name}{filename_suffix}"
            expected = (
                instructions_transform(agent.instructions)
                if instructions_transform is not None
                else agent.instructions
            )
            legacy_expected = re.sub(
                r'(?m)^color: "(#[0-9a-fA-F]{6})"$',
                r"color: \1",
                expected,
            )
            if target.exists():
                try:
                    existing = target.read_text(encoding="utf-8")
                except (OSError, UnicodeError) as exc:
                    raise AgentAdapterError(
                        f"cannot read existing companion agent {target}: {exc}"
                    ) from exc
                if existing == expected:
                    continue
                if (
                    existing in {agent.instructions, legacy_expected}
                    and existing != expected
                ):
                    try:
                        atomic_write_text(target, expected)
                    except OSError as exc:
                        raise AgentAdapterError(
                            f"cannot upgrade companion agent {target}: {exc}"
                        ) from exc
                    continue
                if existing != expected:
                    raise AgentAdapterError(
                        f"companion agent conflict at {target}; preserve the "
                        "existing file or make it match the loaded Skill asset"
                    )
            try:
                atomic_write_text(target, expected)
            except OSError as exc:
                raise AgentAdapterError(
                    f"cannot materialize companion agent {target}: {exc}"
                ) from exc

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
        {
            "skill",
            "mcp",
            "structured_events",
            "session_continue",
            "companion_agents",
        }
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
        self._materialize_companion_agents(request, ".opencode")
        self._materialize_mcp_config(request)
        environment = opencode_environment(
            self._base_env(request), resolver=self._secrets
        )
        prompt = self._prompt_with_skill(request)
        if request.options.get("visual_verification", True):
            visual_agent_available = self._inject_ui_verification_agent(
                environment
            )
        else:
            visual_agent_available = False
        if visual_agent_available:
            prompt += (
                "\n\nPlatform Capability Requirement: a multimodal "
                "subagent (ui_verification) is available for screenshot "
                "and image analysis. Use the task tool with subagent_type "
                "\"ui_verification\" and pass detailed context in the prompt "
                "field. If the selected Skill specifies a different "
                "subagent name, follow the Skill's instruction instead. "
                "If any PNG/JPEG screenshot is used as evidence, you MUST "
                "invoke the designated subagent before writing visual "
                "findings, editing UI from those findings, or declaring "
                "the visual work complete. Do not substitute XML, "
                "source-code, or text-only model inference for screenshot "
                "interpretation. Record the visual subagent's findings in "
                "the task evidence.\n"
            )
        return AgentInvocation(
            tuple(command),
            request.working_dir,
            environment,
            prompt,
        )

    def executable_name(self) -> str:
        return "opencode"

    def session_database_path(self) -> Optional[Path]:
        environment = opencode_environment(resolver=self._secrets)
        data_home = Path(
            environment.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
        )
        database = environment.get("OPENCODE_DB") or "opencode.db"
        if database == ":memory:":
            return None
        return data_home / "opencode" / database

    def _log_path(self) -> Optional[Path]:
        data_home = Path(
            os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
        )
        return data_home / "opencode" / "log" / "opencode.log"

    def extract_diagnostics(
        self,
        session_id: str,
        *,
        started_at: Optional[str] = None,
        finished_at: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Extract WARN/ERROR log lines for this session from opencode.log.

        OpenCode logs use ``run=<hex>`` to group lines per session.
        The session→run mapping is on the ``message=created id=<session>``
        line; WARN/ERROR lines only carry ``run=<hex>`` (not the session id).
        We scan twice: first find the run id, then filter WARN/ERROR by run.
        """
        import re as _re

        log_path = self._log_path()
        if log_path is None or not log_path.is_file():
            return []
        from datetime import datetime, timezone

        def _normalize_bound(value: Optional[datetime]) -> Optional[datetime]:
            """Normalize a bound to aware UTC.

            Naive bounds are interpreted as UTC (deterministic; production
            trace-meta.json timestamps always carry an explicit offset).
            Mixing aware/naive datetimes in comparisons raises TypeError,
            so both sides must be aware before comparing.
            """
            if value is None:
                return None
            if value.tzinfo is None:
                value = value.replace(tzinfo=timezone.utc)
            return value.astimezone(timezone.utc)

        bound_start: Optional[datetime] = None
        bound_end: Optional[datetime] = None
        if started_at:
            try:
                bound_start = _normalize_bound(
                    datetime.fromisoformat(started_at)
                )
            except (ValueError, TypeError):
                pass
        if finished_at:
            try:
                bound_end = _normalize_bound(
                    datetime.fromisoformat(finished_at)
                )
            except (ValueError, TypeError):
                pass

        try:
            text = log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return []

        # Pass 1: find ALL run ids for this session.
        # OpenCode creates a new run id for each session continuation
        # (e.g. remediation rounds), so we must collect all of them.
        # Use word-boundary matching to avoid prefix collisions between
        # session IDs that share a common prefix (e.g. ses_abc vs ses_abcdef).
        run_re = _re.compile(r"run=([a-f0-9]+)")
        session_re = _re.compile(r"\bid=" + _re.escape(session_id) + r"\b")
        run_ids: set[str] = set()
        for line in text.splitlines():
            if session_re.search(line) and "run=" in line:
                m = run_re.search(line)
                if m:
                    run_ids.add(m.group(1))
        if not run_ids:
            return []

        # Pass 2: collect WARN/ERROR lines matching any run id.
        # Return the raw line as-is — no field parsing, the frontend
        # shows the full context.
        results: list[dict[str, Any]] = []
        for line in text.splitlines():
            if not any(f"run={rid}" in line for rid in run_ids):
                continue
            if "level=WARN" not in line and "level=ERROR" not in line:
                continue
            level = "ERROR" if "level=ERROR" in line else "WARN"
            # Extract timestamp for round assignment
            ts_str: Optional[str] = None
            if "timestamp=" in line:
                raw_ts = line.split("timestamp=", 1)[1].split(" ", 1)[0]
                try:
                    dt = datetime.fromisoformat(
                        raw_ts.replace("Z", "+00:00")
                    ).astimezone(timezone.utc)
                    ts_str = dt.isoformat()
                    if bound_start and dt < bound_start:
                        continue
                    if bound_end and dt > bound_end:
                        continue
                except (ValueError, TypeError):
                    pass
            results.append(
                {"level": level.lower(), "message": line, "timestamp": ts_str}
            )
        return results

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
        env = opencode_environment(
            request.options.get("env") or os.environ, resolver=self._secrets
        )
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


class CopilotAdapter(AgentAdapter):
    name = "copilot"
    display_name = "GitHub Copilot CLI"
    capabilities = frozenset(
        {
            "skill",
            "mcp",
            "structured_events",
            "session_continue",
            "companion_agents",
        }
    )

    def prepare(self, request: AgentRequest) -> AgentInvocation:
        executable = self._require_executable("copilot")
        environment = self._base_env(request)
        if environment.get("COPILOT_ALLOW_ALL", "").strip().lower() == "true":
            raise AgentAdapterError(
                "COPILOT_ALLOW_ALL=true bypasses the configured Copilot "
                "permission policy; remove it or configure permissions on the agent node"
            )
        command = [
            executable,
            "--output-format",
            "json",
            "--no-ask-user",
            "--no-auto-update",
        ]
        model = request.options.get("model")
        if model:
            command.extend(["--model", str(model)])
        if request.session_id:
            command.append(f"--resume={request.session_id}")

        raw_permissions = request.options.get("permissions")
        permissions = {} if raw_permissions is None else raw_permissions
        if not isinstance(permissions, Mapping):
            raise AgentAdapterError("Copilot permissions must be an object")
        supported_permission_options = {
            "allow_all_tools",
            "allow_all_paths",
            "allow_all_urls",
            "assisted_approval",
            "allow_tools",
            "deny_tools",
            "allow_urls",
            "deny_urls",
        }
        unknown_permissions = set(permissions) - supported_permission_options
        if unknown_permissions:
            raise AgentAdapterError(
                "Unsupported Copilot permission options: "
                + ", ".join(sorted(map(str, unknown_permissions)))
            )

        mcp_config, secret_env_vars = self._mcp_configuration(
            request.mcp_configs,
            environment,
        )
        allow_all_tools = self._permission_flag(permissions, "allow_all_tools")
        for key, flag in (
            ("allow_all_tools", "--allow-all-tools"),
            ("allow_all_paths", "--allow-all-paths"),
            ("allow_all_urls", "--allow-all-urls"),
            ("assisted_approval", "--assisted-approval"),
        ):
            if self._permission_flag(permissions, key):
                command.append(flag)

        allow_tools = self._permission_values(
            permissions,
            "allow_tools",
            default=(
                ()
                if allow_all_tools
                else (
                    "read",
                    "write",
                    "shell",
                    *(mcp_config or {}).get("mcpServers", {}).keys(),
                )
            ),
        )
        for key, flag, values in (
            ("allow_tools", "--allow-tool", allow_tools),
            (
                "deny_tools",
                "--deny-tool",
                self._permission_values(permissions, "deny_tools"),
            ),
            (
                "allow_urls",
                "--allow-url",
                self._permission_values(permissions, "allow_urls"),
            ),
            (
                "deny_urls",
                "--deny-url",
                self._permission_values(permissions, "deny_urls"),
            ),
        ):
            if values:
                command.extend([flag, ",".join(values)])

        self._materialize_companion_agents(
            request,
            ".github",
            filename_suffix=".agent.md",
        )
        allowed_directories = {
            path.expanduser().resolve(strict=False)
            for path in request.allowed_external_directories
        }
        if request.skill and request.skill.companion_agents:
            allowed_directories.add(request.working_dir.resolve())
        for directory in sorted(allowed_directories, key=str):
            command.extend(["--add-dir", str(directory)])

        if mcp_config:
            command.extend(
                [
                    "--additional-mcp-config",
                    json.dumps(mcp_config, separators=(",", ":")),
                ]
            )
        if secret_env_vars:
            command.extend(["--secret-env-vars", ",".join(secret_env_vars)])

        return AgentInvocation(
            tuple(command),
            request.working_dir,
            environment,
            self._prompt_with_skill(request),
        )

    def executable_name(self) -> str:
        return "copilot"

    @staticmethod
    def _permission_flag(
        permissions: Mapping[str, Any],
        name: str,
    ) -> bool:
        value = permissions.get(name, False)
        if not isinstance(value, bool):
            raise AgentAdapterError(f"Copilot permission {name} must be a boolean")
        return value

    @staticmethod
    def _permission_values(
        permissions: Mapping[str, Any],
        name: str,
        *,
        default: tuple[str, ...] = (),
    ) -> tuple[str, ...]:
        value = permissions.get(name, default)
        if not isinstance(value, (list, tuple)) or any(
            not isinstance(item, str) or not item.strip() or "\n" in item
            for item in value
        ):
            raise AgentAdapterError(
                f"Copilot permission {name} must be a list of non-empty strings"
            )
        return tuple(item.strip() for item in value)

    @staticmethod
    def _mcp_configuration(
        mcp_configs: Iterable[Mapping[str, Any]],
        environment: dict[str, str],
    ) -> tuple[dict[str, Any] | None, tuple[str, ...]]:
        servers: dict[str, dict[str, Any]] = {}
        secret_env_vars: list[str] = []
        for index, raw in enumerate(mcp_configs):
            if raw.get("enabled", True) is False:
                continue
            name = str(raw.get("name") or raw.get("key") or f"mcp-{index}")
            command = raw.get("command")
            args = raw.get("args")
            if args is None:
                args = []
            if not isinstance(args, (list, tuple)):
                raise AgentAdapterError(f"Copilot MCP server {name} args must be a list")
            if isinstance(command, list):
                command_parts = [str(part) for part in command]
                if not command_parts:
                    raise AgentAdapterError(f"Copilot MCP server {name} has no command")
                executable, command_args = command_parts[0], command_parts[1:]
                command_args.extend(str(part) for part in args)
            elif isinstance(command, str) and command.strip():
                executable = command.strip()
                command_args = [str(part) for part in args]
            else:
                raise AgentAdapterError(f"Copilot MCP server {name} has no command")
            if name in servers:
                raise AgentAdapterError(f"Duplicate Copilot MCP server: {name}")

            server: dict[str, Any] = {
                "type": "local",
                "command": executable,
                "args": command_args,
                "tools": ["*"],
            }
            raw_env = raw.get("env")
            if raw_env is None:
                raw_env = {}
            if not isinstance(raw_env, Mapping):
                raise AgentAdapterError(f"Copilot MCP server {name} env must be an object")
            if raw_env:
                server_env: dict[str, str] = {}
                for env_key, raw_value in raw_env.items():
                    if not isinstance(raw_value, str):
                        raise AgentAdapterError(
                            f"Copilot MCP server {name} env values must be strings"
                        )
                    reference = re.fullmatch(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", raw_value)
                    if reference:
                        server_env[str(env_key)] = raw_value
                        continue
                    variable = (
                        f"HARMONY_SUITE_COPILOT_MCP_{index}_"
                        f"{re.sub(r'[^A-Za-z0-9_]', '_', str(env_key)).upper()}"
                    )
                    environment[variable] = raw_value
                    server_env[str(env_key)] = f"${{{variable}}}"
                    secret_env_vars.append(variable)
                server["env"] = server_env
            servers[name] = server
        if not servers:
            return None, ()
        return {"mcpServers": servers}, tuple(secret_env_vars)

    def parse_session_id(self, line: str) -> str | None:
        try:
            value = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            return None
        if not isinstance(value, Mapping):
            return None
        data = value.get("data")
        if not isinstance(data, Mapping):
            data = {}
        session_id = value.get("sessionId") or data.get("sessionId")
        if not isinstance(session_id, str):
            return None
        session_id = session_id.strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", session_id):
            return None
        return session_id

    def parse_output(self, line: str) -> AgentOutput:
        try:
            value = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            return AgentOutput(user_line=line)
        if not isinstance(value, Mapping):
            return AgentOutput(user_line=line)

        event_type = str(value.get("type") or "").strip().lower()
        data = value.get("data")
        if not isinstance(data, Mapping):
            data = {}

        if event_type == "assistant.message":
            content = data.get("content") or data.get("message") or data.get("text")
            if isinstance(content, list):
                content = "\n".join(
                    str(item.get("text") or "")
                    for item in content
                    if isinstance(item, Mapping)
                )
            text = self.redact_sensitive_text(str(content or "").strip())
            return AgentOutput(user_line=text or None, raw_protocol=line)

        if event_type in {"tool.execution_start", "tool.execution_complete"}:
            tool = str(data.get("toolName") or data.get("tool") or "tool").strip()
            started = event_type == "tool.execution_start"
            status = "running" if started else (
                "completed"
                if data.get("success", not data.get("error"))
                else "failed"
            )
            marker = "→" if started else ("✓" if status == "completed" else "✗")
            error = data.get("error")
            message = f"{marker} {tool}"
            if error and status == "failed":
                message = f"{message}: {self.redact_sensitive_text(str(error))}"
            event = {
                "type": "copilot_tool",
                "phase": "tool",
                "message": f"{tool} {status}",
                "tool": tool,
                "status": status,
            }
            return AgentOutput(user_line=message, event=event, raw_protocol=line)

        if event_type in {"error", "session.error"}:
            message = data.get("message") or value.get("message") or "Copilot CLI error"
            return AgentOutput(
                user_line=f"[ERROR] {self.redact_sensitive_text(str(message))}",
                raw_protocol=line,
            )

        return AgentOutput(raw_protocol=line)


class DshAdapter(AgentAdapter):
    name = "dsh"
    display_name = "DeepSeek Harness"
    capabilities = frozenset({"skill", "structured_events", "session_continue"})

    def executable_name(self) -> str:
        return "dsh"

    def prepare(self, request: AgentRequest) -> AgentInvocation:
        executable = self._require_executable("dsh")
        if any(config.get("enabled", True) is not False for config in request.mcp_configs):
            raise AgentCapabilityError("DSH adapter does not support workflow MCP servers")
        if request.skill and request.skill.companion_agents:
            raise AgentCapabilityError("DSH adapter does not support Skill companion agents")
        if request.options.get("model"):
            raise AgentAdapterError(
                "DSH headless has no model flag; configure its headless profile instead"
            )
        mode = request.options.get("permission_mode", "workspace-write")
        if mode not in ("workspace-write", "read-only"):
            raise AgentAdapterError(
                "DSH permission_mode must be workspace-write or read-only"
            )
        environment = self._base_env(request)
        environment["DSH_PERMISSION_MODE"] = mode
        command = [
            executable,
            "headless",
            "--json",
            "--permission-mode",
            mode,
            "--approval-policy",
            "never",
        ]
        if request.session_id:
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,159}", request.session_id):
                raise AgentAdapterError("Invalid DSH session id")
            command.extend(["--session-id", request.session_id])
        if mode == "workspace-write":
            skill_root = request.skill.path.resolve() if request.skill else None
            for directory in sorted(set(request.allowed_external_directories), key=str):
                resolved = directory.expanduser().resolve()
                if resolved == skill_root:
                    continue
                if not resolved.is_dir():
                    raise AgentAdapterError(
                        f"DSH external directory does not exist: {resolved}"
                    )
                command.extend(["--add-dir", str(resolved)])
        command.append("-")
        return AgentInvocation(
            tuple(command),
            request.working_dir,
            environment,
            self._prompt_with_skill(request),
        )

    def parse_session_id(self, line: str) -> Optional[str]:
        try:
            value = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            return None
        if not isinstance(value, Mapping) or value.get("type") != "session":
            return None
        session_id = value.get("sessionId")
        if isinstance(session_id, str) and re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_-]{0,159}", session_id
        ):
            return session_id
        return None

    def parse_output(self, line: str) -> AgentOutput:
        try:
            value = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            return AgentOutput(user_line=line)
        if not isinstance(value, Mapping):
            return AgentOutput(user_line=line)
        event_type = value.get("type")
        if event_type == "final":
            text = value.get("text")
            return AgentOutput(
                user_line=(
                    self.redact_sensitive_text(text)
                    if isinstance(text, str) and text
                    else None
                ),
                raw_protocol=line,
            )
        if event_type == "tool_call":
            tool = str(value.get("tool") or "tool")
            return AgentOutput(
                user_line=f"→ {tool}",
                event={
                    "type": "dsh_tool",
                    "phase": "tool",
                    "message": f"{tool} running",
                    "tool": tool,
                    "status": "running",
                },
                raw_protocol=line,
            )
        if event_type == "tool_result":
            failed = value.get("status") == "error"
            return AgentOutput(
                user_line="✗ tool failed" if failed else "✓ tool completed",
                event={
                    "type": "dsh_tool",
                    "phase": "tool",
                    "message": "tool failed" if failed else "tool completed",
                    "status": "failed" if failed else "completed",
                },
                raw_protocol=line,
            )
        if event_type == "error":
            message = self.redact_sensitive_text(
                str(value.get("message") or "DSH error")
            )
            return AgentOutput(user_line=f"[ERROR] {message}", raw_protocol=line)
        return AgentOutput(raw_protocol=line)


class DevEcoCoderAdapter(AgentAdapter):
    name = "deveco-coder"
    display_name = "DevEco Code"
    capabilities = frozenset(
        {"skill", "structured_events", "companion_agents"}
    )

    def session_database_path(self) -> Optional[Path]:
        data_home = Path(
            os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
        )
        return data_home / "deveco" / "deveco.db"

    def prepare(self, request: AgentRequest) -> AgentInvocation:
        executable = self._require_executable("deveco")
        self._materialize_companion_agents(
            request,
            ".deveco",
            instructions_transform=self._normalize_deveco_companion_agent,
        )
        environment = self._base_env(request)
        if (
            "DEVECO_CONFIG_CONTENT" not in environment
            and "OPENCODE_CONFIG_CONTENT" in environment
        ):
            environment["DEVECO_CONFIG_CONTENT"] = environment[
                "OPENCODE_CONFIG_CONTENT"
            ]
        if request.options.get("visual_verification", True):
            visual_agent_available = self._inject_ui_verification_agent(
                environment,
                config_env_name="DEVECO_CONFIG_CONTENT",
            )
        else:
            visual_agent_available = False
        self._inject_external_directory_permissions(
            environment,
            request.allowed_external_directories,
            config_env_name="DEVECO_CONFIG_CONTENT",
        )
        prompt = self._prompt_with_skill(request)
        if visual_agent_available:
            prompt += (
                "\n\nPlatform Capability Requirement: a multimodal "
                "subagent (ui_verification) is available for screenshot "
                "and image analysis. Use the task tool with subagent_type "
                "\"ui_verification\" and pass detailed context in the prompt "
                "field. If the selected Skill specifies a different "
                "subagent name, follow the Skill's instruction instead. "
                "If any PNG/JPEG screenshot is used as evidence, you MUST "
                "invoke the designated subagent before writing visual "
                "findings, editing UI from those findings, or declaring "
                "the visual work complete. Do not substitute XML, "
                "source-code, or text-only model inference for screenshot "
                "interpretation. Record the visual subagent's findings in "
                "the task evidence.\n"
            )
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
            environment,
            prompt,
        )

    @staticmethod
    def _trusted_runtime_directories(
        environment: Mapping[str, str],
    ) -> tuple[Path, ...]:
        """Return local agent/runtime roots needed by bundled tooling."""
        home = Path.home()
        candidates = [
            home / ".local" / "share" / "deveco" / "skills",
            home / ".local" / "share" / "deveco" / "tool-output",
            home / ".config" / "deveco" / "skills",
            home / ".deveco" / "skills",
            home / ".hometrans",
            Path(tempfile.gettempdir()) / "deveco",
        ]
        for variable in (
            "DEVECO_HOME",
            "DEVECO_SDK_HOME",
            "HOMETRANS_TOOL_PATH",
            "ANDROID_HOME",
            "ANDROID_SDK_ROOT",
        ):
            raw = str(environment.get(variable) or "").strip()
            if raw:
                candidates.append(Path(raw).expanduser())
        return tuple(
            sorted(
                {
                    candidate.resolve(strict=False)
                    for candidate in candidates
                    if candidate.is_absolute()
                },
                key=str,
            )
        )

    @staticmethod
    def _inject_external_directory_permissions(
        environment: dict[str, str],
        allowed_directories: Iterable[Path],
        *,
        config_env_name: str = "OPENCODE_CONFIG_CONTENT",
    ) -> None:
        """Provide a least-privilege, non-interactive DevEco permission overlay.

        DevEco's child agents do not reliably inherit the CLI's
        ``--dangerously-skip-permissions`` behavior for external directories.
        The config overlay therefore allows only workflow-declared roots and
        denies unexpected external access instead of leaving a batch task
        waiting for an invisible approval prompt.
        """
        raw_config = environment.get(config_env_name, "").strip()
        if raw_config:
            try:
                config = json.loads(raw_config)
            except json.JSONDecodeError as exc:
                raise AgentAdapterError(
                    f"{config_env_name} must be a JSON object"
                ) from exc
            if not isinstance(config, dict):
                raise AgentAdapterError(
                    f"{config_env_name} must be a JSON object"
                )
        else:
            config = {}

        permission = config.get("permission")
        if permission == "allow":
            return
        if isinstance(permission, dict):
            permission_config = dict(permission)
        elif permission in {"ask", "deny"}:
            permission_config = {"*": permission}
        else:
            permission_config = {}

        external = permission_config.get("external_directory")
        if external == "allow":
            config["permission"] = permission_config
            environment[config_env_name] = json.dumps(
                config,
                ensure_ascii=False,
                separators=(",", ":"),
            )
            return
        if isinstance(external, dict):
            external_rules = dict(external)
        else:
            external_rules = {"*": "deny"}

        # Keep the broad fallback first. OpenCode/DevEco permission matching
        # uses the last matching rule, so exact task roots override it.
        fallback = external_rules.pop("*", "deny")
        ordered_rules: dict[str, str] = {"*": str(fallback)}
        ordered_rules.update(
            {
                str(pattern): str(action)
                for pattern, action in external_rules.items()
            }
        )
        directories = (
            *DevEcoCoderAdapter._trusted_runtime_directories(environment),
            *allowed_directories,
        )
        for directory in directories:
            root = Path(directory).expanduser().resolve()
            ordered_rules[f"{root}{os.sep}*"] = "allow"
        permission_config["external_directory"] = ordered_rules
        config["permission"] = permission_config
        environment[config_env_name] = json.dumps(
            config,
            ensure_ascii=False,
            separators=(",", ":"),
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
                CopilotAdapter(**kwargs),
                DshAdapter(**kwargs),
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
