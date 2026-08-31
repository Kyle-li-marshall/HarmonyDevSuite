"""底层 UI 工具执行器的中性协议。

执行引擎（executors/engine）只依赖本协议，不依赖具体 provider（如 HypiumMCP）。
任何 provider 只要实现 ``list_tools`` / ``call_tool`` 即可接入执行引擎，
从而支持多后端复用与 SkillSubAgent 的独立工具注入。
"""

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


@dataclass
class ToolDefinition:
    """单个工具的元数据，对应 OpenAI function-calling 工具定义所需字段。"""

    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass
class ToolCallResult:
    """单次工具调用的结果。"""

    output: str
    success: bool
    error_msg: str | None = None


@runtime_checkable
class ToolExecutor(Protocol):
    """底层 UI 工具执行器协议。

    实现方负责：枚举可用工具（含各自参数 schema）以及按名调用单个工具。
    """

    def list_tools(self) -> list[ToolDefinition]:
        """返回该执行器提供的全部工具定义。"""
        ...

    def call_tool(self, name: str, args: dict[str, Any]) -> ToolCallResult:
        """按名调用工具并返回结果。"""
        ...
