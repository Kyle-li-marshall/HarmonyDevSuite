"""HDC Device implementation of DeviceProtocol."""
import subprocess
import traceback
from typing import List

from AutoTest.logger import logger
from AutoTest.devices.device_protocol import (
    DeviceProtocol,
    Screenshot, ToolDefine, ToolCallResult
)

from . import hdc
from hypium import UiDriver


class MCPExtension:

    def __init__(self, device_sn: str, ip: str = "127.0.0.1", port: int = 8710):
        try:
            from hypium_mcp.config.config import get_config
            get_config().exclude_module = "observation,app_manager"
            from hypium_mcp.device import Device as HypiumMCPDevice
            self._mcp_device = HypiumMCPDevice(device_sn=device_sn, ip=ip, port=port)
        except ImportError as e:
            logger.warning("HypiumMCP Extension load failed: %s", str(e))
            self._mcp_device = None
        try:
            self._mcp_device.call_tool("start_data_collect", {})
        except Exception as e:
            logger.warning("collector start failed: %s", str(e))

    def list_tools(self) -> List[ToolDefine]:
        if not self._mcp_device:
            raise RuntimeError("Fail to load hypium_mcp sdk, please install it")
        result = self._mcp_device.list_tools()
        return [ToolDefine(name=item.name, description=item.description, input_schema=item.parameters,
                           output_schema=item.output_schema) for item in result]

    def call_tool(self, tool_name: str, tool_args: dict) -> ToolCallResult:
        if not self._mcp_device:
            raise RuntimeError("Fail to load hypium_mcp sdk, please install it")
        try:
            result = self._mcp_device.call_tool(tool_name, tool_args)
            return ToolCallResult(output=result.content[0].text, success=True)
        except Exception as e:
            return ToolCallResult(output=repr(e), success=False, error_msg=traceback.format_exc())

    def clean_up(self):
        if self._mcp_device:
            self._mcp_device.clean_up()
        try:
            self._mcp_device.call_tool("stop_data_collect", {})
        except Exception as e:
            logger.warning("collector stop failed: %s", str(e))
        try:
            self._mcp_device.call_tool("generate_report", {})
        except Exception as e:
            logger.warning("generate report failed: %s", str(e))


class HDCDevice(DeviceProtocol):
    """
    HDC device implementation using local subprocess calls.
    """

    def __init__(self, device_sn: str, ip: str = "127.0.0.1", port: int = 8710, report_generator=None, with_layout=False, log_level: str = "info"):
        """
        Initialize HDC device.

        Args:
            device_sn: Device serial number
            ip: Device IP address
            port: Device port
            report_generator: Optional report generator for saving screenshots
            with_layout: Whether to capture layout with screenshot
            log_level: HDC device log level (debug, info, warning, error)
        """
        self._device_sn = device_sn
        self._ip = ip
        self._port = port
        self._report_generator = report_generator
        self._with_layout = with_layout
        self._device_log_level = log_level
        self._create_driver_with_debug_info()
        self._device_sn = self._driver.device_sn
        self._mcp_extension = MCPExtension(device_sn, ip, port)
        self.reset_status()
        self._set_screen_always_on(True)
    
    def _check_device_connected(self):
        # 执行hdc -s ip:port list targets命令，查询和打印可用设备
        hdc_cmd = f"hdc -s {self._ip}:{self._port} list targets"
        logger.info("Executing command: %s", hdc_cmd)
        result_str = ""
        try:
            result = subprocess.run(hdc_cmd, shell=True, capture_output=True, text=True, timeout=30)
            result_str += "Available devices:\n%s" % result.stdout
            if result.stderr:
                result_str += "\nCommand stderr: %s" % result.stderr
        except Exception as cmd_e:
            result_str += "\nFailed to execute hdc list targets: %s" % str(cmd_e)
        return result_str
    
    def _create_driver_with_debug_info(self):
        """Create Hypium driver with debug info."""
        self._driver = None
        err_msg = ""
        try:
            report_path = self._report_generator.report_dir if self._report_generator else None
            self._driver = UiDriver.connect(
                device_sn=self._device_sn,
                connector_server=(self._ip, self._port),
                report_path=report_path,
                log_level=self._device_log_level
            )
        except Exception as e:
            logger.exception("Hypium driver connection failed: %s", str(e))
            err_msg = self._check_device_connected()
        if not self._driver:
            raise RuntimeError("Fail to create device driver [%s]\n%s" % ((self._device_sn, self._ip, self._port), err_msg))

    def _has_error(self, echo: str) -> bool:
        for keyword in ["error", "fail", "warning"]:
            if keyword.lower() in echo.lower():
                return True
        return False

    def _set_screen_always_on(self, enable: bool = True):
        """Set screen to always on."""
        """
        # hidumper -s PowerManagerService -a -t 表示开启屏幕常亮
        # hidumper -s PowerManagerService -a -f 表示关闭屏幕常亮
        """
        if enable:
            echo = self._driver.shell("hidumper -s PowerManagerService -a -t")
            if self._has_error(echo):
                logger.error("Screen always on enabled error: %s", echo)
        else:
            echo = self._driver.shell("hidumper -s PowerManagerService -a -f")
            if self._has_error(echo):
                logger.error("Screen always on disabled error: %s", echo)

    @property
    def device_id(self) -> str:
        """Unique device identifier."""
        return self._device_sn

    @property
    def driver(self):
        """Get the driver instance."""
        return self._driver

    # === Screenshot ===
    def get_screenshot(self, timeout: int = 10, save_to_report: bool = True) -> Screenshot:
        """
        Capture current screen.

        Args:
            timeout: Timeout in seconds
            save_to_report: Whether to save screenshot to report directory

        Returns:
            Screenshot object containing base64 data and dimensions.
        """
        screenshot = hdc.get_screenshot(self._driver, with_layout=self._with_layout)
        screenshot_path = None

        if save_to_report and self._report_generator:
            try:
                screenshot_path = self._report_generator.save_screenshot(
                    screenshot.base64_data,
                    layout_data=screenshot.layout_data,
                    prefix=f"step_"
                           f"{self._report_generator.events[-1].step_number if self._report_generator.events else 0}"
                )
            except Exception as e:
                logger.exception("save screenshot error {}".format(e))

        return Screenshot(
            base64_data=screenshot.base64_data,
            layout_data=screenshot.layout_data,
            width=screenshot.width,
            height=screenshot.height,
            is_sensitive=screenshot.is_sensitive,
            screenshot_path=screenshot_path
        )

    # === Input Operations ===
    def tap(self, x: int, y: int, delay: float | None = None) -> None:
        """Tap at specified coordinates."""
        hdc.tap(self._driver, x, y, delay)

    def double_tap(self, x: int, y: int, delay: float | None = None) -> None:
        """Double tap at specified coordinates."""
        hdc.double_tap(self._driver, x, y, delay)

    def long_press(
            self, x: int, y: int, duration_ms: int = 3000, delay: float | None = None
    ) -> None:
        """Long press at specified coordinates."""
        hdc.long_press(self._driver, x, y, duration_ms, delay)

    def swipe(
            self,
            start_x: int,
            start_y: int,
            end_x: int,
            end_y: int,
            duration_ms: int | None = None,
            delay: float | None = None,
    ) -> None:
        """Swipe from start to end coordinates."""
        hdc.swipe(self._driver, start_x, start_y, end_x, end_y, duration_ms, delay)

    def type_text(self, text: str) -> None:
        """Type text into the currently focused input field."""
        hdc.input_text(self._driver, text)

    def clear_text(self) -> None:
        """Clear text in the currently focused input field."""
        hdc.clear_text(self._driver)

    # === Navigation ===
    def back(self, delay: float | None = None) -> None:
        """Press the back button."""
        hdc.back(self._driver, delay)

    def home(self, delay: float | None = None) -> None:
        """Press the home button."""
        hdc.home(self._driver, delay)

    def launch_app(self, app_name: str, delay: float | None = None) -> bool:
        """Launch an app by name."""
        return hdc.launch_app(self._driver, app_name, delay)

    # === State Query ===
    def get_current_app(self) -> str:
        """Get the currently focused app name."""
        return hdc.get_current_app(self._driver)

    def reset_status(self):
        """Reset the device."""
        return hdc.reset_status(self._driver)

    def clean_up(self):
        """Clean up the device."""
        self._set_screen_always_on(False)
        self._driver.close()
        self._mcp_extension.clean_up()

    def list_tools(self) -> List[ToolDefine]:
        return self._mcp_extension.list_tools()

    def call_tool(self, tool_name: str, tool_args: dict) -> ToolCallResult:
        return self._mcp_extension.call_tool(tool_name, tool_args)
