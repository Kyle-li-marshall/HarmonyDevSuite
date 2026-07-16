from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml


BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent.parent
RUNTIME_CONFIG_PATH = BACKEND_DIR / "config" / "runtime.yaml"
AUTOTEST_CONFIG_PATH = PROJECT_ROOT / "SubAgents" / "AutoTestAgent-master" / "AutoTest" / "config" / "config.local.yaml"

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
            "api_key": "",
            "provider": "openai",
            "temperature": 0.1,
            "max_tokens": 4096,
        },
    },
    "figma": {
        "token": "",
    },
}

DEFAULT_AUTOTEST_CONFIG: Dict[str, Any] = {
    "agent_mode": "single",
    "execute_model": {
        "name": "gui-plus-2026-02-26",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key": "",
        "provider": "mai-ui",
        "max_steps": 3,
    },
    "decision_model": {
        "name": "glm-5.2",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key": "",
        "provider": "openai",
        "temperature": 0.0,
        "top_p": 0.1,
        "frequency_penalty": 1.0,
    },
    "unified_model": {
        "name": "glm-5.2",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key": "",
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
        if isinstance(value, str) and value and not Path(value).is_absolute():
            kmp_benchmark[key] = str((BACKEND_DIR / value).resolve())
    harmony_signing = config.get("harmony_signing", {})
    debug_source = harmony_signing.get("debug_source")
    if isinstance(debug_source, str) and debug_source and not Path(debug_source).is_absolute():
        harmony_signing["debug_source"] = str((PROJECT_ROOT / debug_source).resolve())
    return config


def save_runtime_config(config: Dict[str, Any]) -> Dict[str, Any]:
    current = get_runtime_config()
    merged = _deep_merge(current, config)
    _write_yaml(RUNTIME_CONFIG_PATH, merged)
    return merged


def get_platform_config() -> Dict[str, Any]:
    return get_runtime_config()


def get_autotest_config() -> Dict[str, Any]:
    return _deep_merge(DEFAULT_AUTOTEST_CONFIG, _read_yaml(AUTOTEST_CONFIG_PATH))


def save_autotest_config(config: Dict[str, Any]) -> Dict[str, Any]:
    current = get_autotest_config()
    merged = _deep_merge(current, config)
    _write_yaml(AUTOTEST_CONFIG_PATH, merged)
    return merged


def mask_api_keys(config: Dict[str, Any]) -> Dict[str, Any]:
    result = deepcopy(config)
    for section in ("execute_model", "decision_model", "unified_model"):
        model = result.get(section)
        if not isinstance(model, dict):
            continue
        key = model.get("api_key") or ""
        model["api_key_configured"] = bool(key)
        model["api_key"] = ""
    return result


def mask_runtime_api_keys(config: Dict[str, Any]) -> Dict[str, Any]:
    result = deepcopy(config)
    model = ((result.get("ui_visual_alignment") or {}).get("multimodal_model") or {})
    if isinstance(model, dict):
        key = model.get("api_key") or ""
        model["api_key_configured"] = bool(key)
        model["api_key"] = ""
    figma = result.get("figma")
    if isinstance(figma, dict):
        token = figma.get("token") or ""
        figma["token_configured"] = bool(token)
        figma["token"] = ""
    return result


def get_config_paths() -> Dict[str, str]:
    return {
        "runtime": str(RUNTIME_CONFIG_PATH),
        "autotest": str(AUTOTEST_CONFIG_PATH),
    }


def merge_preserving_blank_api_keys(incoming: Dict[str, Any]) -> Dict[str, Any]:
    current = get_autotest_config()
    result = deepcopy(incoming)
    for section in ("execute_model", "decision_model", "unified_model"):
        model = result.get(section)
        if not isinstance(model, dict):
            continue
        if model.get("api_key", "") == "":
            model["api_key"] = (current.get(section) or {}).get("api_key", "")
    return result


def merge_preserving_blank_runtime_api_keys(incoming: Dict[str, Any]) -> Dict[str, Any]:
    current = get_runtime_config()
    result = deepcopy(incoming)
    model = ((result.get("ui_visual_alignment") or {}).get("multimodal_model") or {})
    if isinstance(model, dict):
        model.pop("api_key_configured", None)
        if model.get("api_key", "") == "":
            current_model = ((current.get("ui_visual_alignment") or {}).get("multimodal_model") or {})
            model["api_key"] = current_model.get("api_key", "")
    figma = result.get("figma")
    if isinstance(figma, dict):
        figma.pop("token_configured", None)
        if figma.get("token", "") == "":
            current_figma = current.get("figma") or {}
            figma["token"] = current_figma.get("token", "")
    return result
