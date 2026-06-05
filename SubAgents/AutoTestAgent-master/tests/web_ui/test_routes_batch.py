"""
Batch Routes 集成测试

测试批量计划管理 API 的集成功能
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
class TestBatchRoutes:
    """Batch Routes 集成测试"""
    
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
        with patch('constants.TASKS_DIR', temp_dirs["tasks_dir"]):
            with patch('constants.PLANS_DIR', temp_dirs["plans_dir"]):
                with patch('constants.RESOURCES_PLANS_DIR', temp_dirs["resources_plans_dir"]):
                    with patch('constants.RESOURCES_CASES_DIR', temp_dirs["resources_cases_dir"]):
                        mock_config = MagicMock()
                        mock_config.get_effective_config.return_value = MagicMock(
                            unified_base_url="http://test.com",
                            unified_model_name="test-model",
                            agent_mode="single",
                            ip="127.0.0.1",
                            port=8710,
                            debug_mode="file",
                        )
                        
                        with patch('services.plan_service.config_manager', mock_config):
                            from main import app
                            yield TestClient(app)
    
    def test_create_batch_plan_success(self, client, temp_dirs):
        """测试创建批量计划成功"""
        # 创建测试用例文件
        testcases_path = temp_dirs["resources_plans_dir"] / "test_cases.jsonl"
        test_cases = [
            {"case_name": "测试1", "test_steps": "步骤1"},
            {"case_name": "测试2", "test_steps": "步骤2"},
        ]
        with open(testcases_path, "w", encoding="utf-8") as f:
            for case in test_cases:
                f.write(json.dumps(case, ensure_ascii=False) + "\n")
        
        response = client.post("/api/batch/plans", json={
            "category": "集成测试",
            "testcases_path": str(testcases_path),
        })
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["plan_id"] is not None
        assert data["task_id"] is not None
        assert data["category"] == "集成测试"
        assert data["status"] == "pending"
    
    def test_list_batch_plans_empty(self, client):
        """测试获取空计划列表"""
        response = client.get("/api/batch/plans")
        
        assert response.status_code == 200
        assert response.json() == []
    
    def test_list_batch_plans_with_data(self, client, temp_dirs):
        """测试获取有数据的计划列表"""
        # 创建计划文件
        plan_data = {
            "plan_id": "test_plan_001",
            "task_id": "task_001",
            "category": "测试计划",
            "status": "completed",
            "total_cases": 5,
            "completed_cases": 5,
            "pass_count": 4,
            "fail_count": 1,
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T01:00:00",
        }
        plan_file = temp_dirs["plans_dir"] / "test_plan_001.json"
        with open(plan_file, "w", encoding="utf-8") as f:
            json.dump(plan_data, f)
        
        # 创建新客户端
        from main import app
        new_client = TestClient(app)
        
        response = new_client.get("/api/batch/plans")
        
        assert response.status_code == 200
        plans = response.json()
        
        plan_ids = [p["plan_id"] for p in plans]
        assert "test_plan_001" in plan_ids
    
    def test_get_batch_plan_success(self, client):
        """测试获取单个计划成功"""
        # 先创建计划
        testcases_path = str(Path(__file__).parent.parent.parent / "resources" / "plans" / "test.jsonl")
        
        create_response = client.post("/api/batch/plans", json={
            "category": "单个计划测试",
            "testcases_path": testcases_path,
        })
        
        # 可能因为文件不存在而失败，手动创建
        plan_id = "manual_plan_001"
        from main import _plans_store
        _plans_store[plan_id] = {
            "plan_id": plan_id,
            "task_id": "task_001",
            "category": "手动计划",
            "status": "pending",
            "total_cases": 0,
            "completed_cases": 0,
            "pass_count": 0,
            "fail_count": 0,
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
        }
        
        # 获取计划
        response = client.get(f"/api/batch/plans/{plan_id}")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["plan_id"] == plan_id
        assert data["category"] == "手动计划"
    
    def test_get_batch_plan_not_found(self, client):
        """测试获取不存在的计划"""
        response = client.get("/api/batch/plans/nonexistent_plan")
        
        assert response.status_code == 404
        assert response.json()["detail"] == "Plan not found"
    
    def test_delete_batch_plan_success(self, client, temp_dirs):
        """测试删除计划成功"""
        # 手动创建计划
        plan_id = "delete_plan_001"
        from main import _plans_store, _plans_store
        
        plan_data = {
            "plan_id": plan_id,
            "category": "删除测试",
            "task_dir": str(temp_dirs["plans_dir"] / plan_id),
            "status": "completed",
            "total_cases": 2,
        }
        _plans_store[plan_id] = plan_data
        
        # 创建计划文件
        plan_file = temp_dirs["plans_dir"] / f"{plan_id}.json"
        with open(plan_file, "w", encoding="utf-8") as f:
            json.dump(plan_data, f)
        
        # 创建任务目录
        task_dir = Path(plan_data["task_dir"])
        task_dir.mkdir(parents=True, exist_ok=True)
        
        # 删除计划
        response = client.delete(f"/api/batch/plans/{plan_id}")
        
        assert response.status_code == 200
        assert response.json()["message"] == "Plan deleted"
        
        # 验证计划已删除
        get_response = client.get(f"/api/batch/plans/{plan_id}")
        assert get_response.status_code == 404
    
    def test_batch_delete_plans(self, client, temp_dirs):
        """测试批量删除计划"""
        # 手动创建多个计划
        plan_ids = []
        from main import _plans_store
        
        for i in range(3):
            plan_id = f"batch_plan_{i}"
            plan_data = {
                "plan_id": plan_id,
                "category": f"批量删除{i}",
                "task_dir": str(temp_dirs["plans_dir"] / plan_id),
            }
            _plans_store[plan_id] = plan_data
            
            # 创建文件和目录
            plan_file = temp_dirs["plans_dir"] / f"{plan_id}.json"
            with open(plan_file, "w", encoding="utf-8") as f:
                json.dump(plan_data, f)
            
            Path(plan_data["task_dir"]).mkdir(parents=True, exist_ok=True)
            
            plan_ids.append(plan_id)
        
        # 批量删除
        response = client.delete("/api/batch/plans/batch", json={
            "plan_ids": plan_ids,
        })
        
        assert response.status_code == 200
        deleted_ids = response.json()["deleted"]
        
        assert len(deleted_ids) == 3
        for plan_id in plan_ids:
            assert plan_id in deleted_ids
    
    def test_get_batch_plan_cases(self, client, temp_dirs):
        """测试获取计划用例列表"""
        # 创建计划和任务目录
        plan_id = "cases_plan_001"
        task_dir = temp_dirs["plans_dir"] / plan_id
        task_dir.mkdir(parents=True, exist_ok=True)
        
        # 创建结果文件
        results_file = task_dir / "task_results.jsonl"
        results = [
            {"exec_index": 1, "case_name": "用例1", "status": "PASS"},
            {"exec_index": 2, "case_name": "用例2", "status": "FAIL"},
        ]
        with open(results_file, "w", encoding="utf-8") as f:
            for result in results:
                f.write(json.dumps(result, ensure_ascii=False) + "\n")
        
        from main import _plans_store
        _plans_store[plan_id] = {
            "plan_id": plan_id,
            "task_dir": str(task_dir),
            "status": "completed",
            "total_cases": 2,
        }
        
        # 获取用例列表
        response = client.get(f"/api/batch/plans/{plan_id}/cases")
        
        assert response.status_code == 200
        cases = response.json()
        
        assert len(cases) == 2
        assert cases[0]["exec_index"] == 1
        assert cases[0]["status"] == "PASS"
    
    def test_get_batch_plan_case_log(self, client, temp_dirs):
        """测试获取单个用例日志"""
        # 创建计划和用例目录
        plan_id = "log_plan_001"
        task_dir = temp_dirs["plans_dir"] / plan_id
        task_dir.mkdir(parents=True, exist_ok=True)
        
        case_dir = task_dir / "1_测试用例"
        case_dir.mkdir(parents=True, exist_ok=True)
        
        # 创建日志文件
        log_content = "2026-01-01 10:00:00 INFO 执行用例"
        log_file = case_dir / "agent.log"
        with open(log_file, "w", encoding="utf-8") as f:
            f.write(log_content)
        
        from main import _plans_store
        _plans_store[plan_id] = {
            "plan_id": plan_id,
            "task_dir": str(task_dir),
        }
        
        # 获取日志
        response = client.get(f"/api/batch/plans/{plan_id}/cases/1/log")
        
        assert response.status_code == 200
        assert response.json()["log"] == log_content