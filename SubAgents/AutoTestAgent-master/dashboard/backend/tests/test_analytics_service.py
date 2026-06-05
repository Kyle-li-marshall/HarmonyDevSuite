"""
AnalyticsService 单元测试

测试数据分析服务的核心方法：错误聚合、分析概览。
"""

import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pathlib import Path

from services.analytics_service import AnalyticsService


class TestAnalyticsServiceGetErrorAggregation(unittest.TestCase):
    """测试 get_error_aggregation 方法：聚合计划与任务中的失败信息"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_empty_stores_returns_zero(self):
        """空 store 应返回零失败"""
        service = AnalyticsService()
        result = service.get_error_aggregation({}, {})

        self.assertEqual(result["total_failures"], 0)
        self.assertEqual(result["error_groups"], 0)
        self.assertEqual(result["errors"], [])

    def test_aggregates_plan_failures(self):
        """从计划的 task_results.jsonl 中聚合失败用例"""
        task_dir = self.tmp_path / "plan_task"
        task_dir.mkdir()
        jsonl = task_dir / "task_results.jsonl"
        results = [
            {"status": "FAIL", "reason": "超时：操作未在指定时间内完成", "case_name": "case1", "start_time": "2026-01-01 10:00:00"},
            {"status": "FAIL", "reason": "超时：页面加载失败", "case_name": "case2", "start_time": "2026-01-01 11:00:00"},
            {"status": "PASS", "reason": "", "case_name": "case3", "start_time": "2026-01-01 12:00:00"},
        ]
        with open(jsonl, "w", encoding="utf-8") as f:
            for r in results:
                json.dump(r, f)
                f.write("\n")

        plans = {"plan1": {"plan_id": "plan1", "task_dir": str(task_dir), "category": "smoke"}}
        service = AnalyticsService()
        result = service.get_error_aggregation(plans, {})

        self.assertEqual(result["total_failures"], 2)
        self.assertGreaterEqual(result["error_groups"], 1)

    def test_aggregates_single_task_failures(self):
        """从单任务 store 中聚合失败信息"""
        tasks = {
            "t001": {"task_id": "t001", "status": "failed", "task_name": "test1", "error_message": "连接超时", "created_at": "2026-01-01T10:00:00"},
            "t002": {"task_id": "t002", "status": "completed", "task_name": "test2"},
        }
        service = AnalyticsService()
        result = service.get_error_aggregation({}, tasks)

        self.assertEqual(result["total_failures"], 1)
        self.assertEqual(len(result["errors"]), 1)
        self.assertEqual(result["errors"][0]["count"], 1)

    def test_groups_same_errors_together(self):
        """相同错误原因应被聚合到同一组"""
        task_dir = self.tmp_path / "plan_task"
        task_dir.mkdir()
        jsonl = task_dir / "task_results.jsonl"
        for _ in range(3):
            json.dump({"status": "FAIL", "reason": "超时", "case_name": "c", "start_time": "2026-01-01 10:00:00"}, jsonl.open("a"))
            jsonl.open("a").write("\n")

        plans = {"p1": {"plan_id": "p1", "task_dir": str(task_dir)}}
        service = AnalyticsService()
        result = service.get_error_aggregation(plans, {})

        self.assertEqual(result["total_failures"], 3)
        self.assertEqual(result["errors"][0]["count"], 3)

    def test_skips_plans_without_task_dir(self):
        """没有 task_dir 的计划应被跳过"""
        plans = {"p1": {"plan_id": "p1"}}
        service = AnalyticsService()
        result = service.get_error_aggregation(plans, {})
        self.assertEqual(result["total_failures"], 0)


class TestAnalyticsServiceGetOverview(unittest.TestCase):
    """测试 get_analytics_overview 方法：统计任务与用例的全局概览"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_empty_stores(self):
        """空 store 应返回全零概览"""
        service = AnalyticsService()
        result = service.get_analytics_overview({}, {})

        self.assertEqual(result["total_tasks"], 0)
        self.assertEqual(result["total_cases_executed"], 0)
        self.assertEqual(result["pass_rate"], 0)

    def test_counts_task_statuses(self):
        """应正确统计已完成和失败的任务数"""
        tasks = {
            "t1": {"status": "completed"},
            "t2": {"status": "completed"},
            "t3": {"status": "failed"},
            "t4": {"status": "cancelled"},
            "t5": {"status": "running"},
        }
        service = AnalyticsService()
        result = service.get_analytics_overview({}, tasks)

        self.assertEqual(result["total_tasks"], 5)
        self.assertEqual(result["completed_tasks"], 2)
        self.assertEqual(result["failed_tasks"], 2)

    def test_counts_case_results_from_jsonl(self):
        """从计划的 jsonl 文件统计用例通过/失败数和通过率"""
        task_dir = self.tmp_path / "plan_task"
        task_dir.mkdir()
        jsonl = task_dir / "task_results.jsonl"
        results = [
            {"status": "PASS", "duration_seconds": 10.0},
            {"status": "PASS", "duration_seconds": 20.0},
            {"status": "FAIL", "duration_seconds": 5.0},
        ]
        with open(jsonl, "w", encoding="utf-8") as f:
            for r in results:
                json.dump(r, f)
                f.write("\n")

        plans = {"p1": {"plan_id": "p1", "task_dir": str(task_dir)}}
        service = AnalyticsService()
        result = service.get_analytics_overview(plans, {})

        self.assertEqual(result["total_cases_executed"], 3)
        self.assertEqual(result["total_pass"], 2)
        self.assertEqual(result["total_fail"], 1)
        self.assertEqual(result["pass_rate"], 66.7)
        self.assertEqual(result["avg_duration"], 11.7)

    def test_handles_missing_jsonl_gracefully(self):
        """task_dir 存在但无 jsonl 文件时不应报错"""
        task_dir = self.tmp_path / "empty_task"
        task_dir.mkdir()

        plans = {"p1": {"plan_id": "p1", "task_dir": str(task_dir)}}
        service = AnalyticsService()
        result = service.get_analytics_overview(plans, {})

        self.assertEqual(result["total_cases_executed"], 0)

    def test_avg_duration_excludes_zero(self):
        """平均时长应排除 duration_seconds 为 0 的记录"""
        task_dir = self.tmp_path / "plan_task"
        task_dir.mkdir()
        jsonl = task_dir / "task_results.jsonl"
        results = [
            {"status": "PASS", "duration_seconds": 0},
            {"status": "PASS", "duration_seconds": 30.0},
        ]
        with open(jsonl, "w", encoding="utf-8") as f:
            for r in results:
                json.dump(r, f)
                f.write("\n")

        plans = {"p1": {"plan_id": "p1", "task_dir": str(task_dir)}}
        service = AnalyticsService()
        result = service.get_analytics_overview(plans, {})

        self.assertEqual(result["avg_duration"], 30.0)


if __name__ == "__main__":
    unittest.main()
