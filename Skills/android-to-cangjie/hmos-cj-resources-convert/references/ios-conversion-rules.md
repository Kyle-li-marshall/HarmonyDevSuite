# iOS 到 HarmonyOS 资源转换规则

本文档包含将 iOS 项目资源转换为 HarmonyOS 格式的完整详细规则。在执行任何转换之前请阅读本文档。同时阅读 `references/ios-resource-mapping-rules.md` — 此处描述的每个转换结果都必须在其中体现为清单行和映射行。

## 目录
1. [iOS 资源目录结构](#ios-资源目录结构)
2. [Assets.xcassets 转换](#assetsxcassets-转换)
3. [字符串资源转换](#字符串资源转换)
4. [字体资源转换](#字体资源转换)
5. [原始文件转换](#原始文件转换)
6. [限定词映射](#限定词映射)
7. [特殊情况和边界情况](#特殊情况和边界情况)

---

## iOS 资源目录结构

iOS 项目的资源分散在多个位置，不像 Android 集中在 `res/` 下：

| 位置 | 内容 |
|---|---|
| `Assets.xcassets/` | 资源目录：图片集、颜色集、App 图标、启动图 |
| `*.lproj/Localizable.strings` | 本地化字符串（每语言一个 `.lproj` 文件夹） |
| `*.xcstrings` | Xcode 15+ String Catalog（JSON 格式，多语言合一文件） |
| `*.stringsdict` | 复数变体（plist XML 格式） |
| `Info.plist` | 应用配置（含应用名、支持的语言、字体注册） |
| `*.ttf` / `*.otf` / `*.ttc` | 自定义字体文件 |
| `*.storyboard` / `*.xib` | 布局文件（不直接转换，但需跟踪依赖） |
| 项目内任意目录 | 原始 bundled 文件（JSON、plist、音频、视频等） |

---

## Assets.xcassets 转换

`Assets.xcassets` 是 iOS 资源目录，内部按 "set" 组织，每个 set 是一个文件夹，内含 `Contents.json` 描述资源元数据 + 实际资源文件。

### imageset → media（图片集）

iOS `imageset` 包含 1x/2x/3x 三种密度的图片，对应 HarmonyOS 的密度限定词。

**目录结构示例：**
```
Assets.xcassets/
├── logo.imageset/
│   ├── Contents.json
│   ├── logo.png          (1x)
│   ├── logo@2x.png       (2x)
│   └── logo@3x.png       (3x)
```

**Contents.json 格式：**
```json
{
  "images": [
    {
      "filename": "logo.png",
      "idiom": "universal",
      "scale": "1x"
    },
    {
      "filename": "logo@2x.png",
      "idiom": "universal",
      "scale": "2x"
    },
    {
      "filename": "logo@3x.png",
      "idiom": "universal",
      "scale": "3x"
    }
  ],
  "info": {
    "author": "xcode",
    "version": 1
  }
}
```

**转换规则：**

| iOS scale | HarmonyOS 密度限定词 | HarmonyOS DPI 范围 |
|---|---|---|
| `1x` | `mdpi` | (120, 160] |
| `2x` | `xldpi` | (240, 320] |
| `3x` | `xxxldpi` | (480, 640] |

- 解析 `Contents.json`，为每个 `scale` 的图片文件确定目标密度目录
- 复制图片文件到对应密度目录：`<density>/media/<imageset_name>.png`
- **文件名重命名**：去掉 `@2x`/`@3x` 后缀，统一用 imageset 名作为文件名
  - `logo@2x.png` → `xldpi/media/logo.png`
  - `logo@3x.png` → `xxxldpi/media/logo.png`
- 如果只有 `1x`，放到 `base/media/`
- 如果 imageset 含 `dark` 外观变体（`appearances` 字段为 `luminosity: dark`），对应 HarmonyOS `dark` 限定词

**单比例矢量图（PDF）：**
- iOS imageset 可能含 `vector.pdf`（单比例矢量）
- HarmonyOS 支持 SVG，需将 PDF 转为 SVG
- 如果无法转换，记录为不可映射，提示开发者手动转换

### colorset → color.json（颜色集）

iOS `colorset` 定义颜色，支持 Light/Dark 外观变体。

**目录结构示例：**
```
Assets.xcassets/
├── primary.colorset/
│   ├── Contents.json
```

**Contents.json 格式（含 Light/Dark）：**
```json
{
  "colors": [
    {
      "color": {
        "color-space": "srgb",
        "components": {
          "red": "0.961",
          "green": "0.486",
          "blue": "0.000",
          "alpha": "1.000"
        }
      },
      "idiom": "universal"
    },
    {
      "appearances": [
        {
          "appearance": "luminosity",
          "value": "dark"
        }
      ],
      "color": {
        "color-space": "srgb",
        "components": {
          "red": "1.000",
          "green": "0.580",
          "blue": "0.000",
          "alpha": "1.000"
        }
      },
      "idiom": "universal"
    }
  ],
  "info": {
    "author": "xcode",
    "version": 1
  }
}
```

**转换规则：**

1. 解析 `Contents.json`，提取颜色值
2. 颜色值格式转换：
   - **浮点数组件**（0-1 范围）→ 转为 0-255 → 拼成 `#AARRGGBB`
     - `red: 0.961, green: 0.486, blue: 0.000, alpha: 1.000` → `R=245, G=124, B=0, A=255` → `#FF F57C00`
   - **十六进制字符串**（如 `#F57C00`）→ 直接用，补 alpha → `#FFF57C00`
   - **color-space**：`srgb` 直接用；`display-p3` 需标记为广色域，转 sRGB 近似值
3. Light/Dark 外观变体：
   - 无 `appearances` 的条目 → `base/element/color.json`
   - `luminosity: dark` 的条目 → `dark/element/color.json`
4. 输出格式：
   ```json
   {
     "color": [
       { "name": "primary", "value": "#FFF57C00" }
     ]
   }
   ```

### appiconset → media + layered-image（App 图标）

iOS App 图标在 `AppIcon.appiconset/` 中，含多种尺寸。

**转换规则：**
- 提取最大尺寸的图标作为 HarmonyOS `startIcon.png`，放到 `base/media/`
- 如果有多个尺寸，取 1024x1024 或最大的那个
- iOS 没有自适应图标的 background/foreground 分层概念，直接用单图作为 `startIcon`
- 记录所有尺寸，但只转换最大的一个

### 含命名空间的 imageset

iOS 资源目录支持文件夹命名空间（如 `Assets.xcassets/Icons/menu.imageset/`）。
- 命名空间用文件夹路径表示
- 转换时用下划线连接：`Icons/menu` → `menu`（或 `icons_menu` 如果需要避免冲突）
- 保持文件名可追溯

---

## 字符串资源转换

### .strings → string.json

iOS 传统的 `.strings` 文件是 `key = value;` 格式，每语言一个 `.lproj` 文件夹。

**文件结构示例：**
```
en.lproj/Localizable.strings     (英文)
zh-Hans.lproj/Localizable.strings (简体中文)
```

**.strings 文件格式：**
```
"app_name" = "My App";
"greeting" = "Hello, %@! You have %d messages.";
"with_apostrophe" = "It's a test";
```

**转换规则：**
1. 解析 `key = value;` 格式（注意分号结尾）
2. 去掉 key 和 value 两端的引号
3. 解析转义序列：`\"` → `"`, `\\` → `\`, `\n` → 换行
4. **限定词映射**：
   - `en.lproj/` → `en/element/string.json`
   - `zh-Hans.lproj/` → `zh_CN/element/string.json`（简体）
   - `zh-Hant.lproj/` → `zh_TW/element/string.json`（繁体）
   - `zh-Hans.lproj/` 是简体，映射到 `zh_CN`
   - 无 `.lproj` 的基础 `Localizable.strings` → `base/element/string.json`
5. 格式占位符转换：
   - iOS `%@` → HarmonyOS `%s`（字符串）
   - iOS `%d` / `%i` → `%d`（整数）
   - iOS `%f` → `%f`（浮点）
   - iOS `%1$@` → `%1$s`（位置参数）
6. 输出格式同 Android `string.json`：
   ```json
   {
     "string": [
       { "name": "app_name", "value": "My App" },
       { "name": "greeting", "value": "Hello, %s! You have %d messages." }
     ]
   }
   ```

### .xcstrings → string.json（String Catalog）

Xcode 15+ 的 `.xcstrings` 是 JSON 格式，多语言合一文件。

**.xcstrings 格式：**
```json
{
  "sourceLanguage": "en",
  "strings": {
    "app_name": {
      "localizations": {
        "en": { "stringUnit": { "state": "translated", "value": "My App" } },
        "zh-Hans": { "stringUnit": { "state": "translated", "value": "我的应用" } }
      }
    }
  },
  "version": 1
}
```

**转换规则：**
1. 解析 JSON，遍历 `strings` 对象的每个 key
2. 对每个 key 的 `localizations`，按语言输出到对应限定词目录：
   - `en` → `en/element/string.json`
   - `zh-Hans` → `zh_CN/element/string.json`
   - `zh-Hant` → `zh_TW/element/string.json`
   - `sourceLanguage` 的值 → `base/element/string.json`
3. 格式占位符转换同 `.strings` 规则

### .stringsdict → plural.json（复数）

iOS `.stringsdict` 是 plist XML 格式，定义复数变体。

**转换规则：**
- 解析 plist XML
- 提取每个 key 下的 `NSStringPluralRuleType` 定义
- 映射 iOS 量词到 HarmonyOS（完全一致）：
  - `zero` → `zero`
  - `one` → `one`
  - `two` → `two`
  - `few` → `few`
  - `many` → `many`
  - `other` → `other`
- 格式占位符转换（`%#@count@` → `%d`）
- 输出 `plural.json`

---

## 字体资源转换

iOS 自定义字体文件（`.ttf`、`.otf`、`.ttc`）直接复制到 HarmonyOS `rawfile/fonts/`。

**转换规则：**
- 扫描 `*.ttf`、`*.otf`、`*.ttc` 文件
- 直接复制到 `rawfile/fonts/`，保留原文件名
- 从 `Info.plist` 的 `UIAppFonts` / `ATSApplicationFontsPath` 数组读取已注册的字体列表，用于依赖分析
- 记录字体名（PostScript 名）用于后续代码映射

---

## 原始文件转换

iOS 项目中非 Asset Catalog 的 bundled 文件，对应 HarmonyOS `rawfile/`。

**转换规则：**
- JSON / plist 文件 → 复制到 `rawfile/`
- 音频文件（`.mp3`、`.caf`、`.m4a`、`.wav`）→ 复制到 `rawfile/`
- 视频文件（`.mp4`、`.mov`）→ 复制到 `rawfile/`
- 其他任意文件 → 复制到 `rawfile/`
- 保留原始文件名和目录结构

---

## 限定词映射

### 语言/地区限定词

iOS 用 `.lproj` 文件夹名或 BCP 47 语言标签表示语言/地区。

| iOS | HarmonyOS |
|---|---|
| `en` / `en-US` | `en` 或 `en_US` |
| `zh-Hans` | `zh_CN`（简体中文）|
| `zh-Hant` | `zh_TW`（繁体中文）|
| `zh-Hans-CN` | `zh_CN` |
| `zh-Hant-TW` | `zh_TW` |
| `zh-Hant-HK` | `zh_HK` |
| `ja` | `ja` |
| `ko` | `ko` |
| `ar` | `ar` |
| `fr` / `fr-FR` | `fr_FR` |
| `de` / `de-DE` | `de_DE` |
| `ru` | `ru` |
| `pt-BR` | `pt_BR` |
| `es` / `es-ES` | `es_ES` |

**解析规则：**
- iOS 语言标签用 `-` 分隔（如 `zh-Hans`）
- HarmonyOS 用 `_` 分隔语言和地区（如 `zh_CN`）
- 脚本标签（`Hans`/`Hant`）需映射到地区：`Hans` → `CN`，`Hant` → `TW`（除非指定了具体地区）

### 外观限定词（Light/Dark）

| iOS | HarmonyOS |
|---|---|
| Light（默认，无 appearances） | `base` |
| Dark（`luminosity: dark`） | `dark` |

### 密度限定词

iOS 用 `@1x`/`@2x`/`@3x` 文件名后缀或 `scale` 字段表示密度。

| iOS | HarmonyOS |
|---|---|
| `1x` | `mdpi` |
| `2x` | `xldpi` |
| `3x` | `xxxldpi` |

**注意**：iOS 没有 `ldpi`/`hdpi`/`xxldpi` 的概念，密度选择比 Android 简单。

### 设备限定词

iOS `idiom` 字段表示设备类型：

| iOS idiom | 处理方式 |
|---|---|
| `universal` | 通用，放到 `base` |
| `iphone` | 映射到 `base`（仓颉项目支持 `phone` 设备，但资源目录不按设备类型分）|
| `ipad` | 映射到 `base`（仓颉项目支持 `tablet` 设备，但资源目录不按设备类型分）|
| `tv` | 跳过（仓颉项目不支持 tv 设备） |
| `watch` | 跳过（仓颉项目不支持 wearable 设备） |
| `car` | 跳过（仓颉项目不支持 car 设备） |
| `mac` | 跳过（仓颉项目不支持 2in1 设备） |

### 组合限定词

HarmonyOS 限定词目录命名规则：
- 语言和地区用下划线连接：`zh_CN`
- 多个限定词类型用连字符分隔：`zh_CN-dark-xxxldpi`
- 顺序：`MCC_MNC-language_script_country/region-orientation-device-colormode-density`

iOS 的组合通常是 `zh-Hans.lproj` + imageset 的 `scale: 2x` + `luminosity: dark`，转换为 `zh_CN-dark-xldpi/media/`。

---

## 特殊情况和边界情况

### PDF 矢量图

iOS 支持单比例 PDF 矢量图（`imageset` 内的 `.pdf` 文件）。HarmonyOS 不支持 PDF 作为媒体资源。

**处理方式：**
1. 尝试将 PDF 转为 SVG（使用第三方工具如 `pdf2svg`）
2. 如果无法转换，记录为不可映射，提示开发者手动转为 SVG
3. 记录在转换报告中

### SF Symbols

iOS 的 SF Symbols 是苹果专属图标系统，不是普通图片资源。

**处理方式：**
- SF Symbols 在代码中用 `systemName` 引用（如 `UIImage(systemName: "house")`），不在 Assets.xcassets 里
- 记录为 iOS 系统资源，不转换
- 提示开发者用 HarmonyOS 内置图标或自定义 SVG 替代

### Asset Catalog 内的文件夹引用

Xcode 支持用 "folder reference"（蓝色文件夹）引用整个目录。这些文件夹内的资源不在 Asset Catalog 里，但会被打包。

**处理方式：**
- 扫描 `project.pbxproj` 的 `PBXFileReference` 中 `lastKnownFileType = folder` 的条目
- 将这些文件夹内的资源作为原始文件复制到 `rawfile/`

### Info.plist 中的应用名

iOS 应用显示名在 `Info.plist` 的 `CFBundleDisplayName`（或 `CFBundleName`）。

**转换规则：**
- 读取 `CFBundleDisplayName` → 写入 `base/element/string.json` 的 `app_name`
- 如果有 `InfoPlist.strings`（本地化应用名），按语言分别写入对应 `string.json`

### 多 targets 项目

iOS 项目可能有多个 target（如 App + Extension）。鸿蒙仓颉项目支持多模块体系（HAP/HAR），可对应 iOS 的多 target 架构。

**Step 1 — 识别 target：** 解析 `project.pbxproj` 中的 `PBXNativeTarget`，按 `productType` 分类：

| productType | target 类型 | 默认处理 |
|---|---|---|
| `com.apple.product-type.application` | 主 App | **转换** → Entry HAP (`entry/`) |
| `com.apple.product-type.app-extension` | Extension（Share/Widget/Notification 等） | 记录，默认不转换 |
| `com.apple.product-type.application.watchapp` | Watch App | 跳过（仓颉项目不支持 wearable 设备） |
| `com.apple.product-type.watchkit-extension` | Watch Extension | 跳过（同上） |
| `com.apple.product-type.bundle.unit-test` | 单元测试 | 跳过 |
| `com.apple.product-type.bundle.ui-testing` | UI 测试 | 跳过 |

**Step 2 — 默认行为（只转主 App）：**
- 识别主 App target（通常名不含 `Extension`/`Test`/`Widget`）
- 只转换主 App target 的资源 → 写入 `entry/src/main/resources/`
- Extension/Widget 的资源在报告中单独列出，标注为"未转换（Extension target）"

**Step 3 — 可选：多 target 转换为鸿蒙多模块：** 如果用户要求将 Extension 资源也转换：

| iOS Extension target | 鸿蒙模块 | 模块目录 | 鸿蒙方案 |
|---|---|---|---|
| Share Extension | Feature HAP | `feature_share/src/main/resources/` | 分享 Ability |
| WidgetKit Widget | Feature HAP | `feature_widget/src/main/resources/` | 服务卡片（Form） |
| Notification Content | Feature HAP | `feature_notification/src/main/resources/` | 通知内容展示 |
| Notification Service | 无需模块 | — | 鸿蒙 Push Service 替代 |
| Siri Intents | Feature HAP | `feature_siri/src/main/resources/` | 意图处理 |
| Broadcast Upload | Feature HAP | `feature_broadcast/src/main/resources/` | 直播上传 |
| Watch App | 跳过 | — | 仓颉项目不支持 wearable 设备 |
| Watch Extension | 跳过 | — | 同上 |

处理流程：
1. 为每个 Extension 创建对应的鸿蒙 Feature HAP 模块
2. 在 `build-profile.json5` 中注册新模块
3. 扫描 Extension target 的资源（Assets.xcassets、.lproj、Info.plist 等）
4. 按标准规则转换，写入 `<feature_module>/src/main/resources/`
5. Extension 的 `Info.plist` 中 `CFBundleDisplayName` → 对应模块 `module.json5` 的 label
6. Extension 的 Storyboard/Xib 无鸿蒙资源等价物，记录为不可映射
7. 每个模块的资源天然隔离，不会冲突（鸿蒙多模块各自有独立 `resources/`）

**多模块工程目录示例：**
```
ohos_project/
├── AppScope/                              ← 应用级配置
├── entry/src/main/resources/              ← 主 App（Entry HAP）
├── feature_share/src/main/resources/      ← Share Extension（Feature HAP）
├── feature_widget/src/main/resources/     ← Widget Extension（Feature HAP）
├── build-profile.json5                    ← 注册所有模块
└── oh-package.json5
```

### BOM 和编码

某些 `.strings` 文件可能有 BOM（字节顺序标记）或非 UTF-8 编码（如 UTF-16）。以声明的编码读取，输出 UTF-8 JSON。
