# Android 到 HarmonyOS 资源转换规则

本文档包含将 Android 资源转换为 HarmonyOS 格式的完整详细规则。在执行任何转换之前请阅读本文档。在生成 `resource_mapping_path` 指定的映射 markdown 时，也请阅读 `references/android-resource-mapping-rules.md` — 此处描述的每个转换结果都必须在其中体现为清单行和映射行。

## 目录
1. [Android 资源目录结构](#android-资源目录结构)
2. [HarmonyOS 资源目录结构](#harmonyos-资源目录结构)
3. [Values XML 到 Element JSON 转换](#values-xml-到-element-json-转换)
4. [媒体资源转换](#媒体资源转换)
5. [限定词映射](#限定词映射)
6. [多模块项目](#多模块项目)
7. [特殊情况和边界情况](#特殊情况和边界情况)

---

## Android 资源目录结构

Android 资源位于 `app/src/main/res/` 下。常见子目录：

| 目录 | 内容 |
|---|---|
| `drawable/` | 图片（PNG、JPG、GIF、WEBP、BMP）和 XML drawable（形状、选择器、图层列表、矢量 drawable） |
| `drawable-<限定词>/` | 带限定词的 drawable 变体（如 `drawable-hdpi`、`drawable-night`） |
| `mipmap/` | 启动器图标（通常有多种密度） |
| `mipmap-<限定词>/` | 带限定词的启动器图标变体 |
| `values/` | 定义字符串、颜色、尺寸、样式、主题、数组等的 XML 文件 |
| `values-<限定词>/` | 带限定词的值变体（如 `values-ar`、`values-zh-rCN`、`values-night`） |
| `layout/` | XML 布局定义 |
| `anim/` | 补间动画 XML |
| `animator/` | 属性动画 XML |
| `color/` | 颜色状态列表 XML |
| `menu/` | 菜单定义 XML |
| `raw/` | 原样复制的任意文件 |
| `xml/` | 任意 XML 文件（偏好设置、配置等） |
| `font/` | 字体文件（TTF、OTF、TTC） |
| `transition/` | 过渡动画 XML |
| `interpolator/` | 动画插值器 XML |

## HarmonyOS 资源目录结构

HarmonyOS 资源位于 `entry/src/main/resources/` 下。结构：

```
resources/
├── base/                    # 默认资源
│   ├── element/             # 键值资源（JSON）
│   │   ├── string.json
│   │   ├── color.json
│   │   ├── float.json
│   │   ├── integer.json
│   │   ├── boolean.json
│   │   ├── plural.json
│   │   ├── strarray.json
│   │   └── intarray.json
│   ├── media/               # 图片、音频、视频
│   │   ├── icon.png
│   │   └── ...
│   └── profile/             # JSON 配置文件
│       └── ...
├── <限定词>/                 # 限定资源（如 zh_CN、dark、ldpi）
│   ├── element/
│   ├── media/
│   └── profile/
├── rawfile/                 # 原始文件（按路径访问）
└── resfile/                 # 原始文件（解压到沙箱）
```

## 映射输出要求

除了执行实际转换外，还需记录足够的元数据，以便后续写入 `resource_mapping_path` 指定的 markdown。

### 必需的记录行为

- 转换期间观察到的每个 Android 资源都必须创建一条 Android 资源清单记录。
- 每次转换结果必须创建至少一条映射记录。
- 即使资源被跳过、不可映射、解析为系统资源、视为仅库资源或识别为运行时远程资源，仍必须记录。
- 对于 `values/*.xml`，以条目粒度记录清单和映射行，使用 `file_path#tag/name`。

### 记录示例

- `res/drawable/icon.png` 直接复制 → 清单行 + 映射行，`mapping_kind = direct copy`
- `res/drawable/ic_back.xml` 转换为 SVG → 清单行 + 映射行，`mapping_kind = svg conversion`
- `res/mipmap-anydpi-v26/ic_launcher.xml` 转换为分层图片 JSON 和生成的背景 PNG → 一条清单行 + 多条映射行
- `res/layout/activity_main.xml` 未转换 → 清单行 + 映射行，`HarmonyOS Target = N/A`

### 多对一和一对多规则

- 多个 Android `values` 条目可能落入同一 HarmonyOS JSON 文件。仍为每个 Android 源条目生成一条映射行。
- 一个 Android 源可能生成多个 HarmonyOS 目标。为每个目标生成一条映射行。

---


### strings.xml → string.json

**Android 格式：**
```xml
<resources>
    <string name="app_name">My App</string>
    <string name="greeting">Hello, %1$s! You have %2$d messages.</string>
    <string name="with_apostrophe">It\'s a test</string>
    <string name="with_html"><![CDATA[<b>Bold</b> text]]></string>
</resources>
```

**HarmonyOS 格式：**
```json
{
  "string": [
    {
      "name": "app_name",
      "value": "My App"
    },
    {
      "name": "greeting",
      "value": "Hello, %1$s! You have %2$d messages."
    },
    {
      "name": "with_apostrophe",
      "value": "It's a test"
    },
    {
      "name": "with_html",
      "value": "<b>Bold</b> text"
    }
  ]
}
```

**规则：**
- 移除 Android 转义序列：`\'` → `'`、`\"` → `"`
- 解码 XML 实体：`&amp;` → `&`、`&lt;` → `<`、`&gt;` → `>`、`&quot;` → `"`、`&apos;` → `'`
- 从 CDATA 部分提取文本
- 保留格式占位符（`%1$s`、`%2$d` 等）— HarmonyOS 使用相同格式
- 如字符串值在 Android XML 中被引号包裹（`"some text"`），移除外层引号
- 跳过带 `translatable="false"` 属性的 `<string>` 元素？不 — 仍包含它们，因为它们可能在运行时使用。但需注明可翻译状态。

### colors.xml → color.json

**Android 格式：**
```xml
<resources>
    <color name="primary">#FF6200EE</color>
    <color name="background">#FFFFFF</color>
    <color name="semi_transparent">#80000000</color>
    <color name="shorthand">#F00</color>
</resources>
```

**HarmonyOS 格式：**
```json
{
  "color": [
    {
      "name": "primary",
      "value": "#FF6200EE"
    },
    {
      "name": "background",
      "value": "#ffFFFFFF"
    },
    {
      "name": "semi_transparent",
      "value": "#80000000"
    },
    {
      "name": "shorthand",
      "value": "#ffFF0000"
    }
  ]
}
```

**规则：**
- `#AARRGGBB`（8 位）→ 保持原样（HarmonyOS 使用相同格式：前 2 位 = 透明度）
- `#RRGGBB`（6 位）→ 前加 `ff` → `#ffRRGGBB`
- `#ARGB`（4 位）→ 展开每位：`#8F00` → `#88FF0000`
- `#RGB`（3 位）→ 展开每位并加 `ff`：`#F00` → `#ffFF0000`
- 颜色值在 Android 中不区分大小写；保留原始大小写或归一化

### dimens.xml → float.json

**Android 格式：**
```xml
<resources>
    <dimen name="text_size">16sp</dimen>
    <dimen name="margin_large">24dp</dimen>
    <dimen name="border_width">1px</dimen>
    <dimen name="line_height">20dp</dimen>
</resources>
```

**HarmonyOS 格式：**
```json
{
  "float": [
    {
      "name": "text_size",
      "value": "16fp"
    },
    {
      "name": "margin_large",
      "value": "24vp"
    },
    {
      "name": "border_width",
      "value": "1px"
    },
    {
      "name": "line_height",
      "value": "20vp"
    }
  ]
}
```

**单位映射：**
| Android 单位 | HarmonyOS 单位 | 说明 |
|---|---|---|
| `dp` | `vp` | 密度无关像素 → 虚拟像素 |
| `dip` | `vp` | 同 dp |
| `sp` | `fp` | 缩放无关像素 → 字体像素 |
| `px` | `px` | 物理像素（保持原样） |
| `pt` | `vp` | 磅 → 用 vp 近似（乘以 1.33） |
| `in` | `vp` | 英寸 → 转为 vp（乘以 160） |
| `mm` | `vp` | 毫米 → 转为 vp（乘以 6.3） |
| （无单位） | `vp` | 纯数字 → 追加 `vp` |

### integers.xml → integer.json

**Android 格式：**
```xml
<resources>
    <integer name="max_items">10</integer>
    <integer name="animation_duration">300</integer>
</resources>
```

**HarmonyOS 格式：**
```json
{
  "integer": [
    {
      "name": "max_items",
      "value": 10
    },
    {
      "name": "animation_duration",
      "value": 300
    }
  ]
}
```

**规则：**
- **关键**：整数值必须存储为 JSON 数字类型，而非 JSON 字符串。`"value": 10` 是正确的；`"value": "10"` 是错误的，会导致 HarmonyOS 编译错误。
- 使用 `parseInt()` 或等效方法将 XML 文本内容解析为整数。解析前移除任何空白。
- 如值是资源引用（`@integer/other`），先解析引用链，然后将最终解析值存储为 JSON 数字。
- 如值包含十六进制前缀（`0x`），解析为十六进制并存储十进制整数结果。
- 如值在解析后无法解析为整数，发出警告并使用 `0` 作为回退。
- 整数数组值（`<integer-array>`）遵循相同规则 — 每个 `<item>` 值必须是 JSON 数字。

### bools.xml → boolean.json

**Android 格式：**
```xml
<resources>
    <bool name="is_tablet">false</bool>
    <bool name="show_ads">true</bool>
</resources>
```

**HarmonyOS 格式：**
```json
{
  "boolean": [
    {
      "name": "is_tablet",
      "value": false
    },
    {
      "name": "show_ads",
      "value": true
    }
  ]
}
```

### arrays.xml → strarray.json / intarray.json

**Android 字符串数组：**
```xml
<resources>
    <string-array name="colors">
        <item>Red</item>
        <item>Green</item>
        <item>Blue</item>
    </string-array>
</resources>
```

**HarmonyOS strarray.json：**
```json
{
  "strarray": [
    {
      "name": "colors",
      "value": [
        {
          "value": "Red"
        },
        {
          "value": "Green"
        },
        {
          "value": "Blue"
        }
      ]
    }
  ]
}
```

**Android 整数数组：**
```xml
<resources>
    <integer-array name="scores">
        <item>100</item>
        <item>200</item>
        <item>300</item>
    </integer-array>
</resources>
```

**HarmonyOS intarray.json：**
```json
{
  "intarray": [
    {
      "name": "scores",
      "value": [
        {
          "value": 100
        },
        {
          "value": 200
        },
        {
          "value": 300
        }
      ]
    }
  ]
}
```

### plurals.xml → plural.json

**Android 格式：**
```xml
<resources>
    <plurals name="items_count">
        <item quantity="one">%d item</item>
        <item quantity="other">%d items</item>
    </plurals>
</resources>
```

**HarmonyOS 格式：**
```json
{
  "plural": [
    {
      "name": "items_count",
      "value": [
        {
          "quantity": "one",
          "value": "%d item"
        },
        {
          "quantity": "other",
          "value": "%d items"
        }
      ]
    }
  ]
}
```

**支持的量词（两者相同）：** `zero`、`one`、`two`、`few`、`many`、`other`

---

## 媒体资源转换

### Drawable 图片 → media

将图片文件从 Android `drawable/` 直接复制到 HarmonyOS `base/media/`：
- HarmonyOS 支持的格式：PNG、JPG、GIF、SVG、WEBP、BMP
- 这些也都是常见的 Android 格式，因此直接复制即可
- **不要复制 XML drawable**（形状、选择器、矢量 drawable、图层列表、ripple 效果）— 这些没有直接的 HarmonyOS 等价物

### 识别 XML 与图片 drawable

在 `drawable/` 目录中，文件可以是图片或 XML：
- `.png`、`.jpg`、`.jpeg`、`.gif`、`.webp`、`.bmp`、`.svg` → 图片文件，复制到 `media/`
- `.xml` → XML drawable，**转换为 SVG**（详见 `references/xml-drawable-to-svg-rules.md`）。HarmonyOS 在 `media/` 中原生支持 SVG。输出为 `<原始名称>.svg` 到目标 `media/` 目录。
- `.9.png` → 九宫格图片：复制到 `media/` 前将 `.9.png` **重命名**为 `_9.png`。HarmonyOS 不允许资源文件名中包含 `.` 字符（最终扩展名分隔符除外，如 `abc_btn.9.png` 是无效的 HarmonyOS 资源名）。将 `.9.png` 后缀替换为 `_9.png`（如 `abc_btn_default.9.png` → `abc_btn_default_9.png`）。此重命名也必须应用于所有密度限定目录（`drawable-hdpi/`、`drawable-xhdpi/` 等）。在转换报告中记录九宫格拉伸行为已丢失，开发者可能需要在 ArkUI Cangjie 代码中实现等效的可拉伸行为。同时更新转换输出中所有对九宫格文件的引用，使用新的 `_9` 命名。

### XML Drawable → SVG 转换（摘要）

Android XML drawable 应转换为 SVG 格式以用于 HarmonyOS。主要可转换类型有：

1. **VectorDrawable**（`<vector>`）— 最直接。Android 的 `pathData` 使用与 SVG `d` 属性相同的语法。将 `<path>`、`<group>`、`<clip-path>` 元素转换为 SVG 等价物。

2. **ShapeDrawable**（`<shape>`）— 将矩形、椭圆、线条和环转换为 SVG `<rect>`、`<ellipse>`、`<line>` 或 `<circle>` 元素，带有适当的填充、描边和渐变属性。

3. **LayerListDrawable**（`<layer-list>`）— 每个 `<item>` 成为嵌套 SVG 元素，按文档顺序分层。

4. **StateListDrawable**（`<selector>`）— 提取默认（无状态）`<item>` 或最后一个 `<item>` 作为回退，并转换为 SVG。在转换报告中记录依赖状态的 item 需要手动处理。

5. **不可转换类型** — `<ripple>`、`<animated-vector>`、`<animated-selector>`、`<transition>` 仍记录为不可映射，因为它们涉及 SVG 无法表示的运行时行为。

完整的详细转换规则和示例，请阅读 `references/xml-drawable-to-svg-rules.md`。

### Mipmap → media

来自 `mipmap/` 目录的启动器图标放入 `base/media/`（或限定的 `media/`）：
- 通常命名为 `ic_launcher.png`、`ic_launcher_round.png`、`ic_launcher_foreground.png`、`ic_launcher_background.png`
- PNG/WEBP 启动器图标 → 直接复制到目标 `media/` 目录
- **自适应图标 XML 文件**（`<adaptive-icon>` 根元素，常见于 `mipmap-anydpi-v26/`）→ 转换为 HarmonyOS 分层图片 JSON。解析 XML，提取 `background` 和 `foreground` 层引用，并使用以下规则转换。输出为 `<原始名称>_layered_image.json` 到目标 `media/` 目录。只有 `background` 和 `foreground` 是 `"layered-image"` 对象下的有效键 — 跳过 `monochrome` 或任何其他元素。

**分层图片值的引用转换规则：**
- `@drawable/xxx` → `$media:xxx`
- `@mipmap/xxx` → `$media:xxx`
- `@color/xxx` → **不得使用 `$color:xxx`** — `layered-image` 只接受 `$media:` 引用。参见下文颜色背景处理。

**颜色背景处理（关键）：**

HarmonyOS `layered-image` 不支持 `$color:xxx` — 只有 `$media:xxx` 对 `background` 和 `foreground` 有效。当 Android `<background>`（或 `<foreground>`）指向颜色资源（`@color/xxx`）时：

1. 通过在已转换的 `color.json` 或 Android `colors.xml` 中查找来解析实际十六进制颜色值。如颜色本身引用另一个颜色，跟踪引用链获取最终十六进制值。
2. 生成一个用该十六进制值完全填充的纯色 PNG 图片。任何合理尺寸均可（如 1×1 像素或 108×108 像素）。
3. 将 PNG 保存为 `<颜色名>_bg.png` 到 `base/media/`（如 `md_orange_700_bg.png`）。
4. 在分层图片 JSON 中使用 `$media:<颜色名>_bg`。

**自适应图标 JSON 格式示例：**

对于 `ic_launcher.xml`：
```xml
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@color/md_orange_700" />
    <foreground android:drawable="@mipmap/ic_launcher_foreground" />
    <monochrome android:drawable="@drawable/ic_launcher_monochrome" />
</adaptive-icon>
```

假设 `@color/md_orange_700` 解析为 `#F57C00`。生成 `base/media/md_orange_700_bg.png`（纯色 `#F57C00`）。转换为 `ic_launcher_layered_image.json`：
```json
{
  "layered-image": {
    "background": "$media:md_orange_700_bg",
    "foreground": "$media:ic_launcher_foreground"
  }
}
```

注意：`monochrome` 元素没有 HarmonyOS `layered-image` 等价物，因此从 JSON 输出中省略。但不要完全忽略它 — 它引用的 drawable（如 `@drawable/ic_launcher_monochrome`）是真实资源，应作为普通 drawable 转换并包含在依赖分析中。如源 `res/` 目录中缺失（即来自库），将其记录为未满足依赖并在 Step 5 中尝试通过 APK 反编译恢复，就像任何其他缺失资源一样。
- **VectorDrawable XML 文件**（如在 mipmap 目录中找到 `<vector>` 根元素）→ 转换为 SVG，与 drawable 矢量相同

**常见模式**：`mipmap-anydpi-v26/` 在 Android 项目中极为常见。限定词 `anydpi-v26` 应解析为 `anydpi`（→ `base`）+ `v26`（→ 去除）。其中的文件通常是 `<adaptive-icon>` XML — 通过读取 XML 根元素来分类内容类型，而非根据目录限定词拒绝。

### 原始文件 → rawfile

将所有文件从 Android `raw/` 复制到 HarmonyOS `rawfile/`：
- 保留原始文件名
- 在两个系统中都按路径访问

### 字体文件 → rawfile/fonts

将字体文件从 Android `font/` 复制到 HarmonyOS `rawfile/fonts/`：
- `.ttf`、`.otf`、`.ttc` 文件 → 直接复制
- 字体 XML 文件（字体系列定义）→ 记录为不可映射

---

## 限定词映射

### 密度限定词

Android 和 HarmonyOS 的命名约定不同，因为 HarmonyOS 使用不同的 DPI 范围标签：

| Android 限定词 | 大约 DPI | HarmonyOS 限定词 | HarmonyOS DPI 范围 |
|---|---|---|---|
| `ldpi` | 120 | `sdpi` | (0, 120] |
| `mdpi` | 160 | `mdpi` | (120, 160] |
| `tvdpi` | 213 | `ldpi` | (160, 240] |
| `hdpi` | 240 | `ldpi` | (160, 240] |
| `xhdpi` | 320 | `xldpi` | (240, 320] |
| `xxhdpi` | 480 | `xxldpi` | (320, 480] |
| `xxxhdpi` | 640 | `xxxldpi` | (480, 640] |
| `nodpi` | N/A | `base` | 无密度限定词；使用 base |
| `anydpi` | N/A | `base` | 无密度限定词；使用 base |

### 语言/地区限定词

Android 格式：`<类型>-<语言>` 或 `<类型>-<语言>-r<地区>`
HarmonyOS 格式：`<语言>` 或 `<语言>_<地区>`

**示例：**
| Android | HarmonyOS |
|---|---|
| `values-ar` | `ar/element/` |
| `values-zh` | `zh/element/` |
| `values-zh-rCN` | `zh_CN/element/` |
| `values-zh-rTW` | `zh_TW/element/` |
| `values-en` | `en/element/` |
| `values-en-rUS` | `en_US/element/` |
| `values-en-rGB` | `en_GB/element/` |
| `values-fr-rFR` | `fr_FR/element/` |
| `values-ja` | `ja/element/` |
| `values-ko` | `ko/element/` |
| `drawable-zh-rCN-hdpi` | `zh_CN-ldpi/media/` |

**解析 Android 语言限定词：**
- 语言代码：2 或 3 个小写字母（ISO 639）
- 地区代码：前缀 `r`，2 个大写字母（ISO 3166-1）— 去除 `r` 前缀
- 脚本代码（BCP 47）：前缀 `b+`，如 `b+sr+Latn` → `sr_Latn`

### 方向限定词

| Android | HarmonyOS |
|---|---|
| `land` | `horizontal` |
| `port` | `vertical` |

### 夜间模式限定词

| Android | HarmonyOS |
|---|---|
| `night` | `dark` |
| `notnight` | `light` |

### 组合多个限定词

Android 目录名可以包含用连字符分隔的多个限定词，如 `drawable-zh-rCN-night-hdpi` 或 `mipmap-anydpi-v26`。

**关键 — 转换前构建源资源清单：**
一个常见的失败模式是静默跳过整个目录（如 `values-ru/`、`drawable-night/`、`mipmap-anydpi-v26/`），因为它们没有在资源类型映射表中明确列出。为防止此问题，在转换前通过递归 glob 构建所有源资源文件的完整清单，转换后验证 `清单数 == 已转换数 + 不可映射数`。这保证了无论目录命名如何都能完整覆盖。

**解析任何 Android 资源目录名的算法：**

1. 按 `-` 分割目录名获取段
2. 第一段是资源类型（`drawable`、`mipmap`、`values` 等）
3. 其余段是限定词。从左到右解析，识别：
   - 语言代码：2-3 个小写字母（如 `zh`、`ar`、`en`）
   - 地区代码：`r` + 2 个大写字母（如 `rCN`、`rUS`）— 总是跟在语言后面
   - 密度：`ldpi`、`mdpi`、`hdpi`、`xhdpi`、`xxhdpi`、`xxxhdpi`、`nodpi`、`anydpi`、`tvdpi`
   - 方向：`land`、`port`
   - 夜间模式：`night`、`notnight`
   - API 级别：`v` 后跟数字（如 `v26`、`v21`）— **去除，不拒绝**
   - 屏幕尺寸限定词：`sw<N>dp`、`w<N>dp`、`h<N>dp`、`small`、`normal`、`large`、`xlarge` — **跳过整个目录，标记为不可映射**
   - 其他不支持的限定词 — **去除，不拒绝**
4. 将每个识别的限定词映射到其 HarmonyOS 等价物
5. 仅去除 API 级别、布局方向、屏幕形状、HDR 和宽高比限定词（参见下文"不支持的 Android 限定词"）
6. 如有任何屏幕尺寸限定词残留（`sw<N>dp`、`w<N>dp`、`h<N>dp`、`small`/`normal`/`large`/`xlarge`），跳过整个目录 — 将所有资源标记为"不可映射"，原因为"不支持的限定词"
7. 如去除后没有可映射或保留的限定词残留，使用 `base/`
8. 按正确顺序重新组装剩余 HarmonyOS 限定词：MCC_MNC-语言_脚本_国家/地区-方向-设备-颜色模式-密度（保留的限定词放在最后）

**示例：**
| Android 目录 | 类型 | 限定词 | HarmonyOS 目录 |
|---|---|---|---|
| `drawable-hdpi` | drawable | hdpi→ldpi | `ldpi/media/` |
| `mipmap-anydpi-v26` | mipmap | anydpi→base, v26→去除 | `base/media/` |
| `drawable-zh-rCN-night-hdpi` | drawable | zh-rCN→zh_CN, night→dark, hdpi→ldpi | `zh_CN-dark-ldpi/media/` |
| `values-ko-rKR` | values | ko-rKR→ko_KR | `ko_KR/element/` |
| `drawable-night-v21` | drawable | night→dark, v21→去除 | `dark/media/` |

### 不支持的 Android 限定词

这些 Android 限定词没有 HarmonyOS 等价物。遇到时，从限定词列表中**去除**它们（不要拒绝目录）。如去除后没有剩余限定词，使用 `base/`。如其他有效限定词仍存在，使用那些。

需去除的不支持限定词：
- API 级别 `v<N>`（如 `v26`、`v21`、`v31`）
- 布局方向（`ldrtl`、`ldltr`）
- `round`、`notround`（屏幕形状）
- `highdr`、`lowdr`（HDR）
- `long`、`notlong`（屏幕宽高比）

**没有 HarmonyOS 等价物的限定词**（完全跳过，不要转换）：
- `sw<N>dp`（最小宽度，如 `sw600dp`）
- `w<N>dp`（可用宽度，如 `w480dp`、`w600dp`）
- `h<N>dp`（可用高度）

### 处理带不可映射限定词的 values（如 `values-sw600dp`、`values-w480dp`、`values-w600dp`）

这些目录包含按屏幕尺寸约束限定的值资源，HarmonyOS 不支持。**跳过这些目录中的所有资源**，在转换报告中标记为"不可映射"，原因为"不支持的限定词：`sw600dp` / `w480dp` 等 — 无 HarmonyOS 等价物"。不要将它们转换为 `base/element/` 或原样保留限定词。

---

## 多模块项目

Android 项目可能包含多个 Gradle 模块（`app/`、`library/`、`module-xxx/`）。鸿蒙仓颉项目支持多模块体系（HAP/HAR），可对应 Android 的多模块架构。

### 模块映射

| Android 模块 | 鸿蒙模块类型 | 鸿蒙目录 | 说明 |
|---|---|---|---|
| `app/` | Entry HAP | `entry/src/main/resources/` | 主 App 模块，唯一入口 |
| `library/` 或 `module-xxx/` | HAR | `<module>/src/main/resources/` | 静态共享库 |
| `dynamic-feature/` | Feature HAP | `feature_<name>/src/main/resources/` | 动态特性模块 |

> **注意：** 仓颉鸿蒙项目不支持 HSP（动态共享包），只支持 HAR（静态共享库）。共享资源放 HAR 中，编译时拷贝到各引用方。

### 处理流程

**情况 1 — 有 APK 反编译资源：** 所有模块资源已合并到 `res/` 中，全部写入 `entry/src/main/resources/`。不需要分模块处理。

**情况 2 — 用源码 `res/`：**
1. 解析 `settings.gradle` / `settings.gradle.kts` 获取所有模块路径
2. 逐个模块扫描 `<module>/src/main/res/` 目录
3. `app/` 模块资源 → `entry/src/main/resources/`
4. `library/` 等非 App 模块资源 → 创建对应鸿蒙模块，写入 `<module>/src/main/resources/`
5. 如果鸿蒙工程中不存在对应模块，创建新模块并在 `build-profile.json5` 中注册
6. flavor source set（如 `app/src/debug/res/`）的资源合并到 `entry/`

### 命名冲突处理

鸿蒙多模块资源天然隔离，各模块有独立 `resources/` 目录，同名资源不会冲突。但如果资源通过 HAR 跨模块共享引用，需注意：
- Entry HAP 资源优先级最高
- 跨模块引用用 `$r('app.media.xxx')` 方式，`app` 前缀指向当前模块
- 共享资源建议放在 HAR 中，各模块通过依赖引用（编译时拷贝）

### 多模块工程目录示例

```
ohos_project/
├── AppScope/                               ← 应用级配置
├── entry/src/main/resources/               ← 主 App（Entry HAP）
├── library_common/src/main/resources/      ← 公共库（HAR）
├── feature_home/src/main/resources/        ← 首页特性（Feature HAP）
├── build-profile.json5                     ← 注册所有模块
└── oh-package.json5
```

---

## 特殊情况和边界情况

### 空数组/对象

HarmonyOS 资源 JSON 文件中的数组或对象节点不能为空。例如，`string.json` 中的 `string` 数组如果为空 `[]`，会导致编译错误：

```
Error: The array or object node 'string' cannot be empty.
```

**规则：**
- 如果转换后的限定词目录（如 `ru/element/string.json`）中某个资源类型没有条目，**不要创建空 JSON 文件**。要么填充实际内容，要么不创建该文件。
- 如果源 Android 资源文件存在但为空，在转换报告中记录并跳过创建对应的 HarmonyOS 文件。
- 在验证阶段，检查所有生成的 JSON 文件，确保没有空数组或空对象。

### BOM 和编码

某些 Android XML 文件可能有 BOM（字节顺序标记）或非 UTF-8 编码声明。优雅处理这些 — 以声明的编码读取，输出 UTF-8 JSON。
