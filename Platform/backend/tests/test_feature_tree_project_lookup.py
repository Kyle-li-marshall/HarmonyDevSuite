from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from routes import tasks


class FeatureTreeProjectLookupTests(unittest.TestCase):
    def test_lookup_only_scans_known_task_artifact_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            outputs = project / "test_pipeline_outputs"
            expected = outputs / "task-new" / "source_analysis" / "feature_tree.json"
            expected.parent.mkdir(parents=True)
            expected.write_text('{"app": "expected"}', encoding="utf-8")

            workspace = outputs / "task-old" / "agent_workspace"
            workspace.mkdir(parents=True)
            (workspace / "target_project").symlink_to(project, target_is_directory=True)

            found = tasks._find_latest_feature_tree(outputs, ["feature_tree.json"])

            self.assertEqual(found, expected)


if __name__ == "__main__":
    unittest.main()
