# 00 - 代码规范（Code Style Spec）

> 本文件定义所有 `.py` 文件的硬性规范。Agent 写/改代码前必读。违反任意红线，`uv run ruff check SubAgents/AutoTestAgent-master` 应报错或需人工拒绝。
>
> 本规范同步自 HarmonyAgenticTesting；在 HarmonyAINativeSUITE 中，依赖与测试命令以套件根为执行目录，本目录 `pyproject.toml` 仅承载 AutoTest 的工具配置。

## 1. 设计原则（高内聚低耦合）

> 本节是全部代码的**统领性原则**，优先级高于后续格式细则。写任何函数/类/模块前，先回答：它是否高内聚？它是否可复用？

### 1.1 高内聚
- **单一职责（SRP）**：一个模块/类/函数只做一件事。模块内元素强相关，模块间弱依赖。
- **内聚优先于文件行数**：拆分超长文件时按**职责**切，而非按行数机械切。宁可一个 400 行的强内聚文件，也不要两个 300 行的弱内聚文件。
- **相关逻辑就近聚合**：同一业务的"数据+操作"放同包内，跨业务的共享逻辑下沉到 `utils/`。

### 1.2 低耦合
- **依赖抽象而非具体**：调用方依赖 `DeviceProtocol`/`ReporterAbs` 等抽象，不直接依赖 `HDCDevice`/`ReportGenerator`（装配处除外）。
- **少用全局状态**：禁止跨模块共享可变全局变量。需要共享上下文时经构造注入或经 L1 中性注册表。
- **限定可见性**：内部实现用 `_` 前缀私有化，仅暴露必要公开 API。

### 1.3 函数抽取与复用（核心要求）

**可独立成立、可复用的单点逻辑，必须抽离为单独函数，不得内联在业务流程里。**

#### 抽取判定（满足任一即应抽取）
1. **复用信号**：同一段逻辑在 ≥2 处出现（DRY）。
2. **可测试信号**：一段逻辑有明确输入输出、可脱离上下文独立验证。
3. **职责信号**：函数内出现"做一件完整子事"的代码块（如"解析响应""拼接路径""计算坐标"）。
4. **深度嵌套信号**：函数体内出现 ≥3 层嵌套或单函数 ≥40 行（软指标），提示职责过重。

#### 抽取规范
- 抽出的函数命名描述"**做什么**"而非"怎么做"：`parse_tool_result()` ✅ / `do_stuff()` ❌。
- **纯函数优先**：无副作用、只依赖入参的函数最易复用易测试。有副作用时在 docstring 标注。
- 参数化、去硬编码：路径、阈值、格式等通过参数传入，不写死。
- 返回结构化数据而非裸字符串拼接；复杂返回用 `dataclass` 或 `NamedTuple`。
- 公共函数放对位置：通用纯函数 → `utils/`；模块专属 → 所属模块。

#### 正反例

❌ **反例（内联、不可复用、难测试）**
```python
async def handle_step(self, raw: str):
    # 解析、校验、执行、上报全揉一起，换个地方想复用解析都拿不出来
    parts = raw.split("|")
    name = parts[0].strip()
    args = json.loads(parts[1]) if len(parts) > 1 else {}
    if not name:
        logger.error("empty tool name")
        return
    result = await self._call(name, args)
    self.report_generator.planner_tools_end(content=result)
    return result
```

✅ **正例（抽取后，各函数单一职责、可复用、可独立测试）**
```python
def parse_tool_call(raw: str) -> tuple[str, dict[str, Any]]:
    """解析 'name|{json}' 形式的工具调用串。

    Returns:
        (tool_name, arguments)，缺参时 arguments 为空 dict。
    """
    parts = raw.split("|", 1)
    name = parts[0].strip()
    arguments = json.loads(parts[1]) if len(parts) > 1 else {}
    return name, arguments


async def handle_step(self, raw: str) -> str:
    name, arguments = parse_tool_call(raw)
    if not name:
        logger.error("empty tool name")
        return ""
    result = await self._call(name, arguments)
    self.report_generator.planner_tools_end(content=result)
    return result
```
> `parse_tool_call` 成为可在 `verify_agent`/`memory`/测试中复用的纯函数。

### 1.4 模块/类的拆分时机
- 一个类承担 ≥3 个不相关职责 → 拆为多个类 + 协作。
- 一个文件 >600 行 → 按 1.1 内聚边界拆为多文件（详见 `REFACTOR-PLAN.md` P3）。
- 拆分后通过 spec 中的文件清单表同步更新。

## 2. 文件行数

| 规则 | 红线 | 说明 |
|---|---|---|
| 单文件最大行数 | **600 行** | 含空行与注释。超长必须按 §1.1 职责拆分。 |
| 放宽上限 | 650 行 | 仅当拆分会破坏强内聚单元时，可申请放宽到 650，但目标是回到 600。 |
| 单函数建议行数 | **≤40 行** | 软指标；超 40 行评估是否触发 §1.3 抽取信号。 |
| 模块/包 `__init__.py` | ≤100 行 | 只做导出聚合，不放逻辑。 |

> 自检命令（PowerShell）：
> `(Get-Content path\to\file.py \| Measure-Object -Line).Lines`

## 3. Import 规范

### 3.1 风格
- **统一绝对导入**：`from AutoTest.xxx import yyy`。
- **禁止** `sys.path.append` / `sys.path.insert` hack。如需将仓库根加入 path，靠正确安装包（`uv sync` 已将根目录作为包）或 `pyproject.toml` 配置，不在源码内 hack。
- 包内相对导入**仅限** `__init__.py` 内使用；普通模块一律绝对导入。

### 3.2 分组与排序（三段式）
每组之间**一个空行**，组内按字母序（`ruff isort` 强制）：

```python
# 1. 标准库
import asyncio
import json
import os
from datetime import datetime
from pathlib import Path

# 2. 第三方库
from agents import Agent, Runner
from openai import AsyncOpenAI
from PIL import Image

# 3. 本地库（AutoTest 自身）
from AutoTest.common.config import AppConfig
from AutoTest.common.protocols.device_protocol import DeviceProtocol
from AutoTest.common.logger import logger
```

### 3.3 禁止项
- 禁止 `from x import *`（通配导入）。
- 禁止跨多层目录的相对导入如 `...memory.xxx`，改用绝对路径。
- 禁止把 `import` 散落在函数体内（除规避循环导入的局部 import，须加注释说明）。
- **禁止未使用的 import**：代码中未引用的 import 必须删除。`__init__.py` 仅保留需要对外暴露的名称，其余一律清理。

## 4. 类型注解

### 4.1 基准：Python 3.10 现代语法
- **必须**使用内建泛型：`list[X]`、`dict[str, int]`、`tuple[int, str]`、`set[str]`。
- **必须**使用联合语法：`str | None`、`int | str`，**禁止** `Optional[X]` / `Union[X, Y]`（pyupgrade 会强制转换）。
- **禁止** PEP 695 泛型语法 `type X = ...`（3.12+ 才支持，破坏 3.10 兼容）。
- 存在前向引用或自引用时，文件首行加 `from __future__ import annotations`。

### 4.2 函数签名
- 公开函数/方法**必须**标注参数与返回类型。
- 抽取出的公共函数（§1.3）必须完整标注，保证复用方可读。
- 私有辅助函数鼓励标注，不强求。
- 复杂类型用 `TypeAlias` 或直接赋值别名：`JsonDict: TypeAlias = dict[str, Any]`。

### 4.3 dataclass
- 配置/数据载体优先用 `@dataclass`，字段带默认值与类型。
- 可变默认值用 `field(default_factory=list)`，**禁止** `= []` / `= {}`。

## 5. 命名

| 对象 | 风格 | 示例 |
|---|---|---|
| 类 | PascalCase | `ReportGenerator`、`HDCDevice` |
| 函数/方法 | snake_case | `get_screenshot`、`run_task` |
| 常量 | UPPER_SNAKE | `TOOL_REGISTRY`、`APP_PACKAGES` |
| 私有 | 前缀下划线 | `_run_shell_sync` |
| 模块文件 | snake_case | `tool_recorder.py` |
| 包目录 | snake_case | `perception` |

- 布尔变量/字段以 `is_`/`has_`/`enable_` 开头：`is_running`、`video_enable`。
- 缩写全大写或全小写保持一致：`HDC`（类前缀大写）、`url`（变量小写）。
- 函数名描述行为而非实现：`parse_tool_call` ✅ / `process_data2` ❌。

## 6. 格式化

- **行长**：120 字符（`line-length = 120`）。`ruff format` 自动处理超长换行。
- **缩进**：4 空格，禁止 Tab。
- **引号**：双引号 `"`（`quote-style = "double"`）。
- **尾随逗号**：多行集合/参数保留尾随逗号。
- 文件末尾保留一个换行符。

## 7. 注释与 Docstring

### 7.1 注释
- **复杂逻辑、非显然意图或业务约束应当加注释**，用中文，简洁说明"为什么"而非"做什么"。
- 避免显而易见的废话注释（如 `x = 1  # 设置 x 为 1`）。
- 禁止注释掉大段死代码——删除它，git 会保留历史。
- 抽取出的公共函数若逻辑非显然，可加简短注释说明复用场景。

### 7.2 Docstring
- **公开类与公开函数（含 §1.3 抽取函数）必须写 docstring**，说明用途、参数、返回。
- 私有/内部函数可不写，但复杂逻辑建议简述。
- 风格：Google 风格（Args / Returns / Raises 段落），中文描述。

```python
def parse_tool_call(raw: str) -> tuple[str, dict[str, Any]]:
    """解析 'name|{json}' 形式的工具调用串。

    Args:
        raw: 原始字符串，形如 ``"click|{\"x\": 1}"``。

    Returns:
        (tool_name, arguments)，缺参时 arguments 为空 dict。
    """
```

## 8. 异常处理

- 业务异常自定义并继承 `Exception`，命名以 `Error` 结尾。
- 捕获异常要具体（`except ToolCallError`），禁止裸 `except:` 或 `except Exception:` 吞异常（顶层入口除外）。
- `raise ... from err` 保留原因链，禁止裸 `raise` 丢上下文（B904 规则）。
- 顶层入口 `decision()` 等允许 `except Exception` 兜底并 `logger.exception`。

## 9. 日志

- 统一入口：`from AutoTest.common.logger import logger`。
- 禁止 `print` 进生产代码（调试用临时 `print` 提交前删除）。
- 日志级别：`logger.info` 流程、`logger.warning` 可恢复异常、`logger.error`/`logger.exception` 失败。

## 10. 配置与密钥

- 所有 `api_key` / `base_url` / 模型参数走配置，**禁止硬编码**。
- 本目录默认配置为 `AutoTest/config/config.yaml`，该文件受 Git 跟踪且密钥字段必须保持为空；真实本地秘密使用环境变量或本地未跟踪配置。
- 可调阈值、超时、步数等全部走配置，不在源码内写魔法数字。

## 11. 自检清单（提交前必跑）

```powershell
# 静态检查（在 HarmonyAINativeSUITE 根目录执行，必须 0 error）
uv run ruff check SubAgents/AutoTestAgent-master

# 格式校验（必须无 diff）
uv run ruff format --check SubAgents/AutoTestAgent-master

# 单元测试（优先运行与改动直接相关的测试；当前遗留测试尚未完成同步）
uv run pytest SubAgents/AutoTestAgent-master/tests/<directly-related-test>.py

# 超长文件扫描（>600 行需处理）
Get-ChildItem -Path AutoTest -Recurse -Filter *.py | ForEach-Object {
  $n = (Get-Content $_.FullName).Count
  if ($n -gt 600) { "$($_.FullName) -> $n lines" }
}
```

### 代码评审检查项（人工）
- [ ] 是否有可独立复用的逻辑被内联？→ 按 §1.3 抽取为公共函数。
- [ ] 是否重复逻辑 ≥2 处？→ 抽取复用。
- [ ] 函数是否 ≤40 行且单一职责？
- [ ] 是否依赖具体类而非抽象？
- [ ] 公开函数是否有 docstring 与类型注解？
- [ ] 新增可测逻辑是否补测试？→ 按 §12 补 `test_*.py`。
- [ ] 改动既有逻辑是否通过其测试？签名/行为变更是否同步更新测试？

## 12. 测试规范

### 12.1 新增需求必加测试
- 新增纯函数 / 可独立验证的类方法，**必须**配套 `test_*.py` 测试用例。
- 测试与被测模块对应：`AutoTest/xxx/yyy.py` → `tests/xxx/test_yyy.py`（目录结构镜像）。
- 文件命名 `test_*.py`，类 `TestXxx`，方法 `test_xxx`。

### 12.2 改动需通过测试
- 改动既有逻辑，**必须**通过其直接相关测试；当前遗留测试未同步时，不得把无关历史失败当作通过依据。
- 签名或行为变更，**必须**同步更新对应测试（调整断言、新增边界用例）。
- 删除既有公开方法，必须删除或迁移其测试。

### 12.3 测试范围
- **必须测**：纯函数（无 LLM/设备依赖）、数据类型（dataclass/Enum）、加载器（loader/config）、协议实现（AgentRegistry/ConfigManager）。
- **可 mock 测**：依赖 LLM/设备的类方法，用 `monkeypatch`/mock 隔离外部。
- **暂不测**：纯 I/O 或需真实设备的（`HDCDevice`），后续评估。

### 12.4 测试规范
- 用 `pytest`（套件根 dev 依赖）；异步测试需先在套件根声明 `pytest-asyncio`，不要依赖本目录参考 metadata。
- 测试**不依赖**外部网络/真实设备；用 `monkeypatch`/`tmp_path` 隔离。
- 一个测试类测一个模块，方法覆盖各分支/边界。
- 测试代码同样遵守 §1-§7（行数/import/类型注解）。
- 提交前至少通过与改动直接相关的测试；若涉及公共契约，补充或迁移对应测试后再扩大测试范围。
