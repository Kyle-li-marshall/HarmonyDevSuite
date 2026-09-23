from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services import environment_config_service


class EnvironmentConfigServiceTests(unittest.TestCase):
    def test_default_tools_include_deveco_path(self):
        self.assertEqual(
            "/Applications/DevEco-Studio.app",
            environment_config_service.DEFAULT_RUNTIME_CONFIG["tools"]["deveco_path"],
        )

    def test_autotest_verify_model_secret_is_resolved_and_masked(self):
        verify_specs = [
            spec
            for spec in environment_config_service._AUTOTEST_SECRET_SPECS
            if spec[0] == ("verify_model",)
        ]
        self.assertEqual(1, len(verify_specs))

        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.local.yaml"
            config_path.write_text(
                "verify_model:\n"
                "  name: verify-model\n"
                "  base_url: https://example.test/v1\n"
                "  api_key_env: AUTOTEST_VERIFY_MODEL_API_KEY\n"
                "  video_enable: true\n",
                encoding="utf-8",
            )
            resolver = SimpleNamespace(
                resolve=lambda _env: "verify-secret",
                is_configured=lambda _env: True,
                source=lambda _env: "dotenv",
            )
            with patch.object(
                environment_config_service,
                "AUTOTEST_CONFIG_PATH",
                config_path,
            ), patch.object(environment_config_service, "SECRET_RESOLVER", resolver):
                config = environment_config_service.get_autotest_config()
                masked = environment_config_service.mask_api_keys(config)

        self.assertEqual("verify-secret", config["verify_model"]["api_key"])
        self.assertNotIn("api_key", masked["verify_model"])
        self.assertTrue(masked["verify_model"]["api_key_configured"])

    def test_blank_verify_model_api_key_does_not_clear_secret(self):
        incoming = {
            "verify_model": {
                "name": "verify-model",
                "base_url": "https://example.test/v1",
                "api_key": "",
                "api_key_env": "AUTOTEST_VERIFY_MODEL_API_KEY",
            }
        }

        result = environment_config_service.merge_preserving_blank_api_keys(incoming)

        self.assertNotIn("api_key", result["verify_model"])

    def test_relative_tool_paths_are_resolved_from_project_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = root / "runtime.yaml"
            config_path.write_text(
                "tools:\n  hdc_path: tools/hdc\n  deveco_path: tools/DevEco-Studio.app\n",
                encoding="utf-8",
            )
            with patch.object(environment_config_service, "RUNTIME_CONFIG_PATH", config_path), patch.object(
                environment_config_service, "PROJECT_ROOT", root
            ):
                config = environment_config_service.get_runtime_config()

        self.assertEqual(str((root / "tools/hdc").resolve()), config["tools"]["hdc_path"])
        self.assertEqual(str((root / "tools/DevEco-Studio.app").resolve()), config["tools"]["deveco_path"])

    def test_foreign_windows_benchmark_paths_fall_back_to_current_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = root / "runtime.yaml"
            config_path.write_text(
                "kmp_benchmark:\n"
                "  suite_path: 'D:\\\\code\\\\suite.yaml'\n"
                "  workspace_root: 'D:\\\\code\\\\runs'\n",
                encoding="utf-8",
            )
            with patch.object(environment_config_service, "RUNTIME_CONFIG_PATH", config_path):
                config = environment_config_service.get_runtime_config()

        self.assertEqual(
            environment_config_service.DEFAULT_RUNTIME_CONFIG["kmp_benchmark"],
            config["kmp_benchmark"],
        )

    def test_ui_multimodal_capability_uses_visual_alignment_model(self):
        configured = {
            "ui_visual_alignment": {
                "multimodal_model": {
                    "enabled": True,
                    "name": "vision-model",
                    "base_url": "https://example.test/v1",
                    "api_key": "secret",
                }
            }
        }
        with patch.object(
            environment_config_service,
            "get_runtime_config",
            return_value=configured,
        ):
            ready, detail = (
                environment_config_service.get_platform_capability_status(
                    "ui-multimodal-model"
                )
            )

        self.assertTrue(ready)
        self.assertIn("UI visual alignment model", detail)

    def test_ui_multimodal_capability_explains_missing_first_run_config(self):
        missing = {
            "ui_visual_alignment": {
                "multimodal_model": {
                    "enabled": True,
                    "name": "",
                    "base_url": "https://example.test/v1",
                }
            }
        }
        with patch.object(
            environment_config_service,
            "get_runtime_config",
            return_value=missing,
        ):
            ready, detail = (
                environment_config_service.get_platform_capability_status(
                    "ui-multimodal-model"
                )
            )

        self.assertFalse(ready)
        self.assertIn("环境配置", detail)
        self.assertIn("UI视觉对齐模型", detail)
        self.assertIn("仅生码与编译", detail)

    def test_ui_multimodal_capability_is_not_ready_when_disabled(self):
        disabled = {
            "ui_visual_alignment": {
                "multimodal_model": {
                    "enabled": False,
                    "name": "vision-model",
                    "base_url": "https://example.test/v1",
                    "api_key": "secret",
                }
            }
        }
        with patch.object(
            environment_config_service,
            "get_runtime_config",
            return_value=disabled,
        ):
            ready, _detail = (
                environment_config_service.get_platform_capability_status(
                    "ui-multimodal-model"
                )
            )

        self.assertFalse(ready)


if __name__ == "__main__":
    unittest.main()
