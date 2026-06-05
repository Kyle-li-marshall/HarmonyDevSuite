"""
提示词管理数据模型
"""

from pydantic import BaseModel, Field
from typing import Literal, Optional


class AnalysisPrompt(BaseModel):
    id: str
    name: str
    category: Literal["case", "task", "execute"]
    content: str
    is_default: bool = False
    created_at: str
    updated_at: str


class CreatePromptRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: Literal["case", "task", "execute"]
    content: str = Field(min_length=1)
    is_default: bool = False


class UpdatePromptRequest(BaseModel):
    name: Optional[str] = None
    category: Optional[Literal["case", "task", "execute"]] = None
    content: Optional[str] = None
    is_default: Optional[bool] = None
