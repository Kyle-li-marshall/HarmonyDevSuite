# 导航返回

> **领域**:行为效果 | **何时加载**:写 Navigation/NavPathStack 页面跳转和返回,或遇到返回栈混乱、返回键不触发 pop 时

## 场景

多页面导航后返回跳错页面、返回键无响应、popToName 找不到页面、页面参数返回传递。常见于详情页→列表页返回、多级导航返回等。

---

## 机制(来源:navigation-routing.md + 官方 API)

### 1. NavPathStack 栈结构

Navigation 用 NavPathStack 管理页面栈,类似路由栈:
- `pushPathByName` → 压入新页面
- `pop` → 弹出栈顶(返回上一页)
- `popToName` → 弹出到指定名称页面
- `popToIndex` → 弹出到指定索引
- `clear` → 清空栈回首页

### 2. 返回参数

```typescript
this.pageStack.pop({ result: '返回数据' })
```

上一页通过 pushPathByName 的回调接收:
```typescript
this.pageStack.pushPathByName('PageTwo', param, (popInfo) => {
  console.info(`返回: ${popInfo.result}`)
})
```

### 3. 系统返回键

系统返回键(物理/手势)默认触发 `pop()`。如果需要拦截返回键,用 NavDestination 的 `onBackPressed`:

```typescript
NavDestination() { ... }
  .onBackPressed(() => {
    // 返回 true 拦截(不 pop),返回 false 放行
    return true
  })
```

### 4. 路由表注册

页面必须在 `router_map.json` 或 NavPathStack 的 builder 中注册,否则 `pushPathByName` 找不到页面。

---

## 推断现象(从机制逻辑推导)

### 现象一:返回跳错页面

```typescript
// 栈: [Home, PageA, PageB, PageC]
this.pageStack.popToName('PageA')   // 期望返回到 PageA
```

**推导链:**
1. 栈: [Home, PageA, PageB, PageC]
2. popToName('PageA') → 弹出 PageC、PageB → 栈: [Home, PageA]
3. 正常情况返回到 PageA ✅
4. 但如果 PageA 未注册名称或名称拼写不一致 → 找不到 → 不弹出
5. **真机现象:返回无响应(名称不匹配)**

### 现象二:返回键不触发 pop

```typescript
NavDestination() {
  // 内容
}
// 未处理 onBackPressed
```

**推导链:**
1. 系统返回键默认触发 pop → 应该正常返回
2. 如果不返回,可能原因:
   - NavDestination 未正确注册
   - 有其他组件拦截了返回键
   - Navigation 外层有其他容器干扰
3. **真机现象:按返回键无响应**

### 现象三:返回数据未传递

```typescript
// PageB 返回
this.pageStack.pop()   // ❌ 未传 result

// PageA 接收
this.pageStack.pushPathByName('PageB', param, (popInfo) => {
  console.info(popInfo.result)   // undefined
})
```

**推导链:**
1. pop() 未传 result → popInfo.result 为 undefined
2. **真机现象:上一页拿不到返回数据**

### 现象四:pushPathByName 找不到页面

```typescript
this.pageStack.pushPathByName('DetailPage', param)
// 'DetailPage' 未在路由表注册
```

**推导链:**
1. 路由表/builder 中未注册 'DetailPage' → NavPathStack 找不到对应 NavDestination
2. **真机现象:跳转无响应或报错(错误码 100005)**

---

## 正确写法

### 场景一:标准跳转+返回带数据

```typescript
// 跳转(带回调接收返回数据)
this.pageStack.pushPathByName('DetailPage', new DetailParam({ id: 1 }), (popInfo) => {
  this.refreshData = popInfo.result as string
})

// 详情页返回(带数据)
this.pageStack.pop({ result: 'updated' })
```

### 场景二:拦截返回键(确认退出)

```typescript
NavDestination() {
  Column() { /* 内容 */ }
}
.onBackPressed(() => {
  if (this.hasUnsavedChanges) {
    this.showConfirmDialog()   // 弹确认框
    return true                // ✅ 拦截,不自动 pop
  }
  return false                 // 放行,正常 pop
})
```

### 场景三:多级返回到指定页面

```typescript
// 栈: [Home, List, Detail, Edit]
// 从 Edit 直接返回到 List
this.pageStack.popToName('List')
```

### 场景四:路由表注册

```json
// router_map.json
{
  "routerMap": [
    {
      "pageSourceFile": "src/main/ets/pages/DetailPage.ets",
      "builder": "DetailPageBuilder"
    }
  ]
}
```

```typescript
// DetailPage.ets
@Builder
export function DetailPageBuilder(name: string, param: Object) {
  DetailPage({ name: name, param: param as DetailParam })
}

@Component
export struct DetailPage {
  // ...
  build() { NavDestination() { /* 内容 */ } }
}
```

### 场景五:替换栈顶(不增加层级)

```typescript
// 从登录页跳到首页,不保留登录页在栈中
this.pageStack.replacePathByName('HomePage', null)
```

---

## 决策树

```
需要返回吗?
│
├─ 返回上一页 → pop()
│   └─ 需传数据 → pop({ result: 'data' })
│
├─ 返回到指定页面 → popToName('PageName')
│   └─ 确保页面名称与 pushPathByName 一致
│
├─ 返回到指定位置 → popToIndex(n)
│
├─ 清空回首页 → clear()
│
├─ 拦截返回键 → NavDestination.onBackPressed(() => true)
│   └─ 有未保存数据时弹确认框
│
├─ 替换栈顶(不增加层级) → replacePathByName()
│
└─ 跳转找不到页面 → 检查路由表注册(router_map.json + builder)
```

---

## 速查清单

| 检查项 | 常见错误 | 正确做法 |
|---|---|---|
| `pop()` 传数据 | 不传 result | `pop({ result: 'data' })` |
| `popToName` | 名称拼写不一致 | 与 pushPathByName 名称严格一致 |
| 返回键拦截 | 未处理 onBackPressed | `.onBackPressed(() => true)` 拦截 |
| 路由注册 | 未注册 router_map.json | 注册 + 定义 builder 函数 |
| 替换不增加层级 | 用 push | 用 `replacePathByName` |
| 回调接收返回值 | 不传回调参数 | pushPathByName 第三参数传回调 |
