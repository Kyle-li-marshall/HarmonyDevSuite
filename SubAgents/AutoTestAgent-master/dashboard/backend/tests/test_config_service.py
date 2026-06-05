"""
ConfigService 单元测试

测试配置管理服务的核心方法：获取配置、获取/更新本地配置。
"""

import os
import shutil
import sys
import tempfile
import unittest

# 添加 dashboard/backend 到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# 添加项目根目录到路径（用于导入 AutoTest）
from pathlib import Path
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_DIR))

import yaml
from unittest.mock import patch, MagicMock
from pathlib import Path

from services.config_service import ConfigService, _mask_api_key


class TestMaskApiKey(unittest.TestCase):
    """测试 _mask_api_key 辅助函数：API Key 脱敏"""

    def test_mask_normal_key(self):
        """正常长度的 key 应保留首4尾4，中间用 * 替代"""
        result = _mask_api_key("sk-1234567890abcdef")
        self.assertTrue(result.startswith("sk-1"))
        self.assertTrue(result.endswith("cdef"))
        self.assertIn("***", result)

    def test_mask_short_key(self):
        """长度不超过 8 的 key 应返回 ****"""
        self.assertEqual(_mask_api_key("short"), "****")

    def test_mask_empty_key(self):
        """空字符串应返回空"""
        self.assertEqual(_mask_api_key(""), "")

    def test_mask_none_key(self):
        """None 应返回空字符串"""
        self.assertEqual(_mask_api_key(None), "")


class TestConfigServiceGetLocalConfig(unittest.TestCase):
    """测试 get_local_config 方法：读取本地 YAML 配置文件"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_get_local_config_exists(self):
        """本地配置文件存在时应返回解析后的字典"""
        config_file = self.tmp_path / "config.local.yaml"
        config_data = {"agent_mode": "single", "agent": {"max_steps": 30}}
        with open(config_file, "w", encoding="utf-8") as f:
            yaml.dump(config_data, f)

        with patch("services.config_service.LOCAL_CONFIG_PATH", config_file):
            service = ConfigService()
            result = service.get_local_config()

        self.assertEqual(result["agent_mode"], "single")
        self.assertEqual(result["agent"]["max_steps"], 30)

    def test_get_local_config_not_exists(self):
        """本地配置文件不存在时应返回空字典"""
        config_file = self.tmp_path / "nonexistent.yaml"

        with patch("services.config_service.LOCAL_CONFIG_PATH", config_file):
            service = ConfigService()
            result = service.get_local_config()

        self.assertEqual(result, {})

    def test_get_local_config_empty_file(self):
        """空 YAML 文件应返回空字典"""
        config_file = self.tmp_path / "config.local.yaml"
        config_file.write_text("", encoding="utf-8")

        with patch("services.config_service.LOCAL_CONFIG_PATH", config_file):
            service = ConfigService()
            result = service.get_local_config()

        self.assertEqual(result, {})


class TestConfigServiceUpdateLocalConfig(unittest.TestCase):
    """测试 update_local_config 方法：只允许白名单中的配置键"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def _make_mock_config(self):
        """创建 mock config 对象"""
        mock_config = MagicMock()
        mock_config.agent_mode = "single"
        mock_config.unified_model_name = "test-model"
        mock_config.unified_base_url = "http://localhost"
        mock_config.unified_api_key = "sk-test1234567890"
        mock_config.unified_provider = "openai"
        mock_config.unified_temperature = 0.7
        mock_config.unified_top_p = 1.0
        mock_config.unified_frequency_penalty = 0.0
        mock_config.device_sn = None
        mock_config.ip = "127.0.0.1"
        mock_config.port = 8080
        mock_config.device_log_level = "INFO"
        mock_config.max_steps = 50
        mock_config.lang = "zh"
        mock_config.verbose = False
        mock_config.enable_preprocess = False
        mock_config.debug_mode = None
        mock_config.default_task = ""
        return mock_config

    def test_update_allowed_keys(self):
        """白名单中的键应被写入本地配置"""
        config_file = self.tmp_path / "config.local.yaml"
        config_file.write_text("{}", encoding="utf-8")
        mock_config = self._make_mock_config()

        with patch("services.config_service.LOCAL_CONFIG_PATH", config_file), \
             patch("services.config_service.config_manager") as cm:
            cm.get_effective_config.return_value = mock_config
            service = ConfigService()
            service.update_local_config({"agent_mode": "layered"})

        with open(config_file, "r", encoding="utf-8") as f:
            saved = yaml.safe_load(f)
        self.assertEqual(saved["agent_mode"], "layered")

    def test_update_rejects_non_whitelist_keys(self):
        """非白名单键应被过滤，不写入配置"""
        config_file = self.tmp_path / "config.local.yaml"
        config_file.write_text("{}", encoding="utf-8")
        mock_config = self._make_mock_config()

        with patch("services.config_service.LOCAL_CONFIG_PATH", config_file), \
             patch("services.config_service.config_manager") as cm:
            cm.get_effective_config.return_value = mock_config
            service = ConfigService()
            service.update_local_config({"secret_key": "hacker_value"})

        with open(config_file, "r", encoding="utf-8") as f:
            saved = yaml.safe_load(f)
        self.assertNotIn("secret_key", saved or {})

    def test_update_merges_with_existing(self):
        """更新应与已有配置合并，不覆盖无关字段"""
        config_file = self.tmp_path / "config.local.yaml"
        existing = {"device": {"device_sn": "ABC123"}}
        with open(config_file, "w", encoding="utf-8") as f:
            yaml.dump(existing, f)

        mock_config = self._make_mock_config()

        with patch("services.config_service.LOCAL_CONFIG_PATH", config_file), \
             patch("services.config_service.config_manager") as cm:
            cm.get_effective_config.return_value = mock_config
            service = ConfigService()
            service.update_local_config({"agent_mode": "single"})

        with open(config_file, "r", encoding="utf-8") as f:
            saved = yaml.safe_load(f)
        self.assertEqual(saved["agent_mode"], "single")
        self.assertEqual(saved["device"]["device_sn"], "ABC123")


class TestConfigServiceGetConfig(unittest.TestCase):
    """测试 get_config 方法：获取当前有效配置（含脱敏）"""

    def test_get_config_returns_structured_dict(self):
        """get_config 应返回包含 agent_mode、unified_model 等键的结构化字典"""
        mock_config = MagicMock()
        mock_config.agent_mode = "single"
        mock_config.unified_model_name = "gpt-4"
        mock_config.unified_base_url = "http://api.example.com"
        mock_config.unified_api_key = "sk-1234567890abcdef"
        mock_config.unified_provider = "openai"
        mock_config.unified_temperature = 0.5
        mock_config.unified_top_p = 0.9
        mock_config.unified_frequency_penalty = 0.1
        mock_config.device_sn = "DEV001"
        mock_config.ip = "192.168.1.1"
        mock_config.port = 5555
        mock_config.device_log_level = "DEBUG"
        mock_config.max_steps = 100
        mock_config.lang = "en"
        mock_config.verbose = True
        mock_config.enable_preprocess = True
        mock_config.debug_mode = "file"
        mock_config.default_task = "test task"

        with patch("services.config_service.config_manager") as cm:
            cm.get_effective_config.return_value = mock_config
            service = ConfigService()
            result = service.get_config()

        self.assertEqual(result["agent_mode"], "single")
        self.assertEqual(result["unified_model"]["name"], "gpt-4")
        # API key 应被脱敏
        self.assertNotIn("sk-1234567890abcdef", result["unified_model"]["api_key"])
        self.assertEqual(result["device"]["device_sn"], "DEV001")
        self.assertEqual(result["agent"]["max_steps"], 100)


if __name__ == "__main__":
    unittest.main()
