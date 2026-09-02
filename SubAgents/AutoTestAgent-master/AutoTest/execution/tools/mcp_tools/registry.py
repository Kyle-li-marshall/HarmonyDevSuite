"""MCP 工具注册基础设施：注册表、装饰器、驱动获取。"""

import asyncio

from agents import function_tool
from hypium import UiDriver

from AutoTest.common.runtime import runtime as agent_registry
from AutoTest.execution.skill.skill_manager import SkillManager

TOOL_REGISTRY: dict = {}
_CUSTOM_TOOLS_LOADED = False
CHAT_LOCK = asyncio.Lock()

skill_manager = SkillManager()


def collect_function_tool(func):
    """收集并注册 function_tool 函数到 TOOL_REGISTRY。"""
    decorated_func = function_tool(func)
    if func.__name__ not in TOOL_REGISTRY:
        TOOL_REGISTRY[func.__name__] = decorated_func
    return decorated_func


def get_registered_tools() -> list:
    """获取所有已注册的工具函数列表。"""
    return list(TOOL_REGISTRY.values())


def get_driver() -> UiDriver:
    """获取当前执行 Agent 的 UiDriver。"""
    executor_agent = agent_registry.get_executor_agent()
    hdc_device = executor_agent.device
    return hdc_device.driver
