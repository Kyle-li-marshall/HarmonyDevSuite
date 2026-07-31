from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts/assemble_hometrans_specs.py"


class HomeTransSpecBundleTests(unittest.TestCase):
    def test_assembles_specs_in_stable_name_order(self):
        with tempfile.TemporaryDirectory() as temporary:
            task_dir = Path(temporary)
            spec_dir = task_dir / "nodes/spec-generate/outputs/specs"
            spec_dir.mkdir(parents=True)
            (spec_dir / "B.md").write_text("# B\n\n## 场景二\n", encoding="utf-8")
            (spec_dir / "a.md").write_text("# A\n\n## 场景一\n", encoding="utf-8")
            output = task_dir / "nodes/assemble-specs/outputs/migration-spec.md"

            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--task-dir",
                    str(task_dir),
                    "--spec-dir",
                    str(spec_dir.relative_to(task_dir)),
                    "--output",
                    str(output.relative_to(task_dir)),
                ],
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            content = output.read_text(encoding="utf-8")
            self.assertLess(content.index("source: a.md"), content.index("source: B.md"))
            self.assertIn("## 场景一", content)
            self.assertIn("## 场景二", content)

    def test_rejects_paths_outside_task_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            task_dir = root / "task"
            task_dir.mkdir()
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--task-dir",
                    str(task_dir),
                    "--spec-dir",
                    "../outside",
                    "--output",
                    "bundle.md",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(0, result.returncode)


if __name__ == "__main__":
    unittest.main()
