from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.node_boundary_service import NodeBoundaryService


class NodeBoundaryServiceTests(unittest.TestCase):
    def test_detects_source_changes_but_ignores_build_and_task_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "composeApp/src/commonMain/kotlin/App.kt"
            source.parent.mkdir(parents=True)
            source.write_text("before", encoding="utf-8")
            service = NodeBoundaryService()
            before = service.snapshot_target_sources(root)

            source.write_text("after", encoding="utf-8")
            created = root / "harmonyApp/entry/src/main/ets/New.ets"
            created.parent.mkdir(parents=True)
            created.write_text("new", encoding="utf-8")
            build = root / "composeApp/build/generated.kt"
            build.parent.mkdir(parents=True)
            build.write_text("ignored", encoding="utf-8")
            output = root / "test_pipeline_outputs/task/source_analysis/report.md"
            output.parent.mkdir(parents=True)
            output.write_text("ignored", encoding="utf-8")

            changed = service.changed_files(before, service.snapshot_target_sources(root))

        self.assertEqual(
            [
                "composeApp/src/commonMain/kotlin/App.kt",
                "harmonyApp/entry/src/main/ets/New.ets",
            ],
            changed,
        )

    def test_detects_deleted_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "composeApp/src/commonMain/kotlin/App.kt"
            source.parent.mkdir(parents=True)
            source.write_text("before", encoding="utf-8")
            service = NodeBoundaryService()
            before = service.snapshot_target_sources(root)
            source.unlink()
            changed = service.changed_files(before, service.snapshot_target_sources(root))
        self.assertEqual(["composeApp/src/commonMain/kotlin/App.kt"], changed)

    def test_detects_forbidden_analysis_commands(self):
        service = NodeBoundaryService()
        self.assertEqual("gradle-build", service.forbidden_analysis_command("./gradlew :composeApp:assembleDebug"))
        self.assertEqual("ohpm", service.forbidden_analysis_command("ohpm install --all"))
        self.assertEqual("hvigor", service.forbidden_analysis_command("hvigorw assembleHap"))
        self.assertIsNone(service.forbidden_analysis_command("find composeApp/src -name '*.kt'"))


if __name__ == "__main__":
    unittest.main()
