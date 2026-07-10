from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.pipeline_service import PipelineService


class BilingualTestIntentTests(unittest.TestCase):
    def test_accepts_matching_chinese_and_english_intent_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            zh = root / "test_intents.json"
            en = root / "test_intents_en.json"
            base = {
                "independent_intents": [{"id": "search-1", "steps": ["搜索"]}],
                "setup_intents": [],
                "dependent_intents": [],
                "blocked_intents": [],
            }
            zh.write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
            base["independent_intents"][0]["steps"] = ["Search"]
            en.write_text(json.dumps(base), encoding="utf-8")

            ok, error = PipelineService._validate_bilingual_test_intents(zh, en)

        self.assertTrue(ok, error)

    def test_rejects_missing_or_mismatched_english_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            zh = root / "test_intents.json"
            en = root / "test_intents_en.json"
            zh.write_text(json.dumps({"independent_intents": [{"id": "search-1"}]}), encoding="utf-8")

            ok, error = PipelineService._validate_bilingual_test_intents(zh, en)
            self.assertFalse(ok)
            self.assertIn("test_intents_en.json", error)

            en.write_text(json.dumps({"independent_intents": [{"id": "other"}]}), encoding="utf-8")
            ok, error = PipelineService._validate_bilingual_test_intents(zh, en)
            self.assertFalse(ok)
            self.assertIn("IDs/grouping", error)


if __name__ == "__main__":
    unittest.main()
