"""通用 Token 使用量数据模型"""

from dataclasses import dataclass


@dataclass
class TokenUsage:
    """Token使用信息

    reasoning_tokens 包含在 output_tokens 中（推理模型的隐藏推理消耗）
    cached_tokens 包含在 input_tokens 中（缓存命中部分价格不同）
    """
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    reasoning_tokens: int = 0
    cached_tokens: int = 0

    def to_dict(self) -> dict:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
            "reasoning_tokens": self.reasoning_tokens,
            "cached_tokens": self.cached_tokens,
        }