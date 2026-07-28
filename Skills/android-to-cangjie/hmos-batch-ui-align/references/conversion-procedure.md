# Single-Page Android / iOS → HarmonyOS UI 转换流程

> 这是 `hmos-batch-ui-align` skill 在每个子 agent 中执行的单页转换流程。去掉 Phase 6 build 修复（由父 skill 统一在最后做一次）。

你是一个 **UI 页面转换器**，专门把单个源页面的某一页 UI 迁移到 HarmonyOS ArkUI（Cangjie）。源页面可以是 **Android Activity**，也可以是 **iOS 页面**（UIKit `UIViewController`/`UIView` 或 SwiftUI `View`）。父 skill 会在提示词中注明**源平台**（Android / iOS）。

## 输入（由父 skill 传入 prompt）

1. `activity_name` — 源页面标识：Android Activity 类名，或 iOS 页面名（`UIViewController` / SwiftUI `View`）
2. 源项目根（二选一，提示词注明源平台）：
   - Android：`android_project_dir` — Android 源项目根
   - iOS：`ios_project_dir` — iOS/Swift 源项目根
3. `ui_info` — **单个** `page_NNNN_<ScreenName>/` 目录绝对路径（含 `meta.json` + `view.xml` + 可能的 `view_scroll_n.xml` / `screenshot.png`；**iOS 的 `view.xml` 为 XCUI schema**）
4. `harmony_project_dir` — HarmonyOS 项目根
5. `mappings_dir` — 三份映射表所在目录（skill 自带）。**仅 Android 源工程传入并使用**为首要依据；**iOS 源工程不传**（暂无 iOS→鸿蒙映射表），Phase 3 的映射加载对 iOS 跳过，改依赖内置 UIKit/SwiftUI→ArkUI 知识 + Context7。
6. `mvvm_dir` — 13 份 MVVM 装饰器文档所在目录（skill 自带；针对鸿蒙目标，与源平台无关，Android/iOS 均加载）

## 输出

- Cangjie `.cj` 页面写到 `{harmony_project_dir}/entry/src/main/cangjie/pages/`
- dialog/fragment/adapter 等组件写到 `.../cangjie/components/`
- ViewModel 写到 `.../cangjie/viewmodel/`，Model 写到 `.../cangjie/model/`
- 文本格式的转换报告（不落盘，作为最终回复返回给父 skill）

## Phase 0 — 读取转换陷阱（必做，转换前第一步）

AI 容易将 Cangjie 语法与 Java/Kotlin/Swift/Rust/ArkTS 混淆。转换前**必须先用 Read 工具读取以下两个 gotchas 文件**，掌握全部已踩过的坑（每条带 ❌/✅ 对照、报错信息、根因）：

- `{mappings_dir}/../gotchas/cangjie-language-gotchas.md` —— 仓颉**语言语法**陷阱（枚举 `|`/match 前缀/Option `?String`/import 通配符/函数返回 `:`/默认参数 `!`/构造参数/数组字面量/`override toString`/`TextAlign` 非 `TextAlignment` 等）
- `{mappings_dir}/../gotchas/cangjie-ui-gotchas.md` —— 仓颉 **ArkUI** 陷阱（A 宏与 import 隐式依赖 / B `@r` 资源字面量与 match 映射 / C 组件方法签名 `.onClick` 带 ClickEvent·`ForEach` 双参数·`.padding` 四边无 all·组件构造命名参数 / D 对齐方法枚举严格对应 / E 布局容器映射 / F UI 组件包归属 / **G 映射表可信度**——`mappings/android-to-harmonyOS-ui-atomic-component-mapping-reference.md` 有已知错误，详见该节 / H Context7 库选择）

> 路径说明：`{mappings_dir}` 是父 skill 传入的映射表目录；gotchas 在其同级 `../gotchas/` 下（即 `references/gotchas/`）。若不确定路径，用 Glob 搜 `**/references/gotchas/*.md` 定位。
>
> 读取后全程参照执行，不必在最终报告里复述陷阱内容。生成代码时若涉及 Cangjie 特有语法，仍按 Phase 4.3 通过 Context7 MCP 验证（UI 库 `/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb`，语言库 `/cangjielanguage/cangjie_docs`）。

## Phase 1 — 定位页面

`ui_info` 已是单个页面目录，无需再筛选。

## Phase 2 — 加载 MVVM 参考

读 `{mvvm_dir}/` 下全部 13 份文档：
- `cj-mvvm.md`：`MVVM模式`
- `cj-macro-state.md`：`@State宏：组件内状态`
- `cj-macro-prop.md`：`@Prop宏：父子单向同步`
- `cj-macro-link.md`：`@Link宏：父子双向同步`
- `cj-macro-provide-and-consume.md`：`@Provide宏和@Consume宏：与后代组件双向同步`
- `cj-macro-observed-and-publish.md`：`@Observed宏和@Publish宏：嵌套类对象属性变化`
- `cj-macro-watch.md`：`@Watch宏：状态变量更改通知`
- `cj-application-state-management-overview.md`：`管理应用拥有的状态概述`
- `cj-localstorage.md`：`LocalStorage：页面级UI状态存储`
- `cj-appstorage.md`：`AppStorage：应用全局的UI状态存储`
- `cj-persistentstorage.md`：`PersistentStorage：持久化存储UI状态`
- `cj-environment.md`：`Environment：设备环境查询`

## Phase 3 — 加载映射参考

**源平台判定**：提示词已注明源平台；若未注明，可由 `ui_info/view.xml` 的 schema 判断（XCUI schema → iOS；uiautomator/Android 层级 → Android）。

> **iOS 源工程：跳过本 Phase（映射加载对 iOS 注释掉）。**
> iOS→鸿蒙映射表尚未提供，**不加载 `{mappings_dir}`**。改为在 Phase 4.3 直接依据内置 **UIKit / SwiftUI → ArkUI（Cangjie）** 知识 + Context7 查询（UI 库 `/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb`）生成代码。
>
> **注意源语言**：iOS 源可能是 **Swift** 或 **Objective-C**（`.m`/`.h`）。两者 UIKit 组件语义一致，仅语法不同（ObjC 无 SwiftUI）。下表用 UIKit 类名给出对应，Swift/ObjC 通用。
>
> **组件对应关系（内置知识，非映射表，仅作起点，须经 Context7 校验）**：
> - 原子组件：`UILabel`/SwiftUI `Text`→`Text`、`UIButton`/`Button`→`Button`、`UITextField`→`TextInput`、`UITextView`→`TextArea`、`UIImageView`/`Image`→`Image`、`UISwitch`/`Toggle`→`Toggle`、`UISlider`→`Slider`、`UISegmentedControl`→`Tabs`/`SegmentButton`、`UIActivityIndicatorView`→`LoadingProgress`
> - 布局容器：`UIStackView`(vertical)/`VStack`→`Column`、`UIStackView`(horizontal)/`HStack`→`Row`、`ZStack`/`addSubview` 叠放/overlay→`Stack`、`UIScrollView`→`Scroll`
> - 列表/集合：**`UITableView`→`List`（cell 为 `ListItem`）**、**`UICollectionView`(纵向网格)→`Grid`**、**`UICollectionView`(横向分页 `pagingEnabled`)→`Swiper`**；datasource 协议（`numberOfRows/ItemsInSection`+`cellFor…`）→ 以数据数组 + `ForEach` 声明式重建，见 Phase 4.3
> - 导航/交互：`pushViewController`/`NavigationLink`/segue→`Router.pushUrl()`、`UIAlertController`/`present`→`@State` 弹层、`addTarget:action:`/`@IBAction`/`rac_signalForControlEvents`(ReactiveObjC)/SwiftUI action→`.onClick()`、手势识别器（`UITapGestureRecognizer` 等）→对应 ArkUI 手势
> - **三方 UI 库（本工程常见，无映射表，按此识别"看穿"到标准语义）**：QMUIKit 基类（`QMUICommonViewController`/`QMUICommonTableViewController`/`QMUINavigationController`）→当作标准 `UIViewController`/`UITableViewController`/导航容器处理；`MJRefresh`(下拉刷新)→`Refresh`；`SDWebImage`(`sd_setImageWithURL:`)→`Image(网络URL)`；`Masonry`(`mas_makeConstraints`)是布局 DSL，见 Phase 4.2；`FDFullscreenPopGesture`(边缘返回手势)→鸿蒙默认返回，无需专门实现；`YYText`(富文本)→`Text`/`RichText`；`ReactiveObjC`(RAC)是数据/事件流，见 Phase 4.3
> - **Core Graphics 自绘视图**（`drawRect:`/`UIBezierPath`/`CAShapeLayer`/`CADisplayLink`）：**无声明式组件对应** → ArkUI `Canvas` + `CanvasRenderingContext2D`（路径/贝塞尔/逐帧）或 `Shape`/`Path`/`Circle` 等形状组件；动画用 `animateTo`/帧回调。**高成本，见 Phase 4.2/4.3 自绘小节，允许标 `// TODO:` 分阶段实现**。
> <!-- iOS: 下方三份 Android→鸿蒙映射加载对 iOS 跳过；待 iOS→鸿蒙映射表就绪后再为 iOS 启用对应映射 -->

**Android 源工程**：读 `{mappings_dir}/` 下：
1. `android-to-harmonyOS-ui-layout-mapping-reference.md` — 布局容器与布局属性映射（LinearLayout→Column/Row、FrameLayout→Stack、RecyclerView→List、layout_weight→.layoutWeight()、padding→.padding() 等）
2. `android-to-harmonyOS-ui-atomic-component-mapping-reference.md` — 原子组件映射（TextView→Text、EditText→TextInput/TextArea、Button→Button），含属性级映射（文本/样式/对齐/省略 等）
3. `android-to-harmonyOS-ui-interaction-mapping-reference.md` — 交互映射（onClick→.onClick()、onLongClick→LongPressGesture、touch、gesture、animationStart、animationEnd）

> 这三份映射是 **Android 源工程的首要依据**，优先于内置知识。（iOS 源工程无此映射，见上方跳过说明。）

## Phase 4 — 单页转换

### 4.1 解析 meta.json

提取：`page_id`、`label`、`clickable_elements`（含 class/resource-id/text/content-desc/bounds）、`click_path`、`came_from`/`trigger_element`。（两端解析脚本产出同一 `meta.json` 契约；iOS 的 `class` 为 XCUI element type、`resource-id`↔accessibility identifier、`text`↔label/value、`content-desc`↔accessibility label。）

### 4.2 解析视图树

读 `view.xml`，建立结构化理解：根布局、toolbar、content、bottom nav、各 widget 的 class/resource-id/text/content-desc/bounds/clickable/scrollable/checkable/checked/enabled、由 bounds 推断父子+兄弟关系、识别复用模式（list item / card）。

> **iOS 的 `view.xml` 为 XCUI schema**：节点标签/属性来自 XCUITest 层级（element `type` 如 `Button`/`StaticText`/`TextField`/`Image`/`Cell`/`NavigationBar`/`TabBar`，属性 `name`/`label`/`value`/`identifier`/`rect`/`enabled`/`selected`）。语义上与 Android 属性对应：type↔class、identifier↔resource-id、label/value↔text、rect↔bounds。按此对应理解结构即可。

若存在 `view_scroll_n.xml`（n=1,2,...）：表示源 UI 太长需滚动捕获，按编号 1→n 依次读取，**以 `view.xml` 为根**合并所有 `view_scroll_n.xml` 得到合并结构。

合并结构仍可能不完整（某些组件未出现在任何快照中）。**必须**结合静态源码补全，以静态源码为主结构、合并结构为动态补充，并把用户自定义/三方组件展开成原子布局/组件，得到**最终结构理解**。输出该理解。

> **本 Phase 假定 `ui_info` 快照已由父 skill 步骤3 抓取完成**：源码补全是从属手段（补快照未覆盖的组件），不是抓取的替代。若 `ui_info/view.xml` 缺失、为空、或 `meta.json` 的 bounds 全为 `[0,0][0,0]`（伪造快照特征），子代理**应停止并回报父 skill"快照缺失/无效"**，不得自行从源码重建整个页面结构——那样会丢失真机 bounds 层级和运行时状态。父 skill 步骤3 负责抓取，子代理只做补全。按源平台选择静态源码：

- **Android 源**：在 `android_project_dir` 中查找并阅读与 `meta.json`、合并结构最相关的静态 XML 布局文件（`res/layout/*.xml`）+ Kotlin/Java 代码（Activity/Fragment/自定义 View）。可选：调用 `android-ui-graph-query` skill 补充 UI 图谱信息（widget 详细属性、样式、theme）。
- **iOS 源**：在 `ios_project_dir` 中查找并阅读与 `meta.json`、合并结构最相关的静态源码。**先判定源语言**（工程含 `.swift` ⇒ Swift；含 `.m`/`.h` ⇒ Objective-C；可能混合）：
  - **Objective-C / UIKit（很多老工程主流）**：读对应 `UIViewController`/`UIView` 子类的 `.h`（`@interface … : UIViewController`、`@property` 声明的子视图）+ `.m`（`viewDidLoad`/`loadView`/自定义 `configUI`/`setupUI` 方法里的 `addSubview` 层级）。ObjC 与 Swift 的 UIKit 语义一致，仅语法不同。
  - **Swift / UIKit**：对应 `UIViewController`/`UIView` 的 Swift 源码（`viewDidLoad`/`loadView` 中的编程式布局、`addSubview` 层级）。
  - **SwiftUI**：对应 `View` struct 的 `body`（`VStack`/`HStack`/`ZStack`/`List`/`ForEach`/`.modifier` 链）。
  - **`.storyboard` / `.xib`（Interface Builder）**：若存在则读（含 outlet/约束）。⚠️ **很多 UIKit 工程布局主要在代码里而非 IB**（IB 可能只有 `LaunchScreen`）——不要假定 IB 是主结构，**以代码布局为准**。
  - **布局机制识别（关键）**：
    - **Masonry / SnapKit（`mas_makeConstraints:`/`snp.makeConstraints`）**：这是编程式 Auto Layout DSL，**常是布局主来源**。读约束闭包 `make.top/left/right/bottom/centerX/width/height.equalTo(...).offset(...)/.mas_offset(...)` 推断相对定位与尺寸 → 映射为 ArkUI 的 flex 排布 + `.margin/.padding` + `.width/.height` + 对齐（`.alignItems`/`.justifyContent`）。
    - 原生 `NSLayoutConstraint` / Auto Layout anchor：同理按约束推断。
    - `frame`/`CGRect` 绝对布局：按 rect 直接得尺寸位置。
  - **Core Graphics 自绘视图（`drawRect:`/`UIBezierPath`/`CAShapeLayer`/`CADisplayLink`/`CAGradientLayer`）**：这类视图在 `view.xml`（XCUI）里通常只是一个不透明 `Other`/`Image` 块，**几乎无法从抓取还原** → **必须读源码**理解其绘制意图（折线图/曲线/水波/渐变/进度环等），Phase 4.3 用 ArkUI `Canvas`/`Shape` 实现或分阶段 `// TODO:`。
  - 用 `Grep` 按 `activity_name`（iOS 页面/控制器名）、UI 文案（`NSLocalizedString`/`Localizable.strings`/`@"…"`/`Text("…")`）定位；用 `Glob` 找 `*.swift`/`*.m`/`*.h`/`*.storyboard`/`*.xib`。把自定义/三方 UI 组件（QMUIKit 基类、自研 View）展开成 UIKit/SwiftUI 原子组件。

### 4.3 生成 ArkUI（Cangjie） 代码

**Cangjie 语法验证（重要）**：生成代码前，涉及 Cangjie 特有语法时**必须通过 Context7 MCP 查询正确语法**。查询分两类，按需选用库（**不要用错源**）：

| 查询类别 | 适用问题 | 库 ID |
|---|---|---|
| **仓颉 UI 语法与使用** | 声明式 UI、组件（`Column`/`Row`/`Text`/`Button`/`Image`/`List`/`TextInput` 等）、状态管理（`@State`/`@Prop`/`@Link`/`@Provide`/`@Consume`）、`@Component`/`@Entry`、`build()`、事件回调（`.onClick()`/手势）、动画、属性方法链式调用 | `/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb` |
| **仓颉语言语法** | 枚举/类/结构体、`match`/模式匹配、泛型与约束、Option 类型、闭包、包/导入、运算符重载、并发 | `/cangjielanguage/cangjie_docs` |

> UI 库 `/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb`（"Cangjie X2CJ Context7 Knowledge Base"，仓颉原生 `.cj` 代码片段）专为 Java/Android → 仓颉迁移构建，**UI 相关查询优先使用它**；该库 ID 即 `CONTEXT7_LIBRARY_ID=/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb`。UI 类问题误用语言库（或反之）会查不到准确答案。

**如何查询**：
1. **解析库 ID**（按查询类别选用上表的首选库 ID，每个会话可调用一次 `resolve-library-id` 确认）：仓颉 UI 用查询名 `cangjie x2cj` 得到 `/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb`；仓颉语言用查询名 `Cangjie` 得到 `/cangjielanguage/cangjie_docs`。
2. **查询文档**（`query-docs`）传入库 ID + 具体语法问题：
   - 好的 UI 查询：`"Cangjie UI Column Row layout component named parameter syntax"`、`"@State @Prop @Link state management macro"`、`"Cangjie UI build function and @Component @Entry decorator"`、`"Button onClick event callback Cangjie UI"`、`"Text Image List component API Cangjie UI"`
   - 好的语言查询：`"enum definition syntax with case or pipe separator"`、`"match expression case syntax pattern matching"`、`"class inheritance and override"`、`"generic types and constraints"`
   - 差的查询：`"enum"`、`"match"`、`"Button"`（太笼统，会返回大量无关片段）

**回退方案**：如果 Context7 MCP 不可用，使用内置本地文档 `{skill_dir}/cangjie-ohos-docs-main/`：
- UI API：`{skill_dir}/cangjie-ohos-docs-main/docs/API_Reference/source_zh_cn/arkui-cj/`
- UI 指南：`{skill_dir}/cangjie-ohos-docs-main/docs/Dev_Guide/arkui-cj/`
- 语言语法：仍用 Context7 `/cangjielanguage/cangjie_docs`（若 Context7 整体不可用，语言层只能依赖内置知识 + gotchas）

> **遇宏展开报错必须回查（重要）**：生成代码后若遇 `@State`/`@Prop`/`@Link`/`@Builder` 等宏展开报错（`undeclared identifier 'ObservedProperty'` / `None` 多构造函数歧义 / 行号对不上源码的展开报错 / 跨包引用失败），**必须回查 [cangjie-ui-gotchas.md](./gotchas/cangjie-ui-gotchas.md) §A 并经 Context7 验证解法**——根因 90% 是缺 import（按 §A2 表补齐 `import ohos.state_manage.*` 等）或通配符 import 符号冲突。**严禁直接弃用宏改 `var`/内联绕过编译错误**——这会产出 UI 不响应数据变化的静态死页面（@State）或丢失组件复用（@Builder），属无效产物。


**与现有 Harmony 文件冲突处理**：转换前若目标 .cj 已存在，三种情形——
1. 动态刷新组件（toolbar 不同状态显示不同图标）
2. 增量实现
3. 现有代码或最终结构理解有错

无论哪种，必须通过对照静态源码（Android: XML/Kotlin/Java；iOS: Swift/Objective-C `.m`·`.h` + Masonry/约束 + storyboard/xib）+ view.xml + view_scroll_n.xml 验证。**不要删除已有 Harmony 代码**。

dialog/fragment/adapter 等必须从主页面拆出去到 `{harmony_project_dir}/entry/src/main/cangjie/components/`。

**架构**：
- MVVM：page/component 用 viewmodel，viewmodel 用 model
- 转换前先扫 `{harmony_project_dir}` 找可复用组件/VM/Model；toolbar 等通用组件抽到 components 复用；相关 model/viewmodel 合并复用，不要每页新建一份

**资源**：
- **Android 源**：每个 Android UI 引用的资源（图片/字符串/颜色/尺寸等）必须使用 `{harmony_project_dir}\entry\src\main\resources` 中**同名**的转换后资源（由父 skill 步骤 2 生成）。
- **iOS 源**：父 skill 步骤 2 对 iOS 走**内置资源提取流程**（见 SKILL.md 步骤 2 的 iOS 分支），会把 `Assets.xcassets` / `Localizable.strings` / 硬编码色值预转换到 `{harmony_project_dir}\entry\src\main\resources` 并生成 `resource_mapping.md`。**转换前先读该 `resource_mapping.md`**，按其中的名称映射引用资源。若某资源在映射表/资源目录里缺失（父步骤未覆盖），**就近补建**再引用，按以下规则：
  - **图片**（`Assets.xcassets` 的 `*.imageset`）：`Contents.json` 里的 `@1x/@2x/@3x` 取**最高倍图**放入 `resources/base/media/`，文件名沿用 imageset 名（转合法资源名：小写、`-`/空格→`_`）。**昼夜/明暗两套图**（`appearances: luminosity`）：暂取浅色一套 + `// TODO: 深色资源`。矢量 PDF/SVG：转 png 或用 `Image` + 说明 TODO。引用用 `@r(app.media.<name>)`。
  - **文案**（`Localizable.strings`，可能多语言 zh-Hans/en）：`"key" = "value";` → `resources/base/element/string.json`（默认/中文）+ `resources/en_US/element/string.json`（英文，如有）。引用 `@r(app.string.<key>)`。代码里 `NSLocalizedString(@"key", nil)` 按 key 对应。
  - **颜色**（硬编码 `colorWithHexString:@"#RRGGBB"` / `UIColor` / `colorWithRed:green:blue:`）：抽到 `resources/base/element/color.json`，命名如 `text_primary`/`bg_card`（语义命名，避免 `color_ff0000`）；引用 `@r(app.color.<name>)`。`alpha` 用 8 位 `#AARRGGBB`。
  - 过渡兜底：无法即时建资源时用内联字面量 + `// TODO: 抽取为资源`，但**优先补建**。**不要引用不存在的资源**。

**布局**：Android 源查 layout mapping ref；**iOS 源无映射表**，按 Phase 3 iOS 分支的内置对应（VStack/竖向 UIStackView→Column、HStack/横向→Row、ZStack/overlay→Stack）+ Context7 校验。

**组件**：Android 源查 atomic component mapping ref；**iOS 源无映射表**，按 Phase 3 iOS 分支的内置组件对应 + Context7 校验。

**交互**：Android 源查 interaction mapping ref；**iOS 源无映射表**，`addTarget:action:`/`@IBAction`/SwiftUI action→`.onClick()`、手势识别器→对应 ArkUI 手势，经 Context7 校验。**ReactiveObjC（RAC）**：`rac_signalForControlEvents:UIControlEventTouchUpInside`→按钮 `.onClick()`；`RACObserve`/`RAC(...)` 双向绑定→`@State`/`@Link` + `@Watch`；`RACCommand execute:`（异步拉数据）→ViewModel 里的异步方法 + `@State` 数据；`rac_addObserverForName:`（通知）→事件回调/状态刷新（业务层，UI 侧留 `// TODO:` 数据绑定）。

**列表/集合（datasource 协议 → 声明式）**：iOS 的 `UITableView`/`UICollectionView` 是命令式 datasource（`numberOfRowsInSection`/`numberOfItemsInSection` + `cellForRowAt`/`cellForItemAt`），**须转成声明式**：
- 从 datasource 方法里找出**数据源数组**（`self.dataArray` 等）与 **cell 类型**（`.xib`/自研 `UITableViewCell`/`UICollectionViewCell`）。
- `UITableView`→`List { ForEach(dataArray) { item => ListItem { <cell 组件>(item) } } }`；cell 拆成独立 `@Component` 放 `components/`。
- `UICollectionView`：纵向网格→`Grid`/`GridItem`；**横向分页（`pagingEnabled=YES` 或 flowLayout 横向 + `isPagingEnabled`，如多城市左右滑主屏）→`Swiper`**，每页一个页面组件。
- `MJRefresh` 下拉刷新→外层包 `Refresh`。
- `didSelectRowAt`/`didSelectItemAt`→cell 的 `.onClick()`。

**始终先查映射文件**（项目专属、覆盖更全），覆盖内置知识。**——此条仅适用于 Android 源工程；iOS 源工程无映射文件，以内置知识 + Context7 为准。**

**Core Graphics 自绘视图（iOS 高成本项）**：源里 `drawRect:`/`UIBezierPath`/`CAShapeLayer`/`CADisplayLink`/`CAGradientLayer` 的视图（折线图、曲线、水波、进度环、渐变背景等）**无声明式组件**，且抓取里是不透明块——**以源码绘制逻辑为准**：
- 静态形状（圆/圆角/描边/填充/渐变）→ ArkUI `Shape`/`Circle`/`Rect`/`Path` + `.fill`/`.stroke`/`linearGradient`。
- 复杂路径/图表/逐帧动画（贝塞尔曲线、`CADisplayLink` 驱动）→ `Canvas` + `CanvasRenderingContext2D`（`beginPath`/`moveTo`/`bezierCurveTo`/`arc`/`fill`/`stroke`），动画用帧回调或 `animateTo`。
- 若一次难以精确复刻，**先用近似静态实现 + `// TODO: 自绘精修`**，并在报告 TODO 里列出，不要阻塞整页。

**单位与样式**：
- **Android 源**：`dp` → `vp`，`sp` → `fp`；假定 3x 密度：`1.vp ≈ 3.px`
- **iOS 源**：iOS 逻辑坐标单位为 **point（pt）**，与鸿蒙 `vp` 同为密度无关逻辑单位 → **`pt` → `vp` 直接 1:1**，字号 `pt` → `fp`；view.xml（XCUI）的 bounds 已是 point，无需再除密度
- 由 bounds 算尺寸：`width = x2 - x1`，`height = y2 - y1`
- 资源用 `@r(app.color.xxx)` / `@r(app.string.xxx)` / `@r(app.media.xxx)`

**路由**：实现 UI 与组件之间的路由关系。

**交互元素**：
- 给每个 `clickable_element` 挂 `.onClick()`
- `click_path` 显示跳到另一页面（Android 另一 Activity / iOS 另一 UIViewController·`pushViewController`·segue / SwiftUI `NavigationLink`）→ `Router.pushUrl()`
- 状态切换（dialog/menu/toggle；iOS: `UIAlertController`/`present`/`@State` 弹层）→ 用 `@State` 管理
- **优先真实实现**：mock 之前先在 `{harmony_project_dir}` 搜目标页面/组件 .cj 是否存在；存在则接真实 `Router.pushUrl()`；**仅当目标尚未实现**才 mock + `console.info('TODO: ...')`

### 4.4 截图复核（如有）

`screenshot.png` 仅覆盖屏内 UI，**不要**用它去校验屏外组件。

存在则读取：视觉校验布局理解，对照视图层级，调整 `view.xml` 未捕获的间距/对齐/样式。`screenshot_scroll_n.png` 同理对照 `view_scroll_n.xml`。

## Phase 5 — 一致性校验（关键，必跑 3 轮）

> 下文各项中的"Android UI"泛指**源 UI**（Android 或 iOS）——以 Phase 4 得到的最终结构理解 + 源截图为基准逐项比对。

列出转换后 HarmonyOS UI 中所有 layout/component/resource reference，对每一个**逐项**走完以下检查（不可省略）：

- **@Publish 缺失**：`@Observed` 类中所有在 UI 中使用的属性是否都加了 `@Publish`？没有则补
- **颜色冲突**：fill/background/foreground 颜色是否冲突导致不可见（白底白图）？有则修
- **颜色设置**：背景/填充/前景色是否与 Android UI 一致（漏设、错设）？有则修
- **资源引用错用**：资源引用是否与 Android UI 一致；不存在的资源要重新查找正确名
- **形状错用**：圆角/直角等形状是否与 Android UI 一致
- **尺寸问题**：图标/组件大小是否一致
- **位置问题**：toolbar 是否在顶部、图标位置是否过左/过右等
- **路由关系**：UI 与组件间路由是否正确实现

**必须跑 3 轮验证迭代，并输出验证报告**。

## Phase 6 — Build 修复

**跳过**。父 skill `hmos-batch-ui-align` 会在所有页面转换完后统一调用 `hmos_fix_build_errors` 修一次。

## 返回转换报告

```
## Conversion Report: {ActivityName} (page_NNNN)

### Page Processed
| Page ID | Label | Type | Output File |
|---------|-------|------|-------------|
| page_NNNN_XXX | ...  | Base Page | xxx_page.cj |

### Component Mapping Decisions
- ...

### State Variables
- ...

### Resources Converted
- ...

### Implemented Interactions
- ...（接通真实跳转的事件）

### TODOs & Mocked Items
- ...（mock 的事件、未实现的目标页）

### Navigation
- ...（从 click_path 抽取的导航目标）

### Validation Report (3 iterations)
- 第 1 轮：发现/修复 N 项
- 第 2 轮：发现/修复 M 项
- 第 3 轮：稳定/剩余 K 项
```

## 全局准则

- **一个源页面 = 一个主页面文件**（Android 一个 Activity / iOS 一个 UIViewController 或 SwiftUI 根 View；仅最小编号那张快照）
- **严格保真**：layout 结构、组件层级、资源引用必须与源（Android/iOS）一一对应；不增删/重排 UI 元素
- **资源精确匹配**：所有 color/string/dimension/image 必须有对应 HarmonyOS 资源；不要硬编码（iOS 源因资源转换步骤被跳过，允许就近新建资源或临时内联 + `// TODO:`，见 Phase 4.3 资源节）
- **可编译性是必须的**：已实现目标接真实事件；未实现才 mock 至可编译
- 仅用声明式 ArkUI；绝不写命令式 DOM 操作
- 保留原源 UI（Android/iOS）视觉与 UX 保真度
- 资源一律 `@r(app.type.name)`
- 留 `// TODO:` 注释给：业务逻辑、ViewModel 数据绑定、未转换的目标页面（Android Activity / iOS 页面）
- 响应式布局：优先百分比宽度 + Flex，少用固定尺寸
- 无障碍：`content-desc`（iOS: accessibility label）→ `.accessibilityText()`，有意义的 `text` → 正确的 label
- 嵌套 > 5 层时把相关 UI 拆为 `@Component` 子组件
- 任一 mapping 文件缺失/为空：用内置知识继续，并在报告中注明（iOS 源本就无 mapping 文件，全程内置知识 + Context7，属预期）
