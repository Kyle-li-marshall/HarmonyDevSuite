"""Config package."""

from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class ModelConfig:
    """Model configuration."""
    model_name: str = ""
    base_url: str = ""
    api_key: str = ""
    max_tokens: int = 2048
    temperature: float = 0.1
    top_p: float = 0.9
    frequency_penalty: float = 0.0
    extra_body: Optional[Dict[str, Any]] = None
    provider: str = "glm"
    max_steps: int = 3
    timeout: int = 60


@dataclass
class AgentConfig:
    """Agent configuration."""
    verbose: bool = False
    json_output: bool = False
    max_steps: int = 10
    system_prompt: Optional[str] = None
    lang: str = "zh"
    mode: str = "mcp"
    max_history_image: int = 3
    action_interval: float = 1.5


@dataclass
class AppConfig:
    """Application configuration."""
    agent_mode: str = "layered"
    
    execute_model_name: str = ""
    execute_base_url: str = ""
    execute_api_key: str = ""
    execute_provider: str = ""
    execute_mode: str = "mcp"
    execute_max_steps: int = 5
    execute_max_history_image: int = 3
    
    decision_model_name: str = ""
    decision_base_url: str = ""
    decision_api_key: str = ""
    decision_api_version: str = ""
    decision_provider: str = "openai"
    decision_temperature: float = 0.0
    decision_top_p: float = 0.1
    decision_frequency_penalty: float = 1.0
    
    unified_model_name: str = ""
    unified_base_url: str = ""
    unified_api_key: str = ""
    unified_provider: str = "openai"
    unified_temperature: float = 0.1
    unified_top_p: float = 0.9
    unified_frequency_penalty: float = 0.5
    
    verify_model_name: str = ""
    verify_base_url: str = ""
    verify_api_key: str = ""
    verify_api_version: str = ""
    verify_provider: str = "openai"
    verify_temperature: float = 0.0
    verify_top_p: float = 0.1
    verify_frequency_penalty: float = 1.0
    
    device_sn: str = ""
    ip: str = "127.0.0.1"
    port: int = 8710
    device_serial: str = ""
    hdc_path: str = "hdc"
    screenshot_quality: int = 70
    screenshot_max_width: int = 1024
    device_log_level: str = "info"
    lang: str = "zh"
    
    max_steps: int = 100
    max_result_retries: int = 3
    verbose: bool = False
    json_output: bool = False
    enable_preprocess: bool = False
    debug_mode: Optional[str] = None  # None, "memory", "file"

    adapter_class: Optional[str] = None
    default_task: str = ""

    apirec: bool = False


@dataclass
class StepResult:
    """Result of a single agent step."""
    success: bool
    finished: bool
    action: Optional[Dict[str, Any]]
    thinking: str
    message: Optional[str] = None


@dataclass
class ScreenInfo:
    """Screen information."""
    width: int = 0
    height: int = 0
    app: str = ""


class ConfigManager:
    """Configuration manager."""

    def __init__(self):
        self._config = AppConfig()

    def _deep_merge(self, base_dict: Dict[str, Any], override_dict: Dict[str, Any]) -> Dict[str, Any]:
        """深度合并两个字典，override_dict会覆盖base_dict中的对应值"""
        result = base_dict.copy()
        for key, value in override_dict.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = value
        return result

    def load_file_config(self, config_file: Optional[str] = None):
        """Load configuration from file."""
        import yaml
        import os

        if config_file is None:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            config_file = os.path.join(base_dir, "config.yaml")

        if not os.path.exists(config_file):
            return

        try:
            with open(config_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            
            base_dir = os.path.dirname(os.path.abspath(__file__))
            local_config_file = os.path.join(base_dir, "config.local.yaml")
            
            if os.path.exists(local_config_file):
                with open(local_config_file, "r", encoding="utf-8") as f:
                    local_data = yaml.safe_load(f)
                    if local_data:
                        data = self._deep_merge(data, local_data)

            self._config.agent_mode = data.get("agent_mode", "layered")

            if "execute_model" in data:
                model_data = data["execute_model"]
                self._config.execute_model_name = model_data.get("name", "")
                self._config.execute_base_url = model_data.get("base_url", "")
                self._config.execute_api_key = model_data.get("api_key", "")
                self._config.execute_provider = model_data.get("provider", "")
                self._config.execute_mode = model_data.get("mode", "mcp")
                self._config.execute_max_steps = model_data.get("max_steps", 5)
                self._config.execute_max_history_image = model_data.get("max_history_image", 3)

            if "decision_model" in data:
                decision_model_data = data["decision_model"]
                self._config.decision_model_name = decision_model_data.get("name", "")
                self._config.decision_base_url = decision_model_data.get("base_url", "")
                self._config.decision_api_key = decision_model_data.get("api_key", "")
                self._config.decision_api_version = decision_model_data.get("api_version", "")
                self._config.decision_provider = decision_model_data.get("provider", "openai")
                self._config.decision_temperature = decision_model_data.get("temperature", 0.0)
                self._config.decision_top_p = decision_model_data.get("top_p", 0.1)
                self._config.decision_frequency_penalty = decision_model_data.get("frequency_penalty", 1.0)

            if "unified_model" in data:
                unified_data = data["unified_model"]
                self._config.unified_model_name = unified_data.get("name", "")
                self._config.unified_base_url = unified_data.get("base_url", "")
                self._config.unified_api_key = unified_data.get("api_key", "")
                self._config.unified_provider = unified_data.get("provider", "openai")
                self._config.unified_temperature = unified_data.get("temperature", 0.1)
                self._config.unified_top_p = unified_data.get("top_p", 0.9)
                self._config.unified_frequency_penalty = unified_data.get("frequency_penalty", 0.5)

            if "verify_model" in data:
                verify_model_data = data["verify_model"]
                self._config.verify_model_name = verify_model_data.get("name", "")
                self._config.verify_base_url = verify_model_data.get("base_url", "")
                self._config.verify_api_key = verify_model_data.get("api_key", "")
                self._config.verify_provider = verify_model_data.get("provider", "openai")
                self._config.verify_temperature = verify_model_data.get("temperature", 0.0)
                self._config.verify_top_p = verify_model_data.get("top_p", 0.1)
                self._config.verify_frequency_penalty = verify_model_data.get("frequency_penalty", 1.0)

            if "device" in data:
                device_data = data["device"]
                self._config.device_sn = device_data.get("device_sn", "")
                self._config.ip = device_data.get("ip", "127.0.0.1")
                self._config.port = device_data.get("port", 8710)
                self._config.device_log_level = device_data.get("device_log_level", "info")
                print(self._config.device_log_level)

            if "agent" in data:
                agent_data = data["agent"]
                self._config.max_steps = agent_data.get("max_steps", 100)
                self._config.max_result_retries = agent_data.get("max_result_retries", 3)
                self._config.lang = agent_data.get("lang", "zh")
                self._config.verbose = agent_data.get("verbose", False)
                self._config.json_output = agent_data.get("json_output", False)
                self._config.enable_preprocess = agent_data.get("enable_preprocess", False)
                debug_mode_value = agent_data.get("debug_mode", None)
                if debug_mode_value in (None, "memory", "file"):
                    self._config.debug_mode = debug_mode_value
                else:
                    self._config.debug_mode = None
                self._config.default_task = agent_data.get("default_task", "")

            if "adapter_class" in data:
                self._config.adapter_class = data["adapter_class"]

            if "apirec" in data:
                self._config.apirec = bool(data["apirec"])

        except Exception as e:
            print(f"Error loading config file: {e}")

    def get_effective_config(self) -> AppConfig:
        """Get effective configuration."""
        return self._config


config_manager = ConfigManager()