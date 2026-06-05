"""
通用分页响应模型

为列表类 API 提供统一的分页响应格式。
"""

from typing import TypeVar, Generic, List
from pydantic import BaseModel

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    """
    通用分页响应

    Attributes:
        items: 当前页数据列表
        total: 符合条件的总记录数
        page: 当前页码（从 1 开始）
        page_size: 每页大小
    """
    items: List[T]
    total: int
    page: int
    page_size: int
