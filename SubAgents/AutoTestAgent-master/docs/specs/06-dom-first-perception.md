# 06 - DOM-first 感知 + 视觉回退

> 本文档定义在纯视觉 GUI 测试方案之上，叠加 **DOM 感知** 的分层设计。决策层与执行层均先基于 DOM（纯文本 `dom_model`）感知决策；DOM 不足或无法决策时回退到视觉（多模态决策/执行模型 + 图片）。
>
> 本设计同步自 HarmonyAgenticTesting；当前子代理的测试目录名为 `tests/`，对应测试套件尚未同步。

## 1. 目标

- 决策层（Planner）与执行层（HypiumMCPAgent）统一改为 **DOM-first 感知**。
- DOM 可用时，使用**纯文本 DOM 模型**（`dom_model`）感知，不依赖多模态能力（成本更低、可控性更强）。
- DOM 不足（布局缺失 / 节点数过少）或模型报告无法基于 DOM 决策时，**回退到现有视觉路径**（多模态模型 + 图片）。
- 抓图与 dump DOM 同时进行（现状已满足），同一轮内完成 DOM→视觉回退，不中断单步 / Planner 循环。

## 2. 分层与依赖

新模块 `AutoTest/execution/perception/` 属于**执行层**，供 Planner（决策层）与 Executor（执行层）共同复用，不违反四层依赖方向（`report → execution → driver → common`）。

```
execution/
├── perception/                 # 新增：DOM 感知共享服务
│   ├── __init__.py
│   ├── dom_observation.py      # 读 layout_data → DomObservation
│   ├── perception_router.py    # 回退判定
│   ├── screen_analyzer.py      # 黑屏预检：base64 截图 → is_full_black_screen
│   └── blackscreen/            # 全屏黑屏规则检测器（移植自 blankdetector C++）
├── planner/                    # 决策层
│   ├── planner_agent.py        # 组装 PerceptionAwarePlannerModel
│   ├── perception_aware_model.py  # 新增：DOM/视觉双路径路由模型
│   └── decision_hooks.py       # on_llm_start 注入 DOM 文本 / 图片
└── executors/hypium_mcp_agent/ # 执行层
    └── agent.py                # _execute_step 每步 DOM-first
```

## 3. 感知模块契约

### 3.1 `dom_observation.py`

```python
@dataclass
class DomObservation:
    available: bool  # layout_data 非空且可解析
    node_count: int  # 布局树节点总数
    text: str  # 喂给模型的原始 JSON（本轮全量注入）
    raw: dict | None  # 根节点原始 dict
```

- `parse_layout(layout_data: str) -> dict | None`：`json.loads`，失败返回 `None`。
- `count_nodes(root: dict) -> int`：递归统计 `children` 节点总数。
- `build_observation(layout_data: str, prune=None) -> DomObservation`：
  - 空 / 解析失败 → `DomObservation(available=False, node_count=0, text="")`。
  - `prune: Callable[[dict], bool] | None` 为可选裁剪器，默认 `None`（本轮全量输出）。

> 说明：DOM 文本直接读取 `layout_data`（JSON）原样喂给模型，**不复用 LayoutToXPath 做观察序列化**。

### 3.2 `dom_resolver.py`

仅此处复用 `LayoutToXPath`（解析 `layout_data` 得到 `LayoutElement`）。

```python
def resolve_point(layout_data: str, ref: dict, width: int, height: int) -> list[int] | None:
    # ref: {"text" | "id" | "element_type" | "bounds"} 之一
    # 返回控件中心像素 [x, y]；找不到返回 None（触发回退）

def resolve_bounds(layout_data: str, ref: dict, width: int, height: int) -> list[int] | None:
    # 返回控件 bounds 像素 [left, top, right, bottom]；找不到返回 None（触发回退）

def point_in_bounds(bounds: list[int], offset: list[int], width: int, height: int) -> list[int]:
    # offset: [x, y] 为元素内 0-1000 相对偏移；返回换算后的像素点（越界钳制到屏幕内）

def project_point(coord: list[int], width: int, height: int) -> list[int]:
    # coord: [x, y] 为全屏 0-1000 归一化坐标；返回像素点

def project_rect(rect: list[int], width: int, height: int) -> list[int]:
    # rect: [l, t, r, b] 为全屏 0-1000 归一化矩形；返回像素矩形 [left, top, right, bottom]
```

匹配优先级：`text` 精确 > `id` > `bounds` 中心 > 面积最小候选。

**坐标语义按动作区分**（见 §4）：
- `point_in_bounds` 用于 **Swipe**：模型引用一个容器控件 + 容器内 0-1000 相对偏移的 start/end。
- `project_point` / `project_rect` 用于 **Drag / Pinch**：模型直接给全屏 0-1000 归一化坐标，不绑定控件。

### 3.3 `perception_router.py`

```python
def should_use_dom(obs: DomObservation, min_count: int) -> bool:
    return obs.available and obs.node_count >= min_count

def is_self_declared_fail(action: dict | None) -> bool:
    # action 是否带 cannot_locate 标记
```

**回退触发路径（两条）**：
1. `should_use_dom(...) == False` → 不调 `dom_model`，直接走视觉。
2. DOM 模型输出 `cannot-locate` / 无法决策 → 回退视觉。

## 4. DOM 模型输出契约（执行层）

`dom_model`（纯文本）读 DOM JSON，**直接调用与视觉相同的 MCP 工具**（`self._tools`）。两条感知路径的**模型输出坐标系不同**（2026-08-29 起，`26765f4`）：

- **DOM 路径**：模型输出**像素绝对坐标**（与 DOM 元素 `bounds` 同域；prompt 明确禁止自行换算为 0-1000，直接照抄 bounds 数值）。像素 → 0-1000 的换算由 `DomExecutor` 代码完成，消除 LLM 心算换算的漏转问题。
- **视觉路径**：模型直接输出 **0-1000 归一化坐标**（`hypium_mcp_system` 系列 prompt 约定）。

两条路径在 `DomExecutor` 返回处收敛为**完全同构**的 tool_call 列表：下游（`_pending_tool_calls` → `_execute_tool` → 设备/MCP 工具）**只见 0-1000 归一化坐标**。

### 4.1 双坐标系契约（架构约束，改动需同步）

| 环节 | DOM 路径 | 视觉路径 |
|---|---|---|
| 模型输出 | 像素绝对坐标（与 DOM bounds 同域） | 0-1000 归一化坐标 |
| 换算位置 | `DomExecutor` 返回前，代码侧 `_convert_tool_calls_to_normalized` | 无需换算 |
| 换算公式 | `_normalize_pixel`：`round(v / total * 1000)`，钳制 [0, 1000] | — |
| 历史回灌 | 逆变换 `_restore_pixel_args`（0-1000 → 像素），与当前 DOM bounds 同坐标系，避免模型误读归一化坐标为像素而反复重试同一点击 | 原样回灌 |
| 分辨率注入 | 注入 `screen_info`（`width`/`height`）供模型感知像素边界 | **不注入**（像素数值会诱导模型输出像素坐标，见 `engine._decide_visual`） |

DOM 模型输出的坐标类参数（均为像素，经代码转换后才为归一化）：

| 工具 | 参数 | DOM 模型输出语义（像素） |
|---|---|---|
| click / double_click / long_click | `pos=[x, y]` | 目标控件中心（`x=(left+right)/2`、`y=(top+bottom)/2`） |
| swipe | `start`/`end` | 像素坐标 `[x, y]`（容器内滑动时用容器 bounds 推算） |
| drag | `start`/`end` | 像素坐标 `[x, y]` |
| pinch_in / pinch_out | `left/top/right/bottom` + `scale`/`direction` | 像素矩形（直接取目标区域 bounds） |

**修改注意（新增/调整坐标类工具参数时必须遵守）**：

- 坐标类参数须同步登记到 `dom_executor.py` 的 `_PIXEL_COORD_ARRAY_PARAMS`（`[x, y]` 数组）/ `_PIXEL_COORD_SCALAR_PARAMS`（标量 → 轴向），漏登记会使 DOM 路径像素坐标未转换直发设备，点击位置错误。
- 正向（像素→归一化，`_convert_pixel_args`）与逆向（`_restore_pixel_args`，历史回灌）两处映射必须同步维护。
- 行为由 `tests/execution/perception/test_dom_executor.py` 覆盖（`test_swipe_start_end_converted_before_return`、`test_tool_call_coords_restored_to_pixel` 等）；迁移该测试前，需以上游契约为准补充等价验证。

### 4.2 输出三态契约

`dom_executor.try_action` 返回 `DomExecResult(state, tool_calls, message)`，区分三种态（**不能仅凭「是否有 tool_call」判断回退**）：

| state | 触发 | 系统动作 |
|---|---|---|
| `action` | 有 tool_call（归一化坐标） | 交给 `_pending_tool_calls` + `_execute_tool` 执行 |
| `finished` | 无 tool_call，模型输出 `任务完成：<汇报>`（单行标记，风格与决策层一致） | 直接结项：不回退视觉、不执行工具 |
| `fallback` | 无 tool_call 且未声明完成（越 `无法决策：` 标记或含糊文本）；DOM 不足/异常 | 回退视觉 |

- **完成标记** `任务完成：`：上一步操作已成功、本步无需动作，或任务确定受阻 → 终态，跳过 `_call_llm_and_build_action`。
- **无法决策标记** `无法决策：`：DOM 信息不足以确定下一步（复用决策层 `is_self_declared_fail`）。
- prompt 要求模型不调用工具时，`完成` 与 `无法决策` 二者必选其一，不得含糊转述。

> 兼容说明：`dom_parser.py` / `dom_resolver.py` / `dom_tool_builder.py`（旧 XML 协议）**暂保留**及其测试保留，但执行路径不再调用。

## 5. 配置

`config.yaml` 新增**可选** `dom_model`（设计同 `decision_model`，支持单 dict 或 list）：

```yaml
dom_model:
  - name: "qwen3.7-plus"
    provider: "openai"
    base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1"
    api_key: "xxxxxxx"
    temperature: 0.1
    top_p: 0.9
    frequency_penalty: 0.0
    node_min_count: 3   # 可选，缺省 3
```

`AppConfig` 新增：
- `dom_models: list[dict[str, Any]]`（默认空列表）
- `dom_node_min_count: int = 3`

模型实例化：
- 执行层 DOM 感知：同步 OpenAI client，用 `dom_models[0]` 或回退 `execute_model`。
- 决策层：`dom_models` 或 `decision_models` 走 `create_multi_model`。

## 6. 执行层集成（HypiumMCPAgent `_execute_step`）

```
1. 抓图（image + layout_data）
2. obs = build_observation(layout_data)
3. if should_use_dom(obs, min_count):
       dom 输出 = dom_model 读 DOM 文本并调用 MCP 工具（同步 client，加载 self._tools）
       有 tool_call → 直接作为 _pending_tool_calls 执行
       无 tool_call（无法基于 DOM 决策）→ 回退视觉
4. 视觉路径（现状）：主多模态模型 → 现有工具调用
```

- DOM 路径**产出与视觉路径同构的工具调用**（`_pending_tool_calls` 格式），与视觉路径在 **`_pending_tool_calls` + `_execute_tool`** 处收敛（`HypiumMCPAgent` 实际走 MCP 工具，不走 `ActionHandler`）。
- 报告 / 历史 / step_count / 上下文（`_context`）逻辑 DOM 与视觉路径**共用**，不重复。

## 7. 决策层集成（Planner）

### 7.1 注入（`decision_hooks.on_llm_start`）

```
1. 抓图（image + layout_data），Screenshot 存入共享注册表（供回退复用，避免重复抓图）
2. obs = build_observation(layout_data)
3. if should_use_dom(obs, min_count):
        注入 DOM 文本（input_text），不注入图片 → dom_model
   else:
        注入图片（现状）→ decision_model
```

**visual-first 模式黑屏预检**：注入截图前先做像素级黑屏预检
（`screen_analyzer.is_full_black_screen`，规则算法见 `blackscreen/` 子包）。
判定为全屏黑屏且 DOM 可用时，本轮直接注入 DOM 文本（无图输入 → 路由
dom_model），跳过视觉调用；DOM 不可用则回退视觉注入截图。黑屏降级
不依赖视觉模型输出"无法识别屏幕"声明（该弱约束链路已删除）。

DOM 注入格式：

```
** Screen Info **
current_app: xxx

** DOM 布局 **
<obs.text 原始 JSON>
```

### 7.2 模型路由：`PerceptionAwarePlannerModel`（新增）

包装模型，`get_response(input)` 内处理：

```
if input 含图片:
    return base_model(input)             # 视觉路径：decision_model
else:
    resp = dom_model(input)              # DOM 路径
    if resp 无有效工具调用 或 含无法决策标记:
        img = 从注册表取回图片
        return base_model(input + 图片)   # 回退视觉，同一轮内完成
    return resp
```

- `base_model` = `PlannerSensitiveContentFallbackModel(create_multi_model(decision_models))`（保留敏感内容回退）。
- `dom_model` = `create_multi_model(dom_models or decision_models)`。
- 回退发生在**同一轮**（模型包装层内），agents 循环不感知。

### 7.3 决策层"无法决策"判定（选 B）

复用 `MultiProviderModel._has_actionable_output` 判断：`dom_model` 未产出有效工具调用，或返回内容含"无法基于 DOM 决策"标记（prompt 中明确要求 DOM 感知无法决策时返回无法决策），即判定回退视觉。

### 7.4 黑屏步骤的 verify 降级（2026-08-26 新增）

黑屏步骤走 DOM 感知后，其截图对视觉断言无信息量，verify 层同步降级：

- **标记链路**：执行侧 `PerceptionOutcome.black_screen`（黑屏预检命中即置位，无论 DOM 成败）→
  engine → `execute_agent_do_start(is_black_screen=...)` → 报告层 `Step.is_black_screen`。
- **verify 守卫**（`VerifyAgent._degrade_for_black_screen`，确定性规则而非 prompt 约束）：
  所选验证工具涉及步骤黑屏 → 整体降级为 `dom_assert`（新增 DOM 布局断言工具，纯文本调 verify 模型）。
  图片类工具看涉及步骤集合；`video_assert` 仅看末尾步骤（区间中间黑屏如启动闪屏不影响）。
- **黑屏判定双保险**：优先读 `Step.is_black_screen` 标记；缺失（planner/tool 步骤）时对截图
  像素检测（复用 `screen_analyzer.is_full_black_screen`）+ 实例缓存。
- **DOM 文件来源**：报告层 `save_screenshot` 落盘 `layout/xxx.json` 时记录截图→布局映射，
  verify 经 `ReporterAbs.get_layout_path(screenshot_path)` 反查（默认实现返回 `""`）。
- 布局缺失/不可解析 → 诚实失败（"黑屏步骤无可用DOM布局"），不静默通过。
- 详见 `03-layer-execution.md` §4.3。

## 8. 错误处理

| 场景 | 处理 |
|---|---|
| DOM 解析失败（JSON 抛错） | `available=False` → 直接视觉，不抛异常 |
| `dom_resolver` 找不到控件 | 返回 `None` → 该动作回退视觉 |
| `dom_model` 调用异常（网络/超时） | 捕获 → 回退视觉，不中断单步 |
| 决策层 `dom_model` 异常 | 捕获 → 直接用 `base_model`（视觉），不中断 Planner 循环 |
| 决策层无行动输出 / 无法决策标记 | 同一轮内取图回退 `base_model` |
| 黑屏预检异常（解码/检测失败） | fail-open 按非黑屏处理 → 视觉路径，不抛异常 |
| 黑屏步骤无可用 DOM 布局（verify） | 诚实失败，不静默通过 |

所有回退点统一走现有视觉路径，不新增并发 / 重试逻辑。

## 9. 测试计划

- `dom_observation_test`：build_observation 空 / 坏 JSON / 有效树 / 裁剪；count_nodes 计数。
- `dom_parser_test`：可执行输出 → action dict；`cannot-locate` → 标记；引用转坐标；Swipe 容器+偏移、Drag/Pinch 归一化坐标。
- `dom_resolver_test`：text / id / bounds 匹配；找不到 → None；`point_in_bounds` 容器内偏移换算；`project_point`/`project_rect` 归一化换算。
- `perception_router_test`：should_use_dom 边界（min_count）、自定义 min_count。
- `perception_aware_planner_model_test`：含图 → base_model；纯文本 → dom_model；无行动输出 → 回退 base_model（含图）；无法决策标记 → 回退。
- 配置解析测试：`dom_model` 单 dict / list、`node_min_count` 缺省。

## 10. 验收标准

- 决策层：DOM 可用时走 `dom_model`（纯文本）；DOM 不足或无法决策时回退 `decision_model` + 图片。
- 执行层：每步先用 DOM 感知选控件；自我声明失败或 DOM 不足时回退视觉。
- 全程不硬编码密钥；在套件根执行 `uv run ruff check SubAgents/AutoTestAgent-master` 0 error、`uv run ruff format --check SubAgents/AutoTestAgent-master` 通过；单文件 ≤600 行。
- 不新增第三方依赖（DOM 原样 JSON 喂模型）。
- 与感知改动直接相关的 pytest 测试全绿；当前上游测试未同步时，先迁移或补充等价契约测试。

## 11. 后续迭代（本轮不做）

- DOM 节点数上限裁剪（`prune` hook），解决大 JSON token 超限 / 截断。
- 决策层 DOM 感知的细粒度控件决策（当前交由执行层定位控件）。
