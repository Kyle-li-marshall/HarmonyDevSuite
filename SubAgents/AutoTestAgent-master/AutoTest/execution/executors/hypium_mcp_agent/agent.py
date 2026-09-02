"""HypiumMCPAgent - Agent using HypiumMCP tools."""

from collections.abc import Callable
from typing import Any

from AutoTest.common.config import AgentConfig, ModelConfig
from AutoTest.common.protocols.device_protocol import DeviceProtocol
from AutoTest.common.protocols.tool_executor import ToolExecutor
from AutoTest.execution.executors.agents_factory import AgentFactory
from AutoTest.execution.executors.base_agent import BaseAgent
from AutoTest.execution.executors.engine import MCPExecutionEngine
from AutoTest.execution.executors.engine.tool_executors import CompositeToolExecutor, FunctionToolExecutor

from .custom_tools import get_custom_tools
from .mcp_extension import MCPExtension


@AgentFactory.register("hypium_mcp_agent")
class HypiumMCPAgent(BaseAgent):
    """
    HypiumMCPAgent - Uses HypiumMCP tools for UI automation.

    组合 :class:`MCPExecutionEngine` 承载感知/决策/执行循环，自身仅做
    工具执行器装配与属性透传。It provides:
    - Complete logging system
    - Report generation
    - Token usage statistics
    - Streaming response handling
    """

    def __init__(
        self,
        model_config: ModelConfig,
        agent_config: AgentConfig,
        device: DeviceProtocol,
        confirmation_callback: Callable[[str], bool] | None = None,
        thinking_callback: Callable[[str], None] | None = None,
        report_generator=None,
    ):
        """
        Initialize HypiumMCPAgent.

        Args:
            model_config: Model configuration
            agent_config: Agent configuration
            device: Device protocol instance
            confirmation_callback: Optional callback for user confirmations
            thinking_callback: Optional callback for thinking content
            report_generator: Optional report generator
        """
        super().__init__(
            model_config=model_config,
            agent_config=agent_config,
            device=device,
            confirmation_callback=confirmation_callback,
            thinking_callback=thinking_callback,
            report_generator=report_generator,
        )

        report_path = None
        if report_generator and getattr(report_generator, "report_dir", None):
            report_path = str(report_generator.report_dir)

        # 底层 HypiumMCP 连接（可被 ToolPlayer 回放与 SkillSubAgent 复用）
        self._mcp_extension = MCPExtension(
            device=device,
            special_test=agent_config.special_test_enabled,
            report_path=report_path,
        )
        # MCP 工具 + 自定义工具统一包装为中性 ToolExecutor
        self._tool_executor = CompositeToolExecutor(
            self._mcp_extension,
            FunctionToolExecutor(get_custom_tools()),
        )

        self._engine = MCPExecutionEngine(
            model_config=model_config,
            agent_config=agent_config,
            device=device,
            confirmation_callback=confirmation_callback,
            thinking_callback=thinking_callback,
            report_generator=report_generator,
            tool_executor=self._tool_executor,
        )

    def run(self, task: str) -> str:
        """Run the agent to complete the given task."""
        return self._engine.run(task)

    def reset(self) -> None:
        """Reset the agent internal state."""
        self._engine.reset()

    @property
    def step_count(self) -> int:
        """Get the current step count."""
        return self._engine.step_count

    @property
    def screenshot(self) -> list[Any]:
        """Get the list of screenshots taken during execution."""
        return self._engine.screenshot

    @property
    def context(self) -> list[dict[str, Any]]:
        """Get the current conversation context (messages)."""
        return self._engine.context

    @property
    def is_running(self) -> bool:
        """Check if the agent is currently running a task."""
        return self._engine.is_running

    @property
    def history(self) -> list[str]:
        """Get the execution history."""
        return self._engine.history

    @property
    def tool_executor(self) -> ToolExecutor:
        """Get the composite tool executor (MCP + custom tools), reusable by sub-agents."""
        return self._tool_executor
