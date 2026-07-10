# 渲染错乱与状态丢失

> **领域**:行为效果 | **何时加载**:遇到列表数据错位、if/else 切换后组件状态丢失、ForEach/Repeat 渲染异常时

## 场景

列表数据更新后渲染错位、条件渲染切换组件后输入状态丢失、ForEach/LazyForEach 的 key 写错导致数据与 UI 不匹配。常见于列表增删改、Tab 切换、表单条件展示等。

---

## 机制(来源:官方 API + common-mistakes/06-foreach.md + rendering-practice.md)

### 1. ForEach/Repeat 的 key 机制

ForEach(第三个参数)和 Repeat(`.key()`)都要求提供**唯一 key 生成器**。系统通过 key 判断哪些项是新增、删除、复用的:

- key 相同 → 复用已有组件实例(保留状态)
- key 不同 → 销毁旧组件,创建新组件(状态丢失)
- 不提供 key → 系统用 index 作为默认 key → 数据变化时 key 不变但数据已变 → **渲染错乱**

### 2. index 做 key 的问题

```
// 数据: [A, B, C]
// key: index → 0, 1, 2

// 删除 A 后数据: [B, C]
// key: index → 0, 1
// 系统: key 0 和 1 还在 → 复用组件 → 但数据变了 → B 显示在原来 A 的组件里
// → 如果组件有内部状态(如输入框内容),状态会错乱
```

### 3. if/else 条件渲染的状态

`if/else` 分支内的组件,在条件变化时会**销毁旧分支组件并创建新分支组件**。组件的内部状态(如 TextInput 的输入内容、滚动位置)会丢失。

### 4. LazyForEach 的数据更新规则

LazyForEach(仅 V1)的 dataSource 不能直接重新赋值(如 `this.dataSource = newData`),必须通过 `DataChangeListener` 的 `onDataChange`/`onDataReload` 通知更新。直接赋值会导致列表不刷新或异常。

### 5. LazyForEach 仅在特定容器生效

LazyForEach 只能在 `List`/`Grid`/`WaterFlow`/`Swiper` 中使用,放在 `Scroll`/`Column`/`Row` 中无效(不会懒加载,全部渲染)。

---

## 推断现象(从机制逻辑推导)

### 现象一:列表删除项后数据错位

```
ForEach(this.list, (item) => {
  ListItem() { Text(item.name) }
}, (item, index) => index.toString())   // ❌ 用 index 做 key
```

**推导链:**
1. 数据 `[A, B, C]`,key 分别为 `0, 1, 2`
2. 删除 A → 数据变 `[B, C]`,key 变为 `0, 1`
3. 系统: key `0` 和 `1` 已存在 → 复用组件
4. key `0` 的组件原来显示 A,现在数据是 B → 显示 B(看起来对了)
5. 但如果 ListItem 内有 TextInput 且用户输入了内容,key `0` 的组件被复用 → **输入内容保留在错误的位置**
6. **真机现象:删除项后,输入框内容与数据不匹配,状态错乱**

### 现象二:if/else 切换后输入内容丢失

```
if (this.isEditing) {
  TextInput({ text: this.value })
} else {
  Text(this.value)
}
```

**推导链:**
1. isEditing = true → TextInput 创建,用户输入 "hello"
2. isEditing = false → if 分支销毁,TextInput 被销毁 → "hello" 丢失
3. isEditing = true → TextInput 重新创建,text 从 this.value 读取(可能还是旧值)
4. **真机现象:切换编辑/查看模式后,输入内容丢失**

### 现象三:LazyForEach 放在 Scroll 里全部渲染

```
Scroll() {
  LazyForEach(this.dataSource, (item) => {
    Text(item.name)
  }, ...)
}
```

**推导链:**
1. LazyForEach 仅在 List/Grid/WaterFlow/Swiper 中生效
2. 放在 Scroll 中 → 不触发懒加载机制 → 全部一次性渲染
3. **真机现象:大数据量时卡顿/白屏,LazyForEach 起不到懒加载作用**

### 现象四:LazyForEach dataSource 重新赋值不刷新

```
this.dataSource = new MyDataSource(newData)   // ❌ 直接赋值
```

**推导链:**
1. LazyForEach 持有旧 dataSource 的引用
2. 直接赋值新 dataSource → LazyForEach 不知道数据变了 → 不触发刷新
3. **真机现象:列表不更新,仍显示旧数据**

---

## 正确写法

### 场景一:用唯一 id 做 key

```typescript
// V2
Repeat(this.list)
  .each((ri: RepeatItem<Item>) => {
    ListItem() { Text(ri.item.name) }
  })
  .key((item: Item) => item.id.toString())   // ✅ 唯一 id

// V1
ForEach(this.list, (item: Item) => {
  ListItem() { Text(item.name) }
}, (item: Item) => item.id.toString())        // ✅ 唯一 id
```

**效果:** 删除 A 后,key `A` 消失 → 销毁 A 的组件;key `B`、`C` 仍在 → 复用,状态保留在正确的组件里。

### 场景二:if/else 切换保留状态

```typescript
// 方案 A:用 visibility 代替 if/else(组件不销毁)
TextInput({ text: this.value })
  .visibility(this.isEditing ? Visibility.Visible : Visibility.Hidden)
Text(this.value)
  .visibility(this.isEditing ? Visibility.None : Visibility.Visible)

// 方案 B:在切换前保存状态
// onBlur 回调中保存输入值到状态变量
```

### 场景三:LazyForEach 正确使用

```typescript
// ✅ 只在 List/Grid/WaterFlow/Swiper 中使用
List() {
  LazyForEach(this.dataSource, (item: Item) => {
    ListItem() { Text(item.name) }
  }, (item: Item) => item.id.toString())
}

// ✅ 数据更新通过 DataChangeListener
this.dataSource.refreshData(newData)
// dataSource 内部:
// this.listeners.forEach(l => l.onDataReload())
```

### 场景四:V2 用 Repeat.virtualScroll 替代 LazyForEach

```typescript
List() {
  Repeat(this.dataList)
    .each((ri: RepeatItem<Item>) => {
      ListItem() { Text(ri.item.name) }
    })
    .key((item: Item) => item.id.toString())
    .virtualScroll()    // 懒加载,无需实现 IDataSource
}
```

---

## 决策树

```
列表渲染出问题?
│
├─ 数据错位/状态混乱
│   ├─ 检查 key 是否用 index → 改用唯一 id
│   └─ 检查 key 是否缺失 → 补 .key() / 第三个参数
│
├─ if/else 切换后状态丢失
│   ├─ 输入框内容丢失 → 改用 visibility 控制显隐,不销毁组件
│   └─ 滚动位置丢失 → 在切换前保存,切换后恢复
│
├─ LazyForEach 不刷新
│   ├─ dataSource 直接赋值了 → 改用 DataChangeListener 通知
│   └─ 放在 Scroll/Column 里 → 移到 List/Grid/WaterFlow/Swiper 中
│
├─ LazyForEach 全部渲染(无懒加载)
│   └─ 不在 List/Grid/WaterFlow/Swiper 中 → 移到正确容器
│
└─ V2 项目 → 用 Repeat.virtualScroll() 替代 LazyForEach,无需 IDataSource
```

---

## 速查清单

| 检查项 | 默认值 | 正确做法 | 不改的后果 |
|---|---|---|---|
| ForEach/Repeat key | index(默认) | 用唯一 id 如 `item.id` | 数据错位、状态混乱 |
| if/else 分支切换 | 销毁旧组件 | 需保留状态用 visibility 代替 | 输入内容、滚动位置丢失 |
| LazyForEach 容器 | — | 只在 List/Grid/WaterFlow/Swiper | 放 Scroll 里全部渲染,无懒加载 |
| LazyForEach 数据更新 | — | 用 DataChangeListener | 直接赋值不刷新 |
| Repeat.virtualScroll | 不开启 | V2 大列表加 `.virtualScroll()` | 全量渲染卡顿 |

> ForEach/Repeat 语法详见 `rendering-practice.md` E2-E3。
