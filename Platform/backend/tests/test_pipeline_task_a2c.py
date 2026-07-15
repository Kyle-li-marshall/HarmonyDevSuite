from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import Pipeline, TaskExecution
from services.benchmark_score_service import BenchmarkScoreService
from services.pipeline_service import PipelineService


class PipelineTaskA2CTests(unittest.TestCase):
    def test_benchmark_prompt_override_uses_task_private_a2c_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_root = root / "target"
            output_root = target_root / "test_pipeline_outputs" / "task-a"
            task = TaskExecution(
                id="task-a",
                scenario_id="full-migration-android-to-kmp-benchmark",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(root / "android"),
                target_project_path=str(target_root),
                assets_output_path=str(output_root),
                custom_prompt="base prompt",
            )

            prompt = PipelineService(root / "data")._build_benchmark_prompt_override(task)

        private_root = f"{output_root}/.a2c/kmp-migration"
        shared_root = f"{target_root}/.a2c/kmp-migration"
        self.assertIn(f"Canonical KMP artifact root: {private_root}", prompt)
        self.assertIn(f"All `.a2c/kmp-migration` artifacts MUST be written under: {private_root}", prompt)
        self.assertNotIn(f"Canonical KMP artifact root: {shared_root}", prompt)
        self.assertIn(
            "reuse_existing, replace_with_foundation_library, wrap_with_expect_actual, "
            "accepted_fixture, out_of_scope, or blocked",
            prompt,
        )
        self.assertIn("behavior-preserving fixture", prompt)
        self.assertIn("allowedBy: scenario_contract", prompt)
        self.assertIn("replacementBoundary", prompt)
        self.assertIn("notEvaluatedChecks", prompt)
        self.assertIn(
            "must not replace the migrated UI with a primary technical unavailable/error screen",
            prompt,
        )

    def test_benchmark_score_reads_task_private_evidence_before_shared_a2c(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp) / "target"
            output_root = target_root / "test_pipeline_outputs" / "task-a"
            shared_matrix = target_root / ".a2c" / "kmp-migration" / "evaluation" / "ui_code_parity_matrix.json"
            private_matrix = output_root / ".a2c" / "kmp-migration" / "evaluation" / "ui_code_parity_matrix.json"
            shared_matrix.parent.mkdir(parents=True)
            private_matrix.parent.mkdir(parents=True)
            shared_matrix.write_text('{"summary":{"status":"fail"},"known_differences":[{}]}', encoding="utf-8")
            private_matrix.write_text('{"summary":{"status":"match"},"known_differences":[]}', encoding="utf-8")

            status, known_differences, path = BenchmarkScoreService()._ui_code_parity_status(
                target_root,
                [output_root / ".a2c" / "kmp-migration"],
            )

        self.assertEqual("match", status)
        self.assertEqual(0, known_differences)
        self.assertEqual(
            "test_pipeline_outputs/task-a/.a2c/kmp-migration/evaluation/ui_code_parity_matrix.json",
            path,
        )


if __name__ == "__main__":
    unittest.main()
