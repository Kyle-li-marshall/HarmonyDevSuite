"""
任务相关数据模型

定义了任务请求和任务状态的数据模型，用于 API 交互。
"""

from datetime import datetime
from typing import Any, Dict, Optional, List
from pydantic import BaseModel


class TaskRequest(BaseModel):
    """
    任务请求模型
    
    用于创建新的自动化测试任务。
    
    Attributes:
        task: 任务描述，即需要执行的自动化测试步骤
        task_name: 任务名称，可选，用于标识任务
        cases: 要执行的用例列表，批量任务时传入
        source_plans: 来源计划ID列表，记录用例来自哪些计划
        source_cases: 来源用例UUID列表，记录从用例页面选择了哪些用例
    """
    task: str
    task_name: Optional[str] = None
    cases: Optional[List[dict]] = None
    source_plans: Optional[List[str]] = None
    source_cases: Optional[List[str]] = None
    comparison_group_id: Optional[str] = None
    config_overrides: Optional[Dict[str, Any]] = None
    prompt_version: Optional[str] = None


class TaskStatus(BaseModel):
    """
    任务状态模型
    
    用于返回任务的当前状态信息，包括执行结果和报告路径。
    
    Attributes:
        task_id: 任务唯一标识符（时间戳格式 YYYYMMDD_HHMMSS_mmm）
        status: 任务状态，可能的值：pending、running、completed、cancelled、failed
        task: 任务描述内容
        task_name: 任务名称，可选
        cases: 要执行的用例列表
        source_plans: 来源计划ID列表
        source_cases: 来源用例UUID列表
        created_at: 任务创建时间（ISO格式字符串）
        updated_at: 任务最后更新时间（ISO格式字符串）
        result: 任务执行结果，可选，已废弃，保留用于向后兼容
        error_message: 错误信息，可选，status为error时包含详细错误
        report_dir: 报告目录路径，可选，任务执行后生成
    """
    task_id: str
    status: str
    task: str
    task_name: Optional[str] = None
    cases: Optional[List[dict]] = None
    source_plans: Optional[List[str]] = None
    source_cases: Optional[List[str]] = None
    created_at: str
    updated_at: str
    result: Optional[str] = None
    error_message: Optional[str] = None
    report_dir: Optional[str] = None
    task_dir: Optional[str] = None
    total_cases: Optional[int] = None
    completed_cases: Optional[int] = None
    pass_count: Optional[int] = None
    fail_count: Optional[int] = None
    current_exec_index: Optional[int] = None
    accuracy: Optional[float] = None
    case_result: Optional[str] = None
    comparison_group_id: Optional[str] = None


class BatchDeleteTasksRequest(BaseModel):
    """批量删除任务请求"""
    task_ids: List[str]