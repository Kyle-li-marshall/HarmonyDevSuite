# 01 - 分层架构（Architecture Spec）

> 本文件定义项目的分层结构与依赖方向。涉及跨模块改动前必读。违反依赖方向的 import 即拒绝合并。
>
> 本规范同步自 HarmonyAgenticTesting。此处描述的是 HarmonyAINativeSUITE 中 `SubAgents/AutoTestAgent-master/` 的当前结构；`dashboard/` 与 `testcase-manager/` 是前台模块，不属于 AutoTest 四层。

## 1. 分层总览（从高到低）

```
┌─────────────────────────────────────────────────────┐
│  报告层  AutoTest/report/                            │  最高：测试报告生成
├─────────────────────────────────────────────────────┤
│  执行层  AutoTest/execution/                         │  规划/执行/验证 Agent + 工具/skill/memory/prompt 管理
├─────────────────────────────────────────────────────┤
│  驱动层  AutoTest/driver/                            │  设备驱动（HDC 协议实现）
├─────────────────────────────────────────────────────┤
│  公共层  AutoTest/common/                           │  最底地基：公共方法、数据类型、抽象接口、logger/config
└─────────────────────────────────────────────────────┘
```

> **公共层是全局地基**：所有层（含驱动层）都可依赖公共层。业务层之间严格执行单向依赖（只能往下）。

## 2. 依赖方向（红线）

**只能往下依赖，禁止反向。**

| 层 | 可依赖 | 不可依赖（反向） |
|---|---|---|
| 报告层 `report` | 公共层 | ❌ 执行层、❌ 驱动层（报告层不应耦合 Agent/设备实现） |
| 执行层 `execution` | 驱动层、公共层 | ❌ 报告层 |
| 驱动层 `driver` | 公共层 | ❌ 报告层、❌ 执行层 |
| 公共层 `common` | 仅标准库/三方 | ❌ 任何业务层（report/execution/driver） |

### 2.1 关键约束
- **执行层不依赖报告层**：Agent 执行过程中需上报事件，通过**依赖公共层的 `ReporterAbs` 抽象**实现（依赖倒置 DIP），具体 `ReportGenerator` 由装配处（`main.py`）注入。执行层绝不 import `report.*`。
- **驱动层不依赖执行层/报告层**：`HDCDevice` 满足公共层 `DeviceProtocol` 抽象，不反向 import 业务层。
- **公共层零业务依赖**：只放通用方法、数据类型、抽象接口、logger/config/utils，不 import 任何业务层。
- **抽象接口全部归公共层**：`DeviceProtocol`、`ReporterAbs`、`Screenshot`、`ReportEvent` 等抽象与数据类型放 `common/`，各层依赖公共层抽象，实现层（driver/report）提供具体实现并经装配注入。

### 2.2 解耦机制（依赖倒置）
1. **设备抽象**：`common.protocols.device_protocol.DeviceProtocol`（Protocol）+ `Screenshot`（dataclass）。执行层类型注解用 `DeviceProtocol`，`driver.hdc_device.HDCDevice` 隐式满足，`main.py` 装配注入。
2. **报告抽象**：`common.protocols.reporter.ReporterAbs`（ABC）+ `ReportEvent` 等。执行层依赖 `ReporterAbs`，`report.generator.ReportGenerator` 实现，装配注入。
3. **执行层内部协作**：规划/执行/验证 Agent 之间不直接互引，经执行层内的注册表/注入（如 `execution.tools.registry`、装配时传入实例）。

### 2.3 前后台边界

`AutoTest/` 是后端执行能力，`dashboard/` 与 `testcase-manager/` 是前台展示和操作能力。依赖方向只能为：

```text
dashboard / testcase-manager → AutoTest 稳定公开入口
```

AutoTest 的任何代码不得 import 或运行时探测 `dashboard`、`testcase-manager`。前台需要共享的数据模型、路径规则或无 UI 依赖的工具函数时，应下沉到 AutoTest 公共层或独立契约模块，而不是让后端执行层反向感知前台实现。

## 3. 各层职责契约速查

| 层 | 职责 | 核心组件 | 详细 spec |
|---|---|---|---|
| 报告层 `report` | 记录事件→生成 HTML/Excel/JSON/截图/视频报告 | `ReportGenerator`、`summary` | `02-layer-report.md` |
| 执行层 `execution` | 任务规划、视觉执行、结果验证、工具/skill/memory/prompt 管理 | 见下表 | `03-layer-execution.md` |
| 驱动层 `driver` | 屏幕截图、输入、应用启动等设备操作 | `HDCDevice`、`hdc/*` | `04-layer-driver.md` |
| 公共层 `common` | 公共方法、数据类型、抽象接口、logger/config/utils | `DeviceProtocol`、`ReporterAbs`、`AppConfig` | `05-layer-common.md` |

### 3.1 执行层内部模块

| 子模块 | 职责 | 来源 |
|---|---|---|
| `execution/planner/` | 规划 Agent：任务拆解、决策编排 | 原 `layered_agent_cli/` |
| `execution/executors/` | 执行 Agent：视觉识别→设备动作（含 `engine/` 通用执行引擎） | 原 `execute_agents/` |
| `execution/perception/` | DOM/视觉感知编排与回退判定 | 2026-08 引入 |
| `execution/verify/` | 验证 Agent：选工具→断言→返回 bool | 原 `verify_agent/` |
| `execution/tools/` | MCP 工具注册、产出格式统一、目录加载 | 原 `layered_agent_cli/mcp_tools.py` 主体 |
| `execution/skill/` | 技能定义与加载（skill_manager + skills/） | 原 `layered_agent_cli/skill_manager.py` |
| `execution/memory/` | 上下文压缩、反思、录制/回放、XPath 缓存 | 原 `memory/` |
| `execution/prompts/` | 全部 prompt 指令集中管理 | 原散落各 provider 的 `prompts*.py` |

## 4. 目标目录结构

```
SubAgents/AutoTestAgent-master/
├── AGENTS.md
├── pyproject.toml                   # 参考 metadata + Ruff/pytest 配置；依赖事实源在套件根
├── main.py                          # CLI 主入口：装配四层
├── batch.py                         # 批量执行辅助入口；业务逻辑应下沉 AutoTest/cli.py
├── docs/specs/                      # 规范文档
├── AutoTest/
│   ├── cli.py                       # 批量执行等业务入口
│   ├── report/                      # 报告层（最高）
│   │   ├── __init__.py
│   │   ├── generator.py             # ReportGenerator(ReporterAbs)
│   │   ├── html_renderer.py         # (拆分自 generator)
│   │   ├── excel_renderer.py
│   │   ├── media.py                 # 截图/视频素材
│   │   └── summary.py
│   ├── execution/                   # 执行层
│   │   ├── __init__.py
│   │   ├── planner/                 # 规划 Agent
│   │   │   ├── decision.py
│   │   │   ├── planner_agent.py
│   │   │   ├── planner_model.py     # 多模型感知包装
│   │   │   └── decision_hooks.py
│   │   ├── executors/               # 执行 Agent
│   │   │   ├── base_agent.py        # BaseAgent(ABC)
│   │   │   ├── agents_factory.py    # AgentFactory + @register
│   │   │   ├── message_builder.py
│   │   │   ├── engine/              # 通用执行引擎（engine/tool_builder/tool_executors/xpath_saver/action_builder）
│   │   │   ├── general/ glm/ hypium_mcp_agent/   # provider 子包（agent.py 组合 engine）
│   │   │   └── skill_sub_agent/     # SkillSubAgent 子包（agent.py 组合 engine + skill_tools/script_runner）
│   │   ├── perception/              # DOM/视觉感知编排（含黑屏预检）
│   │   │   ├── orchestrator.py      # PerceptionOrchestrator（三模式分派，visual-first 黑屏预检→DOM）
│   │   │   ├── dom_executor.py      # DOM-first 感知执行
│   │   │   ├── dom_observation.py
│   │   │   ├── screen_analyzer.py   # 黑屏预检（base64 → is_full_black_screen）
│   │   │   ├── blackscreen/         # 全屏黑屏规则检测器（移植 blankdetector C++）
│   │   │   └── perception_router.py # 回退判定
│   │   ├── verify/                # 验证 Agent
│   │   │   ├── agent.py             # VerifyAgent（含黑屏步骤验证降级守卫）
│   │   │   ├── assert_common.py     # 断言共享底层（client/模型调用/结果解析）
│   │   │   ├── image_asserts.py     # 图片与 DOM 断言（one/multi/cross/refer/dom_assert）
│   │   │   ├── video_asserts.py     # 视频断言
│   │   │   └── video_tools/         # 视频工具子包（video_ops/recorder/mapping/merger）
│   │   ├── tools/                   # 工具管理
│   │   │   └── mcp_tools/           # MCP 工具子包（registry/loader/result_parser/summarizer/tool_output/custom/）
│   │   ├── skill/                   # 技能定义与加载
│   │   │   ├── skill_manager.py     # SkillManager
│   │   │   └── skills/              # skill 定义目录（SKILL.md + scripts/references/assets）
│   │   ├── memory/                  # memory 管理
│   │   │   ├── compressed_session.py
│   │   │   ├── context_compressor.py
│   │   │   ├── reflector.py
│   │   │   ├── tool_recorder.py
│   │   │   ├── tool_player.py       # 回放编排
│   │   │   ├── replanner.py / popup_handler.py / tool_executor.py / step_analyzer.py / progress_bar.py
│   │   │   └── xpath_cache.py
│   │   └── prompts/                 # prompt 管理
│   │       ├── planner_instructions.py
│   │       ├── executor/
│   │       └── verify/
│   ├── driver/                      # 驱动层
│   │   ├── __init__.py
│   │   ├── hdc/                     # HDC 协议实现
│   │   │   ├── device.py
│   │   │   ├── input.py
│   │   │   ├── screenshot.py
│   │   │   └── apps.py
│   │   └── hdc_device.py            # HDCDevice (满足 DeviceProtocol)
│   └── common/                      # 公共层（最底地基）
│       ├── __init__.py
│       ├── config.py                # config_manager + AppConfig
│       ├── logger.py                 # logger / configure_logger
│       ├── utils.py                  # 通用纯函数
│       ├── types/                   # 数据类型
│       │   ├── reporter_types.py     # ReportEvent/EventType/Step/TimeCalculate
│       │   ├── config_types.py       # ModelConfig/AgentConfig/...
│       │   ├── actions.py            # ActionType
│       │   └── screenshot.py          # Screenshot dataclass
│       └── protocols/                # 抽象接口
│           ├── device_protocol.py    # DeviceProtocol (Protocol)
│           └── reporter_abs.py       # ReporterAbs (ABC)
│   └── config/                      # 运行配置文件（config.yaml）
├── dashboard/                       # 前台展示（不属于四层；不得被 AutoTest 依赖）
├── testcase-manager/                # 前台操作与用例管理（不属于四层；不得被 AutoTest 依赖）
├── tests/                           # 遗留测试，尚未完成与新架构同步
├── mcp_tools/                       # 遗留副本；权威位置为 execution/tools/mcp_tools/
└── .opencode/                       # 本地工具配置
```

> **模块边界**：四层架构只描述 `AutoTest/` 内部。`dashboard/`、`testcase-manager/` 是前台模块，只能依赖 AutoTest 的稳定公开入口或共享契约，不允许反向依赖。`tests/` 与 `mcp_tools/` 是历史遗留目录，清理前不得作为新架构依赖来源。

## 5. 数据流（一次完整执行）

```
main.py --task "..."
  └─ config_manager.get_effective_config()         → AppConfig          [common]
  └─ ReportGenerator(task, ...)                    → ReporterAbs        [report]
  └─ HDCDevice(...)                                → DeviceProtocol     [driver]
  └─ decision(task, config, report, device)                              [execution/planner]
       ├─ create_planner_agent(config, device, report)                   [execution/planner]
       ├─ ToolRecorder(task)                                              [execution/memory]
       ├─ CompressedSession()                                             [execution/memory]
       └─ Runner.run(planner, hooks=DecisionHooks(...))                  [execution/planner]
            ├─ planner 调用 execute("点击A")                               [execution/executors]
            │    └─ BaseAgent.run → device.tap / get_screenshot           [driver]
            ├─ planner 调用 verify("预期...")                             [execution/verify]
            │    └─ VerifyAgent.verify → 图片断言                          [execution/verify]
            └─ report 记录全程事件(经 ReporterAbs 抽象)                    [report]
```

## 6. 装配边界（main.py 职责）
- `main.py` 是跨层装配主入口：实例化 `HDCDevice`（driver）+ `ReportGenerator`（report）注入到 `execution/planner`。
- `main.py` 只做参数解析 + 装配 + 调用，**不含业务逻辑**，目标 ≤300 行。
- `batch.py` 是批量执行辅助入口，只负责参数处理和调用 `AutoTest/cli.py`；新增批量业务逻辑不得在入口文件堆叠。

## 7. 旧→新路径映射（迁移用）

| 旧路径 | 新路径 | 层 |
|---|---|---|
| `AutoTest/layered_agent_cli/` | `AutoTest/execution/planner/` | execution |
| `AutoTest/layered_agent_cli/mcp_tools.py` | `AutoTest/execution/tools/` | execution |
| `AutoTest/layered_agent_cli/skill_manager.py` | `AutoTest/execution/skill/` | execution |
| `AutoTest/execute_agents/` | `AutoTest/execution/executors/` | execution |
| `AutoTest/verify_agent/` | `AutoTest/execution/verify/` | execution |
| `AutoTest/memory/` | `AutoTest/execution/memory/` | execution |
| `AutoTest/reporter/` | `AutoTest/report/` | report |
| `AutoTest/devices/` | `AutoTest/driver/` | driver |
| `AutoTest/config.py` | `AutoTest/common/config.py` | common |
| `AutoTest/logger.py` | `AutoTest/common/logger.py` | common |
| `AutoTest/utils/` | `AutoTest/common/utils.py` | common |
| `AutoTest/actions/` | `AutoTest/common/types/actions.py` | common |
| `devices/device_protocol.py` + `reporter/reporter_types.py` | `AutoTest/common/types/` + `common/protocols/` | common |

详细迁移步骤与验收见 `REFACTOR-PLAN.md`。
