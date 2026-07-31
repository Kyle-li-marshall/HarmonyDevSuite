---
name: platform-migration-reference
description: >
  针对 Android → HarmonyOS 迁移，执行代码级深度分析，追溯到文件:行号的执行链路、集成机制、双端现状、能力缺口，
  输出分层结构化参考信息（source-analysis/ + platform-matrix/），供技术方案设计直接消费。
  当用户说「帮我深入分析 XXX 功能怎么迁到鸿蒙」「先搞清楚代码现状再出方案」「分析迁移难点」时触发；
  或用户明确需要有代码证据支撑的迁移分析时主动推荐使用。
version: 3.0
---

# platform-migration-reference

Android → HarmonyOS 代码现状深度分析 Skill。为技术方案设计提供可追溯的事实基础，防止方向错误导致返工。

## 输入就绪检查

所有持久化文件位于 `$HARMONY_REPO/.harmony_migrate/` 目录下（即鸿蒙工程根目录的 `.harmony_migrate/` 子目录）。

执行前确认 `.harmony_migrate/project-profile.yaml` 和 `.harmony_migrate/<模块名>/task-info.md` 就绪。详细检查逻辑和交互式引导流程见 `references/onboarding-guide.md`。

快速检查：
- **project-profile.yaml**：存在 → 验证3个必填项（android.path / harmony.path / target_harmony_api）有值；不存在 → 启动交互式引导
- **target_harmony_api**：必须等于鸿蒙工程 build-profile.json5 中 targetSdkVersion 括号内的数字（如 `"6.0.2(22)"` → `"API 22"`），不得使用示例默认值。交互式引导时必须指导用户从 build-profile.json5 读取
- **task-info.md**：存在 → 验证当前分析目标 + 至少1个业务关键词非空；不存在 → 启动交互式引导
- **architecture-cognition.md 为空或仅占位符** → 进入 Phase 0.4 架构认知构建

`.harmony_migrate/project-profile.yaml` 承载项目级稳定配置（路径、构建参数、SDK 版本等）。`.harmony_migrate/architecture-cognition.md` 承载项目级架构认知（A1-A5）。`.harmony_migrate/<模块名>/task-info.md` 承载当前任务导航信息（B1-B4）。架构认知在 Phase 1/2 分析中被直接消费，防止"平面"代码搜索；双端模块结构、调用链路、能力缺口和迁移风险必须由本 Skill 通过代码搜索生成，不能把架构认知 / task-info 中的用户填写内容直接当作已验证结论。

## 主流程

```
用户请求
→ 输入就绪检查（project-profile.yaml + task-info.md 必填、architecture-cognition.md 允许留空）
→ Phase 0：目标确认与仓库定位（0.1 检查 architecture-cognition.md 就绪状态 → 0.4 视需要构建）
→ Phase 1：源端深度分析（D1-D7，消费 architecture-cognition.md 架构认知）
→ Phase 2：迁移评估分析（M2-M5）
→ Phase 3：结构化参考信息输出
→ Phase 4：质量验收（自检全部达标）
→ 返回 harmony-migrate
```

## Phase 0：目标确认与仓库定位

### 0.1 加载配置与仓库路径

读取 `.harmony_migrate/project-profile.yaml` 和 `.harmony_migrate/<模块名>/task-info.md`，提取双端仓库根路径：
- `$ANDROID_REPO` — Android 代码库
- `$HARMONY_REPO` — HarmonyOS 代码库

同时检查 `.harmony_migrate/architecture-cognition.md` 的就绪状态：
- 各节（A1-A5）均有实质内容 → 标记"架构认知就绪"，后续 Phase 1/2 直接消费
- 为空或仅含模板占位符 → 标记"架构认知待构建"，进入 0.4 节触发架构认知构建协议

**自动检测 build_defaults**（首次执行时触发）：

当 `.harmony_migrate/project-profile.yaml` 中 `build_defaults.sdk_home`、`node_bin`、`hvigor_wrapper` 任一为空时，AI 在进入 Phase 1 前自动执行以下检测：

| 字段 | 检测方向 | 回填逻辑 |
|------|---------|---------|
| `sdk_home` | 在 HarmonyOS 仓库或用户主目录下搜索 OpenHarmony SDK 标志文件（如 `sdk-pkg.json`、`oh-uni-package.json`） | 找到 → 回填路径；未找到 → 保留为空，首次编译时由 harmony-build Skill 提示用户 |
| `node_bin` | 优先在 IDE 安装目录下查找内置 node，其次用 `which node` 检测系统 node | 找到 → 回填路径；未找到 → 保留为空，编译时按 harmony-build 默认逻辑处理 |
| `hvigor_wrapper` | 在 HarmonyOS 仓库内搜索 `hvigorw.js` 或 `hvigor-wrapper.js` | 找到 → 回填路径；未找到 → 保留为空，编译时按 harmony-build 默认逻辑处理 |

检测完成后将结果回写到 `.harmony_migrate/project-profile.yaml` 对应字段，后续任务无需重复检测。

路径处理：
- 两路径均已填写且目录存在 → 进入 0.2
- Android 或 HarmonyOS 路径缺失 → 引导用户补充

### 0.2 分析目标锁定

从用户输入提取分析目标和迁移方向。用功能关键词在源端快速搜索，找出所有独立实现入口，归纳后请用户确认分析范围。用户确认后进入 Phase 1。

### 0.3 场景参数

当 `harmony-migrate` 调用本 Skill 时可能传递场景参数，控制参考信息召回范围：

| 场景参数 | 输出范围 | 分析深度调整 |
|---------|---------|------------|
| `pure-harmony` | 仅 `constraints.md` | 简化为 D4 分析，跳过 D1-D3/D5-D8/M2-M5 |
| `android-migration`（默认） | 完整参考信息包（含 D8） | 保持完整分析流程 |

D8 默认在 `android-migration` 场景下执行。`.harmony_migrate/<模块名>/task-info.md` 中设置 `skip_ui_analysis: true` 可显式跳过。

参数通过提示词中的 `【场景参数】= xxx` 传递或语义推断。无参数时默认执行完整流程。

### 0.4 架构认知构建

进入 Phase 1 前，须确认 `.harmony_migrate/architecture-cognition.md`（项目架构认知）已就绪。

**触发条件**：architecture-cognition.md 为空或仅含模板占位符 → 执行架构认知构建协议。
**协议全文**：`references/architecture-cognition-protocol.md`。

协议概要：
1. **0.4.1 请求用户提供已有文档**（架构设计/模块依赖/机制对照/构建配置/技术规范等）
2. **0.4.2 AI 阅读与归纳**：将文档内容归纳到 architecture-cognition.md 的 A1-A5 各节
3. **0.4.3 代码扫描验证 S1-S5**：仓库拓扑 → 模块列表 → 传导机制 → 关键机制 → 隐式约束
4. **0.4.4 输出与审阅**：合并归纳结果，用户确认后定稿
5. **0.4.5 无文档降级**：仅代码扫描，覆盖率 40-60%
6. **0.4.6 增量更新**：后续任务复用，仅在结构变更时更新

architecture-cognition.md 就绪后进入 Phase 1。

## 分析维度

12 个维度，详细定义见 `references/analysis-dimensions.md`。

| 维度 | 描述 |
|------|------|
| **D1 功能边界** | 功能解决的问题、代码范围、模块依赖、技术架构角色 |
| **D2 主执行链路** | 触发点 → 关键节点 → 终点的因果链 |
| **D3 核心代码资产分级** | 一级必读 / 二级按需 / 三级存疑 |
| **D4 迁移风险清查** | 9 项标准风险检查（注册、生命周期、开关、异步、初始化、构建、API 可见性、UI 宿主、变体差异） |
| **D5 双端代码现状** | Android/HarmonyOS 实际代码存在性确认 |
| **D6 集成机制与数据通路** | 模块如何被宿主驱动、数据从产生到消费的完整路径 |
| **D7 埋点清单** | 源端埋点事件的标识符、时机、位置、参数字段 |
| **D8 UI 结构分析** | 自顶向下分析 Activity 视图树，产出结构化 UI 描述（view_tree.json） |
| **M2 数据结构清单** | 每类数据结构的位置、平台依赖、目标端状态 |
| **M3 能力缺口清单** | 源端具备/目标端缺失的能力，按阻断性排序 |
| **M4 埋点双端对比** | 埋点基础设施差异 + 逐事件对比 |
| **M5 双端功能现状对比** | 功能覆盖、数据结构、集成方式、埋点的双端对比 |

### 源端深度分析

以 Android 为源端。

在输出任何跨平台结论之前，必须完成本阶段全部分析维度。每个关键结论必须带 `[已验证]`/`[推断]`/`[待查]` 标记，关键代码位置须给 `文件路径:行号`。

D1-D7 维度定义和搜索要求详见 `references/analysis-dimensions.md`。

**Phase 1 完成后**，向后续 AI 明确：
- 建议优先阅读哪几个文件
- 哪些发现可能阻断迁移
- 哪些方向故意没有展开

输出关键发现摘要（主执行链路一句话、主要迁移阻断风险、双端现状），请用户确认后进入 Phase 2。

### 迁移评估分析

完成源端分析后，进入目标端现状调查与迁移评估。

M2-M5 维度定义详见 `references/analysis-dimensions.md`。

### 结构化参考信息输出

#### 场景化输出规则

根据 Phase 0.3 场景参数调整输出范围：

| 场景参数 | 输出文件 | 跳过文件 |
|---------|---------|---------|
| `pure-harmony` | `constraints.md`（仅 D4） | `architecture.md`、`platform-matrix/`、`gap-analysis.md` |
| `android-migration`（默认） | 完整参考信息包 | 无 |

跳过的分析维度不输出对应文件。所有输出文件只记录现状事实、证据、差距和待决策问题，不输出迁移方案、推荐实现、代码示例或工作量估算。

**关键代码片段内嵌要求**：所有分析文件中每个 `文件:行号` 引用点必须按 `analysis-dimensions.md` 的"关键代码片段摘录规范"内嵌代码片段，使下游消费方（方案设计、压缩恢复、生码）读分析文件时无需二次跳转即可获取一手代码细节。总摘录增量控制在 60-105 行（约 300-525 token）。

#### 输出目录结构

```
.harmony_migrate/<模块名>/reference/
├── README.md                 # 总览与快速导航
├── source-analysis/
│   ├── architecture.md       # 功能边界、执行链路、集成机制与数据通路（D1 + D2 + D6，合并）
│   └── constraints.md        # 迁移风险清查（D4）
├── platform-matrix/
│   ├── android.md            # Android 现状（D3资产分级 + D5 Android部分 + D7埋点）
│   └── harmony.md            # HarmonyOS 现状（D5鸿蒙部分 + M4）
├── view_tree.json            # 结构化 UI 数据（D8，source of truth，下游直接消费）
├── gap-analysis.md           # 差距分析（M3 + M5）
└── quality-checklist.md      # 质量验收报告（Phase 4）
```

#### 内容归属规则

- **源平台分析独立**：功能边界/数据流/迁移风险分存 `source-analysis/`
- **双端现状独立**：各端现状分存 `platform-matrix/`，便于单独查看
- **关键结论上浮**：汇总结论、能力缺口、后续建议集中在 `README.md`
- **质量验收独立**：自检报告存 `quality-checklist.md`
- **代码片段内嵌**：每个 `文件:行号` 引用点内嵌关键代码片段摘录（按摘录规范），下游无需二次跳转
- **每个文档独立可读**，包含足够上下文

**README.md 必须包含**：
- 独立场景矩阵（源端入口、目标端现状、主要风险、证据位置）
- 关键结论按 `[已验证]`/`[推断]`/`[待查]` 三分组
- 能力缺口摘要
- 下一步阅读顺序

### 质量验收

参考信息输出完成后立即自检，不允许跳过。

以下为自检清单，用于发现分析遗漏而非凑分。逐项检查，未达标项须补充后重新自检。

**合格标准（全部满足即可作为方案输入）**：

| 维度 | 合格标准 |
|------|---------|
| 分析边界 | 双端边界及职责关系有代码依据，无凭空假设 |
| 代码溯源 | 数据流追溯到最初触发事件；集成点有 `文件:行号`；无"外部注入"等模糊占位 |
| 双端现状 | 鸿蒙端已有实现有搜索结果，无结果时标注缺省状态 |
| 迁移难点 | 集成点有代码位置+宿主层级+原因；变体差异逐变体描述；推断经代码核实 |
| 结论证据 | 关键结论附 `[已验证]`+`文件:行号` 或 `[文档归纳]`+来源文档名，其余标注 `[推断]`/`[待查]`/`[待用户补充]`；推断不得写成已验证，`[待用户补充]` 项不得自行推断填充 |
| 后续可操作性 | 明确给出下一步读哪些文件、哪些风险会阻断方案 |
| UI 结构（D8 执行时） | 视图树完整覆盖所有区域；每个 leaf 节点有外观描述；dynamic 节点已标注 |

**不通过时**：列出具体遗漏项并补充，补充后重新自检。

**鼓励方向（非强制，不影响合格判定）**：

- **自由发现**：主动发现未被用户问题覆盖但对迁移有关键影响的信息（如隐式依赖、废弃但未清理的注册、跨模块副作用），附代码证据。这不在合格标准内，但会显著提升分析价值。

## 执行纪律

违反以下纪律则输出不可信。

1. **结论分级**：`[已验证]` 附 `文件路径:行号`；`[文档归纳]` 注明来源文档名；`[推断]` 写明具体依据；`[待查]` 列明未知点；`[待用户补充]` 标明 AI 无法获得的信息。搜索结果为空记 `[已验证] 当前代码库中不存在此实现`。禁止将推断写成已验证结论，禁止将 `[待用户补充]` 项自行推断填充。
2. **路径从配置读取**：仓库路径从 `.harmony_migrate/project-profile.yaml` 和 `.harmony_migrate/<模块名>/task-info.md` 读取，不写死绝对路径。冲突时以 task-info.md 显式覆盖项为准。
3. **双端实际查阅**：Android/HarmonyOS 必须搜索，不得伪造。HarmonyOS 不存在结论须附搜索范围、关键词和排除项。
4. **追溯到底**：集成追溯到实例化代码行（new/get/bind/register）；数据流追溯到写入方和最初触发事件；禁止使用「外部注入」「外部推送」等模糊占位。
5. **推断核实**：不凭类名/包名推断功能归属，须找条件分支代码核实。推断与代码不一致时以代码为准。
6. **Phase 顺序**：先完成 Phase 1 全部内容，再输出任何跨平台分析。
7. **数据结构逐项**：逐个列出位置、平台依赖、目标端状态，禁止"数据层需要适配"等笼统说法。

**禁止输出**：
- 推荐方案、实现代码、替代方案代码或工作量估算
- 无代码依据的架构评语（如"架构清晰""解耦良好"）

## 参考文件

| 文件 | 用途 | 何时读取 |
|------|------|---------|
| `references/onboarding-guide.md` | 输入就绪检查详细逻辑与交互式引导流程 | 输入就绪检查阶段，配置文件缺失或必填项为空时 |
| `references/architecture-cognition-protocol.md` | 架构认知构建协议（0.4 节完整流程） | Phase 0.4，architecture-cognition.md 为空或仅含模板占位符时 |
| `references/analysis-dimensions.md` | D1-D7 / M1-M5 维度详细定义与搜索要求 | Phase 1/2 执行各维度分析时 |
| `references/architecture-cognition-sample.md` | 项目架构认知模板（A1-A5） | 首次接入参考（交互式引导会自动生成，无需手动复制） |
| `references/task-info-sample.md` | 任务导航信息模板（B1-B4） | 每次新模块时参考（交互式引导会自动生成，无需手动复制） |

