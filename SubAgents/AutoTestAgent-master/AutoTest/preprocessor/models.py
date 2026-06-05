"""任务拆分数据模型"""

from dataclasses import dataclass, field
from typing import List, Optional

from AutoTest.models import TokenUsage


@dataclass
class StepDefinition:
    """步骤定义"""
    step_id: int
    description: str
    expected_result: str
    
    def to_text(self) -> str:
        """转换为文本格式"""
        return f"{self.step_id}. {self.description}(预期结果:{self.expected_result})"


@dataclass
class TaskSplitResult:
    """任务拆分结果"""
    original_task: str
    steps: List[StepDefinition]
    token_usage: Optional[TokenUsage] = None
    
    def to_prompt_text(self) -> str:
        """转换为提示词文本"""
        lines = []
        for step in self.steps:
            lines.append(step.to_text())
        return "\n".join(lines)
    
    def __str__(self) -> str:
        """字符串表示"""
        return self.to_prompt_text()