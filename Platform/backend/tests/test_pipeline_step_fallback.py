from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import PipelineNode
from services.pipeline_service import PipelineService


class PipelineStepFallbackTests(unittest.TestCase):
    def test_infers_incremental_migration_from_natural_language_step(self):
        migrate_node = PipelineNode(
            id="incremental-migrate",
            name="增量迁移实现",
            skill="android-to-kmp-migrator-team",
            description="",
        )
        skill_to_node = {
            migrate_node.id: migrate_node,
            migrate_node.skill: migrate_node,
        }

        inferred = PipelineService._infer_natural_language_step_node(
            "  │ Step 3 — incremental migration. First I need to inspect target files.",
            skill_to_node,
        )

        self.assertIs(migrate_node, inferred)

    def test_uses_last_step_when_line_mentions_previous_and_next_steps(self):
        validate_node = PipelineNode(
            id="validate",
            name="代码验证",
            skill="kmp-test-validator-team",
            description="",
        )
        skill_to_node = {
            validate_node.id: validate_node,
            validate_node.skill: validate_node,
        }

        inferred = PipelineService._infer_natural_language_step_node(
            "  │ Tests compile cleanly. Step 3 migration is complete. Now Step 4 — scoped validation.",
            skill_to_node,
        )

        self.assertIs(validate_node, inferred)

    def test_does_not_infer_from_generic_step_progress_line(self):
        migrate_node = PipelineNode(
            id="incremental-migrate",
            name="增量迁移实现",
            skill="android-to-kmp-migrator-team",
            description="",
        )

        inferred = PipelineService._infer_natural_language_step_node(
            "[19:43:03] ▶ Starting step...",
            {migrate_node.id: migrate_node, migrate_node.skill: migrate_node},
        )

        self.assertIsNone(inferred)


if __name__ == "__main__":
    unittest.main()
