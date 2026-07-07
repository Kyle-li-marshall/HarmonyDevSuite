"""
测试 HarmonyMCPAdapter 的工作目录管理

验证目标：
1. start_mcp_service() 使用项目根目录作为 cwd
2. 日志文件创建在项目根目录下
3. cwd 不受父进程 cwd 影响
"""

import os
import sys
import tempfile
import asyncio
from pathlib import Path
from unittest.mock import Mock, patch, AsyncMock, MagicMock

# 添加项目根目录到 Python 路径
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def test_log_file_path_is_absolute():
    """测试日志文件路径是绝对路径且位于项目根目录"""
    from AutoTest.single_agent.mcp.harmony_adapter import HarmonyMCPAdapter
    from AutoTest.utils.path_utils import find_project_root
    
    adapter = HarmonyMCPAdapter(device_sn="test_device", ip="127.0.0.1", port=8710)
    
    project_root = str(find_project_root())
    expected_log_path = os.path.join(project_root, "hypium_mcp.log")
    
    with patch('subprocess.Popen') as mock_popen:
        mock_process = Mock()
        mock_process.pid = 12345
        mock_process.poll.return_value = None
        mock_popen.return_value = mock_process
        
        with patch.object(adapter, 'check_service_health', new_callable=AsyncMock) as mock_health:
            mock_health.return_value = (True, "healthy")
            
            loop = asyncio.new_event_loop()
            try:
                result_url = loop.run_until_complete(adapter.start_mcp_service())
                
                # 验证 Popen 被调用且参数正确
                assert mock_popen.called, "Popen should be called"
                call_kwargs = mock_popen.call_args.kwargs
                
                # 验证 cwd 参数
                assert 'cwd' in call_kwargs, "Popen must have cwd parameter"
                assert call_kwargs['cwd'] == project_root, \
                    f"Popen cwd should be project root ({project_root}), got: {call_kwargs['cwd']}"
                
                # 验证 stdout/stderr 指向正确的日志文件
                if hasattr(adapter, '_log_file') and adapter._log_file is not None:
                    log_path = adapter._log_file.name
                    assert os.path.isabs(log_path), f"Log path must be absolute, got: {log_path}"
                    assert log_path == expected_log_path, \
                        f"Log file should be at {expected_log_path}, got: {log_path}"
                    
                    # 清理
                    adapter._close_log_file()
                    assert adapter._log_file is None, "_close_log_file should set _log_file to None"
                    
            finally:
                loop.close()
    
    print("✓ 日志文件路径验证通过")
    print(f"  - 项目根目录: {project_root}")
    print(f"  - 预期日志路径: {expected_log_path}")


def test_cwd_independent_of_parent_process():
    """测试适配器 cwd 不受父进程工作目录影响"""
    original_cwd = os.getcwd()
    
    try:
        # 切换到不同的目录（模拟 dashboard backend 的 cwd）
        temp_dir = tempfile.mkdtemp()
        os.chdir(temp_dir)
        
        from AutoTest.single_agent.mcp.harmony_adapter import HarmonyMCPAdapter
        from AutoTest.utils.path_utils import find_project_root
        
        current_cwd = os.getcwd()
        project_root = str(find_project_root())
        
        # 确认当前 cwd 不是项目根目录
        assert current_cwd != project_root, "Test setup failed: cwd should differ from project root"
        
        adapter = HarmonyMCPAdapter(device_sn="test_device", ip="127.0.0.1", port=8710)
        
        with patch('subprocess.Popen') as mock_popen:
            mock_process = Mock()
            mock_process.pid = 12345
            mock_process.poll.return_value = None
            mock_popen.return_value = mock_process
            
            with patch.object(adapter, 'check_service_health', new_callable=AsyncMock) as mock_health:
                mock_health.return_value = (True, "healthy")
                
                loop = asyncio.new_event_loop()
                try:
                    result_url = loop.run_until_complete(adapter.start_mcp_service())
                    
                    # 验证 Popen 使用了项目根目录而非当前 cwd
                    assert mock_popen.called, "Popen should be called"
                    call_kwargs = mock_popen.call_args.kwargs
                    
                    assert call_kwargs['cwd'] == project_root, \
                        f"Popen cwd should use project root ({project_root}), not parent process cwd ({current_cwd})"
                    
                    print("✓ cwd 独立性验证通过")
                    print(f"  - 父进程 cwd: {current_cwd}")
                    print(f"  - Popen 使用 cwd: {call_kwargs['cwd']}")
                    
                    # 清理
                    adapter._close_log_file()
                    
                finally:
                    loop.close()
    
    finally:
        os.chdir(original_cwd)
        # 清理临时目录
        try:
            import shutil
            shutil.rmtree(temp_dir)
        except Exception:
            pass


def test_close_log_file_handles_none():
    """测试 _close_log_file 在 _log_file 为 None 时不会报错"""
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
    
    assert adapter._log_file is None, "Initial _log_file should be None"
    
    # 调用 _close_log_file 不应报错
    adapter._close_log_file()
    
    assert adapter._log_file is None, "_log_file should remain None after close"
    
    print("✓ _close_log_file(None) 安全关闭验证通过")


if __name__ == "__main__":
    test_log_file_path_is_absolute()
    test_cwd_independent_of_parent_process()
    test_close_log_file_handles_none()
    print("\n所有测试通过")
