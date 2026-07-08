from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import Pipeline, PipelineNode, TaskExecution
from routes.tasks import _build_task_artifacts


class TaskArtifactTests(unittest.TestCase):
    def test_validate_artifacts_include_canonical_validation_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            report_path = target_root / ".a2c" / "kmp-migration" / "reports" / "validation-report.md"
            gate_audit_path = target_root / ".a2c" / "kmp-migration" / "nodes" / "phase3" / "gate-audit.md"
            report_path.parent.mkdir(parents=True)
            gate_audit_path.parent.mkdir(parents=True)
            report_path.write_text("# validation\n", encoding="utf-8")
            gate_audit_path.write_text("# gate\n", encoding="utf-8")

            task = TaskExecution(
                id="task-test",
                pipeline=Pipeline(
                    nodes=[
                        PipelineNode(
                            id="validate",
                            name="代码验证",
                            description="",
                        )
                    ]
                ),
                android_project_path=str(target_root / "android"),
                target_project_path=str(target_root),
                started_at=datetime.now(),
            )

            artifacts = _build_task_artifacts(task)["artifacts"]["validate"]

        artifact_paths = {artifact["path"] for artifact in artifacts}
        self.assertIn(".a2c/kmp-migration/reports/validation-report.md", artifact_paths)
        self.assertIn(".a2c/kmp-migration/nodes/phase3/gate-audit.md", artifact_paths)

    def test_artifacts_prefer_task_private_a2c_over_shared_target_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            shared_report = target_root / ".a2c" / "kmp-migration" / "reports" / "validation-report.md"
            private_report = (
                target_root
                / "test_pipeline_outputs"
                / "task-a"
                / ".a2c"
                / "kmp-migration"
                / "reports"
                / "validation-report.md"
            )
            shared_report.parent.mkdir(parents=True)
            private_report.parent.mkdir(parents=True)
            shared_report.write_text("# shared stale validation\n", encoding="utf-8")
            private_report.write_text("# task private validation\n", encoding="utf-8")

            task = TaskExecution(
                id="task-a",
                pipeline=Pipeline(
                    nodes=[
                        PipelineNode(
                            id="validate",
                            name="代码验证",
                            description="",
                        )
                    ]
                ),
                android_project_path=str(target_root / "android"),
                target_project_path=str(target_root),
                assets_output_path=str(target_root / "test_pipeline_outputs" / "task-a"),
                started_at=datetime.now(),
            )

            artifacts = _build_task_artifacts(task)["artifacts"]["validate"]

        artifact_paths = [artifact["path"] for artifact in artifacts]
        self.assertIn("test_pipeline_outputs/task-a/.a2c/kmp-migration/reports/validation-report.md", artifact_paths)
        self.assertNotIn(".a2c/kmp-migration/reports/validation-report.md", artifact_paths)


if __name__ == "__main__":
    unittest.main()
