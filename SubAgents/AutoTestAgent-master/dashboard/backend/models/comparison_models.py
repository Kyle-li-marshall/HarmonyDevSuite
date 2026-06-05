"""
对比任务相关数据模型

定义了变体配置、对比组请求和对比组记录的数据模型，用于对比任务 API 交互。
"""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class VariantConfig(BaseModel):
    """
    单个对比变体的配置

    Attributes:
        variant_name: 变体名称，用于标识和展示
        prompt_version: 提示词版本覆盖，如 "v1.0"、"v2.0"，为 None 时使用默认版本
        model_overrides: 模型参数覆盖，可包含 unified_model_name、unified_temperature 等
    """
    variant_name: str
    prompt_version: Optional[str] = None
    model_overrides: Optional[Dict[str, Any]] = None


class ComparisonGroupRequest(BaseModel):
    """
    创建对比组的请求模型

    Attributes:
        group_name: 对比组名称
        variants: 变体配置列表，至少 2 个
        cases: 共享的测试用例列表
        source_plans: 来源计划 ID 列表
        source_cases: 来源用例 UUID 列表
    """
    group_name: str
    variants: List[VariantConfig]
    cases: List[Dict]
    source_plans: Optional[List[str]] = None
    source_cases: Optional[List[str]] = None


class ComparisonGroup(BaseModel):
    """
    对比组记录模型

    Attributes:
        group_id: 对比组唯一标识符
        group_name: 对比组名称
        variants: 变体配置列表
        task_ids: 已创建的变体任务 ID 列表
        status: 对比组状态（pending、running、completed、partial、failed）
        created_at: 创建时间（ISO 格式字符串）
    """
    group_id: str
    group_name: str
    variants: List[VariantConfig]
    task_ids: List[str]
    status: str
    created_at: str
