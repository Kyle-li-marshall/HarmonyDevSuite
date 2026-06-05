"""API 录制服务单元测试"""

import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pathlib import Path
from services.api_record_service import ApiRecordService


class ApiRecordServiceTestBase(unittest.TestCase):

    def setUp(self):
        self.tmp_dir = Path(tempfile.mkdtemp())
        self.tasks_dir = self.tmp_dir / "tasks"
        self.tasks_dir.mkdir()

        self.service = ApiRecordService()
        self.service.find_db_path = lambda task_id, exec_index: self._find_db(task_id, exec_index)

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _create_task_with_db(self, task_id: str, exec_index: int, records: list[dict]):
        """Helper: create a task directory with api_records.db and sample records."""
        case_dir = self.tasks_dir / task_id / f"{exec_index:03d}_test_case"
        case_dir.mkdir(parents=True)

        db_path = case_dir / "api_records.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("""
            CREATE TABLE api_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT,
                step_number INTEGER,
                timestamp TEXT NOT NULL,
                model TEXT NOT NULL,
                source TEXT NOT NULL,
                is_stream INTEGER NOT NULL,
                request_params TEXT NOT NULL,
                response_data TEXT NOT NULL,
                duration_ms INTEGER NOT NULL,
                prompt_tokens INTEGER,
                completion_tokens INTEGER,
                total_tokens INTEGER,
                error TEXT,
                stream_complete INTEGER
            )
        """)

        for r in records:
            conn.execute("""
                INSERT INTO api_records (run_id, step_number, timestamp, model, source,
                    is_stream, request_params, response_data, duration_ms,
                    prompt_tokens, completion_tokens, total_tokens, error)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                r.get("run_id"),
                r.get("step_number"),
                r.get("timestamp", "2026-06-03T10:00:00"),
                r.get("model", "test-model"),
                r.get("source", "test"),
                1 if r.get("is_stream") else 0,
                json.dumps(r.get("request_params", {})),
                json.dumps(r.get("response_data", {})),
                r.get("duration_ms", 100),
                r.get("prompt_tokens"),
                r.get("completion_tokens"),
                r.get("total_tokens"),
                r.get("error"),
            ))

        conn.commit()
        conn.close()
        return db_path

    def _find_db(self, task_id, exec_index):
        """Find DB in the temp tasks directory."""
        task_dir = self.tasks_dir / task_id
        if not task_dir.exists():
            return None
        for d in sorted(task_dir.iterdir()):
            if d.is_dir():
                prefix = d.name.split("_")[0]
                if prefix.isdigit() and int(prefix) == exec_index:
                    db_files = list(d.rglob("api_records.db"))
                    return db_files[0] if db_files else None
        return None


class TestListRecords(ApiRecordServiceTestBase):

    def test_list_empty(self):
        """No DB found returns empty list."""
        result = self.service.list_records("nonexistent", 1)
        self.assertEqual(result["records"], [])
        self.assertEqual(result["total"], 0)

    def test_list_records(self):
        """List records from a valid DB."""
        self._create_task_with_db("task1", 1, [
            {"step_number": 1, "model": "qwen3.5-plus", "duration_ms": 1000},
            {"step_number": 2, "model": "qwen3.5-plus", "duration_ms": 2000},
        ])

        result = self.service.list_records("task1", 1)
        self.assertEqual(result["total"], 2)
        self.assertEqual(len(result["records"]), 2)
        self.assertEqual(result["records"][0]["step_number"], 1)
        self.assertEqual(result["records"][1]["step_number"], 2)

    def test_filter_by_step_number(self):
        """Filter records by step_number."""
        self._create_task_with_db("task1", 1, [
            {"step_number": 1, "model": "qwen3.5-plus"},
            {"step_number": 2, "model": "qwen3.5-plus"},
            {"step_number": 3, "model": "qwen3.5-plus"},
        ])

        result = self.service.list_records("task1", 1, step_number=2)
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["records"][0]["step_number"], 2)

    def test_pagination(self):
        """Pagination works correctly."""
        self._create_task_with_db("task1", 1, [
            {"step_number": i, "model": "qwen3.5-plus"} for i in range(1, 11)
        ])

        result = self.service.list_records("task1", 1, page=1, page_size=3)
        self.assertEqual(result["total"], 10)
        self.assertEqual(len(result["records"]), 3)

        result = self.service.list_records("task1", 1, page=2, page_size=3)
        self.assertEqual(len(result["records"]), 3)
        self.assertEqual(result["records"][0]["step_number"], 4)


class TestGetRecordDetail(ApiRecordServiceTestBase):

    def test_get_detail(self):
        """Get full record detail."""
        self._create_task_with_db("task1", 1, [
            {
                "step_number": 1,
                "model": "qwen3.5-plus",
                "request_params": {"messages": [{"role": "user", "content": "hello"}]},
                "response_data": {"choices": [{"message": {"content": "hi"}}]},
            },
        ])

        detail = self.service.get_record_detail("task1", 1, 1)
        self.assertIsNotNone(detail)
        self.assertEqual(detail.model, "qwen3.5-plus")
        self.assertEqual(detail.request_params["messages"][0]["content"], "hello")
        self.assertEqual(detail.response_data["choices"][0]["message"]["content"], "hi")

    def test_get_detail_not_found(self):
        """Return None for nonexistent record."""
        self._create_task_with_db("task1", 1, [
            {"step_number": 1, "model": "qwen3.5-plus"},
        ])

        detail = self.service.get_record_detail("task1", 1, 999)
        self.assertIsNone(detail)

    def test_get_detail_no_db(self):
        """Return None when DB doesn't exist."""
        detail = self.service.get_record_detail("nonexistent", 1, 1)
        self.assertIsNone(detail)


if __name__ == "__main__":
    unittest.main()
