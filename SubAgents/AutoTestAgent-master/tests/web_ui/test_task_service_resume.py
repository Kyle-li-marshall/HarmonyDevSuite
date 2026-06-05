"""
TaskService 断点续执行和孤儿任务恢复单元测试

测试后端重启后的任务恢复功能
"""
import asyncio
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch, AsyncMock

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent / "dashboard" / "backend"
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(PROJECT_DIR))

from services.task_service import TaskService


class TestRunBatchWithStartIndex:
    """测试 _run_batch 的 start_index 参数"""
    
    @pytest.fixture
    def temp_dirs(self):
        """创建临时目录"""
        temp_dir = tempfile.mkdtemp()
        tasks_dir = Path(temp_dir) / "tasks"
        tasks_dir.mkdir(parents=True, exist_ok=True)
        
        yield {"tasks_dir": tasks_dir, "temp_dir": temp_dir}
        
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)
    
    @pytest.fixture
    def task_service(self, temp_dirs):
        """创建 TaskService 实例"""
        tasks_store = {}
        plans_store = {}
        running_tasks = {}
        
        with patch('services.task_service.TASKS_DIR', temp_dirs["tasks_dir"]):
            service = TaskService(tasks_store, running_tasks, plans_store)
            yield service
    
    @pytest.mark.asyncio
    async def test_run_batch_start_index_zero_backward_compat(self, task_service, temp_dirs):
        """测试 start_index=0 时行为与之前一致（向后兼容）"""
        task_id = "test_batch_001"
        task_data = {
            "task_id": task_id,
            "status": "pending",
            "task": "批量测试",
            "created_at": datetime.now().isoformat(),
        }
        task_service.tasks_store[task_id] = task_data
        
        cases = [
            {"case_name": "用例1", "test_steps": "步骤1", "uuid": "uuid1"},
            {"case_name": "用例2", "test_steps": "步骤2", "uuid": "uuid2"},
        ]
        
        # Mock single_agent_chat 和 _check_case_result
        with patch('AutoTest.single_agent.agent.single_agent_chat', new_callable=AsyncMock) as mock_agent:
            with patch('services.task_service._check_case_result', return_value=("PASS", "成功")):
                with patch('services.task_service.notify_clients', new_callable=AsyncMock):
                    with patch('services.task_service.config_manager') as mock_config:
                        mock_config.get_effective_config.return_value = MagicMock(
                            agent_mode="single", ip="127.0.0.1", port=8710, debug_mode="file"
                        )
                        
                        await task_service._run_batch(task_id, task_data, cases, start_index=0)
        
        # 验证所有用例都已执行
        assert mock_agent.call_count == 2
        assert task_data["status"] == "completed"
        assert task_data["pass_count"] == 2
        assert task_data["fail_count"] == 0
        assert task_data["completed_cases"] == 2
    
    @pytest.mark.asyncio
    async def test_run_batch_start_index_skips_completed_cases(self, task_service, temp_dirs):
        """测试 start_index>0 时跳过已完成的用例"""
        task_id = "test_batch_002"
        task_data = {
            "task_id": task_id,
            "status": "running",
            "task": "批量测试",
            "created_at": datetime.now().isoformat(),
            "pass_count": 1,
            "fail_count": 0,
            "total_cases": 3,
            "completed_cases": 1,
        }
        task_service.tasks_store[task_id] = task_data
        
        # 创建 task_dir 和已有的 jsonl
        task_dir = temp_dirs["tasks_dir"] / task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        task_data["task_dir"] = str(task_dir)
        
        jsonl_file = task_dir / "task_results.jsonl"
        with open(jsonl_file, "w", encoding="utf-8") as f:
            f.write(json.dumps({"exec_index": 1, "status": "PASS"}, ensure_ascii=False) + "\n")
        
        cases = [
            {"case_name": "用例1", "test_steps": "步骤1", "uuid": "uuid1"},
            {"case_name": "用例2", "test_steps": "步骤2", "uuid": "uuid2"},
            {"case_name": "用例3", "test_steps": "步骤3", "uuid": "uuid3"},
        ]
        
        # Mock single_agent_chat 和 _check_case_result
        with patch('AutoTest.single_agent.agent.single_agent_chat', new_callable=AsyncMock) as mock_agent:
            with patch('services.task_service._check_case_result', return_value=("PASS", "成功")):
                with patch('services.task_service.notify_clients', new_callable=AsyncMock):
                    with patch('services.task_service.config_manager') as mock_config:
                        mock_config.get_effective_config.return_value = MagicMock(
                            agent_mode="single", ip="127.0.0.1", port=8710, debug_mode="file"
                        )
                        
                        await task_service._run_batch(task_id, task_data, cases, start_index=1)
        
        # 验证只执行了第2和第3个用例（跳过了第1个）
        assert mock_agent.call_count == 2
        assert task_data["status"] == "completed"
        assert task_data["pass_count"] == 3  # 1 (已有) + 2 (新执行)
        assert task_data["fail_count"] == 0
        assert task_data["completed_cases"] == 3
    
    @pytest.mark.asyncio
    async def test_run_batch_start_index_preserves_jsonl(self, task_service, temp_dirs):
        """测试 start_index>0 时已完成用例的 jsonl 记录被保留"""
        task_id = "test_batch_003"
        task_data = {
            "task_id": task_id,
            "status": "running",
            "task": "批量测试",
            "created_at": datetime.now().isoformat(),
            "pass_count": 2,
            "fail_count": 0,
            "total_cases": 3,
            "completed_cases": 2,
        }
        task_service.tasks_store[task_id] = task_data
        
        # 创建 task_dir 和已有的 jsonl（2条记录）
        task_dir = temp_dirs["tasks_dir"] / task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        task_data["task_dir"] = str(task_dir)
        
        jsonl_file = task_dir / "task_results.jsonl"
        with open(jsonl_file, "w", encoding="utf-8") as f:
            f.write(json.dumps({"exec_index": 1, "case_name": "用例1", "status": "PASS"}, ensure_ascii=False) + "\n")
            f.write(json.dumps({"exec_index": 2, "case_name": "用例2", "status": "PASS"}, ensure_ascii=False) + "\n")
        
        cases = [
            {"case_name": "用例1", "test_steps": "步骤1", "uuid": "uuid1"},
            {"case_name": "用例2", "test_steps": "步骤2", "uuid": "uuid2"},
            {"case_name": "用例3", "test_steps": "步骤3", "uuid": "uuid3"},
        ]
        
        # Mock single_agent_chat 和 _check_case_result
        with patch('AutoTest.single_agent.agent.single_agent_chat', new_callable=AsyncMock):
            with patch('services.task_service._check_case_result', return_value=("FAIL", "失败")):
                with patch('services.task_service.notify_clients', new_callable=AsyncMock):
                    with patch('services.task_service.config_manager') as mock_config:
                        mock_config.get_effective_config.return_value = MagicMock(
                            agent_mode="single", ip="127.0.0.1", port=8710, debug_mode="file"
                        )
                        
                        await task_service._run_batch(task_id, task_data, cases, start_index=2)
        
        # 验证 jsonl 文件包含3条记录（2条已有 + 1条新执行）
        with open(jsonl_file, "r", encoding="utf-8") as f:
            lines = [line for line in f if line.strip()]
        
        assert len(lines) == 3
        
        # 验证第3条记录是新执行的
        result3 = json.loads(lines[2])
        assert result3["exec_index"] == 3
        assert result3["case_name"] == "用例3"
        assert result3["status"] == "FAIL"


class TestResumeOrphanTasks:
    """测试 resume_orphan_tasks 方法（标记 interrupted）"""
    
    @pytest.fixture
    def temp_dirs(self):
        """创建临时目录"""
        temp_dir = tempfile.mkdtemp()
        tasks_dir = Path(temp_dir) / "tasks"
        tasks_dir.mkdir(parents=True, exist_ok=True)
        
        yield {"tasks_dir": tasks_dir, "temp_dir": temp_dir}
        
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)
    
    @pytest.fixture
    def task_service(self, temp_dirs):
        """创建 TaskService 实例"""
        tasks_store = {}
        plans_store = {}
        running_tasks = {}
        
        with patch('services.task_service.TASKS_DIR', temp_dirs["tasks_dir"]):
            service = TaskService(tasks_store, running_tasks, plans_store)
            yield service
    
    @pytest.mark.asyncio
    async def test_resume_orphan_tasks_no_orphans(self, task_service):
        """测试无孤儿任务时不执行任何操作"""
        task_service.tasks_store["task1"] = {"task_id": "task1", "status": "completed"}
        task_service.tasks_store["task2"] = {"task_id": "task2", "status": "pending"}
        task_service.tasks_store["task3"] = {"task_id": "task3", "status": "failed"}
        
        with patch('services.task_service.notify_clients', new_callable=AsyncMock) as mock_notify:
            await task_service.resume_orphan_tasks()
        
        assert mock_notify.call_count == 0
    
    @pytest.mark.asyncio
    async def test_resume_orphan_tasks_marks_interrupted(self, task_service):
        """测试孤儿任务被标记为 interrupted"""
        task_service.tasks_store["orphan1"] = {
            "task_id": "orphan1",
            "status": "running",
            "task_name": "孤儿任务1",
        }
        task_service.tasks_store["orphan2"] = {
            "task_id": "orphan2",
            "status": "running",
            "task_name": "孤儿任务2",
        }
        
        with patch('services.task_service.notify_clients', new_callable=AsyncMock) as mock_notify:
            await task_service.resume_orphan_tasks()
        
        # 验证所有孤儿任务都被标记为 interrupted
        assert task_service.tasks_store["orphan1"]["status"] == "interrupted"
        assert task_service.tasks_store["orphan2"]["status"] == "interrupted"
        
        # 验证发送了 task_interrupted 通知
        assert mock_notify.call_count == 2
        for call in mock_notify.call_args_list:
            assert call[0][0] == "task_interrupted"
    
    @pytest.mark.asyncio
    async def test_resume_orphan_tasks_batch_task_marked_interrupted(self, task_service, temp_dirs):
        """测试批量任务孤儿被标记为 interrupted（不自动恢复）"""
        task_id = "batch_orphan"
        task_dir = temp_dirs["tasks_dir"] / task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        
        jsonl_file = task_dir / "task_results.jsonl"
        with open(jsonl_file, "w", encoding="utf-8") as f:
            f.write(json.dumps({"exec_index": 1, "status": "PASS"}, ensure_ascii=False) + "\n")
            f.write(json.dumps({"exec_index": 2, "status": "PASS"}, ensure_ascii=False) + "\n")
        
        cases = [
            {"case_name": "用例1", "test_steps": "步骤1", "uuid": "uuid1"},
            {"case_name": "用例2", "test_steps": "步骤2", "uuid": "uuid2"},
            {"case_name": "用例3", "test_steps": "步骤3", "uuid": "uuid3"},
            {"case_name": "用例4", "test_steps": "步骤4", "uuid": "uuid4"},
        ]
        
        task_service.tasks_store[task_id] = {
            "task_id": task_id,
            "status": "running",
            "task_name": "批量孤儿任务",
            "task_dir": str(task_dir),
            "cases": cases,
            "pass_count": 2,
            "fail_count": 0,
        }
        
        with patch('services.task_service.notify_clients', new_callable=AsyncMock) as mock_notify:
            await task_service.resume_orphan_tasks()
        
        # 验证批量任务被标记为 interrupted（不自动恢复）
        assert task_service.tasks_store[task_id]["status"] == "interrupted"
        
        # 验证发送了 task_interrupted 通知
        assert mock_notify.call_count == 1
        assert mock_notify.call_args[0][0] == "task_interrupted"


class TestResumeTask:
    """测试 resume_task 方法"""
    
    @pytest.fixture
    def temp_dirs(self):
        """创建临时目录"""
        temp_dir = tempfile.mkdtemp()
        tasks_dir = Path(temp_dir) / "tasks"
        tasks_dir.mkdir(parents=True, exist_ok=True)
        
        yield {"tasks_dir": tasks_dir, "temp_dir": temp_dir}
        
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)
    
    @pytest.fixture
    def task_service(self, temp_dirs):
        """创建 TaskService 实例"""
        tasks_store = {}
        plans_store = {}
        running_tasks = {}
        
        with patch('services.task_service.TASKS_DIR', temp_dirs["tasks_dir"]):
            service = TaskService(tasks_store, running_tasks, plans_store)
            yield service
    
    @pytest.mark.asyncio
    async def test_resume_task_not_found(self, task_service):
        """测试恢复不存在的任务"""
        with pytest.raises(ValueError, match="Task not found"):
            await task_service.resume_task("nonexistent")
    
    @pytest.mark.asyncio
    async def test_resume_task_not_interrupted(self, task_service):
        """测试恢复非可恢复状态的任务"""
        task_service.tasks_store["task1"] = {
            "task_id": "task1",
            "status": "completed",
            "task_name": "已完成任务",
        }
        
        with pytest.raises(ValueError, match="Task is not resumable"):
            await task_service.resume_task("task1")
    
    @pytest.mark.asyncio
    async def test_resume_task_cancelled(self, task_service, temp_dirs):
        """测试恢复 cancelled 状态的批量任务"""
        task_id = "cancelled_task"
        task_dir = temp_dirs["tasks_dir"] / task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        
        jsonl_file = task_dir / "task_results.jsonl"
        with open(jsonl_file, "w", encoding="utf-8") as f:
            f.write(json.dumps({"exec_index": 1, "status": "PASS"}, ensure_ascii=False) + "\n")
        
        cases = [
            {"case_name": "用例1", "test_steps": "步骤1", "uuid": "uuid1"},
            {"case_name": "用例2", "test_steps": "步骤2", "uuid": "uuid2"},
        ]
        
        task_service.tasks_store[task_id] = {
            "task_id": task_id,
            "status": "cancelled",
            "task_name": "已取消任务",
            "task_dir": str(task_dir),
            "cases": cases,
            "pass_count": 1,
            "fail_count": 0,
        }
        
        with patch.object(task_service, '_run_batch', new_callable=AsyncMock) as mock_run_batch:
            with patch('services.task_service.notify_clients', new_callable=AsyncMock):
                result = await task_service.resume_task(task_id)
                bg = task_service.running_tasks.get(task_id)
                if bg:
                    await bg
        
        assert result["start_index"] == 1
        assert task_service.tasks_store[task_id]["status"] == "running"
    
    @pytest.mark.asyncio
    async def test_resume_task_non_batch(self, task_service):
        """测试恢复非批量任务"""
        task_service.tasks_store["task1"] = {
            "task_id": "task1",
            "status": "interrupted",
            "task_name": "单任务",
        }
        
        with pytest.raises(ValueError, match="Cannot resume non-batch task"):
            await task_service.resume_task("task1")
    
    @pytest.mark.asyncio
    async def test_resume_task_success(self, task_service, temp_dirs):
        """测试成功恢复 interrupted 任务"""
        task_id = "batch_task"
        task_dir = temp_dirs["tasks_dir"] / task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        
        # 创建部分完成的 jsonl（2条记录）
        jsonl_file = task_dir / "task_results.jsonl"
        with open(jsonl_file, "w", encoding="utf-8") as f:
            f.write(json.dumps({"exec_index": 1, "status": "PASS"}, ensure_ascii=False) + "\n")
            f.write(json.dumps({"exec_index": 2, "status": "PASS"}, ensure_ascii=False) + "\n")
        
        cases = [
            {"case_name": "用例1", "test_steps": "步骤1", "uuid": "uuid1"},
            {"case_name": "用例2", "test_steps": "步骤2", "uuid": "uuid2"},
            {"case_name": "用例3", "test_steps": "步骤3", "uuid": "uuid3"},
            {"case_name": "用例4", "test_steps": "步骤4", "uuid": "uuid4"},
        ]
        
        task_service.tasks_store[task_id] = {
            "task_id": task_id,
            "status": "interrupted",
            "task_name": "批量任务",
            "task_dir": str(task_dir),
            "cases": cases,
            "pass_count": 2,
            "fail_count": 0,
        }
        
        # Mock _run_batch
        with patch.object(task_service, '_run_batch', new_callable=AsyncMock) as mock_run_batch:
            with patch('services.task_service.notify_clients', new_callable=AsyncMock) as mock_notify:
                result = await task_service.resume_task(task_id)
                
                # 等待后台任务启动
                bg = task_service.running_tasks.get(task_id)
                if bg:
                    await bg
        
        # 验证返回结果
        assert result["message"] == "Task resumed"
        assert result["task_id"] == task_id
        assert result["start_index"] == 2
        assert result["total_cases"] == 4
        
        # 验证状态更新为 running
        assert task_service.tasks_store[task_id]["status"] == "running"
        
        # 验证 _run_batch 被调用，且 start_index=2
        mock_run_batch.assert_called_once()
        call_args = mock_run_batch.call_args
        assert call_args[0][0] == task_id
        assert call_args[0][3] == 2  # start_index
        
        # 验证发送了 task_resumed 通知
        assert mock_notify.call_count == 1
        assert mock_notify.call_args[0][0] == "task_resumed"
        assert mock_notify.call_args[0][1]["start_index"] == 2
    
    @pytest.mark.asyncio
    async def test_resume_task_with_custom_start_index(self, task_service, temp_dirs):
        """测试用户指定 start_index 恢复任务"""
        task_id = "batch_task"
        task_dir = temp_dirs["tasks_dir"] / task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        
        # 创建部分完成的 jsonl（3条记录）
        jsonl_file = task_dir / "task_results.jsonl"
        with open(jsonl_file, "w", encoding="utf-8") as f:
            f.write(json.dumps({"exec_index": 1, "status": "PASS"}, ensure_ascii=False) + "\n")
            f.write(json.dumps({"exec_index": 2, "status": "PASS"}, ensure_ascii=False) + "\n")
            f.write(json.dumps({"exec_index": 3, "status": "FAIL"}, ensure_ascii=False) + "\n")
        
        cases = [
            {"case_name": "用例1", "test_steps": "步骤1", "uuid": "uuid1"},
            {"case_name": "用例2", "test_steps": "步骤2", "uuid": "uuid2"},
            {"case_name": "用例3", "test_steps": "步骤3", "uuid": "uuid3"},
            {"case_name": "用例4", "test_steps": "步骤4", "uuid": "uuid4"},
        ]
        
        task_service.tasks_store[task_id] = {
            "task_id": task_id,
            "status": "failed",
            "task_name": "批量任务",
            "task_dir": str(task_dir),
            "cases": cases,
            "pass_count": 2,
            "fail_count": 1,
        }
        
        # 用户指定从第 3 个用例（index=2）开始重新执行
        with patch.object(task_service, '_run_batch', new_callable=AsyncMock) as mock_run_batch:
            with patch('services.task_service.notify_clients', new_callable=AsyncMock) as mock_notify:
                result = await task_service.resume_task(task_id, start_index=2)
                
                bg = task_service.running_tasks.get(task_id)
                if bg:
                    await bg
        
        # 验证使用了用户指定的 start_index=2（而非自动计算的 3）
        assert result["start_index"] == 2
        mock_run_batch.assert_called_once()
        assert mock_run_batch.call_args[0][3] == 2
    
    @pytest.mark.asyncio
    async def test_resume_task_invalid_start_index(self, task_service, temp_dirs):
        """测试 start_index 超出范围"""
        task_id = "batch_task"
        task_dir = temp_dirs["tasks_dir"] / task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        
        cases = [
            {"case_name": "用例1", "test_steps": "步骤1", "uuid": "uuid1"},
            {"case_name": "用例2", "test_steps": "步骤2", "uuid": "uuid2"},
        ]
        
        task_service.tasks_store[task_id] = {
            "task_id": task_id,
            "status": "interrupted",
            "task_name": "批量任务",
            "task_dir": str(task_dir),
            "cases": cases,
        }
        
        with pytest.raises(ValueError, match="start_index must be between 0 and 2"):
            await task_service.resume_task(task_id, start_index=5)


class TestCheckDeviceAvailable:
    """测试 _check_device_available 方法"""
    
    @pytest.fixture
    def task_service(self):
        """创建 TaskService 实例"""
        tasks_store = {}
        plans_store = {}
        running_tasks = {}
        service = TaskService(tasks_store, running_tasks, plans_store)
        yield service
    
    @pytest.mark.asyncio
    async def test_check_device_available_connected(self, task_service):
        """测试设备已连接时返回 True"""
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_result.stdout = "device123\n"
        
        with patch('services.device_service._run_hdc', return_value=mock_result):
            result = await task_service._check_device_available()
        
        assert result is True
    
    @pytest.mark.asyncio
    async def test_check_device_available_not_connected(self, task_service):
        """测试设备未连接时返回 False"""
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_result.stdout = "[Empty]"
        
        with patch('services.device_service._run_hdc', return_value=mock_result):
            result = await task_service._check_device_available()
        
        assert result is False
    
    @pytest.mark.asyncio
    async def test_check_device_available_command_failed(self, task_service):
        """测试 HDC 命令失败时返回 False"""
        mock_result = MagicMock()
        mock_result.returncode = 1
        mock_result.stdout = ""
        
        with patch('services.device_service._run_hdc', return_value=mock_result):
            result = await task_service._check_device_available()
        
        assert result is False
    
    @pytest.mark.asyncio
    async def test_check_device_available_exception(self, task_service):
        """测试 HDC 命令抛出异常时返回 False"""
        with patch('services.device_service._run_hdc', side_effect=Exception("HDC error")):
            result = await task_service._check_device_available()
        
        assert result is False


class TestCountCompletedCases:
    """测试 _count_completed_cases 方法"""
    
    @pytest.fixture
    def temp_dirs(self):
        """创建临时目录"""
        temp_dir = tempfile.mkdtemp()
        yield {"temp_dir": temp_dir}
        
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)
    
    @pytest.fixture
    def task_service(self):
        """创建 TaskService 实例"""
        tasks_store = {}
        plans_store = {}
        running_tasks = {}
        service = TaskService(tasks_store, running_tasks, plans_store)
        yield service
    
    def test_count_completed_cases_no_task_dir(self, task_service):
        """测试 task_dir 不存在时返回 0"""
        task_data = {"task_id": "test"}
        result = task_service._count_completed_cases(task_data)
        assert result == 0
    
    def test_count_completed_cases_no_jsonl(self, task_service, temp_dirs):
        """测试 jsonl 文件不存在时返回 0"""
        task_data = {"task_id": "test", "task_dir": temp_dirs["temp_dir"]}
        result = task_service._count_completed_cases(task_data)
        assert result == 0
    
    def test_count_completed_cases_empty_jsonl(self, task_service, temp_dirs):
        """测试 jsonl 文件为空时返回 0"""
        jsonl_file = Path(temp_dirs["temp_dir"]) / "task_results.jsonl"
        jsonl_file.write_text("", encoding="utf-8")
        
        task_data = {"task_id": "test", "task_dir": temp_dirs["temp_dir"]}
        result = task_service._count_completed_cases(task_data)
        assert result == 0
    
    def test_count_completed_cases_with_records(self, task_service, temp_dirs):
        """测试 jsonl 有 N 条记录时返回 N"""
        jsonl_file = Path(temp_dirs["temp_dir"]) / "task_results.jsonl"
        with open(jsonl_file, "w", encoding="utf-8") as f:
            f.write(json.dumps({"exec_index": 1, "status": "PASS"}, ensure_ascii=False) + "\n")
            f.write(json.dumps({"exec_index": 2, "status": "FAIL"}, ensure_ascii=False) + "\n")
            f.write(json.dumps({"exec_index": 3, "status": "PASS"}, ensure_ascii=False) + "\n")
        
        task_data = {"task_id": "test", "task_dir": temp_dirs["temp_dir"]}
        result = task_service._count_completed_cases(task_data)
        assert result == 3
    
    def test_count_completed_cases_with_blank_lines(self, task_service, temp_dirs):
        """测试 jsonl 包含空行时只计算非空行"""
        jsonl_file = Path(temp_dirs["temp_dir"]) / "task_results.jsonl"
        with open(jsonl_file, "w", encoding="utf-8") as f:
            f.write(json.dumps({"exec_index": 1}, ensure_ascii=False) + "\n")
            f.write("\n")  # 空行
            f.write(json.dumps({"exec_index": 2}, ensure_ascii=False) + "\n")
            f.write("   \n")  # 空白行
        
        task_data = {"task_id": "test", "task_dir": temp_dirs["temp_dir"]}
        result = task_service._count_completed_cases(task_data)
        assert result == 2


class TestLifespanStartupSequence:
    """测试 _lifespan 启动顺序"""
    
    @pytest.mark.asyncio
    async def test_lifespan_load_then_resume(self):
        """测试 _lifespan 按正确顺序执行：load → resume → yield"""
        from main import _lifespan, task_service, plan_service
        
        call_order = []
        
        # Mock load_all_tasks
        original_load_tasks = task_service.load_all_tasks
        def mock_load_tasks():
            call_order.append("load_tasks")
            return original_load_tasks()
        
        # Mock load_all_plans
        original_load_plans = plan_service.load_all_plans
        def mock_load_plans():
            call_order.append("load_plans")
            return original_load_plans()
        
        # Mock resume_orphan_tasks
        async def mock_resume():
            call_order.append("resume_orphans")
        
        with patch.object(task_service, 'load_all_tasks', side_effect=mock_load_tasks):
            with patch.object(plan_service, 'load_all_plans', side_effect=mock_load_plans):
                with patch.object(task_service, 'resume_orphan_tasks', side_effect=mock_resume):
                    async with _lifespan(MagicMock()):
                        pass
        
        # 验证执行顺序
        assert call_order == ["load_tasks", "load_plans", "resume_orphans"]
    
    @pytest.mark.asyncio
    async def test_lifespan_resume_exception_handled(self):
        """测试 _lifespan 中 resume_orphan_tasks 异常被捕获"""
        from main import _lifespan, task_service, plan_service
        
        # Mock resume_orphan_tasks 抛出异常
        async def mock_resume_error():
            raise Exception("Resume failed")
        
        with patch.object(task_service, 'load_all_tasks'):
            with patch.object(plan_service, 'load_all_plans'):
                with patch.object(task_service, 'resume_orphan_tasks', side_effect=mock_resume_error):
                    # 验证异常被捕获，不会导致启动失败
                    async with _lifespan(MagicMock()):
                        pass  # 如果能进入这里，说明异常被正确处理了
