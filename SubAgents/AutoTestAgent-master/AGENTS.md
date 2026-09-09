# AGENTS.md — AutoTestAgent-master 工作规范

> 本文件适用于 `SubAgents/AutoTestAgent-master/` 及其子目录。与仓库根 `AGENTS.md` 冲突时，以本文件为准；外部来源代码仍需同时遵守根文档中的许可证与归属要求。

## 0. 快速索引

| 文档 | 内容 | 必读场景 |
|---|---|---|
| `docs/specs/00-code-style.md` | 代码规范：高内聚低耦合、函数抽取复用、行数红线、import 顺序、类型注解、命名 | 写/改任何 `.py` |
| `docs/specs/01-architecture.md` | AutoTest 四层架构（report/execution/driver/common）、依赖方向、禁止规则 | 涉及多模块改动 |
| `docs/specs/02-layer-report.md` | 报告层契约 | 改 `AutoTest/report/` |
| `docs/specs/03-layer-execution.md` | 执行层契约（planner/executors/verify/tools/skill/memory/prompts） | 改 `AutoTest/execution/` |
| `docs/specs/04-layer-driver.md` | 驱动层契约 | 改 `AutoTest/driver/` |
| `docs/specs/05-layer-common.md` | 公共层契约 | 改 `AutoTest/common/` |
| `docs/specs/06-dom-first-perception.md` | DOM-first 感知设计 | 改感知、回退与执行路径 |
| `docs/specs/REFACTOR-PLAN.md` | 上游重构历史任务与验收标准 | 追溯历史决策 |

## 1. 项目定位

**AutoTestAgent-master** 是 HarmonyAINativeSUITE 中的自动化测试子代理，核心 `AutoTest/` 提供基于 AI 的分层执行能力（Planner 规划 → Executor 执行 → Verify 判定），输入自然语言测试描述，E2E 执行 HarmonyOS 冒烟/回归测试。

### 1.1 模块边界（硬约束）

| 模块 | 架构角色 | 依赖规则 |
|---|---|---|
| `AutoTest/` | 后端执行能力 | 只保持 report → execution → driver → common 的四层依赖；禁止 import `dashboard`、`testcase-manager` |
| `dashboard/` | 前台展示 | 可以调用 AutoTest 暴露的稳定入口或共享数据契约；不得被 AutoTest 依赖 |
| `testcase-manager/` | 前台操作与用例管理 | 可以调用 AutoTest 暴露的稳定入口或共享数据契约；不得被 AutoTest 依赖 |

依赖方向固定为 **前台 → 后端**。任何 `AutoTest/**.py` 中出现 `dashboard`、`testcase_manager`、`testcase-manager` 或对应 import，均视为架构违规。若前台需要新增共享模型、路径或工具函数，应下沉到 AutoTest 的公共层或独立契约位置，而不是让执行层感知前台实现。

## 2. 技术基线

- **Python**：以套件根 `pyproject.toml` 为准，当前要求 `>=3.13,<3.15`。
- **类型注解**：继续使用 3.10 兼容语法（`list[X]`、`X | None`）；禁止 PEP 695 泛型语法，保持与 AutoTest 代码基线一致。
- **依赖管理**：唯一事实源是套件根 `pyproject.toml` 和 `uv.lock`。AutoTest 依赖放入根 `[dependency-groups].autotest`；不要把本目录 `pyproject.toml` 当作安装入口。
- **格式化/检查**：Ruff 配置位于本目录 `pyproject.toml [tool.ruff]`，命令必须从 HarmonyAINativeSUITE 根目录执行。

## 3. 绝对红线

1. **高内聚低耦合**：模块/类/函数单一职责；可独立复用的单点逻辑必须抽离为单独函数，不得内联（≥2 处重复即抽取）。
2. **单文件不超过 600 行**（不含空行与注释可放宽至 650，但目标 600）；单函数建议 ≤40 行。超长必须按职责拆分。
3. **import 顺序**：标准库 → 三方库 → 本地库（`AutoTest`），三组之间一个空行，组内字母序。
4. **导入风格**：统一绝对导入 `from AutoTest.xxx import yyy`；禁止 `sys.path.append` hack。包内确实需要相对导入时仅限 `__init__.py` 内使用。
5. **四层依赖方向**：`report` → `execution` → `driver` → `common`。只能往下依赖；执行层不依赖报告层，驱动层不依赖执行层/报告层，公共层零业务依赖。
6. **前后台依赖方向**：AutoTest 是后端执行能力，禁止依赖 `dashboard/` 和 `testcase-manager/`；两个前台模块可以依赖 AutoTest 的稳定公开入口。
7. **不得提交密钥**：`api_key`、`base_url` 等敏感值不得硬编码。本目录受跟踪的 `AutoTest/config/config.yaml` 中密钥字段必须保持为空，真实秘密放入环境或本地未跟踪配置。
8. **不得删除既有测试契约**：`DeviceProtocol`、`ReporterAbs`、`BaseAgent` 的公开方法签名变更需同步更新所有实现与 spec。
9. **测试同步**：上游测试套件尚未同步到本目录，现有 `tests/` 主要覆盖旧模块遗留行为，不能把它当作新架构回归通过的证据。新增可测逻辑必须配套测试，签名/行为变更需同步更新或迁移测试。

## 4. Agent 工作流程

1. **读 spec**：根据改动范围阅读 `docs/specs/` 对应模块契约。
2. **探查现状**：定位目标代码，确认四层依赖方向和前后台依赖方向均不违规。
3. **遵循既有风格**：模仿同目录邻近文件的命名、docstring 和 dataclass 用法。
4. **实现**：保持单文件 ≤600 行，import 合规。
5. **自检**：在套件根执行 `uv run ruff check SubAgents/AutoTestAgent-master` 和 `uv run ruff format --check SubAgents/AutoTestAgent-master`。
6. **验证**：至少运行与改动直接相关的测试。现有遗留测试或上游未同步测试失败时，需区分是本次改动引入还是历史欠账，不能用无关失败冒充通过。
7. **汇报**：说明改动文件、路径适配、架构边界影响、自检与测试结果。

## 5. 目录结构

```text
SubAgents/AutoTestAgent-master/
├── AGENTS.md                      # 本文件
├── pyproject.toml                 # 参考 metadata + Ruff/pytest 配置；依赖事实源在套件根
├── main.py                        # AutoTest CLI 主入口
├── batch.py                       # 批量执行辅助入口；业务逻辑应下沉 AutoTest/cli.py
├── docs/
│   ├── specs/                     # 架构与分层契约
│   └── superpowers/plans/         # 上游实施计划存档
├── AutoTest/
│   ├── report/                    # 报告层（最高）
│   ├── execution/                 # 执行层：planner/executors/verify/tools/skill/memory/prompts
│   ├── driver/                    # 驱动层：HDCDevice + hdc/
│   ├── common/                    # 公共层：config/logger/utils/types/protocols
│   ├── config/                    # 运行配置文件
│   └── cli.py                     # 批量执行等业务入口
├── dashboard/                     # 前台展示模块（不属于 AutoTest 四层）
├── testcase-manager/              # 前台操作与用例管理模块（不属于 AutoTest 四层）
├── tests/                         # 遗留测试；尚未完成与新架构同步
├── mcp_tools/                     # 遗留副本；权威位置为 AutoTest/execution/tools/mcp_tools/
└── .opencode/                     # 本地工具配置
```

## 6. 关键契约速查

- **设备接口**：`AutoTest.common.protocols.device_protocol.DeviceProtocol` 与 `Screenshot`；`AutoTest.driver.hdc_device.HDCDevice` 实现。
- **报告接口**：`AutoTest.common.protocols.reporter_abs.ReporterAbs`；`AutoTest.report.generator.ReportGenerator` 实现。
- **Agent 基类**：`AutoTest.execution.executors.base_agent.BaseAgent`。
- **Agent 工厂**：`AutoTest.execution.executors.agents_factory.AgentFactory`。
- **配置**：`AppConfig` + `config_manager`（`AutoTest.common.config`），配置文件位于 `AutoTest/config/config.yaml`。
- **日志**：`from AutoTest.common.logger import logger`。

## 7. 当前已知技术债

1. **测试套件未同步**：上游 `test/` 对应的新架构测试未复制到本目录；现有 `tests/` 是旧模块遗留测试，后续需按契约迁移并接入套件根测试命令。
2. **前台模块存在坏 import**：`dashboard/` 与 `testcase-manager/` 仍引用已删除的 `AutoTest.single_agent`、`AutoTest.apirec`、`AutoTest.utils` 等旧模块，需按“前台 → 稳定后端入口”的方向修复。
3. **顶层 `mcp_tools/` 是遗留副本**：权威位置为 `AutoTest/execution/tools/mcp_tools/custom/media_generator.py`，清理前不得在新代码中引用顶层副本。
4. **配置安全**：本目录 `AutoTest/config/config.yaml` 受 Git 跟踪，密钥字段必须保持为空；如需真实本地密钥，使用环境变量或本地未跟踪配置。
5. **历史文档**：`docs/specs/` 与 `docs/superpowers/plans/` 同步自 HarmonyAgenticTesting。其中迁移历史、旧目录描述和上游验收记录用于追溯，具体路径以本文件和当前代码为准。
6. **`batch.py` 为遗留入口**：当前含 25 个历史 lint 问题，已暂列 Ruff 排除；后续应把批量业务逻辑迁入 `AutoTest/cli.py` 后移除排除并恢复检查。
