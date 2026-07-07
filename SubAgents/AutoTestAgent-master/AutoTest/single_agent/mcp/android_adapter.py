"""Android MCP设备适配器

使用mobile-next/mobile-mcp服务驱动Android设备。

启动方式：
    npx -y @mobilenext/mobile-mcp@latest --listen 8002

环境要求：
    Node.js 22+（需要npx命令）
    ADB已安装并设备已连接
    Android模拟器或真机

MCP服务URL：
    http://127.0.0.1:8002/mcp（SSE服务器模式）

关键工具：
    mobile_list_available_devices      # 设备列表
    mobile_take_screenshot             # 截图
    mobile_list_elements_on_screen     # UI元素列表
    mobile_click_on_screen_at_coordinates  # 点击
    mobile_launch_app                  # 启动应用
"""

import asyncio
import base64
import os
import subprocess
import sys
from typing import Any, Dict, Optional

import httpx
from mcp.types import ImageContent

from AutoTest.devices.device_protocol import Screenshot
from AutoTest.logger import logger
from AutoTest.utils.path_utils import find_project_root
from .base_adapter import MCPDeviceAdapter


class AndroidMCPAdapter(MCPDeviceAdapter):
    """Android设备MCP适配器
    
    使用mobile-next/mobile-mcp驱动Android设备。
    
    Attributes:
        platform: "android"
        MCP_SERVICE_PORT: MCP服务端口（默认8002）
        SCREENSHOT_TOOL_NAME: "mobile_take_screenshot"
    """
    
    platform = "android"
    MCP_SERVICE_PORT = 8002  # Android使用8002端口
    SCREENSHOT_TOOL_NAME = "mobile_take_screenshot"
    LIST_DEVICES_TOOL_NAME = "mobile_list_available_devices"
    
    def get_default_server_url(self) -> str:
        """获取默认MCP服务URL
        
        Returns:
            "http://127.0.0.1:8002/mcp"（IPv4地址）
        """
        return f"http://127.0.0.1:{self.MCP_SERVICE_PORT}/mcp"
    
    def get_mcp_service_port(self) -> int:
        """获取MCP服务监听端口
        
        Returns:
            8002
        """
        return self.MCP_SERVICE_PORT
    
    def use_sse_transport(self) -> bool:
        """使用SSE传输协议（HTTP+SSE，旧版MCP协议）
        
        mobile-mcp使用 --listen 启动SSE服务器（旧版协议）
        
        Returns:
            True: 使用MCPServerSse
        """
        return True
    
    async def check_service_health(self, server_url: str) -> tuple[bool, str]:
        """检查mobile-mcp服务是否运行
        
        简化健康检查：检查进程是否存活和端口是否监听
        
        Args:
            server_url: MCP服务URL
        
        Returns:
            tuple[bool, str]:
                - bool: True表示服务健康，False表示需要重启
                - str: 状态描述
        """
        import subprocess
        
        try:
            # 检查进程是否存活
            if self._mcp_process and self._mcp_process.poll() is None:
                # 进程存活，检查端口监听（使用netstat）
                result = subprocess.run(
                    ["netstat", "-ano"],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                
                # 检查端口是否监听
                port_str = f":{self.MCP_SERVICE_PORT}"
                if port_str in result.stdout and "LISTENING" in result.stdout and "0.0.0.0" in result.stdout:
                    return True, "healthy"
                else:
                    return False, "not_running"
            else:
                # 进程不存在或已退出
                return False, "not_running"
        
        except subprocess.TimeoutExpired:
            return False, "timeout"
        
        except Exception as e:
            logger.warning(f"[android] 服务健康检查异常：{e}")
            return False, "error"
    
    async def start_mcp_service(self) -> str:
        """启动mobile-mcp服务
        
        流程：
        1. 终止旧进程（如果端口被占用）
        2. 设置ADB环境变量（确保mobile-mcp能找到设备）
        3. 启动新进程（--listen模式）
        4. 等待服务就绪（端口监听检查）
        
        Returns:
            MCP服务URL
        
        Raises:
            RuntimeError: 服务启动失败
        """
        port = self.MCP_SERVICE_PORT
        
        # 清理端口占用
        self.kill_process_by_port(port)
        await asyncio.sleep(1)
        
        # 设置环境变量
        env = os.environ.copy()
        
        # 设置设备序列号环境变量
        if self._device_sn:
            env["ANDROID_SERIAL"] = self._device_sn
        
        try:
            # 启动mobile-mcp进程（SSE模式）
            project_root = str(find_project_root())
            log_path = os.path.join(project_root, "mobile_mcp.log")
            self._log_file = open(log_path, "w", encoding="utf-8")
            
            # Windows需要使用npx.cmd
            npx_cmd = "npx.cmd" if sys.platform == "win32" else "npx"
            
            # 监听IPv4地址（0.0.0.0:port），确保可以被Python客户端连接
            self._mcp_process = subprocess.Popen(
                [
                    npx_cmd,
                    "-y",
                    "@mobilenext/mobile-mcp@latest",
                    "--listen",
                    f"0.0.0.0:{self.MCP_SERVICE_PORT}"
                ],
                stdout=self._log_file,
                stderr=subprocess.STDOUT,
                text=True,
                env=env,
                cwd=project_root,
            )
            
            logger.info(f"[android] mobile-mcp进程已启动（PID: {self._mcp_process.pid}, cwd={project_root}, IPv4监听：0.0.0.0:{self.MCP_SERVICE_PORT}）")
            if self._device_sn:
                logger.info(f"[android] 设备序列号：{self._device_sn}")
        
        except FileNotFoundError:
            self._close_log_file()
            raise RuntimeError(
                "npx未安装，请先安装Node.js 22+: https://nodejs.org/"
            )
        
        except PermissionError:
            self._close_log_file()
            raise RuntimeError("无权限执行npx，请检查环境配置")
        
        except Exception as e:
            self._close_log_file()
            raise RuntimeError(f"mobile-mcp启动失败: {e}")
        
        server_url = self.get_default_server_url()
        
        for attempt in range(20):  # 增加超时时间到20秒
            await asyncio.sleep(1)
            is_healthy, status = await self.check_service_health(server_url)
            
            if is_healthy:
                logger.info(f"[android] mobile-mcp服务就绪（{attempt + 1}秒）")
                return server_url
        
        raise RuntimeError(
            f"mobile-mcp服务启动超时（20秒），"
            f"请检查端口{self.MCP_SERVICE_PORT}是否被占用，"
            f"或查看日志文件：mobile_mcp.log"
        )
    
    async def call_mcp_tool(self, tool_name: str, args: Optional[Dict] = None, timeout: float = 60.0, retry_on_failure: bool = True) -> Any:
        """调用MCP工具（自动注入device参数）
        
        mobile-mcp工具需要device参数（设备ID），此处自动注入。
        
        Args:
            tool_name: 工具名称
            args: 工具参数（可选）
            timeout: 超时时间（秒）
            retry_on_failure: 失败后是否重试
        
        Returns:
            工具调用结果
        """
        if args is None:
            args = {}
        
        if "device" not in args and self._device_sn:
            args["device"] = self._device_sn
        
        return await super().call_mcp_tool(tool_name, args, timeout, retry_on_failure)
    
    async def get_screenshot(self) -> Screenshot:
        """获取屏幕截图
        
        mobile-mcp的mobile_take_screenshot工具返回ImageContent
        
        Returns:
            Screenshot对象
        """
        base64_data = ""
        
        result = await self.call_mcp_tool(self.SCREENSHOT_TOOL_NAME)
        
        if result.content and len(result.content) > 0:
            content_item = result.content[0]
            
            if isinstance(content_item, ImageContent):
                base64_data = content_item.data
                logger.debug(f"[android] 截图已获取（{len(base64_data)} bytes）")
        
        return Screenshot(
            base64_data=base64_data,
            layout_data="",  # 暂不获取布局
            width=1080,
            height=1920,
            screenshot_path=None,
        )
    
    async def reset(self, app_package: Optional[str] = None) -> None:
        """重置应用状态（返回桌面）
        
        通过按下HOME键返回桌面，清理当前应用状态。

        Args:
            app_package: 被测应用包名。Android 暂不按包名单独终止，
                保留以与基类签名对齐；当前仍通过 HOME 键返回桌面。
        """
        try:
            # 按下HOME键返回桌面
            await self.call_mcp_tool(
                "mobile_press_button",
                args={"button": "HOME"},
                timeout=30.0,
                retry_on_failure=False
            )
            logger.info(f"[android] 已按下HOME键返回桌面")
        except Exception as e:
            logger.warning(f"[android] reset失败: {e}")