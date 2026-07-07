"""iOS MCP设备适配器

使用mobile-next/mobile-mcp服务驱动iOS设备。

启动方式：
    npx -y @mobilenext/mobile-mcp@latest --listen 8003

环境要求：
    Node.js 22+（需要npx命令）
    Xcode和iOS模拟器或真机

MCP服务URL：
    http://127.0.0.1:8003/mcp（SSE服务器模式）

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
from .base_adapter import MCPDeviceAdapter


class IOSMCPAdapter(MCPDeviceAdapter):
    """iOS设备MCP适配器
    
    使用mobile-next/mobile-mcp驱动iOS设备。
    
    Attributes:
        platform: "ios"
        MCP_SERVICE_PORT: MCP服务端口（默认8003）
        SCREENSHOT_TOOL_NAME: "mobile_take_screenshot"
    """
    
    platform = "ios"
    MCP_SERVICE_PORT = 8003  # iOS使用8003端口
    SCREENSHOT_TOOL_NAME = "mobile_take_screenshot"
    LIST_DEVICES_TOOL_NAME = "mobile_list_available_devices"
    
    def get_default_server_url(self) -> str:
        """获取默认MCP服务URL
        
        Returns:
            "http://127.0.0.1:8003/mcp"（IPv4地址）
        """
        return f"http://127.0.0.1:{self.MCP_SERVICE_PORT}/mcp"
    
    def get_mcp_service_port(self) -> int:
        """获取MCP服务监听端口
        
        Returns:
            8003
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
            if self._mcp_process and self._mcp_process.poll() is None:
                result = subprocess.run(
                    ["netstat", "-ano"],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                
                port_str = f":{self.MCP_SERVICE_PORT}"
                if port_str in result.stdout and "LISTENING" in result.stdout and "0.0.0.0" in result.stdout:
                    return True, "healthy"
                else:
                    return False, "not_running"
            else:
                return False, "not_running"
        
        except subprocess.TimeoutExpired:
            return False, "timeout"
        
        except Exception as e:
            logger.warning(f"[ios] 服务健康检查异常：{e}")
            return False, "error"
    
    async def start_mcp_service(self) -> str:
        """启动mobile-mcp服务
        
        Returns:
            MCP服务URL
        
        Raises:
            RuntimeError: 服务启动失败
        """
        port = self.MCP_SERVICE_PORT
        
        self.kill_process_by_port(port)
        await asyncio.sleep(1)
        
        env = os.environ.copy()
        
        # iOS不设置ANDROID_HOME，但设置device ID环境变量
        if self._device_sn:
            env["DEVICE_ID"] = self._device_sn
            logger.info(f"[ios] 设备ID环境变量已设置: {self._device_sn}")
        
        try:
            log_file = open("mobile_mcp_ios.log", "w", encoding="utf-8")
            npx_cmd = "npx.cmd" if sys.platform == "win32" else "npx"
            
            self._mcp_process = subprocess.Popen(
                [
                    npx_cmd,
                    "-y",
                    "@mobilenext/mobile-mcp@latest",
                    "--listen",
                    f"0.0.0.0:{self.MCP_SERVICE_PORT}"
                ],
                stdout=log_file,
                stderr=subprocess.STDOUT,
                text=True,
                env=env
            )
            
            logger.info(f"[ios] mobile-mcp进程已启动（PID: {self._mcp_process.pid}, IPv4监听：0.0.0.0:{self.MCP_SERVICE_PORT}）")
            if self._device_sn:
                logger.info(f"[ios] 设备ID：{self._device_sn}")
        
        except FileNotFoundError:
            raise RuntimeError("npx未安装，请先安装Node.js 22+: https://nodejs.org/")
        
        except PermissionError:
            raise RuntimeError("无权限执行npx，请检查环境配置")
        
        except Exception as e:
            raise RuntimeError(f"mobile-mcp启动失败: {e}")
        
        server_url = self.get_default_server_url()
        
        for attempt in range(20):
            await asyncio.sleep(1)
            is_healthy, status = await self.check_service_health(server_url)
            
            if is_healthy:
                logger.info(f"[ios] mobile-mcp服务就绪（{attempt + 1}秒）")
                return server_url
        
        raise RuntimeError(
            f"mobile-mcp服务启动超时（20秒），"
            f"请检查端口{self.MCP_SERVICE_PORT}是否被占用"
        )
    
    async def call_mcp_tool(self, tool_name: str, args: Optional[Dict] = None, timeout: float = 60.0, retry_on_failure: bool = True) -> Any:
        """调用MCP工具（自动注入device参数）
        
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
        
        Returns:
            Screenshot对象
        """
        base64_data = ""
        
        result = await self.call_mcp_tool(self.SCREENSHOT_TOOL_NAME)
        
        if result.content and len(result.content) > 0:
            content_item = result.content[0]
            
            if isinstance(content_item, ImageContent):
                base64_data = content_item.data
                logger.debug(f"[ios] 截图已获取（{len(base64_data)} bytes）")
        
        return Screenshot(
            base64_data=base64_data,
            layout_data="",
            width=1080,
            height=1920,
            screenshot_path=None,
        )
    
    async def reset(self, app_package: Optional[str] = None) -> None:
        """重置应用状态（返回桌面）
        
        通过按下HOME键返回桌面，清理当前应用状态。

        Args:
            app_package: 被测应用包名。iOS 暂不按包名单独终止，
                保留以与基类签名对齐；当前仍通过 HOME 键返回桌面。
        """
        try:
            await self.call_mcp_tool(
                "mobile_press_button",
                args={"button": "HOME"},
                timeout=30.0,
                retry_on_failure=False
            )
            logger.info(f"[ios] 已按下HOME键返回桌面")
        except Exception as e:
            logger.warning(f"[ios] reset失败: {e}")