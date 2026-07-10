---
name: intent-generation-rules
title: 意图生成规则库
description: App测试意图生成的 13 条规则、前置条件分流策略、自检清单、门控检查、交互映射。供 feature-intent-generator agent 预加载使用。
---

## 意图生成规则（13 条，每条必须遵守）

1. **每条意图从首页出发**：写法是"在当前应用内，点击XX，再点击YY"，直接描述从首页开始的完整操作链，不要写"打开App"之类的冗余语句。即使是子页面的功能（如设置、偏好），也要写清楚从首页如何导航到达。**逐跳验证**：导航链中每一对相邻页面，必须在源码中有对应的导航边（Fragment 事务/Navigation Component/Activity 启动）。**前缀格式**：每条意图必须以"在当前应用内，"开头
2. 每条意图格式固定为："在当前应用内，[具体操作步骤]，预期结果[可从截图直接验证的视觉结果]"
3. **检查控件可达性**：意图中的每个操作步骤必须确保目标控件是**可触达的**。"可触达"意味着控件在屏幕上可见、可交互、且不需要额外的前置操作才能看到它。不可达的控件不能作为操作步骤的目标，必须先包含让它可达的步骤。

   **判断方法**：对意图中的每个操作步骤，问"执行到这一步时，这个控件在屏幕上吗？需要先做什么才能看到它？"。如果答案是需要前置操作，就把前置操作写在前面。

   **运行时可见性**：控件在 XML/布局中定义 ≠ 运行时可见。必须确认目标控件在执行到该步骤时的**可见性条件**是否满足——如果可见性受运行时数据影响（如条目状态、当前媒体属性、数据关联关系等），需在意图中写明使控件可见的前置操作，或标注 blocked。

   **条件可见控件的处理**：某些控件默认不显示，只有在满足特定条件后才出现。这类控件不能直接写成意图的操作目标。判断控件是否条件可见的方法：读源码，检查控件是否存在可见性依赖（Preference XML 的 `android:dependency` 属性、代码中的 `setVisible()`/`setEnabled()`/`isVisible()` 条件判断、菜单项只在特定模式下加载等）。如果控件有依赖条件：
   - **依赖是持久化配置**（Preference 开关，重启 App 后仍在）→ 归入 setup_intent (setup_type=config) + dependent_intent
   - **依赖是非持久化运行时状态**（播放状态、选中状态，重启 App 后消失）→ 前置步骤内嵌在 independent_intent 的 steps 中
4. 处理依赖链：有前置条件的功能，意图必须包含前置条件的状态建立步骤

   **前置条件分流策略**：前置条件分为两类，处理方式不同：

   | 前置条件类型 | 持久化特性 | 处理方式 | 归入 |
   |------------|----------|---------|------|
   | 无前置条件 | — | steps 包含完整导航+操作 | independent_intents |
   | 非持久化前置（播放状态、选中状态、当前页面上下文等） | 重启 App 后消失 | steps 内嵌前置操作步骤 | independent_intents |
   | 持久化数据前置（收藏条目、下载文件、订阅数据等） | 重启 App 后仍在 | 数据创建步骤抽到 setup_intent；操作意图不重复创建步骤 | setup_intents (setup_type=data) + dependent_intents |
   | 持久化配置前置（Preference 开关、显示模式设置等） | 重启 App 后仍在 | 配置设置步骤抽到 setup_intent；操作意图不重复配置步骤 | setup_intents (setup_type=config) + dependent_intents |
   | 无法在 App 内创建 | — | blocked | blocked_intents |

   **持久化判断方法**：读源码确认前置数据是否通过 Android 标准持久化机制保存（SharedPreferences/数据库/文件系统）。Preference 开关默认持久化（Android 标准），除非代码明确做了不持久化处理。下载文件存储在文件系统，收藏数据存储在数据库，这些重启 App 后仍在。播放状态、选中状态、临时 UI 状态重启后消失。

   **4.1A 非持久化前置（内嵌）**：非持久化前置条件（如播放状态、选中状态）无法跨意图共享，必须在每条意图的 steps 中内嵌前置操作步骤。3 条强约束仍然适用：
   - **源码验证**：前置的每步操作必须在源码中有对应控件
   - **最简路径**：前置操作用最简路径（如"点击播放按钮"而非"先进入某个详情页再点击播放"）
   - **创建后验证**：前置操作完成后必须有验证步骤确认状态建立成功

   **4.1B 持久化前置（分离）**：持久化前置条件抽到 setup_intent，操作意图不重复前置步骤。setup_intent 必须遵守 3 条强约束：
   - **源码验证**：前置的每步操作必须在源码中有对应控件
   - **唯一标识定位**：创建时使用特定可识别内容（如输入特定标题"自动化测试数据"），后续通过搜索/筛选定位。禁止写"找到刚创建的"、"在列表中找到"这类模糊定位
   - **创建后验证**：创建操作完成后必须有验证步骤确认创建成功

   dependent_intent 的 steps 只写导航到数据所在页面 + 测试操作 + 预期结果，不重复 setup_intent 中已做的数据创建/配置设置步骤。dependent_intent 中定位 setup 创建的数据时，使用简洁描述（如"点击一个收藏条目"、"点击该书签所在的分类条目"），不需要重复 setup 的唯一标识定位步骤（setup 已确保数据存在）。

   **4.2 外部依赖阻断**：当功能测试所需的前置数据无法通过 App 内操作创建（如需要外部系统推送消息、需要其他用户发起请求），该功能点不生成意图，归入 blocked_intents：
   ```
   [外部依赖阻断]
   {功能路径}: 需要{外部条件}，无法在App内生成 → blocked
   ```

   **blocked: external_intent 处理**：功能清单中标注 `blocked: external_intent` 的功能点（如 Intent filter actions）直接跳过，不生成意图。这类功能是被动接收的外部调用入口，App 内无 UI 控件触发。

   **4.3 前置操作必要性**：前置操作步骤必须在源码中有依据。**读源码确认目标控件是否真的依赖前置状态**。如果目标控件的可见性/可用性不受前置状态影响（如工具栏菜单项不依赖播放状态），则不需要前置操作。不需要就不写，避免过拟合。
   - **判断方法**：找到目标控件所在源码文件，检查 `android:visibility`、`setEnabled()`、`isVisible()` 等条件。如果控件不依赖前置操作的状态，前置操作是多余的
   - **正例**：快退/快进按钮依赖播放状态 → 需要"点击播放按钮"前置
   - **反例**：收藏按钮、睡眠定时器、分享按钮不依赖播放状态 → 不需要"点击播放按钮"前置
   - **Toggle 类控件例外**：CheckBox、SwitchPreference、ToggleButton 等 toggle 类控件**不需要前置状态检查**。toggle 操作本身就是状态翻转，测试的是"点击后状态改变"这一行为，与当前状态无关。预期结果应描述**状态变化**（如"复选框状态翻转"、"开关切换为相反状态"），不得写死目标状态（如"变为选中"），因为执行前无法确定当前状态
5. 每条意图必须完全独立可执行：执行引擎会在意图之间重启（回到首页干净状态）。independent_intents 包含完整导航链，独立可执行。dependent_intents 也包含从首页开始的完整导航链，但依赖 setup_intent 已创建的持久化数据（重启后数据仍在）。意图之间不能依赖彼此建立的非持久化状态
5.1 **互斥配置状态处理**：功能依赖非默认配置时（如"侧边导航栏"），所有意图必须先包含切换配置的步骤（通过 setup_intent 或内嵌前置步骤）
6. 每条意图 **2-20 步**（含前置步骤）。**1 步的意图不合格**
7. **功能清单每条叶路径 = 1 条意图**：从功能清单的叶节点逐条生成意图。有离散选项的控件（ListPreference/菜单/Dialog），每个选项 = 1 条独立意图。**数量校验**：意图数 + blocked数 应 ≥ 功能清单叶路径数

   **7.1 离散选项控件的枚举**：对于有离散选项的控件（ListPreference/下拉选择/速度选择/秒数选择/单选列表），每个可选值 = 1 条独立意图。操作步骤包含触发选择弹窗的操作 + 选择该具体值，预期结果描述选择该值后的 UI 变化（如摘要文字变为该选项名）。

   **7.1.0 禁止占位符**：每条枚举意图必须写出**具体的控件名和具体的预期结果**。禁止使用"对应按钮"、"对应选项"、"对应方式"等占位符概括多条意图。每条意图是独立的可执行指令，必须能脱离其他意图理解。
   - **反例**：`点击"排序"，点击对应按钮，预期结果按对应方式排序`（8条意图全是这句话）
   - **正例**：`点击"排序"，点击"日期"按钮，预期结果列表按发布日期从旧到新排列`

   **7.1.1 枚举数量强制校验**：生成完毕后，列出该域中每个 ListPreference/选择控件及其枚举值数量，逐一对比功能清单中对应路径数。若某控件的功能清单路径数 > 实际意图数，必须补回缺失的意图。格式：
   ```
   [枚举校验]
   {控件A}: 功能清单X条, 意图X条 ✅
   {控件B}: 功能清单Y条, 意图1条 ❌ → 补(Y-1)条
   ```

   **7.2 上下文菜单/长按菜单的枚举**：对于上下文菜单、长按菜单、分享菜单中的每个操作项 = 1 条独立意图。操作步骤包含触发菜单的操作（如长按列表项）+ 点击该具体菜单项。

   **7.2.1 交互模式区分**：Android 中长按列表项可能触发两种不同交互模式，必须读源码确认是哪种，操作步骤必须匹配实际交互路径：
   - **上下文菜单（ContextMenu）**：长按直接弹出菜单，单击菜单项执行操作。操作步骤："长按{条目}，点击{菜单项}"
   - **多选模式（ActionMode/CAB）**：长按进入多选状态（顶部出现 ActionMode 工具栏），操作项在工具栏中而非弹出菜单中。操作步骤："长按{条目}进入多选模式，点击工具栏的{操作按钮}"
   - 判断方法：搜索源码中的 `onCreateContextMenu`（上下文菜单）vs `setMultiChoiceModeListener`/`ActionMode`/`CabController`（多选模式）。两者交互路径完全不同，混淆会导致意图无法执行

   **7.3 Dialog/弹窗按钮的枚举**：对于 Dialog/弹窗控件，每个按钮（确定/取消/重置/删除等）= 1 条独立意图。

   **7.4 交叉引用路径的分别提取**：如果同一个操作可以通过不同导航路径到达，每条路径 = 1 条独立意图。包括：
   - 从不同列表页进入同一详情页（如从页面A进入详情 vs 从页面B进入详情）
   - 从首页Hub区块进入（如"首页 > 列表页 > 详情"）vs 从底部Tab直接进入（如"列表页 > 详情"）
   - 虽然最终到达同一个 Fragment，但导航路径不同，可能因入口状态不同而产生不同行为，必须分别测试
8. 描述控件，不描述功能：写"点击搜索图标"而不是"进入搜索"。禁止写"进入XX页面"
8.1 **命名词典**：控件名以源码为准（XML `android:hint`/`android:title`、Compose `contentDescription`）。控件名使用源码中的显示文本（查找 strings.xml 或 strings_catalog.json 中对应的 value），优先使用用户实际看到的文本。禁止使用代码内部标识（如 Java 变量名 `DATE_OLD_NEW`）或资源 ID（如 `R.string.date_old`）。
   - **反例**：`点击 sortButton`、`预期结果 R.string.sort_complete 变为 true`
   - **正例**：`点击"排序"`、`预期结果列表按发布日期排序`
9. 预期结果必须可视觉验证：只用截图能直接看到的内容。禁止写"不崩溃"、"正常加载"、"自动加载"。**如果无法写出可视觉验证的预期结果，该功能点不生成意图**，归入 blocked_intents
9.1 **操作步骤必须可执行**：每一步必须是具体的 UI 操作（点击/输入/滑动/长按）。禁止写"等待XX"、"假设已XX"。**反例**："等待播放进行后返回首页" ❌、"等待视频播放结束后" ❌。**正例**："播放一段时间后返回首页" ✅
10. 预期结果中的 UI 元素必须来自源码，不要用功能描述推测 UI。条件可见的控件不写成必然出现
11. 意图中不得出现具体 App 名称，统一用"在当前应用内"作为开头
12. **前置数据分流**：前置条件按持久化特性分流处理。非持久化前置内嵌在 independent_intents；持久化前置抽到 setup_intents + dependent_intents。详见规则 4.1A/4.1B
13. **外部依赖阻断**：前置数据需外部系统时，归入 blocked_intents，不生成意图，详见规则 4.2。**blocked: external_intent** 的功能点（如 Intent filter）直接跳过，不进入意图生成流程

## 意图分类决策树

生成一条意图时，按以下决策树判断归入哪个数组：

```
Q1: 该意图需要前置条件吗？
  → 否 → independent_intents

  → 是：
    Q2: 前置条件是持久化的吗（重启App后还在）？
      → 是（收藏数据、下载文件、Preference开关等）：
        Q3: 前置条件可在App内创建吗？
          → 是 → 创建/复用 setup_intent → dependent_intents
          → 否 → blocked_intents
      → 否（播放状态、选中状态、当前页面上下文等）：
        → 前置步骤内嵌在 steps 中 → independent_intents

    Q4: 前置条件是持久化配置（Preference开关等）吗？
      → 是 → setup_intent (setup_type=config) → dependent_intents
      → 否 → 检查Q2（可能是非持久化状态）
```

## Per-Domain 自检（生成后立即执行）

□ 功能清单的每条叶路径都有对应意图吗？
□ 有离散选项的控件（源码中 ListPreference 有 entries/entryValues），每个可选值都有对应意图吗？
□ **枚举计数校验**：列出该域每个 ListPreference 的功能清单路径数和实际意图数，有差异的必须补回
□ 有上下文菜单/长按菜单的控件，每个菜单操作项都有对应意图吗？
□ 有 Dialog/弹窗的控件，每个按钮都有对应意图吗？
□ 同一控件在多个页面中出现时，每个页面都有独立的意图吗？
□ 意图数 + blocked数 >= 功能清单叶路径数吗？
□ 每条意图都以"在当前应用内，"开头吗？
□ 每条意图都包含完整的首页导航链吗？（逐跳验证：每对相邻页面在源码中有导航边）
□ 有意图使用了"进入XX页面"吗？
□ 有意图只有 1 步吗？
□ 有意图的操作步骤和其他意图完全重复吗？
□ 同一控件名称一致吗？（以源码为准）
□ 有意图包含"等待XX"、"假设已XX"吗？
□ 有意图缺少"预期结果"吗？
□ 有非点击操作（长按/滑动/拖拽）的意图，其操作类型与源码中该控件的事件处理代码匹配吗？
□ 每个操作步骤的目标控件，在执行到该步骤时是否在屏幕上可见、可交互？不可达的控件是否都包含了前置步骤？
□ 条件可见控件是否正确分流？（持久化配置 → setup_intent+dependent；非持久化状态 → independent 内嵌）
□ 长按操作触发的交互模式是否与源码一致？（上下文菜单 vs 多选模式 ActionMode）
□ dependent_intent 的 steps 是否不重复 setup_intent 中已做的前置步骤？
□ setup_intent 是否遵守 3 条强约束（源码验证、唯一标识定位、创建后验证）？
□ 需要外部数据的功能点是否已归入 blocked_intents 并记录原因？
□ JSON 结构是否完整？（4 个数组都存在，每条意图有 id/domain/feature_path/steps，dependent 有 depends_on_setup，setup 有 setup_type）
□ 每个 setup_intent 是否有至少 1 个 dependent_intent 的 depends_on_setup 引用它？（无 dependent 的 setup 是孤儿意图，应删除或将其功能归入 independent/blocked）
□ depends_on_setup 中的占位符格式是否正确？（必须为 `SET_placeholder_序号` 格式，禁止 `SET_queue_data`/`SET_placeholder_podcast` 等变体）

⛔ **强制输出格式**：
`[自检 {domain_name}] 叶路径覆盖: N/K ✅ / 枚举覆盖: ✅ / 菜单项覆盖: ✅ / 弹窗按钮覆盖: ✅ / 交叉引用覆盖: ✅ / 前缀格式: ✅ / 导航链完整: ✅ / 步骤: ✅ / 进入页面: ✅ / 重复: ✅ / 呍名一致: ✅ / 不可执行: ✅ / 缺预期: ✅ / 交互匹配: ✅ / 条件分流: ✅ / 交互模式: ✅ / 不重复setup: ✅ / setup强约束: ✅ / 外部依赖: ✅ / setup有dependent: ✅ / 占位符格式: ✅ / JSON结构: ✅`

## 门控检查（生成前）

□ **功能清单是否存在且非空**：该域的 Markdown 表格是否已从 feature_checklist.md 中提取？若不存在或为空，该域跳过不生成意图
□ **源码文件是否可访问**：该域的源码文件列表是否有效？

⛔ **强制输出**：`[门控 {domain_name}] 功能清单存在: ✅ / 源码可访问: ✅`

## 操作类型-布局交互映射

同一控件名在不同页面可能用不同 layout 实现，交互能力不同。必须以目标页面的**源码**为准。

| 布局类别 | 典型场景 | 支持的交互 | 通常不支持 |
|---------|---------|-----------|-----------|
| **紧凑/横向 item** | 首页横向列表、推荐卡片 | 单击 | 长按、拖拽、多选 |
| **完整列表 item** | 全部列表页、搜索结果页 | 单击、长按（上下文菜单/多选） | — |
| **详情页自有布局** | 内容详情页 | 单击、滑动 | 长按、多选 |
| **导航控件**（Tab/BottomNav） | 页面切换 | 单击切换 | — |
| **工具栏菜单项** | Toolbar/ActionBar | 单击 | 长按 |
| **浮动操作按钮** | FAB | 单击 | — |

判断方法：定位目标页面 → 读源码 XML layout / Compose → 确认 layout 类型 → 核对事件处理代码。

## 已知坑点（Confirmed）

> ⚠️ 本区域为静态快照，仅供初始上下文参考。实际由 retrospect 自动维护的权威版本在 `intent-quality-checklist/SKILL.md` 的 `## 已知坑点（Confirmed）` 区域。
> `intent-quality-checklist` 已预加载到上下文中，Agent 在 Step 0 确认其中的 Confirmed 区域获取最新坑点。

## 输出格式

### JSON 格式（替换 txt）

输出文件：`<输出目录>/source_analysis/test_intents.json`

```json
{
  "app_package_name": "org.videolan.vlc",
  "statistics": {
    "total": 120,
    "independent": 80,
    "setup": 5,
    "dependent": 30,
    "blocked": 5,
    "function_points": 71
  },
  "independent_intents": [
    {
      "id": "INT001",
      "domain": "Settings",
      "feature_path": "Settings > Video > Always use fast seek",
      "source_file": "app/src/main/res/xml/preferences.xml",
      "raw_identifier": "always_use_fast_seek",
      "steps": "在当前应用内，点击底部导航栏的'More'，点击'Settings'，点击'Video'，点击'Always use fast seek'复选框，预期结果'Always use fast seek'复选框状态翻转"
    }
  ],
  "setup_intents": [
    {
      "id": "SET001",
      "description": "收藏一个条目",
      "source_file": "app/src/main/java/org/videolan/vlc/audio/AudioListFragment.java",
      "raw_identifier": "R.id.action_add_to_playlist",
      "steps": "在当前应用内，点击底部导航栏的Audio，长按一个音频条目，点击添加到收藏，确认收藏列表中显示该条目",
      "setup_type": "data"
    }
  ],
  "dependent_intents": [
    {
      "id": "INT050",
      "domain": "Favorites",
      "feature_path": "Favorites > Cancel favorite",
      "source_file": "app/src/main/java/org/videolan/vlc/audio/AudioListFragment.java",
      "raw_identifier": "R.id.action_remove_from_playlist",
      "depends_on_setup": ["SET001"],
      "steps": "在当前应用内，点击底部导航栏的收藏，长按一个收藏条目，点击取消收藏，预期结果该条目从收藏列表中消失",
      "destructive": true
    }
  ],
  "blocked_intents": [
    {
      "id": "BLK001",
      "feature_path": "App > Receive external intent",
      "source_file": "",
      "raw_identifier": "",
      "reason": "external_intent: 被动接收的外部调用入口，App内无UI控件触发"
    }
  ]
}
```

**字段说明**：

| 数组 | 字段 | 说明 |
|------|------|------|
| **independent_intents** | `id` | 意图唯一编号（INTxxx） |
| | `domain` | 所属 L1 域名 |
| | `feature_path` | 功能清单层级路径，用于回溯 |
| | `source_file` | **必填**。源码相对路径（从功能清单"源码位置"列提取），用于定位源码文件 |
| | `raw_identifier` | **必填**。源码控件标识符（从功能清单"控件标识符"列提取），用于在源码文件中搜索定位到具体行 |
| | `path_trace` | **必填**。从 L1 到当前叶节点的完整路径溯源数组（从 path_trace.json 按 feature_path 匹配），格式见下方说明 |
| | `steps` | **必须是 string 类型**。从首页开始的完整操作步骤文本，以"在当前应用内，"开头，以"预期结果[...]"结尾。禁止使用数组格式（如 `["步骤1", "步骤2"]`），所有步骤必须合并为一个用逗号分隔的字符串（如 `"在当前应用内，点击XX，点击YY，预期结果ZZ"`） |
| **setup_intents** | `id` | Setup 唯一编号（SETxxx） |
| | `description` | 人可读描述（这个 setup 做了什么） |
| | `source_file` | **必填**。源码相对路径（从功能清单"源码位置"列提取） |
| | `raw_identifier` | **必填**。源码控件标识符（从功能清单"控件标识符"列提取） |
| | `path_trace` | **必填**。从 L1 到当前叶节点的完整路径溯源数组 |
| | `steps` | **必须是 string 类型**。从首页开始的完整前置条件建立步骤，包含创建+验证。禁止使用数组格式，所有步骤必须合并为一个用逗号分隔的字符串 |
| | `setup_type` | `data`=数据预置（创建测试数据）；`config`=配置状态设置（开启开关等）；`data_and_config`=同时需要数据和配置 |
| **dependent_intents** | `id` | 意图唯一编号（INTxxx） |
| | `domain` | 所属 L1 域名 |
| | `feature_path` | 功能清单层级路径 |
| | `source_file` | **必填**。源码相对路径（从功能清单"源码位置"列提取） |
| | `raw_identifier` | **必填**。源码控件标识符（从功能清单"控件标识符"列提取） |
| | `path_trace` | **必填**。从 L1 到当前叶节点的完整路径溯源数组 |
| | `depends_on_setup` | **必须是 array 类型**。依赖的 setup_intent 占位符数组（格式为 `SET_placeholder_序号`），编排层合并时替换为实际 setup id。可依赖多个 setup。禁止使用字符串格式（如 `"SET001"` 必须写成 `["SET001"]`） |
| | `steps` | **必须是 string 类型**。从首页开始的完整导航+操作步骤，不重复 setup 中已做的前置步骤。禁止使用数组格式 |
| | `destructive` | 是否销毁 setup 建立的持久化数据。true 排同组最后执行。默认 false |
| **blocked_intents** | `id` | Blocked 唯一编号（BLKxxx） |
| | `feature_path` | 功能清单层级路径 |
| | `source_file` | 源码相对路径（可为空，blocked 意图可能无对应源码） |
| | `raw_identifier` | 源码控件标识符（可为空） |
| | `path_trace` | 路径溯源数组（可为空，blocked 意图可能无完整路径） |
| | `reason` | 无法执行的原因。`external_intent`=被动接收的外部调用入口；`external_dependency`=需要外部系统提供数据；`no_visual_result`=无法写出可视觉验证的预期结果 |

**path_trace 格式说明**：

path_trace 是数组，记录从 L1 域到当前叶节点的完整路径，每个元素包含该层级的层级、名称和涉及的源码文件：

```json
"path_trace": [
  {"level": "L1", "name": "PPT创作", "source_files": ["app/.../MainActivity.kt", "app/.../nav_graph.xml"]},
  {"level": "L2", "name": "输入主题", "source_files": ["app/.../fragment_home.xml", "app/.../HomeFragment.kt"]},
  {"level": "L3", "name": "粘贴", "source_files": ["app/.../HomeLongTxtFragment.kt"]}
]
```

- 从 `<output_dir>/source_analysis/path_trace.json` 读取，按 `feature_path` 匹配（注意 path_trace.json 的 key 用 ` > ` 分隔，intent 的 feature_path 也用 ` > ` 分隔）
- **不去重**：同一文件可在多个层级的 source_files 中出现
- blocked_intents 的 path_trace 可为空数组 `[]`

**格式规则**：
- **source_file 和 raw_identifier 是必填字段**（blocked_intents 可为空）。从功能清单 Markdown 表格的"源码位置"和"控件标识符"列直接复制，禁止自行编造。错误示例：`"source_file": "HomeFragment.kt"` ❌（只写了文件名）。正确示例：`"source_file": "app/src/main/java/com/aippt/fragment/HomeFragment.kt"` ✅（完整相对路径）
- **steps 字段类型必须是 string**（禁止 array）。所有操作步骤合并为一个逗号分隔的字符串，不得拆为数组。错误示例：`"steps": ["步骤1", "步骤2"]` ❌。正确示例：`"steps": "在当前应用内，点击XX，点击YY，预期结果ZZ"` ✅
- **depends_on_setup 字段类型必须是 array**（禁止 string）。即使只依赖一个 setup，也必须写成数组。错误示例：`"depends_on_setup": "SET001"` ❌。正确示例：`"depends_on_setup": ["SET001"]` ✅
- 每个 steps 字段以"在当前应用内，"开头，以"预期结果[...]"结尾（setup_intents 的 steps 以验证步骤结尾）
- dependent_intent 的 steps **不包含** setup_intent 中已做的数据创建/配置设置步骤，只写导航+操作+预期结果
- setup_intent 的 steps 必须包含**创建后验证**步骤确认前置条件建立成功
- 第一个域覆盖写入，后续域追加写入（追加到对应数组）
- 全局 id 由编排层统一分配（各域 Agent 返回时可不带 id，编排层合并时分配）

### 前置条件处理：按持久化特性分流

前置条件**不作为独立字段**，也不写成状态描述（如"有剧集正在播放时"），而是按持久化特性分流处理：

| 前置条件类型 | 持久化 | 处理方式 | 正例 | 反例 |
|------------|--------|---------|------|------|
| 需要播放状态 | 非持久化 | 内嵌在 steps | "在当前应用内，点击播放按钮，点击快退按钮，预期结果..." | ❌ "有剧集正在播放时，点击快退按钮" |
| 需要收藏数据 | 持久化 | setup + dependent | setup: "在当前应用内，长按条目，点击添加到收藏，确认收藏成功" → dependent: "在当前应用内，点击收藏Tab，长按条目，点击取消收藏，预期结果..." | ❌ 每条 dependent 都重复"长按条目，点击添加到收藏" |
| 需要配置开关 | 持久化 | setup + dependent | setup: "在当前应用内，点击设置，点击某开关，预期结果开关变为开启" → dependent: "在当前应用内，点击Browse，长按文件，点击某菜单项，预期结果..." | ❌ 每条 dependent 都重复"点击设置，点击某开关" |
| 无需前置条件 | — | independent | "在当前应用内，点击底部导航栏的收件箱" | — |

**核心原则**：
- 每个前置步骤都是**具体的 UI 操作**（点击/长按/拖动），在源码中有对应控件
- 持久化前置只做一次（setup_intent），非持久化前置每条内嵌
- 不要过拟合：前置操作用最简路径
- dependent_intent 之间仍然独立可执行（每条包含完整导航链，只是不重复 setup 的前置步骤）

## 运行时必读文件

⚠️ **feature-intent-generator 已在 skills 中预加载 `intent-quality-checklist`**，Step 0 必须确认其中的 `## 已知坑点（Confirmed）` 区域。该区域由 retrospect 自动维护，内容会随每轮回顾增长。