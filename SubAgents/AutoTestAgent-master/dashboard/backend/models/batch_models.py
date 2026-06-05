"""
批量计划相关数据模型

定义了批量执行计划相关的数据模型，包括请求、状态和删除模型。
"""

from typing import Optional, Literal
from pydantic import BaseModel


class BatchPlanRequest(BaseModel):
    """
    批量计划请求模型
    
    用于创建新的批量测试执行计划。
    
    Attributes:
        category: 测试类别名称，用于标识测试计划
        testcases_path: 测试用例文件路径，支持绝对路径和相对路径
        task_dir: 任务执行目录，可选，默认为计划目录下的子目录
        config: 配置文件路径，可选，用于指定自定义配置
        start_index: 起始执行索引，可选，用于断点续传
    """
    category: str
    testcases_path: str
    task_dir: Optional[str] = None
    config: Optional[str] = None
    start_index: Optional[int] = None


class BatchDeleteRequest(BaseModel):
    """
    批量删除请求模型
    
    用于批量删除多个测试计划。
    
    Attributes:
        plan_ids: 要删除的计划ID列表
    """
    plan_ids: list[str]


class BatchPlan(BaseModel):
    """
    批量计划模型
    
    计划是用例的持久化分组模板，不包含执行状态。
    执行由任务驱动，计划只记录元数据。
    
    Attributes:
        plan_id: 计划唯一标识符（时间戳格式）
        category: 测试类别名称
        testcases_path: 测试用例文件路径
        created_at: 计划创建时间（ISO格式字符串）
        updated_at: 计划最后更新时间（ISO格式字符串）
    """
    plan_id: str
    category: str
    testcases_path: str
    created_at: str
    updated_at: str


class CaseAnnotation(BaseModel):
    """
    测试用例人工标注模型

    Attributes:
        human_result: 人工确认结果，PASS 或 FAIL
        accuracy: 自动化结果准确性，accurate/inaccurate/unconfirmed
        note: 备注说明
        annotated_at: 标注时间（ISO格式字符串）
    """
    human_result: Literal["PASS", "FAIL"]
    accuracy: Literal["accurate", "inaccurate", "unconfirmed"] = "unconfirmed"
    note: str = ""
    annotated_at: Optional[str] = None