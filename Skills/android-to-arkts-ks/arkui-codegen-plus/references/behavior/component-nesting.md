# 组件嵌套约束

> **领域**:行为效果 | **何时加载**:遇到编译报错"子组件类型不匹配"或容器内组件不显示时

## 场景

List、Tabs、Grid、Swiper 等容器组件有严格的子组件类型约束,放入不合规的子组件会编译报错或运行异常。常见于列表项直接放 Text、Tabs 内直接放 Column 等。

---

## 机制(来源:官方 API + common-mistakes/09-nesting-naming.md + SKILL.md C1-C3)

### 1. 容器子组件类型约束

| 容器 | 只接受的子组件 | 不接受的 |
|---|---|---|
| `List` | `ListItem` / `ListItemGroup` | Text/Image/Button/Column 等直接放入 |
| `Grid` | `GridItem` | 其他直接放入 |
| `Tabs` | `TabContent` | 其他直接放入 |
| `Swiper` | 任意组件(无限制) | — |
| `ListItemGroup` | `ListItem` | 其他直接放入 |

### 2. 单子组件限制

| 组件 | 子组件数量限制 |
|---|---|
| `Button` | 只允许 1 个子组件 |
| `Badge` | 只允许 1 个子组件 |
| `MenuItem` | 只允许 1 个子组件 |

多内容需用 Row/Column 包裹。

### 3. 原子组件无子节点

`Text`、`Image`、`Blank`、`TextInput`、`TextArea`、`Divider`、`Progress`、`Toggle`、`Rating`、`Slider` 不接受子组件。以下写法会报错:

```typescript
Text('hello') {
  Image($r('app.media.icon'))   // ❌ Text 无子节点
}
```

### 4. 命名冲突

自定义组件/变量不能与系统组件名冲突:
- ❌ `struct Button` / `struct Text` / `struct Image`
- ❌ 变量名 `rerender` / `aboutToAppear` / `build`(框架保留字)

---

## 推断现象(从机制逻辑推导)

### 现象一:List 内直接放 Text

```typescript
List() {
  Text('项目1')    // ❌ 不是 ListItem
  Text('项目2')
}
```

**推导链:**
1. List 只接受 ListItem/ListItemGroup → Text 不是合法子组件
2. **真机现象:编译报错,或列表不显示内容**

### 现象二:Tabs 内直接放 Column

```typescript
Tabs() {
  Column() { Text('Tab1内容') }   // ❌ 不是 TabContent
}
```

**推导链:**
1. Tabs 只接受 TabContent → Column 不合法
2. **真机现象:编译报错,Tab 页不显示**

### 现象三:Button 内放多个子组件

```typescript
Button() {
  Text('确定')
  Image($r('app.media.icon'))   // ❌ 超出 1 个子组件限制
}
```

**推导链:**
1. Button 只允许 1 个子组件
2. 放了 2 个 → 编译报错
3. **真机现象:编译失败**

---

## 正确写法

### 场景一:List 包裹 ListItem

```typescript
List() {
  ListItem() {                          // ✅
    Text('项目1')
  }
  ListItem() {
    Text('项目2')
  }
}
```

### 场景二:Tabs 包裹 TabContent

```typescript
Tabs() {
  TabContent() {                        // ✅
    Column() { Text('Tab1内容') }
  }.tabBar('Tab1')

  TabContent() {
    Column() { Text('Tab2内容') }
  }.tabBar('Tab2')
}
```

### 场景三:Button 多内容用 Row 包裹

```typescript
Button() {
  Row() {                               // ✅ 用 Row 包裹多个子组件
    Image($r('app.media.icon')).width(16)
    Text('确定')
  }
}
```

### 场景四:ListItemGroup 包裹 ListItem

```typescript
List() {
  ListItemGroup({ header: this.headerBuilder }) {
    ListItem() { Text('项1') }          // ✅
    ListItem() { Text('项2') }
  }
}
```

---

## 决策树

```
容器内放子组件前检查:
│
├─ List → 子组件必须是 ListItem 或 ListItemGroup
│   └─ 内容用 ListItem() { ... } 包裹
│
├─ Grid → 子组件必须是 GridItem
│   └─ 内容用 GridItem() { ... } 包裹
│
├─ Tabs → 子组件必须是 TabContent
│   └─ 内容用 TabContent() { ... }.tabBar(...) 包裹
│
├─ Button/Badge/MenuItem → 只允许 1 个子组件
│   └─ 多内容用 Row/Column 包裹后作为单个子组件
│
├─ Text/Image/TextInput 等原子组件 → 不接受子组件
│   └─ 内容通过构造参数传入,如 Text('hello')
│
└─ Swiper → 无限制,直接放子组件
```

---

## 速查清单

| 容器 | 必须包裹 | 正确写法 |
|---|---|---|
| List | `ListItem() { ... }` | 不能直接放 Text/Image |
| ListItemGroup | `ListItem() { ... }` | 不能直接放其他组件 |
| Grid | `GridItem() { ... }` | 不能直接放 Text/Image |
| Tabs | `TabContent() { ... }.tabBar(...)` | 不能直接放 Column/Row |
| Button | 单子组件 | 多内容用 Row/Column 包裹 |
| 原子组件 | 无子节点 | 内容通过构造参数传入 |
