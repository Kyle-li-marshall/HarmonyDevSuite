from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.intent_to_testcase import convert_intents_to_testcases, get_intents_summary


class IntentToTestcaseTests(unittest.TestCase):
    def test_summary_reads_intents_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            intents_path = Path(tmp) / "test_intents.json"
            intents_path.write_text(
                json.dumps(
                    {
                        "app_package_name": "com.example.demo",
                        "intents": [
                            {
                                "id": "TC001",
                                "domain": "订阅源",
                                "feature_path": "订阅源 > 显示已看",
                                "title": "打开显示已看过滤对话框",
                                "steps": ["点击眼睛图标"],
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            summary = get_intents_summary(intents_path)

        self.assertEqual(1, summary["statistics"]["total"])
        self.assertEqual(1, summary["statistics"]["independent"])
        self.assertEqual("订阅源", summary["domains"][0]["domain"])
        self.assertEqual("TC001", summary["domains"][0]["independent"][0]["id"])

    def test_convert_reads_intents_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            intents_path = Path(tmp) / "test_intents.json"
            testcases_path = Path(tmp) / "testcases.jsonl"
            intents_path.write_text(
                json.dumps(
                    {
                        "app_package_name": "com.example.demo",
                        "intents": [
                            {
                                "id": "TC001",
                                "feature_path": "订阅源 > 显示已看",
                                "title": "打开显示已看过滤对话框",
                                "steps": ["点击眼睛图标"],
                                "expected_result": "弹出过滤对话框",
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            stats = convert_intents_to_testcases(intents_path, testcases_path)
            lines = testcases_path.read_text(encoding="utf-8").splitlines()

        self.assertEqual({"total": 1, "independent": 1, "setup_dependent": 0, "skipped_blocked": 0}, stats)
        self.assertEqual(1, len(lines))
        testcase = json.loads(lines[0])
        self.assertEqual("TC001", testcase["uuid"])
        self.assertEqual("打开显示已看过滤对话框", testcase["case_name"])
        self.assertIn("未启动目标应用的情况下不要调用start_app进行启动应用", testcase["test_steps"])
        self.assertIn("在桌面寻找KMP Harmony名称启动应用", testcase["test_steps"])
        self.assertNotIn("不要按KMP Harmony名称查询或启动应用", testcase["test_steps"])

    def test_summary_and_convert_use_intent_id_field_for_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            intents_path = Path(tmp) / "test_intents.json"
            testcases_path = Path(tmp) / "testcases.jsonl"
            intents_path.write_text(
                json.dumps(
                    {
                        "app_package_name": "com.example.demo",
                        "intents": [
                            {
                                "intent_id": "TI-001",
                                "domain": "首页",
                                "feature_path": "首页 > A",
                                "title": "执行 A",
                                "steps": ["点击 A"],
                            },
                            {
                                "intent_id": "TI-002",
                                "domain": "首页",
                                "feature_path": "首页 > B",
                                "title": "执行 B",
                                "steps": ["点击 B"],
                            },
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            summary = get_intents_summary(intents_path)
            stats = convert_intents_to_testcases(intents_path, testcases_path, selected_ids=["TI-002"])
            lines = testcases_path.read_text(encoding="utf-8").splitlines()

        items = summary["domains"][0]["independent"]
        self.assertEqual(["TI-001", "TI-002"], [item["id"] for item in items])
        self.assertEqual({"total": 1, "independent": 1, "setup_dependent": 0, "skipped_blocked": 0}, stats)
        self.assertEqual(1, len(lines))
        self.assertEqual("TI-002", json.loads(lines[0])["uuid"])


if __name__ == "__main__":
    unittest.main()
