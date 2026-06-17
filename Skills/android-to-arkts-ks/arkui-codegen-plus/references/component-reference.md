# 常用组件概览

> **领域**：组件基础 | **何时加载**：需要查询组件能力或选择合适组件时

## 组件选择决策

根据 UI 需求选择合适的组件：

| 需求场景 | 推荐组件 | 原因 |
|---------|---------|------|
| 显示文本 | Text | 原子组件，轻量 |
| 富文本（多段样式/内嵌图标） | Text + Span/ImageSpan | Span 实现片段级样式控制 |
| 显示图片 | Image | 支持网络/本地/资源/内存多种来源 |
| 系统图标 | SymbolGlyph | 系统级符号，自适应主题 |
| 单行输入 | TextInput | 支持密码/邮箱/数字等输入类型 |
| 多行输入 | TextArea | 自由高度，适合长文本 |
| 基础按钮 | Button(文字) | 原子组件，单子节点 |
| 自定义内容按钮 | Button{ Row{...} } | 包裹 Row/Column 实现复杂按钮 |
| 开关 | Toggle | 布尔值切换 |
| 复选框 | Checkbox | 多选场景 |
| 单选框 | Radio | 单选场景，配合 group |
| 滑块 | Slider | 连续值选择 |
| 评分 | Rating | 整数/半星评分 |
| 下拉选择 | Select | 选项列表 |
| 进度条 | Progress | Linear(条形)/Ring(环形) |

---

## 文本与排版

| 组件 | 说明 | 关键属性/用法 |
|------|------|-------------|
| **Text** | 文本显示 | `.fontSize/.fontColor/.fontWeight/.lineHeight/.maxLines/.textOverflow/.textAlign/.decoration`；内嵌 `Span`/`ImageSpan` 实现富文本 |
| **Span** | Text内富文本片段 | `.fontSize/.fontColor/.fontWeight` |
| **ImageSpan** | Text内嵌图片 | `.width/.height/.verticalAlign` |

## 图片与媒体

| 组件 | 说明 | 关键属性/用法 |
|------|------|-------------|
| **Image** | 图片显示 | 网络URL或 `$r('app.media.xxx')`；`.objectFit(ImageFit.Cover/Contain/Fill/ScaleDown)`；`.alt(占位图)`；`.onComplete/.onError` |
| **SymbolGlyph** | 系统图标 | `$r('sys.symbol.checkmark')`；`.fontSize/.fontColor/.renderingStrategy` |

## 输入与表单

| 组件 | 说明 | 关键属性/用法 |
|------|------|-------------|
| **TextInput** | 单行输入 | `{ placeholder, text: !!this.value }` 双向绑定；`.type(InputType.Normal/Password/Email/Number)`；`.maxLength/.onChange` |
| **TextArea** | 多行输入 | `{ placeholder }`；`.height/.maxLength/.onChange` |
| **Button** | 按钮（原子组件，单子节点） | `Button('文字')` 或 `Button({ type }) { Row(){...} }` 自定义内容；`.type(ButtonType.Capsule/Circle/Normal)` |
| **Toggle** | 开关 | `{ type: ToggleType.Switch, isOn }`；`.onChange` |
| **Checkbox** | 复选框 | `{ name, group }`；`.select/.onChange` |
| **Radio** | 单选 | `{ value, group }`；`.checked/.onChange` |
| **Slider** | 滑块 | `{ value, min, max }`；`.onChange` |
| **Rating** | 评分 | `{ rating, indicator }`；`.stars/.onChange` |
| **Select** | 下拉选择 | `[{ value, icon? }]`；`.selected/.onSelect` |
| **DatePicker** | 日期选择 | `{ start, end, selected }`；`.onDateChange` |
| **TimePicker** | 时间选择 | `{ selected }`；`.useMilitaryTime/.onChange` |

## 容器（详见 `references/styles-layout.md`）

| 组件 | 说明 |
|------|------|
| **Row** | 水平排列 |
| **Column** | 垂直排列 |
| **Stack** | 层叠 |
| **Flex** | 弹性布局（wrap/grow/shrink） |
| **List** | 列表容器（配合Repeat/ForEach） |
| **Grid** | 网格容器 |
| **Tabs** | 标签页 |
| **Swiper** | 轮播 |

## 进度与指示

| 组件 | 说明 | 关键属性/用法 |
|------|------|-------------|
| **Progress** | 进度条 | `{ value, total, type: ProgressType.Linear/Ring }` |
| **LoadingProgress** | 加载指示 | `.width/.height` |
| **Divider** | 分割线 | `.strokeWidth/.color` |
| **Blank** | 空白填充（配合Row两端对齐） | — |

## 构造器签名陷阱（高频编译错误）

以下组件的构造参数容易写错，违反 ArkTS 类型约束会直接编译失败：

| 组件 | ❌ 常见错误 | ✅ 正确用法 |
|------|-----------|-----------|
| **Marquee** | `Marquee('滚动文字')` — 传字符串 | `Marquee({ start: true, step: 6, loop: -1, fromStart: true, src: '滚动文字' })` |
| **Badge** | `Badge({ count: 1, position: BadgePosition.RightTop })` — 缺 style | `Badge({ count: 1, style: { badgeSize: 16, badgeColor: '#FF0000' } })` |
| **Badge** | `Badge({ count: 1, style: BadgeStyle.BadgeNumber })` — BadgeStyle 是类型不是值 | `Badge({ count: 1, style: { badgeSize: 16, badgeColor: '#FF0000' } })` |

> **Badge 构造器规则**：BadgeStyle 是 interface（类型），不能作为值使用。style 参数必须用对象字面量 `{ badgeSize, badgeColor }`。

## 属性不存在速查（高频编译错误）

以下属性在特定组件上**不存在**，写上会编译报错：

| 组件 | ❌ 不存在的属性 | ✅ 正确替代 |
|------|---------------|-----------|
| **Select** | `.fontSize()` `.fontColor()` | `.font({ size: 14, weight: FontWeight.Normal })` + `.fontColor('#333')` |
| **Row** | `.space(N)` 作为属性方法 | 构造参数 `Row({ space: N })` |
| **Column** | `.space(N)` 作为属性方法 | 构造参数 `Column({ space: N })` |
| **Flex** | `.space(N)` 作为属性方法 | 构造参数 `Flex({ space: { main: N } })` 或 `Flex({ space: N })`（仅当 LengthMetrics 兼容时） |
| **Swiper** | `.itemWidth(N)` | 不存在该属性，移除 |

> **通用规则**：Row/Column/Flex 的 `space` 只能通过构造参数传入，不能作为链式属性方法调用。

## 常见枚举值易错表

| 组件 | ❌ 错误写法 | ✅ 正确写法 | 说明 |
|------|-----------|-----------|------|
| **BadgePosition** | `.LeftTop` `.TopRight` `.Right` `.Left` | `.RightTop` `.RightBottom` `.LeftTop` `.LeftBottom` | 只有四个角位置，无居中 |
| **BadgeStyle** | `BadgeStyle.BadgeDot` `BadgeStyle.BadgeNumber` | `{ badgeSize: 6, badgeColor: '...' }` | BadgeStyle 是 interface 不是枚举 |

> **BadgePosition 正确枚举值**：RightTop、RightBottom、LeftTop（注意不是 TopRight）、LeftBottom。

## 子节点约束（见 `references/component-decorator.md` C1-C3）

- 原子组件无子节点：Text/Image/Blank/TextInput/TextArea/Divider/Progress/Toggle/Rating/Slider
- 单子组件：Button/Badge/MenuItem（多内容需包裹Row/Column）
- 特定子组件：Tabs→TabContent, List→ListItem/ListItemGroup, Grid→GridItem
