"""Tests for dashboard configuration service contracts."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from services.config_service import ConfigService, _mask_api_key


class TestMaskApiKey(unittest.TestCase):
    def test_mask_normal_key(self):
        result = _mask_api_key("sk-1234567890abcdef")
        self.assertTrue(result.startswith("sk-1"))
        self.assertTrue(result.endswith("cdef"))
        self.assertNotIn("234567890ab", result)

    def test_mask_short_key(self):
        self.assertEqual(_mask_api_key("short"), "****")

    def test_mask_empty_key(self):
        self.assertEqual(_mask_api_key(""), "")


class TestConfigServiceLocalConfig(unittest.TestCase):
    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_get_local_config_masks_nested_api_keys(self):
        config_file = self.tmp_path / "config.local.yaml"
        config_file.write_text(
            "decision_model:\n  name: qwen\n  api_key: sk-1234567890abcdef\n",
            encoding="utf-8",
        )

        with patch("services.config_service.LOCAL_CONFIG_PATH", config_file):
            result = ConfigService().get_local_config()

        self.assertEqual(result["decision_model"]["name"], "qwen")
        self.assertNotEqual(result["decision_model"]["api_key"], "sk-1234567890abcdef")

    def test_get_local_config_not_exists(self):
        config_file = self.tmp_path / "nonexistent.yaml"
        with patch("services.config_service.LOCAL_CONFIG_PATH", config_file):
            self.assertEqual(ConfigService().get_local_config(), {})

    def test_get_local_config_empty_file(self):
        config_file = self.tmp_path / "config.local.yaml"
        config_file.write_text("", encoding="utf-8")
        with patch("services.config_service.LOCAL_CONFIG_PATH", config_file):
            self.assertEqual(ConfigService().get_local_config(), {})


class TestConfigServiceUpdateLocalConfig(unittest.TestCase):
    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())
        self.config_file = self.tmp_path / "config.local.yaml"

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def _mock_config_manager(self):
        config = MagicMock()
        config.decision_model_name = "decision-model"
        config.decision_base_url = "https://decision.example.com"
        config.decision_api_key = "sk-decision1234567890"
        config.decision_api_version = "v1"
        config.decision_temperature = 0.1
        config.decision_top_p = 0.9
        config.decision_frequency_penalty = 0.2
        config.decision_max_token = 4096
        config.execute_model_name = "execute-model"
        config.execute_base_url = "https://execute.example.com"
        config.execute_api_key = "sk-execute123456789"
        config.execute_api_version = "v1"
        config.execute_provider = "mai-ui"
        config.device_sn = "DEVICE001"
        config.ip = "127.0.0.1"
        config.port = 8710
        config.max_steps = 50
        config.lang = "zh"
        config.verbose = False
        config.task_timeout = 3600

        manager = MagicMock()
        manager.get_effective_config.return_value = config
        return manager

    def test_update_writes_whitelisted_keys(self):
        self.config_file.write_text("", encoding="utf-8")
        manager = self._mock_config_manager()

        with patch("services.config_service.LOCAL_CONFIG_PATH", self.config_file), patch(
            "services.config_service.config_manager", manager
        ):
            ConfigService().update_local_config({"agent": {"max_steps": 30}})

        saved = yaml.safe_load(self.config_file.read_text(encoding="utf-8"))
        self.assertEqual(saved["agent"]["max_steps"], 30)

    def test_update_rejects_non_whitelist_keys(self):
        self.config_file.write_text("", encoding="utf-8")
        manager = self._mock_config_manager()

        with patch("services.config_service.LOCAL_CONFIG_PATH", self.config_file), patch(
            "services.config_service.config_manager", manager
        ):
            ConfigService().update_local_config({"secret_key": "value"})

        saved = yaml.safe_load(self.config_file.read_text(encoding="utf-8"))
        self.assertNotIn("secret_key", saved or {})

    def test_update_deep_merges_and_preserves_existing_values(self):
        self.config_file.write_text(
            "device:\n  device_sn: DEVICE001\n  ip: 127.0.0.1\n",
            encoding="utf-8",
        )
        manager = self._mock_config_manager()

        with patch("services.config_service.LOCAL_CONFIG_PATH", self.config_file), patch(
            "services.config_service.config_manager", manager
        ):
            ConfigService().update_local_config({"device": {"ip": "192.168.1.10"}})

        saved = yaml.safe_load(self.config_file.read_text(encoding="utf-8"))
        self.assertEqual(saved["device"]["device_sn"], "DEVICE001")
        self.assertEqual(saved["device"]["ip"], "192.168.1.10")

    def test_update_preserves_existing_api_key(self):
        api_key = "sk-1234567890abcdef"
        self.config_file.write_text(
            f"decision_model:\n  name: qwen\n  api_key: {api_key}\n",
            encoding="utf-8",
        )
        manager = self._mock_config_manager()
        masked_key = _mask_api_key(api_key)

        with patch("services.config_service.LOCAL_CONFIG_PATH", self.config_file), patch(
            "services.config_service.config_manager", manager
        ):
            ConfigService().update_local_config(
                {"decision_model": {"temperature": 0.3, "api_key": masked_key}}
            )

        saved = yaml.safe_load(self.config_file.read_text(encoding="utf-8"))
        self.assertEqual(saved["decision_model"]["api_key"], api_key)


class TestConfigServiceGetConfig(unittest.TestCase):
    def test_get_config_returns_current_contract_and_masks_keys(self):
        config = MagicMock()
        config.decision_model_name = "decision-model"
        config.decision_base_url = "https://decision.example.com"
        config.decision_api_key = "sk-decision1234567890"
        config.decision_api_version = "v1"
        config.decision_temperature = 0.1
        config.decision_top_p = 0.9
        config.decision_frequency_penalty = 0.2
        config.decision_max_token = 4096
        config.execute_model_name = "execute-model"
        config.execute_base_url = "https://execute.example.com"
        config.execute_api_key = "sk-execute123456789"
        config.execute_api_version = "v1"
        config.execute_provider = "mai-ui"
        config.device_sn = "DEVICE001"
        config.ip = "127.0.0.1"
        config.port = 8710
        config.max_steps = 50
        config.lang = "zh"
        config.verbose = True
        config.task_timeout = 3600

        manager = MagicMock()
        manager.get_effective_config.return_value = config
        with patch("services.config_service.config_manager", manager):
            result = ConfigService().get_config()

        self.assertEqual(result["decision_model"]["name"], "decision-model")
        self.assertEqual(result["execute_model"]["name"], "execute-model")
        self.assertEqual(result["device"]["device_sn"], "DEVICE001")
        self.assertEqual(result["agent"]["task_timeout"], 3600)
        self.assertNotEqual(result["decision_model"]["api_key"], "sk-decision1234567890")
        self.assertNotEqual(result["execute_model"]["api_key"], "sk-execute123456789")


if __name__ == "__main__":
    unittest.main()
