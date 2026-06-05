"""
分析相关数据模型
"""

from pydantic import BaseModel


class AnalyzeRequest(BaseModel):
    report_data: dict
    report_dir: str = ""


class AnalyzeTaskRequest(BaseModel):
    task_id: str
