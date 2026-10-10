"""Config package."""

from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Any

from AutoTest.common.logger import logger


@dataclass
class ModelConfig:
    """Model configuration."""

    model_name: str = ""
    base_url: str = ""
    api_key: str = ""
    api_version: str = ""
    max_tokens: int = 2048
    temperature: float = 0.1
    top_p: float = 0.9
    frequency_penalty: float = 0.0
    extra_body: dict[str, Any] | None = None
    provider: str = "glm"
    max_steps: int = 5


@dataclass
class AgentConfig:
    """Agent configuration."""

    verbose: bool = False
    max_steps: int = 5
    system_prompt: str | None = None
    lang: str = "zh"
    mode: str = "mcp"
    # not support autoGLM
    max_history_image: int = 2
    special_test_enabled: bool = False
    dom_models: list[dict[str, Any]] = field(default_factory=list)
    dom_node_min_count: int = 3
    dom_history_count: int = 1
    # 动作后即时取证：动作类工具执行后立刻截图+dump DOM 做 diff，结论回灌给模型
    post_action_probe: bool = True
    # 任务锚定：第 2 步起每轮 user 消息重申指令原文与已执行动作清单，
    # 防执行模型因 reasoning 不回灌、注意力被新截图占据而越界续操（SkillSubAgent 派生时关闭）
    restate_task_per_step: bool = True
    # 执行层多模型：按序 fallback，空则退回单模型 model_config
    execute_models: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ContextCompressionConfig:
    """Context compression configuration."""

    enabled: bool = True
    max_tokens: int = 50000
    max_recent_messages: int = 5


@dataclass
class ReflectionConfig:
    """Reflection configuration."""

    enabled: bool = False
    initial_step: int = 10
    interval: int = 10
    recent_messages: int = 10


@dataclass
class SpecialTestConfig:
    """Special test configuration."""

    enabled: bool = False


@dataclass
class AppConfig:
    """Application configuration."""

    execute_model_name: str = ""
    execute_base_url: str = ""
    execute_api_key: str = ""
    execute_provider: str = ""
    execute_api_version: str = ""
    execute_mode: str = "mcp"
    execute_system_prompt: str = ""
    execute_max_steps: int = 5
    execute_max_history_image: int = 2
    # 技能子代理（SkillSubAgent）独立步数上限；0 表示未配置，回退 execute_max_steps
    skill_max_steps: int = 0
    # 执行层多模型（优先于 execute_model_name 单模型）：按序 fallback
    execute_models: list[dict[str, Any]] = field(default_factory=list)
    decision_model_name: str = ""
    decision_base_url: str = ""
    decision_api_key: str = ""
    decision_api_version: str = ""
    decision_temperature: float = 0.0
    decision_top_p: float = 0.1
    decision_max_token: int = 8192
    decision_frequency_penalty: float = 1.0
    decision_max_history_image: int = 2
    decision_models: list[dict[str, Any]] = field(default_factory=list)
    dom_models: list[dict[str, Any]] = field(default_factory=list)
    dom_node_min_count: int = 3
    dom_history_count: int = 1
    perception_mode: str = "visual-first"
    xmind_convert_models: list[dict[str, Any]] = field(default_factory=list)
    verify_model_name: str = ""
    verify_base_url: str = ""
    verify_api_key: str = ""
    verify_api_version: str = ""
    verify_temperature: float = 0.0
    verify_top_p: float = 0.1
    verify_frequency_penalty: float = 1.0
    verify_video_enable: bool = False
    keep_raw_video: bool = False
    device_sn: str = ""
    ip: str = "127.0.0.1"
    port: int = 8710
    hdc_path: str = "hdc"
    screenshot_quality: int = 70
    screenshot_max_width: int = 1024
    max_steps: int = 100
    verbose: bool = False
    lang: str = "zh"
    task_timeout: int = 1800
    context_compression: ContextCompressionConfig = field(default_factory=ContextCompressionConfig)
    reflection: ReflectionConfig = field(default_factory=ReflectionConfig)
    special_test: SpecialTestConfig = field(default_factory=SpecialTestConfig)
    prompts: dict[str, dict[str, str]] = field(default_factory=dict)


@dataclass
class StepResult:
    """Result of a single agent step."""

    success: bool
    finished: bool
    action: dict[str, Any] | None
    thinking: str
    message: str | None = None


@dataclass
class ScreenInfo:
    """Screen information."""

    width: int = 0
    height: int = 0
    app: str = ""


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _apply_env_api_key(model: dict[str, Any]) -> None:
    """Fall back to api_key_env when YAML keeps only a secret reference."""
    if str(model.get("api_key") or "").strip():
        return
    env_name = str(model.get("api_key_env") or "").strip()
    if env_name and os.environ.get(env_name):
        model["api_key"] = os.environ[env_name]


class ConfigManager:
    """Configuration manager."""

    def __init__(self):
        self._config = AppConfig()

    @staticmethod
    def _merge_config(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
        merged = dict(base)
        for key, value in override.items():
            current = merged.get(key)
            if isinstance(current, dict) and isinstance(value, dict):
                merged[key] = ConfigManager._merge_config(current, value)
            else:
                merged[key] = value
        return merged

    @staticmethod
    def _load_config_data(config_file: str | None = None) -> dict[str, Any]:
        import yaml

        if config_file is None:
            base_path = Path(__file__).resolve().parents[1] / "config" / "config.yaml"
        else:
            base_path = Path(config_file).expanduser()
        if not base_path.is_file():
            return {}

        with base_path.open(encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        if not isinstance(data, dict):
            return {}

        # Keep the existing explicit-config behavior, while making the
        # repository's default config pair work as documented.
        if base_path.name == "config.yaml":
            local_path = base_path.with_name("config.local.yaml")
            if local_path.is_file():
                with local_path.open(encoding="utf-8") as f:
                    local_data = yaml.safe_load(f) or {}
                if isinstance(local_data, dict):
                    data = ConfigManager._merge_config(data, local_data)
        return data

    @staticmethod
    def _resolve_model_api_keys(data: dict[str, Any]) -> dict[str, Any]:
        """Resolve model ``api_key_env`` references for runtime-only use."""
        import os

        model_sections = (
            "execute_model",
            "decision_model",
            "verify_model",
            "dom_model",
            "xmind_convert_model",
            "unified_model",
        )
        for section_name in model_sections:
            section = data.get(section_name)
            entries = section if isinstance(section, list) else [section]
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                env_name = str(entry.get("api_key_env") or "").strip()
                if env_name:
                    resolved = os.environ.get(env_name, "")
                    if resolved:
                        entry["api_key"] = resolved
                    else:
                        entry.pop("api_key", None)
                else:
                    entry.pop("api_key", None)
        return data

    def load_file_config(self, config_file: str | None = None):
        """Load configuration from file."""
        import os

        import yaml

        try:
            data = self._load_config_data(config_file)
            if not data:
                return
            self._config = AppConfig()
            data = self._resolve_model_api_keys(data or {})

            # —— Load model config ——
            execute_models_list = []
            if "execute_model" in data:
                execute_model_data = data["execute_model"]
                if isinstance(execute_model_data, list):
                    execute_models_list = execute_model_data
                else:
                    execute_models_list = [execute_model_data]
            for execute_model in execute_models_list:
                if isinstance(execute_model, dict):
                    _apply_env_api_key(execute_model)

            self._config.execute_models = execute_models_list

            if self._config.execute_models:
                first_execute = self._config.execute_models[0]
                if isinstance(first_execute, dict):
                    self._config.execute_model_name = first_execute.get("name", "")
                    self._config.execute_base_url = first_execute.get("base_url", "")
                    self._config.execute_api_key = first_execute.get("api_key", "")
                    self._config.execute_provider = first_execute.get("provider", "")
                    self._config.execute_api_version = first_execute.get("api_version", "")
                    self._config.execute_mode = first_execute.get("mode", "mcp")
                    self._config.execute_system_prompt = first_execute.get("system_prompt", "")
                    self._config.execute_max_steps = first_execute.get("max_steps", 5)
                    self._config.execute_max_history_image = first_execute.get("max_history_image", 2)

            # 技能子代理独立步数上限（顶层键；0 表示未配置，回退 execute_max_steps）
            self._config.skill_max_steps = int(data.get("skill_max_steps", 0) or 0)

            # Load decision model config
            decision_models_list = []

            if "decision_model" in data:
                decision_model_data = data["decision_model"]
                if isinstance(decision_model_data, list):
                    decision_models_list = decision_model_data
                else:
                    decision_models_list = [decision_model_data]
            for decision_model in decision_models_list:
                if isinstance(decision_model, dict):
                    _apply_env_api_key(decision_model)

            self._config.decision_models = decision_models_list

            if self._config.decision_models:
                first_model = self._config.decision_models[0]
                if isinstance(first_model, dict):
                    self._config.decision_model_name = first_model.get("name", "")
                    self._config.decision_base_url = first_model.get("base_url", "")
                    self._config.decision_api_key = first_model.get("api_key", "")
                    self._config.decision_api_version = first_model.get("api_version", "")
                    self._config.decision_temperature = first_model.get("temperature", None)
                    self._config.decision_top_p = first_model.get("top_p", None)
                    self._config.decision_frequency_penalty = first_model.get("frequency_penalty", None)
                    self._config.decision_max_token = first_model.get("max_token", None)
                    self._config.decision_max_history_image = first_model.get("max_history_image", 2)

            # Load DOM perception model config (optional, DOM-first perception)
            dom_models_list = []
            if "dom_model" in data:
                dom_model_data = data["dom_model"]
                if isinstance(dom_model_data, list):
                    dom_models_list = dom_model_data
                else:
                    dom_models_list = [dom_model_data]
            for dom_model in dom_models_list:
                if isinstance(dom_model, dict):
                    _apply_env_api_key(dom_model)

            self._config.dom_models = dom_models_list

            if self._config.dom_models:
                self._config.dom_node_min_count = self._config.dom_models[0].get("node_min_count", 3)
                self._config.dom_history_count = self._config.dom_models[0].get("history_count", 1)

            # Load perception mode (dom / visual / visual-first)；默认 visual-first
            raw_mode = str(data.get("perception_mode", "visual-first") or "visual-first").strip().lower()
            if raw_mode not in ("dom", "visual", "visual-first"):
                logger.warning(f"invalid perception_mode: {raw_mode!r}, fallback to 'visual-first'")
                raw_mode = "visual-first"
            self._config.perception_mode = raw_mode
            # visual 模式清空 dom_models（纯视觉）；visual-first 和 dom 保留 dom_models
            if raw_mode == "visual" and self._config.dom_models:
                logger.info("perception_mode=visual: clear dom_models, use pure visual perception")
                self._config.dom_models = []

            # Load xmind convert model config (independent, falls back to decision_model)
            self._config.xmind_convert_models = []
            if "xmind_convert_model" in data:
                xmind_m = data["xmind_convert_model"]
                if isinstance(xmind_m, list):
                    self._config.xmind_convert_models = xmind_m
                else:
                    self._config.xmind_convert_models = [xmind_m]
            for xmind_model in self._config.xmind_convert_models:
                if isinstance(xmind_model, dict):
                    _apply_env_api_key(xmind_model)

            # Load verify model config
            if "verify_model" in data:
                verify_model_data = data["verify_model"]
                if isinstance(verify_model_data, dict):
                    _apply_env_api_key(verify_model_data)
                self._config.verify_model_name = verify_model_data.get("name", "")
                self._config.verify_base_url = verify_model_data.get("base_url", "")
                self._config.verify_api_key = verify_model_data.get("api_key", "")
                self._config.verify_api_version = verify_model_data.get("api_version", "")
                self._config.verify_temperature = verify_model_data.get("temperature", None)
                self._config.verify_top_p = verify_model_data.get("top_p", None)
                self._config.verify_frequency_penalty = verify_model_data.get("frequency_penalty", None)
                self._config.verify_video_enable = verify_model_data.get("video_enable", False)
                self._config.keep_raw_video = verify_model_data.get("keep_raw_video", False)

            # Load device config
            if "device" in data:
                device_data = data["device"]
                self._config.device_sn = device_data.get("device_sn", "")
                self._config.ip = device_data.get("ip", "127.0.0.1")
                self._config.port = device_data.get("port", 8710)

            # Load agent config
            if "agent" in data:
                agent_data = data["agent"]
                self._config.max_steps = agent_data.get("max_steps", 100)
                self._config.lang = agent_data.get("lang", "zh")
                self._config.verbose = agent_data.get("verbose", False)
                self._config.task_timeout = agent_data.get("task_timeout", 1800)
                self._config.llm_stream_timeout = agent_data.get("llm_stream_timeout", 300)

            # Load context compression config
            if "context_compression" in data:
                compression_data = data["context_compression"]
                self._config.context_compression = ContextCompressionConfig(
                    enabled=compression_data.get("enabled", True),
                    max_tokens=compression_data.get("max_tokens", 50000),
                    max_recent_messages=compression_data.get("max_recent_messages", 5),
                )

            # Load reflection config
            if "reflection" in data:
                reflection_data = data["reflection"]
                self._config.reflection = ReflectionConfig(
                    enabled=reflection_data.get("enabled", True),
                    initial_step=reflection_data.get("initial_step", 10),
                    interval=reflection_data.get("interval", 10),
                    recent_messages=reflection_data.get("recent_messages", 10),
                )

            # Load special test config
            if "special_test" in data:
                special_test_data = data["special_test"]
                self._config.special_test = SpecialTestConfig(
                    enabled=special_test_data.get("enabled", False),
                )

            # Load prompt config (key -> {name, version})
            if "prompts" in data:
                prompts_data = data["prompts"]
                if isinstance(prompts_data, dict):
                    self._config.prompts = prompts_data

        except Exception as e:
            print(f"Error loading config file: {e}")

    def get_effective_config(self) -> AppConfig:
        """Get effective configuration."""
        return self._config

    def get_prompt_config(self, key: str) -> tuple[str, str]:
        """Get prompt name and version by logical key.

        Args:
            key: Prompt logical key in config.yaml prompts section.

        Returns:
            (name, version) tuple. Defaults to (key, "v1") if not configured.
        """
        entry = self._config.prompts.get(key)
        if isinstance(entry, dict):
            return entry.get("name", key), entry.get("version", "v1")
        if isinstance(entry, str):
            return key, entry
        return key, "v1"


config_manager = ConfigManager()
