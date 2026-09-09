# 05 - 公共层契约（common/）

> 路径：`AutoTest/common/`。最底地基，提供公共方法、数据类型、抽象接口、logger/config/utils。
> **零业务依赖：仅依赖标准库/三方；禁止 import 任何业务层（report/execution/driver）。**
> 公共层也不得感知 `dashboard/`、`testcase-manager/`；前台只能消费 AutoTest 暴露的稳定契约。

## 1. 文件清单与职责

| 子模块 | 职责 | 关键导出 |
|---|---|---|
| `config.py` | 配置加载 + 数据类 | `config_manager`、`AppConfig`、`ModelConfig`、`AgentConfig` 等 |
| `logger.py` | 统一日志入口 | `logger`、`configure_logger` |
| `utils.py` | 通用纯函数 | `retry_on_exception`、`extract_text_from_response` 等 |
| `types/` | 数据类型（dataclass/Enum） | `ReportEvent`、`EventType`、`Step`、`TimeCalculate`、`Screenshot`、`ActionType` |
| `protocols/` | 抽象接口（Protocol/ABC） | `DeviceProtocol`、`ReporterAbs` |

## 2. 核心契约

### 2.1 配置（config.py）
```python
@dataclass
class ModelConfig: ...


@dataclass
class AgentConfig: ...


@dataclass
class ContextCompressionConfig: ...


@dataclass
class ReflectionConfig: ...


@dataclass
class SpecialTestConfig: ...


@dataclass
class AppConfig: ...  # 聚合 execute/decision/verify 模型配置


class ConfigManager:
    def get_effective_config(self) -> AppConfig: ...


config_manager = ConfigManager()  # 全局单例
```
- 数据类可拆 `types/config_types.py`，`config.py` 保留加载逻辑 `config_manager`（建议）。

### 2.2 日志（logger.py）
```python
logger: logging.Logger
def configure_logger(...) -> None: ...
```
- 全仓统一入口 `from AutoTest.common.logger import logger`。

### 2.3 工具函数（utils.py）
- **纯函数**为主（无副作用、可独立复用，符合 `00-code-style.md §1.3`）。
- 如 `retry_on_exception`、`extract_text_from_response` 等。
- 不依赖任何业务层；复杂工具可拆 `utils/` 子包。

### 2.4 数据类型（types/）
```python
# types/reporter_types.py
class EventType(Enum): TASK_START/TASK_END/PLANNER_*/MCP_TOOL_*/GLM_*/SCREENSHOT
@dataclass class ReportEvent: ...; def to_dict(self) -> dict[str, Any]: ...
@dataclass class Step: index/step_type/title/desc/timestamp/screenshot_path/is_black_screen
@dataclass class TimeCalculate: @property duration(self) -> float: ...

# types/screenshot.py
@dataclass class Screenshot: base64_data/layout_data/width/height/is_sensitive/screenshot_path

# types/actions.py
class ActionType(Enum): ...
```
> `Step.is_black_screen`（默认 False）：步骤截图为全屏黑屏的感知预检标记，verify 据此降级 DOM 布局断言。

### 2.5 抽象接口（protocols/）
```python
# protocols/device_protocol.py
@runtime_checkable
class DeviceProtocol(Protocol): ...   # 详见 04-layer-driver.md §2.1

# protocols/reporter_abs.py
class ReporterAbs(ABC):               # 报告器抽象基类
    # 报告状态属性（子类覆盖；verify 经此访问步骤/视频目录，避免依赖报告层具体类）
    step_content: list[Any] = []
    video_dir: Path | None = None
    # Planner 层事件
    @abstractmethod def planner_agent_start(self, *args, **kwargs) -> None: ...
    @abstractmethod def planner_agent_end(self, *args, **kwargs) -> None: ...
    @abstractmethod def planner_llm_start(self, *args, **kwargs) -> None: ...
    @abstractmethod def planner_llm_end(self, *args, **kwargs) -> None: ...
    @abstractmethod def planner_tools_start(self, *args, **kwargs) -> None: ...
    @abstractmethod def planner_tools_end(self, *args, **kwargs) -> None: ...
    # Execute 层事件
    @abstractmethod def execute_agent_step_start(self, *args, **kwargs) -> None: ...
    @abstractmethod def execute_agent_do_start(self, *args, **kwargs) -> None: ...
    @abstractmethod def execute_agent_do_end(self, *args, **kwargs) -> None: ...
    @abstractmethod def execute_agent_step_end(self, *args, **kwargs) -> None: ...
    # Task 层事件
    @abstractmethod def task_start(self, *args, **kwargs) -> None: ...
    @abstractmethod def task_end(self, *args, **kwargs) -> None: ...
    @abstractmethod def token_usage(self, *args, **kwargs) -> None: ...
    @abstractmethod def verify_start(self, *args, **kwargs) -> None: ...
    @abstractmethod def verify_end(self, *args, **kwargs) -> None: ...
    # 非抽象扩展方法（有默认实现，子类按需覆盖；不破坏既有实现契约）
    def get_layout_path(self, screenshot_path: str) -> str: ...  # 截图→DOM布局文件路径，默认 ""
```
> **红线**：`DeviceProtocol`、`ReporterAbs` 方法签名变更需同步更新所有实现与 spec。

## 3. 依赖允许
- ✅ 仅标准库 + 三方（`pyyaml`、`openai`（仅类型）等）
- ❌ `report.*`、`execution.*`、`driver.*`

## 4. 设计原则
- 公共层是**地基**，所有业务层（含驱动层）都可依赖它。
- 抽象接口与数据类型集中于此，便于依赖倒置（DIP）：上层依赖抽象，下层实现，装配注入。
- 公共层不放业务逻辑，不放具体实现（如不生成 HTML、不调 hdc）。

## 5. 验收标准
- `common/` 内 grep `from AutoTest.(report|execution|driver)` 为空。
- `DeviceProtocol`、`ReporterAbs` 定义于此且被各层正确依赖。
- 所有数据类型用现代类型注解（`dict`/`list`/`X | None`），无 `Optional`/`Union`/`Dict`/`List`/`Tuple`。
- `utils.py` 中函数均为纯函数（无业务层副作用）。
