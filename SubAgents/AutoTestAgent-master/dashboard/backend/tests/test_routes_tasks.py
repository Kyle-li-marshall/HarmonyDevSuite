"""
任务路由集成测试

测试 /api/tasks 相关端点的 HTTP 行为，包括 CRUD、日志、报告数据等。
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from _test_app_helper import create_test_client


class TestListTasks(unittest.TestCase):
    """GET /api/tasks — 获取任务列表"""

    def test_list_tasks_empty(self):
        """空 store 时应返回空列表"""
        client, stores = create_test_client(["tasks"])
        resp = client.get("/api/tasks")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), [])

    def test_list_tasks_with_data(self):
        """store 中有任务时应返回列表"""
        client, stores = create_test_client(["tasks"])
        stores["tasks_store"]["t001"] = {
            "task_id": "t001",
            "status": "pending",
            "task": "打开设置",
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
        }
        resp = client.get("/api/tasks")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["task_id"], "t001")


class TestGetTask(unittest.TestCase):
    """GET /api/tasks/{task_id} — 获取单个任务"""

    def test_get_existing_task(self):
        """存在的任务应返回 200"""
        client, stores = create_test_client(["tasks"])
        stores["tasks_store"]["t001"] = {
            "task_id": "t001",
            "status": "running",
            "task": "测试任务",
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
        }
        resp = client.get("/api/tasks/t001")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["task_id"], "t001")
        self.assertEqual(resp.json()["status"], "running")

    def test_get_nonexistent_task_returns_404(self):
        """不存在的任务应返回 404"""
        client, _ = create_test_client(["tasks"])
        resp = client.get("/api/tasks/nonexistent")
        self.assertEqual(resp.status_code, 404)


class TestDeleteTask(unittest.TestCase):
    """DELETE /api/tasks/{task_id} — 删除任务"""

    def test_delete_existing_task(self):
        """删除存在的任务应返回 200"""
        client, stores = create_test_client(["tasks"])
        stores["tasks_store"]["t001"] = {
            "task_id": "t001",
            "status": "completed",
            "task": "测试",
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
        }
        resp = client.delete("/api/tasks/t001")
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("t001", stores["tasks_store"])

    def test_delete_nonexistent_task_returns_404(self):
        """删除不存在的任务应返回 404"""
        client, _ = create_test_client(["tasks"])
        resp = client.delete("/api/tasks/nonexistent")
        self.assertEqual(resp.status_code, 404)


class TestGetTaskLog(unittest.TestCase):
    """GET /api/tasks/{task_id}/log — 获取任务日志"""

    def test_get_log_nonexistent_task_returns_404(self):
        """不存在的任务日志应返回 404"""
        client, _ = create_test_client(["tasks"])
        resp = client.get("/api/tasks/nonexistent/log")
        self.assertEqual(resp.status_code, 404)

    def test_get_log_no_report_dir(self):
        """任务无 report_dir 时应返回空日志"""
        client, stores = create_test_client(["tasks"])
        stores["tasks_store"]["t001"] = {
            "task_id": "t001",
            "status": "completed",
            "task": "测试",
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
        }
        resp = client.get("/api/tasks/t001/log")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["log"], "")


class TestGetTaskReportData(unittest.TestCase):
    """GET /api/tasks/{task_id}/report-data — 获取报告数据"""

    def test_report_data_nonexistent_task_returns_404(self):
        """不存在的任务应返回 404"""
        client, _ = create_test_client(["tasks"])
        resp = client.get("/api/tasks/nonexistent/report-data")
        self.assertEqual(resp.status_code, 404)

    def test_report_data_no_report_dir(self):
        """无报告目录时应返回 null"""
        client, stores = create_test_client(["tasks"])
        stores["tasks_store"]["t001"] = {
            "task_id": "t001",
            "status": "completed",
            "task": "测试",
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
        }
        resp = client.get("/api/tasks/t001/report-data")
        self.assertEqual(resp.status_code, 200)
        self.assertIsNone(resp.json())


class TestCasesExecutionStatus(unittest.TestCase):
    """GET /api/cases/execution-status — 获取用例执行状态"""

    def test_empty_store_returns_empty(self):
        """空 store 时应返回空字典"""
        client, _ = create_test_client(["tasks"])
        resp = client.get("/api/cases/execution-status")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {})


class TestPlanExecutionStatus(unittest.TestCase):
    """GET /api/plans/{plan_id}/execution-status — 获取计划执行状态"""

    def test_no_execution_data_returns_404(self):
        """无执行数据时应返回 404"""
        client, _ = create_test_client(["tasks"])
        resp = client.get("/api/plans/plan001/execution-status")
        self.assertEqual(resp.status_code, 404)


class TestBatchDeleteTasks(unittest.TestCase):
    """DELETE /api/tasks/batch — 批量删除任务"""

    def test_batch_delete_empty_list(self):
        """空列表应正常返回"""
        client, _ = create_test_client(["tasks"])
        resp = client.request(
            "DELETE",
            "/api/tasks/batch",
            json={"task_ids": []},
        )
        self.assertEqual(resp.status_code, 200)

    def test_batch_delete_existing_tasks(self):
        """批量删除存在的任务"""
        client, stores = create_test_client(["tasks"])
        stores["tasks_store"]["t001"] = {
            "task_id": "t001", "status": "completed", "task": "a",
            "created_at": "2026-01-01T00:00:00", "updated_at": "2026-01-01T00:00:00",
        }
        stores["tasks_store"]["t002"] = {
            "task_id": "t002", "status": "completed", "task": "b",
            "created_at": "2026-01-01T00:00:00", "updated_at": "2026-01-01T00:00:00",
        }
        resp = client.request(
            "DELETE",
            "/api/tasks/batch",
            json={"task_ids": ["t001", "t002"]},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("t001", stores["tasks_store"])
        self.assertNotIn("t002", stores["tasks_store"])


class TestResolveLeafReportDir(unittest.TestCase):
    """测试 _resolve_leaf_report_dir 辅助函数：解析新旧两种目录格式"""

    def setUp(self):
        import tempfile
        self.tmpdir = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_old_format_returns_directly_when_agent_log_exists(self):
        """旧格式：report_dir 本身含 agent.log，应直接返回"""
        import os
        from routes.tasks import _resolve_leaf_report_dir

        report_dir = os.path.join(self.tmpdir, "old_report")
        os.makedirs(report_dir)
        open(os.path.join(report_dir, "agent.log"), "w").close()

        result = _resolve_leaf_report_dir(report_dir)
        self.assertEqual(str(result), report_dir)

    def test_new_format_finds_case_subdir(self):
        """新格式：report_dir 是父目录，应找到第一个用例子目录的报告目录"""
        import os
        from routes.tasks import _resolve_leaf_report_dir

        parent_dir = os.path.join(self.tmpdir, "task_parent")
        os.makedirs(parent_dir)
        case_dir = os.path.join(parent_dir, "001_case_name")
        os.makedirs(case_dir)
        date_dir = os.path.join(case_dir, "2026-01-01")
        os.makedirs(date_dir)
        time_dir = os.path.join(date_dir, "10-30-00")
        os.makedirs(time_dir)
        open(os.path.join(time_dir, "agent.log"), "w").close()

        result = _resolve_leaf_report_dir(parent_dir)
        self.assertEqual(str(result), time_dir)

    def test_fallback_when_no_subdirs(self):
        """无子目录时应返回原始路径"""
        import os
        from routes.tasks import _resolve_leaf_report_dir

        empty_dir = os.path.join(self.tmpdir, "empty")
        os.makedirs(empty_dir)

        result = _resolve_leaf_report_dir(empty_dir)
        self.assertEqual(str(result), empty_dir)

    def test_skips_hidden_directories(self):
        """应跳过以 . 开头的隐藏目录"""
        import os
        from routes.tasks import _resolve_leaf_report_dir

        parent_dir = os.path.join(self.tmpdir, "parent_hidden")
        os.makedirs(parent_dir)
        hidden_dir = os.path.join(parent_dir, ".hidden")
        os.makedirs(hidden_dir)
        open(os.path.join(hidden_dir, "agent.log"), "w").close()

        result = _resolve_leaf_report_dir(parent_dir)
        self.assertEqual(str(result), parent_dir)


class TestSingleTaskDebugEndpoints(unittest.TestCase):
    """测试单任务通过批量端点访问时使用 exec_index=1"""

    def test_check_debug_session_with_exec_index_1(self):
        """单任务通过 /api/tasks/{id}/cases/1/debug/session 访问应正常工作"""
        client, stores = create_test_client(["debug"])
        import tempfile
        import json

        with tempfile.TemporaryDirectory() as tmpdir:
            task_dir = os.path.join(tmpdir, "task-single")
            os.makedirs(task_dir)
            case_dir = os.path.join(task_dir, "001_single_task")
            os.makedirs(case_dir)

            jsonl_path = os.path.join(task_dir, "task_results.jsonl")
            with open(jsonl_path, "w", encoding="utf-8") as f:
                f.write(json.dumps({
                    "exec_index": 1,
                    "report_dir": case_dir,
                    "case_name": "单任务用例",
                }) + "\n")

            stores["tasks_store"]["task-single"] = {
                "task_id": "task-single",
                "task_name": "单任务",
                "task_dir": task_dir,
                "cases": [{"case_name": "单任务用例", "test_steps": "测试步骤"}],
            }

            from unittest.mock import patch, MagicMock
            mock_ds = MagicMock()
            mock_ds.has_session_file = MagicMock(return_value=True)
            mock_ds.get_debug_session = MagicMock(return_value=None)

            with patch.dict(sys.modules, {"debug_session": mock_ds}):
                resp = client.get("/api/tasks/task-single/cases/1/debug/session")

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["has_session"])
        self.assertFalse(data["active"])

    def test_debug_session_key_format_for_single_task(self):
        """单任务的调试会话 key 应为 {task_id}_{exec_index} 格式"""
        client, stores = create_test_client(["debug"])
        import tempfile
        import json

        with tempfile.TemporaryDirectory() as tmpdir:
            task_dir = os.path.join(tmpdir, "task-single")
            os.makedirs(task_dir)
            case_dir = os.path.join(task_dir, "001_single_task")
            os.makedirs(case_dir)

            jsonl_path = os.path.join(task_dir, "task_results.jsonl")
            with open(jsonl_path, "w", encoding="utf-8") as f:
                f.write(json.dumps({
                    "exec_index": 1,
                    "report_dir": case_dir,
                    "case_name": "单任务用例",
                }) + "\n")

            stores["tasks_store"]["task-single"] = {
                "task_id": "task-single",
                "task_name": "单任务",
                "task_dir": task_dir,
                "cases": [{"case_name": "单任务用例", "test_steps": "测试步骤"}],
            }

            from unittest.mock import patch, MagicMock
            mock_ds = MagicMock()
            mock_ds.has_session_file = MagicMock(return_value=False)
            mock_ds.get_debug_session = MagicMock(return_value={"id": "session-1"})

            with patch.dict(sys.modules, {"debug_session": mock_ds}):
                resp = client.get("/api/tasks/task-single/cases/1/debug/session")

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["active"])
        mock_ds.get_debug_session.assert_called_with("task-single_1")


if __name__ == "__main__":
    unittest.main()
