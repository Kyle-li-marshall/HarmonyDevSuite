"""
测试用例相关数据模型

定义了测试用例管理相关的数据模型，包括创建、更新、删除和AI解析模型。
"""

from pydantic import BaseModel, Field
from typing import Optional


class CaseRequest(BaseModel):
    """
    测试用例请求模型
    
    用于创建新的测试用例。
    
    Attributes:
        app_name: 应用名称
        bundle_name: 应用包名（Bundle ID）
        original_content: 原始内容，保留用户输入的完整文本
        test_steps: 测试步骤，结构化后的测试操作步骤
        domain: 测试域名，必须在 VALID_DOMAINS 中
    """
    app_name: str
    bundle_name: str
    original_content: str
    test_steps: str
    domain: str


class UpdateCaseRequest(CaseRequest):
    """
    更新测试用例请求模型
    
    继承自 CaseRequest，增加源文件和索引信息用于定位要更新的用例。
    
    Attributes:
        source: 源文件名（不含扩展名）
        index: 用例在文件中的索引位置
    """
    source: str = Field(alias="_source")
    index: int = Field(alias="_index")

    model_config = {"populate_by_name": True}


class BatchDeleteCasesRequest(BaseModel):
    """
    批量删除测试用例请求模型
    
    用于批量删除多个测试用例。
    
    Attributes:
        items: 要删除的用例列表，每个元素包含 _source 和 _index
    """
    items: list[dict]


class AIParseCasesRequest(BaseModel):
    """
    AI解析测试用例请求模型
    
    用于请求AI解析文本内容并生成结构化的测试用例。
    
    Attributes:
        content: 待解析的文本内容
    """
    content: str