---
name: hmos-cj-resources-convert
description: 将源端平台（Android 或 iOS）项目资源转换为鸿蒙项目资源。当用户想要迁移、转换或传输资源文件（字符串、颜色、尺寸、图片、drawable、图标等）从 Android 或 iOS 项目到鸿蒙项目时使用此 skill。当用户提到 Android→鸿蒙或 iOS→鸿蒙迁移涉及资源文件、限定符目录（如 drawable-hdpi、values-zh、Assets.xcassets、.lproj）或资源格式转换（XML/JSON→JSON）时也触发。即使是部分提及"Android 资源转鸿蒙"、"iOS 资源转鸿蒙"、"Assets.xcassets 转鸿蒙"、"迁移 Android res"、"迁移 iOS Assets"都应触发此 skill。
---

# 源端平台到鸿蒙资源转换器

本 skill 将**源端平台**（Android 或 iOS）的资源文件转换为鸿蒙项目使用的资源格式。每次运行只支持一个源端平台——根据传入的项目路径推断（见 Step 0）。

**源端-目标端模型**：本 skill 将鸿蒙（目标端）与且仅与一个源端平台对齐——**Android 或 iOS 二选一**，不支持同时双端。

- **Android 源端**：尝试构建 APK 并用 apktool 反编译，以获取完整的合并资源集（包含所有库依赖）。如果构建失败或没有 APK，则回退到直接从项目源码 `res/` 目录转换。
- **iOS 源端**：扫描 Xcode 工程的 `Assets.xcassets`（imageset、colorset、appiconset）、`Localizable.strings` / `.xcstrings`（String Catalog）、字体文件和原始资源。不需要反编译——iOS 源码资源可直接访问。

两种情况下，除了标准转换报告外，还会在用户指定的 `resource_mapping_path` 生成一份专属的源端资源 ↔ 鸿蒙资源映射 markdown 文档。

## 输入参数

1. **源端项目路径** — 源端项目的根目录。二选一：
   - **`android_project_dir`** — Android 项目根目录（包含 `build.gradle` 或 `build.gradle.kts`）。传入此项 → 源端平台 = Android。
   - **`ios_project_dir`** — iOS 项目根目录（包含 `.xcodeproj` 或 `.xcworkspace`）。传入此项 → 源端平台 = iOS。
   - 必须且只能传入一个。如果两个都传，问用户哪个是源端。如果都不传，问用户提供一个。
2. **鸿蒙项目输出路径** — 新鸿蒙项目的创建位置
3. **resource_mapping_path** — 记录源端资源清单和源端 ↔ 鸿蒙映射详情的 markdown 文件完整输出路径。请用中文写入此文件。
4. **Android apk path**（可选，仅 Android）— 上方"android_project_dir"对应的 apk 文件完整路径。如果传入此项，则从 Step 3 开始执行下方工作流。
5. **iOS .ipa path**（可选，仅 iOS）— .ipa 文件的完整路径。如果传入，可解压提取 `Assets.car` 和 bundled 资源。否则直接使用源码文件转换。

## 工作流

### Step 0: 确定源端平台

根据传入的项目路径确定源端平台：
- 如果传入 `android_project_dir` → 源端平台 = **Android** → 设 `{source}` = `android`，`{source_project_dir}` = `android_project_dir`。
- 如果传入 `ios_project_dir` → 源端平台 = **iOS** → 设 `{source}` = `ios`，`{source_project_dir}` = `ios_project_dir`。
- 如果两个都传 → 问用户哪个是源端。
- 如果都不传 → 问用户提供一个。

后续所有步骤按 `{source}` 分支。Android 路径走现有 Step 1-5（构建 APK → 反编译 → 转换）。iOS 路径跳过构建/反编译，直接从源码文件转换（Assets.xcassets、.strings/.xcstrings、字体、原始资源）。

### Step 1: 初始化鸿蒙工程

**跳过条件（必须严格检测，禁止覆盖业务代码）**：复制前，按以下顺序检测鸿蒙输出路径：

1. 若输出路径不存在或为空 → 复制模板（首次初始化）。
2. 若输出路径已存在且非空（含 `AppScope/`、`entry/`、`build-profile.json5`）→ **进一步用 `Glob entry/src/main/cangjie/**/*.cj` 列出已有 .cj 文件**：
   - 若存在**业务 .cj**（即内容 ≠ 模板骨架文件的 .cj——模板骨架文件见下方"模板骨架文件清单"，内容与之相同的视为骨架）→ **禁止复制模板覆盖**，直接跳过模板初始化进入 Step 2。复制模板会把 `entry/src/main/cangjie/` 下已有的业务页面文件（如 `pages/MainPage.cj`、`components/*.cj`）覆盖回骨架，造成数据丢失（实测 task-009e460e：4 个 UI 页面被清空）。
   - 若只有模板骨架文件（无业务 .cj）→ 可重新复制模板（如修复骨架），不丢业务。
3. 若存在但仅含部分骨架 → 按 (2) 判定。

**模板骨架文件清单**（用于区分骨架 vs 业务文件，内容与之相同即为骨架）：
- Hybrid-Template：`entry/src/main/cangjie/index.cj` + `entry/src/main/cangjie/main_page.cj` + `entry/src/main/cangjie/types/libohos_app_cangjie_entry/` 下文件
- Cangjie-Template：`entry/src/main/cangjie/ability_stage.cj` + `entry/src/main/cangjie/main_ability.cj`

> **判定方法**：对每个 `.cj` 文件，读取其内容与对应模板（`<skill_dir>/template/{Hybrid|Cangjie}-Template/` 下同名文件）内容对比——内容相同=骨架（可被覆盖），内容不同=业务文件（**禁止覆盖**）。若某 .cj 在模板无同名文件（如 `pages/MainPage.cj`、`components/*.cj`），一律视为业务文件，禁止覆盖。`types/` 下的非 `.cj` 文件（如 `.d.ts`/`.json5`）若有非模板同名，也视为业务文件，禁止覆盖。

**鸿蒙工程模板选择（混合工程 vs 纯仓颉工程）**：

内置两个鸿蒙工程模板，默认使用**混合工程**模板，除非用户明确要求使用纯仓颉工程：

| 模板 | 路径 | 说明 | 默认 |
|---|---|---|---|
| 混合工程 | `<skill_dir>/template/Hybrid-Template/` | 仓颉 + ArkTS 混合，EntryAbility 用 ArkTS，页面可混合 ets/cj | ✅ 默认 |
| 纯仓颉工程 | `<skill_dir>/template/Cangjie-Template/` | 纯仓颉 UI，无 ArkTS 代码，所有页面用 .cj | 用户明确要求时使用 |

> **判断规则**：用户提及"纯仓颉"、"pure cangjie"、"不使用 ArkTS"、"纯 cj" 等关键词时使用 `Cangjie-Template`。其余情况一律使用 `Hybrid-Template`。

需要初始化时，将对应模板目录复制到输出路径：

```
混合工程（默认）：模板来源 <skill_dir>/template/Hybrid-Template/
纯仓颉工程：      模板来源 <skill_dir>/template/Cangjie-Template/
```

- 将整个模板目录复制到目标路径
- 保留模板的目录结构（AppScope、entry、hvigor 等）
- 主要资源目标目录是：`<output>/entry/src/main/resources/`

### Step 2: 准备源端资源

#### Android 源端（Step 2-Android）：尝试构建 Android APK

尝试构建 Android 项目以生成包含所有合并资源（源码 + 库依赖 + 生成资源）的 APK。反编译后的 APK 是理想的数据源，因为它包含一切——但构建并不总是可行。

1. 问用户用哪个 Gradle 构建变体（如 `assembleDebug`、`assembleRelease`、`assembleFossDebug`）。用户无偏好时默认 `assembleDebug`——debug 构建包含所有未优化的资源。

2. 运行构建：
```bash
cd <android_project_dir>
./gradlew <variant>
```

3. **如果构建成功**：在 `<android_project_dir>/app/build/outputs/apk/` 定位 APK。如果有多个 APK，优先 debug 变体。记录 `build_status = "success"`，进入 Step 3（反编译）。

4. **如果构建失败**：记录构建错误输出和 `build_status = "failed"`。同时检查 `<android_project_dir>/app/build/outputs/apk/` 是否已有之前构建的 APK。如果找到已有 APK，使用它并记录 `build_status = "failed_using_cached_apk"`。如果完全没 APK，跳过 Step 3，直接用源码 `res/` 目录进入 Step 4。设 `resource_source = "source_res"`。

优先用反编译 APK 的原因：它包含源码和库依赖（AAR、Maven 产物）的所有合并资源。回退到源码 `res/` 时，库资源会缺失，意味着部分资源引用可能无法解析。转换报告会明确标注这种情况。

#### iOS 源端

iOS 源端不需要此步骤——无需构建，直接进入 Step 3-iOS 扫描源码资源。

### Step 3: 准备资源源（Android 反编译 APK / iOS 扫描 Assets）

#### Android 源端（Step 3-Android）：用 apktool 反编译 APK（无 APK 则跳过）

如果有 APK（构建成功或缓存已有），反编译它：

```bash
java -jar <skill_dir>/tools/apktool_3.0.1.jar d <apk_path> -o <decompiled_output_path>
```

本 skill 在 `tools/` 目录内置了 `apktool_3.0.1.jar`。系统 PATH 中必须有 Java。

反编译输出 `<decompiled_output_path>/res/` 包含**完整合并资源集**。设 `resource_source = "decompiled_apk"`，以此为转换源。

如果没有 APK，跳过此步骤。转换源将是项目源码 `res/` 目录（通常是 `<android_project_dir>/app/src/main/res/`）。设 `resource_source = "source_res"`。

#### iOS 源端（Step 3-iOS）：扫描 Xcode 工程资源

iOS 源端不需要反编译——所有资源在 Xcode 工程中可直接访问。扫描 iOS 工程定位所有资源源。

**关键 — 识别多 target：** iOS 项目可能包含多个 target（主 App + Extension）。首先解析 `project.pbxproj` 中的 `PBXNativeTarget`，按 `productType` 分类：
- `com.apple.product-type.application` → 主 App target
- `com.apple.product-type.app-extension` → Extension target（Share、Widget、Notification 等）
- `com.apple.product-type.application.watchapp` / `watchkit-extension` → Watch target（跳过，仓颉项目不支持 wearable 设备）
- `com.apple.product-type.bundle.unit-test` / `bundle.ui-testing` → 测试 target（跳过）

默认只转换主 App target 的资源。如果用户需要转换 Extension 资源，参见下方「多 target 资源转换」规则。

**主 App target 资源扫描：**

1. **Assets.xcassets** — 主资源目录。定位它：
   - `<ios_project_dir>/*/Assets.xcassets`（glob，通常在 app target 文件夹下）
   - 也检查 `<ios_project_dir>/*/*.xcassets`（可能多个 xcassets，如 `AppIcons.xcassets`、`Icons.xcassets`）
   - 在其中找：`*.imageset/`（含 @1x/@2x/@3x 的图片集）、`*.colorset/`（颜色集）、`*.appiconset/`（应用图标）、`*.imageset/` 含矢量 PDF（单比例矢量）

2. **字符串文件** — 定位所有本地化文件：
   - `<ios_project_dir>/**/*.strings`（传统按语言 .strings 文件，通常在 `*.lproj/` 文件夹下）
   - `<ios_project_dir>/**/*.xcstrings`（Xcode 15+ String Catalog，JSON 格式）
   - `<ios_project_dir>/**/*.stringsdict`（复数变体，plist XML 格式）

3. **字体文件** — 定位自定义字体：
   - `<ios_project_dir>/**/*.{ttf,otf,ttc}`（glob 字体文件，可能在 Resources/ 或 fonts/ 文件夹下，也可能在 submodules/ 中）

4. **原始资源 / bundled 文件** — 定位非 Asset Catalog 资源：
   - `<ios_project_dir>/**/*.{json,plist,mp3,caf,m4a,wav,mp4,mov}`（随 App 打包的数据/音频/视频文件）
   - 也扫描 `*.tgs`（Lottie 动画压缩包）、`*.alticon` 目录（备选图标）
   - 如果能通过 `project.pbxproj` 访问，检查 Xcode 工程的"Copy Bundle Resources"构建阶段

5. **LaunchScreen / Storyboard** — 定位 `.storyboard` 或 `.xib` 文件（这些是布局，不能直接转换，但可能引用图片/颜色需要做依赖跟踪）：
   - `<ios_project_dir>/**/*.storyboard`
   - `<ios_project_dir>/**/*.xib`

6. **Info.plist** — 读取应用显示名、支持的本地化语言和字体注册：
   - `<ios_project_dir>/**/Info.plist`

设 `resource_source = "ios_source"`，记录所有发现的源路径。不需要构建或反编译。

**多 target 资源转换（可选）：** 如果用户需要将 Extension 资源也转为鸿蒙多模块，参见 Step 4 中的「多模块资源分发」规则。鸿蒙仓颉项目的多模块体系（HAP/HAR）对应 iOS 的多 target 架构。

### Step 4: 转换资源

执行转换前先阅读详细转换规则：
- **Android 源端**：读 `references/android-conversion-rules.md`（Android 专属规则）
- **iOS 源端**：读 `references/ios-conversion-rules.md`（iOS 专属规则）
- **双端**：读对应的 resource-mapping-rules（Android 读 `references/android-resource-mapping-rules.md`，iOS 读 `references/ios-resource-mapping-rules.md`）——每个转换、跳过、回退和不可映射的情况都必须为最终写入 `resource_mapping_path` 的 markdown 追加结构化映射元数据。

转换资源源中发现的所有资源。Android 是反编译 `res/` 或源码 `res/` 目录。iOS 是 Step 3-iOS 发现的文件集合（Assets.xcassets 内容、.strings/.xcstrings、字体、原始资源）。

**确定源端资源目录：**
- **Android（源码回退）**：`<android_project_dir>/app/src/main/res/`（也检查其他 module 和 flavor source set）
- **Android（反编译）**：`<decompiled_output_path>/res/`
- **iOS**：iOS 项目根目录 `<ios_project_dir>` —— 资源分散在 `Assets.xcassets`、`*.lproj/` 和 Step 3-iOS 发现的其他位置
- 检查 `<android_project_dir>/app/src/main/res/`
- 如果是多模块，也检查其他模块目录
- 如果项目使用 flavor source set，也包含（如 `app/src/debug/res/`、`app/src/flavor/res/`）

**多模块资源分发：**

当源端项目包含多个模块/target 时，需要将资源分别写入鸿蒙对应的模块目录。鸿蒙仓颉项目支持多模块体系（HAP/HAR），每个模块有独立的 `resources/` 目录。

**Android 多模块 → 鸿蒙多模块映射：**

| Android 模块 | 鸿蒙模块类型 | 鸿蒙目录 | 说明 |
|---|---|---|---|
| `app/` | Entry HAP | `entry/src/main/resources/` | 主 App 模块 |
| `library-android/` 或 `module-xxx/` | HAR | `<module>/src/main/resources/` | 静态共享库，编译时拷贝到引用方 |
| flavor source set | 合并到 Entry HAP | `entry/src/main/resources/` | flavor 资源合并到主模块 |

Android 多模块处理流程：
1. 解析 `settings.gradle` / `settings.gradle.kts` 获取所有模块路径
2. 如果有 APK 反编译资源（`resource_source = "decompiled_apk"`），所有模块资源已合并，全部写入 `entry/`
3. 如果用源码 `res/`，逐个模块扫描 `src/main/res/`，分别写入对应的鸿蒙模块目录
4. 如果鸿蒙工程中不存在对应模块，创建新模块（在 `build-profile.json5` 中添加模块配置）

**iOS 多 target → 鸿蒙多模块映射：**

| iOS target | productType | 鸿蒙方案 | 说明 |
|---|---|---|---|
| 主 App | `application` | Entry HAP → `entry/` | 默认转换目标 |
| Share Extension | `app-extension` | Feature HAP → `feature_share/` | 分享能力 |
| Widget Extension | `app-extension` | Feature HAP → `feature_widget/` | 服务卡片 |
| Notification Service | `app-extension` | 无需独立模块 | 鸿蒙 Push Service 替代 |
| Notification Content | `app-extension` | Feature HAP → `feature_notification/` | 通知内容展示 |
| Watch App | `watchapp` | 跳过 | 仓颉项目不支持 wearable 设备 |
| Watch Extension | `watchkit-extension` | 跳过 | 同上 |
| Siri Intents | `app-extension` | Feature HAP → `feature_siri/` | 意图处理 |
| Broadcast Upload | `app-extension` | Feature HAP → `feature_broadcast/` | 直播上传 |
| Unit/UI Test | `bundle.*` | 跳过 | 测试 target |

iOS 多 target 处理流程：
1. 解析 `project.pbxproj` 获取所有 target 及其 `productType`
2. 默认只转换主 App target → 写入 `entry/src/main/resources/`
3. 如果用户要求转换 Extension：
   a. 为每个 Extension 创建对应的鸿蒙 Feature HAP 模块
   b. 在鸿蒙 `build-profile.json5` 中注册新模块
   c. 扫描 Extension target 的资源（Assets.xcassets、.lproj、Info.plist 等）
   d. 按标准规则转换，写入 `<feature_module>/src/main/resources/`
   e. Extension 的 Info.plist 中的 `CFBundleDisplayName` → 对应模块的 `module.json5` 中的 label
4. Extension 的 Storyboard/Xib 无鸿蒙资源等价物，记录为不可映射
5. Watch target 跳过（仓颉项目不支持 wearable 设备，只支持 `phone` 和 `tablet`）

**多模块时的命名冲突处理：**
- 不同模块可能有同名资源（如两个模块都有 `icon.png`）
- Entry HAP 的资源优先级最高
- 其他模块资源加模块名前缀避免冲突（如 `feature_share_icon.png`）
- 或在各自模块的 `resources/` 中保持原名（鸿蒙多模块资源天然隔离，不会冲突）

**关键 — 转换前构建源端资源清单：**
转换任何资源之前，必须构建所有源端资源文件的完整清单。

- **Android 源端**：用递归 glob（如 `res/**/*.*`）枚举资源源目录下的每个文件。
- **iOS 源端**：glob `Assets.xcassets/**/*.imageset/Contents.json`、`Assets.xcassets/**/*.colorset/Contents.json`、`Assets.xcassets/**/*.appiconset/Contents.json`、`**/*.strings`、`**/*.xcstrings`、`**/*.stringsdict`、`**/*.{ttf,otf,ttc}`、`**/*.{json,plist,mp3,caf,m4a,wav,mp4,mov}` 和 `**/Info.plist`。每个 imageset/colorset/appiconset 是一条清单条目（处理整个集合，不是单个图片文件）。

把每个文件路径记入清单列表。此清单有两个用途：
1. **转换驱动**：遍历清单确保每个文件都被处理——没有目录被隐式跳过
2. **完整性对账**：转换后验证 `manifest_count == converted_count + unmappable_count`。如果数字不匹配，说明有资源被静默丢弃——回去处理缺失的

**为什么重要：** 常见失败模式是静默跳过整个目录（尤其是限定符目录，如 Android 的 `values-ru/`、`drawable-night/`、`mipmap-anydpi-v26/`，或 iOS 的 `*.lproj/`），因为它们没有显式列在资源类型映射表里。从文件系统构建清单——而不是从映射表——保证无论目录命名如何都能完整覆盖。

**清单驱动的转换工作流：**
1. Glob 所有源端资源文件 → 清单列表
2. 对清单中每个文件/集合，从路径和元数据确定其资源类型和限定符（Android：目录路径；iOS：`Contents.json` 字段 + `.lproj` 文件夹名）
3. 应用转换规则（Android：`references/android-conversion-rules.md` 的 4.1 和 4.2 节；iOS：`references/ios-conversion-rules.md`）生成鸿蒙输出
4. 记录每个文件的结果（已转换 / 不可映射）
5. 处理完所有文件后对账：`len(manifest) == len(converted) + len(unmappable)`。如不等，找出并处理差距。

#### 4.1 资源类型映射（Android）

| Android 资源目录 | 鸿蒙目标 | 说明 |
|---|---|---|
| `drawable/`（图片：png、jpg、webp、gif） | `base/media/` | 直接复制文件 |
| `drawable/`（九宫格：`*.9.png`） | `base/media/` 重命名为 `*_9.png` | 重命名 `.9.png` → `_9.png`；鸿蒙不允许资源文件名中含 `.`（除最终扩展名分隔符外）。九宫格拉伸行为丢失——在报告中记录。 |
| `drawable/`（Android 矢量 drawable：`<vector>`） | `base/media/` 为 `.svg` | 将 VectorDrawable XML 转为 SVG 格式 |
| `drawable/`（shape drawable：`<shape>`） | `base/media/` 为 `.svg` | 将 shape XML 转为 SVG |
| `drawable/`（layer-list drawable：`<layer-list>`） | `base/media/` 为 `.svg` | 将分层 drawable 转为带嵌套元素的 SVG |
| `drawable/`（selector/state-list drawable） | `base/media/`（默认状态为 `.svg`） | 提取默认状态 item 转 SVG；在报告中记录状态变体 |
| `drawable/`（ripple、animated-vector、transition） | 无直接等价物 | 记录为不可映射；在报告中注明 |
| `mipmap/`（PNG/WEBP 图片） | `base/media/` | 应用启动图标——直接复制；九宫格则重命名 `.9.png` → `_9.png` |
| `mipmap/`（自适应图标 XML：`<adaptive-icon>`） | `base/media/` 为 `xxx_layered_image.json` | 转为 layered-image JSON（见下方） |
| `mipmap/`（矢量 XML：`<vector>`） | `base/media/` 为 `.svg` | 将 VectorDrawable 转 SVG |
| `values/strings.xml` | `base/element/string.json` | XML → JSON 转换 |
| `values/colors.xml` | `base/element/color.json` | XML → JSON；修正颜色格式 |
| `values/dimens.xml` | `base/element/float.json` | XML → JSON；转换单位 |
| `values/integers.xml` | `base/element/integer.json` | XML → JSON |
| `values/bools.xml` | `base/element/boolean.json` | XML → JSON |
| `values/arrays.xml`（string-array） | `base/element/strarray.json` | XML → JSON |
| `values/arrays.xml`（integer-array） | `base/element/intarray.json` | XML → JSON |
| `values/plurals.xml` | `base/element/plural.json` | XML → JSON |
| `values/styles.xml` | 无直接等价物 | 在报告中记录 |
| `values/attrs.xml` | 无直接等价物 | 在报告中记录 |
| `raw/` | `rawfile/` | 直接复制文件 |
| `font/` | `rawfile/fonts/` | 复制字体到 rawfile |
| `xml/` | `base/profile/` | 仅配置类 XML；尽量重命名为 .json |
| `anim/`、`animator/` | 无直接等价物 | 在报告中记录 |
| `layout/` | 无直接等价物 | ArkUI 仓颉用声明式 UI；在报告中记录 |
| `menu/` | 无直接等价物 | 在报告中记录 |
| `color/`（颜色状态列表） | 无直接等价物 | 在报告中记录 |

#### 4.1.1 自适应图标 → Layered-Image JSON 转换

Android 自适应图标 XML 文件（根元素 `<adaptive-icon>`，常见于 `mipmap-anydpi-v26/`）转为鸿蒙 layered-image JSON 文件。

**转换规则：**
1. 解析 `<adaptive-icon>` XML，提取 `<background>` 和 `<foreground>` 元素
2. 输出 JSON 中只有 `background` 和 `foreground` 是合法键。从 JSON 输出中**跳过** `monochrome`（及其他元素）——鸿蒙没有 layered-image 等价物。但 `monochrome` 引用的资源（如 `@drawable/ic_launcher_monochrome`）是真实资产，仍应作为普通 drawable 转换。
3. 将 Android 资源引用转为鸿蒙格式：
   - `@drawable/xxx` → `$media:xxx`
   - `@mipmap/xxx` → `$media:xxx`
   - `@color/xxx` → **生成纯色 PNG**（见下方规则 4）
4. **关键 — 颜色背景处理**：鸿蒙 `layered-image` 只接受 `$media:xxx` 引用，不支持 `$color:xxx`。当 `background`（或 `foreground`）引用颜色（`@color/xxx`）时：
   a. 从资源源的 `res/values*/colors.xml` 查找 `@color/xxx` 的**解析后十六进制值**。如果颜色本身引用另一个颜色，跟随引用链——一直解析到具体十六进制值。
   b. 生成一个用该十六进制颜色完全填充的纯色 PNG。任意小尺寸（如 1×1 或 108×108 像素）的最小有效 PNG 即可。
   c. PNG 命名为 `<color_name>_bg.png`（如 `md_orange_700_bg.png`），放在 `base/media/`。
   d. 在 layered-image JSON 中引用为 `$media:<color_name>_bg`。
   e. **如果颜色无法解析**（如来自库且我们用源码 `res/`），在报告中记录为未满足依赖，使用占位引用。
5. 输出文件名：`<original_name>_layered_image.json`（如 `ic_launcher.xml` → `ic_launcher_layered_image.json`）
6. 存入目标 `media/` 目录（通常是 `base/media/`）

**示例：**
```xml
<!-- mipmap-anydpi-v26/ic_launcher.xml -->
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@color/md_orange_700" />
    <foreground android:drawable="@mipmap/ic_launcher_foreground" />
    <monochrome android:drawable="@drawable/ic_launcher_monochrome" />
</adaptive-icon>
```

假设 `@color/md_orange_700` 解析为 `#F57C00`。生成 `base/media/md_orange_700_bg.png`（纯 `#F57C00` 填充 PNG）。然后转为 `base/media/ic_launcher_layered_image.json`：
```json
{
  "layered-image": {
    "background": "$media:md_orange_700_bg",
    "foreground": "$media:ic_launcher_foreground"
  }
}
```

#### 4.2 资源类型映射（iOS）

iOS 源端完整规则见 `references/ios-conversion-rules.md`。摘要：

| iOS 资源 | 鸿蒙目标 | 说明 |
|---|---|---|
| `*.imageset/`（PNG/JPG @1x/@2x/@3x） | `<density>/media/` | 解析 `Contents.json`；@1x→mdpi、@2x→xldpi、@3x→xxxldpi；去掉文件名中的 `@Nx` |
| `*.imageset/`（PDF 矢量） | `base/media/` 为 `.svg` | 将 PDF 转 SVG；无法转换则记录为不可映射 |
| `*.colorset/` | `base/element/color.json`（+ `dark/`） | 解析 `Contents.json`；float 分量转 `#AARRGGBB`；Light/Dark → base/dark |
| `AppIcon.appiconset/` | `base/media/startIcon.png` | 提取最大图标（1024x1024 或最大） |
| `*.lproj/Localizable.strings` | `<lang>/element/string.json` | 解析 `key = value;`；转换 `%@`→`%s`；映射 `zh-Hans`→`zh_CN` |
| `*.xcstrings` | `<lang>/element/string.json` | 解析 JSON String Catalog；按语言输出 |
| `*.stringsdict` | `<lang>/element/plural.json` | 解析 plist XML；映射复数数量 |
| `*.ttf` / `*.otf` / `*.ttc` | `rawfile/fonts/` | 直接复制 |
| `Info.plist`（应用名） | `base/element/string.json` | 读 `CFBundleDisplayName` → `app_name` |
| 原始 bundled 文件（json/plist/音频/视频） | `rawfile/` | 直接复制 |
| `.storyboard` / `.xib` | 无直接等价物 | 记录为不可映射；跟踪图片/颜色引用用于依赖分析 |
| SF Symbols（`systemName`） | 无直接等价物 | 记录为 iOS 系统资源，不可映射 |

#### 4.3 限定符目录映射（Android）

Android 用目录后缀做限定符（如 `drawable-hdpi`、`values-ar`）。鸿蒙用不同的限定符目录命名约定。按如下转换：

**屏幕密度映射**（Android DPI 名称与鸿蒙不同）：

| Android 限定符 | Android DPI | 鸿蒙限定符 | 鸿蒙 DPI 范围 |
|---|---|---|---|
| `ldpi` | ~120 | `sdpi` | (0, 120] |
| `mdpi` | ~160 | `mdpi` | (120, 160] |
| `hdpi` | ~240 | `ldpi` | (160, 240] |
| `xhdpi` | ~320 | `xldpi` | (240, 320] |
| `xxhdpi` | ~480 | `xxldpi` | (320, 480] |
| `xxxhdpi` | ~640 | `xxxldpi` | (480, 640] |
| `nodpi` | N/A | `base` | 无密度限定符；用 base |
| `anydpi` | N/A | `base` | 无密度限定符；用 base |

**语言/地区映射**：
- `values-ar` → `ar/element/`
- `values-zh-rCN` → `zh_CN/element/`
- `values-zh-rTW` → `zh_TW/element/`
- `values-en` → `en/element/`
- `values-ja` → `ja/element/`
- `values-ko` → `ko/element/`
- `values-fr` → `fr/element/`
- `values-de` → `de/element/`
- `values-es` → `es/element/`
- `values-pt` → `pt/element/`
- `values-ru` → `ru/element/`
- ...（其他语言同理，去掉 `values-` 前缀和 `-r` 区域标记，用下划线格式）

**夜间模式映射**：
- `drawable-night/` → `dark/media/`
- `values-night/` → `dark/element/`

**UI 模式映射**（部分支持）：
- `drawable-land/` → `horizontal/media/`（横屏）
- `values-land/` → `horizontal/element/`

**不支持的限定符**（记录并跳过）：
- `sw<N>dp`（最小宽度）——无鸿蒙等价物
- `w<N>dp`（可用宽度）——无鸿蒙等价物
- `h<N>dp`（可用高度）——无鸿蒙等价物
- `v<N>`（API 级别）——无鸿蒙等价物
- 对于这些不支持的限定符目录，在报告中记录并跳过

**注意**：当多个限定符同时出现在一个目录名中时（如 `drawable-hdpi-night`），拆开各限定符分别映射。上述例子映射为 `dark/ldpi/media/`。但需注意鸿蒙限定符目录的层级是固定的：`限定符/资源类型/`，如 `dark/element/`、`xldpi/media/`。

#### 4.4 限定符映射（iOS）

iOS 的限定符通过 `Contents.json` 的外观和设备字段、以及 `.lproj` 文件夹名表达。

**密度映射**（imageset 的 @1x/@2x/@3x）：

| iOS 比例 | 鸿蒙限定符 | 鸿蒙 DPI 范围 |
|---|---|---|
| `@1x` | `mdpi` | (120, 160] |
| `@2x` | `xldpi` | (240, 320] |
| `@3x` | `xxxldpi` | (480, 640] |

**语言映射**：
- `zh-Hans.lproj/` → `zh_CN/element/`
- `zh-Hant.lproj/` → `zh_TW/element/`
- `en.lproj/` → `en/element/`
- `ja.lproj/` → `ja/element/`
- ...（其他语言同理，`xx-Xx.lproj` → `xx_Xx/element/`）

**外观映射**（colorset 的 Light/Dark）：
- colorset 有 `luminosity: light` → `base/element/color.json`
- colorset 有 `luminosity: dark` → `dark/element/color.json`

**设备映射**（如 colorset/imageset 指定了 device）：
- `universal` → `base/`
- `iphone` → `base/`（鸿蒙不区分 iphone/ipad）
- `ipad` → `base/`

#### 4.5 值格式转换

**颜色值**：
- Android `#RRGGBB` → 鸿蒙 `#ffRRGGBB`（补全 alpha 通道）
- Android `#AARRGGBB` → 鸿蒙 `#AARRGGBB`（直接使用）
- Android 颜色资源引用 `@color/xxx` → 鸿蒙 `$color:xxx`
- iOS float 分量（0-1）→ 0-255 整数 → `#AARRGGBB`

**尺寸值**：
- Android `dp` → 鸿蒙 `vp`
- Android `sp` → 鸿蒙 `fp`
- Android `px` → 鸿蒙 `px`（保留）
- Android `mm`/`in` → 鸿蒙 `vp`（近似）
- iOS `CGFloat` 值（points）→ 鸿蒙 `vp`（1:1，因为 point 概念与 vp 一致）

**字符串值**：
- iOS `%@` → 鸿蒙 `%s`
- iOS `%1$@` → 鸿蒙 `%1$s`
- iOS `%d`/`%i` → 鸿蒙 `%d`
- 其他格式说明符保持不变

### Step 5: 依赖分析与引用解析

读 `references/android-dependency-analysis-rules.md`（Android）或 `references/ios-dependency-analysis-rules.md`（iOS）获取完整的依赖提取模式。

同时使用 `references/android-resource-mapping-rules.md`（Android）或 `references/ios-resource-mapping-rules.md`（iOS）在此步骤推断资源功能、页面归属、来源类别和类型类别用于映射文档。

#### 5.1 构建资源值查找表

从转换源构建查找表：

**Android 源端**：
- 解析所有 `values*/colors.xml` → 颜色查找表（名称 → 十六进制值）
- 解析所有 `values*/dimens.xml` → 尺寸查找表（名称 → 值）
- 解析所有 `values*/strings.xml` → 字符串查找表（名称 → 值）
- 解析所有 `values*/integers.xml` → 整数查找表
- 解析所有 `values*/bools.xml` → 布尔查找表
- 列出所有 `drawable/` 和 `mipmap/` 文件名 → 媒体查找表

**iOS 源端**：
- 解析 `Assets.xcassets/**/*.colorset/Contents.json` → 颜色查找表
- 解析 `*.strings`/`*.xcstrings` → 字符串查找表（按语言）
- 列出所有 `*.imageset/` 名称 → 图片查找表
- 列出所有字体文件名 → 字体查找表
- 列出所有原始 bundled 文件 → rawfile 查找表

#### 5.2 解析引用

扫描所有转换后的鸿蒙资源文件，查找引用并解析为具体值。

**在 element JSON 文件中**（`color.json`、`float.json`、`string.json` 等）：
- 如果值字段包含鸿蒙引用如 `$color:name`、`$float:name`、`$string:name` 等，在查找表中查找被引用资源
- 用实际解析值替换引用
- 跟踪引用链（资源 A → 资源 B → 具体值）最多 5 层，处理传递引用
- 如果引用无法解析（如指向源码 `res/` 中不存在的库资源，或指向主题属性 `?attr/name`），保持引用原样并在报告中记录

**Android 系统资源引用**（`@android:color/*`、`@android:dimen/*`、`@android:string/*`、`@android:integer/*`）：

这些引用 Android 框架内置资源，在鸿蒙中不存在。必须解析为具体值——绝不能在输出中保留 `@android:` 引用。`@android:color/*` 使用以下内置查找表：

| Android 系统颜色 | 十六进制值 |
|---|---|
| `@android:color/white` | `#ffffffff` |
| `@android:color/black` | `#ff000000` |
| `@android:color/transparent` | `#00000000` |
| `@android:color/background_dark` | `#ff000000` |
| `@android:color/background_light` | `#ffffffff` |
| `@android:color/darker_gray` | `#ffaaaaaa` |
| `@android:color/holo_blue_bright` | `#ff00ddff` |
| `@android:color/holo_blue_dark` | `#ff0099cc` |
| `@android:color/holo_blue_light` | `#ff33b5e5` |
| `@android:color/holo_green_dark` | `#ff669900` |
| `@android:color/holo_green_light` | `#ff99cc00` |
| `@android:color/holo_orange_dark` | `#ffff8800` |
| `@android:color/holo_orange_light` | `#ffffbb33` |
| `@android:color/holo_purple` | `#ffaa66cc` |
| `@android:color/holo_red_dark` | `#ffcc0000` |
| `@android:color/holo_red_light` | `#ffff4444` |
| `@android:color/primary_text_dark` | `#ffffffff` |
| `@android:color/primary_text_light` | `#de000000` |
| `@android:color/secondary_text_dark` | `#b3ffffff` |
| `@android:color/secondary_text_light` | `#8a000000` |
| `@android:color/tab_indicator_text` | `#ff808080` |
| `@android:color/tertiary_text_dark` | `#80ffffff` |
| `@android:color/tertiary_text_light` | `#54000000` |
| `@android:color/widget_edittext_dark` | `#ff000000` |

不在此表的 `@android:color/*` 值：如果从反编译 APK 转换，在反编译的框架资源（APK 的 `res/values/colors.xml`）中查找颜色。否则记录警告并使用 `#ff000000`（黑色）作为安全回退。

`@android:dimen/*` 系统尺寸使用以下常用值：

| Android 系统尺寸 | 值 |
|---|---|
| `@android:dimen/app_icon_size` | `48vp` |
| `@android:dimen/thumbnail_width` | `96vp` |
| `@android:dimen/thumbnail_height` | `96vp` |
| `@android:dimen/dialog_min_width_major` | `65%` |
| `@android:dimen/dialog_min_width_minor` | `95%` |
| `@android:dimen/notification_large_icon_width` | `64vp` |
| `@android:dimen/notification_large_icon_height` | `64vp` |

其他未覆盖的 `@android:type/*`，在报告中记录警告并替换为该类型的合理默认值（颜色 → `#ff000000`，尺寸 → `0vp`，整数 → `0`，字符串 → `""`）。

**示例 — 系统颜色解析：**
```json
// 解析前：
{"name": "bg_default", "value": "@android:color/white"}

// 解析后：
{"name": "bg_default", "value": "#ffffffff"}
```

**示例 — 颜色引用解析：**
```json
// 解析前：
{"name": "primary_light", "value": "$color:primary"}

// 解析后（primary 解析为 #ff6200EE）：
{"name": "primary_light", "value": "#ff6200EE"}
```

**示例 — 尺寸引用解析：**
```json
// 解析前：
{"name": "margin_double", "value": "$float:margin_base"}

// 解析后（margin_base 解析为 "16vp"）：
{"name": "margin_double", "value": "16vp"}
```

**在 SVG 文件中**（转换后的 XML drawable）：
- 如果填充或描边颜色是资源引用，在 SVG 生成时解析为实际十六进制颜色
- 如果尺寸是资源引用，解析为实际数值

**在 layered-image JSON 文件中**：
- `@drawable/xxx` 和 `@mipmap/xxx` 引用 → 保持为 `$media:xxx`（这些是文件引用，不是值引用——文件本身会被转换）
- `@color/xxx` 引用 → 解析为十六进制并生成纯色 PNG（如 4.1.1 节所述）

**element JSON 文件中不可解析引用的回退策略：**

完成引用解析遍历后，扫描所有 element JSON 文件中剩余的未解析 `$type:xxx` 引用。这些必须替换为具体回退值——在输出中保留未解析引用会导致鸿蒙编译错误。

- 当资源源是**反编译 APK**（包含完整合并资源集）时，未解析引用说明解析逻辑有 bug。仍应用回退，但作为错误醒目记录。
- 当资源源是**源码 `res/`** 时，库资源的未解析引用是预期内的。应用回退并作为警告记录。

**按类型的回退值：**

| 引用类型 | 回退值 | 说明 |
|---|---|---|
| `$color:xxx` | `#ff000000`（黑色） | 任何缺失颜色的安全默认值 |
| `$float:xxx` | `0vp` | 零尺寸回退 |
| `$string:xxx` | `""`（空字符串） | 空字符串回退 |
| `$integer:xxx` | `0` | 零整数回退 |
| `$boolean:xxx` | `false` | 假布尔回退 |

**跨文件引用的解析：**
- 构建查找表（Step 5.1）时，确保扫描所有限定符目录，不仅是 `base/`。颜色引用可能跨限定符变体链接（如 `base/` 定义 `primary`，`dark/` 覆盖它）。用 `base/` 变体作为解析的规范值。
- 当引用存在于非 base 限定符但不在 `base/` 中时，将其纳入查找表并注明限定符。

**示例 — 应用回退：**
```json
// 回退前（不可解析的库颜色）：
{"name": "design_fab_stroke_top_outer_color", "value": "$color:design_fab_stroke_top_outer_color"}

// 回退后：
{"name": "design_fab_stroke_top_outer_color", "value": "#ff000000"}
// 报告记录："WARNING: 未解析 $color:design_fab_stroke_top_outer_color — 已替换为回退 #ff000000。可能来源：com.google.android.material:material"
```

#### 5.3 验证所有依赖是否满足

解析后，扫描所有转换后的资源中剩余的未解析引用：

1. **转换后资源依赖**：检查转换后文件中每个 `$media:xxx`、`$color:xxx`、`$float:xxx` 等引用是否指向鸿蒙输出中存在的资源
2. **布局和菜单文件依赖**：扫描资源源中所有 `layout*/` 和 `menu/` 文件的 `@type/name` 引用。虽然布局和菜单不会原样迁移（ArkUI 仓颉用声明式 UI），但它们引用的资源——字符串、颜色、drawable、尺寸——必须存在于转换输出中，以便开发者重建 UI 时有所需的一切
3. 将每个依赖标记为**已满足**或**未满足**
4. **使用源码 `res/` 时**：未满足依赖是预期内的——很可能来自库资源。解析 `build.gradle` / `build.gradle.kts` 识别声明的库依赖（如 AndroidX、Material Components、第三方库）。在报告中，尽可能将未满足引用与可能的库来源关联（如 `@color/material_xxx` 可能来自 Material Components 库）
5. 尽可能用依赖图和引用位置推断资源的页面归属。如果一个资源被多个页面引用，记录所有页面或标记为 `Common`；如果是应用级的（启动图标、主题资源、应用名），标记为 `Global` 或 `Launcher`。

### Step 6: 验证完整性

转换和依赖解析后，验证输出：

1. 构建资源源目录中找到的所有资源文件列表
2. 对每个文件，检查是否已转换或标记为不可映射
3. 对已转换资源，验证目标文件存在于鸿蒙工程中
4. 对 `values/*.xml` 条目，验证每个单独的资源条目（string、color、dimen 等）出现在对应的 JSON 文件中
5. 标记任何遗漏的资源
6. 验证转换后资源的所有依赖已满足（所有引用解析为真实值）
7. 验证布局和菜单文件的所有依赖已满足——任何缺失资源应出现在报告的"未满足依赖"部分
8. **源端清单与转换报告对账**：将 Step 4 构建的源端资源清单与转换报告对比。验证 `manifest_count == converted_count + unmappable_count`。每个源文件都必须有归属——如果任何文件同时缺失于已转换和不可映射列表，回到 Step 4 处理它。这能捕获任何目录类型的静默丢弃资源。
9. **与已有鸿蒙 UI 代码交叉验证**：如果鸿蒙输出路径已包含 `.cj` 源文件（即已有 UI 代码的工程），扫描所有 `.cj` 文件中的 `@r(app.media.xxx)` 资源引用并与转换后的 `media/` 资源交叉检查：
   a. 对 `.cj` 文件中找到的每个 `@r(app.media.xxx)` 引用，验证输出 `resources/base/media/` 目录中存在对应文件 `xxx.*`（任意扩展名：.png、.svg、.jpg 等）
   b. 对任何被引用但缺失的媒体资源，**创建占位 SVG 文件**：一个简单的 24x24 SVG，带彩色矩形和资源名文本，放在 `base/media/`。这确保工程能编译。
   c. 在转换报告中专门的"已创建占位资源"部分醒目记录所有占位资源，让开发者知道这些需要替换为真实资产
   d. 同时扫描 `@r(app.string.xxx)`、`@r(app.color.xxx)`、`@r(app.float.xxx)` 引用并验证它们存在于对应的 element JSON 文件中
10. 完成验证前，确保每个源端资源清单行和映射行都有对应 resource-mapping-rules（Android 用 `references/android-resource-mapping-rules.md`，iOS 用 `references/ios-resource-mapping-rules.md`）中定义的必需元数据字段。如果某些字段无法证明，用规则定义的回退标签（`Unknown`、`Common`、`Global`、`N/A`）填充，而不是留空。

**占位 SVG 模板**（用于缺失媒体资源）：
```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">
  <rect width="24" height="24" fill="#CCCCCC"/>
  <text x="12" y="16" font-size="4" text-anchor="middle" fill="#666666">RESOURCE_NAME</text>
</svg>
```
将 `RESOURCE_NAME` 替换为实际资源名（太长则截断）。

### Step 7: 生成报告

输出标准转换报告，包含以下部分：

```
# 源端平台到鸿蒙资源转换报告

## 源端平台
- 源端平台：<Android / iOS>
- 源端项目路径：<path>

## 多模块信息（如适用）
- 源端模块数：<count>
- 已转换模块：<list>
- 未转换模块（Extension/Test/Skip）：<list + 原因>
- 鸿蒙对应模块：<entry / feature_xxx / library_xxx>
- 多模块资源分发：<各模块资源数量>

## 构建状态（仅 Android）
- 是否尝试构建：是/否
- 构建结果：成功 / 失败 / 跳过
- 构建错误（如失败）：<错误摘要>
- APK 来源：<" freshly built" / "cached previous build" / "none — using source res/">
- 资源源：<"decompiled APK (complete)" / "source res/ (may be missing library resources)">
- 资源源路径：<path>

⚠️ **注意**（Android，如果用了源码 res/）：资源从项目源码 `res/` 目录转换，因为没有 APK。库提供的资源（来自 Maven 依赖、AAR）不包含。对库资源的引用将显示为下方未满足依赖。要获得包含所有库资源的完整转换，请修复构建后重新运行。

⚠️ **注意**（iOS）：资源从 Xcode 工程源码文件转换（Assets.xcassets、.strings/.xcstrings、字体、原始资源）。如果未 vendored，SPM/CocoaPods 依赖资源可能缺失。

## 库依赖
**Android**：项目 build.gradle 中声明了可能提供资源的库：
| 库 | Group:Artifact | 可能的资源前缀 |
|---|---|---|
| Material Components | com.google.android.material:material | @color/material_*、@dimen/material_*、@style/Widget.Material* |
| AndroidX AppCompat | androidx.appcompat:appcompat | @color/abc_*、@drawable/abc_* |
| ... | ... | ... |

**iOS**：来自 Podfile / Package.swift 的可能提供资源的依赖：
| 依赖 | 来源 | 可能的资源 |
|---|---|---|
| CocoaPods pod | Pod 名称 | bundled 图片、字符串 |
| SPM package | Package URL | resources/ 资源 |
| ... | ... | ... |

（此部分帮助识别哪些未满足依赖来自哪些库。）

## 摘要
- 源端平台：<Android / iOS>
- 资源源：<decompiled APK / source res/ (Android) / ios_source (iOS)>
- 找到的源端资源文件总数：<count>
- 成功转换：<count>
- 不可映射（无鸿蒙等价物）：<count>
- 失败：<count>
- 已解析的资源引用：<count>
- 未解析引用（库资源缺失）：<count>
- 未解析引用（其他原因）：<count>

## 转换详情

### 成功转换的资源
| 源端 | 鸿蒙目标 | 类型 | 说明 |
|---|---|---|---|
| (Android) res/values/strings.xml | resources/base/element/string.json | values→element | 25 个字符串已转换 |
| (Android) res/drawable/icon.png | resources/base/media/icon.png | media copy | 直接复制 |
| (Android) res/drawable-hdpi/bg.png | resources/ldpi/media/bg.png | qualified media | hdpi→ldpi |
| (iOS) logo.imageset/logo@2x.png | resources/xldpi/media/logo.png | imageset→media | @2x→xldpi, 去掉 @2x |
| (iOS) primary.colorset | resources/base/element/color.json | colorset→color | float 分量→#AARRGGBB |
| (iOS) zh-Hans.lproj/Localizable.strings | resources/zh_CN/element/string.json | strings→string | zh-Hans→zh_CN, %@→%s |
| ... | ... | ... | ... |

### 已应用的限定符映射
| 源端限定符 | 鸿蒙限定符目录 | 已转换文件数 |
|---|---|---|
| (Android) drawable-hdpi | ldpi/media | 5 |
| (Android) values-ar | ar/element | 3 |
| (iOS) @2x | xldpi/media | 10 |
| (iOS) zh-Hans.lproj | zh_CN/element | 15 |
| (iOS) luminosity: dark | dark/element | 5 |
| ... | ... | ... |

### 资源引用解析
转换后资源中解析为实际值的引用。

| 资源文件 | 引用 | 解析值 | 解析链 |
|---|---|---|---|
| base/element/color.json → primary_light | $color:primary | #ff6200EE | @color/primary → @color/md_blue_500 → #6200EE |
| base/element/float.json → margin_double | $float:margin_base | 16vp | @dimen/margin_base → 16dp → 16vp |
| ... | ... | ... | ... |

### 布局和菜单资源依赖
来自 layout/menu/storyboard 文件的依赖（不转换到鸿蒙，但在 ArkUI 仓颉中重建 UI 时需要）。

| 源文件（未转换） | 依赖 | 全部满足？ |
|---|---|---|
| (Android) layout/activity_main.xml | @string/app_name ✅、@drawable/bg_header ✅、@color/primary ✅ | 是 |
| (Android) layout/fragment_settings.xml | @string/settings_title ✅、@drawable/ic_back ❌ (库) | 否 |
| (iOS) Main.storyboard | UIImage(named: "logo") ✅、UIColor(named: "primary") ✅ | 是 |
| (iOS) SettingsViewController.swift | UIImage(named: "ic_back") ❌ (SPM 依赖) | 否 |
| ... | ... | ... |

### 不可映射资源
| 源端 | 原因 |
|---|---|
| (Android) res/layout/activity_main.xml | Layout XML 无鸿蒙等价物（用 ArkUI 仓颉） |
| (Android) res/drawable/ripple_effect.xml | XML drawable 不支持 |
| (iOS) Main.storyboard | Storyboard 无鸿蒙等价物（用 ArkUI 仓颉） |
| (iOS) icon.imageset 中的 PDF 矢量 | PDF 矢量无法自动转 SVG |
| (iOS) SF Symbol: house | iOS 系统资源，用鸿蒙内置图标或自定义 SVG |
| ... | ... | 

### 未映射资源（不支持的限定符）— 仅 Android
| Android 源目录 | 限定符 | 原因 |
|---|---|---|
| res/values-sw600dp/ | sw600dp | 无鸿蒙等价物 — 跳过 |
| res/values-w480dp/ | w480dp | 无鸿蒙等价物 — 跳过 |
| ... | ... | ... |

### 未解析引用（已应用回退）
| 资源文件 | 原始引用 | 回退值 | 原因 | 可能来源 |
|---|---|---|---|---|
| drawable/bg_themed.xml | ?attr/colorSurface | N/A (保持原样) | 主题属性 — 无法静态解析 | N/A |
| element/color.json → material_blue | @color/design_default_color_primary | #ff000000 | 库资源不在源码 res/ 中 | com.google.android.material:material |
| ... | ... | ... | ... | ... |

### 已解析的系统资源
| 资源文件 | 系统引用 | 解析值 |
|---|---|---|
| element/color.json → bg_white | @android:color/white | #ffffffff |
| element/color.json → divider | @android:color/darker_gray | #ffaaaaaa |
| ... | ... | ... |

### 九宫格文件重命名
| 原始名称 | 重命名为 | 源目录 |
|---|---|---|
| abc_btn_default.9.png | abc_btn_default_9.png | drawable-mdpi |
| ... | ... | ... |

### 已创建占位资源
在 `.cj` UI 代码中引用但未在转换资源中找到的媒体资源。已创建占位 SVG 以允许编译——这些必须替换为真实资产。
| 资源名 | 引用位置 | 占位文件 |
|---|---|---|
| ic_tab_home | pages/MainPage.cj | base/media/ic_tab_home.svg |
| ic_tab_profile | pages/MainPage.cj | base/media/ic_tab_profile.svg |
| ... | ... | ... |

### 失败的转换
| 源端 | 错误 |
|---|---|
| ... | ... |

### 验证结果
- 所有资源已归属：是/否
- 缺失资源：<列表如有>
- 所有引用已解析：是/否
- 未解析引用：<count>（<count> 因库资源缺失，<count> 其他）
```

### Step 8: 生成资源映射文档

标准转换报告写入后，在 `resource_mapping_path` 生成第二个 markdown 文档。

读 `references/android-resource-mapping-rules.md`（Android）或 `references/ios-resource-mapping-rules.md`（iOS），按以下必需部分写入映射 markdown：

1. **元数据**
   - 源端平台（Android / iOS）
   - 源端项目路径
   - 鸿蒙项目输出路径
   - 资源源
   - 资源源路径
   - 构建结果（仅 Android；iOS = N/A）
   - 生成时间戳

2. **源端资源清单**
   - 每个源端资源项一行
   - 必需列：源端资源路径、资源名称、功能、页面、来源类别、类型类别、状态、备注

3. **源端 → 鸿蒙映射详情**
   - 每条映射记录一行
   - 必需列：源端资源路径、源端页面、源端来源类别、源端类型类别、鸿蒙目标、映射类型、备注

4. **未映射 / 不可映射 / 系统 / 远程摘要**
   - 显式列出无直接鸿蒙目标的资源、源端系统资源（Android 框架 / iOS SF Symbols）、仅库资源和运行时远程资源

5. **快速发现**
   - 摘要重要审查发现：启动图标（Android `mipmap` / iOS `appiconset`）、可能的第三方库资产（Android `abc_*`/`mtrl_*` / iOS Pods）、不可映射的 iOS SF Symbols、仅存在于反编译 APK（Android）但不在源码 `res/` 中的资源

**映射 markdown 的硬性要求：**
- 永远不要静默省略源端资源
- 对于 `values/*.xml`（Android）和 `.strings`/`.xcstrings`（iOS），清单和映射行必须以条目粒度记录
- 每条映射行必须包含源端的页面、来源类别和类型类别列
- 如果一个源端资源映射到多个鸿蒙输出，生成多条映射行
- 如果无鸿蒙目标，在鸿蒙目标列写 `N/A` 并在备注中说明原因


## 重要说明

- 开始转换前务必阅读对应转换规则：Android 读 `references/android-conversion-rules.md`，iOS 读 `references/ios-conversion-rules.md`。上方表格仅为摘要。
- 依赖分析始终运行：读 `references/android-dependency-analysis-rules.md`（Android）或 `references/ios-dependency-analysis-rules.md`（iOS）获取完整的依赖提取模式和引用格式。即使从源码转换有缺失库资源，依赖分析也至关重要——它告诉开发者哪些引用断裂及原因。
- 始终在生成 `resource_mapping_path` 前阅读对应的 resource-mapping-rules（Android 用 `references/android-resource-mapping-rules.md`，iOS 用 `references/ios-resource-mapping-rules.md`）。它定义了清单 schema、映射 schema、页面归属规则、来源分类规则、类型分类规则和 markdown 输出格式。
- 如果元素 JSON 文件（如 `string.json`）已从模板存在，将新条目合并入其中而非覆盖——但模板默认值如有冲突可被替换。
