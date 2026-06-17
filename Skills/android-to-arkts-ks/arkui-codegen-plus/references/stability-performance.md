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