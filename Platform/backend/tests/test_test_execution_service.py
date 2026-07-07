from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.test_execution_service import resolve_autotest_python


class TestExecutionServicePythonTests(unittest.TestCase):
    def test_resolve_autotest_python_prefers_local_venv(self):
        with tempfile.TemporaryDirectory() as tmp:
            autotest_dir = Path(tmp) / "AutoTestAgent-master"
            venv_python = autotest_dir / ".venv" / "bin" / "python"
            venv_python.parent.mkdir(parents=True)
            venv_python.write_text("#!/usr/bin/env python\n", encoding="utf-8")

            self.assertEqual(venv_python, resolve_autotest_python(autotest_dir))

    def test_resolve_autotest_python_falls_back_to_current_interpreter(self):
        with tempfile.TemporaryDirectory() as tmp:
            autotest_dir = Path(tmp) / "AutoTestAgent-master"
            autotest_dir.mkdir()

            self.assertEqual(Path(sys.executable), resolve_autotest_python(autotest_dir))


if __name__ == "__main__":
    unittest.main()
