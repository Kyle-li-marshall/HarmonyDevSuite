"""中性工具执行器组合：函数工具与复合执行器。

为执行引擎提供 provider 无关的工具聚合能力：

- :class:`FunctionToolExecutor` 把一批纯函数（含 name/description/params_schema）
  包装为 :class:`~AutoTest.common.protocols.tool_executor.ToolExecutor`。
- :class:`CompositeToolExecutor` 将多个 ToolExecutor 合并为一个，
  供决策层按工具名路由派发（如 MCP 工具 + 技能工具）。
"""

from collections.abc import Callable
import traceback
from typing import Any

from AutoTest.common.protocols.tool_executor import ToolCallResult, ToolDefinition, ToolExecutor
from AutoTest.execution.tools.mcp_tools.tool_output import parse_tool_output


class FunctionToolExecutor:
    """把函数工具列表包装为 ToolExecutor。

    ``tools`` 中每项为 dict：``name`` / ``description`` / ``params_schema`` / ``func``。
    工具产出若为统一格式 JSON（含 success 字段），success/error 以产出内容为准；
    纯文本产出视为成功（异常由 except 分支兜底）。
    """

    def __init__(self, tools: list[dict[str, Any]]):
        self._tools: dict[str, dict[str, Any]] = {t["name"]: t for t in tools}

    def list_tools(self) -> list[ToolDefinition]:
        return [
            ToolDefinition(name=t["name"], description=t["description"], input_schema=t["params_schema"])
            for t in self._tools.values()
        ]

    def call_tool(self, name: str, args: dict[str, Any]) -> ToolCallResult:
        tool = self._tools.get(name)
        if tool is None:
            raise KeyError(f"Function tool '{name}' not found")
        func: Callable = tool["func"]
        try:
            output = func(**args)
            payload = parse_tool_output(output)
            if payload is not None:
                return ToolCallResult(
                    output=output, success=bool(payload.get("success")), error_msg=payload.get("error")
                )
            return ToolCallResult(output=output, success=True)
        except Exception as e:
            return ToolCallResult(output=str(e), success=False, error_msg=traceback.format_exc())


class CompositeToolExecutor:
    """合并多个 ToolExecutor，按工具名路由到首个持有该工具的 executor。"""

    def __init__(self, *executors: ToolExecutor):
        self._executors: list[ToolExecutor] = list(executors)
        self._owner: dict[str, ToolExecutor] = {}

    def _ensure_owners(self) -> None:
        if self._owner:
            return
        for executor in self._executors:
            for tool in executor.list_tools():
                self._owner.setdefault(tool.name, executor)

    def list_tools(self) -> list[ToolDefinition]:
        self._ensure_owners()
        tools: list[ToolDefinition] = []
        for executor in self._executors:
            tools.extend(executor.list_tools())
        return tools

    def call_tool(self, name: str, args: dict[str, Any]) -> ToolCallResult:
        self._ensure_owners()
        owner = self._owner.get(name)
        if owner is None:
            raise KeyError(f"Tool '{name}' not found in any executor")
        return owner.call_tool(name, args)
