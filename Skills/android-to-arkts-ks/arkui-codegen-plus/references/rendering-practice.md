# 渲染控制语法与最佳实践

> **领域**：渲染控制 | **何时加载**：需要渲染语法详情、@Computed 用法、!! 双向绑定或 V1/V2 生码模板时

### E1. 条件渲染用 if/else

```ts
build() {
  Column() {
    if (this.isLoading) {
      LoadingProgress()
    } else if (this.hasError) {
      Text('Error')
    } else {
      this.contentBuilder()
    }
  }
}
```

### E2. 列表渲染必须提供 key

**V2 — Repeat 必须提供 .key()**：

```ts
// ❌ 缺少 key
Repeat(this.list)
  .each((ri: RepeatItem<ItemType>) => { Text(ri.item.name) })

// ✅ 提供唯一 key
Repeat(this.list)
  .each((ri: RepeatItem<ItemType>) => { Text(ri.item.name) })
  .key((item: ItemType) => item.id.toString())
```

**V1 — ForEach 必须提供 keyGenerator（第三个参数）**：

```ts
// ❌ 缺少 keyGenerator
ForEach(this.list, (item: ItemType) => { Text(item.name) })

// ✅ 提供唯一 key
ForEach(this.list, (item: ItemType) => {
  Text(item.name)
}, (item: ItemType) => item.id.toString())
```

### E3. 大数据量列表

**V2 — Repeat.virtualScroll()**：无需实现 IDataSource。

```ts
List() {
  Repeat(this.dataList)
    .each((ri: RepeatItem<ItemType>) => {
      ListItem() { Text(ri.item.name) }
    })
    .key((item: ItemType) => item.id.toString())
    .virtualScroll()
}
```

**V1 — LazyForEach**：仅限 `List`/`Grid`/`Swiper`/`WaterFlow`，需实现 `IDataSource` 接口。

```ts
List() {
  LazyForEach(this.dataSource, (item: ItemType) => {
    ListItem() { Text(item.name) }
  }, (item: ItemType) => item.id.toString())
}
```

---

## 最佳实践

### F1. 复杂 UI 拆分子组件

超过 50 行的 build() 应拆分为子组件（V1: `@Component` / V2: `@ComponentV2`）或 `@Builder`。

### F2. @Builder 复用重复片段

```ts
@Builder
itemRow(icon: Resource, title: string) {
  Row() {
    Image(icon).width(24).height(24)
    Text(title).margin({ left: 8 })
  }
  .height(48)
  .padding({ left: 16, right: 16 })
}
```

### F3. 状态装饰器最小化

**V2**：
- 组件内部私有状态：`@Local`
- 父→子单向：`@Param`
- 父↔子双向：`@Param` + `@Event`
- 跨层级：`@Provider` / `@Consumer`

**V1**：
- 组件内部私有状态：`@State`
- 父→子单向：`@Prop`
- 父↔子双向：`@Link`
- 跨层级：`@Provide` / `@Consume`

不需要 UI 刷新的数据不加状态装饰器（V1/V2 相同）。

### F4. 大列表性能

**V2**：

```ts
List() {
  Repeat(this.dataList)
    .each((ri: RepeatItem<ItemType>) => { ListItem() { ... } })
    .key((item: ItemType) => item.id.toString())
    .virtualScroll()
}.cachedCount(5)
```

**V1**：

```ts
List() {
  LazyForEach(this.dataSource, (item: ItemType) => {
    ListItem() { ... }
  }, (item: ItemType) => item.id.toString())
}.cachedCount(5)
```

### F5. 组件复用

**V2** — `@ReusableV2`：

```ts
@ReusableV2
@ComponentV2
struct ListItemView {
  @Param item: ItemType = new ItemType()
  build() { ... }
}
```

**V1** — `@Reusable` + `aboutToReuse`：

```ts
@Reusable
@Component
struct ListItemView {
  @State item: ItemType = new ItemType()

  aboutToReuse(params: Record<string, Object>): void {
    this.item = params['item'] as ItemType
  }

  build() { ... }
}
```

### F6. 避免在 build() 中计算

```ts
// ❌ build() 中做计算（且声明变量违规）
build() {
  let total = this.items.reduce((sum, item) => sum + item.price, 0)
  Text(`Total: ${total}`)
}

// ✅ V2: 用 @Computed
@ComponentV2
struct MyView {
  @Local items: ItemType[] = []

  @Computed
  get total(): number {
    return this.items.reduce((sum, item) => sum + item.price, 0)
  }

  build() {
    Text(`Total: ${this.total}`)
  }
}

// ✅ V1: 在 aboutToAppear / 事件回调中预计算
@Component
struct MyView {
  @State items: ItemType[] = []
  @State total: number = 0

  aboutToAppear() {
    this.total = this.items.reduce((sum, item) => sum + item.price, 0)
  }

  build() {
    Text(`Total: ${this.total}`)
  }
}
```

**@Computed 完整规则（V2 专属）**：
- 只能装饰 getter（不能是普通方法）
- 禁止在 getter 内修改依赖变量（防循环）
- **不能与 `!!` 双向绑定连用**
- 可在 @ObservedV2 class 中使用（不限于 @ComponentV2）
- 支持链式计算：`A → @Computed B → @Computed C`，A 变化时 B、C 依次重新计算

### F7. `!!` 双向绑定（替代 V1 的 `$$`）

```ts
@Local inputText: string = '';
@Local sliderValue: number = 50;

// TextInput 双向绑定
TextInput({ text: !!this.inputText })

// Slider 双向绑定
Slider({ value: !!this.sliderValue, min: 0, max: 100 })
```

**规则**：
- `!!` 只能用于 `@Local` 或 `@Param` 装饰的变量
- 不能与 `@Computed` 连用
- 替代 V1 的 `$$` 语法，功能等价

### `!!` 双向绑定组件属性兼容性表

`!!` 并非在所有组件属性上都可用。以下列出实测兼容性（来自编译器报错验证）：

| 组件属性 | `!!` 实际返回类型 | 属性期望类型 | 兼容？ | 正确做法 |
|---------|-----------------|------------|:-----:|---------|
| **TextInput.text** | boolean | ResourceStr | ❌ | `TextInput({ text: this.inputText }).onChange((v) => { this.inputText = v })` |
| **TextArea.text** | boolean | ResourceStr | ❌ | `TextArea({ text: this.noteText }).onChange((v) => { this.noteText = v })` |
| **Rating.rating** | boolean | number | ❌ | `Rating({ rating: this.ratingValue }).onChange((v) => { this.ratingValue = v })` |
| **Slider.value** | number | number | ✅ | `Slider({ value: !!this.sliderValue, min: 0, max: 100 })` |
| **Toggle.isOn** | boolean | boolean | ✅ | `Toggle({ type: ToggleType.Switch, isOn: !!this.isOn })` |

> **核心规则**：`!!` 对 **number→number**（如 Slider.value）和 **boolean→boolean**（如 Toggle.isOn）兼容；对 **string→ResourceStr**（TextInput/TextArea）和 **number→boolean→number**（Rating）不兼容。遇到不兼容场景，改用 `onChange` 回调手动同步。

---

## 生码模板（V2）

> 以下模板用于 `arkui_version = "v2"` 场景。V1 模板见本文件末尾。

### 基础 @ComponentV2

```ts
@ComponentV2
export struct MyComponent {
  @Param title: string = ''

  build() {
    Column() {
      Text(this.title)
        .fontSize(16)
    }
    .width('100%')
  }
}
```

### @Entry 页面

```ts
@Entry
@ComponentV2
struct MyPage {
  @Local message: string = 'Hello'

  build() {
    Column() {
      Text(this.message)
        .fontSize(20)
    }
    .width('100%')
    .height('100%')
  }
}
```

### @CustomDialog

```ts
@CustomDialog
struct MyDialog {
  controller: CustomDialogController = new CustomDialogController({ builder: MyDialog() })
  onConfirm: () => void = () => {}

  build() {
    Column() {
      Text('Title').fontSize(18)
      Row() {
        Button('Cancel')
          .onClick(() => this.controller.close())
        Button('Confirm')
          .onClick(() => {
            this.onConfirm()
            this.controller.close()
          })
      }
      .justifyContent(FlexAlign.SpaceAround)
      .width('100%')
    }
    .padding(24)
  }
}
```

### @ComponentV2

```ts
@ComponentV2
export struct MyV2Component {
  @Param title: string = ''
  @Local count: number = 0
  @Event $onCountChange: (count: number) => void = () => {}

  @Computed
  get displayText(): string {
    return `${this.title}: ${this.count}`
  }

  build() {
    Column() {
      Text(this.displayText)
      Button('+1')
        .onClick(() => {
          this.count++
          this.$onCountChange(this.count)
        })
    }
  }
}
```

### @ObservedV2 class（数据模型 + @Computed + @Monitor）

```ts
@ObservedV2
class UserModel {
  @Trace name: string = '';
  @Trace age: number = 0;

  @Computed
  get displayName(): string {
    return `${this.name}(${this.age})`;
  }

  @Monitor('name')
  onNameChange(mon: IMonitor) {
    const result = mon.value<string>();
    console.log(`name: ${result?.before} → ${result?.now}`);
  }
}
```

---

## 生码模板（V1）

> 以下模板用于 `arkui_version = "v1"` 场景。

### 基础 @Component（V1）

```ts
@Component
export struct MyComponent {
  @Prop title: string = ''

  build() {
    Column() {
      Text(this.title)
        .fontSize(16)
    }
    .width('100%')
  }
}
```

### @Entry 页面（V1）

```ts
@Entry
@Component
struct MyPage {
  @State message: string = 'Hello'
  @State items: ItemType[] = []

  build() {
    Column() {
      Text(this.message)
        .fontSize(20)
      ForEach(this.items, (item: ItemType) => {
        Text(item.name)
      }, (item: ItemType) => item.id)
    }
    .width('100%')
    .height('100%')
  }
}
```

### LazyForEach + IDataSource 大列表（V1）

```ts
class MyDataSource implements IDataSource {
  private data: string[] = []
  private listeners: DataChangeListener[] = []

  totalCount(): number { return this.data.length }
  getData(index: number): string { return this.data[index] }
  registerDataChangeListener(listener: DataChangeListener): void {
    this.listeners.push(listener)
  }
  unregisterDataChangeListener(listener: DataChangeListener): void {
    const idx = this.listeners.indexOf(listener)
    if (idx >= 0) { this.listeners.splice(idx, 1) }
  }
}

@Component
struct ListPage {
  private dataSource: MyDataSource = new MyDataSource()

  build() {
    List() {
      LazyForEach(this.dataSource, (item: string) => {
        ListItem() { Text(item) }
      }, (item: string) => item)
    }
    .cachedCount(5)
  }
}
```

### @Observed class + @ObjectLink（V1 深度观测）

```ts
@Observed
class UserModel {
  name: string = ''
  age: number = 0
}

@Component
struct UserCard {
  @ObjectLink user: UserModel

  build() {
    Column() {
      Text(this.user.name)
      Text(`${this.user.age}`)
    }
  }
}
```

### @Reusable 可复用组件（V1）

```ts
@Reusable
@Component
struct ListItemView {
  @State item: ItemType = new ItemType()

  aboutToReuse(params: Record<string, Object>): void {
    this.item = params['item'] as ItemType
  }

  build() { /* ... */ }
}
```
