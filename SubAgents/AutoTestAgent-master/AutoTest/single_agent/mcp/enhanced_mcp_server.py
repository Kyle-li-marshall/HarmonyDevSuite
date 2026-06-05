from typing import Callable, Optional, List

from agents.mcp import MCPServerStreamableHttp
from agents.mcp.server import ToolFilterContext


def create_allowlist_filter(allowed_tool_names: List[str]) -> Callable[[ToolFilterContext, object], bool]:
    def filter_func(context: ToolFilterContext, tool: object) -> bool:
        return getattr(tool, "name", None) in allowed_tool_names
    return filter_func


def create_blocklist_filter(blocked_tool_names: List[str]) -> Callable[[ToolFilterContext, object], bool]:
    def filter_func(context: ToolFilterContext, tool: object) -> bool:
        return getattr(tool, "name", None) not in blocked_tool_names
    return filter_func


def create_combined_filter(
    allowed_tool_names: Optional[List[str]] = None,
    blocked_tool_names: Optional[List[str]] = None
) -> Callable[[ToolFilterContext, object], bool]:
    def filter_func(context: ToolFilterContext, tool: object) -> bool:
        tool_name = getattr(tool, "name", None)
        if allowed_tool_names is not None and tool_name not in allowed_tool_names:
            return False
        if blocked_tool_names is not None and tool_name in blocked_tool_names:
            return False
        return True
    return filter_func

DEFAULT_BLOCKED_TOOLS = ["screenshot", "layout", "generate_report", "start_data_collect", "stop_data_collect", "stop_all_apps"]
_default_tool_filter = create_blocklist_filter(blocked_tool_names=DEFAULT_BLOCKED_TOOLS)

class EnhancedMCPServerStreamableHttp(MCPServerStreamableHttp):
    CLEAN_UP_TOOL_NAME = "mcp_clean_up"

    def __init__(
        self,
        tool_filter: Optional[Callable[[ToolFilterContext, object], bool]] = None,
        **kwargs
    ):
        self._custom_tool_filter = tool_filter if tool_filter is not None else _default_tool_filter
        super().__init__(tool_filter=self._custom_tool_filter, **kwargs)

    async def cleanup(self):
        await self.call_tool(self.CLEAN_UP_TOOL_NAME, {})
        return await super().cleanup()

