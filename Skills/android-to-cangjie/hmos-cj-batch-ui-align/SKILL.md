---
name: hmos-cj-batch-ui-align
description: 批量将多个 Android Activity 或 iOS 页面 UI 快照转换为 HarmonyOS Cangjie UI页面。当用户想要将 Android/iOS UI 页面批量迁移到 HarmonyOS 仓颉、将多个 Activity/UIViewController 界面移植为仓颉代码，或对一个页面快照目录（page_NNNN_ScreenName）执行 Android 或 iOS 到鸿蒙的 UI 转换时使用。触发短语包括"把安卓页面迁移到鸿蒙仓颉页面"、"Android UI 转鸿蒙仓颉页面"、"把 iOS 页面迁移到鸿蒙仓颉页面"、"iOS UI 转鸿蒙仓颉页面"、"批量转仓颉"、"hmos-batch-ui-align"，或任何提供了 Android/iOS 项目路径 + 鸿蒙项目路径 + 页面快照目录的请求。
---

# hmos-batch-ui-align — Android / iOS → HarmonyOS Cangjie UI 批量转换

将一组页面快照（每个快照是一个 `page_NNNN_<ScreenName>/` 目录，包含 `meta.json` + `view.xml` + 可选的 `screenshot.png`；源工程可为 **Android** 或 **iOS**）批量转换为遵循 MVVM 架构的 HarmonyOS Cangjie页面。

## 步骤 0 — 环境变量检查（首先执行）

最终构建（步骤 6，通过 `hmos_fix_build_errors`）会**直接从操作系统环境变量**读取 DevEco 路径（macOS/Linux 用 `echo "$VAR"`；Windows PowerShell 用 `$env:VAR`）：

| 变量 | 用途 | 有效条件 |
|---|---|---|
| `DEVECO_HOME` *（或 `DEVECO_CANGJIE_HOME`）* | 步骤 6 统一构建 | 解析到有效的 DevEco 安装路径 |
| `JAVA_HOME` | 步骤3 抓取前装 Android APK 时的 Gradle 构建 | 平台已注入 Gradle 兼容 JDK（如 JDK 17/21，通常 DevEco bundled jbr）。**勿自行 `set JAVA_HOME=...` 覆盖**——系统默认 JDK（如 JDK 25）可能与 Android 工程的 Gradle 版本（如 8.11.1）不兼容，平台注入的值已匹配。若变量未注入且 Gradle 构建报 Java 版本不兼容，询问用户提供 JDK 17/21 路径。 |

如果 `DEVECO_HOME` 和 `DEVECO_CANGJIE_HOME` 都未设置，在继续之前**询问用户** DevEco Studio 的安装路径（建议运行 `ht init` 将其持久化为机器级环境变量）。

`DevEco Studio`中必须配置自定义属性`cangjie.compatible.sdk.location=xxx`，可在 DevEco Studio 中项目设置 → 自定义属性中配置，指向仓颉兼容包路径，以开启仓颉SDK兼容包的使用。

### Context7 MCP 连通检查

使用 `query-docs` 对仓颉 X2CJ 主库（`/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb`）做一次 ping 查询（topic 用 `"ArkUI Column"` 之类即可），验证 Context7 MCP 可达。成功后回显：

```
✅ cangjie context7 mcp 已就绪
```

如失败（超时、鉴权错、工具未找到），**降级为警告而非停止**——回显 `⚠ cangjie context7 mcp 不可达，降级为 gotchas + 本地文档回退`，记录具体错误（提示用户运行 `ht init` 配置 `CONTEXT7_API_KEY`，或检查 context7 MCP server 是否已注册、网络是否可达），然后**继续后续步骤**。Context7 不可用不阻塞流程（后续遇语法问题改用 references/gotchas/*.md + 本地 cangjie-ohos-docs 回退），但会导致部分宏（如 @Component 组合调用）的解法查不到，可能需内联回退（见 gotchas §A2b）。

## 步骤 1 — 解析用户请求

从用户消息中提取 4 个路径（自然语言，无固定格式）：

| 变量 | 含义 | 典型短语 |
|---|---|---|
| `android_project_dir` *（二选一）* | Android 源项目根目录 | "Android project path"、"安卓项目"、"source project" |
| `ios_project_dir` *（二选一）* | iOS/Swift 源项目根目录 | "iOS project path"、"iOS 项目"、"Swift 工程" |
| `harmony_project_dir` | HarmonyOS Cangjie目标项目根目录 | "target Harmony Cangjie project"、"鸿蒙仓颉项目"、"output project" |
| `ui_info_root` | **包含所有 `page_NNNN_*` 子目录的父目录** |"page screenshots and view tree"、"page snapshots"、"page folder" |
| `pages`（可选） | 用户明确列出的页面子集 | 当用户列出 `1. .../page_0001_X` ... 时取这些 |

**源工程二选一**：提供 `android_project_dir`（Android）**或** `ios_project_dir`（iOS）其一。**自动检测源类型**：源工程根目录含 `AndroidManifest.xml` / `build.gradle` ⇒ Android；含 `.xcodeproj` / `.xcworkspace` / `Info.plist` ⇒ iOS。下文凡提到"源工程路径"即指二者中实际传入的那个。

**鸿蒙工程模板类型**：

默认使用**混合工程**模板（仓颉 + ArkTS 混合），除非用户明确要求使用纯仓颉工程：

| 模板 | 说明 | 默认 |
|---|---|---|
| 混合工程 | 仓颉 + ArkTS 混合，EntryAbility 用 ArkTS，页面可混合 ets/cj | ✅ 默认 |
| 纯仓颉工程 | 纯仓颉 UI，无 ArkTS 代码，所有页面用 .cj | 用户明确要求时使用 |

> **判断规则**：用户提及"纯仓颉"、"pure cangjie"、"不使用 ArkTS"、"纯 cj"等关键词时设 `project_template = "cangjie"`。其余情况一律设 `project_template = "hybrid"`。此变量在步骤 2（资源转换/模板初始化）和步骤 5（单页转换）中使用。

**mvvm、gotchas 目录始终使用 skill 内置的相对路径** — **不要**接受用户提供的覆盖：

- mappings：`./references/mappings/` — 三份映射表（布局/原子组件/交互），子代理转换的首要依据。**仅适用于 Android 源工程**（Android→鸿蒙的组件/属性/交互对照）。<!-- iOS: 尚无 iOS→鸿蒙映射表，走 iOS 路径时跳过映射加载（见 conversion-procedure.md Phase 3 的 iOS 分支），改为依赖内置知识 + Context7；映射表就绪后再启用 -->
- mvvm：`./references/mvvm/` — 13 份 MVVM 装饰器文档，子代理 Phase 2 加载（针对鸿蒙目标，与源平台无关，**Android/iOS 均加载**）
- gotchas：`./references/gotchas/` — 仓颉转换陷阱集（语言语法 + ArkUI），子代理 Phase 0 读取（针对鸿蒙目标，与源平台无关，**Android/iOS 均读取**）

> **iOS 源工程下的 mappings**：暂无 iOS→鸿蒙映射表，故 iOS 路径**不加载 mappings**（相关加载在子流程中注释掉/跳过）；mvvm 与 gotchas 仍照常加载。

如果任何必需路径无法从用户消息中提取，**询问用户** — 不要猜测。

> **平台支持说明（重要）**：本 skill 支持 **Android → HarmonyOS** 与 **iOS → HarmonyOS** 两条源工程路径（`android_project_dir` / `ios_project_dir` 二选一，自动检测源类型）。两条路径的能力差异：
> - **步骤 3 页面抓取**：✅ 跨平台。Android 走 `android_parse_fast.py`，iOS 走 `ios_parse_fast.py`，产物契约一致。
> - **步骤 5 单页转换**：✅ 跨平台。iOS 源支持 **Swift 与 Objective-C**（`.m`/`.h`）、UIKit（`UIViewController`/`UIView`）与 SwiftUI（`View`）；布局兼容 **Masonry/SnapKit 编程式约束**、原生 Auto Layout、storyboard/xib、`frame`；识别三方 UI 库（QMUIKit/MJRefresh/SDWebImage 等）与 **Core Graphics 自绘视图**（`Canvas`/`Shape` 实现，高成本）。**但 iOS→鸿蒙映射表尚未提供**——走 iOS 路径时子代理**跳过映射加载**（conversion-procedure.md Phase 3 的映射部分注释掉），改为依赖内置 UIKit/SwiftUI→ArkUI 知识 + Context7；mvvm/gotchas（针对鸿蒙目标）照常适用。
> - **步骤 2 资源转换**：✅ 跨平台（分派实现）。Android 走 `hmos-resources-convert` skill；**iOS 走内置提取流程**（步骤 2B：`Assets.xcassets` imageset→media、`Localizable.strings`→多语言 string.json、硬编码 hex→color.json），产出同一份 `resource_mapping.md`。
> - **步骤 8 增量 UI 对齐**（`hmos-incremental-ui-align`）：⚠️ **仅支持 Android↔鸿蒙双端截图对比**。iOS 路径**跳过步骤 8**。
>
> 简言之：**iOS 源工程可端到端走"抓取 → 资源转换 → 单页转换 → 统一构建"（增量对齐步骤 8 暂缺）；单页转换暂无映射表（退化为内置知识 + Context7）。**
> <!-- TODO(ios-followup): (1) 补 iOS→鸿蒙映射表（布局/原子组件/交互），使步骤 5 不再退化为纯内置知识；(2) 把步骤 2B 的 iOS 资源提取抽成独立 skill/脚本（`hmos-ios-resources-convert`），并补深色/矢量图；(3) 为 iOS 适配步骤 8 增量对齐（iOS 端截图导航）；(4) 届时评估是否把 `android_project_dir` 统一更名为中性的 `source_project_dir`。另：`agents/logic-coder/cangjie-migration-plan.md` 的 plan 模板仍把源工程描述为 android_project_dir/java_project_dir，后续一并 iOS 化。 -->

## 步骤 2 — 资源转换

无论源平台，本步骤都产出 `${harmony_project_dir}/resource_mapping.md`（供步骤 5 子代理引用）。按源平台分派：

### 2A — Android 源工程（通过 `hmos-resources-convert` skill）

调用 `hmos-resources-convert` skill，传入以下参数：
1. **Android 项目路径** = `android_project_dir`
2. **HarmonyOS Cangjie 项目输出路径** = `harmony_project_dir`
3. **resource_mapping_path** = 在 `harmony_project_dir` 下生成资源映射文档，路径为 `${harmony_project_dir}/resource_mapping.md`
4. **鸿蒙工程模板类型** = `project_template`（步骤 1 中判定：`"hybrid"` = 混合工程（默认），`"cangjie"` = 纯仓颉工程）。`hmos-resources-convert` 会根据此值选择对应模板初始化鸿蒙工程。

> **模板传递规则**：`hmos-resources-convert` skill 内置 `Hybrid-Template/` 和 `Cangjie-Template/` 两个模板，默认使用混合工程模板。当 `project_template = "cangjie"` 时，在调用提示中明确告知"使用纯仓颉工程模板（Cangjie-Template）"；否则告知"使用混合工程模板（Hybrid-Template，默认）"。

此 skill 批量转换 Android 资源（字符串、颜色、drawable、图片等）为 HarmonyOS 资源格式，并生成映射文档。

### 2B — iOS 源工程（内置提取流程）

> `hmos-resources-convert` 仅支持 Android 资源体系，iOS 暂无专用转换器。iOS 资源量往往很大（`Assets.xcassets` 可含数百个 imageset），**不能**留给逐页子代理零散处理——否则重复劳动、命名不一致。因此在此**先批量预转换一次**。<!-- TODO(ios-followup): 抽成独立 `hmos-ios-resources-convert` skill / 脚本 -->

因涉及大量文件读写，**派发一个 `general-purpose` 子代理**执行以下工作，产出 `${harmony_project_dir}/resource_mapping.md`：

**0. 初始化鸿蒙工程模板（如需要）**：

检查 `harmony_project_dir` 是否已存在且非空（即包含 `AppScope/`、`entry/`、`build-profile.json5` 等文件或目录）。如果已存在，**用 `Glob entry/src/main/cangjie/**/*.cj` 列出已有 .cj 文件**：若存在业务 .cj（内容 ≠ 模板骨架，或模板无同名文件的 .cj，如 `pages/*.cj`、`components/*.cj`），**禁止复制模板覆盖**（会清空业务页面，实测发生过），直接跳过模板初始化进入下方资源提取；若只有模板骨架文件（内容 == 模板同名文件）则可重新复制模板。只有当输出路径不存在或为空时才复制模板。模板骨架文件清单见 `hmos-resources-convert` SKILL.md Step1。

根据步骤 1 中判定的 `project_template` 变量，从 `hmos-resources-convert` skill 的 template 目录复制对应模板：

```
混合工程（默认）：模板来源 ../hmos-resources-convert/template/Hybrid-Template/
纯仓颉工程：      模板来源 ../hmos-resources-convert/template/Cangjie-Template/
```

- 将整个模板目录复制到 `harmony_project_dir`
- 保留模板的目录结构（AppScope、entry、hvigor 等）
- 主要资源目标目录是：`<harmony_project_dir>/entry/src/main/resources/`

1. **图片**（`Assets.xcassets/**/*.imageset`）：读每个 imageset 的 `Contents.json`，取**最高倍图**（优先 `@3x`，无则 `@2x`/`@1x`）复制到 `${harmony_project_dir}/entry/src/main/resources/base/media/`，文件名沿用 imageset 名并规整为合法资源名（小写、`-`/空格→`_`、去非法字符）。**昼夜/明暗两套**（`appearances: luminosity`）先取浅色 + 记 TODO 深色。矢量 PDF/SVG 记 TODO（转 png 或后续处理）。
2. **文案**（`Localizable.strings`，含各 `*.lproj` 语言）：`"key" = "value";` 解析后写入 `resources/base/element/string.json`（默认/中文 `zh-Hans`）；其他语言（如 `en`）写 `resources/en_US/element/string.json`。key 保持原样。
3. **颜色**：扫源码中硬编码色值（`colorWithHexString:@"#…"`、`colorWithRed:green:blue:alpha:`、`Assets.xcassets` 的 `*.colorset`）汇总去重，写入 `resources/base/element/color.json`，用**语义命名**（如 `bg_card`/`text_primary`），alpha 用 8 位 `#AARRGGBB`。
4. **生成 `resource_mapping.md`**：三张表（图片/文案/颜色）记录「iOS 原始名/值 → HarmonyOS 资源名 → `@r(app.type.name)` 引用」，并列出所有 TODO（深色图、矢量图、未能自动命名的颜色）。

> 若 iOS 工程无 `Assets.xcassets`（资源以散图/常量为主），子代理据实处理并在 `resource_mapping.md` 注明；逐页子代理遇到映射表缺失项时按 conversion-procedure.md Phase 4.3「资源」小节就近补建。

## 步骤 3 — 页面探索（通过 `hmos-ui-capture-crawl` skill → 强制 Bash 触发）

**调用 `hmos-ui-capture-crawl` skill** — 它是 BFS 页面爬取的唯一真实来源，按源工程类型派发到 `android_parse_fast.py`（Android）或 `ios_parse_fast.py`（iOS）。页面爬取使用下方子步骤 3 中的 Bash 命令强制触发，不要跳过。

> **无设备前置检测（重要，Android 源工程）**：抓取前先运行 `adb devices`。若返回空（无 Android 设备在线），**不要手工创建/伪造 `page_*` 快照目录**——合成快照（缺 `screenshot.png`、`meta.json` 的 `bounds` 全为 `[0,0][0,0]`、`view.xml` 直接从源 `res/layout` 复制）违反本 skill 的页面契约（子代理步骤5 的输入硬性要求每个 `page_NNNN_<ScreenName>/` 含真实 `meta.json` + `view.xml`，bounds 由这些文件提供，伪造的全零 bounds 会让子代理无法推断组件层级）。无设备时正确的做法是：**在本节点 stdout 输出一行 `PENDING-DEVICE: 无 Android 设备，无法做真机页面抓取` 并停止后续步骤**，等待用户接入设备后续跑。**禁止以"无设备"为由跳过步骤6 构建**——步骤6 仅依赖 DevEco 环境变量，不依赖设备（见步骤6）。

1. 检查 `ui_info_root` 是否已包含 `page_*` 子目录。如果是，告知用户"N 个页面快照已存在，跳过探索"，并跳过此步骤。

> **无快照且有设备时必须抓取（重要，Android 源工程）**：若 `ui_info_root` 下无 `page_*` 子目录，且 `adb devices`（Android）或对应 iOS 检测显示有设备在线，**必须执行子步骤4 的抓取脚本**（`android_parse_fast.py` / `ios_parse_fast.py`），**禁止跳过抓取直接走源码转换**。源码转换（步骤5 子代理读 `res/layout/*.xml`）是抓取失败后的回退，不是抓取的替代——直接源码转换会丢失真机 bounds 层级、运行时状态、动态组件等关键信息。

> **抓取结果的两种合规标记（后端 capture-gate 据此区分"合规未抓"与"违规跳过"，必须严格按场景输出）**：
> - **场景 A — 无设备**（`adb devices` 返回空，或设备掉线）：在本节点 stdout 输出一行 `PENDING-DEVICE: <具体原因，如"无 Android 设备在线">`，并**停止后续转换步骤**（不要走源码回退继续转页面）。等待用户接入设备后续跑。
> - **场景 B — 有设备但抓取脚本执行失败**（App 未安装/`android_parse_fast.py` 报错/设备中途掉线）：在本节点 stdout 输出一行 `CAPTURE-FAILED: <具体原因，如"App com.wemaka.weatherapp 未安装，Gradle 构建失败：Java 25 与 Gradle 8.11.1 不兼容">`，**允许走 source-layout fallback 继续步骤5 转换**（源码回退在此场景是合规的）。报告标注 "capture failed, source-layout fallback"。
>
> **禁止混淆两场景**：无设备不得用 CAPTURE-FAILED（应 PENDING-DEVICE 停止）；抓取失败不得用 PENDING-DEVICE（应 CAPTURE-FAILED 后继续回退）。两个标记后**必须跟非空原因文本**（`CAPTURE-FAILED:` 后不可为空）。任何场景都**禁止静默跳过抓取走源码转换**——无快照且无任一标记，后端 capture-gate 判违规 WARNING。
2. **判定源工程类型**：源工程根目录含 `.xcodeproj`/`.xcworkspace`/`Info.plist` → **iOS**；含 `AndroidManifest.xml` → **Android**。据此选择下方对应的抓取脚本。（注意上文「平台支持说明」：iOS 端到端可走"抓取→资源转换(2B)→单页转换→构建"，仅**步骤 8 增量对齐**跳过，且步骤 5 暂无 iOS 映射表。）

> **iOS 抓取前置与局限（重要）**：① 抓取覆盖依赖 App 真实界面——若 App 需**定位权限 / 网络 / 已选城市**等才有内容，请先在模拟器里授予权限、联网、进入到有数据的界面，否则只会截到权限弹窗/空态；`--manual` 手动模式可人工导航到目标页再采集。② **Core Graphics 自绘视图**（折线图、曲线、水波等）在 `view.xml`（XCUI）里是不透明块，抓取无法还原——这类页面**以源码为准**（见 conversion-procedure.md Phase 4.2/4.3 自绘小节）。③ 多城市"左右滑"等**分页容器**在快照里是并列页，理解为 `Swiper`。④ `restart_to_root` 对会恢复上次界面的 App 不可靠（见 `IOS_CAPTURE_DESIGN.md` §4.4/§4.8）。
3. **确定目标 App 标识**：
   - Android：包名 `package`。用户未提供时，从 `AndroidManifest.xml` 提取 `package` 属性；仍无法获取则询问用户。
   - iOS：bundleId。用户未提供时，从 iOS 工程 `Info.plist` 提取 `CFBundleIdentifier`；仍无法获取则询问用户。
4. 通过 Bash 执行（路径相对于本 skill 目录；如从其他位置运行，使用兄弟 skill 的绝对路径）：

   **强制执行**：若子步骤1 判定无已有快照，且有设备在线，本子步骤必须执行。不要用"源码已足够"为由跳过抓取——真机 bounds/运行时状态/动态组件信息源码无法提供。

   **Android：**
   ```
   python ../hmos-ui-capture-crawl/scripts/android_parse_fast.py --package <package_name> --output <ui_info_root_absolute_path>
   ```
   通过 ADB 连接 Android 模拟器/真机，BFS 遍历所有可达页面。

   **iOS（前置：先启动 WebDriverAgent，确认 `GET /status` 就绪）：**
   ```
   python ../hmos-ui-capture-crawl/scripts/ios_parse_fast.py --bundle-id <bundleId> --output <ui_info_root_absolute_path>
   ```
   通过 WDA 驱动 iOS 模拟器/真机，BFS 遍历所有可达页面。真机需加 `--udid <udid>`（模拟器可省，自动选 booted 模拟器）；WDA 非默认地址时加 `--wda-url <url>`。真机授权受限，见 `../hmos-ui-capture-crawl/IOS_CAPTURE_DESIGN.md` §4.5。

   两个脚本产物契约完全一致：每页 `screenshot.png`、`view.xml`、`meta.json` 存入 `page_NNNN_<ScreenName>/`，并在 `ui_info_root` 下生成 `index.json` 和 `report.html`（iOS 的 `view.xml` 为 XCUI schema）。
5. 执行后，确认 `ui_info_root` 下已生成 `index.json`。如果没有，报告错误并中止。

## 步骤 4 — 发现页面

如果用户未明确列出页面：在 `ui_info_root` 下使用 Glob `page_*_*` 查找所有页面子目录，按名称排序（`page_0001_*` 排在最前）。

如果用户明确列出了页面（如"1. .../page_0001_MainActivity ... 19. .../page_0019_MainActivity"）：使用用户的列表。

发现后，通过 `TaskCreate` 为每个页面创建任务以跟踪进度。

## 步骤 5 — 逐页转换

**对每个页面**，调用 Agent 工具（`subagent_type: general-purpose`）执行转换。提示词必须包含：

1. 该页面的 `ui_info` 绝对路径（`{ui_info_root}/page_NNNN_<ScreenName>`）
2. **源工程路径与源平台**：Android 传 `android_project_dir` 并注明"源平台：Android"；iOS 传 `ios_project_dir` 并注明"源平台：iOS"。以及 `harmony_project_dir`。
3. **工程模板类型** = `project_template`（步骤 1 中判定）。注明"工程模板：混合工程（hybrid）"或"工程模板：纯仓颉工程（cangjie）"。子代理据此决定页面文件格式：混合工程下页面可为 `.cj` 或 `.ets`，纯仓颉工程下所有页面必须为 `.cj`。
4. **mvvm、gotchas 两个目录的绝对路径**（skill 内置，Android/iOS 均传）。**mappings 目录**：仅 **Android** 源工程时传入并作为首要依据；**iOS** 源工程时**不传 mappings**（暂无 iOS→鸿蒙映射表），并在提示词中明确注明"**iOS 源：跳过映射加载，改依赖内置 UIKit/SwiftUI→ArkUI 知识 + Context7**"。
5. **将 `references/conversion-procedure.md` 的完整内容复制为子代理的工作指令**（用 Read 读取后粘贴到提示词中）。该文件已内置 Phase 0（指令子代理 Read gotchas 全文）、Phase 3 的 iOS 映射跳过分支、和 Phase 4.3（Context7 查询规则 + 回退方案），故陷阱、映射跳过与查询规则无需额外向子代理传递。

为什么使用子代理：单页转换需要读取大量映射/MVVM/gotchas 文档 + 源码（Android 的 Kotlin/Java+XML 或 iOS 的 Swift+storyboard/xib）。子代理隔离上下文，避免主会话过载。

收到子代理的转换报告后，将简要摘要追加到累计报告中，并将对应任务标记为已完成。

**串行执行** — 不要并行化（多个子代理同时修改同一个鸿蒙Cangjie项目会产生冲突）。

所有页面转换完成后，鸿蒙项目 `main_ability.cj` 文件的 `onWindowStageCreate` 方法中的 `windowStage.loadContent("MainPage")`参数替换为主页面类名。

## 步骤 6 — 统一构建修复（不可跳过）

**不可跳过**：本步骤必须执行，无论步骤3 用真机抓取还是因无设备而走 PENDING-DEVICE 终止（即使部分页面转换已完成，已转换的页面仍须经过构建验证）。步骤6 仅依赖 DevEco 环境变量（`DEVECO_HOME`/`DEVECO_CANGJIE_PATH`，平台已注入且路径已校验存在），**不依赖任何设备**（不需要 ADB 安卓设备，也不需要 hdc 鸿蒙设备）。

所有页面转换完成后，**仅在最后调用一次** `hmos_fix_build_errors` skill（传入 `harmony_project_dir`）使整个项目编译通过。不要逐页修复（浪费资源，且子代理被指示跳过此步骤）。

**若 build.py 运行后报 environment blocker**（如"DevEco Studio 不存在"），才允许在报告标注 PENDING 并**如实**记录 build.py 输出的阻塞原因——不得以"无 ADB 设备"或"DevEco unavailable"为由跳过，除非 build.py 实际运行后报此错。**禁止在未运行 build.py 的情况下声称 DevEco 不可用。**

> 平台后端在本节点执行后会运行 build-gate 检查 `<harmony_project_dir>/build.log` 是否存在且非空。若缺失或为空（步骤6 被跳过），gate 会自动触发一次 build.py 补跑并向节点 stdout 记录 WARNING（节点6 `build` 会再做完整 build-fix 兜底）。因此跳过步骤6 不可行——gate 会自动补上并留下记录。

**重要：** 编译报错信息不一定准确，修复前必须查询context7检查是否有误。

## 步骤 7 — 汇总报告

**产物核对（硬约束）**：报告中的"产出文件"清单必须与 `<harmony_project_dir>/entry/src/main/cangjie/` 实际文件系统逐一核对——生成报告前用 `Glob cangjie/**/*.cj` 列出实际存在的 `.cj` 文件，报告中只描述**实际产出**的文件。**禁止描述未产出的文件**（如声称"搜索面板 UI 已创建"但 `components/` 目录为空）。每个声称产出的文件必须给出相对路径且文件真实存在；逐页结果表的"输出文件"列若为空或路径不存在，该页状态必须标 `✗` 而非 `✓`。若某计划产出未实际完成，在"手动后续待办"如实标注"未产出"，不得在"产出文件"清单中描述。

输出概览：

```
## 批量转换概览
- 处理页面数：N
- 成功：M   失败/部分完成：K
- 最终构建状态：SUCCESS / PARTIAL

### 逐页结果
| 页面 | Activity | 输出文件 | 状态 |
|---|---|---|---|
| 0001 | MainActivity | pages/MainPage.cj | ✓ |
| ... | | | |

### 手动后续待办
- （汇总各子报告中的 mock 项 / 未实现导航 / 业务逻辑）
```

## 步骤 8 — 增量 UI 对齐（可选，通过 `hmos-incremental-ui-align` skill）

在批量转换完成且构建通过后，调用 `hmos-incremental-ui-align` skill 对转换结果做像素级视觉对齐验证。此步骤通过双端运行时截图对比发现静态转换无法捕获的视觉差异（颜色偏差、对齐错误、间距问题、缺失交互状态等）。

> **iOS 源工程：跳过本步骤。** `hmos-incremental-ui-align` 仅支持 **Android↔鸿蒙**双端截图导航对比，暂未适配 iOS 端截图导航。iOS 路径下跳过本步骤，并在汇总报告中提示"如需像素级对齐，待 iOS 增量对齐适配后再运行"。<!-- TODO(ios-followup): 适配 iOS 端（WDA 驱动）的增量 UI 对齐 -->

### 触发条件

此步骤为**可选步骤**，需要以下前置条件全部满足：

| 前置条件 | 检查方式 |
|---|---|
| Android 设备/模拟器已连接且 App 已安装 | `adb devices` 确认有设备在线 |
| HarmonyOS 模拟器/真机已连接且 App 已部署 | `hdc list targets` 确认有设备在线 |
| `GLM_API_KEY` 环境变量已设置 | `$env:GLM_API_KEY`（Windows）/ `echo $GLM_API_KEY`（Unix）非空 |
| `DEVECO_CANGJIE_HOME` 环境变量已设置 | 路径存在且指向有效的仓颉 SDK |

如果任何条件不满足，跳过此步骤并在汇总报告中提示"如需像素级对齐，请配置环境后手动运行 `hmos-incremental-ui-align`"。

### 调用方式

调用 `hmos-incremental-ui-align` skill，传入以下参数：

1. **android_project_dir** = 步骤 1 的 `android_project_dir`
2. **harmony_project_dir** = 步骤 1 的 `harmony_project_dir`（已包含批量转换生成的仓颉代码）
3. **capture_output_dir**（可选）= 默认 `<harmony_project_dir>/.hometrans/capture_output`

此 skill 会：
1. 在 Android 和 HarmonyOS 双端自动导航到每个页面并截图
2. 逐组件对比双端 UI 差异，生成 `UI_comparison.md` 差异表
3. 生成 `fix_checklist.md` 修复清单
4. 逐项修复视觉差异
5. 重新构建验证

### 输出

增量对齐完成后，将结果追加到步骤 7 的汇总报告中：

```
### 增量 UI 对齐结果
- 对齐页面数：N
- 发现差异项：K
- 已修复：J   未修复：K-J
- 对齐后构建状态：SUCCESS / PARTIAL
```

## 关键约束

- **绝不**让逐页子代理调用 `hmos_fix_build_errors`；仅在步骤 6 中统一执行一次。
- 如果用户的 `harmony_project_dir` 缺少 `entry/resources` 子目录或目标项目不存在，停止并询问 — 不要生成代码。
- 如果输入路径是 Windows 路径（含反斜杠），原样传递给子代理即可；内部的 Read/Glob 支持它们。
- 步骤 8 为可选步骤，前置条件不满足时跳过，不阻塞批量转换流程。
