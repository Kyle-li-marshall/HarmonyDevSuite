# UI 稳定性与性能防坑

> **领域**：性能与安全 | **何时加载**：需要排查性能问题、列表优化、组件复用或空指针/资源管理时

> 状态变量初始化规则和装饰器决策树见 `references/component-decorator.md` D2/D4，本文件仅聚焦性能与稳定性陷阱。

---

### K2. 空指针防护

```ts
Text(this.user?.name ?? 'Unknown')

if (this.data) {
  Text(this.data.title)
}
```

禁止直接访问可能为空的属性（可能崩溃）。

### K3. build() 禁止耗时操作

耗时计算移到生命周期或异步处理：
```ts
async aboutToAppear() {
  this.result = await this.heavyCalculation()
}
```

### K4. 属性监听防无限循环

**V2 @Monitor**：
```ts
@Monitor('count')
onChange(mon: IMonitor) {
  if (this.count < 100) { this.count++ }  // 必须加条件守卫，否则死循环
}
```

**V1 @Watch**：
```ts
@State @Watch('onChange') count: number = 0
onChange() { if (this.count < 100) { this.count++ } }
```

### K5. 资源释放

```ts
aboutToDisappear() {
  clearTimeout(this.timer)
  this.subscription?.unsubscribe()
  this.uiContext?.getOverlayManager()?.removeAllOverlays()
}
```

**注意：aboutToDisappear 中禁止 async/await，禁止修改 @Link 变量。最小化应用不触发 aboutToDisappear。**

### K6. 列表性能

**V2**：
```ts
List() {
  Repeat(this.dataList)
    .each((ri: RepeatItem<Item>) => {
      ListItem() { ItemView({ item: ri.item }) }
    })
    .key((item: Item) => item.id)
    .virtualScroll()
}.cachedCount(5)

@ReusableV2
@ComponentV2
struct ItemView {
  @Param item: Item = new Item()
  build() { /* ... */ }
}
```

**V1**：
```ts
List() {
  LazyForEach(this.dataSource, (item: Item) => {
    ListItem() { ItemView({ item: item }) }
  }, (item: Item) => item.id)
}.cachedCount(5)

@Reusable
@Component
struct ItemView {
  @State item: Item = new Item()
  aboutToReuse(params: Record<string, Object>): void {
    this.item = params['item'] as Item
  }
  build() { /* ... */ }
}
```

**禁止用 index 做 key**。列表渲染语法详见 `references/rendering-practice.md` E2-E3。

### K7. 状态装饰器选型（性能视角补充）

完整决策树见 `references/component-decorator.md` D2。此处仅补充性能视角：

| 关注点 | 建议 |
|-------|------|
| 减少不必要刷新 | 只@Trace需要观察的属性，不需要UI刷新的数据不加状态装饰器 |
| 大列表项组件 | 用 @ReusableV2 / @Reusable 复用，避免反复创建销毁 |
| 深度观测 | V2用@ObservedV2/@Trace，每一层class都必须标注，缺一不可 |
| 派生计算 | @Computed自动缓存，避免重复计算（不能与!!连用） |

### K8. 资源引用规范

```ts
Text($r('app.string.app_name'))
Image($r('app.media.icon'))
Text('').fontColor($r('app.color.primary'))
Image($rawfile('logo.png'))
SymbolGlyph($r('sys.symbol.checkmark'))
```

资源目录：
```
resources/
├── base/element/string.json    # 字符串
├── base/element/color.json     # 颜色
├── base/element/float.json     # 浮点数
├── base/media/                 # 图片图标
├── rawfile/                    # 原始文件
└── en_US/element/string.json   # 多语言
```

---

### K9. 列表性能(虚拟滚动/复用)

> 何时加载:写大数据量列表,或遇到快速滚动白屏、卡顿、内存暴涨时

列表数据量大(100+ 项),快速滚动时出现白屏闪烁、掉帧卡顿、内存占用持续增长。常见于商品列表、消息列表、瀑布流等。

#### 机制(来源:官方 API + stability-performance.md K6)

##### 1. 全量渲染 vs 虚拟滚动

| 渲染方式 | 机制 | 问题 |
|---|---|---|
| 全量渲染(Repeat/ForEach 不加 virtualScroll) | 一次性创建所有列表项组件 | 数据量大时卡顿、内存暴涨 |
| 虚拟滚动(virtualScroll / LazyForEach) | 只创建可见区域 + 缓存区的组件 | 性能好,但缓存区外白屏 |

##### 2. cachedCount 预渲染

`.cachedCount(number)` 设置预渲染项数,默认 0(不预渲染)。
- 值太小 → 快速滚动时缓存区外白屏
- 值太大 → 内存占用高(每项都预渲染)

##### 3. 组件复用(@ReusableV2 / @Reusable)

列表项组件用 `@ReusableV2`(V2)或 `@Reusable`(V1)装饰,滚动时复用组件实例,避免反复创建/销毁。

##### 4. key 生成器

`.key()` 或 ForEach 第三个参数提供唯一 key → 帮助系统判断哪些项可复用 → 减少 DOM 操作。

#### 推断现象(从机制逻辑推导)

##### 现象一:快速滚动白屏

```typescript
List() {
  Repeat(this.dataList)
    .each((ri) => { ListItem() { Text(ri.item.name) } })
    .key((item) => item.id)
    // 未加 .virtualScroll()
    // 未设 cachedCount
}
```

**推导链:**
1. 未加 virtualScroll → 全量渲染所有项 → 创建 1000 个 ListItem
2. 或加了 virtualScroll 但 cachedCount 默认 0 → 可见区域外不预渲染
3. 快速滚动 → 新区域来不及创建 → 白屏
4. **真机现象:快速滚动时白屏闪烁,停顿后才显示内容**

##### 现象二:内存持续增长

```typescript
List() {
  Repeat(this.bigDataList)   // 1000+ 项
    .each((ri) => {
      ListItem() {
        // 复杂组件,含图片
        Column() {
          Image(ri.item.url).width(100).height(100)
          Text(ri.item.title)
        }
      }
    })
    .key((item) => item.id)
    // 未用 @ReusableV2
}
```

**推导链:**
1. 未用组件复用 → 每个 ListItem 都是新创建的组件实例
2. 1000+ 项 × 复杂组件(含图片)→ 大量内存
3. 滚动时不销毁旧实例 → 内存持续增长
4. **真机现象:滚动越久内存越大,最终可能 OOM 崩溃**

##### 现象三:列表卡顿掉帧

```typescript
List() {
  Repeat(this.dataList)
    .each((ri) => {
      ListItem() {
        // build() 内做耗时计算
        Text(this.formatData(ri.item))   // ❌ 每次渲染都计算
      }
    })
}
```

**推导链:**
1. build() 内调用 formatData → 每次列表项渲染都执行计算
2. build() 应只描述 UI,不应包含耗时逻辑
3. 1000 项 × 每项计算 → 大量 CPU 开销 → 掉帧
4. **真机现象:滚动卡顿,帧率下降**

#### 正确写法

##### 场景一:V2 大列表(virtualScroll + cachedCount + @ReusableV2)

```typescript
@ReusableV2                          // ✅ 组件复用
@ComponentV2
struct ItemView {
  @Param item: Item = new Item()
  build() {
    Column() {
      Text(this.item.name)           // ✅ 直接用,不在 build 内计算
      Text(this.item.desc)
    }
  }
}

List() {
  Repeat(this.dataList)
    .each((ri: RepeatItem<Item>) => {
      ListItem() {
        ItemView({ item: ri.item })  // ✅ 复用组件
      }
    })
    .key((item: Item) => item.id)    // ✅ 唯一 key
    .virtualScroll()                 // ✅ 虚拟滚动
}
.cachedCount(5)                      // ✅ 预渲染 5 项
```

##### 场景二:V1 大列表(LazyForEach + @Reusable)

```typescript
@Reusable                            // ✅ 组件复用
@Component
struct ItemView {
  @State item: Item = new Item()
  aboutToReuse(params: Record<string, Object>): void {
    this.item = params['item'] as Item   // ✅ 复用时更新数据
  }
  build() { /* ... */ }
}

List() {
  LazyForEach(this.dataSource, (item: Item) => {
    ListItem() { ItemView({ item: item }) }
  }, (item: Item) => item.id)        // ✅ 唯一 key
}
.cachedCount(5)
```

##### 场景三:耗时计算移出 build()

```typescript
// ❌ build() 内计算
build() {
  Text(this.formatData(this.item))   // 每次渲染都计算
}

// ✅ 预计算
@Local formattedName: string = ''

aboutToAppear() {
  this.formattedName = this.formatData(this.item)   // 只算一次
}

build() {
  Text(this.formattedName)           // 直接用预计算结果
}
```

或用 @Computed(V2):
```typescript
@Computed get formattedName(): string {
  return this.formatData(this.item)   // 自动缓存,不重复计算
}
```

#### 决策树

```
列表数据量多大?
│
├─ < 20 项 → Repeat/ForEach 即可,无需虚拟滚动
│
├─ 20-100 项 → Repeat + cachedCount(5) 足够
│
├─ 100+ 项 → 必须用虚拟滚动
│   ├─ V2 → Repeat.virtualScroll() + cachedCount(5) + @ReusableV2
│   └─ V1 → LazyForEach + IDataSource + cachedCount(5) + @Reusable
│
├─ 列表项复杂(含图片/多组件)→ 必须用组件复用(@ReusableV2/@Reusable)
│
├─ build() 内有计算 → 移到 aboutToAppear 或用 @Computed
│
└─ 快速滚动白屏 → 增大 cachedCount(5-10)
```

#### 速查清单

| 检查项 | 默认值 | 常见建议 | 不改的后果 |
|---|---|---|---|
| `.virtualScroll()` | 不开启 | V2 大列表必开 | 全量渲染卡顿 |
| `LazyForEach` | — | V1 大列表必用 | 全量渲染卡顿 |
| `.cachedCount()` | 0 | 设 5-10 | 快速滚动白屏 |
| `@ReusableV2`/`@Reusable` | 不加 | 复杂列表项必加 | 内存持续增长 |
| `.key()` | index(默认) | 用唯一 id | 渲染错乱(见 rendering-stale.md) |
| build() 内计算 | — | 移到 aboutToAppear | 每次渲染都计算,卡顿 |

---

### K10. 资源泄漏(定时器/订阅/Overlay释放)

> 何时加载:写定时器/订阅/Overlay/动画等需要释放的资源,或遇到页面退出后资源未释放时

页面/组件销毁后,定时器仍在运行、事件订阅未取消、Overlay 未移除,导致内存泄漏、回调报错、重复执行。常见于轮播定时器、WebSocket 订阅、弹窗 Overlay 等。

#### 机制(来源:官方 API + stability-performance.md K5)

##### 1. aboutToDisappear 生命周期

组件销毁前触发 `aboutToDisappear()`,这是**释放资源的最后时机**。在此方法中:
- 清除定时器(clearTimeout/clearInterval)
- 取消事件订阅
- 移除 Overlay
- 断开 WebSocket 连接

##### 2. aboutToDisappear 禁止事项

| 禁止操作 | 原因 |
|---|---|
| `async`/`await` | 最小化应用不触发 aboutToDisappear,异步可能不执行 |
| 修改 `@Link` 变量 | 组件正在销毁,修改状态可能崩溃 |
| 耗时操作 | 阻塞销毁流程 |

##### 3. 最小化应用不触发

应用最小化(退到后台)时**不触发 aboutToDisappear**,组件仍在内存中。资源释放只在组件真正销毁时发生。

##### 4. 常见泄漏源

| 资源 | 创建方式 | 释放方式 |
|---|---|---|
| 定时器 | `setTimeout`/`setInterval` | `clearTimeout`/`clearInterval` |
| 事件订阅 | `xxx.on('event', cb)` | `xxx.off('event', cb)` |
| Overlay | `getOverlayManager().addComponentContent()` | `removeAllOverlays()` 或 `removeComponentContent()` |
| 动画 | `animateTo` iterations:-1 | `animateTo({ duration: 0 })` 归位 |
| WebSocket | `new WebSocket()` + `connect()` | `ws.close()` |
| 文件监听 | `fs.watch()` | `watcher.stop()` |

#### 推断现象(从机制逻辑推导)

##### 现象一:定时器泄漏(页面退出后仍执行)

```typescript
@Component
struct Carousel {
  build() { /* ... */ }

  aboutToAppear() {
    this.timer = setInterval(() => {
      this.currentIndex++   // 修改已销毁组件的状态
    }, 3000)
  }
  // ❌ 未在 aboutToDisappear 清除定时器
}
```

**推导链:**
1. 组件创建 → aboutToAppear → 启动 setInterval
2. 用户离开页面 → 组件销毁 → 但定时器仍在运行
3. 定时器回调修改已销毁组件的状态 → 报错或内存泄漏
4. **真机现象:页面退出后控制台报错,内存持续增长**

##### 现象二:Overlay 泄漏(弹窗不消失)

```typescript
@Component
struct Page {
  build() {
    Button('弹窗').onClick(() => {
      this.getUIContext().getOverlayManager()
        .addComponentContent(this.dialogContent)
    })
  }
  // ❌ 未在 aboutToDisappear 移除 Overlay
}
```

**推导链:**
1. 点击 → 添加 Overlay 到 OverlayManager
2. 用户离开页面 → 组件销毁 → Overlay 仍在 OverlayManager 中
3. Overlay 引用已销毁组件 → 回调可能崩溃
4. **真机现象:页面退出后弹窗仍在屏幕上,或下次进入出现幽灵弹窗**

##### 现象三:aboutToDisappear 用 async 导致不执行

```typescript
async aboutToDisappear() {   // ❌ async
  await this.saveData()      // 异步操作
  clearTimeout(this.timer)
}
```

**推导链:**
1. aboutToDisappear 标记 async → 返回 Promise
2. 最小化应用不触发 aboutToDisappear → 异步代码不执行
3. clearTimeout 可能不执行 → 定时器泄漏
4. **真机现象:最小化后定时器仍运行,资源未释放**

##### 现象四:无限循环动画未停止

```typescript
animateTo({ duration: 1000, iterations: -1 }, () => {
  this.scale = 2
})
// ❌ 组件销毁时未停止动画
```

**推导链:**
1. iterations: -1 → 无限循环
2. 组件销毁 → 动画引用已销毁组件的属性 → 可能报错或持续占用资源
3. **真机现象:组件销毁后动画仍运行,资源泄漏**

#### 正确写法

##### 场景一:定时器释放

```typescript
@Component
struct Carousel {
  private timer: number = -1

  aboutToAppear() {
    this.timer = setInterval(() => {
      this.currentIndex++
    }, 3000)
  }

  aboutToDisappear() {
    clearInterval(this.timer)          // ✅ 清除定时器
  }

  build() { /* ... */ }
}
```

##### 场景二:Overlay 释放

```typescript
@Component
struct Page {
  private dialogContent?: ComponentContent

  aboutToDisappear() {
    this.getUIContext()?.getOverlayManager()?.removeAllOverlays()   // ✅ 移除所有 Overlay
    // 或精确移除: removeComponentContent(this.dialogContent)
  }

  build() { /* ... */ }
}
```

##### 场景三:动画停止

```typescript
@Component
struct AnimComponent {
  @Local scale: number = 1

  startAnim() {
    animateTo({ duration: 1000, iterations: -1 }, () => {
      this.scale = 2
    })
  }

  aboutToDisappear() {
    animateTo({ duration: 0 }, () => {   // ✅ duration: 0 停止无限循环
      this.scale = 1
    })
  }

  build() { /* ... */ }
}
```

##### 场景四:事件订阅取消

```typescript
@Component
struct Page {
  private handler = (data: string) => { /* 处理 */ }

  aboutToAppear() {
    this.emitter.on('event', this.handler)
  }

  aboutToDisappear() {
    this.emitter.off('event', this.handler)   // ✅ 取消订阅(传同一引用)
  }

  build() { /* ... */ }
}
```

> 注意: `off` 必须传**同一回调引用**,不能用匿名函数(每次创建新引用)。

#### 决策树

```
组件有需要释放的资源吗?
│
├─ 定时器 → aboutToDisappear 中 clearTimeout/clearInterval
├─ 事件订阅 → off(传同一回调引用)
├─ Overlay → removeAllOverlays 或 removeComponentContent
├─ 无限循环动画 → animateTo({ duration: 0 }) 归位
├─ WebSocket → ws.close()
│
├─ aboutToDisappear 内禁止
│   ├─ ❌ async/await
│   ├─ ❌ 修改 @Link
│   └─ ❌ 耗时操作
│
└─ 最小化应用不触发 aboutToDisappear → 不要依赖它做关键保存
    └─ 关键数据保存用 UIAbility 的 onBackground/onForeground
```

#### 速查清单

| 资源 | 创建 | 释放 | 不释放的后果 |
|---|---|---|---|
| 定时器 | setInterval/setTimeout | clearInterval/clearTimeout | 持续运行,修改已销毁组件状态 |
| 事件订阅 | emitter.on | emitter.off(同一引用) | 持续接收事件,内存泄漏 |
| Overlay | addComponentContent | removeAllOverlays | 幽灵弹窗,引用已销毁组件 |
| 无限动画 | animateTo iterations:-1 | animateTo duration:0 | 动画引用已销毁属性 |
| WebSocket | new + connect | ws.close() | 连接持续占用 |