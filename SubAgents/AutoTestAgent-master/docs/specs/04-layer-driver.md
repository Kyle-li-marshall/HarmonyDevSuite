# 04 - 驱动层契约（driver/）

> 路径：`AutoTest/driver/`。设备驱动层，抽象设备操作（截图、输入、应用、导航）。
> **依赖：仅公共层；禁止依赖报告层/执行层。**

## 1. 文件清单与职责

| 文件 | 职责 | 来源 |
|---|---|---|
| `hdc_device.py` | `HDCDevice` 封装，满足 `DeviceProtocol` | 原 `devices/hdc_device.py` |
| `hdc/device.py` | HDC 设备控制底层 | 原 `devices/hdc/device.py` |
| `hdc/input.py` | 输入事件模拟 | 原 `devices/hdc/input.py` |
| `hdc/screenshot.py` | 截图功能 | 原 `devices/hdc/screenshot.py` |
| `hdc/apps.py` | 应用数据 `APP_PACKAGES`/`APP_ABILITIES` | 原 `devices/hdc/apps.py` |
| `__init__.py` | 导出 `HDCDevice` | — |

## 2. 核心契约

### 2.1 DeviceProtocol（在公共层定义，驱动层实现）
抽象接口归 `common/protocols/device_protocol.py`：
```python
@dataclass
class Screenshot:  # common/types/screenshot.py
    base64_data: str
    layout_data: str
    width: int
    height: int
    is_sensitive: bool = False
    screenshot_path: str | None = None


@runtime_checkable
class DeviceProtocol(Protocol):  # common/protocols/device_protocol.py
    @property
    def device_id(self) -> str: ...
    @property
    def ip(self) -> str: ...
    @property
    def port(self) -> int: ...
    def get_display_size(self) -> tuple[int, int]: ...
    def get_screenshot(self, timeout: int = 10, save_to_report: bool = False) -> Screenshot: ...
    def tap(self, x: int, y: int, delay: float | None = None) -> None: ...
    def double_tap(self, x: int, y: int, delay: float | None = None) -> None: ...
    def long_press(self, x: int, y: int, duration: int = 3, delay: float | None = None) -> None: ...
    def swipe(self, start_x: int, start_y: int, end_x: int, end_y: int) -> None: ...
    def drag(
        self, start_x: int, start_y: int, end_x: int, end_y: int, press_time: float = 1.5, drag_time: float = 1
    ) -> None: ...
    def type_text(self, text: str) -> None: ...
    def clear_text(self) -> None: ...
    def back(self, delay: float | None = None) -> None: ...
    def home(self, delay: float | None = None) -> None: ...
    def launch_app(self, app_name: str, delay: float | None = None) -> bool: ...
    def get_current_app(self) -> str: ...
    def pinch_in(self, left, top, right, bottom, scale=0.4, direction="diagonal", delay=None) -> None: ...
    def pinch_out(self, left, top, right, bottom, scale=1.6, direction="diagonal", delay=None) -> None: ...
    def setup(self) -> None: ...
    def teardown(self) -> None: ...
    def register_teardown_callback(self, callback) -> None: ...
```
> **红线**：协议方法签名变更需同步更新 `HDCDevice` 与所有使用方。

### 2.2 HDCDevice
```python
class HDCDevice:  # 隐式满足 DeviceProtocol
    def __init__(self, device_serial: str, ip: str, port: int, report_generator=None, config=None) -> None: ...
```
- 通过 `hdc/` 子模块 `subprocess` 调 `hdc shell input tap` 等命令。
- 注意：`HDCDevice.__init__` 当前接收 `report_generator`，重构后应改为**回调注入**或经公共层抽象，避免直接依赖报告层（见验收）。

## 3. 依赖允许
- ✅ 公共层：`common.logger`、`common.config`、`common.utils`、`common.protocols.device_protocol.DeviceProtocol`、`common.types.screenshot.Screenshot`
- ✅ 三方：`hypium`（`UiDriver`）、`PIL`
- ❌ 报告层 `report.*`
- ❌ 执行层 `execution.*`

## 4. 设计约束
- `DeviceProtocol`（抽象）在公共层；`HDCDevice`（实现）在驱动层。执行层类型注解用 `DeviceProtocol`，`main.py` 装配 `HDCDevice` 注入。
- 新增设备实现（如 `MockDevice`、`RemoteDevice`）放 `driver/` 下，满足 `DeviceProtocol` 即可，无需改上层。
- `hdc/` 子模块是 HDC 协议专属实现，不泄漏到协议层。

## 5. 验收标准
- `driver/` 内 grep `from AutoTest.(report|execution)` 为空。
- `HDCDevice` 通过 `isinstance(device, DeviceProtocol)` 校验（`@runtime_checkable`）。
- `HDCDevice` 不直接 import `ReportGenerator`，改用公共层 `ReporterAbs` 或回调注入。
- 所有 `Tuple`/`Optional`/`Dict` 类型注解转为现代语法（`tuple`/`X | None`/`dict`）。
