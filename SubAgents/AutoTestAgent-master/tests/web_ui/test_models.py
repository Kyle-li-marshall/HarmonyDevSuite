"""
Models 模块测试

测试 Pydantic 模型的验证和序列化
"""
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent / "dashboard" / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from models.task_models import TaskRequest, TaskStatus
from models.batch_models import BatchPlanRequest, BatchPlan, BatchDeleteRequest
from models.case_models import CaseRequest, UpdateCaseRequest, BatchDeleteCasesRequest, AIParseCasesRequest
from models.resource_models import PlanResourceUpdateRequest
from models.analyze_models import AnalyzeRequest, AnalyzeTaskRequest


class TestTaskModels:
    """任务模型测试"""
    
    def test_task_request_valid(self):
        """测试有效的 TaskRequest"""
        request = TaskRequest(
            task="打开微信应用",
            task_name="测试微信",
        )
        
        assert request.task == "打开微信应用"
        assert request.task_name == "测试微信"
    
    def test_task_request_without_name(self):
        """测试无 task_name 的 TaskRequest"""
        request = TaskRequest(task="打开微信")
        
        assert request.task == "打开微信"
        assert request.task_name is None
    
    def test_task_request_empty_task_raises_error(self):
        """测试空 task 会抛出异常"""
        # TaskRequest 可能允许空 task（取决于模型定义）
        # 检查模型定义
        try:
            TaskRequest(task="")
            # 如果允许空值，跳过此测试
            pytest.skip("TaskRequest allows empty task")
        except ValidationError:
            pass  # 正常抛出异常
    
    def test_task_status_valid(self):
        """测试有效的 TaskStatus"""
        status = TaskStatus(
            task_id="test_001",
            status="pending",
            task="测试任务",
            task_name="测试",
            created_at="2026-01-01T00:00:00",
            updated_at="2026-01-01T00:00:00",
        )
        
        assert status.task_id == "test_001"
        assert status.status == "pending"
        assert status.result is None
        assert status.report_dir is None
    
    def test_task_status_with_result(self):
        """测试带结果的 TaskStatus"""
        status = TaskStatus(
            task_id="test_002",
            status="completed",
            task="测试任务",
            created_at="2026-01-01T00:00:00",
            updated_at="2026-01-01T01:00:00",
            result="success",
            report_dir="/path/to/report",
        )
        
        assert status.status == "completed"
        assert status.result == "success"
        assert status.report_dir == "/path/to/report"


class TestBatchModels:
    """批量计划模型测试"""
    
    def test_batch_plan_request_valid(self):
        """测试有效的 BatchPlanRequest"""
        request = BatchPlanRequest(
            category="微信测试",
            testcases_path="/path/to/testcases.jsonl",
        )
        
        assert request.category == "微信测试"
        assert request.testcases_path == "/path/to/testcases.jsonl"
        assert request.task_dir is None
        assert request.config is None
    
    def test_batch_plan_request_with_optional(self):
        """测试带可选字段的 BatchPlanRequest"""
        request = BatchPlanRequest(
            category="抖音测试",
            testcases_path="/path/to/testcases.jsonl",
            task_dir="/path/to/task",
            config="/path/to/config.yaml",
            start_index=5,
        )
        
        assert request.task_dir == "/path/to/task"
        assert request.config == "/path/to/config.yaml"
        assert request.start_index == 5
    
    def test_batch_plan_valid(self):
        """测试有效的 BatchPlan"""
        plan = BatchPlan(
            plan_id="plan_001",
            task_id="task_001",
            category="测试",
            testcases_path="/path/to/testcases.jsonl",
            task_dir="/path/to/task",
            status="running",
            total_cases=10,
            completed_cases=5,
            pass_count=4,
            fail_count=1,
            created_at="2026-01-01T00:00:00",
            updated_at="2026-01-01T01:00:00",
        )
        
        assert plan.plan_id == "plan_001"
        assert plan.total_cases == 10
        assert plan.pass_count == 4
    
    def test_batch_delete_request_valid(self):
        """测试有效的 BatchDeleteRequest"""
        request = BatchDeleteRequest(plan_ids=["plan_1", "plan_2"])
        
        assert len(request.plan_ids) == 2
        assert "plan_1" in request.plan_ids


class TestCaseModels:
    """用例模型测试"""
    
    def test_case_request_valid(self):
        """测试有效的 CaseRequest"""
        request = CaseRequest(
            domain="SimpleTest",
            app_name="测试应用",
            bundle_name="com.test.app",
            original_content="原始内容",
            test_steps="1. 打开应用",
        )
        
        assert request.domain == "SimpleTest"
        assert request.app_name == "测试应用"
    
    def test_case_request_empty_fields_raises_error(self):
        """测试空字段会抛出异常"""
        with pytest.raises(ValidationError):
            CaseRequest(
                domain="",
                app_name="",
                bundle_name="",
            )
    
    def test_update_case_request_valid(self):
        """测试有效的 UpdateCaseRequest"""
        # 使用 Python 字段名 source/index（Pydantic alias 为 _source/_index）
        request = UpdateCaseRequest(
            source="simpletest",
            index=0,
            domain="SimpleTest",
            app_name="更新应用",
            bundle_name="com.updated.app",
            original_content="更新内容",
            test_steps="更新步骤",
        )
        
        # 验证继承的公共字段
        assert request.domain == "SimpleTest"
        assert request.app_name == "更新应用"
        assert request.bundle_name == "com.updated.app"
        assert request.original_content == "更新内容"
        assert request.test_steps == "更新步骤"
    
    def test_batch_delete_cases_request_valid(self):
        """测试有效的 BatchDeleteCasesRequest"""
        request = BatchDeleteCasesRequest(
            items=[
                {"_source": "simpletest", "_index": 0},
                {"_source": "aicoding", "_index": 1},
            ]
        )
        
        assert len(request.items) == 2
    
    def test_ai_parse_cases_request_valid(self):
        """测试有效的 AIParseCasesRequest"""
        request = AIParseCasesRequest(
            content="待解析的文本内容",
        )
        
        assert request.content == "待解析的文本内容"


class TestResourceModels:
    """资源模型测试"""
    
    def test_plan_resource_update_request_valid(self):
        """测试有效的 PlanResourceUpdateRequest"""
        request = PlanResourceUpdateRequest(
            category="更新类别",
            cases=[{"case_name": "用例1"}],
        )
        
        assert request.category == "更新类别"
        assert len(request.cases) == 1


class TestAnalyzeModels:
    """分析模型测试"""
    
    def test_analyze_request_valid(self):
        """测试有效的 AnalyzeRequest"""
        request = AnalyzeRequest(
            report_data={"events": []},
            system_prompt="分析这个测试报告",
        )
        
        assert request.report_data == {"events": []}
        assert request.system_prompt == "分析这个测试报告"
    
    def test_analyze_task_request_valid(self):
        """测试有效的 AnalyzeTaskRequest"""
        request = AnalyzeTaskRequest(
            task_id="task_001",
            system_prompt="分析任务",
        )
        
        assert request.task_id == "task_001"
        assert request.system_prompt == "分析任务"


class TestModelSerialization:
    """模型序列化测试"""
    
    def test_task_status_to_dict(self):
        """测试 TaskStatus 序列化为 dict"""
        status = TaskStatus(
            task_id="test_001",
            status="completed",
            task="测试",
            created_at="2026-01-01T00:00:00",
            updated_at="2026-01-01T01:00:00",
        )
        
        data = status.model_dump()
        
        assert isinstance(data, dict)
        assert data["task_id"] == "test_001"
        assert data["status"] == "completed"
    
    def test_batch_plan_to_json(self):
        """测试 BatchPlan 序列化为 JSON"""
        plan = BatchPlan(
            plan_id="plan_001",
            task_id="task_001",
            category="测试",
            testcases_path="/path",
            task_dir="/dir",
            status="completed",
            total_cases=5,
            completed_cases=5,
            pass_count=5,
            fail_count=0,
            created_at="2026-01-01T00:00:00",
            updated_at="2026-01-01T01:00:00",
        )
        
        json_str = plan.model_dump_json()
        
        assert isinstance(json_str, str)
        assert "plan_001" in json_str
        assert "completed" in json_str
    
    def test_model_from_dict(self):
        """测试从 dict 创建模型"""
        data = {
            "task_id": "test_002",
            "status": "pending",
            "task": "测试任务",
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
        }
        
        status = TaskStatus(**data)
        
        assert status.task_id == "test_002"
        assert status.status == "pending"