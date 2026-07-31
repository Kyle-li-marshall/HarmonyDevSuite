# Android 资源映射规则

本文档定义如何构建 Android 资源清单以及写入 `resource_mapping_path` 的 Android ↔ HarmonyOS 映射 markdown 文档。

## 1. 目的

标准转换报告解释流水线做了什么。映射 markdown 服务于不同目的：它是一份面向人类的、便于审计的文档，供需要审查 Android 资源、理解其作用、识别可能的来源归属、以及检查每个 Android 资源如何映射到 HarmonyOS 输出的人员使用。

每次运行都必须生成映射 markdown。

---

## 2. 两个必需的数据集

在整个流水线中构建并保留两个并行数据集。

### 2.1 Android 资源清单记录

每个 Android 资源项对应一条清单记录。

必需字段：
- `source_resource_path`
- `source_resource_name`
- `function`
- `screens`
- `source_category`
- `type_category`
- `status`
- `notes`

### 2.2 Android ↔ HarmonyOS 映射记录

每次转换结果对应一条映射记录。

必需字段：
- `source_resource_path`
- `source_screens`
- `source_source_category`
- `source_type_category`
- `harmony_target`
- `mapping_kind`
- `notes`

一个 Android 资源可能产生多条映射记录。

---

## 3. 路径规则

### 3.1 基于文件的 Android 资源

直接使用 Android 文件路径。

示例：
- `app/src/main/res/drawable/home_login_btn.png`
- `app/src/main/res/mipmap-xxxhdpi/logo.png`
- `app/src/main/res/xml/file_paths.xml`
- `feature_home/src/main/res/drawable/bg_header.xml`

### 3.2 `values/*.xml` 资源

`values` 资源必须以条目粒度记录，而非仅以文件粒度。

格式：
- `file_path#tag/name`

示例：
- `app/src/main/res/values/strings.xml#string/app_name`
- `app/src/main/res/values/colors.xml#color/primary`
- `app/src/main/res/values/dimens.xml#dimen/page_margin`
- `app/src/main/res/values/arrays.xml#string-array/province_names`
- `app/src/main/res/values/plurals.xml#plurals/items_count`

### 3.3 Android 系统资源

Android 框架资源没有项目本地文件路径。将引用本身记录为路径。

示例：
- `@android:color/white`
- `@android:dimen/app_icon_size`
- `@android:drawable/ic_menu_close`

### 3.4 运行时远程资源

远程资源不是 Android `res/` 文件。尽可能使用代码位置加远程标识符来记录。

示例：
- `app/src/main/java/com/example/home/HomeBanner.kt:88 -> https://...`
- `app/src/main/java/com/example/api/BannerDto.kt:35 -> remote_image_url`

如果只知道代码位置，记录该位置并在 `notes` 中说明局限性。

---

## 4. 资源名称规则

### 4.1 文件资源

使用不带限定词和扩展名的 Android 资源名称。

示例：
- `drawable/home_login_btn.png` → `home_login_btn`
- `mipmap-anydpi-v26/ic_launcher.xml` → `ic_launcher`

### 4.2 `values` 资源

使用 XML 条目的 `name` 属性。

示例：
- `<string name="app_name">` → `app_name`
- `<color name="primary">` → `primary`

### 4.3 系统资源

使用斜杠后的框架资源名称。

示例：
- `@android:color/white` → `white`
- `@android:dimen/app_icon_size` → `app_icon_size`

---

## 5. 功能字段规则

`function` 字段应简短、具体、对审查者有用。

推荐的推断优先级：

1. **明确的语义名称**
   - 如果资源名称清楚地表明其作用，直接使用。
   - 示例：
     - `logo` → `应用 Logo`
     - `ic_back` → `返回图标`
     - `home_header_bg` → `首页头部背景`

2. **使用位置证据**
   - 如果资源被已知页面或组件引用，使用该上下文。
   - 示例：
     - `登录页关闭图标`
     - `首页 Tab 选中背景`

3. **资源类型证据**
   - 对于 XML drawable，根据根元素或作用推断。
   - 示例：
     - `<shape>` → `形状背景`
     - `<selector>` → `状态选择器 drawable`
     - `<layer-list>` → `分层背景`

4. **目录作用证据**
   - `mipmap` 通常表示启动器或应用图标资源。
   - `font` 通常表示应用字体资源。
   - `xml` 通常表示配置资源。

5. **保守回退**
   - 如果确切作用不确定，不要编造细节。
   - 示例：
     - `图片资源（根据文件名推断）`
     - `UI 样式使用的颜色资源`
     - `配置 XML 资源`

如果功能是推断而非确定的，在 `notes` 中说明证据。

---

## 6. 页面归属规则

`screens` 字段标识哪些 Android 页面使用了该资源。

这是一个尽力而为的静态分析字段。使用证据；不要编造确定性。

### 6.1 页面候选集

从以下来源构建候选页面集：
- Activity
- Fragment
- Compose 页面/路由文件
- 导航图目标
- 启动器入口 Activity

### 6.2 直接引用规则

如果页面文件直接引用：
- `R.drawable.xxx`
- `R.mipmap.xxx`
- `R.string.xxx`
- `R.color.xxx`
- `R.font.xxx`
- `R.xml.xxx`

则将该资源归属到该页面。

### 6.3 布局间接引用规则

如果：
- 某页面使用了布局文件，且
- 该布局文件引用了资源，

则将这些资源归属到该页面。

### 6.4 共享组件规则

如果共享组件引用了资源，且该组件被多个页面使用：
- 记录所有已知页面，或
- 当列表过于宽泛而失去参考价值时使用 `Common`。

### 6.5 全局应用规则

在适当情况下使用以下固定标签之一：
- `Launcher` — 启动器图标、圆形图标、自适应图标
- `Global` — 应用级主题或标识资源
- `Common` — 多个页面共享
- `Unknown` — 证据不足

### 6.6 输出格式

`screens` 字段可以包含：
- 单个页面，如 `HomeScreen`
- 逗号分隔列表，如 `HomeScreen, LoginScreen`
- 以下标签之一：`Launcher`、`Global`、`Common`、`Unknown`

---

## 7. 来源类别规则

允许的来源类别：
- `应用自身资源`
- `项目内模块资源`
- `第三方库资源`
- `Android 系统资源`
- `运行时远程资源`

### 7.1 应用自身资源

当资源确认来自应用模块本身时使用。

典型证据：
- 路径在 `app/src/.../res` 下
- 路径在主应用模块下
- 源 `res/` 回退时直接在应用模块中找到

### 7.2 项目内模块资源

当资源来自同一 Android 项目的其他本地模块时使用。

典型证据：
- 路径在其他本地模块下，如 `common/src/.../res`、`feature_xxx/src/.../res`
- 本地 Gradle 项目依赖表明该模块属于同一仓库

### 7.3 第三方库资源

当资源可能来自外部依赖时使用。

典型证据：
- 资源仅存在于反编译 APK 中，不在项目源码模块中
- 资源前缀匹配常见库命名约定，如 `abc_*`、`mtrl_*`、`design_*`、`material_*`
- 构建依赖表明匹配的库

如果类别是推断的，在 `notes` 中说明。

### 7.4 Android 系统资源

当引用以 `@android:` 开头时使用。

### 7.5 运行时远程资源

当资源不打包在 `res/` 中而是在运行时获取或构造时使用。

典型证据：
- 基于 URL 的图片加载
- 服务端驱动的图标/图片字段
- WebView / HTML / 远程内容资源

---

## 8. 类型类别规则

主要必需类别：
- `drawable`
- `mipmap`
- `layout`
- `values`
- `xml`
- `font`

对于不源自具体 Android 资源目录的必需行——如运行时远程资源、已解析的 Android 系统引用、仅为满足 HarmonyOS 引用而创建的占位输出——将它们归入最接近的、便于审查的类别，而不是发明新的顶级类型类别。实际上：
- 值类引用（`string`、`color`、`dimen`、`integer`、`bool`、`array`、`plurals`）应使用 `values`
- 运行时远程资源应使用 `xml`，除非有更强证据表明它们表现为媒体资源
- 占位媒体输出应使用 `drawable`

### 8.1 归一化规则

对于限定词目录，如 `drawable-hdpi`、`mipmap-anydpi-v26`、`values-zh-rCN`，去除限定词并记录基础类型。

示例：
- `drawable-hdpi` → `drawable`
- `mipmap-anydpi-v26` → `mipmap`
- `values-night` → `values`

### 8.2 `values` 规则

尽管 `values/*.xml` 条目有不同的子类型（`string`、`color`、`dimen` 等），但必需的 `type_category` 始终为 `values`。

### 8.3 其他 Android 类型

如果原始 Android 类型不属于六个必需类别之一（`raw`、`menu`、`anim`、`animator`、`color` 等），不要错误标记。使用：
- 仅当确实正确时才使用最接近的必需类别，否则
- 保留该行并在 `notes` 中说明原始 Android 类型

`notes` 中的推荐回退：
- `原始 Android 类型：raw`
- `原始 Android 类型：menu`

---

## 9. 映射类型规则

建议的 `mapping_kind` 值：
- `direct copy`（直接复制）
- `rename`（重命名）
- `svg conversion`（SVG 转换）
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
- `res/drawable/home_login_btn.png` → `entry/src/main/resources/base/media/home_login_btn.png`

生成一条映射行。

### 10.2 一对多

示例：自适应图标 XML 可能产生：
- 分层图片 JSON
- 生成的纯色 PNG 背景

生成共享同一 Android 资源路径的多条映射行。

### 10.3 多对一

示例：多个 Android `values` 文件合并到一个 Harmony JSON 文件。

仍然每个 Android 源条目生成一条映射行。

示例：
- `res/values/strings.xml#string/app_name` → `resources/base/element/string.json#app_name`
- `res/values/app_strings.xml#string/login_title` → `resources/base/element/string.json#login_title`

### 10.4 无 HarmonyOS 目标

当没有有效的 HarmonyOS 目标时，使用：
- `harmony_target = N/A`

并在 `notes` 中说明原因。

示例：
- 布局 XML 没有直接的 ArkUI Cangjie 等价物
- 远程资源仅运行时存在
- 未解析的第三方资源没有提取目标

---

## 11. 必需的 Markdown 输出结构

写入 `resource_mapping_path` 的 markdown 必须包含以下部分。

### 11.1 标题

```md
# Android 资源 ↔ HarmonyOS 资源映射
```

### 11.2 元数据

包含以下要点：
- Android 项目路径
- HarmonyOS 项目输出路径
- 资源源
- 资源源路径
- 构建结果
- 生成时间戳

### 11.3 Android 资源清单

使用 markdown 表格，至少包含以下列：
- `Android 资源路径`
- `资源名称`
- `功能`
- `页面`
- `来源类别`
- `类型类别`
- `状态`
- `备注`

### 11.4 Android → HarmonyOS 映射详情

使用 markdown 表格，至少包含以下列：
- `Android 资源路径`
- `Android 页面`
- `Android 来源类别`
- `Android 类型类别`
- `HarmonyOS 目标`
- `映射类型`
- `备注`

每条映射行必须包含 Android 侧的页面/来源/类型字段。

### 11.5 未映射/不可映射/系统/远程摘要

包含一个紧凑的摘要表格或分组列表，涵盖：
- 没有直接 HarmonyOS 等价物的资源
- Android 框架资源
- 从依赖或 APK 推断的仅库资源
- 运行时远程资源

### 11.6 快速发现

提供简短要点，突出与审查相关的发现，例如：
- 来自 `mipmap` 的启动器图标
- 可能的第三方库资源，如 `abc_*` / `mtrl_*`
- 仅在反编译 APK 中发现的资源
- 图标或 Logo 不匹配的可能原因

---

## 12. 必需的回退标签

不要将必需字段留空。

必要时使用以下回退值：
- `screens` → `Unknown`
- `source_category` → 最佳证据类别；如仍不明确，使用 `第三方库资源（推断）` 或在 `notes` 中说明不确定性
- `type_category` → 如有效则使用基础 Android 类型，否则仅当正确时使用最接近的有效类别并在 `notes` 中说明原始类型
- `harmony_target` → `N/A`
- `function` → 保守的描述性回退

---

## 13. 硬性要求

- 永远不要静默省略流水线观察到的 Android 资源。
- `values` 资源必须以条目粒度记录。
- 映射行必须保留 Android 侧的页面/来源/类型元数据。
- 不可映射、仅库、系统和远程资源仍必须出现在映射 markdown 中。
- 如果判断是推断而非证明的，在 `notes` 中说明。
