"""
TaskService 单元测试

测试任务管理服务的核心方法：CRUD、取消、批量删除、执行状态查询。
"""

import asyncio
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from unittest.mock import patch, AsyncMock
from pathlib import Path

from services.task_service import TaskService
from models.task_models import TaskRequest


class TestTaskServiceSaveTask(unittest.TestCase):
    """测试 save_task 方法：将任务数据持久化到 JSON 文件"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_save_task_creates_json_file(self):
        """保存任务后，对应 JSON 文件应存在且内容正确"""
        with patch("services.task_service.TASKS_DIR", self.tmp_path):
            service = TaskService({}, {}, {})
            data = {"task_id": "t001", "status": "pending", "task": "打开设置"}
            service.save_task("t001", data)

            saved_file = self.tmp_path / "t001.json"
            self.assertTrue(saved_file.exists())
            with open(saved_file, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            self.assertEqual(loaded["task_id"], "t001")
            self.assertEqual(loaded["status"], "pending")


class TestTaskServiceUpdateTask(unittest.TestCase):
    """测试 update_task 方法：合并更新任务字段并持久化"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_update_existing_task(self):
        """更新已有任务的字段，应正确合并并写入文件"""
        tasks = {"t001": {"task_id": "t001", "status": "pending", "task": "test"}}
        with patch("services.task_service.TASKS_DIR", self.tmp_path):
            service = TaskService(tasks, {}, {})
            # 先保存初始文件
            service.save_task("t001", tasks["t001"])
            service.update_task("t001", {"status": "running"})

            self.assertEqual(tasks["t001"]["status"], "running")
            self.assertIn("updated_at", tasks["t001"])

    def test_update_nonexistent_task_is_noop(self):
        """更新不存在的任务应静默忽略，不抛异常"""
        with patch("services.task_service.TASKS_DIR", self.tmp_path):
            service = TaskService({}, {}, {})
            service.update_task("nonexistent", {"status": "running"})


class TestTaskServiceLoadAllTasks(unittest.TestCase):
    """测试 load_all_tasks 方法：从磁盘加载所有任务到内存"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_load_all_tasks_from_disk(self):
        """磁盘上有多个任务 JSON 文件时，应全部加载到 store"""
        for tid in ["t001", "t002"]:
            with open(self.tmp_path / f"{tid}.json", "w", encoding="utf-8") as f:
                json.dump({"task_id": tid, "status": "completed"}, f)

        tasks_store = {}
        with patch("services.task_service.TASKS_DIR", self.tmp_path):
            service = TaskService(tasks_store, {}, {})
            service.load_all_tasks()

        self.assertEqual(len(tasks_store), 2)
        self.assertIn("t001", tasks_store)
        self.assertIn("t002", tasks_store)

    def test_load_all_tasks_skips_invalid_json(self):
        """损坏的 JSON 文件应被跳过，不影响其他文件加载"""
        with open(self.tmp_path / "good.json", "w", encoding="utf-8") as f:
            json.dump({"task_id": "good", "status": "ok"}, f)
        with open(self.tmp_path / "bad.json", "w", encoding="utf-8") as f:
            f.write("{invalid json")

        tasks_store = {}
        with patch("services.task_service.TASKS_DIR", self.tmp_path):
            service = TaskService(tasks_store, {}, {})
            service.load_all_tasks()

        self.assertEqual(len(tasks_store), 1)
        self.assertIn("good", tasks_store)


class TestTaskServiceCancelTask(unittest.TestCase):
    """测试 cancel_task 方法：取消正在运行的任务"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_cancel_running_task(self):
        """取消运行中的任务，状态应变为 cancelled"""
        async def _run():
            tasks = {"t001": {"task_id": "t001", "status": "running", "task": "test"}}

            async def dummy_coro():
                await asyncio.sleep(100)

            bg_task = asyncio.create_task(dummy_coro())
            running = {"t001": bg_task}

            with patch("services.task_service.TASKS_DIR", self.tmp_path), \
                 patch("services.task_service.notify_clients", new_callable=AsyncMock):
                service = TaskService(tasks, running, {})
                service.save_task("t001", tasks["t001"])
                result = await service.cancel_task("t001")

            self.assertEqual(result["message"], "Task cancelled")
            self.assertEqual(tasks["t001"]["status"], "cancelled")
            self.assertEqual(tasks["t001"]["result"], "cancelled")

        asyncio.run(_run())

    def test_cancel_nonexistent_task_raises(self):
        """取消不存在的任务应抛出 ValueError"""
        async def _run():
            with patch("services.task_service.TASKS_DIR", self.tmp_path):
                service = TaskService({}, {}, {})
                with self.assertRaisesRegex(ValueError, "Task not found"):
                    await service.cancel_task("nonexistent")

        asyncio.run(_run())

    def test_cancel_completed_task_raises(self):
        """取消已完成的任务应抛出 ValueError"""
        async def _run():
            tasks = {"t001": {"task_id": "t001", "status": "completed", "task": "test"}}
            with patch("services.task_service.TASKS_DIR", self.tmp_path):
                service = TaskService(tasks, {}, {})
                with self.assertRaisesRegex(ValueError, "Task is not running"):
                    await service.cancel_task("t001")

        asyncio.run(_run())


class TestTaskServiceDeleteTask(unittest.TestCase):
    """测试 delete_task 方法：删除任务及其文件"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_delete_existing_task(self):
        """删除已有任务，应从 store 和磁盘同时移除"""
        async def _run():
            tasks = {"t001": {"task_id": "t001", "status": "completed", "task": "test"}}
            task_file = self.tmp_path / "t001.json"
            task_file.write_text("{}", encoding="utf-8")

            with patch("services.task_service.TASKS_DIR", self.tmp_path):
                service = TaskService(tasks, {}, {})
                result = await service.delete_task("t001")

            self.assertEqual(result["message"], "Task deleted")
            self.assertNotIn("t001", tasks)
            self.assertFalse(task_file.exists())

        asyncio.run(_run())

    def test_delete_nonexistent_task_raises(self):
        """删除不存在的任务应抛出 ValueError"""
        async def _run():
            with patch("services.task_service.TASKS_DIR", self.tmp_path):
                service = TaskService({}, {}, {})
                with self.assertRaisesRegex(ValueError, "Task not found"):
                    await service.delete_task("nonexistent")

        asyncio.run(_run())


class TestTaskServiceBatchDelete(unittest.TestCase):
    """测试 batch_delete_tasks 方法：批量删除多个任务"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_batch_delete_multiple_tasks(self):
        """批量删除多个存在的任务，应全部移除"""
        async def _run():
            tasks = {
                "t001": {"task_id": "t001", "status": "completed"},
                "t002": {"task_id": "t002", "status": "completed"},
                "t003": {"task_id": "t003", "status": "running"},
            }
            for tid in ["t001", "t002"]:
                (self.tmp_path / f"{tid}.json").write_text("{}", encoding="utf-8")

            with patch("services.task_service.TASKS_DIR", self.tmp_path):
                service = TaskService(tasks, {}, {})
                result = await service.batch_delete_tasks(["t001", "t002"])

            self.assertEqual(set(result["deleted"]), {"t001", "t002"})
            self.assertIn("t003", tasks)

        asyncio.run(_run())

    def test_batch_delete_skips_nonexistent(self):
        """批量删除时跳过不存在的任务，只返回实际删除的"""
        async def _run():
            tasks = {"t001": {"task_id": "t001", "status": "completed"}}
            (self.tmp_path / "t001.json").write_text("{}", encoding="utf-8")

            with patch("services.task_service.TASKS_DIR", self.tmp_path):
                service = TaskService(tasks, {}, {})
                result = await service.batch_delete_tasks(["t001", "nonexistent"])

            self.assertEqual(result["deleted"], ["t001"])

        asyncio.run(_run())


class TestTaskServiceGetPlanExecutionStatus(unittest.TestCase):
    """测试 get_plan_execution_status 方法：聚合计划关联任务的执行结果"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_returns_none_when_no_matching_tasks(self):
        """没有关联任务时返回 None"""
        tasks = {"t001": {"task_id": "t001", "source_plans": ["plan_other"]}}
        with patch("services.task_service.TASKS_DIR", self.tmp_path):
            service = TaskService(tasks, {}, {})
            result = service.get_plan_execution_status("plan_001")
        self.assertIsNone(result)

    def test_aggregates_results_from_jsonl(self):
        """从关联任务的 task_results.jsonl 聚合统计数据"""
        task_dir = self.tmp_path / "t001"
        task_dir.mkdir()
        jsonl_file = task_dir / "task_results.jsonl"
        results = [
            {"status": "PASS", "duration_seconds": 10.5, "start_time": "2026-01-01 10:00:00"},
            {"status": "FAIL", "duration_seconds": 5.2, "start_time": "2026-01-01 11:00:00"},
        ]
        with open(jsonl_file, "w", encoding="utf-8") as f:
            for r in results:
                json.dump(r, f)
                f.write("\n")

        tasks = {
            "t001": {
                "task_id": "t001",
                "source_plans": ["plan_001"],
                "task_dir": str(task_dir),
                "status": "completed",
            }
        }
        with patch("services.task_service.TASKS_DIR", self.tmp_path):
            service = TaskService(tasks, {}, {})
            result = service.get_plan_execution_status("plan_001")

        self.assertIsNotNone(result)
        self.assertEqual(result["total_runs"], 2)
        self.assertEqual(result["pass_count"], 1)
        self.assertEqual(result["fail_count"], 1)
        self.assertEqual(result["pass_rate"], 50.0)


class TestTaskServiceReadTaskResults(unittest.TestCase):
    """测试 read_task_results 方法：读取 jsonl 结果文件"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_read_results_from_valid_jsonl(self):
        """正常 jsonl 文件应返回结果列表"""
        task_dir = self.tmp_path / "t001"
        task_dir.mkdir()
        jsonl = task_dir / "task_results.jsonl"
        with open(jsonl, "w", encoding="utf-8") as f:
            json.dump({"status": "PASS", "exec_index": 1}, f)
            f.write("\n")

        with patch("services.task_service.TASKS_DIR", self.tmp_path):
            service = TaskService({}, {}, {})
            results = service.read_task_results({"task_dir": str(task_dir)})

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["status"], "PASS")

    def test_read_results_returns_empty_when_no_task_dir(self):
        """task_dir 为空时返回空列表"""
        with patch("services.task_service.TASKS_DIR", self.tmp_path):
            service = TaskService({}, {}, {})
            self.assertEqual(service.read_task_results({}), [])

    def test_read_results_returns_empty_when_file_missing(self):
        """task_dir 存在但无 jsonl 文件时返回空列表"""
        task_dir = self.tmp_path / "t001"
        task_dir.mkdir()
        with patch("services.task_service.TASKS_DIR", self.tmp_path):
            service = TaskService({}, {}, {})
            self.assertEqual(service.read_task_results({"task_dir": str(task_dir)}), [])


class TestRunTaskSynthesizeBatch(unittest.TestCase):
    """测试 run_task 统一执行路径：无 cases 时合成 1 个用例的批量任务"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_run_task_synthesizes_one_case_when_no_cases(self):
        """无 cases 时应合成包含 1 个用例的批量列表，然后调用 _run_batch"""
        async def _run():
            tasks = {
                "t001": {
                    "task_id": "t001",
                    "status": "pending",
                    "task": "打开微信应用",
                    "cases": None,
                }
            }
            with patch("services.task_service.TASKS_DIR", self.tmp_path), \
                 patch.object(TaskService, "_run_batch", new_callable=AsyncMock) as mock_batch:
                service = TaskService(tasks, {}, {})
                request = TaskRequest(task="打开微信应用", task_name="微信测试")
                await service.run_task("t001", request)

                mock_batch.assert_called_once()
                args = mock_batch.call_args
                assert args is not None
                synthesized_cases = args[0][2]
                self.assertEqual(len(synthesized_cases), 1)
                self.assertEqual(synthesized_cases[0]["case_name"], "微信测试")
                self.assertEqual(synthesized_cases[0]["test_steps"], "打开微信应用")
                self.assertEqual(synthesized_cases[0]["uuid"], "t001")

        asyncio.run(_run())

    def test_run_task_persists_synthesized_cases(self):
        """合成的 cases 应被保存到 task_data 中"""
        async def _run():
            tasks = {
                "t001": {
                    "task_id": "t001",
                    "status": "pending",
                    "task": "打开设置",
                    "cases": None,
                }
            }
            with patch("services.task_service.TASKS_DIR", self.tmp_path), \
                 patch.object(TaskService, "_run_batch", new_callable=AsyncMock):
                service = TaskService(tasks, {}, {})
                request = TaskRequest(task="打开设置", task_name="设置测试")
                await service.run_task("t001", request)

                self.assertIsNotNone(tasks["t001"]["cases"])
                self.assertEqual(len(tasks["t001"]["cases"]), 1)

        asyncio.run(_run())

    def test_run_task_uses_default_name_when_no_task_name(self):
        """无 task_name 时应使用默认名称 web_task_{task_id[:8]}"""
        async def _run():
            tasks = {
                "t001abcd": {
                    "task_id": "t001abcd",
                    "status": "pending",
                    "task": "测试任务",
                    "cases": None,
                }
            }
            with patch("services.task_service.TASKS_DIR", self.tmp_path), \
                 patch.object(TaskService, "_run_batch", new_callable=AsyncMock) as mock_batch:
                service = TaskService(tasks, {}, {})
                request = TaskRequest(task="测试任务")
                await service.run_task("t001abcd", request)

                synthesized_cases = mock_batch.call_args[0][2]
                self.assertEqual(synthesized_cases[0]["case_name"], "web_task_t001abcd")

        asyncio.run(_run())

    def test_run_task_does_not_synthesize_when_cases_exist(self):
        """已有 cases 时不应合成新用例，直接使用已有用例"""
        async def _run():
            existing_cases = [
                {"case_name": "用例1", "test_steps": "步骤1", "uuid": "u1"},
                {"case_name": "用例2", "test_steps": "步骤2", "uuid": "u2"},
            ]
            tasks = {
                "t001": {
                    "task_id": "t001",
                    "status": "pending",
                    "task": "批量任务",
                    "cases": existing_cases,
                }
            }
            with patch("services.task_service.TASKS_DIR", self.tmp_path), \
                 patch.object(TaskService, "_run_batch", new_callable=AsyncMock) as mock_batch:
                service = TaskService(tasks, {}, {})
                request = TaskRequest(task="批量任务")
                await service.run_task("t001", request)

                call_args = mock_batch.call_args
                passed_cases = call_args[0][2]
                self.assertEqual(len(passed_cases), 2)
                self.assertEqual(passed_cases[0]["case_name"], "用例1")

        asyncio.run(_run())

    def test_run_task_does_not_synthesize_when_cases_empty_list(self):
        """cases 为空列表时应合成 1 个用例"""
        async def _run():
            tasks = {
                "t001": {
                    "task_id": "t001",
                    "status": "pending",
                    "task": "空列表任务",
                    "cases": [],
                }
            }
            with patch("services.task_service.TASKS_DIR", self.tmp_path), \
                 patch.object(TaskService, "_run_batch", new_callable=AsyncMock) as mock_batch:
                service = TaskService(tasks, {}, {})
                request = TaskRequest(task="空列表任务", task_name="空列表测试")
                await service.run_task("t001", request)

                synthesized_cases = mock_batch.call_args[0][2]
                self.assertEqual(len(synthesized_cases), 1)

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
