"""
API 录制数据模型
"""

from pydantic import BaseModel
from typing import Optional, List, Dict, Any


class ApiRecordSummary(BaseModel):
    """API 录制摘要（列表视图）"""
    id: int
    run_id: Optional[str] = None
    step_number: Optional[int] = None
    timestamp: str
    model: str
    source: str
    is_stream: bool
    duration_ms: int
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    error: Optional[str] = None
    response_truncated: bool = False
    request_preview: str = ""
    response_preview: str = ""


class ApiRecordDetail(BaseModel):
    """API 录制详情（完整请求/响应）"""
    id: int
    run_id: Optional[str] = None
    step_number: Optional[int] = None
    timestamp: str
    model: str
    source: str
    is_stream: bool
    duration_ms: int
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    error: Optional[str] = None
    response_truncated: bool = False
    request_params: Dict[str, Any]
    response_data: Dict[str, Any]
