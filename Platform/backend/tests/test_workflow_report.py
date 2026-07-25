"""Contract tests for the workflow-agnostic command report node."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
REPORT_SCRIPT = REPOSITORY_ROOT / "scripts" / "write_workflow_report.py"


class TestWorkflowReportCommand(unittest.TestCase):
    def test_collects_declared_node_outputs_into_relative_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            task_dir = Path(temporary)
            source = task_dir / "nodes" / "analyze" / "outputs" / "result.json"
            source.parent.mkdir(parents=True)
            source.write_text('{"conclusion": "passed"}\n', encoding="utf-8")

            result = subprocess.run(
                [
                    sys.executable,
                    str(REPORT_SCRIPT),
                    "--task-dir",
                    str(task_dir),
                    "--node-id",
                    "report",
                    "--output",
                    "nodes/report/outputs/result.json",
                ],
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual("", result.stderr)
            self.assertEqual(0, result.returncode)
            report = json.loads(
                (task_dir / "nodes/report/outputs/result.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual("report", report["nodeId"])
            self.assertEqual(
                "nodes/analyze/outputs/result.json",
                report["artifacts"][0]["path"],
            )
            self.assertTrue(report["artifacts"][0]["jsonValid"])

    def test_rejects_output_outside_task_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            task_dir = Path(temporary) / "task"
            task_dir.mkdir()
            result = subprocess.run(
                [
                    sys.executable,
                    str(REPORT_SCRIPT),
                    "--task-dir",
                    str(task_dir),
                    "--node-id",
                    "report",
                    "--output",
                    "../escaped.json",
                ],
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(0, result.returncode)
            self.assertFalse((task_dir.parent / "escaped.json").exists())


if __name__ == "__main__":
    unittest.main()
