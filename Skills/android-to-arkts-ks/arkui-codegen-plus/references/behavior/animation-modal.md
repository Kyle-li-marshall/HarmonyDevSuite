# 动画(模态转场 / 共享元素动画)

> **领域**:行为效果 | **何时加载**:写 bindSheet/bindContentCover 模态转场动画,或缩略图→全屏一镜到底的 geometryTransition 共享元素过渡,或遇到模态弹出无动画、geometryTransition 不生效时

---

## 一、模态转场(bindSheet / bindContentCover / ModalTransition)

### 场景

半模态面板(bindSheet)、全屏覆盖(bindContentCover)、自定义弹窗的弹出/收起动画。常见于分享面板、登录覆盖、操作菜单等。

---

### 机制(来源:scenario-development/modal-transition-animation-scenario-development.md)

#### 1. bindSheet 半模态

`.bindSheet(isPresent, builder, options)` 从底部弹出半模态面板。系统自动处理弹出/收起动画,默认上滑进入/下滑退出。

| 参数 | 类型 | 说明 |
|---|---|---|
| `height` | number | 面板高度(vp) |
| `dragBar` | boolean | 是否显示拖拽条(支持拖拽关闭) |
| `showClose` | boolean | 是否显示关闭按钮 |
| `onDisappear` | () => void | 面板消失回调 |

#### 2. bindContentCover 全屏覆盖

`.bindContentCover(isPresent, builder, options)` 全屏模态覆盖,可自定义转场效果。

| 参数 | 说明 |
|---|---|
| `modalTransition` | ModalTransition 枚举,转场动画类型 |
| `onDisappear` | 全屏覆盖消失回调 |

#### 3. ModalTransition 枚举

| 值 | 效果 | 典型场景 |
|---|---|---|
| `DEFAULT` | 系统默认(上滑/下滑) | 常规模态弹窗 |
| `NONE` | 禁用系统动画 | 自定义 TransitionEffect 时用 |
| `ALPHA` | 透明度淡入淡出 | 纯淡入淡出 |

#### 4. bindSheet vs bindContentCover

| 特性 | bindSheet | bindContentCover |
|---|---|---|
| 覆盖范围 | 半屏(底部) | 全屏 |
| 动画 | 系统自动处理 | 可自定义 ModalTransition |
| 拖拽关闭 | 支持(dragBar) | 不支持 |
| 自定义转场 | 有限 | 完全自定义(配合 TransitionEffect) |

---

### 推断现象(从机制逻辑推导)

#### 现象一:bindSheet 弹出无动画

```typescript
Button('打开')
  .bindSheet(this.isPresent, this.sheetBuilder(), {
    height: 360
    // 未设 dragBar 等
  })
```

**推导链:**
1. bindSheet 系统自动处理弹出动画 → 应该有上滑动画
2. 如果无动画,可能是 isPresent 绑定方式不对(未用 $$ 或 !!)
3. **真机现象:面板瞬间出现/消失,无滑动动画**

#### 现象二:bindContentCover 自定义转场不生效

```typescript
Button('打开')
  .bindContentCover(this.isPresent, this.coverBuilder(), {
    modalTransition: ModalTransition.NONE   // 禁用系统动画
  })

// builder 内组件设了 .transition()
@Builder
coverBuilder() {
  Column() { Text('全屏内容') }
    .transition(TransitionEffect.OPACITY)
}
```

**推导链:**
1. modalTransition: NONE → 禁用系统动画
2. builder 内组件设了 .transition(OPACITY) → 但 bindContentCover 的 builder 不走 if/else 条件渲染
3. .transition() 只在 if/else 插入/删除时触发 → builder 内不触发
4. **真机现象:无任何转场动画(系统动画被禁,自定义也不触发)**

#### 现象三:半模态高度不对

```typescript
.bindSheet(this.isPresent, this.builder(), {
  height: 800   // 写死 800vp
})
```

**推导链:**
1. height 写死 800vp → 在小屏设备上可能超出屏幕高度
2. **真机现象:面板高度异常,内容被截断或超出屏幕**

---

### 正确写法

#### 场景一:半模态分享面板(bindSheet)

```typescript
@Local isPresent: boolean = false

build() {
  Button('分享')
    .onClick(() => { this.isPresent = true })
    .bindSheet(this.isPresent, this.shareSheetBuilder(), {
      height: 360,
      dragBar: true,        // ✅ 支持拖拽关闭
      showClose: false,
      onDisappear: () => { this.isPresent = false }
    })
}

@Builder
shareSheetBuilder() {
  Column() {
    Text('分享到').fontSize(16)
    Grid() {
      Repeat(this.shareItems)
        .each((ri) => {
          GridItem() {
            Column() {
              Image(ri.item.icon).width(40)
              Text(ri.item.name)
            }
          }
        })
        .key((item) => item.name)
    }
    .columnsTemplate('1fr 1fr 1fr 1fr')
    Button('取消').onClick(() => { this.isPresent = false })
  }
}
```

**效果:** 从底部弹出 360vp 高度面板,支持拖拽关闭,系统自动处理弹出/收起动画。

#### 场景二:全屏模态登录(bindContentCover + 自定义转场)

```typescript
@Local showLogin: boolean = false

build() {
  Button('登录')
    .onClick(() => { this.showLogin = true })
    .bindContentCover(this.showLogin, this.loginBuilder(), {
      modalTransition: ModalTransition.NONE,   // 禁用系统动画
      onDisappear: () => { this.showLogin = false }
    })
}

@Builder
loginBuilder() {
  Column() {
    // 登录内容
  }
  .width('100%').height('100%')
  .backgroundColor(Color.White)
}
```

> 如需自定义进入动画,在 builder 内用 `.transition()` 配合条件渲染,或用 `animateTo` 驱动。

#### 场景三:半模态自适应高度

```typescript
.bindSheet(this.isPresent, this.builder(), {
  height: '70%',     // ✅ 用百分比而非固定 vp
  dragBar: true
})
```

---

### 模态转场决策树

```
需要模态弹出吗?
│
├─ 半屏面板(分享/操作菜单)
│   └─ bindSheet
│       ├─ 设 height(用百分比或合理 vp)
│       ├─ dragBar: true 支持拖拽关闭
│       └─ 系统自动处理动画
│
├─ 全屏覆盖(登录/详情)
│   └─ bindContentCover
│       ├─ 用系统默认动画 → modalTransition: DEFAULT
│       ├─ 纯淡入淡出 → modalTransition: ALPHA
│       ├─ 自定义转场 → modalTransition: NONE + builder 内用 TransitionEffect
│       └─ 不设 modalTransition → 默认 DEFAULT
│
└─ @CustomDialog 自定义弹窗
    └─ 用 CustomDialogController,动画由系统处理
```

---

### 模态转场速查清单

| 检查项 | 常见错误 | 正确做法 |
|---|---|---|
| bindSheet height | 写死大 vp | 用百分比如 '70%' |
| bindSheet dragBar | 不设 | 需拖拽关闭设 true |
| bindContentCover 自定义转场 | 禁用系统动画但不加自定义 | NONE 时必须在 builder 内补 TransitionEffect |
| isPresent 绑定 | 普通变量 | V1 用 $$,V2 用 !! 或 @Local + onDisappear |

---

## 二、共享元素动画(geometryTransition)

### 场景

点击缩略图后图片放大过渡到全屏预览、瀑布流卡片点击过渡到详情页、搜索框展开全屏等"一镜到底"效果。常见于图片浏览、朋友圈、新闻详情等。

---

### 机制(来源:scenario-development/shared-element-animation-scenario-development.md)

#### 1. geometryTransition 配对

`.geometryTransition(id: string)` 给两个组件设相同 id,系统自动在它们之间插值位置和尺寸,实现共享元素过渡。

- 缩略图组件设 `.geometryTransition('image_id')`
- 全屏组件设 `.geometryTransition('image_id')`
- 两者必须**同时只有一个可见**(用 if/else 控制)

#### 2. 配对策略

| 策略 | 说明 |
|---|---|
| 缩略图条件置空 | 命中时 `id = ''`(隐藏),否则保持 id |
| 详情页始终持有 | 不附加条件保持 id |
| 动态设置 ID | 打开/关闭时统一赋值 |

#### 3. 配合 bindContentCover

共享元素过渡通常配合 `bindContentCover`(全屏覆盖):
- `modalTransition: ModalTransition.NONE` → 禁用系统模态动画,只保留 geometryTransition
- 否则系统动画和共享元素动画叠加 → 抖动

#### 4. geometryTransition 参数

| 参数 | 说明 |
|---|---|
| `id` | 共享元素配对 ID(相同 ID 建立过渡) |
| `{ follow: true }` | 非 Image 组件跟随共享元素运动 |

#### 5. 必须 animateTo 驱动

geometryTransition 过渡需要 `animateTo` 闭包内触发状态变化(如 showViewer = true),系统才会在两个组件间插值。

---

### 推断现象(从机制逻辑推导)

#### 现象一:geometryTransition 不生效(ID 不匹配)

```typescript
// 缩略图
Image($r('app.media.photo')).geometryTransition('thumb_id')

// 全屏
Image($r('app.media.photo')).geometryTransition('full_id')   // ❌ ID 不同
```

**推导链:**
1. 两个组件 ID 不同 → 系统无法配对 → 不建立过渡关系
2. **真机现象:无共享元素过渡,直接弹出/消失**

#### 现象二:两个组件同时可见

```typescript
// 未用 if/else 控制
Image($r('app.media.photo')).geometryTransition('shared_id')   // 缩略图始终存在
// 全屏也始终存在
Image($r('app.media.photo')).geometryTransition('shared_id')
```

**推导链:**
1. 两个组件同时可见 → 系统不知道从哪个过渡到哪个
2. **真机现象:过渡异常/跳闪/无动画**

#### 现象三:系统模态动画与共享元素叠加

```typescript
.bindContentCover(this.showViewer, this.viewerBuilder(), {
  modalTransition: ModalTransition.DEFAULT   // ❌ 未禁用系统动画
})
```

**推导链:**
1. ModalTransition.DEFAULT → 系统上滑动画
2. geometryTransition → 共享元素放大动画
3. 两个动画叠加 → 转场不协调
4. **真机现象:弹出时抖动/跳闪,动画不流畅**

#### 现象四:未用 animateTo 驱动

```typescript
// 直接赋值,未用 animateTo
this.showViewer = true
```

**推导链:**
1. 直接赋值 → 状态变化触发 UI 刷新,但未进入动画闭包
2. geometryTransition 不知道要做过渡动画 → 瞬间切换
3. **真机现象:无过渡动画,直接弹出**

---

### 正确写法

#### 场景一:缩略图→全屏图片浏览

```typescript
@Local showViewer: boolean = false

build() {
  Stack() {
    // 缩略图(条件置空 ID)
    if (!this.showViewer) {
      Image($r('app.media.photo'))
        .geometryTransition('photo_id')   // ✅ 配对 ID
    }

    // 全屏(用 bindContentCover)
    // 缩略图组件上绑定
  }

  // 缩略图点击 → animateTo 驱动
  Image($r('app.media.photo'))
    .geometryTransition(this.showViewer ? '' : 'photo_id')   // ✅ 命中时置空隐藏
    .onClick(() => {
      animateTo({ curve: curves.springMotion() }, () => {   // ✅ animateTo 驱动
        this.showViewer = true
      })
    })
    .bindContentCover(this.showViewer, this.viewerBuilder(), {
      modalTransition: ModalTransition.NONE   // ✅ 禁用系统动画
    })
}

@Builder
viewerBuilder() {
  Image($r('app.media.photo'))
    .geometryTransition('photo_id')   // ✅ 详情页始终持有 ID
    .objectFit(ImageFit.Contain)
    .onClick(() => {
      animateTo({ curve: curves.springMotion() }, () => {
        this.showViewer = false
      })
    })
}
```

#### 场景二:非 Image 组件(搜索框展开)

```typescript
// 非 Image 组件需加 { follow: true }
TextInput()
  .geometryTransition('search_id', { follow: true })
```

---

### 共享元素动画决策树

```
需要共享元素过渡吗?
│
├─ 是 → geometryTransition(id) + animateTo 驱动
│   ├─ 两个组件设相同 ID → 不同则不配对
│   ├─ 用 if/else 确保同时只有一个可见
│   ├─ 命中时缩略图 ID 置空(隐藏)→ 详情页始终持有
│   ├─ 用 animateTo 闭包驱动状态变化
│   ├─ bindContentCover 设 modalTransition: NONE(禁用系统动画)
│   └─ 非 Image 组件加 { follow: true }
│
└─ 不需要 → 用普通 transition 或 bindSheet
```

---

### 共享元素动画速查清单

| 检查项 | 常见错误 | 正确做法 |
|---|---|---|
| 配对 ID | 两个组件 ID 不同 | 设相同 ID |
| 同时可见 | 未用 if/else 控制 | 确保同时只有一个可见 |
| 缩略图 ID | 始终保持 | 命中时置空 `''` 隐藏 |
| animateTo | 直接赋值 | 用 animateTo 闭包驱动 |
| modalTransition | DEFAULT(系统动画) | NONE(禁用,只保留共享元素) |
| 非 Image 组件 | 不加 follow | 加 `{ follow: true }` |
