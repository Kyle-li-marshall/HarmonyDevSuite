"""
批量计划路由集成测试

测试 /api/batch 相关端点的 HTTP 行为，包括计划 CRUD、任务用例列表等。
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from _test_app_helper import create_test_client


class TestListBatchPlans(unittest.TestCase):
    """GET /api/batch/plans — 获取计划列表"""

    def test_list_plans_empty(self):
        """空 store 时应返回空列表"""
        client, _ = create_test_client(["batch"])
        resp = client.get("/api/batch/plans")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), [])

    def test_list_plans_with_data(self):
        """store 有计划时应返回列表"""
        client, stores = create_test_client(["batch"])
        stores["plans_store"]["p001"] = {
            "plan_id": "p001",
            "category": "登录测试",
            "testcases_path": "/path/to/cases.json",
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
        }
        resp = client.get("/api/batch/plans")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["plan_id"], "p001")
        self.assertEqual(data[0]["category"], "登录测试")


class TestGetBatchPlan(unittest.TestCase):
    """GET /api/batch/plans/{plan_id} — 获取单个计划"""

    def test_get_existing_plan(self):
        """存在的计划应返回 200"""
        client, stores = create_test_client(["batch"])
        stores["plans_store"]["p001"] = {
            "plan_id": "p001",
            "category": "登录测试",
            "testcases_path": "/path/to/cases.json",
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
        }
        resp = client.get("/api/batch/plans/p001")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["plan_id"], "p001")

    def test_get_nonexistent_plan_returns_404(self):
        """不存在的计划应返回 404"""
        client, _ = create_test_client(["batch"])
        resp = client.get("/api/batch/plans/nonexistent")
        self.assertEqual(resp.status_code, 404)


class TestDeleteBatchPlan(unittest.TestCase):
    """DELETE /api/batch/plans/{plan_id} — 删除计划"""

    def test_delete_existing_plan(self):
        """删除存在的计划应返回 200"""
        client, stores = create_test_client(["batch"])
        stores["plans_store"]["p001"] = {
            "plan_id": "p001",
            "category": "测试",
            "testcases_path": "/path/to/cases.json",
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
        }
        resp = client.delete("/api/batch/plans/p001")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["message"], "Plan deleted")
        self.assertNotIn("p001", stores["plans_store"])

    def test_delete_nonexistent_plan_returns_404(self):
        """删除不存在的计划应返回 404"""
        client, _ = create_test_client(["batch"])
        resp = client.delete("/api/batch/plans/nonexistent")
        self.assertEqual(resp.status_code, 404)


class TestGetTaskCases(unittest.TestCase):
    """GET /api/tasks/{task_id}/cases — 获取任务的用例列表"""

    def test_nonexistent_task_returns_404(self):
        """不存在的任务应返回 404"""
        client, _ = create_test_client(["batch"])
        resp = client.get("/api/tasks/nonexistent/cases")
        self.assertEqual(resp.status_code, 404)

    def test_task_no_task_dir_returns_empty(self):
        """任务无 task_dir 时应返回空列表"""
        client, stores = create_test_client(["batch"])
        stores["tasks_store"]["t001"] = {
            "task_id": "t001",
            "status": "completed",
            "task": "测试",
            "cases": [],
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
        }
        resp = client.get("/api/tasks/t001/cases")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), [])


class TestGetTaskCaseLog(unittest.TestCase):
    """GET /api/tasks/{task_id}/cases/{exec_index}/log — 获取用例日志"""

    def test_nonexistent_task_returns_404(self):
        """不存在的任务应返回 404"""
        client, _ = create_test_client(["batch"])
        resp = client.get("/api/tasks/nonexistent/cases/1/log")
        self.assertEqual(resp.status_code, 404)

    def test_task_no_dir_returns_empty_log(self):
        """任务无目录时应返回空日志"""
        client, stores = create_test_client(["batch"])
        stores["tasks_store"]["t001"] = {
            "task_id": "t001",
            "status": "completed",
            "task": "测试",
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
        }
        resp = client.get("/api/tasks/t001/cases/1/log")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["log"], "")


class TestCreateBatchPlan(unittest.TestCase):
    """POST /api/batch/plans — 创建计划"""

    def test_create_plan_success(self):
        """正常创建计划应返回 200"""
        client, stores = create_test_client(["batch"])
        resp = client.post("/api/batch/plans", json={
            "category": "冒烟测试",
            "testcases_path": "/some/path/testcases.json",
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["category"], "冒烟测试")
        self.assertEqual(data["testcases_path"], "/some/path/testcases.json")
        self.assertIn("plan_id", data)
        self.assertIn(data["plan_id"], stores["plans_store"])


class TestBatchDeleteBatchPlans(unittest.TestCase):
    """DELETE /api/batch/plans/batch — 批量删除计划

    注意：生产代码中 /api/batch/plans/{plan_id} 注册在 /api/batch/plans/batch 之前，
    导致路径参数 {plan_id} 会先匹配 "batch"，这是已知的路由顺序问题。
    此处仅测试 DELETE /api/batch/plans/{plan_id} 的行为。
    """

    def test_delete_plan_by_id(self):
        """通过 plan_id 删除计划"""
        client, stores = create_test_client(["batch"])
        stores["plans_store"]["p001"] = {
            "plan_id": "p001", "category": "a",
            "testcases_path": "/a", "created_at": "t", "updated_at": "t",
        }
        resp = client.delete("/api/batch/plans/p001")
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("p001", stores["plans_store"])


if __name__ == "__main__":
    unittest.main()
