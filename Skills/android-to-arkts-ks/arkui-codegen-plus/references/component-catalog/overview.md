# 组件概览

> **领域**：组件基础 | **何时加载**：需要选择组件、查子节点约束、构造器陷阱、属性不存在速查、枚举易错时

---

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

## 子节点约束

### 原子组件无子节点(C1)

`Text`、`Image`、`Blank`、`TextInput`、`TextArea`、`Divider`、`Progress`、`Toggle`、`Rating`、`Slider` 等原子组件不接受子组件。

```ts
// ❌
Text('hello') {
  Image($r('app.media.icon'))
}

// ✅
Column() {
  Text('hello')
  Image($r('app.media.icon'))
}
```

### 单子组件限制(C2)

`Button`、`Badge`、`MenuItem` 等只允许一个子组件。

```ts
// ❌
Button() {
  Text('OK')
  Image($r('app.media.icon'))
}

// ✅
Button() {
  Row() {
    Image($r('app.media.icon'))
    Text('OK')
  }
}
```

### 特定子组件类型(C3)

```ts
// Tabs 只接受 TabContent 子组件
Tabs() {
  TabContent() { ... }.tabBar('Tab1')
  TabContent() { ... }.tabBar('Tab2')
}

// List 只接受 ListItem / ListItemGroup
List() {
  ListItem() { ... }
  ListItemGroup() { ... }
}

// Grid 只接受 GridItem
Grid() {
  GridItem() { ... }
}

// Swiper 直接接受子组件
Swiper() {
  Text('Page1')
  Text('Page2')
}
```

---

## 构造器签名陷阱（高频编译错误）

以下组件的构造参数容易写错，违反 ArkTS 类型约束会直接编译失败：

| 组件 | ❌ 常见错误 | ✅ 正确用法 |
|------|-----------|-----------|
| **Marquee** | `Marquee('滚动文字')` — 传字符串 | `Marquee({ start: true, step: 6, loop: -1, fromStart: true, src: '滚动文字' })` |
| **Badge** | `Badge({ count: 1, position: BadgePosition.RightTop })` — 缺 style | `Badge({ count: 1, style: { badgeSize: 16, badgeColor: '#FF0000' } })` |
| **Badge** | `Badge({ count: 1, style: BadgeStyle.BadgeNumber })` — BadgeStyle 是类型不是值 | `Badge({ count: 1, style: { badgeSize: 16, badgeColor: '#FF0000' } })` |

> **Badge 构造器规则**：BadgeStyle 是 interface（类型），不能作为值使用。style 参数必须用对象字面量 `{ badgeSize, badgeColor }`。

---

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

---

## 常见枚举值易错表

| 组件 | ❌ 错误写法 | ✅ 正确写法 | 说明 |
|------|-----------|-----------|------|
| **BadgePosition** | `.LeftTop` `.TopRight` `.Right` `.Left` | `.RightTop` `.RightBottom` `.LeftTop` `.LeftBottom` | 只有四个角位置，无居中 |
| **BadgeStyle** | `BadgeStyle.BadgeDot` `BadgeStyle.BadgeNumber` | `{ badgeSize: 6, badgeColor: '...' }` | BadgeStyle 是 interface 不是枚举 |

> **BadgePosition 正确枚举值**：RightTop、RightBottom、LeftTop（注意不是 TopRight）、LeftBottom。

---

## 使用规则

1. **写属性前先查**:不确定属性名或枚举值时,先 Read 对应卡片,不要凭记忆猜
2. **枚举值必查**:ArkUI 枚举不能写字符串(如 ❌ `'auto'`,必须 ✅ `BarState.Auto`),查 `enums.md` 确认
3. **关注"行为要点"**:每个高频组件卡片里有"行为要点"段,描述关键属性的真机效果,违反会导致嵌套滚动卡死、焦点乱跳等问题
4. **关注"易错值"**:卡片里标 ❌ 的是 Agent 常犯错误,标 ✅ 的是正确写法
5. **子节点约束**:写容器组件前查 C1-C3,放错子组件类型会编译报错
6. **构造器陷阱**:Badge/Marquee 等构造参数易错,查"构造器签名陷阱"段
