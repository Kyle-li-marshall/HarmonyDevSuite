# Android 资源依赖分析规则

本文档定义在 Android 到 HarmonyOS 资源转换过程中如何提取、跟踪和解析资源间依赖关系。依赖分析无论资源来源如何都会运行——无论是来自反编译 APK（完整资源集）还是项目源码 `res/` 目录（可能缺少库资源）。使用源码 `res/` 时，更多引用将无法解析，但分析仍然至关重要，用于精确识别缺失的内容及原因。它还为映射 markdown 中推断页面归属、来源归属和面向审查的功能描述提供证据。

## 目录
1. [资源引用模式](#资源引用模式)
2. [构建资源值查找表](#构建资源值查找表)
3. [将引用解析为真实值](#将引用解析为真实值)
4. [在哪里扫描依赖](#在哪里扫描依赖)
5. [依赖验证](#依赖验证)
6. [处理缺失的库资源](#处理缺失的库资源)

---

## 资源引用模式

Android 资源使用 `@type/name` 语法相互引用。从 XML 属性值和文本内容中提取这些引用。

### 引用正则模式

使用以下模式从任何 XML 内容中提取资源引用：

```
@(color|drawable|mipmap|string|dimen|integer|bool|array|style|attr|id|layout|menu|anim|animator|raw|font|xml|plurals)/([a-zA-Z_][a-zA-Z0-9_]*)
```

捕获：
- 分组 1：资源类型（`color`、`drawable` 等）
- 分组 2：资源名称

### 系统资源引用

以 `@android:` 为前缀的引用（如 `@android:color/black`、`@android:drawable/ic_menu_close`）是操作系统提供的 Android 框架资源。这些资源在 HarmonyOS 中不存在，必须在转换期间解析为具体值——不能在输出中保留原样。

**系统资源解析规则：**
- `@android:color/*` — 使用内置 Android 系统颜色查找表（定义在 SKILL.md Step 5.2）解析。永远不要在转换输出中保留 `@android:color/*` 引用。如果颜色不在查找表中，使用反编译 APK 的框架资源或回退到 `#ff000000` 并发出警告。
- `@android:dimen/*` — 使用内置 Android 系统尺寸查找表（定义在 SKILL.md Step 5.2）解析。如果未找到，回退到 `0vp` 并发出警告。
- `@android:string/*` — 如可用则解析为已知英文字符串值，否则使用 `""` 并发出警告。
- `@android:integer/*` — 如可用则解析为已知值，否则使用 `0` 并发出警告。
- `@android:drawable/*` — 这些是 Android 框架 drawable（图标、背景）。在报告中记录为"系统 drawable — 需要手动替换"。如果从反编译 APK 转换，提取并转换该 drawable。否则，创建占位 SVG。

在转换报告中，将所有已解析的系统资源引用列在专门章节中，以便开发者验证解析值是否正确。

### 主题属性引用

使用 `?attr/name` 或 `?android:attr/name` 的引用是主题属性引用，在运行时解析。这些**无法**静态解析——它们取决于运行时应用的主题。将它们记录为"无法解析的主题属性"，并在转换输出中保留原样。

### XML 中的引用位置

资源引用可以出现在 Android XML 文件的多个位置：

**1. XML 属性值：**
```xml
<background android:drawable="@color/md_amber_700" />
<TextView android:text="@string/hello" android:textColor="@color/primary" />
<ImageView android:src="@drawable/icon" />
```

**2. 样式/主题 item 值：**
```xml
<style name="AppTheme">
    <item name="colorPrimary">@color/primary</item>
    <item name="android:windowBackground">@drawable/bg_window</item>
</style>
```

**3. 颜色状态列表引用：**
```xml
<selector>
    <item android:color="@color/pressed_color" android:state_pressed="true" />
    <item android:color="@color/default_color" />
</selector>
```

**4. Drawable XML 引用：**
```xml
<layer-list>
    <item android:drawable="@drawable/bg_layer" />
</layer-list>

<adaptive-icon>
    <background android:drawable="@color/ic_bg" />
    <foreground android:drawable="@mipmap/ic_fg" />
</adaptive-icon>
```

**5. Values XML 交叉引用（这些是解析的主要目标）：**
```xml
<!-- colors.xml -->
<color name="primary_light">@color/primary</color>

<!-- dimens.xml -->
<color name="margin_double">@dimen/margin_base</color>
```

## 页面和来源归属支持

使用依赖分析不仅是为了解析资源，还要为映射 markdown 收集证据。

### 页面归属证据来源

从以下来源收集证据：
- Activity
- Fragment
- Compose / UI 页面文件
- 导航图
- Activity 或 Fragment 引用的布局 XML 文件
- 页面引用的菜单 XML 文件
- 代码中的直接 `R.type.name` 引用

### 页面归属规则

- 如果页面直接引用资源，将资源归属到该页面。
- 如果页面引用了布局，而布局又引用了其他资源，将这些资源归属到该页面。
- 如果共享组件被多个页面引用，记录所有已知页面或使用 `Common`。
- 对于启动器图标、圆形图标、自适应图标、应用名称和应用级主题资源，使用 `references/android-resource-mapping-rules.md` 中定义的 `Launcher` 或 `Global`。
- 如果证据不足，使用 `Unknown`。

### 来源归属证据来源

从以下来源收集证据：
- 实际源码路径（`app/src/...`、本地模块 `src/...`）
- 反编译 APK 中存在但无匹配源码资源
- 资源命名前缀，如 `abc_*`、`mtrl_*`、`design_*`、`material_*`
- 声明的 Gradle 依赖
- Android 框架引用前缀 `@android:`
- 运行时 URL / 远程加载代码模式

### 功能描述证据来源

从以下来源收集证据：
- 资源名称语义
- XML 根类型（`vector`、`shape`、`selector`、`layer-list`、`adaptive-icon`）
- 使用位置标签或周围代码上下文
- manifest 用法（`android:icon`、`android:roundIcon` 等）

不要过度声明确定性。如果结论是推断的，在最终的映射行备注中保留该解释。

---


在解析引用之前，从资源源目录（反编译 `res/` 或源码 `res/`）构建完整的查找表。使用反编译 APK 时，该表是全面的。使用源码 `res/` 时，它只包含应用定义的资源——库资源将缺失，对它们的引用将在验证期间被标记。

### 值资源

解析所有 `values*/*.xml` 文件并构建映射：

```
colors:
  "primary" → "#FF6200EE"
  "primary_light" → "@color/primary"     # 引用链 — 将被解析
  "md_blue_500" → "#2196F3"

dimens:
  "margin_base" → "16dp"
  "margin_double" → "@dimen/margin_base"  # 引用链

strings:
  "app_name" → "My App"
  "greeting" → "Hello, %1$s!"

integers:
  "max_items" → "10"

bools:
  "is_tablet" → "false"
```

包含所有限定词变体（如 `values/colors.xml`、`values-night/colors.xml`、`values-ar/colors.xml`）。每个限定词变体在查找表中获得自己的条目。

### 文件资源

记录所有 drawable 和 mipmap 文件：

```
drawables:
  "icon" → "drawable/icon.png"
  "bg_card" → "drawable/bg_card.xml" (shape)
  "ic_arrow" → "drawable/ic_arrow.xml" (vector)

mipmaps:
  "ic_launcher" → "mipmap-anydpi-v26/ic_launcher.xml" (adaptive-icon)
  "ic_launcher_foreground" → "mipmap-xxxhdpi/ic_launcher_foreground.png"
```

---

## 将引用解析为真实值

关键步骤：遍历所有资源值，将引用替换为实际的具体值。

### 解析算法

```
function resolve(type, name, qualifier, depth=0):
    if depth > 5: return UNRESOLVABLE  # 防止无限循环
    value = lookup_table[qualifier][type][name]
    if value is a concrete value (hex color, number, string literal):
        return value
    if value matches @type/other_name:
        return resolve(type, other_name, qualifier, depth+1)
    if value matches ?attr/name:
        return UNRESOLVABLE  # 主题属性，无法静态解析
    return value
```

### 哪些会被解析

**值到值的引用**（主要目标）：
- `@color/name` → 解析为十六进制颜色（如 `@color/primary` → `#FF6200EE`）
- `@dimen/name` → 解析为尺寸值（如 `@dimen/margin_base` → `16dp`）
- `@string/name` → 解析为字符串值
- `@integer/name` → 解析为整数值
- `@bool/name` → 解析为布尔值

**文件引用**（保留为 HarmonyOS 引用，不解析为值）：
- `@drawable/name` → `$media:name`（文件本身单独转换）
- `@mipmap/name` → `$media:name`

**无法解析的引用**（记录但保留原样）：
- `?attr/name` — 主题属性取决于运行时主题
- `@style/name` — 样式在 HarmonyOS 中没有等价物

**系统资源**（解析为具体值，不保留为引用）：
- `@android:color/name` — 通过内置查找表解析为十六进制值
- `@android:dimen/name` — 通过内置查找表解析
- `@android:string/name` — 解析为已知字符串值
- `@android:drawable/name` — 从 APK 提取或用占位符替换

### 转换期间的解析

解析在转换时发生，而非作为单独的步骤。将值从 Android XML 转换为 HarmonyOS JSON 时：

1. 解析 XML 值
2. 如果是具体值（十六进制颜色、数字、字符串），直接使用格式规则转换
3. 如果是资源引用（`@type/name`）：
   a. 在查找表中查找
   b. 跟踪引用链到具体值
   c. 使用格式规则转换具体值
   d. 在 HarmonyOS JSON 输出中使用解析后的具体值
4. 如果引用无法解析，使用 HarmonyOS 引用语法（`$color:name`、`$float:name` 等）并记录

### 示例：完整解析链

Android `values/colors.xml`：
```xml
<color name="app_background">@color/surface_color</color>
<color name="surface_color">@color/md_grey_50</color>
<color name="md_grey_50">#FAFAFA</color>
```

解析：
- `app_background` → `@color/surface_color` → `@color/md_grey_50` → `#FAFAFA`

HarmonyOS `color.json` 输出：
```json
{
  "color": [
    {"name": "app_background", "value": "#ffFAFAFA"},
    {"name": "surface_color", "value": "#ffFAFAFA"},
    {"name": "md_grey_50", "value": "#ffFAFAFA"}
  ]
}
```

三者都解析为同一具体值。`#ffFAFAFA` 格式是应用 `#RRGGBB` → `#ffRRGGBB` 颜色格式转换后的结果。

---

## 在哪里扫描依赖

从资源源目录扫描所有资源文件的依赖，按优先级组织：

### 高优先级（已转换资源 — 破损依赖会直接导致错误）

| 文件类型 | 典型位置 | 重要性 |
|---|---|---|
| 自适应图标 XML | `mipmap-anydpi-v26/*.xml` | 引用颜色、drawable、mipmap 作为图标层 |
| 矢量 drawable | `drawable/*.xml`（根：`<vector>`） | 可能通过主题属性引用颜色 |
| 形状 drawable | `drawable/*.xml`（根：`<shape>`） | 可能引用颜色、尺寸 |
| 图层列表 drawable | `drawable/*.xml`（根：`<layer-list>`） | 引用其他 drawable |
| 选择器 drawable | `drawable/*.xml`（根：`<selector>`） | 为不同状态引用其他 drawable |
| 颜色状态列表 | `color/*.xml` | 引用其他颜色 |
| Values XML | `values*/*.xml` | 值类型之间的交叉引用 |

### 必需 — 布局和菜单（不转换，但必须验证依赖）

布局和菜单文件**不会**被转换为 HarmonyOS（它们使用 ArkUI Cangjie），但它们引用的资源——字符串、颜色、drawable、尺寸——**必须**存在于转换输出中，以便开发者在重建 UI 时拥有所需的一切。

| 文件类型 | 典型位置 | 重要性 |
|---|---|---|
| 布局 XML | `layout*/*.xml` | 引用每个 UI 组件使用的字符串、颜色、drawable、尺寸 |
| 菜单 XML | `menu/*.xml` | 引用操作栏/导航项的字符串和 drawable |

### 跳过（无有意义的依赖）

- 原始文件（`raw/`）
- 字体文件（`font/`）— 除非字体 XML 家族定义引用其他字体
- 图片文件（PNG、JPG、WEBP 等）— 二进制文件，无引用

---

## 依赖验证

转换并解析引用后，验证输出是否自洽：

### 按资源类型检查

| 依赖类型 | 在 HarmonyOS 输出中检查位置 |
|---|---|
| `@color/name` | 应在 `*/element/color.json` 中解析为十六进制。如未解析，检查 `name` 是否存在。 |
| `@drawable/name` | 在 `*/media/` 中查找 `name.*`（任何扩展名：.png、.svg、.jpg 等） |
| `@mipmap/name` | 同 drawable — mipmap 在 HarmonyOS 中放入 `media/` |
| `@string/name` | 应在 `*/element/string.json` 中解析为字面量。如未解析，检查 `name` 是否存在。 |
| `@dimen/name` | 应在 `*/element/float.json` 中解析为值。如未解析，检查 `name` 是否存在。 |
| `@integer/name` | 在 `*/element/integer.json` 中查找 `name` |
| `@bool/name` | 在 `*/element/boolean.json` 中查找 `name` |
| `@array/name` | 在 `*/element/strarray.json` 或 `*/element/intarray.json` 中查找 `name` |
| `@plurals/name` | 在 `*/element/plural.json` 中查找 `name` |
| `@style/name` | 标记为"不可映射类型"（样式在 HarmonyOS 中没有等价物） |
| `@attr/name` | 标记为"不可映射类型" |
| `@layout/name` | 标记为"不适用"（布局不转换） |
| `@id/name` | 标记为"不适用"（ID 是代码层面的关注点） |

### 限定词覆盖检查

当依赖被满足时，还要验证限定词覆盖。如果依赖资源存在于多个限定词目录中（如 `base`、`dark`、`ldpi`），依赖项理想情况下也应存在于匹配的限定词目录中。标记依赖项存在于 `base` 但依赖资源也有 `dark` 或密度限定变体的情况——依赖项可能也需要这些变体。

---

## 处理缺失的库资源

当从源码 `res/` 转换时（因为 APK 构建失败或没有 APK），库提供的资源将不在查找表中。本节描述如何优雅处理这些缺失。

### 识别库资源

许多常见 Android 库定义具有可识别命名模式的资源。使用这些启发式规则将未满足的依赖与可能的库来源关联：

| 库 | 常见资源前缀 |
|---|---|
| Material Components (`com.google.android.material`) | `material_*`、`design_*`、`mtrl_*`、`Widget.Material*`、`Theme.Material*` |
| AndroidX AppCompat (`androidx.appcompat`) | `abc_*`、`Widget.AppCompat.*` |
| AndroidX Core (`androidx.core`) | `notification_*`、`compat_*` |
| AndroidX ConstraintLayout | `constraint_*` |
| Google Play Services | `common_google_*` |

### 从 build.gradle 提取库依赖

解析 `build.gradle` 或 `build.gradle.kts` 以识别声明的库依赖：

```groovy
// build.gradle
dependencies {
    implementation 'com.google.android.material:material:1.9.0'
    implementation 'androidx.appcompat:appcompat:1.6.1'
    implementation 'androidx.core:core-ktx:1.12.0'
}
```

提取每个依赖的 group:artifact。在转换报告中，列出这些库及其可能的资源前缀，以便开发者了解哪些库贡献了哪些缺失资源。

### 缺失资源的解析行为

当引用无法解析（因为目标资源不在查找表中）时：

1. **应用类型适当的回退值**以确保输出无错误编译：
   - `$color:name` → `#ff000000`（黑色）
   - `$float:name` → `0vp`
   - `$string:name` → `""`
   - `$integer:name` → `0`
   - `$boolean:name` → `false`
2. **将其记录为未满足的依赖**，包含：
   - 原始引用（`@color/design_default_color_primary`）
   - 应用的回退值（`#ff000000`）
   - 找到它的源文件
   - 可能的库来源（如可从命名模式识别）
   - 原因："库资源在源码 res/ 中不可用 — 已应用回退"
3. **为什么用回退而不是保留引用**：在输出中保留 `$color:name` 引用会导致 HarmonyOS 编译错误。应用安全默认值确保项目可编译，开发者可以通过搜索记录的警告来识别和修复回退值。转换报告提供了所有已应用回退的完整列表。
4. **从反编译 APK 转换时**：未解析的引用应该非常罕见（APK 包含所有合并资源）。如果出现，将它们记录为错误而非警告——它们表明解析逻辑中有 bug。

### 未解析引用分类

在报告中，将未解析的引用分为以下类别：

1. **缺失的库资源** — 对可能来自声明库依赖的资源的引用。从源码 `res/` 转换时这些是预期内的。
2. **主题属性**（`?attr/name`）— 无论资源来源如何都无法静态解析。  
3. **系统资源**（`@android:type/name`）— Android 框架资源，必须使用内置查找表解析为具体值。如果解析失败，使用类型适当的默认值（颜色 → `#ff000000`、尺寸 → `0vp`、整数 → `0`、字符串 → `""`）并发出警告。系统资源引用绝不能出现在最终转换输出中。  
4. **真正缺失** — 不匹配任何已知库模式且不在查找表中的引用。这些可能表明项目配置错误或未声明的依赖。