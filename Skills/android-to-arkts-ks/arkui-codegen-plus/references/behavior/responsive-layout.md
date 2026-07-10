# 响应式布局

> **领域**:行为效果 | **何时加载**:写 GridRow/GridCol 响应式布局,或遇到断点不触发、sm/md/lg 不自适应时

## 场景

需要在不同屏幕尺寸(手机/折叠屏/平板)下自适应布局,如手机单列、平板双列、大屏三列。常见于列表/详情分栏、卡片网格自适应列数等。

---

## 机制(来源:官方 API + layout.md GridRow 属性表)

### 1. GridRow 断点机制

GridRow 通过 `breakpoints` 配置断点,根据屏幕宽度划分尺寸档位:

```typescript
GridRow({
  breakpoints: { value: ['320vp', '600vp', '840vp'] }
})
```

| 屏幕宽度 | 断点 | 常见设备 |
|---|---|---|
| < 320vp | xs | 小手机 |
| 320-600vp | sm | 普通手机 |
| 600-840vp | md | 折叠屏/大手机 |
| > 840vp | lg | 平板 |

### 2. 默认断点

不设 breakpoints 时默认:`{ value: ['320vp', '600vp', '840vp'] }`

### 3. GridCol span/offset/order

| 属性 | 说明 | 支持响应式 |
|---|---|---|
| `span` | 占列数(默认1) | ✅ 可按断点设不同值 |
| `offset` | 偏移列数(默认0) | ✅ |
| `order` | 排列顺序(默认0) | ✅ |

响应式写法:
```typescript
GridCol({
  span: { sm: 12, md: 6, lg: 4 }   // 手机占12列(全宽),平板占6列(半宽),大屏占4列(1/3)
})
```

### 4. GridRow 默认列数

`columns` 默认 12,子组件通过 span 分配宽度。

### 5. onBreakpointChange 回调

```typescript
.onBreakpointChange((breakpoint: string) => {
  // breakpoint: 'xs' | 'sm' | 'md' | 'lg'
})
```

---

## 推断现象(从机制逻辑推导)

### 现象一:断点不触发(未设 breakpoints 或宽度未达阈值)

```typescript
GridRow() {
  GridCol({ span: { sm: 12, md: 6 } }) { Text('内容') }
}
// 未设 breakpoints(用默认)
```

**推导链:**
1. 默认断点: 320vp/600vp/840vp
2. 如果设备宽度 350vp → 命中 sm → span: 12(全宽)
3. 如果设备宽度 700vp → 命中 md → span: 6(半宽)
4. 如果宽度恰好 599vp → 仍是 sm(未到 600vp 阈值)
5. **真机现象:在阈值附近布局可能不切换(宽度差 1vp 就不触发)**

### 现象二:GridCol 不设响应式 span,所有屏幕都一样

```typescript
GridRow() {
  GridCol({ span: 6 }) { Text('内容') }   // 固定 span: 6
}
```

**推导链:**
1. span 固定 6 → 所有屏幕都占 6 列(半宽)
2. 手机上半宽可能太窄,大屏上半宽可能浪费空间
3. **真机现象:手机上内容太窄,大屏上内容太小(不自适应)**

### 现象三:GridCol span 超过 columns

```typescript
GridRow({ columns: 4 }) {
  GridCol({ span: 6 }) { Text('内容') }   // span: 6 > columns: 4
}
```

**推导链:**
1. GridRow columns: 4 → 总共 4 列
2. GridCol span: 6 → 要占 6 列 → 超出总列数
3. **真机现象:布局异常,内容可能溢出或被截断**

---

## 正确写法

### 场景一:手机单列、平板双列、大屏三列

```typescript
GridRow() {
  GridCol({ span: { sm: 12, md: 6, lg: 4 } }) {
    // 卡片内容
    Column() { Text('卡片') }
  }
}
```

**效果:**
- 手机(sm):占 12 列 = 全宽,单列
- 平板(md):占 6 列 = 半宽,双列
- 大屏(lg):占 4 列 = 1/3,三列

### 场景二:自定义断点

```typescript
GridRow({
  breakpoints: { value: ['400vp', '600vp', '800vp'] }
}) {
  GridCol({ span: { xs: 12, sm: 12, md: 6, lg: 4 } }) {
    Text('内容')
  }
}
```

### 场景三:监听断点变化

```typescript
@Local currentBreakpoint: string = ''

build() {
  GridRow() {
    GridCol({ span: { sm: 12, md: 6 } }) {
      Text(`当前断点: ${this.currentBreakpoint}`)
    }
  }
  .onBreakpointChange((bp: string) => {
    this.currentBreakpoint = bp
  })
}
```

### 场景四:不同断点下不同排列顺序

```typescript
GridRow() {
  GridCol({ span: { sm: 12, md: 6 }, order: { sm: 2, md: 1 } }) {
    Text('主内容')   // 手机上在下面,平板上在上面
  }
  GridCol({ span: { sm: 12, md: 6 }, order: { sm: 1, md: 2 } }) {
    Text('侧边栏')   // 手机上在上面,平板上在下面
  }
}
```

---

## 决策树

```
需要响应式布局吗?
│
├─ 是 → 用 GridRow + GridCol
│   ├─ 需要自定义断点 → 设 breakpoints
│   ├─ GridCol 设响应式 span → { sm: 12, md: 6, lg: 4 }
│   ├─ 需要监听断点 → onBreakpointChange
│   └─ 需要重排顺序 → GridCol order 响应式
│
├─ 不需要 → 用 Row/Column/Flex 固定布局
│
└─ 只需列数自适应 → List + lanes 或 Grid + columnsTemplate
```

---

## 速查清单

| 检查项 | 默认值 | 常见建议 | 不改的后果 |
|---|---|---|---|
| `breakpoints` | ['320vp','600vp','840vp'] | 按需自定义 | 默认断点可能不符合设备 |
| GridCol `span` | 1(固定) | 设响应式 `{sm, md, lg}` | 所有屏幕布局相同 |
| `span > columns` | — | 确保 span ≤ columns | 布局异常 |
| `onBreakpointChange` | 无 | 需要监听时设 | 无法响应断点变化 |
