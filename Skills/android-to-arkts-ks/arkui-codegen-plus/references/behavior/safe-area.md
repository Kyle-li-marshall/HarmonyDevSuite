# 安全区避让

> **领域**:行为效果 | **何时加载**:遇到内容被状态栏/导航栏遮挡,或需要沉浸式状态栏时

## 场景

页面内容延伸到状态栏区域(沉浸式)、底部导航栏遮挡内容、刘海屏/挖孔屏遮挡顶部内容。常见于全屏图片、视频播放器、沉浸式详情页等。

---

## 机制(来源:官方 API + enums.md)

### 1. SafeAreaType 枚举

| 值 | 避让区域 |
|---|---|
| `SYSTEM` | 系统状态栏、导航栏 |
| `CUTOUT` | 刘海/挖孔区域 |
| `KEYBOARD` | 软键盘区域 |

### 2. 默认避让行为

系统默认对 `SafeAreaType.SYSTEM` 做避让——页面内容不会延伸到状态栏和导航栏区域。内容区从状态栏下方开始,到导航栏上方结束。

### 3. expandSafeArea 扩展到安全区

`.expandSafeArea(types, edges)` 让内容区**扩展到**指定安全区域,实现沉浸式效果:

```typescript
.expandSafeArea([SafeAreaType.SYSTEM], [SafeAreaEdge.TOP, SafeAreaEdge.BOTTOM])
```

- `types`:要扩展到哪些安全区(SYSTEM/CUTOUT/KEYBOARD)
- `edges`:扩展到哪些边缘(TOP/BOTTOM/START/END/ALL)

### 4. SafeAreaEdge 边缘

| 值 | 方向 |
|---|---|
| `TOP` | 顶部(状态栏) |
| `BOTTOM` | 底部(导航栏) |
| `START` / `END` | 左右 |
| `ALL` | 全部 |

---

## 推断现象(从机制逻辑推导)

### 现象一:内容被状态栏遮挡

```typescript
// 未做任何处理,但设了背景色
Column() {
  Text('标题')
}
.backgroundColor('#FF2D73FF')
```

**推导链:**
1. 默认避让 SYSTEM → 内容从状态栏下方开始
2. 但背景色只填充内容区 → 状态栏区域无背景色
3. **真机现象:状态栏区域显示白色/系统色,与页面背景色不连续(不沉浸)**

### 现象二:expandSafeArea 后内容被状态栏遮挡

```typescript
Column() {
  Text('标题')    // 文字在顶部,被状态栏遮挡
}
.expandSafeArea([SafeAreaType.SYSTEM], [SafeAreaEdge.TOP])
```

**推导链:**
1. expandSafeArea → 内容区扩展到状态栏区域
2. 但 Text 在 Column 顶部 → 文字落在状态栏区域
3. 状态栏文字(时间/电量)与页面文字重叠
4. **真机现象:标题文字被状态栏遮挡,看不清**

### 现象三:底部导航被系统导航栏遮挡

```typescript
Column() {
  List() { ... }.layoutWeight(1)
  Row() { Button('底部操作') }   // 固定底部
}
.expandSafeArea([SafeAreaType.SYSTEM], [SafeAreaEdge.BOTTOM])
```

**推导链:**
1. expandSafeArea(BOTTOM) → 内容扩展到底部导航栏区域
2. 底部 Button 落在系统导航栏区域 → 被遮挡
3. **真机现象:底部按钮被系统手势条/导航栏遮挡,点不到**

---

## 正确写法

### 场景一:沉浸式状态栏(背景延伸,内容不延伸)

```typescript
Column() {
  // 顶部留出状态栏高度的 padding
  Text('标题')
    .height(44)
    .padding({ top: 44 })   // 状态栏高度约 44vp,或用窗口避让区域 API 获取
  // 内容区...
}
.backgroundColor('#FF2D73FF')
.expandSafeArea([SafeAreaType.SYSTEM], [SafeAreaEdge.TOP])   // 背景延伸到状态栏
```

**效果:** 背景色填满状态栏区域(沉浸式),但标题文字在状态栏下方,不被遮挡。

### 场景二:全屏图片(背景延伸到顶部和底部)

```typescript
Image($r('app.media.bg'))
  .width('100%')
  .height('100%')
  .objectFit(ImageFit.Cover)
  .expandSafeArea([SafeAreaType.SYSTEM, SafeAreaType.CUTOUT], [SafeAreaEdge.ALL])
```

**效果:** 图片填满整个屏幕(含状态栏、刘海区域)。

### 场景三:底部安全区留白(不扩展)

```typescript
// 不设 expandSafeArea(BOTTOM),系统默认避让
Column() {
  List() { ... }.layoutWeight(1)
  Row() { Button('底部操作') }
    .height(56)
}
// 默认底部内容在导航栏上方,不被遮挡
```

### 场景四:动态获取安全区高度

```typescript
// 通过 windowStage 获取避让区域
const windowInstance = await windowStage.getMainWindow()
const safeArea = windowInstance.getWindowAvoidArea()
const topHeight = safeArea.topRect.height   // 状态栏高度(px)
```

---

## 决策树

```
需要沉浸式(内容/背景延伸到状态栏)吗?
│
├─ 是 → expandSafeArea([SYSTEM], [TOP])
│   ├─ 背景延伸,内容也延伸 → 内容被遮挡 → 需加 padding 留出状态栏高度
│   └─ 只背景延伸,内容不延伸 → 内容正常显示在状态栏下方
│
├─ 需要全屏(图片/视频延伸到所有区域)?
│   └─ expandSafeArea([SYSTEM, CUTOUT], [ALL])
│
├─ 底部被系统导航栏遮挡?
│   ├─ 不设 expandSafeArea(BOTTOM) → 默认避让,内容在导航栏上方
│   └─ 设了 expandSafeArea(BOTTOM) → 需加底部 padding
│
└─ 刘海/挖孔屏遮挡?
    └─ expandSafeArea([CUTOUT], [TOP])
```

---

## 速查清单

| 检查项 | 默认值 | 常见建议 | 不改的后果 |
|---|---|---|---|
| `expandSafeArea([SYSTEM], [TOP])` | 不扩展 | 沉浸式时设 | 状态栏区域背景不连续 |
| 顶部 padding | 不设 | expandSafeArea 后需加 | 内容被状态栏遮挡 |
| `expandSafeArea([CUTOUT])` | 不扩展 | 刘海屏全屏时设 | 内容被挖孔遮挡 |
| 底部 expandSafeArea | 不扩展 | 不需要沉浸式底部时不设 | 底部内容被导航栏遮挡 |
