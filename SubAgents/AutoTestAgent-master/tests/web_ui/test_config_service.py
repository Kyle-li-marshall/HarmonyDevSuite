"""
Config Service 测试

测试 dashboard/backend/services/config_service.py 配置管理服务。
重点验证 agent.prompt_version 字段的读取和更新功能。
"""
import importlib
import os
import sys
import tempfile
import shutil
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
import yaml

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent / "dashboard" / "backend"
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(PROJECT_DIR))


def _make_mock_config():
    """创建 mock 配置对象"""
    return MagicMock(
        agent_mode="single",
        unified_model_name="test-model",
        unified_base_url="http://test.com",
        unified_api_key="test-api-key-1234",
        unified_provider="openai",
        unified_temperature=0.7,
        unified_top_p=0.9,
        unified_frequency_penalty=0.0,
        device_sn=None,
        ip="127.0.0.1",
        port=8710,
        device_log_level="info",
        max_steps=50,
        lang="zh",
        verbose=False,
        enable_preprocess=True,
        debug_mode=None,
        default_task="",
        prompt_version=None,
    )


def _reload_config_service(local_config_path, mock_config_manager):
    """重新加载 config_service 模块以应用 patch"""
    import services.config_service as cs
    import constants

    # 直接替换模块级别的变量
    cs.LOCAL_CONFIG_PATH = local_config_path
    cs.config_manager = mock_config_manager
    constants.LOCAL_CONFIG_PATH = local_config_path

    return cs.ConfigService()


class TestConfigServiceLocalConfig:
    """本地配置读写测试（直接测试文件操作，不依赖真实模块状态）"""

    @pytest.fixture(autouse=True)
    def setup_temp_config(self):
        """创建临时配置目录"""
        self.temp_dir = tempfile.mkdtemp()
        self.local_config_path = Path(self.temp_dir) / "config.local.yaml"
        yield
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _read_local_config(self):
        """直接读取本地配置文件"""
        if not self.local_config_path.exists():
            return {}
        with open(self.local_config_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return data if data else {}

    def _write_local_config(self, data):
        """直接写入本地配置文件"""
        with open(self.local_config_path, "w", encoding="utf-8") as f:
            yaml.dump(data, f, default_flow_style=False, allow_unicode=True, sort_keys=False)

    def test_empty_config_file_returns_empty_dict(self):
        """测试配置文件不存在时返回空字典"""
        config = self._read_local_config()
        assert config == {}

    def test_read_config_with_data(self):
        """测试读取有数据的配置"""
        config_data = {
            "agent": {
                "lang": "en",
                "prompt_version": "v1.0",
            },
            "device": {"ip": "192.168.1.100"},
        }
        self._write_local_config(config_data)
        config = self._read_local_config()
        assert config["agent"]["lang"] == "en"
        assert config["agent"]["prompt_version"] == "v1.0"

    def test_update_config_preserves_existing(self):
        """测试更新配置时保留已有数据"""
        self._write_local_config({"agent": {"lang": "zh", "max_steps": 100}})
        existing = self._read_local_config()
        existing["agent"]["prompt_version"] = "v2.0"
        self._write_local_config(existing)

        config = self._read_local_config()
        assert config["agent"]["lang"] == "zh"
        assert config["agent"]["prompt_version"] == "v2.0"
        assert config["agent"]["max_steps"] == 100

    def test_filter_allowed_keys(self):
        """测试只允许白名单中的键"""
        from services.config_service import ALLOWED_CONFIG_KEYS
        assert "agent" in ALLOWED_CONFIG_KEYS
        assert "unified_model" in ALLOWED_CONFIG_KEYS
        assert "device" in ALLOWED_CONFIG_KEYS
        assert "agent_mode" in ALLOWED_CONFIG_KEYS
        assert "some_random_key" not in ALLOWED_CONFIG_KEYS


class TestConfigServicePromptVersion:
    """prompt_version 字段专项测试"""

    @pytest.fixture(autouse=True)
    def setup_temp_config(self):
        """创建临时配置目录"""
        self.temp_dir = tempfile.mkdtemp()
        self.local_config_path = Path(self.temp_dir) / "config.local.yaml"
        yield
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_prompt_version_persistence(self):
        """测试 prompt_version 写入和读取的一致性"""
        config_data = {"agent": {"prompt_version": "v2.0", "lang": "zh"}}
        with open(self.local_config_path, "w", encoding="utf-8") as f:
            yaml.dump(config_data, f, default_flow_style=False, allow_unicode=True)

        with open(self.local_config_path, "r", encoding="utf-8") as f:
            loaded = yaml.safe_load(f)
        assert loaded["agent"]["prompt_version"] == "v2.0"

    def test_prompt_version_absent_returns_none(self):
        """测试配置中没有 prompt_version 时"""
        config_data = {"agent": {"lang": "zh"}}
        with open(self.local_config_path, "w", encoding="utf-8") as f:
            yaml.dump(config_data, f, default_flow_style=False, allow_unicode=True)

        with open(self.local_config_path, "r", encoding="utf-8") as f:
            loaded = yaml.safe_load(f)
        agent_cfg = loaded.get("agent", {})
        prompt_version = agent_cfg.get("prompt_version")
        assert prompt_version is None

    def test_empty_config_file(self):
        """测试空配置文件的处理"""
        assert not self.local_config_path.exists()


class TestConfigServiceGetConfig:
    """get_config 方法测试（需要 mock config_manager）"""

    @pytest.fixture(autouse=True)
    def setup_mocks(self):
        """设置 mock"""
        self.temp_dir = tempfile.mkdtemp()
        self.local_config_path = Path(self.temp_dir) / "config.local.yaml"

        mock_config_manager = MagicMock()
        mock_config = _make_mock_config()
        mock_config_manager.get_effective_config.return_value = mock_config
        mock_config_manager.load_file_config = MagicMock()

        self.mock_config_manager = mock_config_manager

        yield

        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_service(self):
        """创建配置服务实例"""
        return _reload_config_service(self.local_config_path, self.mock_config_manager)

    def test_get_config_returns_all_fields(self):
        """测试 get_config 返回所有必要字段"""
        service = self._create_service()
        config = service.get_config()

        assert "agent_mode" in config
        assert "unified_model" in config
        assert "device" in config
        assert "agent" in config
        assert "prompt_version" in config["agent"]

    def test_prompt_version_default_when_not_set(self):
        """测试 prompt_version 未设置时返回空字符串"""
        service = self._create_service()
        config = service.get_config()
        assert config["agent"]["prompt_version"] == ""

    def test_api_key_masking(self):
        """测试 API Key 脱敏"""
        service = self._create_service()
        config = service.get_config()

        api_key = config["unified_model"]["api_key"]
        assert "*" in api_key
        assert api_key != "test-api-key-1234"

    def test_prompt_version_from_effective_config(self):
        """测试 prompt_version 从 effective config 读取"""
        mocked = _make_mock_config()
        mocked.prompt_version = "v1.0"
        self.mock_config_manager.get_effective_config.return_value = mocked

        service = self._create_service()
        config = service.get_config()
        assert config["agent"]["prompt_version"] == "v1.0"


class TestConfigServiceUpdateConfig:
    """update_local_config 方法测试"""

    @pytest.fixture(autouse=True)
    def setup_mocks(self):
        """设置 mock"""
        self.temp_dir = tempfile.mkdtemp()
        self.local_config_path = Path(self.temp_dir) / "config.local.yaml"

        mock_config_manager = MagicMock()
        mock_config = _make_mock_config()
        mock_config_manager.get_effective_config.return_value = mock_config
        mock_config_manager.load_file_config = MagicMock()

        self.mock_config_manager = mock_config_manager

        yield

        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_service(self, initial_config=None):
        """创建配置服务实例"""
        if initial_config is not None:
            with open(self.local_config_path, "w", encoding="utf-8") as f:
                yaml.dump(initial_config, f, default_flow_style=False, allow_unicode=True)

        return _reload_config_service(self.local_config_path, self.mock_config_manager)

    def test_update_allowed_keys(self):
        """测试更新允许的配置键"""
        service = self._create_service({"agent": {"lang": "zh"}})

        update_data = {
            "agent": {
                "lang": "en",
                "prompt_version": "v2.0",
            }
        }
        result = service.update_local_config(update_data)

        # 验证文件内容
        with open(self.local_config_path, "r", encoding="utf-8") as f:
            saved = yaml.safe_load(f)
        assert saved["agent"]["lang"] == "en"
        assert saved["agent"]["prompt_version"] == "v2.0"

    def test_update_filters_disallowed_keys(self):
        """测试过滤不允许的配置键"""
        service = self._create_service({})

        update_data = {
            "agent": {"lang": "zh"},
            "some_disallowed_key": "value",
        }
        service.update_local_config(update_data)

        with open(self.local_config_path, "r", encoding="utf-8") as f:
            saved = yaml.safe_load(f)
        assert "some_disallowed_key" not in saved
        assert "agent" in saved

    def test_update_empty_body(self):
        """测试空更新请求"""
        service = self._create_service({"agent": {"lang": "zh"}})
        result = service.update_local_config({})
        assert result is not None

    def test_update_creates_file_if_not_exists(self):
        """测试更新时文件不存在会创建"""
        assert not self.local_config_path.exists()
        service = self._create_service()

        service.update_local_config({"agent": {"prompt_version": "v1.0"}})
        assert self.local_config_path.exists()

        with open(self.local_config_path, "r", encoding="utf-8") as f:
            saved = yaml.safe_load(f)
        assert saved["agent"]["prompt_version"] == "v1.0"
