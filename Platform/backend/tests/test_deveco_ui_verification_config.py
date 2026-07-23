from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import CodingAgentType
from services.agent_runner import AgentRunner


class DevEcoUiVerificationConfigTests(unittest.TestCase):
    def _runtime_config(self, **overrides):
        model = {
            "enabled": True,
            "name": "qwen3-vl-plus",
            "base_url": "https://example.invalid/v1",
            "api_key": "do-not-write-this-secret",
            "provider": "openai",
            "temperature": 0.2,
            "max_tokens": 8192,
        }
        model.update(overrides)
        return {"ui_visual_alignment": {"multimodal_model": model}}

    def test_merges_suite_model_without_writing_api_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = root / ".deveco/deveco.jsonc"
            config_path.parent.mkdir(parents=True)
            config_path.write_text(
                '''{
                  // Existing project settings must survive.
                  "mcp": {"local": {"enabled": true}},
                  "provider": {"existing": {"name": "Existing"}},
                }''',
                encoding="utf-8",
            )
            runner = AgentRunner(coding_agent_type=CodingAgentType.DEVECO_CODER)

            with patch("services.agent_runner.get_platform_config", return_value=self._runtime_config()):
                status, written_path = runner._sync_deveco_ui_verification_config(root)
                env = runner._agent_env()

            self.assertEqual("configured", status)
            self.assertEqual(config_path, written_path)
            config = json.loads(config_path.read_text(encoding="utf-8"))
            self.assertTrue(config["mcp"]["local"]["enabled"])
            self.assertIn("existing", config["provider"])
            suite_provider = config["provider"][runner.DEVECO_UI_PROVIDER_ID]
            self.assertEqual(
                f"{{env:{runner.DEVECO_UI_API_KEY_ENV}}}",
                suite_provider["options"]["apiKey"],
            )
            self.assertNotIn("do-not-write-this-secret", config_path.read_text(encoding="utf-8"))
            self.assertEqual("do-not-write-this-secret", env[runner.DEVECO_UI_API_KEY_ENV])
            self.assertEqual(
                "suite-ui-vision/qwen3-vl-plus",
                config["agent"]["ui_verification"]["model"],
            )
            self.assertEqual(
                ["text", "image"],
                suite_provider["models"]["qwen3-vl-plus"]["modalities"]["input"],
            )

    def test_disabled_config_removes_only_suite_managed_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = root / ".deveco/deveco.jsonc"
            config_path.parent.mkdir(parents=True)
            config_path.write_text(
                json.dumps({
                    "provider": {
                        "existing": {"name": "Existing"},
                        "suite-ui-vision": {"name": "Old Suite config"},
                    },
                    "agent": {
                        "build": {"mode": "primary"},
                        "ui_verification": {
                            "model": "suite-ui-vision/old-model",
                            "mode": "subagent",
                        },
                    },
                }),
                encoding="utf-8",
            )
            runner = AgentRunner(coding_agent_type=CodingAgentType.DEVECO_CODER)

            with patch(
                "services.agent_runner.get_platform_config",
                return_value=self._runtime_config(enabled=False),
            ):
                status, written_path = runner._sync_deveco_ui_verification_config(root)

            self.assertEqual("removed", status)
            self.assertEqual(config_path, written_path)
            config = json.loads(config_path.read_text(encoding="utf-8"))
            self.assertIn("existing", config["provider"])
            self.assertNotIn("suite-ui-vision", config["provider"])
            self.assertEqual({"mode": "primary"}, config["agent"]["build"])
            self.assertNotIn("ui_verification", config["agent"])

    def test_non_deveco_agent_does_not_create_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = AgentRunner(coding_agent_type=CodingAgentType.OPENCODE)

            with patch("services.agent_runner.get_platform_config", return_value=self._runtime_config()):
                status, written_path = runner._sync_deveco_ui_verification_config(root)

            self.assertEqual("skipped", status)
            self.assertIsNone(written_path)
            self.assertFalse((root / ".deveco/deveco.jsonc").exists())


if __name__ == "__main__":
    unittest.main()
