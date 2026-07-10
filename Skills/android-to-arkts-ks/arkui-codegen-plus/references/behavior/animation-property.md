# 动画(属性动画 / 转场动画)

> **领域**:行为效果 | **何时加载**:写动画代码(属性过渡/组件插入删除转场),或遇到动画不触发、节奏不对、animateTo/animation 混用、if/else 切换无过渡效果时

---

## 一、属性动画(animateTo / animation / Curve)

### 场景

属性变化时希望有平滑过渡动画(宽度变化、位移、透明度、缩放等)。常见于侧边栏展开、卡片放大、进度条、水波纹、数字滚动等。

---

### 机制(来源:scenario-development/property-animation-scenario-development.md)

#### 1. 两种动画驱动方式

| 方式 | API | 机制 | 适用场景 |
|---|---|---|---|
| **显式动画** | `animateTo(options, () => { 状态赋值 })` | 在闭包内修改状态,系统自动插值过渡 | 需要精确控制 duration/curve/iterations |
| **隐式动画** | `.animation(options)` 链式属性 | 属性变化时自动过渡 | 简单的属性变化过渡 |

**关键区别:**
- `animateTo` 是**主动调用**,在闭包内改状态,动画立即开始
- `.animation()` 是**被动声明**,属性因为任何原因变化时都触发动画

#### 2. animateTo 参数

| 参数 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `duration` | number | 1000 | 动画持续时间(ms) |
| `curve` | Curve \| ICurve \| string | EaseInOut | 动画曲线 |
| `delay` | number | 0 | 延迟开始(ms) |
| `iterations` | number | 1 | 播放次数,-1 = 无限循环 |
| `playMode` | PlayMode | Normal | 播放模式 |

#### 3. Curve 枚举值与效果

| 枚举值 | 效果 | 典型场景 |
|---|---|---|
| `Linear` | 匀速 | 进度条、匀速旋转 |
| `Ease` | 快开始慢结束 | 通用过渡 |
| `EaseIn` | 慢开始快结束 | 元素离开屏幕 |
| `EaseOut` | 快开始慢结束 | 元素进入屏幕 |
| `EaseInOut` | 慢-快-慢 | 通用过渡(默认) |
| `FastOutSlowIn` | Material 标准 | Material 风格 |
| `Friction` | 阻尼摩擦 | 侧边栏切换、卡片浮起 |
| `Smooth` | 平滑 | 平滑过渡 |
| `ExtremeDeceleration` | 极度减速 | 强烈减速效果 |

#### 4. 弹簧曲线

| 函数 | 说明 | 典型场景 |
|---|---|---|
| `curves.springMotion()` | 物理弹簧 | 松手吸附、弹性归位 |
| `curves.responsiveSpringMotion()` | 响应式弹簧(有延迟跟手感) | 拖拽跟手 |
| `curves.interpolatingSpring()` | 可控参数弹簧 | 精确控制弹力 |

---

### 推断现象(从机制逻辑推导)

#### 现象一:状态改了但无动画(直接赋值未用 animateTo)

```typescript
// ❌ 直接赋值,无动画
this.width = 200   // 瞬间变化,无过渡
```

**推导链:**
1. 直接赋值状态变量 → UI 立即刷新到新值
2. 没有 animateTo 闭包包裹 → 系统不知道要做动画
3. **真机现象:组件瞬间变化,无过渡动画(跳变)**

#### 现象二:animateTo 和 .animation() 混用导致冲突

```typescript
// ❌ 同时用 animateTo 和 .animation()
animateTo({ duration: 500 }, () => {
  this.width = 200
})
// 同时
.width(this.width)
.animation({ duration: 300 })   // 隐式动画也生效
```

**推导链:**
1. animateTo 闭包内改 width → 触发显式动画(500ms)
2. .animation() 也监听 width 变化 → 触发隐式动画(300ms)
3. 两个动画叠加 → 插值冲突
4. **真机现象:动画抖动/跳变/节奏异常**

#### 现象三:curve 选错导致动画节奏不对

```typescript
// 元素进入屏幕,却用了 EaseIn(慢开始快结束)
animateTo({ duration: 500, curve: Curve.EaseIn }, () => {
  this.opacity = 1   // 淡入
})
```

**推导链:**
1. EaseIn = 慢开始快结束
2. 淡入动画用 EaseIn → 开始时几乎看不到变化,最后突然出现
3. **真机现象:元素"突然弹出",没有平滑淡入效果**
4. 应该用 `EaseOut`(快开始慢结束)或 `EaseInOut`

#### 现象四:iterations 无限循环不会停

```typescript
animateTo({ duration: 1000, iterations: -1 }, () => {
  this.scale = 2   // 无限放大
})
```

**推导链:**
1. iterations: -1 = 无限循环
2. 闭包内 scale 从 1 到 2 → 每秒重复一次
3. 但没有停止机制 → 永远不停
4. **真机现象:动画无限循环,无法停止**
5. 停止方式:`animateTo({ duration: 0 }, () => { this.scale = 1 })` 瞬间归位

---

### 正确写法

#### 场景一:简单属性过渡(用 .animation 隐式)

```typescript
@Local isExpanded: boolean = false

build() {
  Column() {
    Text('内容')
  }
  .height(this.isExpanded ? 200 : 50)
  .animation({ duration: 300, curve: Curve.EaseInOut })   // 属性变化时自动过渡
  // 点击切换
  .onClick(() => { this.isExpanded = !this.isExpanded })
}
```

**效果:** 点击后高度平滑过渡 300ms。

#### 场景二:精确控制动画(用 animateTo 显式)

```typescript
switchSideBar() {
  animateTo({ duration: 500, curve: Curve.Friction }, () => {
    this.isShowSideBar = !this.isShowSideBar
  })
}
```

**效果:** 500ms 摩擦曲线过渡,符合侧边栏的物理感。

#### 场景三:无限循环动画(水波纹)

```typescript
// 启动
animateTo({ duration: 1300, iterations: -1, curve: Curve.EaseInOut }, () => {
  this.scale = 6
  this.opacity = 0
})

// 停止(用 duration:0 瞬间归位)
animateTo({ duration: 0 }, () => {
  this.scale = 1
  this.opacity = 0.8
})
```

#### 场景四:弹簧吸附效果

```typescript
import { curves } from '@kit.ArkUI'

// 松手后弹簧归位
animateTo({ curve: curves.springMotion() }, () => {
  this.offsetX = 0
  this.offsetY = 0
})

// 拖拽跟手(响应式弹簧)
animateTo({ curve: curves.responsiveSpringMotion() }, () => {
  this.offsetX = this.dragX
  this.offsetY = this.dragY
})
```

#### 场景五:不要混用(选一种)

```typescript
// ✅ 用 animateTo 时,不要在同一属性上加 .animation()
animateTo({ duration: 500 }, () => {
  this.width = 200
})
.width(this.width)
// 不加 .animation()

// ✅ 用 .animation 时,直接改状态,不用 animateTo
.width(this.width)
.animation({ duration: 500 })
// 直接 this.width = 200 即可
```

---

### 属性动画决策树

```
需要动画吗?
│
├─ 简单属性过渡(一个属性变化)
│   └─ 用 .animation({ duration, curve }) 隐式驱动
│
├─ 精确控制(duration/curve/iterations/playMode)
│   └─ 用 animateTo({ options }, () => { 状态赋值 })
│
├─ 无限循环动画(水波纹/呼吸灯)
│   └─ animateTo({ iterations: -1 }) + 停止时用 duration:0 归位
│
├─ 弹簧/物理效果
│   ├─ 松手吸附 → curves.springMotion()
│   ├─ 拖拽跟手 → curves.responsiveSpringMotion()
│   └─ 精确控制 → curves.interpolatingSpring(velocity, mass, stiffness, damping)
│
├─ 多段关键帧(抖动/振动)
│   └─ keyframeAnimateTo()
│
└─ ⚠️ 不要同时用 animateTo 和 .animation() 驱动同一属性
```

---

### 属性动画速查清单

| 检查项 | 默认值 | 常见建议 | 不改的后果 |
|---|---|---|---|
| `duration` | 1000ms | UI 过渡 300-500ms | 1000ms 太慢,感觉卡顿 |
| `curve` | EaseInOut | 进入用 EaseOut,离开用 EaseIn,侧边栏用 Friction | 节奏不对,感觉不自然 |
| `iterations` | 1 | 无限循环用 -1 | 不设只播放一次 |
| animateTo vs .animation | — | **不要混用**同一属性 | 动画冲突,抖动跳变 |
| 停止无限循环 | — | 用 `animateTo({ duration: 0 })` 归位 | 无法停止 |
| 弹簧效果 | — | 松手用 springMotion,拖拽用 responsiveSpringMotion | 用普通 curve 无物理感 |

> Curve / PlayMode 枚举值查 `component-catalog/enums.md`。

---

## 二、转场动画(TransitionEffect / if-else 插入删除)

### 场景

条件渲染(if/else)切换时组件插入/删除需要过渡动画。常见于底部抽屉弹出/收起、列表展开折叠、页面 A↔B 切换、横竖屏切换等。

---

### 机制(来源:scenario-development/transition-animation-scenario-development.md)

#### 1. .transition() 绑定在条件渲染组件上

`.transition(TransitionEffect)` 绑定在**被 if/else 控制的组件**上。当组件因条件变化被插入/删除时,触发转场动画。

#### 2. TransitionEffect 静态属性与方法

| 属性/方法 | 效果 | 典型场景 |
|---|---|---|
| `TransitionEffect.OPACITY` | 透明度 1→0→1 | 淡入淡出 |
| `TransitionEffect.IDENTITY` | 无转场 | 不需要动画 |
| `TransitionEffect.translate({x, y})` | 平移 | 从底部/侧边滑入 |
| `TransitionEffect.scale({x, y})` | 缩放 | 放大/缩小进入 |
| `TransitionEffect.move(edge)` | 从指定边缘滑入/滑出 | 页面从右侧滑入 |
| `.combine(effect)` | 组合多个效果 | OPACITY + translate 联动 |
| `.animation({duration, curve})` | 附加动画参数 | 设时长和曲线 |

#### 3. TransitionEdge 边缘方向

| 值 | 方向 | 典型场景 |
|---|---|---|
| `TOP` | 顶部 | 下拉通知栏 |
| `BOTTOM` | 底部 | 底部抽屉 |
| `START` | 左侧 | 页面退出左移 |
| `END` | 右侧 | 新页面从右侧滑入 |

#### 4. transition 必须配合 if/else

`.transition()` 只在组件被 if/else **插入或删除**时触发。如果组件始终存在(用 visibility 控制显隐),不触发转场。

---

### 推断现象(从机制逻辑推导)

#### 现象一:if/else 切换无过渡动画

```typescript
if (this.isVisible) {
  Column() { Text('内容') }   // 未设 .transition()
}
```

**推导链:**
1. isVisible 变 true → Column 插入 → 无 transition → 瞬间出现
2. isVisible 变 false → Column 删除 → 无 transition → 瞬间消失
3. **真机现象:组件瞬间出现/消失,无过渡动画(跳变)**

#### 现象二:.transition 绑定在非条件渲染组件上无效

```typescript
Column() { Text('内容') }
  .transition(TransitionEffect.OPACITY)   // Column 始终存在
  .visibility(this.isVisible ? Visibility.Visible : Visibility.Hidden)
```

**推导链:**
1. Column 用 visibility 控制显隐,始终存在(不被销毁/创建)
2. transition 只在组件插入/删除时触发 → 始终存在 → 不触发
3. **真机现象:显隐切换无动画(transition 无效)**

#### 现象三:底部抽屉从错误方向滑入

```typescript
if (this.showDrawer) {
  Column() { /* 抽屉内容 */ }
    .transition(TransitionEffect.translate({ y: 200 }))   // 从下往上 200vp
}
```

**推导链:**
1. translate({ y: 200 }) → 插入时从 y=200 滑到 y=0(从下往上)
2. 删除时从 y=0 滑到 y=200(从上往下滑出)
3. 但抽屉应该从底部滑入,用 translate 的方向需注意正负值
4. **真机现象:方向反了或距离不对,动画不自然**

---

### 正确写法

#### 场景一:底部抽屉弹出/收起

```typescript
if (this.showDrawer) {
  Column() { /* 抽屉内容 */ }
    .transition(
      TransitionEffect.translate({ y: 360 })          // 从底部 360vp 滑入
        .animation({ duration: 300, curve: Curve.EaseOut })
    )
}
```

**效果:** 插入时从底部滑入,删除时向底部滑出。

#### 场景二:页面 A↔B 切换(左移淡出 + 右侧滑入)

```typescript
if (!this.showPageB) {
  Column() { /* Page A */ }
    .transition(
      TransitionEffect.OPACITY
        .combine(TransitionEffect.translate({ x: -100 }))   // 左移淡出
        .animation({ duration: 400, curve: curves.springMotion() })
    )
}

if (this.showPageB) {
  Column() { /* Page B */ }
    .transition(
      TransitionEffect.OPACITY
        .combine(TransitionEffect.move(TransitionEdge.END))   // 从右侧滑入
        .animation({ duration: 400, curve: curves.springMotion() })
    )
}
```

#### 场景三:淡入淡出(最简)

```typescript
if (this.show) {
  Text('内容')
    .transition(TransitionEffect.OPACITY.animation({ duration: 300 }))
}
```

#### 场景四:非对称进入/退出

```typescript
if (this.show) {
  Column() { /* 内容 */ }
    .transition(
      TransitionEffect.asymmetric(
        TransitionEffect.OPACITY.animation({ duration: 300, delay: 100 }),   // 进入:有 delay
        TransitionEffect.OPACITY.animation({ duration: 200 })                 // 退出:无 delay
      )
    )
}
```

---

### 转场动画决策树

```
需要组件插入/删除时有过渡动画吗?
│
├─ 是 → 用 if/else 条件渲染 + .transition(TransitionEffect)
│   ├─ 淡入淡出 → OPACITY
│   ├─ 底部抽屉 → translate({ y: n })
│   ├─ 侧边滑入 → move(TransitionEdge.END/START)
│   ├─ 缩放进入 → scale({ x, y })
│   ├─ 组合效果 → .combine()
│   └─ 非对称进入/退出 → TransitionEffect.asymmetric(enter, exit)
│
├─ 用 visibility 控制显隐(不销毁组件)
│   └─ .transition() 无效 → 改用 .animation() 驱动 opacity 属性变化
│
└─ 设了 .transition 但无动画
    └─ 检查组件是否被 if/else 控制(必须条件渲染才触发)
```

---

### 转场动画速查清单

| 检查项 | 常见错误 | 正确做法 |
|---|---|---|
| `.transition()` 绑定位置 | 绑在始终存在的组件上 | 绑在被 if/else 控制的组件上 |
| 配合条件渲染 | 用 visibility 控制显隐 | 用 if/else 控制插入/删除 |
| 动画参数 | 不设 .animation() | `.animation({ duration, curve })` |
| 方向 | translate 正负值搞反 | 插入:从偏移位置到 0;删除:从 0 到偏移位置 |
| 组合效果 | 多个 .transition() | 用 .combine() 组合到一个 TransitionEffect |
