# REFACTOR-PLAN — 重构任务清单与验收标准

> 本文件是分阶段重构的执行清单。每阶段含任务、产出、验收标准。**逐阶段提交，每阶段通过验收后再进入下一阶段。**
> 本文件同步自 HarmonyAgenticTesting，用于追溯上游重构决策。当前子代理目录未包含 `testcase_preprocessor/`、`resources/`、`html_to_excel.py` 等上游路径；测试套件也尚未同步，验收命令不能直接照搬。
> 约定：所有阶段完成后须满足 `AGENTS.md §3 红线` 与各模块 spec。

## 阶段总览

| 阶段 | 主题 | 风险 | 是否改业务逻辑 |
|---|---|---|---|
| P0 | 立规与工具链 | 低 | 否（仅配置+文档） |
| P1 | 目录迁移到四层架构 | 高 | 否（git mv + 改 import，不改语义） |
| P2 | 非侵入式规范统一 | 低 | 否（import/类型/格式） |
| P3 | 副本与空目录清理 | 低 | 否（删冗余） |
| P4 | 超长文件拆分 | 中 | 是（拆分不改语义） |
| P5 | 循环依赖打破 | 高 | 是（接口反转） |
| P6 | 入口归并与收尾 | 中 | 是 |

> **P1 必须先于 P2**：目录结构定调后，import 重写才有意义。

---

## P0 — 立规与工具链（已完成骨架）

### 任务
- [x] `pyproject.toml` 配置 `[tool.ruff]`（target py310, line 120, isort, select 规则集）。
- [x] 生成 `AGENTS.md` 全局规范。
- [x] 生成 `docs/specs/00~05` + 本文件。
- [x] 重写架构为四层 `report`/`execution`/`driver`/`common`（公共层最底地基）。

### 验收
- `ruff check .` 可运行（0 error 为目标，P2 逐步清零）。
- `docs/specs/` 文档齐全且与代码现状对齐。

---

## P1 — 目录迁移到四层架构（核心阶段）

> 目标结构见 `01-architecture.md §4`。原则：**只移动+改 import，不改业务逻辑**。
> 用 `git mv` 保留历史。每子任务结束跑冒烟。

### 任务清单

- [x] **T1.1 建公共层骨架** `AutoTest/common/`
  - 创建 `common/{__init__.py, config.py, logger.py, utils.py}`、`common/types/`、`common/protocols/`。
  - `git mv AutoTest/config.py common/config.py`、`git mv AutoTest/logger.py common/logger.py`、`git mv AutoTest/utils/utils.py common/utils.py`。
  - `git mv AutoTest/actions/types.py common/types/actions.py`。
  - 抽 `common/types/report_types.py`（原 `reporter/reporter_types.py`）、`common/types/screenshot.py`（原 `devices/device_protocol.py` 的 `Screenshot`）。
  - 抽 `common/protocols/device_protocol.py`（原 `DeviceProtocol`）、`common/protocols/reporter.py`（原 `reporter/reporter_abs.py`）。
- [x] **T1.2 建驱动层** `AutoTest/driver/`
  - `git mv AutoTest/devices/hdc_device.py driver/hdc_device.py`、`git mv AutoTest/devices/hdc/* driver/hdc/`。
  - `DeviceProtocol`/`Screenshot` 已上移公共层，驱动层仅留实现。
- [x] **T1.3 建报告层** `AutoTest/report/`
  - `git mv AutoTest/reporter/* report/`（`reporter_abs.py`/`reporter_types.py` 已上移公共层，其余 `generator.py`/`summary.py` 入 report）。
- [x] **T1.4 建执行层骨架** `AutoTest/execution/`
  - `git mv AutoTest/layered_agent_cli/ execution/planner/`（`mcp_tools.py`/`skill_manager.py` 除外）。
  - `git mv AutoTest/layered_agent_cli/mcp_tools.py execution/tools/`（后续 P4 拆分）。
  - `git mv AutoTest/layered_agent_cli/skill_manager.py execution/skills/manager.py`。
  - `git mv AutoTest/execute_agents/ execution/executors/`。
  - `git mv AutoTest/verify_agent/ execution/verify/`。
  - `git mv AutoTest/memory/ execution/memory/`。
  - 新建 `execution/prompts/`，移动各 provider 的 `prompts*.py`（P3 合并去重）。
- [x] **T1.5 批量重写 import**
  - 全局替换旧路径→新绝对路径（见 `01-architecture.md §7` 映射表）。
  - 相对导入 `..logger` → `AutoTest.common.logger` 等。
  - 删除 `main.py` 的 `sys.path.append` hack。
- [x] **T1.6 清理空目录**：删除空的旧目录 `AutoTest/devices/`、`reporter/`、`layered_agent_cli/`、`execute_agents/`、`verify_agent/`、`memory/`、`utils/`、`actions/`、`config/`（空目录）、`common/`(旧空)、`core/`、`data_types/`、`tools/`。

### 验收
- `python -c "import AutoTest"` 无报错；`python main.py --task "打开设置"` 冒烟通过。
- `ruff check .` 仅余 P2 可处理项（import 排序/类型注解），无 ModuleNotFoundError。
- `Get-ChildItem AutoTest -Directory` 仅余 `report/execution/driver/common`（+ `__pycache__`）。
- 无旧目录 `layered_agent_cli`/`execute_agents`/`verify_agent`/`reporter`/`devices` 残留。

---

## P2 — 非侵入式规范统一

### 任务
- [x] 统一 import：标准库→三方→本地三段式，组内字母序（`ruff check --fix` 自动修大部分）。
- [x] 类型注解现代化：`Optional[X]`→`X | None`、`Dict`→`dict`、`List`→`list`、`Tuple`→`tuple`（`ruff --fix` 自动）。
- [x] 删除代码内冗余注释与死代码（注释掉的代码块）。
- [x] 统一 docstring（公开类/函数补 Google 风格中文 docstring）。

### 验收
- `ruff check .` 0 error；`ruff format --check .` 无 diff。
- `grep -r "sys.path.append" AutoTest main.py` 为空。
- `grep -rE "Optional\[|Union\[|Dict\[|List\[|Tuple\[" AutoTest` 为空。

---

## P3 — 副本与空目录清理（已完成调研）

### 任务
- [x] prompts 副本调研：`prompts_zh`/`prompts_zh2`（general v1/v2）为有意的版本拆分，保留；`prompts`/`prompts2`（mcp_agent v1/v2）已随 mcp_agent 包删除（2026-08-22，与 MCPExecutionEngine 约 70% 重复且全仓库零使用）。
- [x] 配置安全（上游状态）：`config.yaml` 曾加 .gitignore 并从 git 跟踪移除；当前子代理默认配置为 `AutoTest/config/config.yaml`，该文件受 Git 跟踪且密钥字段必须保持为空。
- [x] `html_to_excel.py` 评估：依赖未声明的 `bs4`/`openpyxl`，暂保留根目录作独立报告工具（P6 评估下沉并声明依赖）。
- [x] `context_compressor.py` docstring 旧路径已修正。

### 验收
- prompts v1/v2 有意保留（非冗余副本）。
- `.gitignore` 已加 config + 运行时产物（`/memory/`、`/reports/`、`/sreview-output/`）规则。
- config 可加载（`execute_provider`/`decision_models` 等字段正常）。

---

## P4 — 超长文件拆分（按 spec 契约）

> 原则：**只拆不改语义**，拆分后行为等价，逐文件回归验证。

| 任务 | 源文件(行) | 拆分目标 | 验收 |
|---|---|---|---|
| T4.1 | `execution/memory/tool_player.py`(1472) | `player/core.py` + `player/popup_handler.py` + `player/replanner.py` + `player/models.py` | 各 ≤600；回放任务结果与拆分前一致 |
| T4.2 | `report/generator.py`(918) | `generator.py` + `html_renderer.py` + `excel_renderer.py` + `media.py` | 各 ≤600；`save_all()` 产物文件不变 |
| T4.3 | `execution/tools/mcp_tools.py`(826) | `registry.py` + `result_parser.py` + `loader.py` + `summarizer.py` + `skill/script_runner.py` | 各 ≤600；`TOOL_REGISTRY` 行为不变 |
| T4.4 | `execution/verify/video_tools.py`(811) | `recorder.py` + `frame_extractor.py` + `merger.py` | 各 ≤600；视频断言产物不变 |
| T4.5 | `execution/executors/hypium_mcp_agent/agent.py`(797) | `agent.py` + `tool_runner.py` + `parser.py`(补) | 各 ≤600 |
| T4.6 | ✅ `execution/verify/verify_tools.py`(634，含新增 dom_assert) | 已拆 `assert_common.py`(188) + `image_asserts.py`(282) + `video_asserts.py`(173)（2026-08-26） | 各 ≤600 |

### 验收（每任务独立）
- 拆分前后对同一 `--playback` 任务，回放报告 diff 为空。
- `ruff check .` 0 error。
- 更新对应层 spec 中的文件清单表。

---

## P5 — 循环依赖打破（接口反转，高风险）

### 任务
- [x] **T5.1 `execution/verify` 解除对 planner 的反向依赖**：
  - `verify/agent.py` 不再 import `execution/planner/agent_registry` 与 `execution/planner/tools`；改为构造注入 verify 实例引用或回调。
  - `collect_function_tool` 下沉到 `execution/tools/registry.py` 或公共层中性模块。
  - `verify/agent.py` 不再 import `report.generator.ReportGenerator`，改用 `common.protocols.reporter.ReporterAbs`。
- [x] **T5.2 `execution/memory/tool_player.py` 解除对 planner 的反向依赖**：
  - 删除 `from ..planner.mcp_tools import TOOL_REGISTRY` 等；回放所需工具经构造注入或经公共层中性注册表。
  - `decision_hooks`/`decision` 依赖下沉为协议接口，planner 注入实现。
- [x] 注册表下沉为公共层中性单例（或改名 `RuntimeContext`），planner 持有、verify/memory 经注入读取而非 import。

### 验收
- `grep -rn "from AutoTest.execution.planner" AutoTest/execution/verify AutoTest/execution/memory AutoTest/execution/executors` 为空。
- `grep -rn "from AutoTest.report" AutoTest/execution AutoTest/driver` 为空。
- `python main.py --task "打开设置"` 与 `--playback` 均跑通。

---

## P6 — 入口归并与收尾

### 任务
- [x] 根目录 `main.py` 精简为参数解析 + 装配，≤300 行；`AutoTest/main.py`、`playback_cli.py` 归并为 `main.py` 子命令（`run`/`playback`）。
- [x] `html_to_excel.py` 归入 `report/` 或加 spec 说明保留理由。
- [x] 更新 `README.md` 目录结构与命令示例（与重构后一致）。
- [x] 全量自检：`ruff check .`、`ruff format --check .`、超长文件扫描、循环依赖 grep。

### 最终验收（Definition of Done）
1. `ruff check .` 0 error，`ruff format --check .` 无 diff。
2. `AutoTest/` 内无 >600 行文件。
3. 下层不 import 上层（P5 grep 全部为空）。
4. 四层目录 `report/execution/driver/common` 落定，无旧目录残留。
5. 无副本文件、无空目录残留。
6. `python main.py --task "..."` 与 `--playback --task "..."` 冒烟通过。
7. 各层 spec 与代码现状一致。

---

## P7 — 执行引擎抽取与感知编排深化（2026-08-22 完成）

> 在 P0–P6 四层架构落定后的第二轮深化：职责剥离、死代码清理、契约统一。全部为「搬家不重写」或零行为变更，共 7 个提交（`4d65ac0`…`fdf708d`）。

### 任务
- [x] **T7.1 引擎抽取**：`hypium_mcp_agent/agent.py`(847→103 组合薄壳) 主体逻辑抽取为 `executors/engine/` 包（engine/tool_builder/tool_executors/xpath_saver，6 文件各 ≤419 行），SkillSubAgent 复用。
- [x] **T7.2 工具产出统一**：新增 `mcp_tools/tool_output.py`（`build_tool_output`/`parse_tool_output`/`merge_tool_envelope`）；Executor 侧装饰器 `register_custom_tool`（与 Planner 侧 `collect_function_tool` 职责分离）；Planner 侧设备操作工具（start_app/stop_app/wait 等 11 个）统一格式，`execute/verify/delegate_skill/summary` 保持自有契约。
- [x] **T7.3 感知编排抽取**：`engine._execute_step` 约 100 行三模式分支抽取为 `perception/PerceptionOrchestrator`（两段式：`pre_step_dom`/`dispatch`），engine 491 行。
- [x] **T7.4 死代码清理**：删除 `executors/mcp_agent` 包（约 1000 行，与引擎 70% 重复且零使用）；删除 `planner/agent_registry.py`/`model_factory.py` 兼容 shim；`video_tools/__init__.py` 去 re-export。
- [x] **T7.5 职责剥离**：action 构建下沉 `action_builder.py`、录制快照解耦 `RecordingContext`、重复检测抽 `repeat_guard.py`（engine 598→491 行）。
- [x] **T7.6 测试补齐**：新增 engine/orchestrator/action_builder/repeat_guard/planner 工具产出等单测，`MCPExecutionEngine` 获得本体直接单测（22 用例）。

### 验收
- `pytest -q` 596 用例全绿；`ruff check .` 0 error；`ruff format --check .` 无 diff。
- 全仓无 >600 行 `.py` 文件（最大 `tool_player.py` 577 行）。
- 依赖方向零违规（perception 仅依赖 common + 同包；execution 不 import report）。
- 回放兼容性：`_pending_tool_calls` 落地时机与 click_caches 录制路径不变，execute/delegate_skill 回放 e2e 全绿。

---

## 执行原则
- **小步快跑**：每完成一个 Task 即 `ruff check .` + 冒烟，再进入下一个。
- **不改语义**：P3 拆分严禁改逻辑；如发现 bug 单独建 Task 修，不夹带。
- **契约优先**：动公开方法前先读对应 spec，签名变更同步更新 spec。
- **可回滚**：每个 Task 独立提交，commit message 按 `refactor(<scope>): <subject>`。
