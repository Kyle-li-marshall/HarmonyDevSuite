"""
端到端测试：模拟 dashboard 后端场景

验证目标：
1. dashboard 后端以 dashboard\backend\ 为 cwd 启动时，hypium_mcp 仍使用项目根目录
2. 日志文件创建在项目根目录而非 dashboard\backend\
3. 整个流程不依赖父进程的 cwd
"""

import os
import sys
import asyncio
import tempfile
import shutil
from pathlib import Path
from unittest.mock import Mock, patch, AsyncMock

# 添加项目根目录到 Python 路径
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def test_webui_backend_scenario():
    """
    模拟 dashboard 后端场景：
    - dashboard 后端以 dashboard\backend\ 为 cwd 启动
    - HarmonyMCPAdapter 应该使用项目根目录作为 hypium_mcp 的 cwd
    """
    original_cwd = os.getcwd()
    webui_backend_dir = PROJECT_ROOT / "dashboard" / "backend"
    
    try:
        # 切换到 dashboard backend 目录（模拟 dashboard 后端的启动环境）
        if webui_backend_dir.exists():
            os.chdir(webui_backend_dir)
        else:
            # 如果目录不存在，创建临时目录模拟
            temp_dir = tempfile.mkdtemp()
            os.chdir(temp_dir)
        
        current_cwd = os.getcwd()
        print(f"当前 cwd: {current_cwd}")
        print(f"项目根目录: {PROJECT_ROOT}")
        
        from AutoTest.single_agent.mcp.harmony_adapter import HarmonyMCPAdapter
        from AutoTest.utils.path_utils import find_project_root
        
        # 验证 find_project_root 能找到正确的项目根目录
        detected_root = find_project_root()
        assert str(detected_root) == str(PROJECT_ROOT), \
            f"find_project_root should find {PROJECT_ROOT}, got: {detected_root}"
        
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
                    
                    # 验证 Popen 参数
                    assert mock_popen.called, "Popen should be called"
                    call_kwargs = mock_popen.call_args.kwargs
                    
                    # 关键验证：cwd 必须是项目根目录，不是当前 cwd
                    assert 'cwd' in call_kwargs, "Popen must have cwd parameter"
                    assert call_kwargs['cwd'] == str(PROJECT_ROOT), \
                        f"Popen cwd should be project root ({PROJECT_ROOT}), not current cwd ({current_cwd})"
                    
                    # 验证日志文件路径
                    if hasattr(adapter, '_log_file') and adapter._log_file is not None:
                        log_path = adapter._log_file.name
                        expected_log_path = str(PROJECT_ROOT / "hypium_mcp.log")
                        
                        assert log_path == expected_log_path, \
                            f"Log file should be at {expected_log_path}, got: {log_path}"
                        
                        # 验证日志文件不在 dashboard backend 目录下
                        assert not log_path.startswith(str(webui_backend_dir)), \
                            f"Log file should NOT be in dashboard backend directory: {log_path}"
                        
                        adapter._close_log_file()
                    
                    print("✓ dashboard 后端场景验证通过")
                    print(f"  - 父进程 cwd: {current_cwd}")
                    print(f"  - hypium_mcp cwd: {call_kwargs['cwd']}")
                    print(f"  - 日志文件路径: {log_path if hasattr(adapter, '_log_file') else 'N/A'}")
                    
                finally:
                    loop.close()
    
    finally:
        os.chdir(original_cwd)
        # 清理临时目录（如果创建了）
        if 'temp_dir' in locals():
            try:
                shutil.rmtree(temp_dir)
            except Exception:
                pass


def test_autotest_direct_run_scenario():
    """
    模拟 AutoTest 直接运行场景：
    - 用户在项目根目录运行 python -m AutoTest
    - cwd 就是项目根目录
    - 验证行为一致
    """
    original_cwd = os.getcwd()
    
    try:
        # 切换到项目根目录（模拟直接运行 AutoTest）
        os.chdir(PROJECT_ROOT)
        
        current_cwd = os.getcwd()
        print(f"当前 cwd: {current_cwd}")
        
        from AutoTest.single_agent.mcp.harmony_adapter import HarmonyMCPAdapter
        from AutoTest.utils.path_utils import find_project_root
        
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
                    
                    # 验证 Popen 参数
                    assert mock_popen.called, "Popen should be called"
                    call_kwargs = mock_popen.call_args.kwargs
                    
                    # cwd 应该是项目根目录
                    assert call_kwargs['cwd'] == str(PROJECT_ROOT), \
                        f"Popen cwd should be project root"
                    
                    print("✓ AutoTest 直接运行场景验证通过")
                    print(f"  - 父进程 cwd: {current_cwd}")
                    print(f"  - hypium_mcp cwd: {call_kwargs['cwd']}")
                    
                    adapter._close_log_file()
                    
                finally:
                    loop.close()
    
    finally:
        os.chdir(original_cwd)


if __name__ == "__main__":
    print("=" * 60)
    print("场景1: dashboard 后端（cwd = dashboard\\backend\\）")
    print("=" * 60)
    test_webui_backend_scenario()
    
    print("\n" + "=" * 60)
    print("场景2: AutoTest 直接运行（cwd = 项目根目录）")
    print("=" * 60)
    test_autotest_direct_run_scenario()
    
    print("\n" + "=" * 60)
    print("所有端到端测试通过")
    print("=" * 60)
