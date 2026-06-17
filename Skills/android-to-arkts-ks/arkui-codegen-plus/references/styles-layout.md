# 样式与布局

> **领域**：布局与样式 | **何时加载**：需要选择布局组件或查询通用/专属样式属性时

## 通用属性与样式

### H1. 尺寸与边距

```ts
Text('Content')
  .width(100)           // 数值(vp) 或 百分比字符串 '50%'
  .height(50)
  .minWidth(50)
  .maxWidth(200)
  .aspectRatio(1.5)     // 宽高比

  .padding(16)          // 四边相同
  .padding({ left: 10, right: 10, top: 5, bottom: 5 })  // 分别设置
  .margin(8)
  .margin({ left: 10, top: 5 })
```

### H2. 边框与背景

```ts
Text('Styled')
  .border({
    width: 1,
    color: '#E5E5E5',
    radius: 8,
    style: BorderStyle.Solid
  })
  .borderRadius(12)     // 单独设置圆角
  .backgroundColor('#F5F5F5')
  .backgroundImage($r('app.media.bg'))
  .backgroundBlurStyle(BlurStyle.COMPONENT_THIN)
  .shadow({ radius: 4, color: '#1A000000' })
```

### H3. 位置与变换

```ts
// 绝对定位（相对父容器左上角）
Text('Abs').position({ x: 100, y: 100 })

// 相对偏移（相对自身位置）
Text('Offset').offset({ x: 10, y: 10 })

// 变换
Text('Transform')
  .translate({ x: 10, y: 10 })
  .scale({ x: 1.5, y: 1.5 })
  .rotate({ angle: 45 })
```

### H4. 可见性与交互

```ts
Text('Visibility')
  .visibility(Visibility.Visible)   // 可见
  .visibility(Visibility.Hidden)    // 隐藏但占位
  .visibility(Visibility.None)      // 隐藏不占位

Button('Disabled').enabled(false)

// 扩大点击热区
Text('Small').responseRegion({ x: -10, y: -10, width: 70, height: 70 })
```

### H5. 动画属性

```ts
Text('Animate')
  .animation({
    duration: 300,
    curve: Curve.EaseInOut,
    delay: 0,
    iterations: 1,
    playMode: PlayMode.Normal
  })
```

### H6. 样式复用

```ts
// @Styles：无参数，只能用通用属性
@Styles
function cardStyle() {
  .width('100%')
  .padding(16)
  .borderRadius(8)
  .backgroundColor(Color.White)
  .shadow({ radius: 4, color: '#1A000000' })
}

Column() { Text('Card') }.cardStyle()

// @Extend：指定目标组件，全局作用域，支持参数
@Extend(Text)
function titleText() {
  .fontSize(20)
  .fontWeight(FontWeight.Bold)
  .fontColor('#333333')
  .maxLines(1)
  .textOverflow({ overflow: TextOverflow.Ellipsis })
}

Text('Title').titleText()

// AttributeModifier：动态属性
class PressModifier implements AttributeModifier<ButtonAttribute> {
  applyNormalAttribute(instance: ButtonAttribute): void {
    instance.backgroundColor('#007DFF')
  }
  applyPressedAttribute(instance: ButtonAttribute): void {
    instance.backgroundColor('#0057D9')
  }
}
Button('Dynamic').attributeModifier(new PressModifier())
```

---

## 布局选择与用法

### I1. 布局选择决策树

| 场景 | 推荐组件 | 说明 |
|------|---------|------|
| 水平/垂直排列 | Row / Column | 最常用，优先选择 |
| 需要换行/弹性伸缩 | Flex | 支持 wrap + flexGrow/Shrink |
| 层叠/遮罩/悬浮 | Stack | 后入栈在上层 |
| 复杂相对定位 | RelativeContainer | 减少嵌套层级 |
| 多设备响应式 | GridRow / GridCol | 断点自适应 |
| 长列表滚动 | List + Repeat.virtualScroll() | 大数据量必选 |
| 网格布局 | Grid + GridItem | 规则网格 |
| 瀑布流 | WaterFlow + FlowItem | 不等高项 |
| 标签页 | Tabs + TabContent | 标签导航 |

### I2. Row / Column

```ts
Row({ space: 10 }) {
  Text('Left')
  Blank()        // 填充空白，实现两端对齐
  Text('Right')
}
.width('100%')
.justifyContent(FlexAlign.SpaceBetween)
.alignItems(VerticalAlign.Center)

Column({ space: 8 }) {
  Text('Title').fontSize(18)
  Text('Subtitle').fontSize(14)
}
.alignItems(HorizontalAlign.Start)
```

**justifyContent 值**：Start | Center | End | SpaceBetween | SpaceAround | SpaceEvenly

**layoutWeight**：按比例分配空间
```ts
Row() {
  Column().layoutWeight(1).backgroundColor('#EEE')  // 1/3
  Column().layoutWeight(2).backgroundColor('#DDD')  // 2/3
}
```

### I3. Flex

```ts
Flex({ direction: FlexDirection.Row, wrap: FlexWrap.Wrap, justifyContent: FlexAlign.SpaceBetween }) {
  Text('A').width('45%').flexGrow(1)    // 拉伸填充剩余空间
  Text('B').width('45%').flexShrink(0)  // 不被压缩
}
```

| 属性 | 说明 |
|-----|------|
| flexGrow | 拉伸比例（分配剩余空间） |
| flexShrink | 压缩比例（空间不足时） |
| flexBasis | 基准尺寸 |
| alignSelf | 覆盖容器的 alignItems |

### I4. Stack

```ts
Stack({ alignContent: Alignment.BottomEnd }) {
  Image($r('app.media.cover')).width('100%').height(200)
  Text('Badge').fontSize(12).backgroundColor(Color.Red).padding(4)  // 右下角徽章
}
```

**alignContent 值**：TopStart | Top | TopEnd | Start | Center | End | BottomStart | Bottom | BottomEnd

### I5. 列表渲染

列表渲染语法和完整示例见 `references/rendering-practice.md` E2-E3 和生码模板。

概览：

| 版本 | 小/中列表 | 大列表 |
|------|----------|--------|
| V2 | `Repeat(...).each(...).key(...)` | `Repeat(...).each(...).key(...).virtualScroll()` |
| V1 | `ForEach(arr, itemBuilder, keyGen)` | `LazyForEach(dataSource, itemBuilder, keyGen)` |

列表性能优化（cachedCount、@ReusableV2）见 `references/stability-performance.md` K6。

#### V1 列表渲染（ForEach / LazyForEach）

| 用法 | 适用场景 | 说明 |
|-----|---------|------|
| `ForEach(arr, itemBuilder, keyGenerator)` | 小/中列表 | 全量渲染 |
| `LazyForEach(dataSource, itemBuilder, keyGenerator)` | 大列表 | 需实现 IDataSource 接口 |

```ts
// 小列表
Column() {
  ForEach(this.items, (item: Item) => {
    Text(item.name)
  }, (item: Item) => item.id)
}

// 大列表（需要 IDataSource 实现，见 rendering-practice.md V1 模板）
List() {
  LazyForEach(this.dataSource, (item: string) => {
    ListItem() { Text(item) }
  }, (item: string) => item)
}.cachedCount(5)
```
