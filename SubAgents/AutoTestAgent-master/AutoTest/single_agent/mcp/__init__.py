"""MCP设备适配器包

提供基于MCP协议的设备适配器架构，支持HarmonyOS和Android设备。

核心组件：
- MCPDeviceAdapter: 抽象基类，定义设备适配器接口
- HarmonyMCPAdapter: 鸿蒙设备适配器（使用hypium_mcp）
- AndroidMCPAdapter: 安卓设备适配器（使用android_mcp）
- adapter_factory: 工厂方法，根据设备类型创建适配器
- local_tools: 本地辅助工具（wait, load_skill）

使用方式：
    from AutoTest.single_agent.mcp import create_adapter_from_device_info
    
    adapter = create_adapter_from_device_info(device_sn, ip, port, config)
    async with adapter:
        agent = Agent(mcp_servers=[adapter.mcp_server], tools=[wait, load_skill])
        result = await Runner.run(agent, task, hooks=hooks)
"""

from .base_adapter import MCPDeviceAdapter
from .harmony_adapter import HarmonyMCPAdapter
from .android_adapter import AndroidMCPAdapter
from .adapter_factory import create_adapter, create_adapter_from_device_info, create_adapter_from_class_path, register_adapter
from .local_tools import wait, load_skill

__all__ = [
    "MCPDeviceAdapter",
    "HarmonyMCPAdapter",
    "AndroidMCPAdapter",
    "create_adapter",
    "create_adapter_from_device_info",
    "create_adapter_from_class_path",
    "register_adapter",
    "wait",
    "load_skill",
]