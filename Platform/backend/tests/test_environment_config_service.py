from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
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


if __name__ == "__main__":
    unittest.main()
