from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path, PureWindowsPath
from typing import Any, Dict

import yaml

from utils.secret_resolver import SecretResolver


BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent.parent
RUNTIME_CONFIG_PATH = BACKEND_DIR / "config" / "runtime.yaml"
AUTOTEST_CONFIG_PATH = PROJECT_ROOT / "SubAgents" / "AutoTestAgent-master" / "AutoTest" / "config" / "config.local.yaml"
ENV_PATH = PROJECT_ROOT / ".env"

SECRET_RESOLVER = SecretResolver(ENV_PATH)

# Mapping from YAML secret field to (env_var_name, env_reference_field).
# Used both for reading (inject) and writing (extract to .env).
_RUNTIME_SECRET_SPECS = [
    # (path_components, literal_field, ref_field, default_env_var)
    (("ui_visual_alignment", "multimodal_model"), "api_key", "api_key_env", "UI_VISUAL_MODEL_API_KEY"),
    (("figma",), "token", "token_env", "FIGMA_ACCESS_TOKEN"),
    # Cangjie migration secrets (SEC-03: never store literal keys in runtime.yaml;
    # resolve from .env via *_env references). Used by agent_adapters when running
    # the full-migration-android-to-cangjie scenario.
    (("cangjie",), "context7_api_key", "context7_api_key_env", "CANGJIE_CONTEXT7_API_KEY"),
    (("cangjie",), "autotest_api_key", "autotest_api_key_env", "CANGJIE_AUTOTEST_API_KEY"),
    (("cangjie",), "glm_api_key", "glm_api_key_env", "CANGJIE_GLM_API_KEY"),
]
_AUTOTEST_SECRET_SPECS = [
    (("execute_model",), "api_key", "api_key_env", "AUTOTEST_EXECUTE_MODEL_API_KEY"),
    (("decision_model",), "api_key", "api_key_env", "AUTOTEST_DECISION_MODEL_API_KEY"),
    (("unified_model",), "api_key", "api_key_env", "AUTOTEST_UNIFIED_MODEL_API_KEY"),
]


def _dig(container: dict[str, Any] | None, components: tuple[str, ...]) -> dict[str, Any] | None:
    if not isinstance(container, dict):
        return None
    current: Any = container
    for part in components:
        if not isinstance(current, dict):
            return None
        current = current.get(part)
        if current is None:
            return None
    return current if isinstance(current, dict) else None


def _inject_secrets(config: dict[str, Any], specs) -> dict[str, Any]:
    """Resolve *_env references into the literal fields for internal use.

    Backend code that needs the actual secret value reads it from the
    returned config's literal field. The YAML itself never stores the value.
    """
    for components, literal_field, ref_field, _default_env in specs:
        target = _dig(config, components)
        if target is None:
            continue
        env_var = target.get(ref_field)
        if not env_var:
            continue
        value = SECRET_RESOLVER.resolve(env_var)
        if value:
            target[literal_field] = value
        else:
            target.pop(literal_field, None)
    return config


def _persist_secrets(config: dict[str, Any], specs) -> dict[str, Any]:
    """Move non-empty literal secret values to .env, leaving only *_env refs.

    Called by save_*_config before writing YAML. Empty literal values are
    treated as "leave the existing .env value alone" (preserves the prior
    secret when the user did not type a new one).
    """
    for components, literal_field, ref_field, default_env in specs:
        target = _dig(config, components)
        if target is None:
            continue
        literal = target.get(literal_field)
        env_var = target.get(ref_field) or default_env
        if isinstance(literal, str) and literal:
            SECRET_RESOLVER.set(env_var, literal)
        # Strip the literal field from YAML; keep only the env reference.
        target.pop(literal_field, None)
        target[ref_field] = env_var
    return config


DEFAULT_RUNTIME_CONFIG: Dict[str, Any] = {
    "tools": {
        "hdc_path": "/Applications/DevEco-Studio.app/Contents/sdk/default/openharmony/toolchains/hdc",
        "deveco_path": "/Applications/DevEco-Studio.app",
    },
    "autotest": {
        "hypium_mcp_startup_timeout_seconds": 60,
    },
    "feature_tree": {
        "source_path": "",
    },
    "kmp_benchmark": {
        "suite_path": str(BACKEND_DIR / "benchmarks" / "kmp-migration-bench" / "suite.yaml"),
        "workspace_root": str(BACKEND_DIR / "data" / "kmp-benchmark-runs"),
    },
    "harmony_signing": {
        "debug_source": "",
    },
    "ui_visual_alignment": {
        "multimodal_model": {
            "enabled": True,
            "name": "",
            "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "api_key_env": "UI_VISUAL_MODEL_API_KEY",
            "provider": "openai",
            "temperature": 0.1,
            "max_tokens": 4096,
        },
    },
    "figma": {
        "token_env": "FIGMA_ACCESS_TOKEN",
    },
    "cangjie": {
        # Cangjie (仓颉) full-migration scenario config. Secret fields use *_env
        # references (resolved from .env at runtime per SEC-03); path fields are
        # local and carry no secret value, so they stay literal.
        "deveco_home": "",
        "deveco_cangjie_path": "",
        "cangjie_stdx_path": "",
        "context7_api_key_env": "CANGJIE_CONTEXT7_API_KEY",
        "autotest_api_key_env": "CANGJIE_AUTOTEST_API_KEY",
        "hometrans_tool_path": "",
        # Leave blank to use the platform's bundled SubAgents/hometrans-cj.
        "plugin_root": "",
        "device_sn": "",
        # UI migration env (batch-ui-align / incremental-ui-align phone-agent).
        "glm_api_key_env": "CANGJIE_GLM_API_KEY",
        "glm_base_url": "",
        "glm_model_name": "",
        "adb_path": "",
        "gradle_java_home": "",
    },
}

DEFAULT_AUTOTEST_CONFIG: Dict[str, Any] = {
    "agent_mode": "single",
    "execute_model": {
        "name": "gui-plus-2026-02-26",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key_env": "AUTOTEST_EXECUTE_MODEL_API_KEY",
        "provider": "mai-ui",
        "max_steps": 3,
    },
    "decision_model": {
        "name": "glm-5.2",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key_env": "AUTOTEST_DECISION_MODEL_API_KEY",
        "provider": "openai",
        "temperature": 0.0,
        "top_p": 0.1,
        "frequency_penalty": 1.0,
    },
    "unified_model": {
        "name": "glm-5.2",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key_env": "AUTOTEST_UNIFIED_MODEL_API_KEY",
        "provider": "openai",
        "temperature": 0.1,
        "top_p": 0.9,
        "frequency_penalty": 0.5,
    },
}


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    result = deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _read_yaml(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _write_yaml(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)


def get_runtime_config() -> Dict[str, Any]:
    config = _deep_merge(DEFAULT_RUNTIME_CONFIG, _read_yaml(RUNTIME_CONFIG_PATH))
    tools = config.get("tools", {})
    for key in ("hdc_path", "deveco_path"):
        value = tools.get(key)
        if isinstance(value, str) and value and not Path(value).is_absolute():
            tools[key] = str((PROJECT_ROOT / value).resolve())
    feature_tree = config.get("feature_tree", {})
    source_path = feature_tree.get("source_path")
    if isinstance(source_path, str) and source_path and not Path(source_path).is_absolute():
        feature_tree["source_path"] = str((PROJECT_ROOT / source_path).resolve())
    kmp_benchmark = config.get("kmp_benchmark", {})
    for key in ("suite_path", "workspace_root"):
        value = kmp_benchmark.get(key)
        if not isinstance(value, str) or not value:
            continue
        path = Path(value)
        if path.is_absolute():
            continue
        if PureWindowsPath(value).is_absolute():
            # A Windows drive path is relative syntax on POSIX. Never join it
            # below the backend directory; fall back to this checkout instead.
            kmp_benchmark[key] = DEFAULT_RUNTIME_CONFIG["kmp_benchmark"][key]
            continue
        kmp_benchmark[key] = str((BACKEND_DIR / path).resolve())
    harmony_signing = config.get("harmony_signing", {})
    debug_source = harmony_signing.get("debug_source")
    if isinstance(debug_source, str) and debug_source and not Path(debug_source).is_absolute():
        harmony_signing["debug_source"] = str((PROJECT_ROOT / debug_source).resolve())
    _inject_secrets(config, _RUNTIME_SECRET_SPECS)
    return config


def save_runtime_config(config: Dict[str, Any]) -> Dict[str, Any]:
    # Persist any non-empty secret literals to .env, leaving only *_env refs.
    _persist_secrets(config, _RUNTIME_SECRET_SPECS)
    current = get_runtime_config()
    merged = _deep_merge(current, config)
    # YAML must never store literal secrets; strip them again defensively.
    _persist_secrets(merged, _RUNTIME_SECRET_SPECS)
    _write_yaml(RUNTIME_CONFIG_PATH, merged)
    return get_runtime_config()


def get_platform_config() -> Dict[str, Any]:
    return get_runtime_config()


def get_platform_capability_status(capability: str) -> tuple[bool, str]:
    """Resolve platform runtime readiness without exposing secret values."""
    if capability != "ui-multimodal-model":
        return False, f"Unknown platform runtime capability: {capability}"

    model = (
        (get_runtime_config().get("ui_visual_alignment") or {}).get(
            "multimodal_model"
        )
        or {}
    )
    if bool(model.get("enabled", True)):
        missing = [
            field
            for field in ("name", "base_url", "api_key")
            if not str(model.get(field) or "").strip()
        ]
        if not missing:
            return True, "Platform multimodal model is configured"

    if str(os.environ.get("HOMETRANS_MODEL_API_KEY") or "").strip():
        return True, "HomeTrans multimodal model is configured via environment"
    if str(os.environ.get("GLM_API_KEY") or "").strip():
        return True, "HomeTrans legacy GLM multimodal model is configured"

    hometrans_config = Path.home() / ".hometrans" / "config.json"
    try:
        payload = json.loads(hometrans_config.read_text(encoding="utf-8"))
        configured_key = (
            ((payload.get("autotest") or {}).get("unified_model") or {}).get(
                "api_key"
            )
        )
        if (
            str(configured_key or "").strip()
            and str(configured_key).strip() != "YOUR_API_KEY_HERE"
        ):
            return True, "HomeTrans multimodal model is configured"
    except (OSError, UnicodeError, json.JSONDecodeError, AttributeError):
        pass

    return (
        False,
        "完整 UI 与真机验收需要多模态模型；请先在“环境配置 → "
        "UI视觉对齐多模态模型”中填写模型名称、Base URL 和 API Key，"
        "或者将验收模式改为“仅生码与编译”。",
    )


def get_autotest_config() -> Dict[str, Any]:
    config = _deep_merge(DEFAULT_AUTOTEST_CONFIG, _read_yaml(AUTOTEST_CONFIG_PATH))
    _inject_secrets(config, _AUTOTEST_SECRET_SPECS)
    return config


def save_autotest_config(config: Dict[str, Any]) -> Dict[str, Any]:
    _persist_secrets(config, _AUTOTEST_SECRET_SPECS)
    current = get_autotest_config()
    merged = _deep_merge(current, config)
    _persist_secrets(merged, _AUTOTEST_SECRET_SPECS)
    _write_yaml(AUTOTEST_CONFIG_PATH, merged)
    return get_autotest_config()


def mask_api_keys(config: Dict[str, Any]) -> Dict[str, Any]:
    """Mask autotest API keys: return only configured/source, never the value."""
    result = deepcopy(config)
    for components, literal_field, ref_field, _default in _AUTOTEST_SECRET_SPECS:
        target = _dig(result, components)
        if not isinstance(target, dict):
            continue
        env_var = target.get(ref_field) or ""
        target.pop(literal_field, None)
        target[f"{literal_field}_configured"] = SECRET_RESOLVER.is_configured(env_var)
        target[f"{literal_field}_source"] = SECRET_RESOLVER.source(env_var)
    return result


def mask_runtime_api_keys(config: Dict[str, Any]) -> Dict[str, Any]:
    """Mask runtime API key + Figma token: return only configured/source."""
    result = deepcopy(config)
    for components, literal_field, ref_field, _default in _RUNTIME_SECRET_SPECS:
        target = _dig(result, components)
        if not isinstance(target, dict):
            continue
        env_var = target.get(ref_field) or ""
        target.pop(literal_field, None)
        target[f"{literal_field}_configured"] = SECRET_RESOLVER.is_configured(env_var)
        target[f"{literal_field}_source"] = SECRET_RESOLVER.source(env_var)
    return result


def get_config_paths() -> Dict[str, str]:
    return {
        "runtime": str(RUNTIME_CONFIG_PATH),
        "autotest": str(AUTOTEST_CONFIG_PATH),
        "env": str(ENV_PATH),
    }


def merge_preserving_blank_api_keys(incoming: Dict[str, Any]) -> Dict[str, Any]:
    """Drop blank api_key literals so save_autotest_config leaves .env alone.

    The frontend sends api_key="" when the user did not type a new value.
    We must NOT treat that as "clear the secret" — it means "preserve".
    Stripping the blank literal before save lets _persist_secrets skip the
    .env write (it only writes when the literal is non-empty).
    """
    result = deepcopy(incoming)
    for components, literal_field, _ref, _default in _AUTOTEST_SECRET_SPECS:
        target = _dig(result, components)
        if not isinstance(target, dict):
            continue
        if target.get(literal_field, "") == "":
            target.pop(literal_field, None)
    return result


def merge_preserving_blank_runtime_api_keys(incoming: Dict[str, Any]) -> Dict[str, Any]:
    """Drop blank api_key/token literals so save_runtime_config preserves .env."""
    result = deepcopy(incoming)
    for components, literal_field, _ref, _default in _RUNTIME_SECRET_SPECS:
        target = _dig(result, components)
        if not isinstance(target, dict):
            continue
        if target.get(literal_field, "") == "":
            target.pop(literal_field, None)
    return result
