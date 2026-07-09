"""MCP设备适配器抽象基类

定义所有MCP设备适配器的通用接口和生命周期管理逻辑。

核心职责：
1. 检测并启动本地MCP服务进程（如hypium_mcp、android_mcp）
2. 创建MCPServer实例并建立连接
3. 管理完整生命周期（__aenter__启动，__aexit__清理）
4. 提供平台特定的截图和布局获取接口
5. 提供应用清理功能（reset方法）

使用方式：
    async with adapter:
        # 执行测试前清理：优先只终止被测应用，不传 app_package 时回退到平台默认清理
        await adapter.reset(app_package=app_package)
        
        # 创建并运行Agent
        agent = Agent(mcp_servers=[adapter.mcp_server], tools=[...])
        result = await Runner.run(agent, task, hooks=hooks)

reset方法：传入 app_package 时仅终止被测应用（不影响其他后台应用）；
不传时回退到各平台默认清理逻辑（如 Harmony 的 clear_recent_task）。
"""

import asyncio
import platform
import subprocess
from abc import ABC, abstractmethod
from typing import Any, Dict, IO, Optional
from .enhanced_mcp_server import EnhancedMCPServerStreamableHttp as MCPServerStreamableHttp
from agents.mcp import MCPServerSse
from mcp.shared.exceptions import McpError

from AutoTest.devices.device_protocol import Screenshot
from AutoTest.logger import logger


class MCPDeviceAdapter(ABC):
    """MCP设备适配器抽象基类
    
    所有平台（Harmony/Android）的MCP适配器都继承此类。
    
    Attributes:
        platform: 平台标识（"harmony"或"android"）
        _device_sn: 设备序列号
        _ip: HDC服务IP地址
        _port: HDC服务端口
        _mcp_process: MCP服务进程实例
        _mcp_server: MCPServer实例
        _is_service_started_by_adapter: 标记服务是否由本adapter启动
    
    生命周期：
        __aenter__(): 检查服务 → 启动服务（如果需要） → 创建MCPServer → 连接
        __aexit__(): 清理MCPServer → 清理进程（如果由本adapter启动）
    """
    
    platform: str
    
    def __init__(self, device_sn: str, ip: str, port: int):
        """初始化MCP设备适配器
        
        Args:
            device_sn: 设备序列号（可选，用于设备标识）
            ip: HDC服务IP地址（用于hypium_mcp连接设备）
            port: HDC服务端口（用于hypium_mcp连接设备）
        """
        self._device_sn = device_sn
        self._ip = ip
        self._port = port
        self._mcp_process: Optional[subprocess.Popen] = None
        self._mcp_server: Optional[MCPServerStreamableHttp | MCPServerSse] = None
        self._log_file: Optional[IO[Any]] = None
    
    def _close_log_file(self) -> None:
        """安全关闭日志文件句柄
        
        子类start_mcp_service()打开日志文件后存储在self._log_file，
        此方法在进程启动失败或__aexit__时安全关闭句柄。
        """
        if self._log_file is not None:
            try:
                self._log_file.close()
            except Exception:
                pass
            self._log_file = None
    
    @abstractmethod
    def get_default_server_url(self) -> str:
        """获取默认MCP服务URL
        
        Returns:
            MCP服务URL（如"http://localhost:8001/mcp"）
        """
        pass
    
    @abstractmethod
    def get_mcp_service_port(self) -> int:
        """获取MCP服务监听端口
        
        Returns:
            MCP服务端口（如8001）
        """
        pass
    
    def kill_process_by_port(self, port: int) -> None:
        """终止占用指定端口的进程（跨平台）
        
        Windows: netstat -ano 查找PID → taskkill终止
        Linux/Mac: lsof -ti:<port> 查找PID → kill终止
        
        Args:
            port: 端口号
        """
        system = platform.system()
        
        try:
            if system == "Windows":
                # Windows: netstat -ano | findstr :<port>
                result = subprocess.run(
                    ["netstat", "-ano"],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                
                # 解析输出，查找监听该端口的进程
                for line in result.stdout.splitlines():
                    if f":{port}" in line and "LISTENING" in line:
                        parts = line.split()
                        if len(parts) >= 5:
                            pid = parts[-1]
                            self._kill_process(pid, system)
                            return
                
                logger.debug(f"[{self.platform}] Windows: 未找到端口{port}的监听进程")
            
            else:
                # Linux/Mac: lsof -ti:<port>
                result = subprocess.run(
                    ["lsof", "-ti", f":{port}"],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                
                if result.stdout.strip():
                    pid = result.stdout.strip().split()[0]
                    self._kill_process(pid, system)
                else:
                    logger.debug(f"[{self.platform}] {system}: 未找到端口{port}的监听进程")
        
        except subprocess.TimeoutExpired:
            logger.warning(f"[{self.platform}] 端口查找超时，跳过清理")
        except FileNotFoundError:
            logger.warning(f"[{self.platform}] 系统命令不存在（netstat/lsof），跳过端口清理")
        except Exception as e:
            logger.warning(f"[{self.platform}] 端口进程终止失败：{e}")
    
    def _kill_process(self, pid: str, system: str) -> None:
        """终止指定PID的进程
        
        Args:
            pid: 进程ID
            system: 操作系统类型
        """
        try:
            logger.info(f"[{self.platform}] 终止端口进程（PID: {pid})")
            
            if system == "Windows":
                subprocess.run(
                    ["taskkill", "/F", "/PID", pid],
                    capture_output=True,
                    timeout=5
                )
            else:
                subprocess.run(
                    ["kill", "-9", pid],
                    capture_output=True,
                    timeout=5
                )
            
            logger.info(f"[{self.platform}] 进程已终止")
        
        except subprocess.TimeoutExpired:
            logger.warning(f"[{self.platform}] 进程终止超时")
        except Exception as e:
            logger.warning(f"[{self.platform}] 进程终止失败：{e}")
    
    @abstractmethod
    async def start_mcp_service(self) -> str:
        """启动MCP服务
        
        子类实现：
        - 构建启动命令和环境变量
        - 使用subprocess.Popen启动进程
        - 等待服务就绪（健康检查）
        - 返回server_url
        
        Returns:
            MCP服务URL
        
        Raises:
            RuntimeError: 服务启动失败
        """
        pass
    
    @abstractmethod
    async def check_service_health(self, server_url: str) -> tuple[bool, str]:
        """检查MCP服务是否运行
        
        Args:
            server_url: MCP服务URL
        
        Returns:
            tuple[bool, str]:
                - bool: True表示服务健康，False表示需要重启
                - str: 状态描述（"healthy", "error", "not_running", "timeout"）
        """
        pass
    
    def use_sse_transport(self) -> bool:
        """是否使用SSE传输协议（HTTP+SSE，旧版MCP协议）
        
        Returns:
            False: 使用新版Streamable HTTP协议（hypium_mcp）
            True: 使用旧版HTTP+SSE协议（mobile-mcp）
        
        Note:
            hypium_mcp使用 --service-mode streamable-http（新版协议）
            mobile-mcp使用 --listen（旧版SSE协议）
        """
        return False
    
    def _create_mcp_server(self, server_url: str) -> MCPServerStreamableHttp | MCPServerSse:
        """创建MCPServer实例（根据平台选择协议）
        
        Args:
            server_url: MCP服务URL
        
        Returns:
            MCPServer实例（Streamable HTTP或SSE）
        """
        if self.use_sse_transport():
            return MCPServerSse(
                params={
                    "url": server_url,
                    "timeout": 30,
                    "sse_read_timeout": None,
                },
                cache_tools_list=True,
                client_session_timeout_seconds=None,
            )
        else:
            return MCPServerStreamableHttp(
                name=f"{self.platform}_server",
                params={
                    "url": server_url,
                    "timeout": 30,
                    "sse_read_timeout": None,
                },
                cache_tools_list=True,
                client_session_timeout_seconds=None,
            )
    
    @abstractmethod
    async def get_screenshot(self) -> Screenshot:
        """获取屏幕截图
        
        Adapter内部使用临时文件调用MCP工具，读取数据后删除临时文件。
        返回完整的截图数据（包括布局数据），由调用方（hooks）决定是否保存到报告。
        
        Returns:
            Screenshot对象（包含base64_data、layout_data）
        """
        pass
    
    @property
    def mcp_server(self) -> MCPServerStreamableHttp | MCPServerSse:
        """获取MCPServer实例
        
        Returns:
            MCPServer实例（供Agent使用）
        
        Raises:
            RuntimeError: MCPServer未初始化（未调用__aenter__）
        """
        if self._mcp_server is None:
            raise RuntimeError("MCPServer未初始化，请先调用async with adapter")
        return self._mcp_server
    
    async def call_mcp_tool(self, tool_name: str, args: Optional[Dict] = None, timeout: float = 60.0, retry_on_failure: bool = True) -> Any:
        """调用MCP工具（通用辅助方法）
        
        Args:
            tool_name: 工具名称
            args: 工具参数（可选）
            timeout: 超时时间（秒，默认60秒）
            retry_on_failure: 失败后是否自动重连重试（默认True）
        
        Returns:
            工具调用结果
        
        Raises:
            RuntimeError: MCPServer未初始化或重连失败
        """
        if self._mcp_server is None:
            raise RuntimeError("MCPServer未初始化，请先调用async with adapter")
        
        try:
            # 使用 asyncio.wait_for 包装调用以支持自定义超时
            return await asyncio.wait_for(
                self._mcp_server.call_tool(tool_name, args or {}),
                timeout=timeout
            )
        
        except (asyncio.TimeoutError, McpError, Exception) as e:
            logger.warning(f"[{self.platform}] 工具调用失败（{tool_name}）：{type(e).__name__}: {str(e)[:100]}")
            
            # 如果不需要重试，直接抛出
            if not retry_on_failure:
                raise
            
            # 清理损坏的连接
            logger.info(f"[{self.platform}] 清理损坏的连接...")
            try:
                await self._mcp_server.cleanup()
            except Exception as cleanup_error:
                logger.warning(f"[{self.platform}] 连接清理失败：{cleanup_error}")
            
            self._mcp_server = None
            
            # 尝试重连（强制重启服务，确保设备可用）
            logger.info(f"[{self.platform}] 尝试重连...")
            try:
                await self._ensure_service_running(force_restart=True)
                
                server_url = self.get_default_server_url()
                self._mcp_server = self._create_mcp_server(server_url)
                await self._mcp_server.__aenter__()
                
                logger.info(f"[{self.platform}] 重连成功，重新调用工具...")
                
                # 重试工具调用
                assert self._mcp_server is not None
                return await asyncio.wait_for(
                    self._mcp_server.call_tool(tool_name, args or {}),  # type: ignore[union-attr]
                    timeout=timeout
                )
            
            except Exception as reconnect_error:
                logger.error(f"[{self.platform}] 重连失败：{reconnect_error}")
                raise RuntimeError(f"工具调用失败且重连失败：{reconnect_error}")
    
    async def _ensure_service_running(self, force_restart: bool = False) -> None:
        """确保MCP服务运行
        
        Args:
            force_restart: 是否强制重启服务（用于重连场景，确保设备可用）
        
        逻辑：
        1. force_restart=True → 杀掉旧进程并启动新服务
        2. HTTP可达 → 直接连接（假设设备可用）
        3. 服务不存在 → 启动服务
        4. 服务异常 → 终止端口进程 → 启动服务
        
        Raises:
            RuntimeError: 服务启动失败
        """
        server_url = self.get_default_server_url()
        port = self.get_mcp_service_port()
        
        if force_restart:
            # 强制重启：杀掉旧进程并启动新服务
            logger.warning(f"[{self.platform}] 强制重启MCP服务...")
            self.kill_process_by_port(port)
            await asyncio.sleep(2)
            await self.start_mcp_service()
            logger.info(f"[{self.platform}] MCP服务已重启")
            return
        
        is_healthy, status = await self.check_service_health(server_url)
        
        if is_healthy:
            # HTTP可达，直接连接（信任服务状态）
            logger.info(f"[{self.platform}] MCP服务正常：{server_url}")
        
        elif status == "not_running":
            logger.info(f"[{self.platform}] MCP服务不存在，启动服务...")
            await self.start_mcp_service()
            logger.info(f"[{self.platform}] MCP服务启动成功")
        
        else:
            logger.warning(f"[{self.platform}] MCP服务异常（{status}），终止端口进程...")
            self.kill_process_by_port(port)
            await asyncio.sleep(1)
            await self.start_mcp_service()
            logger.info(f"[{self.platform}] MCP服务重启成功")
    
    @abstractmethod
    async def reset(self, app_package: Optional[str] = None) -> None:
        """重置应用状态（执行测试前清理）

        优先只终止被测应用，避免清理所有后台应用影响设备其他进程。

        Args:
            app_package: 被测应用包名（HarmonyOS 为 bundle_name）。
                传入时仅终止该应用，不影响其他后台应用；
                为 None 时回退到平台默认清理逻辑（如 Harmony 的 clear_recent_task）。

        具体实现由子类提供（不同平台有不同的清理方式）。

        Raises:
            RuntimeError: MCPServer未初始化
        """
        pass
    
    async def __aenter__(self):
        """进入上下文：确保MCP服务运行并连接
        
        流程：
        1. 清理旧的连接（如果有）
        2. 确保MCP服务运行（_ensure_service_running）
        3. 创建MCPServer实例并连接
        
        Returns:
            self
        """
        # 步骤1：清理旧的连接（如果有）
        if self._mcp_server is not None:
            logger.info(f"[{self.platform}] 清理旧的MCP连接...")
            try:
                await self._mcp_server.cleanup()
                logger.info(f"[{self.platform}] 旧连接已清理")
            except Exception as e:
                logger.warning(f"[{self.platform}] 旧连接清理失败：{e}")
        
        # 步骤2：重置状态变量
        self._mcp_server = None
        self._mcp_process = None
        
        server_url = self.get_default_server_url()
        
        try:
            await self._ensure_service_running()
            
            self._mcp_server = self._create_mcp_server(server_url)
            await self._mcp_server.__aenter__()
            
            logger.info(f"[{self.platform}] MCP连接成功")
            return self
        
        except Exception as e:
            logger.error(f"[{self.platform}] Adapter初始化失败：{e}")
            
            # 清理已启动的进程（如果有）
            if self._mcp_process:
                logger.warning(f"[{self.platform}] 清理已启动的MCP进程...")
                self._mcp_process.terminate()
                try:
                    self._mcp_process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self._mcp_process.kill()
                    logger.warning(f"[{self.platform}] 强制终止MCP进程")
            
            self._close_log_file()
            raise RuntimeError(f"[{self.platform}] Adapter初始化失败: {e}")
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """退出上下文：清理MCPServer和进程
        
        流程：
        1. 清理MCPServer连接
        2. 清理MCP服务进程（如果由本adapter启动）
        
        说明：
        - 服务正常时使用外部服务，_mcp_process=None，不清理
        - 服务异常时启动新服务，_mcp_process有值，需要清理
        """
        # 步骤1：清理MCPServer连接
        if self._mcp_server:
            try:
                await self._mcp_server.__aexit__(exc_type, exc_val, exc_tb)
                logger.info(f"[{self.platform}] MCP连接已关闭")
            except Exception as e:
                logger.warning(f"[{self.platform}] MCP连接关闭失败：{e}")
        
        # 步骤2：清理MCP服务进程（如果由本adapter启动）
        if self._mcp_process:
            logger.info(f"[{self.platform}] 清理MCP进程（PID: {self._mcp_process.pid})...")
            self._mcp_process.terminate()
            try:
                self._mcp_process.wait(timeout=5)
                logger.info(f"[{self.platform}] MCP进程已终止")
            except subprocess.TimeoutExpired:
                self._mcp_process.kill()
                logger.warning(f"[{self.platform}] 强制终止MCP进程")
            except Exception as e:
                logger.warning(f"[{self.platform}] MCP进程清理失败：{e}")
        
        # 步骤3：关闭日志文件句柄
        self._close_log_file()