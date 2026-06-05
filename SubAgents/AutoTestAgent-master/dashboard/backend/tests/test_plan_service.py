"""
PlanService 单元测试

测试批量计划管理服务的核心方法：CRUD 和加载。
"""

import json
import os
import shutil
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from unittest.mock import patch
from pathlib import Path

from services.plan_service import PlanService
from models.batch_models import BatchPlanRequest


class TestPlanServiceSavePlan(unittest.TestCase):
    """测试 save_plan 方法：将计划数据持久化到 JSON 文件"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_save_plan_creates_file(self):
        """保存计划后，JSON 文件应存在且内容正确"""
        with patch("services.plan_service.PLANS_DIR", self.tmp_path):
            service = PlanService({})
            data = {"plan_id": "p001", "category": "smoke", "testcases_path": "/path"}
            service.save_plan("p001", data)

            saved = self.tmp_path / "p001.json"
            self.assertTrue(saved.exists())
            with open(saved, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            self.assertEqual(loaded["plan_id"], "p001")
            self.assertEqual(loaded["category"], "smoke")


class TestPlanServiceLoadAllPlans(unittest.TestCase):
    """测试 load_all_plans 方法：从磁盘加载所有计划到内存"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_load_all_plans_from_disk(self):
        """磁盘上有多个计划 JSON 文件时，应全部加载"""
        for pid in ["p001", "p002", "p003"]:
            with open(self.tmp_path / f"{pid}.json", "w", encoding="utf-8") as f:
                json.dump({"plan_id": pid, "category": f"cat_{pid}"}, f)

        store = {}
        with patch("services.plan_service.PLANS_DIR", self.tmp_path):
            service = PlanService(store)
            service.load_all_plans()

        self.assertEqual(len(store), 3)
        self.assertIn("p001", store)
        self.assertEqual(store["p002"]["category"], "cat_p002")

    def test_load_all_plans_skips_invalid(self):
        """损坏的 JSON 文件应被跳过"""
        (self.tmp_path / "good.json").write_text(
            json.dumps({"plan_id": "good"}), encoding="utf-8"
        )
        (self.tmp_path / "bad.json").write_text("{broken", encoding="utf-8")

        store = {}
        with patch("services.plan_service.PLANS_DIR", self.tmp_path):
            service = PlanService(store)
            service.load_all_plans()

        self.assertEqual(len(store), 1)
        self.assertIn("good", store)


class TestPlanServiceCreatePlan(unittest.TestCase):
    """测试 create_plan 方法：创建计划并持久化"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_create_plan_success(self):
        """正常创建计划，应返回 BatchPlan 对象并存入 store"""
        store = {}
        request = BatchPlanRequest(
            category="regression",
            testcases_path="/testcases/reg.jsonl",
        )

        with patch("services.plan_service.PLANS_DIR", self.tmp_path):
            service = PlanService(store)
            result = service.create_plan(request)

        self.assertEqual(result.category, "regression")
        self.assertEqual(result.testcases_path, "/testcases/reg.jsonl")
        self.assertIn(result.plan_id, store)
        self.assertTrue((self.tmp_path / f"{result.plan_id}.json").exists())

    def test_create_plan_generates_unique_ids(self):
        """连续创建的计划应有不同的 plan_id"""
        store = {}
        req1 = BatchPlanRequest(category="cat1", testcases_path="/p1")
        req2 = BatchPlanRequest(category="cat2", testcases_path="/p2")

        with patch("services.plan_service.PLANS_DIR", self.tmp_path):
            service = PlanService(store)
            r1 = service.create_plan(req1)
            # 避免毫秒级时间戳冲突导致 plan_id 相同
            time.sleep(0.01)
            r2 = service.create_plan(req2)

        self.assertNotEqual(r1.plan_id, r2.plan_id)
        self.assertEqual(len(store), 2)


class TestPlanServiceGetPlan(unittest.TestCase):
    """测试 get_plan 方法：按 ID 查询计划"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_get_existing_plan(self):
        """查询已存在的计划应返回数据"""
        store = {"p001": {"plan_id": "p001", "category": "smoke"}}
        with patch("services.plan_service.PLANS_DIR", self.tmp_path):
            service = PlanService(store)
            result = service.get_plan("p001")

        self.assertEqual(result["plan_id"], "p001")

    def test_get_nonexistent_plan_returns_none(self):
        """查询不存在的计划应返回 None"""
        with patch("services.plan_service.PLANS_DIR", self.tmp_path):
            service = PlanService({})
            self.assertIsNone(service.get_plan("nonexistent"))


class TestPlanServiceDeletePlan(unittest.TestCase):
    """测试 delete_plan 方法：删除计划及其文件"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_delete_existing_plan(self):
        """删除已有计划，应从 store 和磁盘同时移除"""
        store = {"p001": {"plan_id": "p001", "category": "smoke"}}
        plan_file = self.tmp_path / "p001.json"
        plan_file.write_text("{}", encoding="utf-8")

        with patch("services.plan_service.PLANS_DIR", self.tmp_path):
            service = PlanService(store)
            result = service.delete_plan("p001")

        self.assertTrue(result)
        self.assertNotIn("p001", store)
        self.assertFalse(plan_file.exists())

    def test_delete_nonexistent_plan_returns_false(self):
        """删除不存在的计划应返回 False"""
        with patch("services.plan_service.PLANS_DIR", self.tmp_path):
            service = PlanService({})
            self.assertFalse(service.delete_plan("nonexistent"))


if __name__ == "__main__":
    unittest.main()
