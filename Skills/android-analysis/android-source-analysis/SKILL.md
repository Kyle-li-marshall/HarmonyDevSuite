---
name: android-source-analysis
title: Android 源码分析方法论（内部知识库）
description: "⚠️ 方法论知识库，非执行入口。仅供 sub-agent（analyze-android-app / validate-hierarchy）预加载作为推导规则参考，禁止直接调用。执行流程（Phase 调度、并行策略、脚本调用、完成性检查）由编排层 feature-checklist-gen 或 a2h-e2e-test 定义。用户说"生成功能清单""生成功能树""从源码分析"时，必须使用 feature-checklist-gen。"
allow_delegation: false
---

## 技能核心定位

本 Skill 是一套 **功能树推导方法论**，教你（LLM）如何阅读和理解 Android 源代码，通过语义推理自主构建 L1-L6 多层级功能树骨架。

## 输出路径约束（⚠️ 执行前必须确认）

**硬性规则**：源码目录和输出目录必须严格分离，所有输出必须存放在 `test_pipeline_outputs/source_analysis/` 目录中。

| 输出文件 | 路径 |
|----------|------|
| L1域列表 | `<cwd>/test_pipeline_outputs/source_analysis/L1_domains.json` |
| 源码概览 | `<cwd>/test_pipeline_outputs/source_analysis/source_overview.json` |
| 跨引用映射 | `<cwd>/test_pipeline_outputs/source_analysis/cross_reference_map.json` |
| 域骨架 | `<cwd>/test_pipeline_outputs/source_analysis/domain_skeletons/<domain_name>.json` |

**⚠️ 执行前必做**：
1. **先确定 `<output_dir>` 路径**，再开始任何操作。不要在推导过程中随意选择输出路径。
2. **源码目录 ≠ 输出目录**。源码目录是只读的（只读取源码文件），输出目录是写入的（所有产出文件写入此处）。禁止在源码目录内创建任何文件或子目录。
3. 独立调用时，`<output_dir>` = `<cwd>/test_pipeline_outputs/source_analysis/`。被编排层调用时，使用编排层传入的 `<输出目录>/source_analysis/` 路径。
4. 所有中间产物（source_index.json、strings_catalog.json 等）也写入 `<output_dir>`，不写入源码目录。

**你（LLM）是核心推理引擎**，不是脚本执行器。你的任务是：
1. 阅读 Android 源代码架构文件，理解 App 的导航结构和功能组织
2. 基于方法论推导 L1→L2→L3→... 层级关系
3. 将推导结果组织为结构化功能树骨架（JSON）
4. 调用辅助工具输出中间产物

**脚本只是你的助手**，处理纯机械性任务（如写 Excel 格式、生成索引），不做任何智能决策。

> ⚠️ 本 Skill 是方法论参考，不定义执行流程。执行流程（Phase 调度、并行策略、脚本调用、完成性检查）由编排层（`feature-checklist-gen` / `a2h-e2e-test`）定义。

**关键原则：**
- 先理解全局再深入细节，不要一次性读完所有文件
- 每个 L1 域独立展开，减少上下文混淆
- 功能描述用名词/简短描述，不用"点击XX→进入YY"的操作链描述
- 源代码远比 spec 文件大，必须使用定向读取策略

---

## 上下文管理原则

### 核心问题
Android 源代码文件数量远多于 spec 文件（约 60 倍），如果一次读完所有文件会撑爆上下文，导致最终输出失败。

### 上下文管理策略
1. **定向读取策略**：优先阅读架构级文件和结构化资源（Manifest/导航类/Preference XML/strings.xml），对实现细节类文件快速跳过
2. **中间产物落盘**：Phase 3完成后，必须将骨架文件写入 domain_skeletons/*.json
3. **文件重建而非上下文重建**：后续 Agent 从文件读取骨架和注册表而非依赖上下文记忆
4. **按需深入**：先读文件开头判断信息密度，再决定是否深入阅读
5. **source_index.json辅助**：利用预扫描生成的索引文件定位关键文件，避免盲目 Glob 扫描

### 读取预算管理

| Phase | 预估文件数 | 读取策略 |
|-------|----------|---------|
| Phase 1 | ~15-50 | (由 analyze-android-app Agent 负责) 只读架构级文件(manifest/navigation/module config/strings.xml) |
| Phase 2 | ~5-10 | (由 analyze-android-app Agent 负责) 只读 L1 相关导航文件（导航映射/底部导航/主Activity） |
| Phase 3 | ~25-80 | (由 analyze-android-app Agent 负责) 逐域读取，每域5-8文件，完成后立即写骨架JSON释放上下文 |
| Phase 4 | ~85 | (由 extract-deep-features Agent 负责，独立上下文窗口) |

---

## 一、Android 源代码文件体系理解

### 1.1 目录结构

```
android_app_root/
├── settings.gradle                   # ⭐ 模块列表，App架构边界
├── app/
│   └── src/main/
│       ├── AndroidManifest.xml       # ⭐ Activities/Services/permissions
│       ├── java/<package>/
│       │   ├── activity/             # ⭐ Activity类（屏幕入口）
│       │   ├── ui/screen/            # ⭐ Fragment类（页面组件）
│       │   │   ├── drawer/           # ⭐ 导航抽屉+底部导航（类型A App常见）
│       │   │   │   ├── *Navigation*.java  # ⭐ 核心导航映射文件（命名因App不同）
│       │   │   │   ├── *BottomNav*.java   # ⭐ 底部导航+溢出逻辑（类型A App）
│       │   │   │   └── NavDrawerFragment.java # 侧边抽屉（DrawerLayout型App）
│       │   │   ├── home/             # ⭐ 首页（含嵌入式区块/Section子类）
│       │   │   ├── feed/             # 内容相关Fragment（示例：订阅/消息）
│       │   │   ├── episodes/         # 列表相关Fragment（示例：剧集/条目）
│       │   │   └ ...
│       │   ├── ui/swipeactions/      # ⭐ 滑动操作实现
│       │   └── actionbutton/         # ⭐ ActionButton实现
│       └── res/
│           ├── menu/                 # ⭐ 菜单XML（操作入口点）
│           ├── xml/                  # ⭐ Preference XML（设置项）
│           ├── layout/               # 布局XML（辅助理解结构）
│           └── values/
│               └ strings.xml         # ⭐ 用户可见标签
├── model/                            # ⭐ 核心数据模型（enum类）
├── event/                            # ⭐ EventBus事件类
├── storage/preferences/              # ⭐ UserPreferences.java
├── ui/preferences/                   # ⭐ 设置界面
├── ui/i18n/                          # ⭐ strings.xml集中存放
└ ...
```

**⭐ = 推导功能树的核心数据源**，必须优先阅读。

### 1.2 Android 架构关键文件

| 文件 | 作用 | 功能树推导用途 |
|------|------|--------------|
| `settings.gradle` / `settings.gradle.kts` | 模块列表 | 模块边界→L1-L2域辅助判断 |
| `AndroidManifest.xml` | 所有Activity/Service声明 | Activity列表→导航入口映射，LAUNCHER Activity识别 |
| `*Navigation*` / `*Nav*` 类 | 导航映射（如存在） | L1推导数据源之一：fragment标签→语义名映射 |
| `*BottomNav*` / `BottomNavigationView` | 底部导航菜单 | 底部导航可见项+溢出项识别 |
| 主 Activity 类（含 LAUNCHER） | 主导航容器 | 导航模式识别（Tab/Drawer/ViewPager/Compose） |
| `strings.xml` | 所有用户可见字符串 | 语义名称查找表 |
| `res/menu/*.xml` | 各页面菜单定义 | 操作入口点（如存在） |
| `res/xml/preferences_*.xml` | Preference设置界面 | 配置功能 |
| `onCreateOptionsMenu` 代码 | 编程式菜单定义 | 操作入口点（当 menu XML 为 0 时是主要来源） |
| `onCreateContextMenu` 代码 | 上下文菜单定义 | 长按操作入口 |

### 1.3 Android 导航入口推导

Android App 的导航结构通过以下源代码表达：

| 导航概念 | Android 源码数据源 |
|---------|-----------------|
| 一级导航入口 | 根据 App 类型不同：BottomNavigationView 可见项 / DrawerLayout NavigationView 项 / ViewPager TabLayout / Compose NavHost 顶层 destination / 独立 LAUNCHER Activity |
| 导航溢出菜单 | BottomNavigation maxItems 溢出逻辑（如存在）/ showAsAction="never" 的 menu item / onCreateOptionsMenu 中的编程式溢出项 |
| 操作入口点 | `res/menu/*.xml` menu items + `onCreateOptionsMenu` 编程式菜单（showAsAction属性区分可见vs溢出） |
| 上下文操作 | `onCreateContextMenu` 长按菜单项 |
| Fragment标识 | Fragment类中的 TAG 常量定义 |
| 子页面导航关系 | Fragment类中的 fragment transaction / Intent startActivity |
| 配置/偏好功能 | `res/xml/preferences_*.xml` + `UserPreferences.java` + enum类 + event类 |
| 导航模式推断 | 通过Fragment类结构推断（ViewPager→Tab导航, DrawerLayout→侧边导航等） |
| 底部弹出面板 | BottomSheetBehavior引用 |

### 1.3.1 从候选L1到最终L1的决策流程

Android源码中的L1候选提取规则：

**数据源映射**（适用于类型A Tab/Drawer导航型 App）：从导航映射文件（如 NavigationNames.java、NavGraph XML、NavigationView menu 等）读取所有 fragment tag → label 映射，从底部导航文件（如 BottomNavigation.java、bottom_nav_menu.xml 等）读取可见底部导航项和溢出项。这些是 L1 域的核心候选。**类型B/C/D App 不执行此步骤，直接跳到步骤A。**

```
步骤0：溢出菜单检测（**仅适用于类型A Tab/Drawer导航型 App**，类型B/C/D 跳过此步骤）
  读取底部导航文件的导航构建方法，检查是否有 maxItems 限制
  和溢出菜单构建逻辑（当导航项数超过maxItems时，多出的项放入"更多"弹出菜单）。
  ├── 如果检测到溢出菜单结构：
  │   ├── 溢出容器本身 → 作为一个独立的L1（命名取自溢出菜单语义，如"更多"）
  │   ├── 溢出菜单中的items → 先统一降为L2候选，归属到溢出容器L1下
  │   │
  │   │   **双重入口路径处理原则（步骤0b）**：对溢出菜单中降为L2候选的每个条目，如果该溢出项
  在App导航架构中有第二入口路径（如首页嵌入式Section区块），**不提升为独立L1**。
  双重入口路径通过**跨引用机制**处理——在枢纽页（如首页）下创建跨引用L2节点，
  其子树复制被引用域的完整骨架。这样既保留溢出项作为L2归属溢出容器的主导航路径，
  又通过跨引用完整表达第二入口路径的功能内容。

  **双重入口路径不应触发L1提升的原因**：
  (1) 用户的**主要导航路径**是通过溢出菜单到达这些功能——溢出菜单是第一入口
  (2) 首页嵌入式区块是**便捷性设计**，提供快速预览但不改变功能的域归属
  (3) 将溢出项提升为L1会破坏溢出容器的聚合完整性，导致导航结构偏离用户实际体验
  (4) 跨引用机制已经能完整表达双重入口路径的功能内容，无需L1提升

  **数据源验证**：检测到双重入口路径时，仍需读取该溢出项对应的Fragment类，
  检查其导航行为，但这用于**跨引用子树深度匹配**而非L1提升判定。

  ⛔⛔ **配置域铁律（步骤0c）**：如果一个溢出项对应的Fragment类是
  PreferenceFragment或其主要功能是展示偏好配置项，则该溢出项是**配置域**——
  配置域**禁止提升为独立L1**（步骤0d铁律优先），跨引用也仅展示配置入口而非完整配置子树。
  **配置域必须保持为L2归属溢出容器**，即使其包含3+个独立子配置页面，也受步骤0d铁律约束。

  **溢出容器聚合完整性铁律（步骤0d）**：溢出菜单项**必须保持为L2归属溢出容器，禁止提升为独立L1**。
  溢出容器的逻辑完整性依赖于其聚合的溢出项数量。提升任何溢出项会：
  (1) 破坏溢出容器的聚合完整性——容器变为仅剩少量项的空壳
  (2) 违反用户导航路径——用户的实际路径是通过溢出菜单到达这些功能
  (3) 导致L1域数量膨胀——超出结构性公式上限
  **没有任何例外**：即使溢出项功能独立、非配置域、有双重入口路径，也必须保持为L2归属溢出容器。双重入口路径通过跨引用机制处理。

  **目的驱动资格测试（步骤0e）**：**适用于所有L1候选——底部导航可见Tab和溢出菜单项**。
  每个L1候选必须通过目的驱动资格测试才能成为独立L1：

  测试问题（3项全通过=目的驱动型，任何一项不通过=浏览型）：
  (1) 该导航项是否有独特操作逻辑？（独特操作 = 不在其他列表视图中出现的操作类型，
      如拖拽排序、特定工作流操作）
  (2) 该导航项是否有独特数据来源？（独特数据 = 用户主动创建/筛选的专有数据集，
      而非同一数据源的不同视图/筛选）
  (3) 该导航项是否服务于特定功能流程？（特定流程 = 有开始→执行→完成的操作链，
      而非单纯浏览查看）

  测试结果判定：
  ├── 目的驱动型（3项全通过）→ 对于底部导航可见Tab：可作为独立L1候选
  │                          → 对于溢出菜单项：仍必须为L2归属溢出容器（步骤0d铁律优先）
  └── 浏览型（任一项不通过）→ 不作为独立L1
      → 对于底部导航可见Tab：降为L2，归属到首页枢纽域，创建跨引用节点
      → 对于溢出菜单项：保持为L2，归属溢出容器

  浏览型的典型特征（符合任一条即为浏览型）：
  - 对同一数据源的不同视图/筛选/排序
  - 操作围绕"更好地查看同一列表"（排序、筛选、搜索、批量操作）
  - 无独立操作工作流，所有操作是标准的列表项操作

  ├── 经0b/0c/0d/0e判定后的溢出项 → L2，归属溢出容器L1
  ├── 经0e判定为浏览型的可见底部Tab → 降为L2，归属首页枢纽域（创建跨引用）
  └── 经0e判定为目的驱动型的可见底部Tab → 保持候选L1，继续后续步骤A-D

步骤0-验证：L1数量结构性公式校验（步骤0完成后必须执行）

  L1数量上限结构性公式：
  L1_max = purpose_driven_visible_tabs + overflow_container(if_detected) + embedded_independent_elements

  计算方法：
  - purpose_driven_visible_tabs = 通过0e目的驱动资格测试的底部导航可见Tab数量
  - overflow_container = 1（如果检测到溢出菜单）或 0（未检测到）
  - embedded_independent_elements = 功能独立的嵌入式组件数量（如BottomSheet播放器）

  验证：如果实际 L1_count > L1_max → 存在错误提升的浏览型视图，必须降级为L2
  L1_max的具体数值取决于App的maxItems设置和导航结构复杂度——不应超过此公式上限。

  **L1数量过多是最常见的层级错误**——检查是否有浏览型视图被误提升为L1。
  │
  └── 如果未检测到溢出菜单 → 跳过此步骤

步骤A：读取候选L1对应的Fragment类
步骤B：检查该Fragment的导航行为：
  ├── 如果有多个fragment transaction/Intent startActivity跳转到子页面
  │   → 该页面是"容器页"，保持L1
  │   → 其子目标降为L2
  │
  ├── 如果无子页面导航（纯内容展示页）
  │   → 继续步骤C
  │
步骤C：反向检查——该候选L1是否被其他Fragment/Activity引用为子目标？
  ├── 如果是 → 降为L2，归属到引用它的页面下
  └── 如果不是 → 保持L1

步骤D：嵌入组件特殊处理
  ├── 功能独立（如完整播放器）→ 独立L1
  └── 辅助性嵌入（如工具栏）→ 归属宿主页面L2
```

### 1.3.2 容器页识别

Android App中的容器页类型：
- 主Activity（MainActivity）：底部Tab切换 → 可见Tab为L1，溢出项降为L2归属溢出容器
- 底部导航溢出容器（BottomNavigation overflow）：maxItems限制 + "更多"弹出菜单 → 溢出容器为L1
- ViewPager容器页：TabLayout + ViewPager → 各Tab为L2
- DrawerLayout容器页：侧边导航列表 → 各项为L2
- "更多/设置"类聚合页：PreferenceFragment或列出多个子设置项 → 子入口为L2

### 1.4 Android 导航模式

| Android 模式 | 层级策略 | 检测方法 |
|-------------|---------|---------|
| BottomNavigationView + Fragment切换 | 从可见项提取L1 | 查找BottomNavigationView类/布局XML引用 |
| DrawerLayout + NavDrawerFragment | drawer项→L2候选 | 查找DrawerLayout+NavigationView组合 |
| ViewPager + TabLayout | 子Tab→L2 | 查找TabLayout+ViewPager/ViewPager2 |
| Jetpack Navigation Component | nav_graph destination→L1/L2 | 查找`res/navigation/nav_graph*.xml` |
| Fragment transaction（子页面压栈） | L2+ | 代码中fragmentTransaction.replace/add调用 |
| Intent startActivity | 按目标页面层级 | 代码中startActivity(new Intent)调用 |
| BottomSheetBehavior | L3（弹出面板） | 查找BottomSheetBehavior引用 |
| PreferenceFragment | 配置域深层级 | 类继承PreferenceFragment/PreferenceFragmentCompat |
| Jetpack Compose NavHost | composable destination→L1/L2 | 查找@Composable+NavHost函数 |
| Dialog/AlertDialog | 功能点（非独立页面） | 查找AlertDialog.Builder/DialogFragment |

### 1.5 导航文件缺失时的 Fallback 策略

并非所有Android App都遵循相同的文件命名约定。当关键文件不存在时，使用以下降级链：

| 首选文件 | Fallback 1 | Fallback 2 | Fallback 3 |
|---------|-----------|-----------|-----------|
| `NavigationNames.java` | 搜索`*Navigation*.java`或`*Nav*.kt` | `AndroidManifest.xml`的activity声明 | 主Fragment类的TAG常量 |
| `BottomNavigation.java` | 搜索`*BottomNav*`或`*NavigationView*` | `res/menu/bottom_nav_menu.xml` | 主布局XML中的导航视图 |
| `HomeFragment.java` | 搜索`*Home*.java`/`*Main*.java` | 主Fragment类的子容器分析 | 跳过双入口路径检测 |
| `strings.xml` | 搜索`res/values/strings*.xml` | 从代码中R.string引用推断 | 使用类名CamelCase分词 |
| `settings.gradle` | `settings.gradle.kts` | 目录结构直接扫描 | 跳过模块边界验证 |

### 1.6 Jetpack Navigation Component 检测

现代Android App使用Jetpack Navigation Component而非传统的NavigationNames.java。检测步骤：

1. **Glob查找**：搜索`res/navigation/nav_graph*.xml`文件
2. **解析nav_graph.xml**：提取所有`<fragment>`、`<activity>` destination的id和label
3. **NavHostFragment识别**：查找主布局XML中的`NavHostFragment`或`navHostFragment`声明
4. **L1推导**：nav_graph中的顶级destination→L1候选，嵌套navigation graph→L2

### 1.7 DrawerLayout 导航检测

侧滑导航模式的检测步骤：

1. **布局XML检测**：查找包含`DrawerLayout`+`NavigationView`的主布局文件
2. **菜单文件读取**：NavigationView引用的`app:menu`属性指向的menu XML→L1条目
3. **HeaderView读取**：NavigationView的`app:headerLayout`→首页区块结构

### 1.8 Jetpack Compose 导航检测

声明式UI框架的导航检测：

1. **Compose标识**：Grep搜索`@Composable`注解和`NavHost`函数
2. **composable路由**：NavHost中的`composable("route")`调用→L1/L2映射
3. **导航图推断**：`NavGraphBuilder`的嵌套navigation→子域结构

---

## 二、L1 一级模块推导方法论

### 步骤1：识别 App 的导航模式

首先确定 App 属于哪种导航类型，然后按对应方法提取 L1 候选：

**类型A：Tab/Drawer 导航型**
- 检测方式：搜索 `BottomNavigationView`、`NavigationView`（DrawerLayout）、`TabLayout` + `ViewPager`
- L1 来源：底部导航可见项 / 侧滑菜单项 / Tab 页签
- 典型 App：地图类、社交类、电商类

**类型B：Activity 导航型**
- 检测方式：无 BottomNavigationView/DrawerLayout/ViewPager，有多个独立 Activity
- L1 来源：LAUNCHER Activity + 其他独立全屏 Activity（如设置、关于、搜索）
- 典型 App：工具类、词典类、简单应用

**类型C：混合型**
- 检测方式：Compose NavHost + 传统 Fragment/Activity 共存
- L1 来源：NavHost 顶层 destination + 独立 Activity
- 典型 App：现代 Kotlin 应用

**类型D：自定义导航型**
- 检测方式：以上均不存在，使用自定义控件（SurfaceView/TextureView 等）
- L1 来源：AndroidManifest 中的 LAUNCHER Activity + 独立功能 Activity
- 典型 App：相机类、游戏类、绘画类

读取以下文件建立导航全局认知：
1. `AndroidManifest.xml` — 识别 LAUNCHER Activity 和所有 Activity 声明
2. 主 Activity 类 — 导航容器逻辑（ViewPager/DrawerLayout/BottomNavigation/Compose NavHost）
3. `strings.xml` — 导航项的语义名称
4. `source_index.json` — 检查 UI 组件引用（drawer/bottom_sheet/view_pager/tab_layout 计数）

同时检查是否存在 Jetpack Navigation Component（Section 1.6）、DrawerLayout（Section 1.7）或 Compose 导航（Section 1.8）。

### 步骤2：提取候选L1

根据步骤1识别的导航类型：
- **类型A**：从 BottomNavigationView / NavigationView / TabLayout 提取可见导航项
- **类型B**：从 AndroidManifest 提取所有带 LAUNCHER 或独立功能的 Activity
- **类型C**：从 NavHost composable() 提取顶层 destination
- **类型D**：从 AndroidManifest 提取 LAUNCHER Activity

### 步骤3：对每个候选L1执行决策流程（见 1.3.1）

### 步骤4：名称推导

从 Android 源码推导语义名称的通用规则：
- 移除 `Fragment`、`Activity`、`Page`、`Component` 等后缀
- CamelCase → 空格分词（如 `AudioPlayerFragment` → "Audio Player"）
- R.string.xxx → 在 strings.xml 中查找对应的用户可见标签
- 参考导航组件的 label/title 映射做语义校准
- **保持英文**或**翻译为中文**均可，保持一致性即可

### 步骤5：溢出菜单识别

检查每个页面是否存在溢出菜单：
- XML 声明式：搜索 `showAsAction="never"` 的 menu item → 创建"更多"中间节点
- 编程式：搜索 `onCreateOptionsMenu` 中的 `menu.add()` 调用 → 创建"更多"中间节点
- 两者都没有 → 该页面无溢出菜单

### 步骤6：模块边界交叉验证

读取 settings.gradle 获取模块列表，与L1候选进行语义交叉验证。模块边界提供辅助验证信号，但不作为L1推导的主要依据。

### L1数量合理性检查

L1 域数量应与源码中独立全屏页面数一致。如果远超预期，检查是否有子页面被误提升为顶级域。

### 输出

将L1域列表写入 `<output_dir>/L1_domains.json`：
```json
{
  "l1_domains": [
    {"name": "首页", "tag": "导航入口标识", "rationale": "底部导航可见Tab/独立Activity/NavHost destination"},
    {"name": "更多", "tag": "overflow", "rationale": "溢出菜单容器（仅类型A App）"}
  ]
}
```

同时将源码概览写入 `<output_dir>/source_overview.json`。

---

## 三、L2-L4 层级展开方法论

**核心原则**：功能树的层级必须反映用户**导航路径**，而非功能域的逻辑归类。L2 = 用户从L1导航入口到达的子页面/子Tab，L3 = 子页面内的功能区域或操作入口。

### 对每个 L1，找对应的 Fragment 类

L1的 Fragment 类名 → 在源码中找到对应的类文件。

### 从 Fragment 类推导 L2

1. **ViewPager + TabLayout**：Fragment 中的 ViewPager + TabLayout → 各Tab为L2
2. **Fragment transaction 子页面跳转**：Fragment 代码中的 `fragmentTransaction.replace()` / `fragmentTransaction.add()` → 目标Fragment为L2
3. **Intent startActivity 子Activity跳转**：`startActivity(new Intent(...))` → 目标Activity为L2
4. **首页/枢纽页嵌入式区块**：如果首页有嵌入式区块（如 HomeSection 子类、RecyclerView section、Compose 列表区块），各区块为首页的L2跨引用节点

**L2命名强制规则**：L2节点命名必须使用导航映射中的语义名称（通过 strings_catalog.json 查找 R.string 值），禁止使用 Fragment 类名或 Section 类名。
- 如果导航映射文件（NavigationNames.java / NavGraph XML / NavigationView menu 等）中有 fragment tag → label 映射 → L2名称 = strings.xml 中该 label 的语义名
- 如果没有导航映射 → 使用 strings.xml 中该 Fragment 对应页面的标题栏标题或 TabLayout tab text
- 禁止用代码内部标识（如 "Recent items"、"All entries"）代替导航标签（如 "收藏"、"消息"）

### 从 menu XML 推导 L3-L4

每个 L1/L2 Fragment 对应的 `res/menu/*.xml` 文件是**操作入口点的主要数据源**：
- `showAsAction="always"` 或 `showAsAction="ifRoom"` → 可见操作按钮 → L4主操作
- `showAsAction="never"` → 溢出菜单项 → 必须经过"更多"中间层
- menu group（orderInCategory属性分组）→ 操作分组
- menu item 的 title（来自 R.string）→ 在 strings.xml 中查找语义标签

### 交叉引用展开（首页/枢纽页嵌入式区块）

对首页/枢纽页中的每个嵌入式区块（HomeSection 子类 / RecyclerView section / Compose 区块等）：
- 识别其链接的目标 L1 域
- 在首页 L1 下创建跨引用 L2 节点
- **深度对等原则**：跨引用子树深度 = 对应独立域子树深度
- **跨引用L2命名强制规则**：跨引用L2节点必须使用被引用域的导航语义名称（通过 strings_catalog.json 查表获取 R.string 值），禁止使用区块类名或代码内部标识符。例如：如果枢纽页的一个嵌入式区块链接到 MyItemsFragment，且导航映射中 MyItems 的 label 为 R.string.my_items_label（值="我的项目"），则跨引用L2名称必须为"我的项目"，而非"Recent items"或其他区块类名
- **跨引用子树完整展开**：禁止只创建浅层L2节点而不展开深层子树

### 域内溢出菜单检测与展开

每个 L1 域的 Fragment 对应的 menu XML 文件中，`showAsAction="never"` 的项是域内溢出操作：
- 溢出菜单创建为该域下的 L2 或 L3 子节点，命名"更多"
- 菜单中的每个操作项作为溢出节点的子节点
- **层级路径模板**：操作入口 → 具体值（禁止冗余中间容器层）
- **禁止扁平挂载**：所有 showAsAction="never" 的菜单项禁止直接挂在域L1/L2下，必须经过溢出菜单中间层

### 页面级工具栏溢出菜单层级模式

Android 中每个 Fragment/Activity 页面都有工具栏（Toolbar/ActionBar），工具栏菜单分为可见操作和溢出操作。`showAsAction="never"` 的菜单项在用户点击工具栏"⋮"图标后弹出，形成页面内的一条导航路径。

**核心规则**：工具栏溢出菜单项必须通过"更多"中间节点挂载，禁止直接扁平挂载到页面节点下。

**层级模板**（根据页面在树中的深度位置选择）：

```
模板A：L1域直接包含的页面（页面本身是L2）
域 > 页面 > 更多 > 溧出操作 > 操作参数 > 参数值

模板B：L1域直接包含的操作区（操作区本身是L2）
域 > 操作区 > 更多 > 溧出操作

模板C：嵌套子页面中的溢出菜单
域 > 父页面 > 子页面 > 更多 > 溧出操作

模板D：详情页中的溢出菜单
域 > 列表视图 > 详情入口 > 更多 > 溧出操作
```

**判定方法**：读取页面对应 menu XML，统计 `showAsAction` 属性值：
- `always` 或 `ifRoom` → 页面可见操作，直接作为页面子节点
- `never` → 溧出操作，必须先创建"更多"中间节点，再作为"更多"的子节点

**结构验证规则**：如果页面节点下出现 showAsAction="never" 的菜单操作直接挂载（无"更多"中间层），则层级结构错误，必须重组为通过"更多"中间节点挂载。

**溢出菜单内容分类**：溢出菜单中的操作项按功能语义分组（以下为常见类别，非穷举）：
- 排序类 → 创建"排序"子节点，排序方式作为L5
- 筛选类 → 创建"筛选"子节点，筛选条件作为L5
- 刷新/清理类 → 直接作为操作节点
- 配置类 → 创建配置项子节点
- 其他类（导出/分享/编辑/导航跳转等）→ 按语义归类为独立操作或分组

**每个页面都必须执行溢出菜单检测**：即使页面只有少量 `showAsAction="never"` 项，也必须创建"更多"中间节点。当溢出菜单只有一个操作项时，"更多"节点下直接挂载该操作即可。

### 详情页溢出菜单层级模式

列表类页面中，列表条目→详情视图→详情页溢出菜单的层级结构：
```
域(L1) > 列表视图(L2) > 详情入口(L3) > 更多(L4) > 溢出操作(L5)
域(L1) > 列表视图(L2) > 详情入口(L3) > 主操作(L4)
```

### 功能导航入口命名原则

L2-L3节点必须命名为**用户看到并点击的功能导航入口**：

| 正确（功能导航入口） | 错误（结构性容器） |
|---------------------|---------------------|
| 更多 | XX页 |
| 搜索 | XX操作 |
| 排序 | XX管理 |

判断标准：去掉后缀后仍表达同一功能 → 去掉后缀。

### PreferenceCategory 扁平化原则

在骨架生成阶段（Phase 3），当读取 Preference XML 构建设置子页面骨架时：

**PreferenceCategory 不应成为骨架中的中间层级节点**。PreferenceCategory 是同一设置页面内的视觉分组标签，用户在同一页面内滚动即可看到所有分组，无需额外点击导航进入某个分组。因此：
- PreferenceCategory title **不创建为骨架节点** — 其下的 Preference 项直接挂载到设置子页面节点下
- Preference 项按 PreferenceCategory 的视觉顺序排列即可，但不插入 PreferenceCategory 作为中间层级
- **唯一例外**：当 PreferenceCategory 包含嵌套 PreferenceScreen（用户需要点击进入独立子页面）时，该 PreferenceScreen 入口才应成为骨架中的中间节点

**典型错误模式**：
- 错误：设置 > 网络配置 > 网络连接(PreferenceCategory) > 自动重连(SwitchPreference)
- 正确：设置 > 网络配置 > 自动重连

### 上下文操作扁平化原则

在骨架生成阶段，列表条目的上下文操作（context menu / 长按弹出菜单）不应创建为独立的中间容器节点：

- "XX context menu"/"XX操作"/"XX actions"/"列表项"/"条目列表"/"item list" 等操作分组包裹节点**不应出现在骨架中** — 操作项直接挂载到其宿主页面节点下
- 上下文操作是同一页面内通过长按/右键等触发的操作，用户不需要先"进入操作菜单"或"进入列表项"再选择操作
- 操作项按功能语义归类为子节点（如"更多"下的排序/筛选等），但不创建"操作菜单"包裹层

**典型错误模式**：
- 错误：项目列表 > 上下文菜单 > 标记完成 / 移除 / 导出
- 错误：收件箱 > 列表项 > 跳过剧集 / 标记为已播放 / 添加到队列（"列表项"是伪容器，长按操作不需要先进入列表项）
- 正确：收件箱 > 跳过剧集 / 标记为已播放 / 添加到队列（操作直接挂在页面下，与"更多"同级）
- 正确：项目列表 > 更多 > 标记完成 / 移除 / 导出（操作直接挂在页面"更多"下）

### 输出

每个L1域的骨架写入 `domain_skeletons/<domain_name>.json`：
```json
{
  "domain_name": "首页",
  "children": [
    {"name": "队列", "level": 2, "children": [
      {"name": "更多", "level": 3, "children": [
        {"name": "排序", "level": 4}
      ]}
    ]}
  ]
}
```

跨引用映射写入 `<output_dir>/cross_reference_map.json`。

---

## 层级语义定义与页面内空间布局映射

### 3a. 声明式层级语义定义

| 层级 | 概念定义 | 关键特征 |
|------|---------|---------|
| **L1** | 独立功能导航域 | 用户通过主导航入口直达的功能区域 |
| **L2** | L1域内的可导航子页面/子Tab | 用户点击L1后看到的二级页面 |
| **L3** | L2页面内的功能区域/操作入口组 | 页面中可见的功能分区或操作类别 |
| **L4** | 具体操作/交互触发点 | 用户可直接触发的单一功能行为 |
| **L5** | 操作的参数/选项/变体 | L4操作展开后的具体选择项 |
| **L6** | 选项的枚举值/子配置 | L5选项进一步展开的具体配置值或状态 |

**边界判据**：
- **L3 vs L4**：点击后展开一组操作→L3；直接执行操作→L4
- **L4 vs L5**：触发按钮=L4，展开内容=L5
- **L5 vs L6**：直接选项值=L5，需二级分组=L6

### 3b. 页面内导航空间布局→相对层级映射原则

| 页面内空间位置 | 相对层级 | 层级含义 |
|---------------|---------|---------|
| **底部导航栏** | 相对层级1（最浅） | 主导航入口 |
| **顶部横向导航栏** | 相对层级2-3 | 横向Tab/频道 |
| **竖向导航栏** | 相对层级4 | 垂直功能分类 |
| **其他功能内容** | 相对层级5（最深） | 页面核心内容 |

---

## 四、命名约定

### 技术标识符转换规则

| 原始标识符 | 转换为 | 规则 |
|-----------|--------|------|
| `QueueFragment` | "队列" | Fragment后缀去除 + CamelCase分词 |
| `R.string.queue_label` | strings.xml中的值 | R.string → strings.xml查找 |
| `prefPauseOnHeadsetDisconnect` | "耳机断开暂停" | prefKey前缀去除 + strings.xml查找 |
| `XxxSwipeAction` | 操作语义名 | SwipeAction后缀去除 |
| `PlayActionButton` | "播放" | ActionButton后缀去除 |
| `SortOrder.DATE_NEW_OLD` | "按日期（新→旧）" | enum值 → 语义描述 |

### 上下文去冗余原则

子节点名称不重复父节点语义：
- 父=队列，子=队列管理 → **管理**
- 父=订阅，子=订阅详情 → **详情**

### 溢出菜单命名一致性

所有溢出菜单统一命名"更多"，不基于宿主UI组件重命名。

### 结构性容器后缀禁止

禁止添加"页"/"操作"/"管理"/"区块"/"Section"/"卡片"等后缀。

---

## 五、明确排除列表

以下类型的文件包含实现细节而非用户可见功能，子Agent必须跳过：

- Database helper类（DBReader/DBWriter/mapper类）
- Network protocol implementation（HTTP client/SSL）
- Adapter类（RecyclerView data binding adapter）
- Utility类（ThreadUtils/IntentUtils/ThemeUtils）
- Test code（androidTest/test目录）
- Build config（proguard/lint configs）
- Image loading configuration（Glide配置）
- Service interface stubs
- Debug/logging类
- Crash reporting类

---

## 六、输出格式

### 6.1 骨架 JSON 结构

每个域的骨架文件格式：
```json
{
  "domain_name": "L1域名",
  "children": [
    {
      "name": "L2功能区块",
      "level": 2,
      "children": [
        {"name": "L3功能点", "level": 3, "children": []}
      ]
    }
  ]
}
```

### 6.2 L1域 JSON 格式

```json
{
  "l1_domains": [
    {"name": "域名", "tag": "fragment_tag", "rationale": "推导理由"}
  ]
}
```

### 6.3 跨引用映射 JSON 格式

```json
{
  "cross_references": [
    {"referenced_domain": "被引用域", "hub_domain": "首页", "cross_ref_l2_name": "跨引用名"}
  ]
}
```

### 6.4 source_overview.json 格式

Phase 1完成后写入的源码概览文件：

> **消费者说明**：该文件仅供 Phase 2 的 L1 数量自检公式计算（可见底部Tab数 + 溢出容器 + 独立Activity 等）和编排层日志展示使用。**下游 sub-agent（extract-deep-features / assemble-feature-tree 等）不直接读取它**。维护者不要因"无人读取"而删除该产物——它是 L1 推导正确性的校验依据。

```json
{
  "module_list": [
    {"name": ":app", "fs_path": "app"},
    {"name": ":model", "fs_path": "model"}
  ],
  "activity_list": [
    {"name": "MainActivity", "intent_filters": ["android.intent.action.MAIN", "android.intent.category.LAUNCHER"]}
  ],
  "navigation_entries": [
    {"fragment_tag": "home", "label": "首页", "icon": "ic_home_dark"}
  ],
  "permissions_list": [
    {"name": "INTERNET", "protection_level": "normal"}
  ]
}
```

---

## 重要原则

1. **你是推理引擎，不是命令执行器** —— 树的每层结构由你的语义理解决定
2. **渐进式探索** —— 先读概览建立全局认知，再深入细节
3. **定向读取** —— 利用source_index.json定位关键文件，不盲目扫描全部源码
4. **适用平台声明** —— 本方法论适用于 Android App 源代码（数据模型基于 Activity/Fragment/导航映射/底部导航/menu XML/Preference XML/自定义控件）；跨平台适用需数据模型适配
5. **通用方法论** —— 推导逻辑不含 App 专属信息，换 Android App 同样适用
6. **只读** —— 不修改 android_app_sourcecode_data 和配置文件
7. **功能命名** —— 描述"有什么"，不描述"怎么做"