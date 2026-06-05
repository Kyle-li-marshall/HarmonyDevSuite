"""
Tasks Routes 集成测试

测试任务管理 API 的集成功能
"""
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent / "dashboard" / "backend"
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(PROJECT_DIR))


@pytest.mark.skip(reason="mcp/pydantic environment compatibility issue - KeyError 'pydantic.root_model'")
class TestTasksRoutes:
    """Tasks Routes 集成测试"""
    
    @pytest.fixture
    def temp_dirs(self):
        """创建临时目录"""
        temp_dir = tempfile.mkdtemp()
        tasks_dir = Path(temp_dir) / "reports" / "web_tasks"
        plans_dir = Path(temp_dir) / "reports" / "web_plans"
        resources_plans_dir = Path(temp_dir) / "resources" / "plans"
        resources_cases_dir = Path(temp_dir) / "resources" / "cases"
        
        tasks_dir.mkdir(parents=True, exist_ok=True)
        plans_dir.mkdir(parents=True, exist_ok=True)
        resources_plans_dir.mkdir(parents=True, exist_ok=True)
        resources_cases_dir.mkdir(parents=True, exist_ok=True)
        
        yield {
            "tasks_dir": tasks_dir,
            "plans_dir": plans_dir,
            "resources_plans_dir": resources_plans_dir,
            "resources_cases_dir": resources_cases_dir,
            "temp_dir": temp_dir,
        }
        
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)
    
    @pytest.fixture
    def client(self, temp_dirs):
        """创建测试客户端"""
        # Mock constants
        with patch('constants.TASKS_DIR', temp_dirs["tasks_dir"]):
            with patch('constants.PLANS_DIR', temp_dirs["plans_dir"]):
                with patch('constants.RESOURCES_PLANS_DIR', temp_dirs["resources_plans_dir"]):
                    with patch('constants.RESOURCES_CASES_DIR', temp_dirs["resources_cases_dir"]):
                        # Mock config_manager
                        mock_config = MagicMock()
                        mock_config.get_effective_config.return_value = MagicMock(
                            unified_base_url="http://test.com",
                            unified_model_name="test-model",
                            agent_mode="single",
                            ip="127.0.0.1",
                            port=8710,
                            debug_mode="file",
                        )
                        
                        with patch('services.task_service.config_manager', mock_config):
                            with patch('services.plan_service.config_manager', mock_config):
                                from main import app
                                yield TestClient(app)
    
    def test_create_task_success(self, client):
        """测试创建任务成功"""
        response = client.post("/api/tasks", json={
            "task": "打开微信应用",
            "task_name": "测试微信",
        })
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["task_id"] is not None
        assert data["status"] == "pending"
        assert data["task"] == "打开微信应用"
        assert data["task_name"] == "测试微信"
    
    def test_list_tasks_empty(self, client):
        """测试获取空任务列表"""
        response = client.get("/api/tasks")
        
        assert response.status_code == 200
        assert response.json() == []
    
    def test_list_tasks_with_data(self, client, temp_dirs):
        """测试获取有数据的任务列表"""
        # 创建任务文件
        task_data = {
            "task_id": "test_task_001",
            "status": "completed",
            "task": "测试任务",
            "task_name": "测试",
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
            "result": "success",
        }
        task_file = temp_dirs["tasks_dir"] / "test_task_001.json"
        with open(task_file, "w", encoding="utf-8") as f:
            json.dump(task_data, f)
        
        # 创建新客户端（重新加载）
        from main import app
        new_client = TestClient(app)
        
        response = new_client.get("/api/tasks")
        
        assert response.status_code == 200
        tasks = response.json()
        
        # 验证包含创建的任务（可能还有其他任务）
        task_ids = [t["task_id"] for t in tasks]
        assert "test_task_001" in task_ids
    
    def test_get_task_success(self, client):
        """测试获取单个任务成功"""
        # 先创建任务
        create_response = client.post("/api/tasks", json={
            "task": "测试任务",
            "task_name": "测试",
        })
        task_id = create_response.json()["task_id"]
        
        # 获取任务
        response = client.get(f"/api/tasks/{task_id}")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["task_id"] == task_id
        assert data["task"] == "测试任务"
    
    def test_get_task_not_found(self, client):
        """测试获取不存在的任务"""
        response = client.get("/api/tasks/nonexistent_task")
        
        assert response.status_code == 404
        assert response.json()["detail"] == "Task not found"
    
    def test_delete_task_success(self, client):
        """测试删除任务成功"""
        # 先创建任务
        create_response = client.post("/api/tasks", json={
            "task": "要删除的任务",
            "task_name": "删除测试",
        })
        task_id = create_response.json()["task_id"]
        
        # 删除任务
        response = client.delete(f"/api/tasks/{task_id}")
        
        assert response.status_code == 200
        assert response.json()["message"] == "Task deleted"
        
        # 验证任务已删除
        get_response = client.get(f"/api/tasks/{task_id}")
        assert get_response.status_code == 404
    
    def test_delete_task_not_found(self, client):
        """测试删除不存在的任务"""
        response = client.delete("/api/tasks/nonexistent_task")
        
        assert response.status_code == 404
        assert response.json()["detail"] == "Task not found"
    
    def test_batch_delete_tasks(self, client):
        """测试批量删除任务"""
        # 创建多个任务
        task_ids = []
        for i in range(3):
            response = client.post("/api/tasks", json={
                "task": f"批量删除任务{i}",
                "task_name": f"批量{i}",
            })
            task_ids.append(response.json()["task_id"])
        
        # 批量删除
        response = client.delete("/api/tasks/batch", json={
            "task_ids": task_ids,
        })
        
        assert response.status_code == 200
        deleted_ids = response.json()["deleted"]
        
        # 验证所有任务已删除
        assert len(deleted_ids) == 3
        for task_id in task_ids:
            assert task_id in deleted_ids
            
            # 验证任务已从列表中消失
            get_response = client.get(f"/api/tasks/{task_id}")
            assert get_response.status_code == 404
    
    def test_cancel_task_success(self, client):
        """测试取消任务成功"""
        # 创建任务（模拟为 running 状态）
        create_response = client.post("/api/tasks", json={
            "task": "要取消的任务",
            "task_name": "取消测试",
        })
        task_id = create_response.json()["task_id"]
        
        # 手动设置为 running 状态
        from main import _tasks_store
        _tasks_store[task_id]["status"] = "running"
        
        # 取消任务
        response = client.post(f"/api/tasks/{task_id}/cancel")
        
        assert response.status_code == 200
        assert response.json()["message"] == "Task cancelled"
        
        # 验证任务状态已更新
        get_response = client.get(f"/api/tasks/{task_id}")
        assert get_response.json()["status"] == "failed"
        assert get_response.json()["result"] == "用户取消"
    
    def test_cancel_task_not_running(self, client):
        """测试取消非运行状态的任务"""
        # 创建已完成任务
        create_response = client.post("/api/tasks", json={
            "task": "已完成任务",
            "task_name": "已完成",
        })
        task_id = create_response.json()["task_id"]
        
        # 手动设置为 completed 状态
        from main import _tasks_store
        _tasks_store[task_id]["status"] = "completed"
        
        # 尝试取消
        response = client.post(f"/api/tasks/{task_id}/cancel")
        
        assert response.status_code == 400
        assert response.json()["detail"] == "Task is not running"
    
    def test_get_task_log(self, client, temp_dirs):
        """测试获取任务日志"""
        # 创建任务
        create_response = client.post("/api/tasks", json={
            "task": "有日志的任务",
            "task_name": "日志测试",
        })
        task_id = create_response.json()["task_id"]
        
        # 创建报告目录和日志文件
        report_dir = temp_dirs["tasks_dir"] / task_id
        report_dir.mkdir(parents=True, exist_ok=True)
        
        log_content = "2026-01-01 10:00:00 INFO 开始执行任务\n2026-01-01 10:00:01 INFO 任务完成"
        log_file = report_dir / "agent.log"
        with open(log_file, "w", encoding="utf-8") as f:
            f.write(log_content)
        
        # 更新任务 report_dir
        from main import _tasks_store
        _tasks_store[task_id]["report_dir"] = str(report_dir)
        
        # 获取日志
        response = client.get(f"/api/tasks/{task_id}/log")
        
        assert response.status_code == 200
        assert response.json()["log"] == log_content
    
    def test_get_task_log_no_report(self, client):
        """测试获取无报告目录任务的日志"""
        # 创建任务
        create_response = client.post("/api/tasks", json={
            "task": "无报告任务",
        })
        task_id = create_response.json()["task_id"]
        
        # 获取日志（应返回空）
        response = client.get(f"/api/tasks/{task_id}/log")
        
        assert response.status_code == 200
        assert response.json()["log"] == ""