---
name: source-code-feature-extraction
title: L5-L6 深度功能提取方法论（Android源码）
description: 从Android App源代码中提取L5-L6细粒度功能点的通用方法论。适用于任何Android App的源代码目录结构。
---

## 技能核心定位

本 Skill 是一套 **L5-L6 深度功能提取方法论**，教你（LLM）如何从Android源代码中逐项提取配置项、枚举值、操作方法、对话框按钮、分享渠道等细粒度功能点。

**你（LLM）是核心推理引擎**——你的任务是阅读源代码文件、识别结构化内容块、逐项提取功能点并转换为语义名称。

本方法论的功能定位为细粒度功能提取，数据源为 Android 源代码（Preference XML、偏好配置常量类、strings.xml、menu XML、enum 类、Dialog/BottomSheet、FAB、自定义控件、Spinner、SeekBar 等）。提取逻辑不含 App 专属信息，换 Android App 同样适用。

## 输出路径约束（⚠️ 执行前必须确认）

**硬性规则**：源码目录和输出目录必须严格分离，输出必须存放在 `test_pipeline_outputs/source_analysis/` 目录中。

| 输出文件 | 路径 |
|----------|------|
| 功能注册表 | `<cwd>/test_pipeline_outputs/source_analysis/functional_registry.json` |

**⚠️ 执行前必做**：
1. **先确定 `<output_dir>` 路径**，再开始任何操作。不要在推导过程中随意选择输出路径。
2. **源码目录 ≠ 输出目录**。源码目录是只读的（只读取源码文件），输出目录是写入的（所有产出文件写入此处）。禁止在源码目录内创建任何文件或子目录。
3. 独立调用时，`<output_dir>` = `<cwd>/test_pipeline_outputs/source_analysis/`。被编排层调用时，使用编排层传入的 `<输出目录>/source_analysis/` 路径。

## 输入

- **源代码根目录**：Android App的完整源代码路径
- **domain_skeletons目录**：Phase 1-3产出的L2-L4骨架JSON文件目录
- **source_index.json**：预扫描生成的源码结构索引（帮助定向读取）
- **strings_catalog.json**：strings.xml解析后的字符串查找表
- **arrays_catalog.json**：arrays.xml解析后的数组查找表（由arrays_resource_parser.py预扫描生成，用于ListPreference entries/entryValues展开）
- **输出目录**：当前轮次的输出路径

## 一、骨架上下文加载

### 1.1 读取骨架文件

domain_skeletons目录下每个JSON文件代表一个L1域的L2-L4骨架结构：

```json
{
  "domain_name": "模块A",
  "children": [
    {"name": "详情页", "level": 2, "children": [
      {"name": "更多", "level": 3, "children": [
        {"name": "排序", "level": 4}
      ]}
    ]}
  ]
}
```

逐一读取所有骨架文件，建立每个L1域的L2-L4层级结构认知。这为feature_path提供骨架依据——功能点的路径不再凭猜测，而是基于已有的骨架层级。

### 1.2 读取辅助索引

**source_index.json**提供源码目录的结构化索引，包含：
- 模块列表（settings.gradle中的模块名→目录路径映射）
- 关键文件路径（Preference XML文件列表、menu XML文件列表、enum类文件列表等）
- 文件类型分布统计

**strings_catalog.json**提供所有R.string键值的查找表：
- key → value 映射（如 `pref_pause_on_headset_disconnect_title` → "耳机断开时暂停"）
- string-array 名 → entries/entryValues 映射（如 `speed_options` → ["0.5x","0.75x","1x","1.25x","1.5x","2x"]）

这两个索引文件由预扫描脚本生成，帮助你定向读取关键文件而不盲目扫描整个源码树。

### 1.3 路径映射规则

提取功能点时，feature_path基于骨架结构：
- 如果功能点属于"模块A>详情页>更多>排序"下的具体排序方式，feature_path写为"模块A>详情页>更多>排序"
- 如果骨架中没有精确匹配的路径，找到最近的上级路径并扩展
- 跨引用路径不在此阶段生成——由mirror_cross_references.py脚本自动处理

## 二、Android源码逐项提取

### 2.1 提取映射表

以下映射表定义了Android源代码中各类结构化内容如何转换为功能树节点。`source_section` 使用 Android UI 交互原语命名，不依赖任何特定 App 的类名约定。**层级**列使用"父深度+1"而非固定值，确保挂载深度与骨架树一致。

| 源码内容 | 提取为 | source_section | 层级 | 示例 |
|---------|-------|---------------|-----|------|
| Preference XML项（SwitchPreference） | 开关配置功能 | preference | 父深度+1 | prefPauseOnHeadsetDisconnect → "耳机断开暂停" |
| Preference XML项（ListPreference） | 选项配置功能 | preference | 父深度+1 | prefTheme → "主题" |
| Preference XML项（EditTextPreference） | 输入配置功能 | preference | 父深度+1 | prefQuickDicDir → "QuickDic目录" |
| Preference XML项（SeekBarPreference） | 数值配置功能 | preference | 父深度+1 | prefFontSize → "字体大小" |
| Preference XML分类（PreferenceCategory） | 功能分组 | preference | 父深度+1 | PreferenceCategory title → 组名（仅作分组容器，不独立提取） |
| Preference XML嵌套（PreferenceScreen） | 子设置页入口 | preference | 父深度+1 | PreferenceScreen key → 子设置页名 |
| ListPreference entryValues/entries | 枚举选项 | enum_options | 父深度+1 | speed_options数组 → "0.5倍速"/"1倍速"等 |
| Menu XML项（showAsAction="always/ifRoom"） | 可见操作入口 | menu_xml | 父深度+1 | menu item title → 主操作名 |
| Menu XML项（showAsAction="never"） | 溢出操作入口 | menu_xml | 父深度+1 | menu item title → 溢出操作名 |
| Menu XML groups（overflow项集合） | 溢出容器 | menu_xml | 父深度+1 | menu group → "更多"容器 |
| onCreateOptionsMenu 编程式菜单项 | 编程式操作入口 | menu_programmatic | 父深度+1 | menu.add() 调用中的标题 → 语义名 |
| onCreateContextMenu 上下文菜单项 | 长按操作项 | context_menu | 父深度+1 | 长按列表项触发的菜单，如"复制"/"删除"/"分享" |
| FloatingActionButton | 浮动操作按钮 | fab | 父深度+1 | FAB控件，如搜索/添加/切换按钮 |
| ToggleButton/Switch/Button | 开关/按钮控件 | toggle | 父深度+1 | 二态切换或独立按钮 |
| AlertDialog/DialogFragment 按钮组 | 弹窗操作选项 | dialog | 父深度+1 | 确认/取消/重置等按钮 |
| AlertDialog 选项列表 | 弹窗选项 | dialog | 父深度+1 | setSingleChoiceItems 中的每个选项 |
| BottomSheetBehavior/BottomSheetDialog | 底部弹出面板 | bottom_sheet | 父深度+1 | 底部弹出操作区 |
| DrawerLayout/NavigationView | 侧滑导航入口 | drawer | 父深度+1 | 侧滑菜单中的每个导航项 |
| TabLayout/ViewPager | 标签导航 | tab_pager | 父深度+1 | TabLayout中的每个Tab |
| SurfaceView/TextureView/onDraw 自定义绘制 | 自定义交互控件 | custom_view | 父深度+1 | 相机预览、画板、手势识别。**标准 Android 控件（Button/ImageButton/TextView/ToggleButton）不归入此类** |
| @Composable/NavHost/composable() | 声明式UI组件 | compose | 父深度+1 | Compose声明的页面和导航目标 |
| Enum类值 | 离散选项 | enum_options | 父深度+1 | SortOrder.ASC → "升序" |
| Intent filter actions | 外部触发入口（blocked） | intent_filter | 标注 blocked | 不进入意图生成，仅作 App 能力描述 |
| BroadcastReceiver | 系统事件响应 | intent_filter | 父深度+1 | RECEIVE_BOOT_COMPLETED → "开机自启" |
| SearchView/queryTextListener | 搜索功能 | search | 父深度+1 | 搜索入口和搜索结果操作 |
| fragmentTransaction/startActivity | 导航跳转 | navigation | 父深度+1 | Fragment/Activity间的导航路径 |
| strings.xml 字符串项 | 用户可见标签 | （用于命名） | — | R.string.xxx → 语义标签，不独立提取为功能点 |
| strings.xml string-array项 | 选项列表 | enum_options | 父深度+1 | 与ListPreference关联时提取 |
| Spinner 下拉选择 | 选项配置功能 | spinner | 父深度+1 | layout XML 中 Spinner 的 entries/adapter 选项，每个选项 = 独立子节点 |
| SeekBar（layout XML 中，非 Preference） | 数值调节功能 | seekbar | 父深度+1 | 相机曝光补偿、焦距、音量滑块等。有 max/min/progress 属性 |
| BottomSheet 内操作项 | 弹出操作选项 | bottom_sheet | 父深度+1 | BottomSheet/MenuBottomSheet 中的每个按钮/菜单项 = 独立功能点。BottomSheet 既是容器，其内部每个操作项也要提取 |
| 自定义弹出菜单（非标准 Android PopupMenu/menu.add） | 编程式弹出选项 | menu_programmatic | 父深度+1 | 自定义 View 的弹出选择面板（如 PopupMenuModel/DataBinding 弹出选择），提取每个选项 |
| 代码级动态参数键（SettingKeys/ParameterManager） | 动态配置功能 | custom_view | 父深度+1 | Java/Kotlin 代码中定义的参数键（ISO/快门速度/对焦模式等），有离散选项时每个选项 = 子节点 |

**已移除的 AntennaPod 专属类别**：以下类别来自特定 App 的类名约定，不适用于通用方法论。对应的功能应归入上述通用类别：
- ~~SwipeAction实现类~~ → 如果是列表项操作，归入 `context_menu`；如果是自定义手势，归入 `custom_view`
- ~~ActionButton实现类~~ → 如果是FAB，归入 `fab`；如果是工具栏按钮，归入 `menu_programmatic` 或 `menu_xml`
- ~~FeedItemFilter~~ → 筛选功能归入 `menu_xml`/`menu_programmatic`（菜单项）或 `dialog`（筛选对话框）
- ~~EventBus事件类~~ → 内部实现细节，不是用户可见功能。如果事件触发了可见UI变化，提取的是那个UI变化本身
- ~~UserPreferences.java常量~~ → Preference XML自身已包含所有需要的信息，不需要单独的常量映射文件

### 2.2 深度提取流程

```
步骤1：定向读取 — 利用索引文件定位关键源码文件
  1a. 读取 source_index.json → 获取所有 Preference XML 文件路径列表
  1b. 读取 source_index.json → 获取所有 menu XML 文件路径列表
  1c. 读取 source_index.json → 获取所有 enum 类文件路径列表
  1d. 读取 source_index.json → 获取编程式菜单文件列表（programmatic_menu_files）
  1e. 读取 source_index.json → 获取 UI 组件引用列表（ui_component_references）
  1f. 读取 strings_catalog.json → 建立 R.string 键值查找表（全局可用）
  1g. 如索引中缺失路径 → 用 Glob 扫描补充定位

步骤2：优先读取高产出文件（按以下顺序逐类读取）
  优先级1：Preference XML 文件（每个文件产出最多功能点）
    → 逐个读取 res/xml/preferences_*.xml
    → 提取每个 Preference 项（key/title/summary/defaultValue/entries/entryValues）
    → PreferenceCategory → 功能分组（仅分组容器，不独立提取）
    → SwitchPreference → 开关配置
    → ListPreference entries/entryValues → 枚举选项值列表（**每个 entries 数组中的值必须展开为独立子节点**，禁止只提取 ListPreference 标题而不展开选项。在 arrays_catalog.json 中查表获取完整 entries 列表，逐项生成子节点）
    → EditTextPreference → 输入配置
    → SeekBarPreference → 数值配置

  优先级2：strings_catalog.json / strings.xml（为所有功能点提供语义标签）
    → 已在步骤1f加载 strings_catalog.json
    → 需要语义名时直接查表：R.string.xxx → strings_catalog.json[key] → 语义标签
    → string-array 项：每个 entry 为独立枚举选项节点

  优先级3：Menu XML 文件（按域分类读取）
    → 对每个 L1/L2 域，读取对应的 res/menu/*.xml
    → showAsAction 属性决定分类（always/ifRoom → menu_xml，never → menu_xml 经过"更多"）
    → menu item title（R.string引用）→ strings_catalog 查找语义名

  优先级4：编程式菜单（onCreateOptionsMenu / onCreateContextMenu）
    → 读取 source_index.json 中的 programmatic_menu_files 列表
    → 对每个文件，读取 onCreateOptionsMenu 方法体 → 提取 menu.add() 调用中的标题
    → 标题为 R.string 引用时 → strings_catalog 查找语义名，source_section = menu_programmatic
    → 对每个文件，读取 onCreateContextMenu 方法体 → 提取菜单项标题
    → source_section = context_menu（长按触发，交互模式与溢出菜单不同）
    → **挂载规则**：context_menu 操作项的 feature_path 直接指向宿主页面路径（如"收件箱"），禁止创建"列表项"/"条目列表"等中间容器

  优先级5：Enum 类
    → 读取每个 enum 类文件
    → 每个 enum 常量 → 独立枚举选项节点
    → enum 类名 → 去除后缀 + CamelCase分词 → 语义类别名
    → 如有 R.string 引用 → strings_catalog 查表获取显示名

  优先级6：Dialog/BottomSheet 内容
    → 读取 source_index.json 中的 ui_component_references.dialog 列表
    → 对每个文件，搜索 AlertDialog.Builder / DialogFragment 调用
    → 提取 Dialog 按钮组（确定/取消/重置等）→ source_section = dialog
    → 提取 Dialog 选项（单选/多选/Checkbox）→ source_section = dialog
    → 读取 source_index.json 中的 ui_component_references.bottom_sheet 列表
    → 提取 BottomSheet 交互控件 → source_section = bottom_sheet
    → **BottomSheet 操作项必须逐项提取**：BottomSheet 中的每个按钮/菜单项 = 独立功能点（如 MenuBottomSheetFragment 中的"编辑"/"显示"/"删除"/"导出"等）。BottomSheet 既是容器，其内部每个操作项也要提取为独立子节点

  优先级7：FAB 和独立按钮（**强制扫描，不可跳过**）
    → 即使 source_index.json 的 fab 列表为空，也必须 Grep 搜索 FloatingActionButton
    → 搜索 res/layout/*.xml 中的 <com.google.android.material.floatingactionbutton.FloatingActionButton
    → 搜索 Java/Kotlin 代码中的 FloatingActionButton 类型声明和 findViewById/ViewBinding 引用
    → 对每个找到的 FAB，识别其点击事件处理（setOnClickListener / onClick）
    → 提取 FAB 功能描述 → source_section = fab
    → 识别 ToggleButton/Switch 控件 → source_section = toggle
    → 识别 Spinner 下拉选择控件 → Grep 搜索 `<Spinner` 和 `Spinner` 类引用 → source_section = spinner
    → 对每个 Spinner，提取其 entries/adapter 的选项列表 → 每个选项 = 独立子节点
    → 识别页面级 SeekBar（非 Preference SeekBarPreference）→ Grep 搜索 `<SeekBar` 和 `SeekBar` 类引用 → source_section = seekbar
    → 对每个 SeekBar，提取其 max/min/progress 和语义功能描述
    → **验证**：最终提取的 FAB 数量必须 ≥ source_index.json 中 fab 列表的数量（索引可能漏检）

  优先级8：导航组件（Drawer/Tab/ViewPager/Compose）
    → 读取 source_index.json 中的 ui_component_references.drawer 列表
    → 提取 DrawerLayout/NavigationView 中的导航项 → source_section = drawer
    → 读取 ui_component_references.tab_layout 列表
    → 提取 TabLayout/ViewPager 中的标签 → source_section = tab_pager
    → 搜索 @Composable 和 NavHost/composable() 调用
    → 提取 Compose 页面和导航目标 → source_section = compose

  优先级9：自定义控件
    → 搜索 SurfaceView/TextureView/onTouch 等自定义交互实现
    → 提取用户可见的交互功能 → source_section = custom_view

  优先级10：Spinner 和页面级 SeekBar
    → Grep 搜索 `<Spinner` 在 res/layout/*.xml 中 → 提取 entries/adapter 选项 → source_section = spinner
    → Grep 搜索 `<SeekBar` 或 `<android.widget.SeekBar` 在 res/layout/*.xml 中（排除 SeekBarPreference）→ source_section = seekbar
    → 对每个 Spinner，检查其 adapter 数据源（entries string-array / 代码中的 List<String>）→ 每个选项 = 子节点
    → 对每个 SeekBar，检查 max/min/progress 属性 → 提取调节范围和功能描述

  优先级11：代码级动态参数（无 Preference XML 的应用）
    → 当 Preference XML 文件数为 0 或极少时，搜索 SettingKeys/SettingManager/ParametersManager/ConfigKeys 等类
    → 提取每个参数键（ISO/快门速度/对焦模式/白平衡等）→ source_section = custom_view
    → 如果参数有离散可选值（如 ISO 有 [100,200,400,...]），每个值 = 独立子节点

  优先级12：Search 功能（必须逐行检查以下回调，不可跳过）
    → 读取 Menu XML 中含 SearchView 的 menu item
    → 在 Fragment/Activity 类中搜索以下所有回调实现（每个都必须检查）：
      · onQueryTextSubmit → 搜索提交行为
      · onQueryTextChange → 搜索实时过滤行为
      · setSuggestionsAdapter / CursorAdapter → 搜索建议/搜索历史显示
      · setOnSuggestionListener → 点击搜索建议项的行为
      · setSearchText / query 赋值 → 键盘直接输入触发搜索
    → 在 Activity 类中搜索 onKeyDown/dispatchKeyEvent → 键盘按键是否转发到搜索框
    → 以上每个回调如果存在且有用户可见行为 → 提取为独立功能点 → source_section = search
    → 如果 setSuggestionsAdapter 存在 → 必须有"搜索历史建议"功能点
    → 如果 onKeyDown 中有字符转发到 SearchView → 必须有"键盘输入直接搜索"功能点

  优先级11：Fragment/Activity 导航流
    → 读取 Fragment/Activity 类代码中的 fragmentTransaction/startActivity 调用
    → 识别子页面跳转目标，读取目标页面的菜单和配置
    → 提取完整导航链 → source_section = navigation

步骤3：逐项转换与挂载
  3a. 对每个提取的功能点，按2.4技术标识符转换规则生成语义名称
  3b. 在骨架中定位所属路径 → 确定 feature_path
  3c. 计算 depth = feature_path 中的层级数 + 1（即挂载后的实际物理深度）
  3d. 写入功能注册表条目

步骤4：交叉验证
  4a. Preference XML 项 ↔ strings_catalog：确认 title/summary 语义名查表结果
  4b. Menu item title ↔ strings_catalog：确认语义名查表结果
  4c. Enum 值 ↔ strings_catalog：确认显示名查表结果
  4d. 功能点路径 ↔ 骨架层级：确认挂载路径存在

步骤5：兜底扫描——事件监听器全量搜索（必须执行，不可跳过）
  以上步骤1-4 按控件类型定向提取，无法穷举所有 Android 控件类型。
  步骤5 是兜底机制：通过搜索**所有事件监听器注册代码**，发现步骤1-4 未覆盖的可交互控件。

  5a. 对当前域的所有 Fragment/Activity 源码文件，搜索以下关键词：
      - `setOnClickListener` / `onClick` → 点击操作（Button/ImageButton/TextView/自定义View 等）
      - `setOnLongClickListener` / `onLongClick` → 长按操作
      - `setOnItemClickListener` / `onItemClick` → 列表项点击
      - `setOnItemSelectedListener` / `onItemSelected` → Spinner/下拉选择操作
      - `OnSeekBarChangeListener` / `onProgressChanged` → SeekBar 滑动操作
      - `setOnCheckedChangeListener` / `onCheckedChanged` → CheckBox/Switch/ToggleButton 状态切换
      - `setOnTouchListener` / `onTouch` → 手势/触摸操作
      - `ItemTouchHelper` / `onSwipe` / `onMove` → 滑动/拖拽操作
      - `SwipeRefreshLayout` → 下拉刷新
      - `onOptionsItemSelected` / `onNavigationItemSelected` → 菜单项/导航项选择

  5b. 对搜索到的每个事件监听器，判断其对应控件是否已在步骤1-4 中被提取：
      - 已提取 → 跳过（避免重复）
      - 未提取 → 识别控件类型，归入映射表中的通用类别（spinner/seekbar/toggle/menu_programmatic/dialog/custom_view 等）
      - 无法归入任何已知类别 → source_section = custom_view，描述用户可见的交互行为

  5c. 对新发现的控件，按 2.4 技术标识符转换规则生成语义名称，写入功能注册表

  **兜底扫描的核心价值**：确保无论 App 使用什么控件类型（标准/自定义/第三方库/DataBinding 生成），只要控件有事件监听器注册，就会被发现。映射表不可能穷举所有控件类型，但事件监听器是 Android 交互的**通用基础设施**——任何可交互控件都必须注册事件监听器才能响应用户操作。因此，搜索事件监听器是**发现所有可交互控件**的兜底手段。
```

### 2.3 关键原则

- **Preference key = 配置功能**：每个 Preference XML 项是独立功能节点（不管它是 Switch/List/EditText/SeekBar 类型），source_section = preference
- **Enum value = 离散选项**：每个 enum 常量值是独立枚举选项节点，source_section = enum_options
- **Menu item = 操作入口**：每个 menu item 是独立操作节点，source_section = menu_xml 或 menu_programmatic
- **Context menu item = 长按操作**：每个上下文菜单项是独立节点，source_section = context_menu（触发方式为长按，与溢出菜单的单击不同）
- **R.string reference = 语义标签来源**：所有用户可见名称必须通过 strings_catalog.json 查表获取
- **独立节点原则**：复选框状态、对话框按钮、分享渠道、排序方式、筛选条件各自为独立节点
- **禁止泛泛容器节点**：不创建只含类型描述的容器（如"选项弹窗""配置选择""设置列表"）
- **深度直达原则**：禁止在操作入口和其具体选项之间插入冗余容器层（如排序入口和排序方式之间不插入"排序方式"包裹节点）
- **SwitchPreference单一节点原则**：SwitchPreference是单一配置功能项，提取为一个节点。开关的"开启"/"关闭"是同一配置项的两种状态，不是用户从离散选项中选择其一——因此**禁止将SwitchPreference拆分为"开启"/"关闭"两个子节点**
- **L2导航入口必须完整展开**：每个L2导航入口不仅是导航节点，还必须展开其完整的功能子树
- **depth = 挂载深度**：depth 的值 = feature_path 中的层级数 + 1。它表达的是功能点在树中的物理深度，不是功能分类标签。这确保 assemble_tree.py 挂载后 depth_verifier 不会产生层级不匹配异常
- **禁止"列表项"伪容器**：context_menu（长按菜单）和列表项操作菜单的操作项**禁止**包裹在"列表项"/"条目列表"/"item list"等中间容器节点下。这些操作是用户在列表条目上长按/右键直接触发的，不需要先"进入列表项"再操作。正确挂载方式：操作项直接挂载到宿主页面节点下，与"更多"（溢出菜单）同级。例如：列表页域下应直接有操作节点，而非 `列表页 > 列表项 > 操作`
- **FAB 强制扫描**：即使 source_index.json 的 ui_component_references.fab 列表为空，也必须用 Grep 搜索整个源码中的 `FloatingActionButton`（layout XML 和 Java/Kotlin 代码）。FAB 是用户可见的可操作控件，遗漏 FAB 是覆盖度缺陷。搜索范围包括 `res/layout/*.xml` 中的 XML 声明和 Java/Kotlin 代码中的 `findViewById`/ViewBinding 引用
- **ListPreference entries 强制展开**：每个 ListPreference 的 `entries` 属性引用的 string-array 中的**每一个选项值**必须提取为独立子节点。典型场景：播放速度预设（0.5x/0.75x/1x/1.25x/1.5x/2x/3x）、刷新间隔（每小时/每2小时/每天等）、默认排序方式、队列加入位置（末尾/开头/当前之后/随机）等。如果 entries 数组有 N 个值，则必须生成 N 个子节点，缺一不可

### 2.4 技术标识符转换规则

功能名称**禁止使用代码级实现细节**，必须转换为用户可见的功能描述。但**禁止删除条目**——即使标识符看起来是纯实现细节，也要转换为语义描述而非跳过：

| 原始标识符 | 转换为 | 规则 |
|-----------|--------|------|
| R.string.xxx | strings.xml值 → 语义名 | R.string查找：在strings_catalog.json中用key查value |
| prefKeyXxx / PREF_XXX | 去prefKey/PREF前缀 + Preference XML查找title | 前缀去除 + strings查表 |
| XxxPreference | 去Preference后缀 + Preference XML查找title | 后缀去除 + 语义校准 |
| PreferenceCategory title | 直接取title（R.string查表） | R.string查表 |
| ListPreference entries | 每个entry值 → strings查表 | 逐项查表 |
| ListPreference entryValues | 每个entryValue → 语义含义 | 值→语义描述 |
| XxxFragment | 去Fragment后缀 + CamelCase分词 | 后缀去除 + 分词 |
| App专属操作类名 | 去操作后缀 + CamelCase分词 | 后缀去除 + 语义转换 |
| SortOrder.DATE_NEW_OLD | CamelCase分词 + 语义描述 | enum值→语义 |
| menu item title (R.string) | strings查表 → 语义名 | R.string查表 |
| Intent action (ACTION_VIEW) | 语义行为描述 | 技术action→用户行为 |

**判断标准**：如果用户无法在App界面中看到/点击/感知此名称对应的操作，则它是实现细节，必须转换。功能名描述"用户能做什么"而非"代码如何实现"。

**strings_catalog查表优先级**：所有R.string引用必须优先通过strings_catalog.json查表获取语义名。strings_catalog.json已由预扫描脚本从strings.xml完整解析，包含所有key→value映射和string-array→entries映射。查表操作直接读JSON文件，不需要再读strings.xml。

**arrays_catalog查表优先级**：ListPreference的entries/entryValues属性引用string-array资源（如@string-array/speed_options），这些数组的完整内容在arrays_catalog.json中（由arrays_resource_parser.py预扫描生成）。对每个ListPreference，必须：
(1) 从其entries属性提取string-array名称 → 在arrays_catalog.json查表 → 得到每个选项的显示文本（用于L6节点名）
(2) 从其entryValues属性提取string-array/integer-array名称 → 在arrays_catalog.json查表 → 得到每个选项的内部值（用于理解语义含义）
(3) 将显示文本通过strings_catalog.json二次查表（如果entries引用的是@string/xxx而非直接文本）→ 得到最终语义名

**ListPreference选项完整性要求**：每个ListPreference的entries数组中的**每一个选项值**都必须提取为一个独立的L6节点。禁止只提取ListPreference本身而不展开其选项值。这是L5-L6覆盖率的关键来源。

### 2.5 Preference XML 深度提取详解

Preference XML 是 L5-L6 功能点的**最高产出数据源**，需要系统化逐项提取：

```
步骤P1：逐个读取 Preference XML 文件
  → 利用 source_index.json 定位所有 res/xml/preferences_*.xml 文件路径

步骤P2：对每个 Preference XML 文件，识别其对应的 L1/L2 域
  → 文件名语义映射（如 preferences_playback.xml → 播放域）
  → PreferenceScreen 的 key/title 属性 → 语义域名
  → 与骨架交叉验证：确认功能点挂载路径

步骤P3：逐项提取 Preference 项
  → SwitchPreference：
     - key → 配置键名（去prefKey前缀）
     - title（R.string引用）→ strings_catalog查表 → 语义名
     - defaultValue → 默认状态（开/关）→ 可作为L6细节
     - 每个SwitchPreference → 一个L5节点

  → ListPreference：
     - key → 配置键名
     - title → strings_catalog查表 → 语义名（L5节点名）
     - entries（R.string-array引用）→ strings_catalog查表 → 每个entry为一个L6节点
     - entryValues → 与entries交叉映射 → 每个值对应的语义描述
     - defaultValue → 默认选中值 → L6细节

  → EditTextPreference：
     - key → 配置键名
     - title → strings_catalog查表 → 语义名
     - 每个EditTextPreference → 一个L5节点

  → SeekBarPreference：
     - key → 配置键名
     - title → strings_catalog查表 → 语义名
     - min/max/defaultValue → 数值范围 → 可作为L6细节
     - 每个SeekBarPreference → 一个L5节点

  → MultiSelectListPreference：
     - key → 配置键名
     - title → strings_catalog查表 → 语义名
     - entries/entryValues → 每个entry为一个L6节点
     - 每个MultiSelectListPreference → 一个L5节点

步骤P4：提取 PreferenceCategory 和 PreferenceScreen
  → PreferenceCategory title → L3-L4 功能分组名
  → PreferenceScreen（嵌套）→ L3-L4 子设置页入口
  → PreferenceCategory 的作用是组织同级 Preference 项 → 在骨架中作为分组容器
  → PreferenceCategory 本身不产生独立L5节点（它是组织容器）

步骤P5：与偏好配置常量类交叉验证
  → 搜索源码中的偏好配置常量类（UserPreferences.java / SettingKeys.java / ConfigKeys.java / SharedPreferences 键定义等）
  → 如果找到常量类：每个 Preference XML 的 key 应在常量类中有对应定义
  → 常量名 → 语义含义（去除PREF_/prefKey等前缀）
  → 验证：XML中的key数量 ≈ 常量类中的常量数量（如有差异需查明原因）
  → 如果未找到常量类：跳过此步骤，Preference XML 自身已包含足够信息
```

### 2.6 Menu XML 深度提取详解

Menu XML 是操作入口点的主要数据源：

```
步骤M1：按域分类读取 Menu XML
  → 对每个 L1/L2 域，找到其对应的 res/menu/*.xml 文件
  → 利用 source_index.json 定位所有 menu XML 文件路径

步骤M2：逐项提取 menu item
  → 每个 <item> 元素：
     - id → 功能标识符
     - title（R.string引用）→ strings_catalog查表 → 语义名
     - showAsAction → 层级判定：
       "always"/"ifRoom" → L4 主操作（可见按钮）
       "never" → L4-L5 溢出操作（需经过"更多"中间层）
     - icon → 辅助语义判断
     - orderInCategory → 分组排序

步骤M3：提取 menu group
  → <group> 元素 → 操作分组容器
  → group id → 分组语义名
  → group 中的所有 item → 同组操作集

步骤M4：溢出菜单展开
  → showAsAction="never" 的所有 item → 归入"更多"溢出容器
  → 溢出容器作为 L3 节点（命名"更多"）
  → 每个溢出 item 作为溢出容器的子节点
  → 禁止扁平挂载：排序/筛选/配置选项禁止直接挂在域L1/L2下

步骤M5：与 strings_catalog 交叉验证
  → menu item title 的 R.string 引用 → strings_catalog查表 → 语义名
  → 确保每个 menu item 的语义名来自 strings.xml 的用户可见标签
```

### 2.7 Enum/Model 类深度提取详解

```
步骤E1：读取所有 enum 类文件
  → 利用 source_index.json 定位 enum 类路径
  → 如索引缺失 → 用 Glob 扫描 **/*.java 中的 enum 定义

步骤E2：逐项提取 enum 常量
  → 每个 enum 类：
     - 类名 → 去除后缀 + CamelCase分词 → 语义类别名
     - 每个 enum 常量值 → 独立 L5-L6 节点
     - 常量名 → CamelCase分词 + 语义描述

步骤E3：enum 类典型层级映射
  → 排序类 enum → 排序方式选项 → 父深度+1
  → 筛选类 enum → 筛选标准选项 → 父深度+1
  → 操作类 enum（SwipeAction方向等）→ 操作选项 → L5-L6
  → 状态类 enum（PlayerStatus等）→ 状态标识 → L5-L6

步骤E4：与 strings_catalog 交叉验证
  → enum 值如有对应的 R.string 显示名 → 查表获取语义名
  → enum 值如无 R.string → 使用 CamelCase分词 + 语义描述规则
```

### 2.8 （已移除：EventBus 事件类）

EventBus 事件类（如 `*Event.java`）是 App 内部的通信机制，不是用户可见功能。如果事件触发了可见的 UI 变化（如 Toast、Dialog、列表刷新），应提取的是那个 **UI 变化本身**，而非事件类。因此不再单独提取 Event 类。

### 2.9 App 专属类模式识别

某些 App 使用特定的类命名约定来组织操作类（如 `*SwipeAction.java`、`*ActionButton.java`、`*Filter.java`）。这些不是通用 Android 概念，而是 App 自身的架构选择。处理方式：

```
步骤1：识别 App 专属的操作类模式
  → 用 Glob 扫描 **/*Action*.java、**/*Handler*.java、**/*Operation*.java 等
  → 检查这些类是否实现了用户可见的功能（如列表操作、详情页按钮）
  → 如果是 → 根据交互类型归入通用 source_section：
    · 列表项操作 → context_menu
    · 浮动按钮 → fab
    · 工具栏按钮 → menu_xml 或 menu_programmatic
    · 自定义手势/画布 → custom_view

步骤2：识别 App 专属的筛选/分类类模式
  → 检查是否有 *Filter*.java、*Sort*.java、*Category*.java 等类
  → 提取其中的枚举值或常量 → source_section = enum_options

步骤3：与 strings_catalog 交叉验证
  → 如有 R.string 引用 → 查表获取语义名
  → 如无 → 使用类名/常量名的语义转换规则
```

**注意**：不要为 App 专属类模式创建新的 source_section 值。始终归入上述通用类别。

### 2.10 Dialog/BottomSheet 内容提取详解

Dialog 和 BottomSheet 是 Android App 中常见的交互组件，包含用户可见的操作选项和配置值。

```
步骤D1：识别 Dialog/BottomSheet 来源
  → AlertDialog.Builder / DialogFragment → 弹出对话框
  → BottomSheetDialogFragment → 底部弹出面板
  → 在 Fragment 类代码中搜索 showDialog / onCreateDialog / AlertDialog.Builder 调用
  → 在布局 XML 中搜索 BottomSheetBehavior 声明

步骤D2：提取 Dialog 按钮组
  → Dialog 的PositiveButton → "确定"/"是"/"保存"等确认按钮 → L5
  → Dialog 的NegativeButton → "取消"/"否"/"放弃"等否定按钮 → L5
  → Dialog 的NeutralButton → "重置"/"跳过"等中性按钮 → L5
  → 每个按钮文本通过strings_catalog查表获取语义名

步骤D3：提取 Dialog 内容选项
  → Single-choice列表（setSingleChoiceItems）→ 每个选项为L5或L6
  → Multi-choice列表（setMultiChoiceItems）→ 每个选项为L5或L6
  → 选项状态（checked/unchecked）→ 可作为L6子节点
  → 自定义视图Dialog → 提取视图中的输入控件（EditText/Spinner/SeekBar等）

步骤D4：提取 BottomSheet 内容
  → BottomSheet 的布局XML → 提取所有交互控件
  → BottomSheet 中的按钮 → L4-L5操作节点
  → BottomSheet 中的列表项 → L5选项节点
  → BottomSheet 中的配置控件 → L5-L6配置节点

步骤D5：提取确认/选择操作
  → 文件选择器（Intent.ACTION_GET_CONTENT/ACTION_OPEN_DOCUMENT）→ L4导航入口
  → 文件类型过滤器（MimeType限制）→ L5筛选选项
  → 确认/取消按钮 → L5操作节点
  → 选择结果回调 → 对应的功能触发点

步骤D6：提取 Checkbox/Radio 状态
  → CheckBoxPreference（Android传统复选框偏好项）→ 开/关两种状态 → L6子节点
  → RadioButton组 → 每个选项为L5，选中/未选中状态为L6
  → MultiSelectListPreference → 每个选项为L5，选中/未选中为L6
```

### 2.11 搜索功能提取详解

搜索是 Android App 中常见的功能模式，包含搜索入口、搜索范围、搜索结果操作等。

```
步骤S1：识别搜索功能来源
  → Menu XML中的search item（showAsAction="always/ifRoom"，id含search 或 actionViewClass含SearchView）→ 搜索入口
  → SearchView/SearchRecentSuggestions → 搜索UI组件
  → Fragment类中的searchView/queryTextListener → 搜索行为实现

步骤S2：提取搜索入口
  → search menu item → L4搜索入口节点
  → SearchView的queryHint → 搜索范围提示 → L5节点

步骤S3：提取搜索结果操作
  → 搜索结果列表中的context menu → 搜索结果上的操作 → L5
  → 搜索结果上的快捷操作按钮 → L5
  → 搜索建议/历史 → L5
```

### 2.12 Fragment 导航流深度提取详解

Fragment 类中的导航行为（fragment transaction跳转、Intent startActivity）创建了深层导航路径。这些路径应在功能树中体现为完整的层级链。

```
步骤N1：识别导航跳转
  → Fragment类代码中的fragmentTransaction.replace/add → 子页面跳转
  → Fragment类代码中的startActivity(new Intent) → 子Activity跳转
  → 每个跳转目标 → L3子页面入口节点（如果骨架中已有则跳过）

步骤N2：提取导航目标详情
  → 目标Fragment/Activity类 → 读取该类的源码
  → 目标页面的menu XML → 目标页面的操作入口
  → 目标页面的配置选项 → 目标页面的设置/偏好
  → 每个深层操作 → L4-L5功能节点

步骤N3：提取返回导航
  → Navigation up/back → "返回"操作 → L4
  → 返回目标 → 上级页面名称 → L5（当Fragment代码中包含显式Navigation up/back按钮实现时提取）

步骤N4：构建完整导航链
  → 导航链格式：域名 > 子页面入口 > 子页面 > 更多 > 具体操作
  → 禁止扁平：子页面入口下的操作必须经过子页面层级，不能直接挂在域名下
```

### 2.13 深度要求

叶级项目的 depth 由其挂载路径决定（= 父节点深度 + 1），不使用固定值：

- 页面级功能区块（搜索/筛选/排序入口）→ 由骨架中的位置决定
- 具体值（每个排序方式、每个配置可选值）→ 父节点深度 + 1
- 禁止在操作入口和其具体选项之间插入冗余容器层
- 仅当确实需要二级分组时（如分享分"社交"和"媒体"两大类）才增加额外层级
- **深度提取充分性**：提取阶段应尽可能深入提取细粒度功能点（具体配置值、枚举选项、对话框按钮等）。深层节点占比越高说明提取越充分，但不作为硬性通过/失败阈值——简单 App 的导航结构可能天然较浅
- **枚举选项零缺失原则**：每个 ListPreference 的 entries 数组中的每个选项值必须提取为独立节点；每个 enum 类的每个枚举常量必须提取为独立节点；SwitchPreference 提取为单一节点（禁止拆分为"开启"/"关闭"两个子节点）

### 2.14 多步交互流深度提取详解

L2导航入口（特别是溢出菜单下的子页面入口）不仅是导航节点，还必须展开其完整的功能子树。每个L2入口点对应一个完整的子页面，该子页面有自己的菜单、搜索、排序、筛选、操作、对话框等，必须像对待L1域一样完整提取。

```
步骤MF1：识别多入口导航域
  → 每个L2导航入口（如溢出容器下的子页面入口）是一个独立子页面
  → 每个子页面有自己对应的Fragment类、menu XML、可能的Preference XML
  → 对每个L2入口，必须读取其Fragment类和menu XML，提取完整功能子树

步骤MF2：子页面功能提取（同L1域提取方法）
  → 读取子页面Fragment类 → 理解页面内容结构
  → 读取子页面menu XML → 提取所有操作入口（search/sort/filter/actions）
  → 读取子页面相关的Preference XML → 提取配置选项
  → 读取子页面中的Dialog/BottomSheet → 提取交互细节
  → 子页面内的搜索/排序/筛选/操作 → 与L1域提取方法相同

步骤MF3：多步交互流的完整路径链
  → 对每个导航入口（如"添加内容"有多个子入口：搜索/URL输入/在线搜索/文件导入/本地文件夹）
  → 每个子入口不仅是L3节点，还需展开其完整交互步骤：
    1. 触发入口 → L3
    2. 输入/选择阶段 → L4-L5（搜索框/URL输入框/文件选择器）
    3. 结果展示/确认阶段 → L4-L5（搜索结果列表/确认对话框）
    4. 结果操作 → L5-L6（每个结果上的操作选项）
  → 禁止只提取子入口名而不展开深层交互细节

步骤MF4：文件选择器深度提取
  → Intent.ACTION_GET_CONTENT / ACTION_OPEN_DOCUMENT / ACTION_CREATE_DOCUMENT → 文件选择入口（L4-L5）
  → 每个文件选择器的触发路径：从哪个Preference/Menu item触发 → 完整导航链
  → 文件类型过滤（MimeType限制）→ 可选文件类型作为L6选项值
  → 选择后操作（解析/导入/导出/保存）→ L5-L6功能节点
  → 确认/取消按钮 → L5操作节点
```

### 2.15 按页面/场景可配置功能提取详解

Android App中某些功能是按页面/场景独立配置的（如每个列表页面的滑动操作有不同配置、每个页面有不同的排序选项）。这类per-page配置是L5-L6覆盖的重要来源。

```
步骤PP1：识别per-page配置模式
  → Preference XML中出现按页面区分的配置项（如命名模式包含页面名后缀）
  → 同一配置项出现在多个页面的不同变体（如每个页面的左右滑操作）
  → 在源码中查找per-page配置模式：同一个配置类被不同Fragment引用，每个引用传入不同的页面参数

步骤PP2：提取每个页面的配置项
  → 对每个页面/场景，提取其所有可配置选项
  → 每个页面的每个配置选项 → L5节点
  → 每个配置选项的可选值（ListPreference entries）→ L6节点
  → 按页面组织：父节点为页面名，子节点为该页面的配置选项列表

步骤PP3：与骨架交叉验证
  → per-page配置项的feature_path指向对应页面在骨架中的位置
  → 如"项目页面的左滑操作"→ feature_path指向"项目>更多>滑动操作配置"
  → 如骨架中没有"滑动操作配置"节点 → 在最近的上级路径下扩展
```

### 2.16 全屏Activity功能提取详解

独立全屏Activity（如媒体播放器、内容编辑器等）是功能树中的重要L1域，包含丰富的交互控件。这类Activity不是简单的详情页，而是拥有完整功能集的独立界面。

```
步骤FA1：识别全屏Activity
  → 在骨架文件中找到被标记为独立L1域的Activity节点
  → 读取该Activity对应的Fragment/Activity类源码
  → 确认其拥有独立menu XML + 多个交互控件

步骤FA2：提取交互控件
  → 读取Activity的menu XML → 工具栏操作项（可见操作→L4，溢出操作→"更多"→L5）
  → 读取Activity的layout XML或代码中的控件创建 → 核心交互控件：
    · 进度条/滑块控件 → 进度调节操作（L4-L5）
    · 状态切换按钮（播放/暂停/上一首/下一首等）→ L4操作节点
    · 数值调节控件（速度/音量等加减按钮）→ L4-L5操作节点
    · 预设值选择器（速度预设值列表）→ 每个预设值为L6节点
    · 定时器/计数器控件 → 配置选项（L4-L5）
  → 读取Activity中的Dialog/BottomSheet → 弹出交互（确认对话框/选项选择面板/配置设置弹窗等）
    · Dialog中的每个选项/按钮 → L5-L6节点
    · 定时器类型选择 → 每个类型为L6节点
    · 预设值列表 → 每个预设值为L6节点

步骤FA3：提取内容展示区域
  → Activity中嵌入的Fragment（如详情面板/选项列表/关联内容区等）→ L2-L3内容区域
  → 每个内容区域的功能操作（搜索/筛选/排序等）→ L4-L5操作节点
  → 内容区域的列表项操作（点击/长按菜单）→ L5操作节点

步骤FA4：提取导航跳转
  → Activity中的跳转目标（如打开关联列表页/详情页）→ L3-L4导航入口
  → 跳转目标页面的menu XML操作 → L5-L6功能节点
  → 返回导航 → "返回"操作节点
```

## 三、功能注册表输出

### 3.1 最小 Schema（必选字段）

| 字段 | 类型 | 说明 | 格式要求 |
|------|------|------|---------|
| `name` | string | 功能点名称（语义名） | 短名词/简短描述，用户可见功能名 |
| `depth` | int | 功能点在树中的物理深度（= feature_path 层级数 + 1） | 2-6 的整数 |
| `feature_path` | string | 功能域归属路径 | "L1名>L2名>L3名"，用>分隔 |
| `source_file` | string | 从源码根目录开始的相对路径 | 如 "app/src/main/res/xml/preferences_playback.xml" |

### 3.2 可选字段

| 字段 | 类型 | 说明 |
|------|------|------|
| `source_section` | string | 来源内容块类型（preference/enum_options/menu_xml/menu_programmatic/context_menu/spinner/seekbar/fab/toggle/dialog/bottom_sheet/drawer/tab_pager/custom_view/compose/intent_filter/broadcast_receiver/search/navigation） |
| `raw_identifier` | string | 原始代码标识符（如 prefPauseOnHeadsetDisconnect、R.id.floatSearchButton），可在 source_file 中搜索定位到代码行 |

### 3.3 source_file 字段规则

source_file 字段使用从源码根目录开始的相对路径，而非仅文件名：

| 源码类型 | source_file 示例 |
|---------|----------------|
| Preference XML | "app/src/main/res/xml/preferences.xml"、"app/src/main/res/xml/preferences_playback.xml" |
| Menu XML | "app/src/main/res/menu/menu_main.xml"、"app/src/main/res/menu/menu_bookmarks.xml" |
| strings.xml | "app/src/main/res/values/strings.xml" |
| Enum类 | "app/src/main/java/com/example/app/SortOrder.java" |
| 编程式菜单 | "app/src/main/java/com/example/app/DictionaryActivity.java" |
| FAB | "app/src/main/java/com/example/app/DictionaryActivity.java" |
| Dialog | "app/src/main/java/com/example/app/PreferenceFragment.java" |
| Intent filter | "app/src/main/AndroidManifest.xml" |
| 自定义控件 | "app/src/main/java/com/example/app/CameraPreview.java" |
| Compose | "app/src/main/java/com/example/app/SettingsScreen.kt" |

### 3.4 写入规则

- feature_path格式：路径分隔符为>，每级为语义名称（非类名）
- feature_path只指向原始域路径，不生成跨引用路径
- 跨引用路径由mirror_cross_references.py脚本自动生成
- 一个功能注册表条目只能属于一个原始域路径（不重复出现在多个域中）

### 3.5 输出文件

将所有功能注册表条目写入 `<output_dir>/functional_registry.json`：

```json
{
  "entries": [
    {
      "name": "默认字典",
      "depth": 4,
      "feature_path": "字典查阅>更多>设置",
      "source_file": "app/src/main/res/xml/preferences.xml",
      "source_section": "preference",
      "raw_identifier": "defaultDictionary"
    },
    {
      "name": "复制到剪贴板",
      "depth": 3,
      "feature_path": "地图>地点详情",
      "source_file": "app/src/main/java/com/example/app/PlacePageFragment.java",
      "source_section": "context_menu",
      "raw_identifier": "R.string.copy_address (long-press menu)"
    },
    {
      "name": "暗色主题",
      "depth": 5,
      "feature_path": "笔记>侧滑菜单>设置>界面主题",
      "source_file": "app/src/main/res/xml/preferences.xml",
      "source_section": "enum_options",
      "raw_identifier": "theme_entries[1]"
    },
    {
      "name": "搜索浮动按钮",
      "depth": 3,
      "feature_path": "字典查阅",
      "source_file": "app/src/main/java/com/example/app/DictionaryActivity.java",
      "source_section": "fab",
      "raw_identifier": "R.id.floatSearchButton"
    }
  ]
}
```

注意 `depth` 的值 = `feature_path` 中的层级数 + 1。例如 "字典查阅>更多>设置" 有 3 级，所以 `depth` = 4。

### 3.6 格式校验（写入后必须执行）

写入 functional_registry.json 后，立即执行格式校验。校验失败则立即修正，重新校验，直到通过。**禁止在校验失败的情况下继续流程**——任何格式偏差都会导致 assemble_tree.py 挂载失败（mounted=0），使整条流水线产出全部不可用。

校验命令：

> 注意：执行前需先定义 `_PY` 变量（参见 feature-checklist-gen/SKILL.md 的脚本调用规则）。

```bash
ENTRY=".claude/skills/source-code-feature-extraction/scripts/validate_registry_format"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <output_dir>/functional_registry.json
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <output_dir>/functional_registry.json
else
    "${_PY}" "${ENTRY}.py" <output_dir>/functional_registry.json
fi
```

校验规则：
- 顶层结构必须是 `{"entries": [...]}`，禁止 `"domains"` 嵌套、`"L6_leaf_nodes"` 数组或其他自创结构
- 每个 entry 必须有 `name`、`depth`、`feature_path`、`source_file` 四个字段（字段名不可变）
- `depth` 必须是 2-6 的整数，禁止字符串如 `"L3"`
- `feature_path` 分隔符必须用 `>`，禁止 `/`
- `source_file` 必须包含 `/`（从源码根目录开始的相对路径），禁止只写文件名
- 禁止出现 `"details"`、`"suggested_level"`、`"suggested_parent_path"` 等废弃字段

## 四、明确排除列表

以下类型的文件包含实现细节而非用户可见功能，必须跳过：

- Database helper类（DBReader/DBWriter/mapper类）
- Network protocol implementation（HTTP client/SSL/config）
- Adapter类（RecyclerView data binding adapter）
- Utility类（ThreadUtils/IntentUtils/ThemeUtils/LogUtils）
- Test code（androidTest/test目录）
- Build config（proguard/lint configs）
- Image loading configuration（Glide/Picasso配置）
- Service interface stubs
- Debug/logging类
- Crash reporting类
- Internal framework glue code（FragmentFactory/ViewModelProvider等）
- Layout XML（仅辅助理解，不直接提取功能点）

**判断标准**：如果文件内容描述的是"代码如何实现"而非"用户能做什么"，则跳过。Preference XML、Menu XML、Enum类、Event类等描述的是"用户可配置/操作/感知的功能"，必须提取。

## 五、上下文管理原则

### 核心问题

Android源代码文件数量远多于spec文档。如果一次读完所有文件会撑爆上下文窗口，导致提取失败。

### 管理策略

1. **定向读取策略**：优先阅读结构化资源文件（Preference XML/Menu XML/strings_catalog.json），对实现类快速提取关键信息
2. **辅助索引优先**：strings_catalog.json已包含所有R.string映射，直接查表而非反复读strings.xml
3. **按优先级顺序读取**：严格按照2.2节定义的优先级1-9顺序读取，高产出文件先读
4. **读完即提取**：每读完一个文件，立即提取功能点写入注册表，不累积到最后再整理
5. **交叉验证精简**：交叉验证只查 strings_catalog.json 和偏好配置常量类（如有），不重复读源文件
6. **按需深入**：先读文件开头判断信息密度，再决定是否深入阅读

### 读取预算管理

| 优先级 | 文件类型 | 预估文件数 | 读取策略 |
|-------|---------|----------|---------|
| 1 | Preference XML | ~1-15 | 逐文件完整读取（最高产出） |
| 2 | strings_catalog.json | 1 | 查表式使用（不需要完整阅读，按key查找） |
| 3 | Menu XML | ~0-20 | 逐域读取对应菜单（某些App可能为0） |
| 4 | 编程式菜单 | ~0-10 | 读取onCreateOptionsMenu/onCreateContextMenu方法体 |
| 5 | Enum类 | ~0-10 | 逐文件读取enum定义 |
| 6 | Dialog/BottomSheet | ~1-20 | 读取Fragment/Activity类中的Dialog调用 + BottomSheet布局 |
| 7 | FAB/按钮 | ~0-10 | 读取FAB点击事件和ToggleButton/Switch控件 |
| 8 | 导航组件 | ~0-10 | 读取DrawerLayout/TabLayout/ViewPager/Compose NavHost |
| 9 | 自定义控件 | ~0-10 | 读取SurfaceView/TextureView/onTouch实现 |
| 10 | Search功能 | ~0-5 | 读取search相关Menu XML + Fragment/Activity代码 |
| 11 | Fragment/Activity导航流 | ~5-30 | 读取Fragment/Activity类中的navigation调用 + 目标页面源码 |

## 六、命名约定

### 上下文去冗余原则

子节点名称不重复父节点语义：
- 父=列表，子=列表管理 → **管理**
- 父=详情，子=详情设置 → **设置**
- 父=播放，子=播放速度 → **速度**

### 溢出菜单命名一致性

所有溢出菜单统一命名"更多"，不基于宿主UI组件重命名。

### 结构性容器后缀禁止

禁止添加"页"/"操作"/"管理"/"区块"/"Section"/"卡片"等后缀。

### 功能描述原则

功能名描述"有什么"而非"怎么做"：
- 正确："播放速度" / "排序" / "筛选"
- 错误："调整速度滑块" / "执行排序操作" / "应用筛选逻辑"

## 重要原则

1. **你是推理引擎，不是命令执行器** — 每个功能点由你的语义理解决定，不是机械映射
2. **完整性优先** — 宁可多提取不可漏提取，每个 Preference XML/Menu XML/Enum/Dialog/BottomSheet/SearchView/编程式菜单/FAB/导航组件都必须读完
3. **深度优先** — 细粒度功能点是功能清单的价值所在，应尽可能深入提取枚举选项、配置值、对话框按钮等。但深层节点占比不作为硬性阈值——简单 App 的导航结构可能天然较浅
4. **适用平台声明** — 本方法论适用于 Android App 源代码（数据模型基于 Android UI 交互原语：Preference XML/Menu XML/编程式菜单/Enum/Dialog/BottomSheet/FAB/DrawerLayout/TabLayout/ViewPager/Compose/SearchView/Fragment 导航流）；跨平台需数据模型适配
5. **定向读取** — 利用 source_index.json 和 strings_catalog.json，不盲目扫描全部源码
6. **strings查表优先** — 所有 R.string 引用必须通过 strings_catalog.json 查表获取语义名，避免代码级标识符直接作为功能名
7. **通用方法论** — 提取逻辑不含 App 专属信息，source_section 使用 Android UI 交互原语命名，换 Android App 同样适用
8. **只读** — 不修改 android_app_sourcecode_data 和配置文件