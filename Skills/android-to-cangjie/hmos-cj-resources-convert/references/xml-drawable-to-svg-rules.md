# Android XML Drawable 转 SVG 转换规则

本文档提供了将 Android XML drawable 资源转换为 SVG 格式以用于 HarmonyOS 的完整规则。HarmonyOS 原生支持 `media/` 目录中的 SVG，使 SVG 成为 XML drawable 的理想目标格式——否则这些 drawable 在迁移中会丢失。

## 目录
1. [通用原则](#通用原则)
2. [VectorDrawable 转换](#vectordrawable-转换)
3. [ShapeDrawable 转换](#shapedrawable-转换)
4. [LayerList 转换](#layerlist-转换)
5. [Selector / StateList 转换](#selector--statelist-转换)
6. [渐变转换](#渐变转换)
7. [通用属性映射](#通用属性映射)
8. [不可转换类型](#不可转换类型)

---

## 通用原则

- 输出文件使用原始 Android 文件名加 `.svg` 扩展名（如 `ic_arrow.xml` → `ic_arrow.svg`）
- 所有 SVG 输出应使用 SVG 1.1 命名空间：`xmlns="http://www.w3.org/2000/svg"`
- Android 使用 `dp` 作为尺寸单位；在 SVG 中转换为无单位数字（1dp = 1 SVG 用户单位）
- Android 颜色使用 `#AARRGGBB` 或 `#RRGGBB`；SVG 使用 `#RRGGBB` 并通过单独的 `opacity` 或 `fill-opacity` 属性表示透明度
- 当 drawable XML 引用另一个资源（`@drawable/other`、`@color/primary`）时，尽可能解析引用。如无法解析，使用合理的默认值并在报告中记录。

### 颜色转换（Android → SVG）

| Android 格式 | SVG 填充/描边 | SVG 透明度 |
|---|---|---|
| `#RRGGBB` | `#RRGGBB` | （无，完全不透明） |
| `#AARRGGBB` | `#RRGGBB` | `opacity="AA/255"` 转为小数（如 `#80FF0000` → `fill="#FF0000" fill-opacity="0.502"`） |
| `#RGB` | 展开为 `#RRGGBB` | （无） |
| `#ARGB` | 展开为 `#RRGGBB` | 提取透明度转为小数 |

### 尺寸转换

- `24dp` → `24`（去除 `dp` 后缀，作为无单位 SVG 用户单位）
- `@dimen/ref` → 如可用则从 dimens.xml 解析，否则使用默认值并记录

---

## VectorDrawable 转换

Android VectorDrawable（`<vector>`）在结构上与 SVG 非常相似。这是最直接的转换。

### Android VectorDrawable 示例

```xml
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="24dp"
    android:height="24dp"
    android:viewportWidth="24"
    android:viewportHeight="24"
    android:tint="#FF000000"
    android:alpha="0.8">
    <group
        android:name="arrow_group"
        android:rotation="90"
        android:pivotX="12"
        android:pivotY="12"
        android:scaleX="1.5"
        android:scaleY="1.5"
        android:translateX="2"
        android:translateY="0">
        <path
            android:name="arrow"
            android:pathData="M12,2L4.5,20.29l0.71,0.71L12,18l6.79,3 0.71,-0.71z"
            android:fillColor="#FF4081"
            android:fillAlpha="0.8"
            android:strokeColor="#000000"
            android:strokeWidth="1"
            android:strokeAlpha="1"
            android:strokeLineCap="round"
            android:strokeLineJoin="round"
            android:fillType="evenOdd"
            android:trimPathStart="0"
            android:trimPathEnd="1" />
        <clip-path
            android:name="clip"
            android:pathData="M0,0h24v24H0z" />
    </group>
</vector>
```

### 转换后的 SVG 输出

```svg
<svg xmlns="http://www.w3.org/2000/svg"
     width="24" height="24"
     viewBox="0 0 24 24"
     opacity="0.8">
  <g transform="translate(2,0) scale(1.5,1.5) rotate(90,12,12)">
    <defs>
      <clipPath id="clip">
        <path d="M0,0h24v24H0z"/>
      </clipPath>
    </defs>
    <path d="M12,2L4.5,20.29l0.71,0.71L12,18l6.79,3 0.71,-0.71z"
          fill="#FF4081" fill-opacity="0.8"
          stroke="#000000" stroke-width="1"
          stroke-linecap="round" stroke-linejoin="round"
          fill-rule="evenodd"
          clip-path="url(#clip)"/>
  </g>
</svg>
```

### 元素映射：`<vector>` → `<svg>`

| Android 属性 | SVG 等价物 |
|---|---|
| `android:width` | `width`（去除 `dp`） |
| `android:height` | `height`（去除 `dp`） |
| `android:viewportWidth` | `viewBox="0 0 W H"` 的一部分 |
| `android:viewportHeight` | `viewBox="0 0 W H"` 的一部分 |
| `android:alpha` | 根 `<svg>` 上的 `opacity` |
| `android:tint` | 应用为滤镜或忽略（SVG 没有直接着色；在报告中记录） |

### 元素映射：`<path>` → `<path>`

| Android 属性 | SVG 属性 |
|---|---|
| `android:pathData` | `d`（路径数据语法完全相同） |
| `android:fillColor` | `fill`（转换颜色格式） |
| `android:fillAlpha` | `fill-opacity` |
| `android:strokeColor` | `stroke`（转换颜色格式） |
| `android:strokeWidth` | `stroke-width` |
| `android:strokeAlpha` | `stroke-opacity` |
| `android:strokeLineCap` | `stroke-linecap`（`butt`、`round`、`square`） |
| `android:strokeLineJoin` | `stroke-linejoin`（`miter`、`round`、`bevel`） |
| `android:strokeMiterLimit` | `stroke-miterlimit` |
| `android:fillType` | `fill-rule`（`nonZero` → `nonzero`、`evenOdd` → `evenodd`） |
| `android:trimPathStart` | 无直接 SVG 等价物；如 != 0，用 `stroke-dasharray` + `stroke-dashoffset` 近似，或记录 |
| `android:trimPathEnd` | 同上 |
| `android:trimPathOffset` | 同上 |

### 元素映射：`<group>` → `<g>`

从 group 的变换属性构建 SVG `transform` 属性。按以下顺序应用：
1. `translate(translateX, translateY)`
2. `scale(scaleX, scaleY)`
3. `rotate(rotation, pivotX, pivotY)`

组合：`transform="translate(tX,tY) scale(sX,sY) rotate(r,pX,pY)"`

仅包含与默认值不同的变换组件（translate 0,0；scale 1,1；rotation 0）。

### 元素映射：`<clip-path>` → `<clipPath>` + `<path>`

```xml
<!-- Android -->
<clip-path android:pathData="M0,0h24v24H0z"/>

<!-- SVG -->
<defs>
  <clipPath id="generated_clip_id">
    <path d="M0,0h24v24H0z"/>
  </clipPath>
</defs>
<!-- 通过 clip-path="url(#generated_clip_id)" 应用到兄弟 path -->
```

为裁剪路径生成唯一 ID（如 `clip_1`、`clip_2`，或从 `android:name` 派生）。

---

## ShapeDrawable 转换

Android `<shape>` drawable 定义具有填充、描边、渐变、圆角和尺寸的几何形状。

### 形状类型

#### 矩形（默认）

```xml
<!-- Android -->
<shape xmlns:android="http://schemas.android.com/apk/res/android"
    android:shape="rectangle">
    <solid android:color="#FF4081"/>
    <stroke android:width="2dp" android:color="#000000"
            android:dashWidth="4dp" android:dashGap="2dp"/>
    <corners android:radius="8dp"/>
    <size android:width="100dp" android:height="50dp"/>
    <padding android:left="10dp" android:top="5dp"
             android:right="10dp" android:bottom="5dp"/>
</shape>
```

```svg
<!-- SVG -->
<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50" viewBox="0 0 100 50">
  <rect x="0" y="0" width="100" height="50" rx="8" ry="8"
        fill="#FF4081"
        stroke="#000000" stroke-width="2"
        stroke-dasharray="4,2"/>
</svg>
```

**圆角半径变体：**
- `android:radius` → `rx` 和 `ry`（相同值）
- `android:topLeftRadius`、`android:topRightRadius`、`android:bottomRightRadius`、`android:bottomLeftRadius` → 当各角不同时，使用带圆角弧的 `<path>` 而非 `<rect>`

**各角不同半径的 SVG path 公式：**
```
M {tlr},0
H {w-trr}
Q {w},0 {w},{trr}
V {h-brr}
Q {w},{h} {w-brr},{h}
H {blr}
Q 0,{h} 0,{h-blr}
V {tlr}
Q 0,0 {tlr},0
Z
```
其中 `tlr`=topLeftRadius、`trr`=topRightRadius、`brr`=bottomRightRadius、`blr`=bottomLeftRadius、`w`=width、`h`=height。

#### 椭圆

```xml
<!-- Android -->
<shape android:shape="oval">
    <solid android:color="#2196F3"/>
    <size android:width="60dp" android:height="60dp"/>
</shape>
```

```svg
<!-- SVG -->
<svg xmlns="http://www.w3.org/2000/svg" width="60" height="60" viewBox="0 0 60 60">
  <ellipse cx="30" cy="30" rx="30" ry="30" fill="#2196F3"/>
</svg>
```

- 如 width == height，使用 `<circle>` 代替：`<circle cx="30" cy="30" r="30"/>`

#### 线条

```xml
<!-- Android -->
<shape android:shape="line">
    <stroke android:width="2dp" android:color="#000000"/>
    <size android:height="2dp" android:width="100dp"/>
</shape>
```

```svg
<!-- SVG -->
<svg xmlns="http://www.w3.org/2000/svg" width="100" height="2" viewBox="0 0 100 2">
  <line x1="0" y1="1" x2="100" y2="1" stroke="#000000" stroke-width="2"/>
</svg>
```

#### 环

```xml
<!-- Android -->
<shape android:shape="ring"
    android:innerRadius="20dp"
    android:thickness="5dp">
    <solid android:color="#4CAF50"/>
    <size android:width="50dp" android:height="50dp"/>
</shape>
```

```svg
<!-- SVG -->
<svg xmlns="http://www.w3.org/2000/svg" width="50" height="50" viewBox="0 0 50 50">
  <circle cx="25" cy="25" r="22.5"
          fill="none" stroke="#4CAF50" stroke-width="5"/>
</svg>
```

- 环中心半径 = `innerRadius + thickness/2`
- SVG stroke-width = `thickness`
- 如使用 `android:innerRadiusRatio` 而非 `android:innerRadius`：`innerRadius = width / (2 * innerRadiusRatio)`
- 如使用 `android:thicknessRatio`：`thickness = width / (2 * thicknessRatio)`

### 形状尺寸处理

如未指定 `<size>`，使用合理默认值（如 `24x24`）并在报告中注明原始无显式尺寸。SVG `viewBox` 应与尺寸匹配。

---

## 渐变转换

Android 形状和矢量 drawable 可使用渐变作为填充或描边颜色。

### 线性渐变

```xml
<!-- Android（在 shape 中） -->
<gradient
    android:type="linear"
    android:startColor="#FF0000"
    android:centerColor="#00FF00"
    android:endColor="#0000FF"
    android:angle="45"/>
```

```svg
<!-- SVG -->
<defs>
  <linearGradient id="grad_1" x1="0%" y1="100%" x2="100%" y2="0%">
    <stop offset="0%" stop-color="#FF0000"/>
    <stop offset="50%" stop-color="#00FF00"/>
    <stop offset="100%" stop-color="#0000FF"/>
  </linearGradient>
</defs>
<rect ... fill="url(#grad_1)"/>
```

**角度到坐标的映射：**

| Android `angle` | SVG `x1,y1 → x2,y2` |
|---|---|
| 0（左→右） | `0%,0% → 100%,0%` |
| 45（左下→右上） | `0%,100% → 100%,0%` |
| 90（下→上） | `0%,100% → 0%,0%` |
| 135（右下→左上） | `100%,100% → 0%,0%` |
| 180（右→左） | `100%,0% → 0%,0%` |
| 225（右上→左下） | `100%,0% → 0%,100%` |
| 270（上→下） | `0%,0% → 0%,100%` |
| 315（左上→右下） | `0%,0% → 100%,100%` |

Android `angle` 必须是 45 的倍数。对于其他值，计算：
- `x1 = 50 + 50*cos(angle+180)`、`y1 = 50 - 50*sin(angle+180)`
- `x2 = 50 + 50*cos(angle)`、`y2 = 50 - 50*sin(angle)`

### 径向渐变

```xml
<!-- Android -->
<gradient
    android:type="radial"
    android:centerX="0.5"
    android:centerY="0.5"
    android:gradientRadius="50%p"
    android:startColor="#FFFFFF"
    android:endColor="#000000"/>
```

```svg
<!-- SVG -->
<defs>
  <radialGradient id="grad_2" cx="50%" cy="50%" r="50%">
    <stop offset="0%" stop-color="#FFFFFF"/>
    <stop offset="100%" stop-color="#000000"/>
  </radialGradient>
</defs>
```

- `centerX`/`centerY` 是分数（0.0–1.0）→ 转为百分比
- 带 `%p` 后缀的 `gradientRadius` → 父尺寸的百分比

### 扫描渐变

```xml
<!-- Android -->
<gradient
    android:type="sweep"
    android:centerX="0.5"
    android:centerY="0.5"
    android:startColor="#FF0000"
    android:endColor="#0000FF"/>
```

SVG 1.1 中没有原生的扫描/圆锥渐变。选项：
1. 如目标渲染器支持现代标准，使用 CSS `conic-gradient`（但不符合 SVG 1.1）
2. 用一系列径向排列的 `<path>` 片段近似
3. 记录为部分转换，注明扫描渐变已被近似

推荐：转换为 `<linearGradient>` 作为近似，并在报告中注明原始为扫描渐变。

### VectorDrawable 路径中的渐变

Android API 24+ 支持在矢量 drawable 中使用 `<aapt:attr>` 内联渐变：

```xml
<path android:pathData="...">
    <aapt:attr name="android:fillColor">
        <gradient android:type="linear" .../>
    </aapt:attr>
</path>
```

将渐变转换为 `<defs>` 中的 SVG `<linearGradient>`，并通过 `fill="url(#grad_id)"` 引用。

---

## LayerList 转换

`<layer-list>` 将多个 drawable 项堆叠。每个 `<item>` 可以包含 `<shape>`、`<bitmap>` 或引用另一个 drawable。

```xml
<!-- Android -->
<layer-list xmlns:android="http://schemas.android.com/apk/res/android">
    <item>
        <shape android:shape="rectangle">
            <solid android:color="#CCCCCC"/>
            <corners android:radius="4dp"/>
        </shape>
    </item>
    <item android:left="2dp" android:top="2dp"
          android:right="2dp" android:bottom="2dp">
        <shape android:shape="rectangle">
            <solid android:color="#FFFFFF"/>
            <corners android:radius="2dp"/>
        </shape>
    </item>
</layer-list>
```

```svg
<!-- SVG -->
<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" viewBox="0 0 100 100">
  <!-- 第 0 层：背景 -->
  <rect x="0" y="0" width="100" height="100" rx="4" ry="4" fill="#CCCCCC"/>
  <!-- 第 1 层：带内边距的前景 -->
  <rect x="2" y="2" width="96" height="96" rx="2" ry="2" fill="#FFFFFF"/>
</svg>
```

### 规则

- 项按文档顺序渲染（第一项 = 底层）
- `<item>` 上的 `android:left/top/right/bottom` → 内嵌元素位置并相应减小尺寸
- `<item>` 上的 `android:width/height` → 显式尺寸覆盖
- `<item>` 上的 `android:gravity` → 在层边界内定位
- 如 `<item>` 通过 `android:drawable="@drawable/other"` 引用另一个 drawable，尝试解析并内联；如无法解析，在报告中记录
- 对于没有显式 `<size>` 的 layer-list，使用默认画布 `100x100` 并在报告中注明

---

## Selector / StateList 转换

`<selector>` 为不同 UI 状态（按下、聚焦、禁用等）定义不同 drawable。SVG 是静态的，因此我们提取最有用的表示。

```xml
<!-- Android -->
<selector xmlns:android="http://schemas.android.com/apk/res/android">
    <item android:state_pressed="true">
        <shape android:shape="rectangle">
            <solid android:color="#E0E0E0"/>
            <corners android:radius="4dp"/>
        </shape>
    </item>
    <item android:state_focused="true">
        <shape android:shape="rectangle">
            <solid android:color="#F0F0F0"/>
            <corners android:radius="4dp"/>
        </shape>
    </item>
    <item>
        <shape android:shape="rectangle">
            <solid android:color="#FFFFFF"/>
            <corners android:radius="4dp"/>
        </shape>
    </item>
</selector>
```

### 转换策略

1. 找到**默认项** — 没有 `android:state_*` 属性的 `<item>`（或最后一项，在 Android 中作为默认值）
2. 使用适当的规则将该单项转换为 SVG（shape → SVG、vector → SVG 等）
3. 在转换报告中列出所有被丢弃的状态变体：
   - `state_pressed`、`state_focused`、`state_selected`、`state_checked`、`state_enabled`、`state_activated`、`state_hovered`
4. 注意 HarmonyOS 状态处理应在 ArkUI Cangjie 组件代码中完成，而非在资源文件中

---

## 通用属性映射

### Android `android:` 命名空间到 SVG

| Android 属性 | SVG 等价物 | 说明 |
|---|---|---|
| `android:fillColor` | `fill` | 转换颜色格式 |
| `android:strokeColor` | `stroke` | 转换颜色格式 |
| `android:strokeWidth` | `stroke-width` | 去除 `dp` |
| `android:alpha` | `opacity` | 0.0-1.0 范围 |
| `android:fillAlpha` | `fill-opacity` | 0.0-1.0 范围 |
| `android:strokeAlpha` | `stroke-opacity` | 0.0-1.0 范围 |
| `android:rotation` | `transform="rotate(deg)"` | 在 `<group>` 中 |
| `android:scaleX/Y` | `transform="scale(x,y)"` | 在 `<group>` 中 |
| `android:translateX/Y` | `transform="translate(x,y)"` | 在 `<group>` 中 |

### 默认值

如 Android drawable 未指定某些属性，使用以下默认值：
- `fillColor`：`<vector>` 中 path 的 `#000000`（黑色），无 `<solid>` 的 shape 为透明
- `strokeWidth`：`0`（无描边）
- `alpha`：`1.0`
- `fillType`：`nonZero`

---

## 不可转换类型

以下 XML drawable 类型无法有意义地转换为 SVG，应在转换报告中记录为不可映射：

| 类型 | 根元素 | 原因 |
|---|---|---|
| Ripple | `<ripple>` | 运行时触摸反馈动画 |
| 动画矢量 | `<animated-vector>` | 需要动画时序/插值 |
| 动画选择器 | `<animated-selector>` | 带动画的状态转换 |
| 过渡 drawable | `<transition>` | 两个 drawable 之间的交叉淡入淡出 |
| 内嵌 drawable | `<inset>` | 简单包装器；如内部 drawable 可转换，则转换内部 |
| 缩放 drawable | `<scale>` | 运行时缩放行为 |
| 旋转 drawable | `<rotate>` | 运行时旋转；如角度固定，可作为静态旋转转换 |
| 级别列表 | `<level-list>` | 运行时基于级别的选择 |

对于 `<inset>` 和有固定值的 `<rotate>`，尝试通过静态应用内嵌/旋转并转换内部 drawable 来进行转换。无论结果如何都在报告中记录。
