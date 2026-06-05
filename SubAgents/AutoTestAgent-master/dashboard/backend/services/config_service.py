"""
配置管理服务

负责配置的加载、更新和查询。
"""

import re
import yaml
from logger import logger
from constants import LOCAL_CONFIG_PATH
from AutoTest.config import config_manager

# 允许更新的配置键（白名单）
ALLOWED_CONFIG_KEYS = {
    "agent_mode", "unified_model", "device", "agent",
}

def _mask_api_key(key: str) -> str:
    """脱敏 API Key，只保留最后 4 位"""
    if not key or len(key) <= 8:
        return "****" if key else ""
    return key[:4] + "*" * (len(key) - 8) + key[-4:]

class ConfigService:
    """配置管理服务"""
    
    def get_config(self) -> dict:
        """获取当前配置"""
        logger.info("获取当前配置")
        config_manager.load_file_config()
        config = config_manager.get_effective_config()
        
        return {
            "agent_mode": config.agent_mode,
            "unified_model": {
                "name": config.unified_model_name,
                "base_url": config.unified_base_url,
                "api_key": _mask_api_key(config.unified_api_key),
                "provider": config.unified_provider,
                "temperature": config.unified_temperature,
                "top_p": config.unified_top_p,
                "frequency_penalty": config.unified_frequency_penalty,
            },
            "device": {
                "device_sn": config.device_sn or None,
                "ip": config.ip,
                "port": config.port,
                "device_log_level": config.device_log_level,
            },
            "agent": {
                "max_steps": config.max_steps,
                "lang": config.lang,
                "verbose": config.verbose,
                "enable_preprocess": config.enable_preprocess,
                "debug_mode": config.debug_mode or "",
                "default_task": config.default_task,
                "prompt_version": getattr(config, 'prompt_version', None) or "",
            },
        }
    
    def get_local_config(self) -> dict:
        """获取本地配置"""
        logger.info("获取本地配置")
        if not LOCAL_CONFIG_PATH.exists():
            return {}
        
        with open(LOCAL_CONFIG_PATH, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        
        return data if data else {}
    
    def update_local_config(self, body: dict) -> dict:
        """更新本地配置（仅允许白名单中的键）"""
        # 过滤只允许白名单中的键
        filtered = {k: v for k, v in body.items() if k in ALLOWED_CONFIG_KEYS}
        if not filtered:
            logger.warning(f"API: 无有效配置键 - {list(body.keys())}")
            return self.get_config()
        
        logger.info(f"更新本地配置：{filtered}")
        
        existing = self.get_local_config()
        existing.update(filtered)
        
        with open(LOCAL_CONFIG_PATH, "w", encoding="utf-8") as f:
            yaml.dump(existing, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
        
        config_manager.load_file_config()
        return self.get_config()