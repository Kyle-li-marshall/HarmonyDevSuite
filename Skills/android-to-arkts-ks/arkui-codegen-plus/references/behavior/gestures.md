# 手势(冲突/组合/类型)

> **领域**:行为效果 | **何时加载**:写手势代码(冲突干预/多手势组合/手势类型选择),或遇到点击被吞、手势组不触发、手势参数写错不触发时

---

## 一、手势冲突(hitTestBehavior / 五大干预 API)

### 场景

父容器覆盖在子组件之上(遮罩层、悬浮面板、弹窗蒙层)、嵌套可滚动容器、自定义手势与组件内置手势竞争。常见于蒙层穿透、悬浮球拖拽、图片缩放、列表项滑动删除等。

---

### 机制(来源:scenario-development/gesture-control.md)

#### 1. 手势响应链

触摸事件从上到下传递(命中测试),然后从下到上收集手势识别器(收集阶段),最后竞争识别(识别阶段)。冲突干预可在不同阶段介入。

#### 2. 五大干预 API 对比

| API | 配置节点 | 控制范围 | 触发时机 | 干预方式 |
|---|---|---|---|---|
| `hitTestBehavior` | 当前组件 | 命中测试阶段:决定事件是否穿透 | 触摸测试最早期 | 设 `HitTestMode` 决定穿透/拦截 |
| `onChildTouchTest` | 父组件 | 决定事件转发给哪个子节点 | 子节点触摸测试时 | 返回 `TouchResult` 指定子节点 |
| `onGestureCollectIntercept` | 当前组件 | 当前节点及响应链上全部识别器 | 收集前 | 返回 `GestureCollectIntervention` |
| `shouldBuiltInRecognizerParallelWith` | 当前组件(需有内置手势) | 内置手势与子组件同类型手势并行 | 收集阶段 | 返回需并行的识别器 |
| `onGestureRecognizerJudgeBegin` | 当前组件 | 当前节点自身是否参与手势 | 识别判定前 | 返回 `GestureJudgeResult` |
| `onTouchTestDone` | 当前组件 | 指定手势识别器(可按类型/id筛选) | 收集后、识别前 | `recognizer.preventBegin()` 剔除 |

#### 3. HitTestMode 枚举

| 值 | 效果 |
|---|---|
| Default | 默认,自己消费事件,不穿透 |
| Block | 阻止事件向兄弟节点传递 |
| Transparent | 自己不消费,事件穿透到下层 |
| None | 自身不参与命中测试,事件直接穿透 |

#### 4. preventBegin vs setEnabled

| 方法 | 生效阶段 | 效果 |
|---|---|---|
| `recognizer.preventBegin()` | 收集后、识别前 | 彻底剔除,不参与识别 |
| `recognizer.setEnabled(bool)` | 识别判定阶段 | 不阻止参与识别,仅控制回调是否执行;**仅适用于滚动手势** |

---

### 推断现象(从机制逻辑推导)

#### 现象一:蒙层遮挡后底层按钮点不到

```
Stack() {
  Column() { Button('底层') }     // 底层
  Column() { }                     // 蒙层,覆盖全屏
    .backgroundColor('rgba(0,0,0,0.3)')
}
```

**推导链:**
1. 蒙层 Column 默认 `hitTestBehavior(HitTestMode.Default)` → 自己消费触摸事件
2. 底层 Button 收不到触摸事件 → 点击无响应
3. **真机现象:蒙层遮挡区域内的底层按钮完全点不到**

#### 现象二:悬浮按钮拖拽被父容器滚动吞掉

```
List() {
  ListItem() {
    Button('悬浮球').gesture(PanGesture().onAction(...))
  }
}
```

**推导链:**
1. List 有内置滚动手势(高优先级)
2. Button 的 PanGesture 与 List 的内置 ScrollGesture 竞争
3. List 内置手势优先 → PanGesture 不触发
4. **真机现象:拖拽悬浮球时触发的是列表滚动,而非悬浮球移动**

#### 现象三:setEnabled 用在非滚动手势上无效

```
.onGestureRecognizerJudgeBegin((event, current, recognizers) => {
  recognizers[0].setEnabled(false)  // 试图禁用点击手势
})
```

**推导链:**
1. `setEnabled` 仅适用于滚动手势(机制明确)
2. 对 TapGesture/PanGesture 调用 setEnabled 无效
3. **真机现象:手势仍正常触发,禁用不起作用**

---

### 正确写法

#### 场景一:蒙层穿透(点击蒙层空白区到底层,蒙层内按钮独占)

```typescript
Stack() {
  Column() { Button('底层').onClick(() => {/* ... */}) }

  // 蒙层
  Column() {
    Button('蒙层内按钮')
      .hitTestBehavior(HitTestMode.BLOCK_HIERARCHY)  // 阻止穿透
  }
  .hitTestBehavior(HitTestMode.None)   // 蒙层自身不拦截,事件穿透到底层
  .backgroundColor('rgba(0,0,0,0.3)')
}
```

**效果:** 点蒙层空白区 → 穿透到底层;点蒙层内按钮 → 按钮响应,不穿透。

#### 场景二:悬浮球拖拽不被列表滚动吞掉

```typescript
List() {
  ListItem() {
    Button('悬浮球')
      .gesture(PanGesture().onAction((e) => {/* 移动 */}))
  }
}
// 用 priorityGesture 提升优先级,或用 shouldBuiltInRecognizerParallelWith 并行
```

或用并行识别:

```typescript
.shouldBuiltInRecognizerParallelWith((current, others) => {
  // 找到子组件的 PanGesture 识别器,与 List 内置 Scroll 并行
  for (let r of others) {
    if (r.getType() === GestureControl.GestureType.PAN_GESTURE) return r
  }
  return undefined
})
```

#### 场景三:彻底禁用某手势(非滚动手势)

```typescript
// ❌ setEnabled 对非滚动手势无效
recognizer.setEnabled(false)

// ✅ 用 preventBegin 在收集后剔除
.onTouchTestDone((event, recognizers) => {
  for (let r of recognizers) {
    if (r.getType() === GestureControl.GestureType.PINCH_GESTURE) {
      r.preventBegin()  // 彻底剔除,不参与识别
    }
  }
})
```

---

### 冲突决策树

```
手势冲突场景是什么?
│
├─ 蒙层/浮层遮挡底层点击
│   ├─ 只需"空白区穿透,交互区独占" → hitTestBehavior(None + BLOCK_HIERARCHY)
│   └─ 需按位置/区域精细控制 → onChildTouchTest
│
├─ 父子可滚动容器嵌套
│   ├─ 都是原生组件 → nestedScroll(见 nested-scroll.md)
│   └─ 内层是三方/自定义可滚动组件 → shouldBuiltInRecognizerParallelWith + onGestureRecognizerJudgeBegin
│
├─ 自定义手势被内置手势吞掉
│   ├─ 简单提升优先级 → priorityGesture
│   └─ 需要并行(同时响应) → shouldBuiltInRecognizerParallelWith
│
├─ 需要彻底禁用某手势
│   ├─ 滚动手势 → onGestureRecognizerJudgeBegin + setEnabled(false)
│   └─ 非滚动手势 → onTouchTestDone + preventBegin()
│
└─ 需要控制当前节点自身是否参与 → onGestureRecognizerJudgeBegin
```

---

### 冲突速查清单

| 场景 | 推荐 API | 一句话 |
|---|---|---|
| 蒙层穿透 | `hitTestBehavior(None)` + 子组件 `BLOCK_HIERARCHY` | 蒙层不拦截,按钮独占 |
| 提升自定义手势优先级 | `priorityGesture()` | 优先于内置手势 |
| 内置与自定义手势并行 | `shouldBuiltInRecognizerParallelWith` | 同时响应,互不阻断 |
| 禁用滚动手势 | `onGestureRecognizerJudgeBegin` + `setEnabled(false)` | 仅限滚动手势 |
| 禁用非滚动手势 | `onTouchTestDone` + `preventBegin()` | 收集后剔除 |
| 按位置控制穿透 | `onChildTouchTest` | 按坐标返回目标子节点 |

> HitTestMode 枚举值查 `component-catalog/enums.md`。

---

## 二、手势组合(Sequence / Parallel / Exclusive)

### 场景

需要多个手势按特定关系协同触发:长按确认后再拖动、点击选中后再缩放、并行同时响应多个手势、互斥只响应最先触发的。常见于图片编辑器(长按+拖动)、卡片排序(长按+移动)、手势密码等。

---

### 机制(来源:scenario-development/gesture-group.md)

#### 1. GestureGroup 三种模式

| GestureMode | 机制 | 典型场景 |
|---|---|---|
| `Sequence` | 串行:GestureA 成功后 GestureB 才识别 | 长按→拖动、点击→缩放 |
| `Parallel` | 并行:所有手势同时识别,各自独立回调 | 多指同时缩放+旋转 |
| `Exclusive` | 互斥:最先识别成功的手势生效,其他取消 | 单击 vs 双击(只响应一个) |

#### 2. Sequence 关键约束

- GestureA **必须成功**后 GestureB 才开始识别
- 如果 GestureA 被取消(如手指离开),GestureB 不会触发
- **仅最后一个手势的 `onActionEnd` 能响应**(中间手势只有 `onAction`/`onActionUpdate`)
- 后序手势建议设 `distance: 0` 确保即使不移动也能进入识别(否则可能因未达 distance 阈值而不触发 `onActionEnd`)

#### 3. 绑定方式

| API | 优先级 | 说明 |
|---|---|---|
| `.gesture()` | 默认 | 与组件内置手势同等优先级 |
| `.priorityGesture()` | 高于内置 | 自定义手势优先于内置手势 |
| `.parallelGesture()` | 并行 | 与内置手势同时识别 |

---

### 推断现象(从机制逻辑推导)

#### 现象一:长按后拖动,拖动不触发

```typescript
// ❌ 后序 PanGesture 未设 distance: 0
GestureGroup(GestureMode.Sequence,
  LongPressGesture({ duration: 300 }),
  PanGesture({ distance: 5 })   // 默认 distance: 5
)
```

**推导链:**
1. LongPress 成功 → PanGesture 开始识别
2. 用户长按后手指几乎不动(偏移 < 5vp)→ PanGesture 未达 distance 阈值 → 不触发 `onAction`
3. `onActionEnd` 也可能不触发(未进入识别阶段)
4. **真机现象:长按有反馈,但松手后拖动回调未执行,状态未重置**

#### 现象二:Sequence 中间手势的 onActionEnd 被调用

```typescript
GestureGroup(GestureMode.Sequence,
  LongPressGesture().onActionEnd(() => { /* 重置 */ }),
  PanGesture().onActionEnd(() => { /* 重置 */ })
)
```

**推导链:**
1. Sequence 仅最后一个手势的 `onActionEnd` 能响应
2. LongPress 的 `onActionEnd` 不会触发
3. 重置逻辑写在 LongPress 的 `onActionEnd` → 永远不执行
4. **真机现象:长按中断后状态未重置,卡片一直保持放大/半透明**

#### 现象三:手势组被内置手势吞掉

```typescript
Image($r('app.media.icon'))
  .gesture(
    GestureGroup(GestureMode.Sequence, LongPressGesture(), PanGesture())
  )
```

**推导链:**
1. Image 有内置长按手势(显示系统菜单)
2. `.gesture()` 与内置手势同等优先级 → 内置手势可能先识别
3. **真机现象:长按触发系统菜单,而非自定义手势组**

---

### 正确写法

#### 场景一:长按后拖动(Sequence)

```typescript
.priorityGesture(
  GestureGroup(GestureMode.Sequence,
    LongPressGesture({ fingers: 1, duration: 300 })
      .onAction(() => {
        this.isDragging = true
        // 进入拖动模式视觉反馈
      }),
    PanGesture({ distance: 0 })   // ✅ distance: 0 确保进入识别
      .onActionUpdate((e: GestureEvent) => {
        if (!this.isDragging) return
        this.offsetX = e.offsetX
        this.offsetY = e.offsetY
      })
      .onActionEnd(() => {
        this.resetDrag()   // ✅ 只在最后一个手势的 onActionEnd 重置
      })
  )
  .onCancel(() => {
    this.resetDrag()       // ✅ 兜底:系统中断时重置
  })
)
```

#### 场景二:单击与双击互斥(Exclusive)

```typescript
.gesture(
  GestureGroup(GestureMode.Exclusive,
    TapGesture({ count: 1 }).onAction(() => { /* 单击 */ }),
    TapGesture({ count: 2 }).onAction(() => { /* 双击 */ })
  )
)
```

**效果:** 最先识别成功的手势生效。双击时单击手势被取消。

#### 场景三:多指缩放+旋转并行(Parallel)

```typescript
.gesture(
  GestureGroup(GestureMode.Parallel,
    PinchGesture().onActionUpdate((e) => { /* 缩放 */ }),
    RotationGesture().onActionUpdate((e) => { /* 旋转 */ })
  )
)
```

---

### 组合决策树

```
多手势关系是什么?
│
├─ 有先后依赖(A成功后B才触发) → Sequence
│   ├─ 后序手势设 distance: 0 → 确保进入识别
│   ├─ 重置逻辑只写在最后一个手势的 onActionEnd
│   └─ 加 onCancel 兜底重置
│
├─ 同时独立响应 → Parallel
│   └─ 各手势各自 onAction/onActionUpdate
│
├─ 互斥(只响应最先触发的) → Exclusive
│   └─ 如单击 vs 双击
│
└─ 手势组被内置手势吞掉 → 改用 .priorityGesture() 提升优先级
```

---

### 组合速查清单

| 检查项 | 默认值/常见错误 | 正确做法 |
|---|---|---|
| Sequence 后序手势 distance | 默认 5 | 设 `distance: 0` 确保进入识别 |
| onActionEnd 重置位置 | 写在中间手势 | 只写在最后一个手势 |
| onCancel 兜底 | 不写 | 加 `.onCancel()` 重置状态 |
| 绑定方式 | `.gesture()` | 被内置吞掉时改 `.priorityGesture()` |

---

## 三、手势类型选择(TapGesture / PanGesture 等)

### 场景

需要绑定自定义手势(单击/双击/长按/拖动/滑动/捏合)到组件上。不同手势类型的参数配置不同,写错会导致手势不触发或行为异常。

---

### 机制(来源:scenario-development/gesture-type.md + enums.md)

#### 1. 五种手势类型

| 手势 | 构造参数 | 触发条件 | 典型场景 |
|---|---|---|---|
| `TapGesture` | `count`(默认1) | count 次连续点击 | 单击/双击/多击 |
| `LongPressGesture` | `duration`(默认500)、`fingers`(默认1) | 按住 duration ms | 长按菜单/拖动确认 |
| `PanGesture` | `fingers`(默认1)、`distance`(默认5)、`direction`(默认All) | 移动超过 distance vp | 拖动/滑动 |
| `SwipeGesture` | `fingers`(默认1)、`direction`(默认All) | 快速滑动 | 左右滑动切换 |
| `PinchGesture` | `fingers`(默认2)、`distance`(默认5) | 双指捏合 | 缩放 |
| `RotationGesture` | `fingers`(默认2) | 双指旋转 | 旋转 |

#### 2. PanDirection 枚举(位运算)

| 值 | 方向 |
|---|---|
| `All`(15) | 全方向 |
| `Horizontal`(3) | 水平(Left\|Right) |
| `Vertical`(12) | 垂直(Up\|Down) |
| `Left`(1)/`Right`(2)/`Up`(4)/`Down`(8) | 单方向 |

可用 `|` 组合:`PanDirection.Up | PanDirection.Down`

#### 3. 绑定方式

| API | 优先级 | 说明 |
|---|---|---|
| `.gesture()` | 默认 | 与内置手势同优先级 |
| `.priorityGesture()` | 高于内置 | 自定义优先 |
| `.parallelGesture()` | 并行 | 与内置同时识别 |

#### 4. PanGesture 回调阶段

| 回调 | 触发时机 |
|---|---|
| `onActionStart` | 手势开始识别 |
| `onActionUpdate` | 手势移动中(实时) |
| `onActionEnd` | 手指离开(离手) |
| `onCancel` | 被系统中断 |

---

### 推断现象(从机制逻辑推导)

#### 现象一:双击不触发(count 未设)

```typescript
.gesture(TapGesture().onAction(() => { /* 期望双击 */ }))
// 未设 count: 2
```

**推导链:**
1. TapGesture 默认 count: 1 → 单击触发
2. 期望双击但未设 count: 2 → 单击就触发
3. **真机现象:单击即触发,双击触发两次**

#### 现象二:拖动不触发(distance 过大)

```typescript
.gesture(PanGesture({ distance: 50 }).onActionUpdate(() => { /* 拖动 */ }))
// distance: 50
```

**推导链:**
1. distance: 50 → 需移动超过 50vp 才开始识别
2. 用户小幅拖动(< 50vp)→ 不触发 onActionUpdate
3. **真机现象:小幅拖动无响应,必须大幅移动才触发**

#### 现象三:方向限制导致不触发

```typescript
.gesture(PanGesture({ direction: PanDirection.Up }).onActionUpdate(() => { /* 拖动 */ }))
```

**推导链:**
1. direction: Up → 只响应向上拖动
2. 用户向下/左右拖动 → 不触发
3. **真机现象:只有向上拖动有响应,其他方向无响应**

#### 现象四:长按不触发(duration 过长)

```typescript
.gesture(LongPressGesture({ duration: 2000 }).onAction(() => { /* 长按 */ }))
// duration: 2000ms
```

**推导链:**
1. duration: 2000 → 需按住 2 秒才触发
2. 用户按住 1 秒松开 → 未达阈值 → 不触发
3. **真机现象:短按不触发,用户以为没反应**

---

### 正确写法

#### 场景一:双击缩放图片

```typescript
.gesture(
  TapGesture({ count: 2 })           // ✅ 明确设 count: 2
    .onAction(() => { /* 双击放大/还原 */ })
)
```

#### 场景二:拖动跟随手指

```typescript
.gesture(
  PanGesture({ fingers: 1, distance: 0, direction: PanDirection.All })
    // ✅ distance: 0 确保立即响应
    .onActionUpdate((e: GestureEvent) => {
      this.offsetX = this.positionX + e.offsetX
      this.offsetY = this.positionY + e.offsetY
    })
    .onActionEnd((e: GestureEvent) => {
      this.positionX = this.offsetX    // ✅ 保存最终位置
      this.positionY = this.offsetY
    })
)
```

#### 场景三:左右滑动切换页面

```typescript
.gesture(
  SwipeGesture({ fingers: 1, direction: SwipeDirection.Horizontal })
    .onAction((e: GestureEvent) => {
      if (e.angle > 0) { /* 向左滑 → 下一页 */ }
      else { /* 向右滑 → 上一页 */ }
    })
)
```

#### 场景四:长按菜单(合理 duration)

```typescript
.gesture(
  LongPressGesture({ fingers: 1, duration: 500 })   // ✅ 500ms 合理阈值
    .onAction(() => { /* 显示菜单 */ })
)
```

#### 场景五:双指缩放

```typescript
.gesture(
  PinchGesture({ fingers: 2, distance: 5 })
    .onActionUpdate((e: GestureEvent) => {
      this.scale = e.scale   // e.scale 为缩放比例
    })
)
```

---

### 类型选择决策树

```
需要什么手势?
│
├─ 点击 → TapGesture
│   ├─ 单击 → count: 1(默认)
│   └─ 双击 → count: 2
│
├─ 长按 → LongPressGesture
│   └─ duration: 300-500(合理阈值,不要太长)
│
├─ 拖动 → PanGesture
│   ├─ 跟随手指 → distance: 0(立即响应)
│   ├─ 限方向 → direction: PanDirection.Up | Down
│   └─ onActionEnd 保存最终位置(下次手势基准)
│
├─ 快速滑动 → SwipeGesture
│   └─ direction: Horizontal/Vertical/All
│
├─ 缩放 → PinchGesture({ fingers: 2 })
│
├─ 旋转 → RotationGesture({ fingers: 2 })
│
└─ 被内置手势吞掉 → 改用 .priorityGesture()
```

---

### 类型选择速查清单

| 手势 | 关键参数 | 常见错误 | 正确值 |
|---|---|---|---|
| TapGesture | `count` | 不设 count 期望双击 | 双击设 `count: 2` |
| LongPressGesture | `duration` | 设太长(2000ms+) | 300-500ms |
| PanGesture | `distance` | 默认 5 太大 | 跟手拖动设 `distance: 0` |
| PanGesture | `direction` | 不限方向用默认 | 限方向用 `Up \| Down` |
| SwipeGesture | `direction` | — | Horizontal/Vertical |
| 绑定方式 | `.gesture()` | 被内置吞掉 | 用 `.priorityGesture()` |
