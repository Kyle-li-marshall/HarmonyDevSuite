"""
测试 _ensure_service_running 的 force_restart 参数

验证目标：
1. force_restart=False 时使用 HTTP 健康检查（不主动调用设备）
2. force_restart=True 时强制杀掉进程并重启（用于重连场景）
3. 不再调用 _verify_device_connectivity（已删除）
"""

import os
import sys
import asyncio
from pathlib import Path
from unittest.mock import Mock, patch, AsyncMock, call

# 添加项目根目录到 Python 路径
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def test_force_restart_false_uses_health_check():
    """测试 force_restart=False 使用 HTTP 健康检查"""
    from AutoTest.single_agent.mcp.base_adapter import MCPDeviceAdapter
    
    class TestAdapter(MCPDeviceAdapter):
        platform = "test"
        def get_default_server_url(self): return "http://localhost:8000"
        def get_mcp_service_port(self): return 8000
        async def check_service_health(self, url): return (True, "healthy")
        async def start_mcp_service(self): return ""
        async def reset(self, app_package=None): pass
        async def get_screenshot(self):
            from AutoTest.devices.device_protocol import Screenshot
            return Screenshot(base64_data="", layout_data="", width=1080, height=1920, screenshot_path=None)
    
    adapter = TestAdapter(device_sn="test", ip="127.0.0.1", port=8000)
    
    with patch.object(adapter, 'check_service_health', new_callable=AsyncMock) as mock_health:
        mock_health.return_value = (True, "healthy")
        
        with patch.object(adapter, 'kill_process_by_port') as mock_kill:
            with patch.object(adapter, 'start_mcp_service', new_callable=AsyncMock) as mock_start:
                loop = asyncio.new_event_loop()
                try:
                    loop.run_until_complete(adapter._ensure_service_running(force_restart=False))
                    
                    # 验证调用了健康检查
                    assert mock_health.called, "check_service_health should be called"
                    
                    # 验证没有杀掉进程（因为服务健康）
                    assert not mock_kill.called, "kill_process_by_port should NOT be called when service is healthy"
                    
                    # 验证没有启动新服务
                    assert not mock_start.called, "start_mcp_service should NOT be called when service is healthy"
                    
                    print("✓ force_restart=False 使用健康检查验证通过")
                    
                finally:
                    loop.close()


def test_force_restart_true_kills_and_restarts():
    """测试 force_restart=True 强制杀掉进程并重启"""
    from AutoTest.single_agent.mcp.base_adapter import MCPDeviceAdapter
    
    class TestAdapter(MCPDeviceAdapter):
        platform = "test"
        def get_default_server_url(self): return "http://localhost:8000"
        def get_mcp_service_port(self): return 8000
        async def check_service_health(self, url): return (True, "healthy")
        async def start_mcp_service(self): return ""
        async def reset(self, app_package=None): pass
        async def get_screenshot(self):
            from AutoTest.devices.device_protocol import Screenshot
            return Screenshot(base64_data="", layout_data="", width=1080, height=1920, screenshot_path=None)
    
    adapter = TestAdapter(device_sn="test", ip="127.0.0.1", port=8000)
    
    with patch.object(adapter, 'check_service_health', new_callable=AsyncMock) as mock_health:
        with patch.object(adapter, 'kill_process_by_port') as mock_kill:
            with patch.object(adapter, 'start_mcp_service', new_callable=AsyncMock) as mock_start:
                loop = asyncio.new_event_loop()
                try:
                    loop.run_until_complete(adapter._ensure_service_running(force_restart=True))
                    
                    # 验证没有调用健康检查（强制重启跳过健康检查）
                    assert not mock_health.called, "check_service_health should NOT be called with force_restart=True"
                    
                    # 验证杀掉了端口进程
                    assert mock_kill.called, "kill_process_by_port should be called"
                    mock_kill.assert_called_once_with(8000)
                    
                    # 验证启动了新服务
                    assert mock_start.called, "start_mcp_service should be called"
                    
                    print("✓ force_restart=True 强制重启验证通过")
                    
                finally:
                    loop.close()


def test_no_verify_device_connectivity():
    """测试 _verify_device_connectivity 方法已被删除"""
    from AutoTest.single_agent.mcp.base_adapter import MCPDeviceAdapter
    
    # 验证方法不存在
    assert not hasattr(MCPDeviceAdapter, '_verify_device_connectivity'), \
        "_verify_device_connectivity should be removed"
    
    print("✓ _verify_device_connectivity 已删除验证通过")


def test_call_mcp_tool_uses_force_restart():
    """测试 call_mcp_tool 重连时使用 force_restart=True"""
    from AutoTest.single_agent.mcp.base_adapter import MCPDeviceAdapter
    
    class TestAdapter(MCPDeviceAdapter):
        platform = "test"
        def get_default_server_url(self): return "http://localhost:8000"
        def get_mcp_service_port(self): return 8000
        async def check_service_health(self, url): return (True, "healthy")
        async def start_mcp_service(self): return ""
        async def reset(self, app_package=None): pass
        async def get_screenshot(self):
            from AutoTest.devices.device_protocol import Screenshot
            return Screenshot(base64_data="", layout_data="", width=1080, height=1920, screenshot_path=None)
    
    adapter = TestAdapter(device_sn="test", ip="127.0.0.1", port=8000)
    
    # 模拟 _mcp_server 已初始化
    mock_server = Mock()
    mock_server.call_tool = AsyncMock(side_effect=Exception("Connection failed"))
    mock_server.cleanup = AsyncMock()
    adapter._mcp_server = mock_server
    
    with patch.object(adapter, '_ensure_service_running', new_callable=AsyncMock) as mock_ensure:
        with patch.object(adapter, '_create_mcp_server') as mock_create:
            mock_new_server = Mock()
            mock_new_server.__aenter__ = AsyncMock(return_value=mock_new_server)
            mock_new_server.call_tool = AsyncMock(return_value="success")
            mock_create.return_value = mock_new_server
            
            loop = asyncio.new_event_loop()
            try:
                result = loop.run_until_complete(adapter.call_mcp_tool("test_tool", {}))
                
                # 验证 _ensure_service_running 被调用且使用了 force_restart=True
                assert mock_ensure.called, "_ensure_service_running should be called"
                call_kwargs = mock_ensure.call_args.kwargs
                assert call_kwargs.get('force_restart') == True, \
                    f"_ensure_service_running should be called with force_restart=True, got: {call_kwargs}"
                
                print("✓ call_mcp_tool 使用 force_restart=True 验证通过")
                
            finally:
                loop.close()


if __name__ == "__main__":
    test_force_restart_false_uses_health_check()
    test_force_restart_true_kills_and_restarts()
    test_no_verify_device_connectivity()
    test_call_mcp_tool_uses_force_restart()
    print("\n所有 force_restart 测试通过")
