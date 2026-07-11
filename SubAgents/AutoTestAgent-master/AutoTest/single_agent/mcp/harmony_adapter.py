"""鸿蒙MCP设备适配器

使用hypium_mcp服务驱动HarmonyOS设备。

启动方式：
    python -m hypium_mcp --service-mode streamable-http

环境变量：
    HYPIUM_MCP_HDC_HOST: HDC服务IP（如127.0.0.1）
    HYPIUM_MCP_HDC_PORT: HDC服务端口（如8710）
    HYPIUM_MCP_DEVICE_ID: 设备序列号
    HYPIUM_MCP_HOST: MCP服务监听地址（localhost）
    HYPIUM_MCP_PORT: MCP服务端口（固定8001）

MCP服务URL：
    http://localhost:8001/mcp（标准MCP协议）
"""

import asyncio
import base64
import io
import os
import shutil
import subprocess
import sys
from typing import Optional

import httpx
from mcp.shared.exceptions import McpError
from mcp.types import ImageContent
from PIL import Image

from AutoTest.devices.device_protocol import Screenshot
from AutoTest.logger import logger
from AutoTest.utils.path_utils import find_project_root
from .base_adapter import MCPDeviceAdapter


class HarmonyMCPAdapter(MCPDeviceAdapter):
    """鸿蒙设备MCP适配器
    
    使用hypium_mcp服务驱动HarmonyOS设备。
    
    Attributes:
        platform: "harmony"
        MCP_SERVICE_PORT: 固定MCP服务端口8001
        SCREENSHOT_TOOL_NAME: 截图工具名称（"screenshot"）
        LAYOUT_TOOL_NAME: 布局工具名称（假设"get_layout"）
        MAX_IMAGE_SIZE: 图片长边最大像素数
    """
    
    platform = "harmony"
    MCP_SERVICE_PORT = 8001
    SCREENSHOT_TOOL_NAME = "screenshot"
    LAYOUT_TOOL_NAME = "layout"
    STOP_ALL_APP = "clear_recent_task"
    GO_HOME = "go_home"
    MAX_IMAGE_SIZE = 1500

    def _resize_image_to_max_size(self, image_bytes: bytes) -> tuple[bytes, int, int]:
        """将图片长边压缩到MAX_IMAGE_SIZE以下，保持比例
        
        Args:
            image_bytes: 原始图片字节数据
            
        Returns:
            tuple[bytes, int, int]: (压缩后的图片字节, 压缩后的宽度, 压缩后的高度)
        """
        try:
            with Image.open(io.BytesIO(image_bytes)) as img:
                width, height = img.size
                max_dimension = max(width, height)
                
                if max_dimension <= self.MAX_IMAGE_SIZE:
                    # 不需要压缩，直接返回
                    buffer = io.BytesIO()
                    img.save(buffer, format='JPEG', quality=95)
                    return buffer.getvalue(), width, height
                
                # 计算缩放比例
                scale = self.MAX_IMAGE_SIZE / max_dimension
                new_width = int(width * scale)
                new_height = int(height * scale)
                
                # 压缩图片
                resized_img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
                
                buffer = io.BytesIO()
                resized_img.save(buffer, format='JPEG', quality=95)
                
                logger.debug(f"[harmony] 图片压缩完成：{width}x{height} -> {new_width}x{new_height}")
                return buffer.getvalue(), new_width, new_height
                
        except Exception as e:
            logger.warning(f"[harmony] 图片压缩失败：{e}")
            # 如果压缩失败，返回原始数据
            return image_bytes, 1080, 1920

    def get_default_server_url(self) -> str:
        """获取默认MCP服务URL
        
        Returns:
            "http://127.0.0.1:8001/mcp"
        """
        return f"http://127.0.0.1:{self.MCP_SERVICE_PORT}/mcp"
    
    def get_mcp_service_port(self) -> int:
        """获取MCP服务监听端口
        
        Returns:
            8001
        """
        return self.MCP_SERVICE_PORT
    
    async def check_service_health(self, server_url: str) -> tuple[bool, str]:
        """检查hypium_mcp服务是否运行
        
        双层检查：
        1. TCP端口连接：快速检测端口是否监听
        2. HTTP POST请求：验证服务是否能响应（任意HTTP状态码均视为健康）
        
        避免使用GET请求（会触发SSE长连接导致超时）。
        
        Args:
            server_url: MCP服务URL
        
        Returns:
            tuple[bool, str]: 
                - bool: True表示服务健康，False表示需要重启
                - str: 状态描述（"healthy", "not_running", "timeout", "error"）
        """
        import socket
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(2)
            result = sock.connect_ex(("127.0.0.1", self.MCP_SERVICE_PORT))
            sock.close()
            if result != 0:
                return False, "not_running"
        except Exception:
            return False, "not_running"
        
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                await client.post(
                    server_url,
                    json={"jsonrpc": "2.0", "method": "ping", "id": 1},
                    headers={
                        "Content-Type": "application/json",
                        "Accept": "application/json, text/event-stream",
                    }
                )
                return True, "healthy"
        except httpx.ConnectError:
            return False, "not_running"
        except httpx.TimeoutException:
            return False, "timeout"
        except Exception as e:
            logger.warning(f"[harmony] 服务健康检查异常：{e}")
            return False, "error"
    
    async def start_mcp_service(self) -> str:
        """启动hypium_mcp服务
        
        流程：
        1. 构建环境变量（HDC参数 + MCP参数）
        2. 使用subprocess.Popen启动进程（cwd=项目根目录）
        3. 等待服务就绪（最多60秒）
        
        Returns:
            MCP服务URL
        
        Raises:
            RuntimeError: 服务启动失败（超时或进程启动失败）
        """
        # 步骤1：构建环境变量
        env = os.environ.copy()
        env["HYPIUM_MCP_HDC_HOST"] = self._ip
        env["HYPIUM_MCP_HDC_PORT"] = str(self._port)
        env["HYPIUM_MCP_DEVICE_ID"] = self._device_sn or "default"
        env["HYPIUM_MCP_HOST"] = "127.0.0.1"
        env["HYPIUM_MCP_PORT"] = str(self.MCP_SERVICE_PORT)
        env["HYPIUM_MCP_EXCLUDE_TOOLS"] = "finish"

        import importlib.util
        if importlib.util.find_spec("hypium_mcp") is None:
            raise RuntimeError(
                "hypium_mcp未安装。该包不在公开PyPI中，请按HarmonyOS Hypium MCP文档手动安装到当前AutoTest Python环境"
            )
        
        # 确保工作目录为项目根目录（避免dashboard后端cwd不一致导致日志/输出路径偏移）
        project_root = str(find_project_root())
        log_path = os.path.join(project_root, "hypium_mcp.log")
        self._log_file = open(log_path, "w", encoding="utf-8")
        
        # 步骤2：启动进程
        try:
            self._mcp_process = subprocess.Popen(
                [
                    sys.executable, "-m", "hypium_mcp",
                    "--service-mode", "streamable-http",
                    "--host", "127.0.0.1",
                    "--port", str(self.MCP_SERVICE_PORT),
                ],
                env=env,
                cwd=project_root,
                stdout=self._log_file,
                stderr=self._log_file,
            )
            logger.info(f"[harmony] hypium_mcp进程已启动（PID: {self._mcp_process.pid}, cwd={project_root})")
        except FileNotFoundError:
            self._close_log_file()
            raise RuntimeError("hypium_mcp未安装，请执行：pip install hypium-mcp")
        except PermissionError:
            self._close_log_file()
            raise RuntimeError("无权限执行hypium_mcp，请检查环境配置")
        except OSError as e:
            self._close_log_file()
            raise RuntimeError(f"hypium_mcp启动失败（系统错误）: {e}")
        except Exception as e:
            self._close_log_file()
            raise RuntimeError(f"hypium_mcp启动失败: {e}")
        
        # 步骤3：等待服务就绪
        server_url = self.get_default_server_url()
        last_status = "not_running"
        timeout_seconds = int(os.environ.get("HYPIUM_MCP_STARTUP_TIMEOUT_SECONDS", "60"))
        for attempt in range(timeout_seconds):
            await asyncio.sleep(1)
            result, last_status = await self.check_service_health(server_url)
            if result:
                logger.info(f"[harmony] hypium_mcp服务就绪（{attempt + 1}秒）")
                return server_url
            if (attempt + 1) % 10 == 0:
                logger.info(f"[harmony] 等待hypium_mcp服务启动中（{attempt + 1}/{timeout_seconds}秒，status={last_status}）")
        
        # 超时失败
        raise RuntimeError(f"hypium_mcp服务启动超时（{timeout_seconds}秒，last_status={last_status}），请检查端口{self.MCP_SERVICE_PORT}是否被占用")
    
    async def get_screenshot(self) -> Screenshot:
        """获取屏幕截图
        
        hypium_mcp的screenshot工具返回TextContent（包含文件路径），
        需要读取文件并转换为base64。
        
        同时获取布局数据（layout工具）。
        
        流程：
        1. 生成临时文件路径
        2. 调用MCP screenshot工具，读取截图
        3. 调用MCP layout工具，读取布局
        4. 删除临时文件
        
        Returns:
            Screenshot对象（包含base64_data、layout_data）
        """
        import os
        import tempfile
        
        # 步骤1：生成临时文件路径
        temp_screenshot_path = tempfile.mktemp(suffix='.jpg')
        temp_layout_path = tempfile.mktemp(suffix='.json')
        
        try:
            # 步骤2：调用MCP screenshot工具
            screenshot_result = await self.call_mcp_tool(
                self.SCREENSHOT_TOOL_NAME, 
                {"save_path": temp_screenshot_path}
            )
            
            # 从TextContent提取文件路径并读取
            base64_data = ""
            width = 1080
            height = 1920
            
            if screenshot_result.content and len(screenshot_result.content) > 0:
                content_item = screenshot_result.content[0]
                image_bytes = b""
                
                # hypium_mcp返回TextContent（包含文件路径）
                if hasattr(content_item, 'text'):
                    screenshot_file_path = content_item.text
                    
                    if screenshot_file_path and os.path.exists(screenshot_file_path):
                        try:
                            with open(screenshot_file_path, "rb") as f:
                                image_bytes = f.read()
                            logger.debug(f"[harmony] 截图已读取：{screenshot_file_path}")
                        except Exception as e:
                            logger.warning(f"[harmony] 截图文件读取失败：{e}")
                
                # 如果返回ImageContent（包含base64数据）
                elif isinstance(content_item, ImageContent):
                    image_bytes = base64.b64decode(content_item.data)
                
                # 压缩图片：长边不超过2048像素
                if image_bytes:
                    resized_bytes, width, height = self._resize_image_to_max_size(image_bytes)
                    base64_data = base64.b64encode(resized_bytes).decode('utf-8')
            
            # 步骤3：调用MCP layout工具
            layout_data = ""
            
            try:
                layout_result = await self.call_mcp_tool(
                    self.LAYOUT_TOOL_NAME, 
                    {"save_path": temp_layout_path}
                )
                
                if layout_result.content and len(layout_result.content) > 0:
                    layout_content_item = layout_result.content[0]
                    layout_file_path = getattr(layout_content_item, "text", "")
                    
                    if layout_file_path and os.path.exists(layout_file_path):
                        try:
                            with open(layout_file_path, "r", encoding="utf-8") as f:
                                layout_data = f.read()
                            logger.debug(f"[harmony] 布局已读取：{layout_file_path}")
                        except Exception as e:
                            logger.warning(f"[harmony] 布局文件读取失败：{e}")
            except Exception as e:
                logger.warning(f"[harmony] 布局获取失败：{e}")
            
            # 步骤4：删除临时文件（在finally中处理）
            
            # 返回Screenshot对象（不包含路径，只有数据）
            return Screenshot(
                base64_data=base64_data,
                layout_data=layout_data,
                width=width,
                height=height,
                screenshot_path=None,  # 不返回路径，由调用方保存
            )
        
        finally:
            # 清理临时文件
            try:
                if os.path.exists(temp_screenshot_path):
                    os.remove(temp_screenshot_path)
            except:
                pass
            
            try:
                if os.path.exists(temp_layout_path):
                    os.remove(temp_layout_path)
            except:
                pass
    
    async def reset(self, app_package: Optional[str] = None) -> None:
        """重置应用状态（执行测试前清理）

        传入 app_package 时仅终止被测应用，不影响其他后台应用；
        为 None 时回退到默认清理逻辑（clear_recent_task 清空最近任务）。

        Args:
            app_package: 被测应用 bundle_name。传入时通过
                `hdc shell aa force-stop {app_package}` 仅终止该应用。

        Raises:
            RuntimeError: MCPServer未初始化
        """
        if self._mcp_server is None:
            raise RuntimeError("MCPServer未初始化，请先调用async with adapter")

        if app_package:
            logger.info(f"[harmony] 重置应用状态（仅终止被测应用 {app_package}）...")
            try:
                # 步骤1：返回桌面（避免停留在被测应用内导致 force-stop 误判）
                logger.debug(f"[harmony] 返回桌面...")
                await self.call_mcp_tool(self.GO_HOME)
                # 步骤2：仅终止被测应用（hdc aa force-stop，不影响其他后台应用）
                await asyncio.to_thread(self._force_stop_app, app_package)
            except Exception as e:
                logger.warning(f"[harmony] 终止被测应用失败：{e}")
            return

        logger.info(f"[harmony] 重置应用状态（清理所有后台应用）...")

        try:
            # 步骤1：返回桌面
            logger.debug(f"[harmony] 返回桌面...")
            await self.call_mcp_tool(self.GO_HOME)

            # 步骤2：清理所有后台应用
            logger.debug(f"[harmony] 清理后台应用...")
            result = await self.call_mcp_tool(self.STOP_ALL_APP, timeout=15.0)

            if result.content and len(result.content) > 0:
                content = result.content[0]
                if hasattr(content, 'text'):
                    logger.info(f"[harmony] {content.text}")

        except (asyncio.TimeoutError, McpError) as e:
            # MCP 超时（5秒）不代表失败，操作可能已完成
            logger.warning(f"[harmony] 重置超时，但操作可能已完成: {str(e)[:100]}")

        except Exception as e:
            logger.warning(f"[harmony] 重置失败：{e}")

    @staticmethod
    def _find_hdc_path() -> str:
        """定位 hdc 可执行文件路径（与 single_agent.agent._find_hdc_path 保持一致）"""
        env_path = os.environ.get("HDC_PATH")
        if env_path and os.path.isfile(env_path):
            return env_path
        path_candidate = shutil.which("hdc")
        if path_candidate and os.path.isfile(path_candidate):
            return path_candidate
        default_path = "/Applications/DevEco-Studio.app/Contents/sdk/default/openharmony/toolchains/hdc"
        if os.path.isfile(default_path):
            return default_path
        return ""

    def _force_stop_app(self, bundle_name: str) -> None:
        """通过 hdc aa force-stop 仅终止指定被测应用

        与 batch_execute_cases.py 的清理方式一致，但显式指定设备序列号，
        确保多设备场景下命中正确设备。
        """
        hdc_path = self._find_hdc_path()
        if not hdc_path:
            logger.warning(f"[harmony] 未找到 hdc，跳过 force-stop {bundle_name}")
            return

        cmd = [hdc_path]
        if self._device_sn:
            cmd.extend(["-t", self._device_sn])
        cmd.extend(["shell", "aa", "force-stop", bundle_name])

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            output = "\n".join(part for part in (result.stdout.strip(), result.stderr.strip()) if part)
            if result.returncode == 0:
                logger.info(f"[harmony] 已终止被测应用 {bundle_name}{(' - ' + output) if output else ''}")
            else:
                logger.warning(f"[harmony] force-stop {bundle_name} 失败 returncode={result.returncode} output={output}")
        except subprocess.TimeoutExpired:
            logger.warning(f"[harmony] force-stop {bundle_name} 超时")
        except Exception as e:
            logger.warning(f"[harmony] force-stop {bundle_name} 异常：{e}")
