from dataclasses import dataclass
from typing import Protocol, runtime_checkable, List, Optional


@dataclass
class Screenshot:
    """Screenshot result from device."""

    base64_data: str
    layout_data: str
    width: int
    height: int
    is_sensitive: bool = False
    screenshot_path: Optional[str] = None


@dataclass
class ToolDefine:
    name: str
    description: str
    input_schema: dict
    output_schema: dict


@dataclass
class ToolCallResult:
    output: str
    success: bool
    error_msg: str = ""


@runtime_checkable
class DeviceProtocol(Protocol):
    """
    Device operation protocol - all device implementations must follow this interface.

    This protocol abstracts device operations, allowing the control logic to be
    independent of the actual device implementation (HDC, Accessibility, Remote, etc.).

    The concrete implementation decides HOW to perform operations:
    - HDCDevice: Uses `HDC shell input tap` commands
    - AccessibilityDevice: Uses Android Accessibility Service
    - RemoteDevice: Sends HTTP/gRPC requests to a remote agent
    - MockDevice: Routes operations through a state machine for testing
    """

    @property
    def device_id(self) -> str:
        """Unique device identifier."""
        ...

    # === Screenshot ===
    def get_screenshot(self, timeout: int = 10, save_to_report: bool = False) -> Screenshot:
        """
        Capture current screen.

        Args:
            timeout: Timeout in seconds for the operation.

        Returns:
            Screenshot object containing base64 data and dimensions.
        """
        ...

    # === Input Operations ===
    def tap(self, x: int, y: int, delay: float | None = None) -> None:
        """
        Tap at specified coordinates.

        Args:
            x: X coordinate.
            y: Y coordinate.
            delay: Optional delay after tap in seconds.
        """
        ...

    def double_tap(self, x: int, y: int, delay: float | None = None) -> None:
        """
        Double tap at specified coordinates.

        Args:
            x: X coordinate.
            y: Y coordinate.
            delay: Optional delay after double tap in seconds.
        """
        ...

    def long_press(
            self, x: int, y: int, duration_ms: int = 3000, delay: float | None = None
    ) -> None:
        """
        Long press at specified coordinates.

        Args:
            x: X coordinate.
            y: Y coordinate.
            duration_ms: Duration of press in milliseconds.
            delay: Optional delay after long press in seconds.
        """
        ...

    def swipe(
            self,
            start_x: int,
            start_y: int,
            end_x: int,
            end_y: int
    ) -> None:
        """
        Swipe from start to end coordinates.

        Args:
            start_x: Starting X coordinate.
            start_y: Starting Y coordinate.
            end_x: Ending X coordinate.
            end_y: Ending Y coordinate
        """
        ...

    def type_text(self, text: str) -> None:
        """
        Type text into the currently focused input field.

        Args:
            text: The text to type.
        """
        ...

    def clear_text(self) -> None:
        """Clear text in the currently focused input field."""
        ...

    # === Navigation ===
    def back(self, delay: float | None = None) -> None:
        """
        Press the back button.

        Args:
            delay: Optional delay after pressing back in seconds.
        """
        ...

    def home(self, delay: float | None = None) -> None:
        """
        Press the home button.

        Args:
            delay: Optional delay after pressing home in seconds.
        """
        ...

    def launch_app(self, app_name: str, delay: float | None = None) -> bool:
        """
        Launch an app by name.

        Args:
            app_name: The app name to launch.
            delay: Optional delay after launching in seconds.

        Returns:
            True if app was launched successfully, False otherwise.
        """
        ...

    # === State Query ===
    def get_current_app(self) -> str:
        """
        Get the currently focused app name.

        Returns:
            The app name if recognized, otherwise "System Home".
        """
        ...

    def list_tools(self) -> List[ToolDefine]:
        """
        MCP extension method, used to query all tools.

        """
        ...

    def call_tool(self, tool_name: str, tool_args: dict) -> ToolCallResult:
        """
        MCP extension method, used to call specific tool.
        """
        ...

    def clean_up(self):
        """
        清理设备相关资源
        """
        ...