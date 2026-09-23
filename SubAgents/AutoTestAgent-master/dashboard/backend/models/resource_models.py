"""
计划资源相关数据模型

定义了测试计划资源管理相关的数据模型。
"""

from typing import Optional
from pydantic import BaseModel


class PlanResourceUpdateRequest(BaseModel):
    """
    计划资源更新请求模型
    
    用于更新现有的测试计划资源。
    
    Attributes:
        category: 测试类别名称，可选，用于重命名计划
        cases: 测试用例列表，可选，用于更新用例内容
    """
    category: Optional[str] = None
    cases: Optional[list[dict]] = None


class LocalConfigUpdateRequest(BaseModel):
    """
    本地配置更新请求模型
    
    用于更新本地配置（config.local.yaml），仅允许白名单中的键。
    
    Attributes:
        decision_model: 决策模型配置，可选
        execute_model: 执行模型配置，可选
        device: 设备配置，可选
        agent: Agent 配置，可选
    """
    decision_model: Optional[dict] = None
    execute_model: Optional[dict] = None
    device: Optional[dict] = None
    agent: Optional[dict] = None
