# iOS 资源映射规则

本文档定义如何构建 iOS 资源清单以及写入 `resource_mapping_path` 的 iOS ↔ HarmonyOS 映射 markdown 文档。

## 1. 目的

标准转换报告解释流水线做了什么。映射 markdown 服务于不同目的：它是一份面向人类的、便于审计的文档，供需要审查 iOS 资源、理解其作用、识别可能的来源归属、以及检查每个 iOS 资源如何映射到 HarmonyOS 输出的人员使用。

每次运行都必须生成映射 markdown。

---

## 2. 两个必需的数据集

在整个流水线中构建并保留两个并行数据集。

### 2.1 iOS 资源清单记录

每个 iOS 资源项对应一条清单记录。

必需字段：
- `source_resource_path`
- `source_resource_name`
- `function`
- `screens`
- `source_category`
- `type_category`
- `status`
- `notes`

### 2.2 iOS ↔ HarmonyOS 映射记录

每次转换结果对应一条映射记录。

必需字段：
- `source_resource_path`
- `source_screens`
- `source_source_category`
- `source_type_category`
- `harmony_target`
- `mapping_kind`
- `notes`

一个 iOS 资源可能产生多条映射记录。

---

## 3. 路径规则

### 3.1 基于文件的 iOS 资源

直接使用 iOS 文件路径。

示例：
- `MyApp/Assets.xcassets/logo.imageset/logo@2x.png`
- `MyApp/Assets.xcassets/primary.colorset/Contents.json`
- `MyApp/Assets.xcassets/AppIcon.appiconset/icon-1024.png`
- `MyApp/zh-Hans.lproj/Localizable.strings`
- `MyApp/Resources/fonts/custom_font.ttf`

### 3.2 字符串条目

iOS 字符串资源以条目粒度记录。

格式：`file_path#key`

示例：
- `MyApp/en.lproj/Localizable.strings#app_name`
- `MyApp/Localizable.xcstrings#greeting`

### 3.3 iOS 系统资源

iOS 系统资源（SF Symbols 等）记录引用本身。

示例：
- `SF Symbol: house`
- `SF Symbol: gear`

### 3.4 运行时远程资源

远程资源不是 iOS `Assets.xcassets` 文件。尽可能使用代码位置加远程标识符来记录。

示例：
- `MyApp/HomeBannerViewController.swift:88 -> https://...`
- `MyApp/Models/BannerDto.swift:35 -> remote_image_url`

如果只知道代码位置，记录该位置并在 `notes` 中说明局限性。

---

## 4. 资源名称规则

### 4.1 文件资源

使用不带限定词和扩展名的 iOS 资源名称。

示例：
- `logo.imageset/logo@2x.png` → `logo`（去掉 imageset 后缀和 @Nx）
- `AppIcon.appiconset/icon-1024.png` → `AppIcon`
- `custom_font.ttf` → `custom_font`

### 4.2 字符串条目

使用 strings 文件的 key。

示例：
- `"app_name" = "My App";` → `app_name`
- `.xcstrings` JSON 的 key → 直接用 key

### 4.3 系统资源

使用框架资源名称。

示例：
- `SF Symbol: house` → `house`
- `SF Symbol: gear` → `gear`

---

## 5. 功能字段规则

`function` 字段应简短、具体、对审查者有用。

推荐的推断优先级：

1. **明确的语义名称**
   - 如果资源名称清楚地表明其作用，直接使用。
   - 示例：
     - `logo` → `应用 Logo`
     - `icon_back` → `返回图标`
     - `home_header_bg` → `首页头部背景`

2. **使用位置证据**
   - 如果资源被已知页面或组件引用，使用该上下文。
   - 示例：
     - `登录页关闭图标`
     - `首页 Tab 选中背景`

3. **资源类型证据**
   - 对于 imageset/colorset，根据类型推断。
   - 示例：
     - `imageset` → `图片资源`
     - `colorset` → `颜色资源`

4. **目录作用证据**
   - `appiconset` 通常表示应用图标资源。
   - `font` 通常表示应用字体资源。
   - `.lproj` 通常表示本地化字符串资源。

5. **保守回退**
   - 如果确切作用不确定，不要编造细节。
   - 示例：
     - `图片资源（根据文件名推断）`
     - `UI 样式使用的颜色资源`
     - `配置 plist 资源`

如果功能是推断而非确定的，在 `notes` 中说明证据。

---

## 6. 页面归属规则

`screens` 字段标识哪些 iOS 页面使用了该资源。

这是一个尽力而为的静态分析字段。使用证据；不要编造确定性。

### 6.1 页面候选集

从以下来源构建候选页面集：
- UIViewController 子类
- UIView 子类
- Storyboard / XIB 场景
- SwiftUI View（`some View` 结构体）
- 启动器入口 ViewController

### 6.2 直接引用规则

如果页面文件直接引用：

- `UIImage(named: "xxx")`
- `UIColor(named: "xxx")`
- `NSLocalizedString("xxx", ...)`
- `UIFont(name: "xxx", size:)`
- `URL(fileURLWithPath: Bundle.main.path(forResource: "xxx", ofType: ...)!)`

则将该资源归属到该页面。

### 6.3 布局间接引用规则

如果：
- 某页面加载了 Storyboard/XIB，且
- 该 Storyboard/XIB 引用了资源，

则将这些资源归属到该页面。

**iOS**：ViewController 加载 `.storyboard`/`.xib`，Storyboard 内的 UIImageView 的 `image` 属性引用 imageset 名、UILabel 的 `text` 引用字符串 key 等。

### 6.4 共享组件规则

如果共享组件引用了资源，且该组件被多个页面使用：
- 记录所有已知页面，或
- 当列表过于宽泛而失去参考价值时使用 `Common`。

### 6.5 全局应用规则

在适当情况下使用以下固定标签之一：
- `Launcher` — AppIcon（iOS 应用图标）
- `Global` — 应用级主题或标识资源
- `Common` — 多个页面共享
- `Unknown` — 证据不足

### 6.6 输出格式

`screens` 字段可以包含：
- 单个页面，如 `HomeViewController`
- 逗号分隔列表，如 `HomeViewController, LoginViewController`
- 以下标签之一：`Launcher`、`Global`、`Common`、`Unknown`

---

## 7. 来源类别规则

允许的来源类别：
- `应用自身资源`
- `项目内模块资源`
- `第三方库资源`
- `iOS 系统资源`（SF Symbols）
- `运行时远程资源`

### 7.1 应用自身资源

当资源确认来自应用模块本身时使用。

**iOS 典型证据：**
- 路径在主 App target 文件夹下，如 `MyApp/Assets.xcassets/`、`MyApp/zh-Hans.lproj/`
- `project.pbxproj` 中资源归属于主 App target

### 7.2 项目内模块资源

当资源来自同一项目的其他本地模块时使用。

**iOS 典型证据：**
- 路径在其他 target 文件夹下（如 Shared/、Core/）
- 路径在 Pods 开发 pod 下（CocoaPods）
- Swift Package 资源

### 7.3 第三方库资源

当资源可能来自外部依赖时使用。

**iOS 典型证据：**
- 资源在 Pods 目录下（CocoaPods）
- 资源来自 SPM 依赖包
- 资源前缀匹配常见库命名约定

如果类别是推断的，在 `notes` 中说明。

### 7.4 iOS 系统资源

SF Symbols 引用（`systemName`）、UIKit 系统颜色（`UIColor.systemBlue` 等）。

### 7.5 运行时远程资源

当资源不打包在 `Assets.xcassets` 中而是在运行时获取或构造时使用。

典型证据：
- 基于 URL 的图片加载
- 服务端驱动的图标/图片字段
- WebView / HTML / 远程内容资源

---

## 8. 类型类别规则

主要必需类别：
- `imageset`（iOS imageset，归入 `drawable`）
- `appiconset`（iOS AppIcon，归入 `mipmap`）
- `storyboard`（iOS `.storyboard`/`.xib`，归入 `layout`）
- `strings`（iOS `.strings`/`.xcstrings`/`.stringsdict`，归入 `values`）
- `colorset`（iOS `*.colorset`，归入 `values`）
- `plist`（iOS `Info.plist` 等，归入 `xml`）
- `font`

对于不源自具体 iOS 资源目录的必需行——如运行时远程资源、已解析的系统引用、仅为满足 HarmonyOS 引用而创建的占位输出——将它们归入最接近的、便于审查的类别，而不是发明新的顶级类型类别。实际上：
- 值类引用（`string`、`color`）应使用 `values`
- 运行时远程资源应使用 `xml`，除非有更强证据表明它们表现为媒体资源
- 占位媒体输出应使用 `drawable`

### 8.1 归一化规则

对于限定词文件，去除限定词并记录基础类型。

**iOS 示例：**
- `logo.imageset/` → `imageset`（归入 `drawable`）
- `primary.colorset/` → `colorset`（归入 `values`）
- `AppIcon.appiconset/` → `appiconset`（归入 `mipmap`）
- `zh-Hans.lproj/Localizable.strings` → `strings`（归入 `values`）

### 8.2 `values` 规则

**iOS**：`.strings`/`.xcstrings`/`.stringsdict` 和 `.colorset` 条目统一归入 `values`。

### 8.3 其他 iOS 类型

如果原始 iOS 类型不属于主要类别之一（`storyboard`、`rawfile`），不要错误标记。使用：
- 仅当确实正确时才使用最接近的必需类别，否则
- 保留该行并在 `notes` 中说明原始 iOS 类型

`notes` 中的推荐回退：
- `原始 iOS 类型：storyboard`
- `原始 iOS 类型：rawfile`

---

## 9. 映射类型规则

建议的 `mapping_kind` 值：
- `direct copy`（直接复制）
- `rename`（重命名，如去掉 @Nx）
- `svg conversion`（SVG 转换，如 PDF→SVG）
- `layered-image conversion`（分层图片转换）
- `generated media`（生成媒体）
- `merged into json`（合并到 JSON）
- `unmappable`（不可映射）
- `fallback applied`（已应用回退）
- `placeholder created`（已创建占位符）
- `system resource resolved`（已解析系统资源）
- `remote resource (no local target)`（远程资源，无本地目标）

使用最简单的准确标签。

---

## 10. 一对一、一对多和多对一处理

### 10.1 一对一

示例：
- `Assets.xcassets/logo.imageset/logo@2x.png` → `entry/src/main/resources/xldpi/media/logo.png`

生成一条映射行。

### 10.2 一对多

示例：一个 imageset 有 @1x/@2x/@3x 三个文件，分别转换到三个密度目录：
- `logo.imageset/logo.png` → `mdpi/media/logo.png`
- `logo.imageset/logo@2x.png` → `xldpi/media/logo.png`
- `logo.imageset/logo@3x.png` → `xxxldpi/media/logo.png`

生成共享同一 iOS 资源路径的多条映射行。

### 10.3 多对一

示例：多个 iOS `.strings` 文件合并到一个 Harmony JSON 文件。

仍然每个 iOS 源条目生成一条映射行。

示例：
- `en.lproj/Localizable.strings#app_name` → `resources/en/element/string.json#app_name`
- `en.lproj/InfoPlist.strings#app_name` → `resources/en/element/string.json#app_name`

### 10.4 无 HarmonyOS 目标

当没有有效的 HarmonyOS 目标时，使用：
- `harmony_target = N/A`

并在 `notes` 中说明原因。

示例：
- Storyboard 没有直接的 ArkUI Cangjie 等价物
- 远程资源仅运行时存在
- SF Symbol 不可映射
- 未解析的 SPM 依赖资源没有提取目标

---

## 11. 必需的 Markdown 输出结构

写入 `resource_mapping_path` 的 markdown 必须包含以下部分。

### 11.1 标题

```md
# iOS 资源 ↔ HarmonyOS 资源映射
```

### 11.2 元数据

包含以下要点：
- 源端平台：iOS
- iOS 项目路径
- HarmonyOS 项目输出路径
- 资源源
- 资源源路径
- 生成时间戳

### 11.3 iOS 资源清单

使用 markdown 表格，至少包含以下列：
- `iOS 资源路径`
- `资源名称`
- `功能`
- `页面`
- `来源类别`
- `类型类别`
- `状态`
- `备注`

### 11.4 iOS → HarmonyOS 映射详情

使用 markdown 表格，至少包含以下列：
- `iOS 资源路径`
- `iOS 页面`
- `iOS 来源类别`
- `iOS 类型类别`
- `HarmonyOS 目标`
- `映射类型`
- `备注`

每条映射行必须包含 iOS 侧的页面/来源/类型字段。

### 11.5 未映射/不可映射/系统/远程摘要

包含一个紧凑的摘要表格或分组列表，涵盖：
- 没有直接 HarmonyOS 等价物的资源（Storyboard、PDF 矢量图等）
- iOS 系统资源（SF Symbols）
- 从依赖推断的仅库资源（SPM/CocoaPods）
- 运行时远程资源

### 11.6 快速发现

提供简短要点，突出与审查相关的发现，例如：
- 来自 `appiconset` 的应用图标
- 可能的第三方库资源（Pods 资源）
- iOS SF Symbols 不可映射
- PDF 矢量图不可映射（无法自动转 SVG）

---

## 12. 必需的回退标签

不要将必需字段留空。

必要时使用以下回退值：
- `screens` → `Unknown`
- `source_category` → 最佳证据类别；如仍不明确，使用 `第三方库资源（推断）` 或在 `notes` 中说明不确定性
- `type_category` → 如有效则使用基础 iOS 类型，否则仅当正确时使用最接近的有效类别并在 `notes` 中说明原始类型
- `harmony_target` → `N/A`
- `function` → 保守的描述性回退

---

## 13. 硬性要求

- 永远不要静默省略流水线观察到的 iOS 资源。
- `.strings`/`.xcstrings` 资源必须以条目粒度记录。
- 映射行必须保留 iOS 侧的页面/来源/类型元数据。
- 不可映射、仅库、系统和远程资源仍必须出现在映射 markdown 中。
- 如果判断是推断而非证明的，在 `notes` 中说明。
