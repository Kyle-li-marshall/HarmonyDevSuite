# 03 - 执行层契约（execution/）

> 路径：`AutoTest/execution/`。含规划/执行/验证 Agent + 工具/skill/memory/prompt 管理。
> **依赖：驱动层、公共层；禁止依赖报告层。**

## 1. 子模块清单

| 子模块 | 职责 | 来源 |
|---|---|---|
| `planner/` | 规划 Agent：任务拆解、决策编排、Runner 调度 | 原 `layered_agent_cli/` |
| `executors/` | 执行 Agent：视觉识别→设备动作（含 `engine/` 通用执行引擎） | 原 `execute_agents/` |
| `perception/` | DOM/视觉感知编排与回退判定（orchestrator/dom_executor/router） | 2026-08 引入 |
| `verify/` | 验证 Agent：选工具→断言→返回 bool | 原 `verify_agent/` |
| `tools/` | MCP 工具注册、产出格式统一、目录加载 | 原 `layered_agent_cli/mcp_tools.py` |
| `skill/` | 技能定义与加载（`skill_manager` + `skills/` 目录） | 原 `layered_agent_cli/skill_manager.py` |
| `memory/` | 上下文压缩、反思、录制/回放、XPath 缓存 | 原 `memory/` |
| `prompts/` | 全部 prompt 指令集中管理 | 原散落各 provider 的 `prompts*.py` |

## 2. planner（规划 Agent）

### 2.1 公开契约
```python
async def decision(
    task: str,
    config: AppConfig,
    report_generator: ReporterAbs,
    device: DeviceProtocol,
) -> str: ...  # 返回 "任务结果: 通过/不通过，原因: ..."


def create_planner_agent(
    config: AppConfig,
    device: DeviceProtocol,
    report_generator: ReporterAbs,
) -> Agent | None: ...


class DecisionHooks(RunHooks):
    def __init__(self, device, session, report_generator, tool_recorder) -> None: ...
```

### 2.2 文件
- `planner/decision.py`（编排主流程，≤150 行）
- `planner/planner_agent.py`（装配 Agent + 指令）
- `planner/decision_hooks.py`（生命周期钩子：截图/录制/上报；含工具失败终局判定——统一 payload `success=False` 触发任务终止，`execute/verify/delegate_skill/summary` 豁免走自有契约）
- `planner/planner_model.py`（多模型感知包装 `PerceptionAwarePlannerModel`）
- 多模型工厂 `create_multi_model()` 已下沉公共层 `common/model_factory.py`（原 `planner/model_factory.py` shim 已删除，2026-08-22）

## 3. executors（执行 Agent）

### 3.1 公开契约
```python
class BaseAgent(ABC):  # executors/base_agent.py
    def __init__(
        self,
        model_config,
        agent_config,
        device: DeviceProtocol,
        confirmation_callback=None,
        thinking_callback=None,
        report_generator: ReporterAbs = None,
        **kwargs,
    ) -> None: ...
    @abstractmethod
    def run(self, task: str) -> str: ...
    @abstractmethod
    def reset(self) -> None: ...
    @property
    @abstractmethod
    def step_count(self) -> int: ...
    @property
    @abstractmethod
    def screenshot(self) -> list[Any]: ...
    @property
    @abstractmethod
    def context(self) -> list[dict[str, Any]]: ...
    @property
    @abstractmethod
    def is_running(self) -> bool: ...


class AgentFactory:  # executors/agents_factory.py
    _registry: dict[str, type] = {}

    @classmethod
    def register(cls, name: str) -> Callable: ...  # @AgentFactory.register("glm")
    @classmethod
    def get_agent_class(cls, provider: str) -> type: ...
    @classmethod
    def create(cls, provider="glm", *args, **kwargs) -> Any: ...
```
> **红线**：`BaseAgent` 公开方法签名变更需同步更新所有实现与本 spec。

### 3.2 provider 子包
- `executors/general/` `glm/` `hypium_mcp_agent/` `skill_sub_agent/` + 通用 `engine/` 包
- 每个 provider 含 `agent.py`(BaseAgent 子类) + `parser.py`(解析) + prompt（移至 `prompts/`）。
- `hypium_mcp_agent/agent.py`（103 行薄壳）与 `skill_sub_agent/agent.py` 均**组合** `engine/MCPExecutionEngine`，复用感知/决策/执行循环。
- `skill_sub_agent/`（2026-08-24 由平铺 `skill_sub_agent.py` 升级为子包）：`agent.py`（`delegate_skill` 工具与子代理装配）+ `skill_tools.py`（子代理专属工具，`@register_skill_tool` 注册表）+ `script_runner.py`（技能脚本执行，录制/回放共用）。`__init__.py` re-export `delegate_skill`，消费方 `from ...executors.skill_sub_agent import delegate_skill` 零改动。
- 新增 Agent：实现 `BaseAgent` + `@AgentFactory.register("xxx")` + 在 `_load_builtin_agents` 注册。

### 3.3 engine/ 通用执行引擎包
路径：`executors/engine/`。`MCPExecutionEngine`：感知 → 决策 → 操作 的单步执行引擎（provider 无关，仅依赖 `ToolExecutor` 协议），承载工具加载、工具分发、click_caches 录制、DOM/视觉感知调度与报告输出。构造参数 `log_tag`（默认 `"HypiumMCPAgent"`）标识当前 agent，向下贯穿 DomExecutor/PerceptionOrchestrator/`RecordingContext`：引擎及感知栈日志前缀 `[<log_tag>]`、token 上报 `source` 均取该值——主 executor 走默认值，`SkillSubAgent` 传 `"SkillSubAgent"`，使共用同一引擎的两条日志流与报告 token 统计可区分。

| 文件 | 行数 | 职责 |
|---|---|---|
| `engine.py` | 532 | 引擎主体：`_execute_step` 步骤循环、`_execute_tool` 分发、`_decide_visual` 视觉决策、`_stream_request` 流式请求 |
| `tool_builder.py` | 55 | `build_tool_definitions` / `dispatch_tool` |
| `tool_executors.py` | 63 | `FunctionToolExecutor`（统一 payload 解析，失败自报告 `success=False`） |
| `xpath_saver.py` | 351 | click_caches 录制（单点/双点/矩形/文本/脚本缓存；`RecordingContext` 只读快照解耦引擎，含 `log_tag` 字段） |
| `action_builder.py` | 79 | tool_call → 像素 action dict（GLM_ACTION 报告格式） |

感知编排：`engine` 经 `perception/PerceptionOrchestrator`（见 §3.4）按 `perception_mode`（visual/dom/visual-first）调度 DOM/视觉感知。

### 3.4 perception/ 感知子包
路径：`execution/perception/`。DOM-first 与视觉感知的编排/回退（含黑屏预检），DOM 与视觉路径收敛于同一执行出口（`_pending_tool_calls`/`_execute_tool`），保证报告与录制一致。

| 文件 | 行数 | 职责 |
|---|---|---|
| `orchestrator.py` | 177 | `PerceptionOrchestrator`：两段式编排（append 前 `pre_step_dom` 预决策 / append 后 `dispatch` 分派三模式），产出 `PerceptionOutcome`；visual-first 黑屏预检命中时跳过视觉直接 DOM |
| `dom_executor.py` | 380 | `DomExecutor`：DOM 布局 → MCP 函数调用；模型输出像素坐标（与 DOM bounds 同域），代码统一转换为 0-1000 归一化后返回（历史回灌逆变换还原像素，见 06 §4.1 双坐标系契约），三态结果 action/finished/fallback |
| `dom_observation.py` | 114 | `build_observation`：layout_data JSON → `DomObservation`（可用性/节点数） |
| `post_action_probe.py` | 124 | 动作后即时取证：动作类工具（`PROBE_TOOLS`）成功后立刻截图+dump DOM，与步初快照做节点级 diff，返回 `ProbeResult`（结论+证据本体）；结论经 `append_probe_to_envelope` 以 `post_action_check` 字段回灌 tool result（AgentConfig `post_action_probe` 开关，默认开；取证失败静默跳过不阻断主流程）。证据本体经 engine 步内收集（`_step_probes`）→ `execute_agent_do_end(post_action_probes=...)` 落盘挂到 `Step.post_action_check`/`Step.post_action_screenshot_path`，供 verify 的 `dom_assert` 读取（见 §4.3） |
| `perception_router.py` | 48 | 回退判定：`should_use_dom`/`is_self_declared_fail`/`has_task_concluded` |
| `screen_analyzer.py` | 33 | 黑屏预检适配：base64 截图 → `is_full_black_screen`（fail-open，任何异常按非黑屏处理） |
| `blackscreen/` | 241 | 全屏黑屏规则检测器（移植自 blankdetector C++：step=16 采样 → 梯度守卫 → 黑像素占比 ≥0.90 → 文本行排除） |

> 旧方案遗留 `dom_parser.py`/`dom_resolver.py`/`dom_tool_builder.py`（文本输出→解析→坐标→tool_call 链路）已删除（2026-08-22）：现 DomExecutor 经 `chat.completions tools=MCP` 直接获得结构化 tool_calls（归一化坐标），该链路废弃。

回退语义：DOM 解析失败/模型异常均回退视觉，不中断单步；verify 后无 actionable 输出且非自声明失败视为任务结项，不回退。visual-first 的黑屏降级由**像素级预检**驱动（不再依赖视觉模型输出"无法识别屏幕"声明）：黑屏且 DOM 可用 → 直接 DOM 感知；黑屏但 DOM fallback → 回退视觉兜底。Skill 子代理复用同一引擎（`MCPExecutionEngine`），预检自动生效。

黑屏标记链路：预检命中的步骤经 `PerceptionOutcome.black_screen` → engine `execute_agent_do_start(is_black_screen=...)` → `Step.is_black_screen` 落入报告步骤，供 verify 层降级判定（见 §4.4）。

## 4. verify（验证 Agent）

### 4.1 公开契约
```python
class VerifyAgent:  # verify/agent.py
    def __init__(self, report_generator: ReporterAbs, config: AppConfig, device: DeviceProtocol) -> None: ...
    def verify(self, description: str) -> tuple[bool, str]: ...


@collect_function_tool
def verify(description: str) -> str: ...  # 返回 JSON {"result": bool, "reason": str}
```
- `verify` function_tool 经注册表/注入取 `VerifyAgent` 实例（**禁止** import 报告层，依赖公共层 `ReporterAbs`）。

### 4.2 验证工具集（原 `verify_tools.py` 634 行 → 拆 3 文件，各 ≤282 行）
路径：`execution/verify/`
| 文件 | 职责 |
|---|---|
| `assert_common.py` | 共享底层：`_load_image_base64`/`_create_client`/`_call_vision_model`/`_parse_verification_result` |
| `image_asserts.py` | 图片与 DOM 断言：`one_image_assert`/`multi_image_assert`/`cross_step_image_assert`/`refer_image_assert`/`dom_assert` |
| `video_asserts.py` | 视频断言：`call_video_verify_api`/`video_assert_tool` |

| 断言工具 | 入参 | 用途 |
|---|---|---|
| `one_image_assert` | `(description, image_path)` | 单图断言 |
| `multi_image_assert` | `(description, image_path, prev_image_path)` | 前后两图对比 |
| `cross_step_image_assert` | `(description, image_path, cross_step_image_path, cross_step_scene_name)` | 跨步骤对比 |
| `refer_image_assert` | `(description, image_path, refer_image_path)` | 与参考图对比 |
| `dom_assert` | `(description, dom_paths)` | DOM 布局断言（黑屏步骤降级用，纯文本） |
| `video_assert_tool` | `(description, ...)` | 视频断言 |

### 4.3 黑屏步骤的验证降级（确定性守卫）

verify 选择工具后经 `_degrade_for_black_screen` 守卫：所选工具**涉及步骤**的截图为全屏黑屏时，
强制整体降级为 `dom_assert`（不依赖 prompt 约束，与感知层黑屏预检同哲学）：

- 黑屏判定（`_is_step_black`，双保险 + 实例缓存）：优先读 `Step.is_black_screen` 感知预检标记；
  缺失时（planner/tool 步骤）对截图做像素级检测（复用 `perception.screen_analyzer.is_full_black_screen`）。
- 涉及步骤范围（`_collect_select_step_indexes`）：图片类工具 = current + prev/refer/cross 关联步骤；
  `video_assert` = 仅末尾步骤（区间中间黑屏如启动闪屏不影响视频验证）。
- 降级结果 `dom_step_indexes` 携带涉及步骤 index（保留前后对比语义：multi 降级后带 current+prev 两个 DOM），
  `reason` 记录降级原因供报告追溯；LLM 选择与规则 fallback 两条路径均过守卫。
- DOM 路径解析：`Step.screenshot_path` → `ReporterAbs.get_layout_path()`（generator 在 `save_screenshot`
  落盘时记录截图→布局映射）；布局缺失/不可解析 → 诚实失败（"黑屏步骤无可用DOM布局"）。
- 动作后取证布局并入（`_resolve_dom_paths`）：带 `Step.post_action_screenshot_path` 的步骤，
  其取证布局（动作后立刻 dump，含 toast 等瞬时反馈）先于步骤主布局置于 `dom_paths`
  （时间顺序语义）；选择时间线同步骤展示 `post_action_check` diff 结论供工具选择参考。
- 选择时间线为 LLM 标注 `black_screen: true/false` 字段，引导初始选择即避开黑屏步骤的视觉断言。

### 4.4 视频工具子包（原 `video_tools.py` 933 行 → `video_tools/` 包，5 文件）
路径：`execution/verify/video_tools/`
| 文件 | 职责 |
|---|---|
| `__init__.py` | 纯包说明（原 re-export 兼容层已删除，2026-08-22；请直接从子模块导入） |
| `video_ops.py` | ffmpeg 路径、时长、编码、压缩、裁剪 |
| `recorder.py` | 片段元数据录制 |
| `mapping.py` | 时间映射与基于映射的裁剪 |
| `merger.py` | 视频合并与目录查找合并 |

依赖链：`video_ops` ← `mapping`（←`recorder`）← `merger`，无循环。子模块间用绝对导入。

## 5. tools / skill / memory / prompts

### 5.1 tools（工具管理，已拆分：原 `mcp_tools.py` 995 行 → `mcp_tools/` 包）
路径：`execution/tools/mcp_tools/`
| 文件 | 职责 |
|---|---|
| `__init__.py` | 核心工具（execute/app 操作/summary）+ re-export（278 行） |
| `registry.py` | `TOOL_REGISTRY`/`collect_function_tool`/`get_driver`（35 行） |
| `loader.py` | `load_tools_from_file`/`load_tools_from_directory`（55 行） |
| `result_parser.py` | `parse_v2_output`/`detect_failure` 结果解析（92 行） |
| `summarizer.py` | `_summarize_context` 执行历史摘要（75 行） |
| `tool_output.py` | 统一产出格式：`build_tool_output`/`parse_tool_output`/`merge_tool_envelope` |
| `../function_registry.py` | 原生函数工具注册表工厂：`create_tool_registry`/`build_registry_tools` + docstring 解析 schema 推断 |

注册机制（Planner 侧）：各子模块 `@collect_function_tool` 注册到 `registry.TOOL_REGISTRY`，`__init__` import 触发。外部 `from AutoTest.execution.tools.mcp_tools import X` 零改动。

注册机制（Executor 侧，与 Planner 侧职责不同勿混用）：
- 原 `executors/mcp_agent` 包已删除（2026-08-22，与 MCPExecutionEngine 约 70% 重复且全仓库零使用）；hypium MCP 工具由 `MCPExtension.list_tools` 从 hypium_mcp SDK 运行时拉取（无本仓库注册表），经 `exclude_names` 过滤与自定义/Planner 工具重名项
- `hypium_mcp_agent/custom_tools.py` 经 `register_custom_tool` 注册 `CUSTOM_TOOL_REGISTRY`（注册原生函数，schema 由 `inspect.signature` 推断）
- 工具产出格式：Executor 侧全部工具必须 `build_tool_output` 统一 JSON（`success`/`action`/`message`/`error`）；执行出口用 `merge_tool_envelope` 合并，失败自报告 `success=False`，不依赖异常捕获
- Planner 侧：设备操作类工具（start_app/stop_app/wait 等）同样使用 `build_tool_output`；`execute`/`verify`/`delegate_skill`/`summary` 保持自有结构（planner replan/断言/结项契约），不包装

注册机制（SkillSubAgent 侧）：`executors/skill_sub_agent/skill_tools.py` 经 `@register_skill_tool` 注解注册到独立 `SKILL_TOOL_REGISTRY`（`tools/function_registry.py` 工厂创建；schema 由签名推类型 + Google 风格 docstring `Args:` 段推中文描述），`get_skill_tools()` 经 `build_registry_tools` 构建。与 Planner `TOOL_REGISTRY` 相互隔离——Planner 装饰器产出 agents SDK `FunctionTool` 对象（消费端 `Agent(tools=...)`），SkillSubAgent 消费原生函数 dict（`FunctionToolExecutor`），两者包装格式与注册表均不可混用。

`custom/` 子目录：动态加载的工具脚本，由 `main.py` 经 `load_tools_from_directory` 在运行时加载注册（原根 `mcp_tools/` 已并入）。`media_generator.py` 中的 `generate_random_gradient_image/video_to_device` 已改由 SkillSubAgent 侧（`skill_tools.py`）直接持有，不注册到 Planner。

### 5.2 skill（技能定义与加载）
- `skill/skill_manager.py`：`SkillManager().load_skills(path)` / `.load_skills`（`skill_manager` 单例在 `tools/mcp_tools/registry.py`，被 tools/planner/main 消费；**不可移入 executors**——否则与包内 skill_tools→tools 构成模块级 import 环）。
- skill 定义目录在 `execution/skill/skills/`（每个 skill 一个子目录，含 `SKILL.md`）。
- SkillSubAgent 执行侧文件（`skill_tools.py`/`script_runner.py`）已于 2026-08-24 迁入 `executors/skill_sub_agent/`（见 §3.2）。
- **SKILL.md 编写规范（2026-08-22）**：正文必须以 SkillSubAgent 第一视角编写（直接描述动作/判定/脚本调用，工具名须为子代理实际拥有的工具），frontmatter `description` 面向 Planner 路由。禁止出现「调用 execute 工具执行」等 Planner 视角话术——`build_skill_system_prompt` 已不做运行时视角翻译。
- **技能子代理 system prompt 组成（2026-08-24）**：SkillSubAgent 使用**独立完整模板** `templates/executor/skill_agent_system_v1.md`（含子代理角色声明、`{skill_name}`/`{skill_content}` 占位符、工作流/坐标系统/输入技巧等通用操作规范，**不含** executor 单步任务语义），由 `build_skill_system_prompt` 加载、经 `build_skill_agent_config` 注入 `agent_config.system_prompt` **替换式**生效（引擎 `system_prompt or MCP_AGENT_SYSTEM_PROMPT` 回退：未注入自定义 prompt 的 Agent 默认用 hypium_mcp_system v1）。不再使用 `extra_system_prompt` 追加机制叠加 executor 基础模板。

### 5.3 memory（记忆管理）
| 文件 | 职责 | 关键导出 |
|---|---|---|
| `compressed_session.py` | 自定义 Session，自动压缩 | `CompressedSession(SessionABC)` |
| `context_compressor.py` | 调 LLM 压缩旧消息 | `compress_context()` |
| `reflector.py` | 定期反思 | `Reflector` |
| `tool_recorder.py` | 录制 MCP 工具调用为 JSON | `ToolRecorder`、`RecordingSession`、`ToolCallRecord` |
| `tool_player.py` | 回放编排 + 委托（577 行） | `ToolPlayer`、`PopupHandlingConfig` |
| `replanner.py` | 失败重规划：构建 prompt/触发规划器/结果评判（440 行） | `build_replan_prompt`、`trigger_replan`、`judge_result` |
| `popup_handler.py` | 弹窗检测/关闭/跳过（189 行） | `is_popup_still_exists`、`handle_unexpected_popup` |
| `tool_executor.py` | 单步执行/多步缓存回放（execute/delegate_skill）/动作上报 | `execute_tool_async`、`report_action` |
| `step_analyzer.py` | 回放步骤 LLM 分析与失败恢复（截图分析/弹窗判定/重试） | `analyze_screenshot_with_llm`、`retry_failed_step` |
| `progress_bar.py` | 视频进度条坐标解析与回放参数刷新（含 delegate_skill 子步骤模式） | `replay_progress_bar_capture`、`refresh_progress_bar_args_for_skill_steps` |
| `xpath_cache.py` | UI 元素 XPath 缓存 | `XPathCache` |

### 5.4 prompts（prompt 管理）
- 全部 prompt 指令集中 `execution/prompts/`，消除原 `prompts_zh.py`/`prompts_zh2.py`/`prompts2.py` 副本。
- 子目录 `executor/`（各 provider）、`verify/`、`planner_instructions.py`。
- 模板版本由 `config.yaml prompts.<key>.version` 控制（`load_prompt_by_key` 按 key 读取，未配置回退 v1）；执行器系统提示词不硬编码版本。`hypium_mcp_system`：v1=多步自主规划（完整 E2E 任务），v2=两步约束版（最多调用一次工具，仅适合单步短任务）。
- `skill_dom_system`：技能子代理（SkillSubAgent）DOM 感知专用提示词，v1 在通用 `dom_system` 机制性约束（短键名/坐标换算/`任务完成：`/`无法决策：` 终态标记）之上注入技能操作流程，经 `MCPExecutionEngine(dom_system_prompt=...)` 注入；未配置回退 v1。

## 6. 依赖允许
- ✅ 公共层：`common.config`、`common.logger`、`common.utils`、`common.types.*`、`common.protocols.*`
- ✅ 驱动层：`driver.hdc_device.HDCDevice`（仅装配/类型，优先用 `DeviceProtocol`）
- ✅ 三方：`agents`、`openai`、`hypium`、`PIL`、`cv2`
- ❌ 报告层 `report.*`（**核心红线**：执行层不依赖报告层，事件上报经公共层 `ReporterAbs` 抽象）
- ❌ 执行层内子模块**不得循环**（planner 可调 executors/verify/memory/tools/skill；反向禁止）
- ⚠️ 已知例外（均为函数内延迟 import，模块级禁止）：`executors/engine/xpath_saver → memory/xpath_cache`（录制 XPath 缓存）；`memory/tool_executor → executors/skill_sub_agent/script_runner`（回放直调 `run_skill_script_impl`，保证录制/回放行为一致，2026-08-24 子包化引入）

## 7. 当前技术债与重构目标
| 问题 | 位置 | 目标 |
|---|---|---|
| ✅ 超长 `tool_player.py`(1692→拆4文件) | `memory/` | 已拆 `tool_player`(577)+`replanner`(440)+`popup_handler`(189)+`tool_executor`(462) |
| ✅ 超长 `mcp_tools.py`(995→拆5文件) | `tools/` | 已拆 `registry`+`loader`+`result_parser`+`summarizer`+`__init__`，各 ≤278 行 |
| ✅ 超长 `hypium_mcp_agent/agent.py`(847→组合引擎) | `executors/` | 引擎逻辑抽取为 `engine/` 包 6 文件（见 §3.3），`agent.py` 组合 `MCPExecutionEngine`（103 行薄壳） |
| ✅ 超长 `video_tools.py`(933→拆5文件) | `verify/` | 已拆 `video_ops`+`recorder`+`mapping`+`merger`+包说明入口，各 ≤270 行 |
| ✅ verify 依赖 report（已解） | `verify/` | `ReporterAbs` 上提 `step_content`/`video_dir` 属性，verify 改依赖公共层抽象 |
| ✅ `mcp_agent` 死代码包（2026-08-22 删除） | `executors/` | 与 MCPExecutionEngine 约 70% 重复且注册名零使用，整包删除（约 1000 行） |
| ✅ planner 兼容 re-export shim（2026-08-22 删除） | `planner/` | `agent_registry.py`/`model_factory.py` 删除，4 处消费者直连 `common.runtime`/`common.model_factory` |
| memory 向上依赖（原 import layered_agent_cli） | `memory/` | 改接口注入，不再反向 |
| 副本 prompts | `prompts/` | 合并去重 |

## 8. 验收标准
- `execution/` 内 grep `from AutoTest.report` 为空。
- 子模块无循环 import（`planner` 可依赖其他执行层子模块，其余不得反向依赖 `planner`）。
- 所有 Agent 继承 `BaseAgent` 并实现全部抽象成员。
- 每个文件 ≤600 行；副本 prompts 合并。
