---
name: source-locator
title: 源码定位与调用链分析（黑盒功能点 → 源码锚点）
description: 通过 tree-sitter AST 分析 Android 源码仓，将黑盒清单中的功能点（feature_checklist.json 的叶子路径）定位到具体源码文件/方法/调用链。产出 code_anchor_index.json + calibration_ledger.json，供 android-feature-generation 合并为最终 stage1 产物。本 skill 由 android-feature-generation（stage1 编排中枢）在黑盒遍历【结束后】调用：编排层先跑静态索引（index），再分批并发派发 ≤5 个 source-locator-executor subagent 做 anchor 推理（分片输出 + anchor-merge 串行合并），最后派 1 个 subagent 做 sweep 校准。不再有异步探针 / 与遍历并行协调 / watch 三文件协议；missing_features / precondition_features 相关覆盖闭环已整体下线（源码定位只产 anchor + calibration，不驱动遍历重跑）。
---

## 脚本调用约定（单入口 · python 调用）

本 skill 的**唯一脚本入口**是 `scripts/source_locator.py`，同目录其余 .py 均为它 import 的模块、不单独执行。
所有调用统一用 `python` 直接调入口脚本：

```bash
python "<skill_directory>/scripts/source_locator.py" <子命令> <args>
```

> 全部子命令见 `python "<skill_directory>/scripts/source_locator.py" --help`。

## 职责边界

**本 skill 是 sub-agent 协议**，由 `android-feature-generation`（功能清单编排中枢）在 app-traversal 黑盒遍历**结束后**派发 `source-locator-executor` sub-agent 时预加载到 sub-agent 上下文。

> ⭐ **重构后调用模型（重要）**：
> 1. **静态索引**（`index` / `ledger-init`）由 `android-feature-generation` 编排层在主上下文执行，**不**由 sub-agent 跑。
> 2. **anchor 推理**：编排层用 `next-batch` 拉取功能点 → 按 L1 切成 ≤5 个分片 → 并发派发 `source-locator-executor`（执行范围=`阶段2_指定分片`），每个只写自己的分片 `code_anchor_index.r<k>.json`；全部返回后编排层用 `android_feature_generation.py anchor-merge` 串行合并进主索引；`progress.json` 由编排层独占更新。sub-agent **不调** `next-batch`/`progress`、**不写**主索引。
> 3. **sweep 校准**：编排层派 1 个 `source-locator-executor`（执行范围=`阶段3_仅校准`）→ `calibration_ledger.json`。
> 4. **已下线**：异步探针 / watch 三文件协议（`.locator_stop`/`.locator_done`/`.locator.pid`）/ 与遍历并行协调；`missing_features.json` / `precondition_features.json` / `unreached_screens.json` 相关的"补漏"与"前置条件"闭环（消费它们的重跑逻辑已移除）。`audit_child_counts.py` / `precondition_detector.py` / `unreached_activity_audit.py` 脚本作为启发式预筛保留，但已无下游消费者。
>
> 下文"三阶段 LLM 推理协议"作为方法论与脚本字段契约参考保留；实际派发边界以上述模型与 `source-locator-executor.md` 为准。

**核心原则**：
- **FATAL-7 物理隔离**：源码定位结果**只写** `<output_dir>/source_locator/` 目录，**绝不污染** `<output_dir>/feature_checklist.json`
- **校准只记录不修改**：原始 anchor 一旦写入 `code_anchor_index.json` 即不修改；校准结果独立写入 `calibration_ledger.json`
- **黑盒清单为只读输入**：源码定位不修改黑盒清单的任何字段
- **黑盒清单为 ground truth**：当源码定位与黑盒观察冲突时，以黑盒为准，校准记录写入 ledger

## 输入 / 输出

**输入**：
- `source_root`：Android 源码根目录绝对路径（必填）
- `feature_checklist_path`：黑盒清单路径（必填，输出目录下的 `feature_checklist.json`）
- `output_dir`：本次遍历的输出目录（必填，用于写入 source_locator 子目录）
- `skills_root`：本仓库 `.claude/skills` 绝对路径（必填，用于调用脚本）

**输出**：
- `<output_dir>/source_locator/call_graph.json`：方法调用图 + 类继承图
- `<output_dir>/source_locator/layout_manifest.json`：layout XML → Activity/Fragment 映射 + 文本索引
- `<output_dir>/source_locator/adapter_registry.json`：RecyclerView.Adapter / PagerAdapter 与 item layout 的映射（动态内容载体）
- `<output_dir>/source_locator/code_anchor_index.json`：UI 功能点 → 源码锚点（核心产物）
- `<output_dir>/source_locator/calibration_ledger.json`：校准记录（不修改 anchor 原则）
- `<output_dir>/source_locator/progress.json`：定位进度
- `<output_dir>/source_locator/.locator.pid`：进程互斥锁
- `<output_dir>/source_locator/.locator_stop` / `.locator_done`：信号文件

## 三阶段 LLM 推理协议（废弃脚本启发式）

> ⚠️ **架构演进（基于实战数据）**：
> 1. **脚本启发式匹配（旧 watch + anchor_suggester auto-write）对中文 App 实测 0% 成功率**（leaf_path 中文 ↔ widget id 英文的语义鸿沟无法用字符串匹配跨越）→ 已废弃
> 2. **脚本正则做代码理解会被脏数据误导**（注释/死代码/字符串模板/逻辑关系）→ 所有代码理解任务改由 LLM 完成
> 
> 当前架构是**三阶段 LLM 推理**：阶段 1 仅建索引（tree-sitter 结构化提取），阶段 2 增量 LLM 推理 anchor，阶段 3 sweep 校准 + LLM 推理 missing/precondition。

### 职责边界：脚本 vs LLM（核心原则）

**所有"理解代码"的任务必须由 sub-agent 用 LLM 完成**。脚本只做"结构化数据提取 + 数据操作"。

| 任务类别 | 具体任务 | 执行方 | 理由 |
|---|---|---|---|
| **结构化提取** | 类/方法/widget/Activity 解析 | `ast_indexer.py`（tree-sitter） | tree-sitter 解析 AST，**已正确处理注释**（注释是 comment 节点，不进类/方法节点） |
| **数据操作** | anchor 写入/状态管理 | `ledger_writer.py` | 纯数据操作，无歧义 |
| **数据操作** | schema 转换/校验 | `schema_transformer.py` / `consistency_validator.py` | 纯结构转换 |
| **anchor 推理** | leaf_path ↔ 源码位置 | **sub-agent LLM** | 语义匹配（中文 ↔ 英文 ID） |
| **scroll_hints 推理** | 节点是否需滑动 | **sub-agent LLM** | 理解列表/分页/Tab 运行时行为 |
| **missing_features 推理** | 节点是否显示不全 | **sub-agent LLM** | 理解子项数 vs 黑盒发现数（数 enum/listOf 要排除注释） |
| **precondition 推理** | 状态依赖功能 | **sub-agent LLM** | 理解空状态 + 创建入口逻辑关系 |
| **sweep 校准** | anchor 正确性 | **sub-agent LLM** | 理解调用链语义 |

**为什么脚本不能做代码理解**（实战教训）：
- ❌ 注释里的代码：`// enum class OldFeature { A, B, C }` 会被正则数成活跃枚举
- ❌ 被注释的死代码：`/* val list = listOf("a", "b", "c") */` 会被数成活跃列表
- ❌ 字符串模板：`"listOf($var)"` 不是真的 listOf 调用
- ❌ 测试代码：`@Test fun testEnum()` 不应计入生产逻辑
- ❌ 逻辑关系：`if (isVip) { ... } else { showEmpty() }` 的语义正则读不出
- ❌ 调用链语义：`openMemberCenter(FROM_MINE)` 的常量含义需理解上下文

**脚本可选用作"启发式预筛"**（如 `audit_child_counts.py audit` / `precondition_detector.py detect` / `scroll_hints_writer.py detect-and-write` / `calibration_checker.py sweep-scan`），但**预筛结果必须经 sub-agent LLM 复核**。LLM 可以否决/修正脚本判断。

### 执行模式对比

| 维度 | 旧模式（已废弃） | 新模式（当前） |
|---|---|---|
| 阶段 1 | sub-agent 建索引 + 启动 watch | sub-agent 建索引 + **直接读源码推理** + 调 batch-append 写 anchor |
| 阶段 2 | nohup watch 持久轮询 + auto-write top-1（脚本启发式） | **删除**（不再需要） |
| 阶段 3 | sub-agent sweep 重判 medium anchor | sub-agent sweep 校准 + 跑 audit + precondition |
| LLM 调用 | 0（watch）+ 1-3（阶段 3） | 1-2（阶段 1）+ 1（阶段 3） |
| 中文 App 成功率 | **0%**（脚本匹配失败） | **100%**（LLM 推理） |

### 关键禁令

⚠️ **禁止 sub-agent 写临时脚本**：sub-agent 必须**直接调用 `ledger_writer.py batch-append` 命令**写入 anchor，**不允许**像 `_phase3_llm_relocate.py` 那样把映射硬编码进脚本（这种脚本是 App 专属的，下次跑别的 App 完全没用，浪费 token 又不可复用）。

### 协调机制（保留三文件协议，但语义变化）

| 文件 | 写入方 | 读取方 | 语义（新模式） |
|---|---|---|---|
| `<output_dir>/source_locator/.locator_stop` | 主 agent（黑盒遍历完成后） | 阶段 3 sub-agent 启动时检查 | 上游已稳定，可进入阶段 3 |
| `<output_dir>/source_locator/.locator_done` | 阶段 3 sub-agent（处理完后） | 主 agent 等 → 派发 android-feature-generation | 完成标记 |
| `<output_dir>/source_locator/.locator.pid` | 不再使用（sub-agent 不是 nohup） | — | — |

### 阶段 1：sub-agent 静态索引 + LLM 推理（核心 LLM 工作）

**目的**：建索引 + **直接读源码推理全部 anchor**（一次完成，不再 watch）。

**tree-sitter 依赖自动检查**（推荐用法，sub-agent 无人值守友好）：
```bash
# 阶段 1 启动前先做依赖检查 + 自动安装（缺失时自动 pip install）
python "<skill_directory>/scripts/source_locator.py" check-deps --auto-install
# 退出码 0 = 依赖齐全；退出码 2 = 降级到正则模式（仍可运行）；退出码 1 = 失败
```

**正式索引**：
```bash
python "<skill_directory>/scripts/source_locator.py" index \
    --source-root "<source_root>" \
    --out-dir "<output_dir>/source_locator" \
    --auto-install
```

**`--auto-install` 参数行为**：
- tree-sitter 已装：直接使用，跳过检查
- tree-sitter 未装：尝试 `pip install "tree-sitter>=0.23,<0.27" tree-sitter-java tree-sitter-kotlin`（5 分钟超时）
- 安装成功：本进程内重新 import，继续用 tree-sitter 模式
- 安装失败：降级到正则模式（覆盖度降低但功能仍可用），写入 `parse_errors.log`

**也可通过环境变量控制**（适合批量场景）：
```bash
# Linux/macOS
export AUTO_INSTALL_DEPS=1
# Windows PowerShell
$env:AUTO_INSTALL_DEPS = "1"
# Windows cmd
set AUTO_INSTALL_DEPS=1
```

**产物**：
- `call_graph.json`：tree-sitter 解析全部 .kt/.java，建立方法调用图
  - 字段：`{classes: [{name, file, super_class, methods: [{name, signature, line, callers: [...], callees: [...]}]}], summary: {...}}`
- `layout_manifest.json`：解析 res/layout/*.xml + AndroidManifest.xml
  - 字段：`{layouts: [{file, widgets: [{tag, text, id, hint}]}], activities: [{name, launcher, label}], layout_class_bindings: {layout_file: class_name}}`
- `adapter_registry.json`：动态内容载体（RecyclerView.Adapter / PagerAdapter / Compose LazyList）
  - 字段：`{adapters: [{class_name, file, item_layout, view_type_methods: [...], parent_classes: [...]}]}`

**容错**：
- tree-sitter 解析失败的单个文件 → 跳过并记录到 `parse_errors.log`，不中断
- 整个 source_root 不存在或无 .kt/.java 文件 → 写空索引，进入阶段 2 后立即报"无源码可定位"
- tree-sitter 完全不可用（自动安装失败） → 降级到正则模式，覆盖度降低约 30%（动态内容载体识别、字符串模板、复杂注解等会漏报）

**性能要求**：中等规模工程（< 1000 文件）应在 60s 内完成（tree-sitter 模式）；正则模式更快（约 30s）。

#### 1.2 sub-agent 读源码推理（核心 LLM 工作，取代旧 watch）

建索引后，sub-agent **直接读关键源码文件**完成所有 anchor 写入：

**推荐工作流**（基于实战数据，对中文 App 100% 成功率）：

1. **加载索引摘要**：读 `call_graph.json` / `layout_manifest.json` / `adapter_registry.json` 了解整体结构（类继承、widget 列表、Adapter 载体）
2. **识别关键源码文件**：
   - 主入口：`AndroidManifest.xml` 的 launcher Activity + 各模块的 Fragment/Activity
   - 路由分发：`HomeViewModel` / `FunctionToolType` 这类枚举/路由类（AI 类 App 常见）
   - 列表 Adapter：`adapter_registry.json` 中已识别的 Adapter 类
   - 设置页：`MineSettingActivity` / `AccountInfoActivity` 等带点击 handler 的页面
3. **批量读源码**：用 Read 工具批量读取上述文件（一次读多个，减少工具调用次数）
4. **批量推理**：用 LLM 一次性思考整个 feature_checklist.json 与源码的对应关系，输出 anchor JSON 数组
5. **写入 anchor**：调 `ledger_writer.py batch-append` 命令一次性写入全部 anchor：

```bash
# 把推理结果写入 anchors.json 文件（list[dict] 格式），然后批量追加
python "<skill_directory>/scripts/source_locator.py" batch-append \
    --anchors-file "<output_dir>/source_locator/anchors_batch.json" \
    --index-file "<output_dir>/source_locator/code_anchor_index.json"
```

**anchor 字段约定**：
- `confidence`: `high`（有直接证据如 `setOnClickListener` / `R.id.xxx`）/ `medium`（语义推理但无直接证据）/ `low`（仅名字近似）
- `calibration_notes`: 必填，简述推理依据（如 `"MineFragment.ivVipEnter -> MemberCenterActivitiy.openMemberCenter(FROM_MINE)"`）
- `anchored_round`: 1（阶段 1 标 1，阶段 3 标 3）

#### 1.3 写入首批 scroll_hints

写完 anchor 后，调 `scroll_hints_writer.py detect-and-write` 产出首批滑动建议（基于 adapter_registry + 已 anchor 的 is_slidable 节点）：

```bash
python "<skill_directory>/scripts/source_locator.py" detect-and-write \
    --hints-file "<output_dir>/source_locator/scroll_hints.json" \
    --indexes-dir "<output_dir>/source_locator" \
    --checklist "<output_dir>/feature_checklist.json" \
    --anchor-index "<output_dir>/source_locator/code_anchor_index.json" \
    --current-round 1
```

⚠️ **此步不可跳过**——否则 A 阶段拿不到滑动建议，scroll_hints 反馈通道全程失效。

#### 1.4 阶段 1 完成后立即返回

sub-agent 完成 1.1（建索引）+ 1.2（推理写 anchor）+ 1.3（首批 scroll_hints）后**立即返回摘要**。不进入任何循环，不等待黑盒清单变化。

主 agent 收到摘要后立即派发 Task A（黑盒遍历），两者并行。**阶段 3 由主 agent 在 A 完成后重新派发本 sub-agent**。

### 阶段 2：（已废弃，保留章节作为历史说明）

旧模式用 nohup watch 进程做增量 auto-write（脚本启发式）。实测对中文 App **0% 成功率**（leaf_path 中文 ↔ widget id 英文的语义鸿沟），全部产物由阶段 3 sub-agent LLM 重写。因此**阶段 2 已废弃**，sub-agent 只在阶段 1 + 阶段 3 两点参与。

相关脚本 `locator_loop.py watch` 子命令仍保留（不删除），但不再被协议使用。`anchor_suggester.py suggest-batch` 也保留，作为 sub-agent 的可选辅助工具（sub-agent 可以选择调用它做粗筛，但不依赖其结果）。


### 阶段 3：收尾校准（A 返回后）

**触发**：检测到 `.locator_stop` 文件存在

**流程**：
1. 清空当前队列（限时 5 分钟，超时则强制结束）
2. 跑一次 `calibration_checker.py sweep-scan`：
   - 用最终的完整黑盒清单，重新审视所有 anchor
   - 对比 anchor 的 `source_file` vs 黑盒真机路径的父层
   - 发现冲突（如 anchor 指向 SearchFragment 但黑盒路径是"首页 > 推荐"）→ 写入 `calibration_ledger.json`
3. 写 `progress.json` 最终状态
4. 写 `.locator_done`

### 阶段 3.5：子项数差异审计（防幻觉反向补漏触发）

**目的**：解决"显示不全"问题。如果某个节点黑盒只发现 8 个子项，但源码高置信度证据显示应有 12 个 → 触发 A 阶段的单独补漏轮次。

**与 scroll_hints 的区别**：
- scroll_hints（阶段 1/2/3 写）：基于"该节点是可滑动列表"的属性 → advisory 建议，影响当前轮决策
- missing_features（阶段 3.5 写）：基于"源码子项数 vs 黑盒子项数"的精确差异 → **触发独立的 resume 补漏轮次**

**调用方式**（由主 agent 在 A 完成后、android-feature-generation 之前调用，**不在 sub-agent 内部跑**）：

```bash
python "<skill_directory>/scripts/source_locator.py" audit-children \
    --indexes-dir "<output_dir>/source_locator" \
    --checklist "<output_dir>/feature_checklist.json" \
    --anchor-index "<output_dir>/source_locator/code_anchor_index.json" \
    --source-root "<source_root绝对路径>" \
    --out "<output_dir>/source_locator/missing_features.json"
```

**防幻觉设计**：
- 只对**已有 anchor 的节点**做对比（严格锚定，不凭空生成）
- 只用高置信度静态源码证据：
  - `menu_xml`（high）：res/menu/*.xml 的 `<item>` 数
  - `arrays_xml`（high）：res/values/arrays.xml 的 `<string-array>` 元素数
  - `spinner_entries`（high）：Spinner 引用的 @array 长度
  - `static_layout_buttons`（medium）：layout XML 直接子 Button 数
  - `tab_layout_tabs`（medium）：代码中 addTab 调用次数
  - `enum_class`（medium）：enum class 实例数
  - `listOf_literal`（medium）：listOf(...)/arrayOf(...) 字面量数
- 触发阈值：
  - `delta >= 2` 且 confidence=high → 触发
  - `delta >= 3` 且 confidence=medium → 触发
  - delta < 2 或 confidence=low → 不触发（噪声容忍）

**页面级反向对账（同阶段并入，产 `unreached_activity` 类缺口）**：子项数审计只管"已到达页面里子项少了"，管不到"整片页面从未到达"（典型：导航流程深层的 RoutePlan / LocationSelect 页，需走完整业务流程才出现）。本 sub-agent 在同一阶段跑下面这条把 Activity/Fragment 全集与已锚定页面做差：

```bash
python "<skill_directory>/scripts/source_locator.py" audit-unreached \
    --indexes-dir "<output_dir>/source_locator" \
    --anchor-index "<output_dir>/source_locator/code_anchor_index.json" \
    --source-root "<source_root绝对路径>" \
    --out "<output_dir>/source_locator/unreached_screens.json"
```

再由你（sub-agent 的 LLM）把 `unreached_screens.json` 的页面差集**归纳成 `gap_type: "unreached_activity"` 条目并入同一份 `missing_features.json`**：每条给 `leaf_path`（该页最可能的挂载父路径）、`target_screen`、`caller`（反推出的入口）、`priority`（high/medium/low，按 caller 是否已在清单里判定）。**归纳纪律**：只收源码里确有 caller 可达的页面，纯工具类/基类/无入口 Activity 直接丢弃（防幻觉制造不可达补漏轮次）。脚本失败或无源码索引 → 跳过本条，`unreached_activity` 类为空，不阻塞。

**触发补漏轮次**：主 agent 看到 `missing_features.json` 含 pending 项时，向用户简报并派发 A 的 resume 轮次——`misjudged` 走 Step 0-R-P 滑动补子项，`unreached_activity` 走 Step 0-R-UA 流程驱动补漏（详见 app-traversal SKILL.md 的 Step 3.5.5）。详见：`references/missing_features_schema.md`

### 阶段 3.6：状态依赖功能识别（前置条件构造触发）

**目的**：很多功能依赖前置数据/状态才能触发（如"管理项目"在项目列表为空时不可达）。本阶段识别这类"空状态不可达"功能，并找出候选的"创建/添加"入口作为前置条件，触发 A 阶段的前置条件构造轮次。

**与 missing_features 的区别**：
- missing_features（阶段 3.5）：源码有 12 项黑盒发现 8 项 → 数量差异 → 滑动补漏
- precondition_features（阶段 3.6）：某功能空状态不可达 → **构造前置条件**（如先创建 1 个项目）再访问

**调用方式**（由主 agent 在 3.5 完成后调用）：

```bash
python "<skill_directory>/scripts/source_locator.py" detect \
    --checklist "<output_dir>/feature_checklist.json" \
    --anchor-index "<output_dir>/source_locator/code_anchor_index.json" \
    --indexes-dir "<output_dir>/source_locator" \
    --source-root "<source_root绝对路径>" \
    --out "<output_dir>/source_locator/precondition_features.json"
```

**识别逻辑**：
1. **target 识别（空状态节点）**：note 含"空状态/暂无数据/加载失败"等关键词；或 is_slidable=true 但无子项；或 explored=true 但 features=[] 且名字含"管理/选择/编辑"等动词
2. **precondition 识别（创建入口）**：节点名含"创建/新建/添加/Add/Create/New"等动词
3. **配对规则**：同 L1 域内，距离最近（L2 相同 > L2 不同 > 深度差小）
4. **安全过滤（强制排除）**：
   - 节点 terminal_state=destructive_no_exec → 排除
   - 节点名含"删除/清除/注销/退出/卸载/重置"等危险关键词 → 排除
   - anchor 的 raw_identifier 含 delete/remove/signOut 等破坏性方法名 → 排除
   - 排除项仍写入候选（透明性），`safety_check.approved=false`
5. **源码证据增强**：源码含 `isEmpty()` / `setEnabled(!data.isEmpty())` 等模式 → confidence=high

**触发前置条件轮次**：主 agent 看到 `precondition_features.json` 含 approved pending 项时，向用户简报并派发 A 的 resume 轮次（详见 app-traversal SKILL.md 的 Step 3.5.6）。详见：`references/precondition_features_schema.md`

## scroll_hints 实时回馈通道（source-locator → A 阶段 advisory）

**核心场景**：当 source-locator 在源码中发现"该功能可能显示不全，需要滑动/展开才能覆盖更多内容"时，**实时回馈**给 A 阶段（app-traversal-executor）的 planner，让下一轮规划时考虑生成附带滑动的意图。

### 触发条件（5 类，全部自动检测）

| kind | 触发条件 | 典型 suggested_actions |
|---|---|---|
| `dynamic_carrier` | 黑盒 `is_slidable=true` 且源码有 `RecyclerView.Adapter` / `PagerAdapter` 关联 | `["向上滑动 2 次"]` |
| `pagination` | 源码含 `loadMore` / `onLoadMore` / `Paging3` / `page += 1` 等分页调用点 | `["向上滑动到底部触发加载更多"]` |
| `tab_pager` | 源码含 `ViewPager` / `ViewPager2` / `TabLayout` 且 perception 显示 Tab 切换 | `["切换到剩余未访问 Tab"]` |
| `nested_scroll` | 源码含 `NestedScrollView` / `CoordinatorLayout` / `CollapsingToolbarLayout` | `["先外层滑动再内层滑动"]` |
| `expandable` | 源码含 `ExpandableListView` / `expand()` / `collapse()` / `isExpanded` | `["点击展开按钮查看更多"]` |

### 产出时机

1. **阶段 1 完成后**（静态索引就绪）：自动跑一次 `detect-and-write`，为所有已知叶子检测 5 类条件
2. **阶段 2 每轮**（增量匹配新叶子后）：对新 anchor 关联的叶子再次 `detect-and-write`（增量更新）
3. **阶段 3 收尾**：最终 sweep，确保所有可能的 hint 都已写入

### 调用方式

```bash
# 自动检测并批量写入（推荐用 detect-and-write）
python "<skill_directory>/scripts/source_locator.py" detect-and-write \
    --hints-file "<output_dir>/source_locator/scroll_hints.json" \
    --indexes-dir "<output_dir>/source_locator" \
    --checklist "<output_dir>/feature_checklist.json" \
    --anchor-index "<output_dir>/source_locator/code_anchor_index.json" \
    --current-round <N>

# 单条 upsert（sub-agent 手动写入语义判断的 hint 时）
python "<skill_directory>/scripts/source_locator.py" upsert \
    --hints-file "<output_dir>/source_locator/scroll_hints.json" \
    --hint '{"leaf_path":"首页 > 推荐","kind":"dynamic_carrier","reason":"...","suggested_actions":["向上滑动 2 次"],"confidence":"medium"}'

# A 阶段采纳后标记（防陈旧 hint 反复触发）
python "<skill_directory>/scripts/source_locator.py" mark-consumed \
    --hints-file "<output_dir>/source_locator/scroll_hints.json" \
    --id SH001 --consumed-round <N>
```

### A 阶段消费路径

A 阶段 planner 通过 `--scroll-hints <path>` 参数读取，输出 `scroll_hints` 字段（仅含当前页面相关的 hints）。主循环决策时**可附**滑动建议（advisory，不强制）。

详见：
- schema：`references/scroll_hints_schema.md`
- planner 集成：traversal-planner/SKILL.md 的 `scroll_hints` 章节
- 主循环消费：traversal-workflow/SKILL.md 步骤 3

### 关键约束（FATAL-7 兼容）

- **物理隔离**：scroll_hints.json **只写** `<output_dir>/source_locator/` 子目录
- **advisory**：planner 只是把 hints 透出，不修改 BFS/panoramic 决策
- **失效管理**：consumed_count >= 3 自动 expired；3 轮未被采纳自动 expired
- **A 阶段非阻塞**：planner 读空 hints 也能正常工作

## anchor schema

```json
// code_anchor_index.json
{
  "schema_version": 1,
  "source_root": "<source_root>",
  "anchors": {
    "首页 > 搜索 > 历史记录清除": {
      "leaf_path": "首页 > 搜索 > 历史记录清除",
      "source_file": "app/src/main/java/.../SearchFragment.kt",
      "raw_identifier": "clear_history_btn",
      "source_section": "menu_xml",
      "call_chain": [
        {"method": "clearHistory", "file": "SearchFragment.kt", "line": 142},
        {"method": "deleteAll", "file": "HistoryRepo.kt", "line": 87}
      ],
      "confidence": "high",
      "anchor_id": "A001",
      "calibration_notes": "",
      "anchored_at": "2026-07-20T15:42:00",
      "anchored_round": 1
    }
  },
  "unmatched_paths": [...],
  "stats": {"total_leaves": 200, "located": 175, "unmatched": 25, "high_confidence": 120, "medium_confidence": 55}
}
```

```json
// calibration_ledger.json
{
  "schema_version": 1,
  "calibrations": [
    {
      "leaf_path": "首页 > 推荐 > 卡片样式",
      "original_anchor_id": "A042",
      "original_source_file": "SearchFragment.kt",
      "calibrated_source_file": "FeedAdapter.kt",
      "calibrated_confidence": "high",
      "reason": "黑盒观察到该功能在推荐 Feed 流中，父层为 RecommendFragment；原 SearchFragment 匹配为名字近义误判",
      "evidence": {
        "device_observed_path": "首页 > 推荐",
        "call_chain_hint": "RecommendFragment.adapter = FeedAdapter"
      },
      "calibration_round": 3,
      "calibrated_at": "2026-07-20T16:30:00"
    }
  ]
}
```

## 关键脚本

| 脚本 | 阶段 | 命令 | 职责 |
|---|---|---|---|
| `ast_indexer.py` | 阶段 1 | `index --source-root <root> --out-dir <dir>` | tree-sitter 静态索引（sub-agent 调用一次） |
| `ledger_writer.py batch-append` | **阶段 1 核心** | `batch-append --anchors-file <path> --index-file <file>` | ⭐ sub-agent LLM 推理后**批量原子写入 anchor**（禁用临时脚本时的唯一写入方式） |
| `anchor_suggester.py suggest-batch` | （可选辅助） | `suggest-batch --batch-file <path> --indexes-dir <dir>` | top-K 候选预筛（sub-agent 可选用作粗筛，不依赖） |
| `scroll_hints_writer.py` | 阶段 1 末尾 | `detect-and-write --hints-file <path> --indexes-dir <dir> --checklist <path>` | ⭐ 阶段 1 必跑：写首批 scroll_hints 给 A 阶段消费 |
| `calibration_checker.py` | 阶段 3 | `sweep-scan --anchors <file> --checklist <file> --out <ledger>` | sub-agent sweep 校准（1 次 LLM） |
| `audit_child_counts.py` | **阶段 3.5**（主 agent 调用） | `audit --indexes-dir <dir> --checklist <path> --anchor-index <path> --source-root <root> --out <missing>` | ⭐ 防幻觉反向补漏触发器：对比源码子项数 vs 黑盒子项数（支持 menu_xml/arrays_xml/spinner/static_layout/enum/listOf/array_list_init/when_branch/multiple_inflate 共 9 种证据） |
| `precondition_detector.py` | **阶段 3.6**（主 agent 调用） | `detect --checklist <path> --anchor-index <path> --indexes-dir <dir> --source-root <root> --out <precondition>` | ⭐ 状态依赖功能识别：空状态不可达 + 候选创建入口配对（允许跨 L1 但 confidence=low；强制排除危险操作） |
| `locator_loop.py watch` | （已废弃） | — | 旧 watch 模式，已废弃（脚本启发式对中文 App 0% 成功率）；子命令保留但协议不再使用 |

## 失败/容错

| 异常 | 处理 |
|---|---|
| source_root 不存在或无源码 | 阶段 1 写空索引；阶段 2 立即标所有节点 unmatched；阶段 3 跳过；写 .locator_done |
| feature_checklist.json 读取失败 | sleep 重试 3 次，仍失败告警但不退出 |
| 单节点 LLM 决策超时（sub-agent 思考 > 60s） | 标 confidence=low，calibration_notes="LLM 决策超时" |
| 整体超时（max_wait 4 小时） | 已匹配的保留，未匹配的标 unmatched，写 .locator_done |
| sub-agent 进程崩溃 | 主 agent 检测 .locator_done 缺失 → 兜底降级（android-feature-generation 用纯黑盒模式） |

## 与 whitebox-prior 的关系

两者**互补共存**：

| 维度 | source-locator | whitebox-prior |
|---|---|---|
| 触发 | source_root 提供时**自动启用** | 用户提供 .xlsx 时手动启用 |
| 输入 | 源码 + 黑盒清单 | Excel + 源码 + 黑盒清单 |
| 产出 | code_anchor_index.json | prior_ledger.json |
| 用途 | 源码锚点注入清单 | 上游清单对账（修正幻觉/补漏） |
| 协议 | 自动三阶段 | 手动 build/mark/merge |
| 物理隔离 | 都遵守 FATAL-7，只写各自台账 |

android-feature-generation 合并三源时优先级：黑盒骨架 > source-locator anchor > whitebox-prior 对账结果。
