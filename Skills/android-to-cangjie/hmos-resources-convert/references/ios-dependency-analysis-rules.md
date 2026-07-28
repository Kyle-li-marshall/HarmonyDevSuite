# iOS 资源依赖分析规则

本节定义 iOS 源端到 HarmonyOS 资源转换中的依赖分析规则。iOS 的资源引用方式与 Android 的 `@type/name` 语法完全不同——iOS 通过 API 调用按名称引用资源。依赖分析需要扫描 Swift / Objective-C 源码文件，提取这些 API 调用，并将引用的资源名解析为查找表中的具体值。

## 目录
1. [iOS 资源引用模式](#ios-资源引用模式)
2. [iOS 构建资源值查找表](#ios-构建资源值查找表)
3. [iOS 将引用解析为真实值](#ios-将引用解析为真实值)
4. [iOS 在哪里扫描依赖](#ios-在哪里扫描依赖)
5. [iOS 依赖验证](#ios-依赖验证)
6. [iOS 处理缺失的库资源](#ios-处理缺失的库资源)

---

## iOS 资源引用模式

iOS 通过 UIKit/Foundation API 按名称引用资源。从源码文件的 API 调用中提取这些引用。

### 引用提取正则模式

**Swift：**

| API 调用 | 引用的资源类型 | 正则模式 |
|---|---|---|
| `UIImage(named: "xxx")` | imageset | `UIImage\(named:\s*["']([^"']+)["']` |
| `UIColor(named: "xxx")` | colorset | `UIColor\(named:\s*["']([^"']+)["']` |
| `NSLocalizedString("xxx", ...)` | string | `NSLocalizedString\(\s*["']([^"']+)["']` |
| `UIFont(name: "xxx", size: ...)` | font | `UIFont\(name:\s*["']([^"']+)["']` |
| `Bundle.main.path(forResource: "xxx", ofType: "yyy")` | rawfile | `Bundle\.main\.path\(forResource:\s*["']([^"']+)["'].*ofType:\s*["']([^"']+)["']` |

**Objective-C：**

| API 调用 | 引用的资源类型 | 正则模式 |
|---|---|---|
| `[UIImage imageNamed:@"xxx"]` | imageset | `UIImage\s*imageNamed:\s*@"([^"]+)` |
| `[UIColor colorWithName:@"xxx"]` | colorset | `UIColor\s*colorWithName:\s*@"([^"]+)` |
| `NSLocalizedString(@"xxx", ...)` | string | `NSLocalizedString\(\s*@"([^"]+)` |
| `[UIFont fontWithName:@"xxx" size:...]` | font | `UIFont\s*fontWithName:\s*@"([^"]+)` |

**SwiftUI（额外）：**

| API 调用 | 引用的资源类型 | 正则模式 |
|---|---|---|
| `Image("xxx")` | imageset | `Image\(\s*["']([^"']+)["']` |
| `Color("xxx")` | colorset | `Color\(\s*["']([^"']+)["']` |
| `Text("xxx")` 或 `LocalizedStringKey` | string | 需结合上下文判断是否为本地化 key |
| `Font.custom("xxx", size: ...)` | font | `Font\.custom\(\s*["']([^"']+)["']` |

### iOS 系统资源引用

iOS 有两类系统资源，它们不存在于项目的 `Assets.xcassets` 中，不能直接转换：

**SF Symbols：**
- 通过 `Image(systemName: "xxx")`（SwiftUI）或 `UIImage(systemName: "xxx")`（UIKit）引用
- 正则模式（SwiftUI）：`Image\(systemName:\s*["']([^"']+)["']`
- 正则模式（UIKit）：`UIImage\(systemName:\s*["']([^"']+)["']`
- **处理方式**：记录为"iOS 系统资源（SF Symbol）"，不转换。在报告中提示开发者用 HarmonyOS 内置图标或自定义 SVG 替代。如果 SF Symbol 有已知 SVG 近似（如 `house` → 房屋图标），可以在报告中建议。

**UIKit 系统颜色：**
- `UIColor.systemBlue`、`UIColor.systemRed`、`UIColor.label`、`UIColor.separator` 等
- 正则模式：`UIColor\.(system[A-Z]\w+|label|secondaryLabel|tertiaryLabel|quaternaryLabel|separator|opaqueSeparator|link|placeholderText)`
- **处理方式**：记录为"iOS 系统颜色"，使用内置查找表解析为具体十六进制值（如 `systemBlue` → `#FF007AFF`）。如果不在查找表中，使用 `#FF000000` 回退并发出警告。

### Storyboard / XIB 中的引用

`.storyboard` 和 `.xib` 是 XML 文件，内部通过属性引用资源：

**图片引用：**
```xml
<imageView userLabel="Logo" image="logo" .../>
```
- 正则模式：`image="([^"]+)"`（在 `<imageView>` 等节点内）
- 提取的名称对应 `Assets.xcassets` 中的 imageset 名

**颜色引用：**
```xml
<color key="textColor" name="primary" .../>
```
- 正则模式：`<color[^>]*name="([^"]+)"`
- 提取的名称对应 `Assets.xcassets` 中的 colorset 名

**字符串引用：**
```xml
<label text="app_name" .../>
```
- 需结合 `IBInspectable` 或 `NSLocalizedString` 标记判断是否为本地化 key

---

## iOS 构建资源值查找表

从 iOS 项目源码构建查找表：

### 图片资源

解析 `Assets.xcassets/**/*.imageset/Contents.json`，构建：

```
imagesets:
  "logo" → { "1x": "logo.png", "2x": "logo@2x.png", "3x": "logo@3x.png" }
  "icon_back" → { "1x": "icon_back.png", "2x": "icon_back@2x.png" }
```

### 颜色资源

解析 `Assets.xcassets/**/*.colorset/Contents.json`，构建：

```
colors:
  "primary" → { "light": "#FFF57C00", "dark": "#FFFF9800" }
  "background" → { "light": "#FFFFFFFF", "dark": "#FF121212" }
```

### 字符串资源

解析 `.strings` 和 `.xcstrings` 文件，构建：

```
strings:
  "en":
    "app_name" → "My App"
    "greeting" → "Hello, %@!"
  "zh-Hans":
    "app_name" → "我的应用"
    "greeting" → "你好，%@！"
```

### 字体资源

扫描 `*.ttf`/`*.otf`/`*.ttc` 文件和 `Info.plist` 的 `UIAppFonts`，构建：

```
fonts:
  "CustomFont-Bold" → "CustomFont-Bold.ttf"
  "CustomFont-Regular" → "CustomFont-Regular.ttf"
```

### 原始文件资源

扫描项目内的 `*.json`/`*.plist`/`*.mp3` 等文件，构建：

```
rawfiles:
  "config" → "config.json"
  "bg_music" → "bg_music.mp3"
```

---

## iOS 将引用解析为真实值

### 解析算法

```
function resolve_ios(api_call, name, language="base", depth=0):
    if depth > 5: return UNRESOLVABLE
    if api_call == "UIImage(named:)":
        return lookup_table["imagesets"][name]  # 返回文件路径
    if api_call == "UIColor(named:)":
        color = lookup_table["colors"][name]
        return color[appearance]  # "light" 或 "dark"
    if api_call == "NSLocalizedString":
        return lookup_table["strings"][language][name]
    if api_call == "UIFont(name:)":
        return lookup_table["fonts"][name]
    if api_call == "Bundle.main.path(forResource:)":
        return lookup_table["rawfiles"][name]
    return UNRESOLVABLE
```

### 哪些会被解析

**值到值的引用**（主要目标）：
- `UIColor(named: "primary")` → 解析为十六进制颜色（如 `#FFF57C00`）
- `NSLocalizedString("greeting", ...)` → 解析为字符串字面量

**文件引用**（保留为 HarmonyOS 引用，不解析为值）：
- `UIImage(named: "logo")` → `$media:logo`（文件本身单独转换）
- `UIFont(name: "CustomFont", ...)` → 保留为字体引用，字体文件复制到 `rawfile/fonts/`
- `Bundle.main.path(forResource: "config", ofType: "json")` → `rawfile/config.json`

**无法解析的引用**（记录但保留原样）：
- `Image(systemName: "house")` — SF Symbol，iOS 系统资源
- `UIColor.systemBlue` — UIKit 系统颜色，使用查找表解析或回退

### 转换期间的解析

解析在转换时发生。将值从 iOS 格式转换为 HarmonyOS JSON 时：

1. 扫描 `.swift`/`.m`/`.storyboard`/`.xib` 文件，提取所有资源引用
2. 对每个引用，在查找表中查找
3. 如果找到，用格式规则转换具体值
4. 如果未找到，应用类型适当的回退值并记录

---

## iOS 在哪里扫描依赖

从 iOS 项目目录扫描所有源码文件的依赖：

### 高优先级（已转换资源 — 破损依赖会直接导致错误）

| 文件类型 | 扫描内容 | 重要性 |
|---|---|---|
| Swift 源码 | `UIImage(named:)`、`UIColor(named:)`、`NSLocalizedString`、`UIFont(name:)` | 页面归属和依赖验证 |
| Objective-C 源码 | `imageNamed:`、`colorWithName:`、`NSLocalizedString` | 同上 |
| SwiftUI View | `Image("xxx")`、`Color("xxx")`、`Text("xxx")` | SwiftUI 页面归属 |
| Storyboard / XIB | `image="xxx"`、`<color name="xxx">` | 布局间接引用 |
| Info.plist | `CFBundleDisplayName`、`UIAppFonts` | 应用名和字体注册 |

### 必需 — Storyboard / XIB（不转换，但必须验证依赖）

Storyboard 和 XIB 文件**不会**被转换为 HarmonyOS（它们使用 ArkUI Cangjie），但它们引用的资源——imageset、colorset、string——**必须**存在于转换输出中，以便开发者在重建 UI 时拥有所需的一切。

### 跳过（无有意义的依赖）

- 图片文件（PNG、JPG、PDF）— 二进制文件，无引用
- 字体文件（TTF、OTF、TTC）— 二进制文件，无引用
- `Contents.json` 本身 — 已在查找表构建阶段解析

---

## iOS 依赖验证

转换并解析引用后，验证输出是否自洽：

### 按资源类型检查

| 依赖类型 | 在 HarmonyOS 输出中检查位置 |
|---|---|
| `UIImage(named: "xxx")` | 在 `*/media/` 中查找 `xxx.*` |
| `UIColor(named: "xxx")` | 应在 `*/element/color.json` 中解析为十六进制 |
| `NSLocalizedString("xxx", ...)` | 应在 `*/element/string.json` 中解析为字面量 |
| `UIFont(name: "xxx", ...)` | 在 `rawfile/fonts/` 中查找 `xxx.*` |
| `Bundle.main.path(forResource: "xxx", ...)` | 在 `rawfile/` 中查找 `xxx.*` |
| `Image(systemName: "xxx")` | 记录为 SF Symbol，不验证 |
| `UIColor.system*` | 记录为系统颜色，不验证 |

### 限定词覆盖检查

当依赖被满足时，还要验证限定词覆盖。如果 imageset 有 `@2x` 和 `@3x` 变体，但转换输出只放在了 `xldpi` 而 `xxxldpi` 缺失，标记为不完整。如果 colorset 有 Light/Dark 变体，但转换输出只放在了 `base` 而 `dark` 缺失，标记为不完整。

---

## iOS 处理缺失的库资源

当从 iOS 源码转换时，SPM（Swift Package Manager）或 CocoaPods 依赖提供的资源将不在查找表中。本节描述如何优雅处理这些缺失。

### 识别库资源

iOS 库资源通常通过以下方式识别：

| 依赖管理器 | 资源位置 | 识别方式 |
|---|---|---|
| CocoaPods | `Pods/*/Assets/` 或 `.xcassets` | 路径在 `Pods/` 目录下 |
| SPM | 编译后的 `.bundle` 文件 | `Bundle(path: ...)` 引用 |
| 手动集成 | 项目内但非主 target | `project.pbxproj` 归属 |

### 从 Podfile / Package.swift 提取依赖

解析 `Podfile`：
```ruby
target 'MyApp' do
  use_frameworks!
  pod 'Alamofire', '~> 5.0'
  pod 'Kingfisher', '~> 7.0'
end
```

解析 `Package.swift`：
```swift
dependencies: [
    .package(url: "https://github.com/onevcat/Kingfisher.git", from: "7.0.0"),
]
```

在转换报告中，列出这些依赖及其可能的资源，以便开发者了解哪些库贡献了哪些缺失资源。

### 缺失资源的解析行为

当引用无法解析时：

1. **应用类型适当的回退值**：
   - imageset → 创建占位 SVG
   - colorset → `#FF000000`（黑色）
   - string → `""`
   - font → 使用系统字体，记录警告
   - rawfile → 跳过，记录警告

2. **将其记录为未满足的依赖**，包含：
   - 原始 API 调用（如 `UIImage(named: "library_icon")`）
   - 应用的回退值
   - 找到它的源文件和行号
   - 可能的库来源
   - 原因："SPM/CocoaPods 依赖资源在源码中不可用 — 已应用回退"

### 未解析引用分类

在报告中，将未解析的 iOS 引用分为以下类别：

1. **缺失的库资源** — 对可能来自 SPM/CocoaPods 依赖的资源的引用。
2. **SF Symbols** — iOS 系统图标，无鸿蒙资源等价物，记录为不可映射。
3. **UIKit 系统颜色** — iOS 系统颜色，使用查找表解析或回退。
4. **真正缺失** — 不匹配任何已知库模式且不在查找表中的引用。可能表明项目配置错误或未声明的依赖。
