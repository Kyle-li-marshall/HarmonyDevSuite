"""
配置管理服务

负责配置的加载、更新和查询。
"""

import re
import yaml
from logger import logger
from constants import LOCAL_CONFIG_PATH
from AutoTest.common.config import config_manager

# 允许更新的配置键（白名单）
ALLOWED_CONFIG_KEYS = {
    "decision_model", "execute_model", "device", "agent",
}

def _mask_api_key(key: str) -> str:
    """脱敏 API Key，只保留最后 4 位"""
    if not key or len(key) <= 8:
        return "****" if key else ""
    return key[:4] + "*" * (len(key) - 8) + key[-4:]


def _mask_config(value):
    """Return a frontend-safe copy with every nested api_key masked."""
    if isinstance(value, list):
        return [_mask_config(item) for item in value]
    if isinstance(value, dict):
        return {
            key: _mask_api_key(item) if key == "api_key" and isinstance(item, str) else _mask_config(item)
            for key, item in value.items()
        }
    return value


def _deep_merge(base: dict, override: dict) -> dict:
    merged = dict(base)
    for key, value in override.items():
        if key == "api_key" and isinstance(value, str):
            current = merged.get(key)
            if isinstance(current, str) and value == _mask_api_key(current):
                continue
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged

class ConfigService:
    """配置管理服务"""
    
    def get_config(self) -> dict:
        """获取当前配置"""
        logger.info("获取当前配置")
        config_manager.load_file_config()
        config = config_manager.get_effective_config()
        
        return {
            "decision_model": {
                "name": config.decision_model_name,
                "base_url": config.decision_base_url,
                "api_key": _mask_api_key(config.decision_api_key),
                "api_version": config.decision_api_version,
                "temperature": config.decision_temperature,
                "top_p": config.decision_top_p,
                "frequency_penalty": config.decision_frequency_penalty,
                "max_token": config.decision_max_token,
            },
            "execute_model": {
                "name": config.execute_model_name,
                "base_url": config.execute_base_url,
                "api_key": _mask_api_key(config.execute_api_key),
                "api_version": config.execute_api_version,
                "provider": config.execute_provider,
            },
            "device": {
                "device_sn": config.device_sn or None,
                "ip": config.ip,
                "port": config.port,
            },
            "agent": {
                "max_steps": config.max_steps,
                "lang": config.lang,
                "verbose": config.verbose,
                "task_timeout": config.task_timeout,
            },
        }
    
    def _read_local_config_raw(self) -> dict:
        """Read the local config without masking secrets."""
        if not LOCAL_CONFIG_PATH.exists():
            return {}

        with open(LOCAL_CONFIG_PATH, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)

        return data if isinstance(data, dict) else {}

    def get_local_config(self) -> dict:
        """获取本地配置（API Key 对外脱敏）"""
        logger.info("获取本地配置")
        return _mask_config(self._read_local_config_raw())
    
    def update_local_config(self, body: dict) -> dict:
        """更新本地配置（仅允许白名单中的键）"""
        # 过滤只允许白名单中的键
        filtered = {k: v for k, v in body.items() if k in ALLOWED_CONFIG_KEYS}
        if not filtered:
            logger.warning(f"API: 无有效配置键 - {list(body.keys())}")
            return self.get_config()
        
        logger.info(f"更新本地配置：{filtered}")
        
        existing = self._read_local_config_raw()
        merged = _deep_merge(existing, filtered)
        
        with open(LOCAL_CONFIG_PATH, "w", encoding="utf-8") as f:
            yaml.dump(merged, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
        
        config_manager.load_file_config()
        return self.get_config()
