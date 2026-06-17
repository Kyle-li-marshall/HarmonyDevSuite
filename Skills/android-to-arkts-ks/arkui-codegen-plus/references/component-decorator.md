# 组件子节点约束与装饰器规则

> **领域**：状态管理 + 组件基础 | **何时加载**：需要查询 V1/V2 装饰器对照、选择决策树、初始化规则或装饰器限制时

### C1. 原子组件无子节点

`Text`、`Image`、`Blank`、`TextInput`、`TextArea`、`Divider`、`Progress`、`Toggle`、`Rating`、`Slider` 等原子组件不接受子组件。

```ts
// ❌
Text('hello') {
  Image($r('app.media.icon'))
}

// ✅
Column() {
  Text('hello')
  Image($r('app.media.icon'))
}
```

### C2. 单子组件限制

`Button`、`Badge`、`MenuItem` 等只允许一个子组件。

```ts
// ❌
Button() {
  Text('OK')
  Image($r('app.media.icon'))
}

// ✅
Button() {
  Row() {
    Image($r('app.media.icon'))
    Text('OK')
  }
}
```

### C3. 特定子组件类型

```ts
// Tabs 只接受 TabContent 子组件
Tabs() {
  TabContent() { ... }.tabBar('Tab1')
  TabContent() { ... }.tabBar('Tab2')
}

// List 只接受 ListItem / ListItemGroup
List() {
  ListItem() { ... }
  ListItemGroup() { ... }
}

// Grid 只接受 GridItem
Grid() {
  GridItem() { ... }
}

// Swiper 直接接受子组件
Swiper() {
  Text('Page1')
  Text('Page2')
}
```

---

## 装饰器规则

### D1. 组件装饰器基本要求

`@Component`（V1）和 `@ComponentV2`（V2）共同约束：
- 必须修饰 `struct`（不能是 class）
- struct 必须包含 `build()` 方法
- 不能使用 `export default`，用 `export` 即可

```ts
// ❌（V1/V2 相同）
@Component  // 或 @ComponentV2
export default class MyView { ... }

// ✅ V1
@Component
export struct MyView {
  build() { ... }
}

// ✅ V2
@ComponentV2
export struct MyView {
  build() { ... }
}
```

### D2. V1/V2 装饰器对照表

根据 SKILL.md Part V 确定的版本，选择对应列的装饰器。**同一 struct 内只能使用同一版本的装饰器。**

| 用途 | V1（`@Component` struct 内） | V2（`@ComponentV2` struct 内） |
|---|---|---|
| 组件声明 | `@Component` | `@ComponentV2` |
| 组件内部状态 | `@State` | `@Local` |
| 父→子单向 | `@Prop` | `@Param` |
| 父↔子双向 | `@Link` | `@Param` + `@Event` |
| 深度观测类 | `@Observed` + `@ObjectLink` | `@ObservedV2` + `@Trace` |
| 属性追踪 | `@Track` | `@Trace` |
| 跨层注入/消费 | `@Provide` / `@Consume` | `@Provider` / `@Consumer` |
| 属性变化监听 | `@Watch` | `@Monitor` |
| 组件复用 | `@Reusable` | `@ReusableV2` |
| 列表渲染 | `ForEach` / `LazyForEach` + IDataSource | `Repeat` / `Repeat.virtualScroll()` |
| 双向绑定语法 | `$$` | `!!` |
| 全局状态 | `AppStorage` / `@StorageLink` / `@StorageProp` | `AppStorageV2.connect()` |
| 持久化 | `PersistentStorage` | `PersistenceV2.connect()` |
| 局部共享存储 | `@LocalStorageLink` / `@LocalStorageProp` | `@ObservedV2` 单例 + `@Local` |

**装饰器选择决策树**：

```
数据需要在哪里使用？
│
├─ 仅组件内部 → @Local
├─ 父→子单向 → @Param（可加@Require强制传入、@Once保留本地副本）
├─ 子→父双向 → @Param + @Event（$前缀命名）
├─ 跨多层组件 → @Provider/@Consumer（aliasName匹配）
└─ 全局共享
    ├─ 跨页面：AppStorageV2.connect() + @Local
    └─ 持久化：PersistenceV2.connect() + @Local
```

**按数据结构选择**：

| 数据结构 | V1方案 | V2方案 |
|---------|-------|-------|
| 简单类型 | @State/@Prop/@Link | @Local/@Param |
| 对象（第一层属性） | @State/@Prop/@Link | @Local/@Param |
| 嵌套对象 | @Observed/@ObjectLink | @ObservedV2 + @Trace |
| 数组 | @State | @Local |
| 二维数组/数组元素为对象 | @Observed包装 | @ObservedV2 + @Trace + @Type |

**常见状态管理问题**：

| 问题 | V1解决 | V2解决 |
|------|--------|--------|
| 修改嵌套属性不刷新 | @Observed/@ObjectLink或整体赋值 | @ObservedV2/@Trace |
| @Param无法修改 | @Event通知父组件，或@Param @Once保留本地副本 | 同 |
| 数组元素对象属性不刷新 | @Observed装饰元素类型 | @ObservedV2/@Trace + @Type |
| animateTo动画异常(V2) | — | `UIUtils.applySync(() => { this.value = 100 })` 后再 animateTo |

**混用边界（编译器强制，违反即编译错误）**：
- `@ComponentV2` struct 内不能出现任何 V1 装饰器 → 编译报错
- `@Component` struct 内不能出现任何 V2 装饰器 → 编译报错
- `@ObservedV2` class 中不能出现 `@State` / `@Track` → 编译报错
- V1→V2全局状态迁移对照和跨版本桥接API → 见 `references/state-management.md`

### D3. 状态装饰器互斥

一个属性只能有一个状态装饰器：

```ts
// ❌ V2
@Local @Param count: number = 0
// ✅ V2
@Local count: number = 0

// ❌ V1
@State @Prop count: number = 0
// ✅ V1
@State count: number = 0
```

### D4. 初始化规则

**V1 初始化规则**：

```ts
@State count: number = 0       // ✅ 必须本地初始化
@State count: number            // ❌ 不初始化编译报错

@Link count: number             // ✅ 禁止本地初始化（由父组件传入）
@Link count: number = 0         // ❌

@ObjectLink item: MyObservedClass  // ✅ 禁止本地初始化
```

**V2 初始化规则**：

```ts
@Local count: number = 0       // ✅ 必须本地初始化，禁止外部传入
@Local count: number            // ❌

@Param value: number = 0       // ✅ 有默认值
@Require @Param id: number     // ✅ 必传，无默认值

// @Param 禁止在组件内直接修改整个变量
// 但可修改 @ObservedV2/@Trace 装饰的嵌套属性
```

**@Param 对象类型的特殊行为**：

```ts
@ObservedV2
class User {
  @Trace name: string = '';
}

@ComponentV2
struct Child {
  @Param user: User = new User();
  
  onClick() {
    this.user = newUser;       // ❌ 禁止整体替换，编译报错
    this.user.name = 'Tom';    // ✅ 允许修改 @Trace 属性，同步到父组件
  }
}
```

**@Local 可观察的内置类型 API**（以下 API 调用会触发 UI 刷新）：

| 类型 | 可观察 API |
|---|---|
| Array | push, pop, shift, unshift, splice, copyWithin, fill, reverse, sort |
| Date | setFullYear, setMonth, setDate, setHours 等 |
| Map | set, clear, delete |
| Set | add, clear, delete |

> 注意：直接赋值新数组/Map/Set 也会触发刷新；但通过索引赋值 `arr[0] = x` 不触发，需用 splice 替代。

### D5. 属性变化监听

#### V1: @Watch

`@Watch` 必须配合状态装饰器（`@State`/`@Prop`/`@Link` 等）使用：

```ts
// ❌ @Watch 单独使用
@Watch('onCountChange') count: number = 0

// ✅ 配合 @State
@State @Watch('onCountChange') count: number = 0

onCountChange() {
  console.log(`count changed to ${this.count}`)
}
```

#### V2: @Monitor

监听的属性必须是状态变量（@Local / @Param / @Trace 装饰）。

```ts
// ✅ 在 @ComponentV2 中使用
@Local count: number = 0

@Monitor('count')
onCountChange(mon: IMonitor) {
  // 写法一：带泛型（推荐）
  const result = mon.value<number>();
  console.log(`${result?.before} → ${result?.now}`);
  // 写法二：不带泛型 + as 断言（工程常用）
  // const nowValue = mon.value()?.now as number;
}
```

**在 @ObservedV2 类中使用**：

```ts
@ObservedV2
class User {
  @Trace name: string = '';
  
  @Monitor('name')
  onNameChange(mon: IMonitor) {
    const result = mon.value<string>();
    console.log(`name: ${result?.before} → ${result?.now}`);
  }
}
```

**深层属性监听**：

```ts
@Monitor('inner.value')  // 支持嵌套属性路径
onInnerChange(mon: IMonitor) {
  console.log('inner.value changed');
}
```

**监听多个属性（必须传 path）**：

```ts
@Monitor('count', 'name')
onChange(mon: IMonitor) {
  mon.dirty.forEach((path: string) => {
    const result = mon.value<string | number>(path);
    console.log(`${path}: ${result?.before} → ${result?.now}`);
  });
}
```

**IMonitor API 常见错误（是 `now` 不是 `after`）**：

```ts
// ❌ 错误写法
let val = mon.value()?.after ?? ''           // 'after' 不存在
let val = mon.value<string>().after ?? ''    // IMonitorValue 没有 'after'

// ✅ 正确写法
let val = mon.value<string>()?.now ?? ''
let old = mon.value<string>()?.before ?? ''
```

**addMonitor / clearMonitor 约束**：
- 目标必须是 @ObservedV2 class 实例或 @ComponentV2 实例（错误码 130000）
- 回调必须是命名函数，不能是匿名函数（错误码 130002）

### D6. @Builder 限制

```ts
// ❌ 不能用箭头函数
@Builder renderItem = () => { ... }

// ❌ 不能 async
@Builder async renderItem() { ... }

// ✅
@Builder
renderItem() {
  Text('item')
}
```

### D7. @Styles 限制

- 无参数
- 只能使用通用属性和事件

```ts
// ❌
@Styles
cardStyle(radius: number) {
  .width('100%')
  .borderRadius(radius)
}

// ✅
@Styles
cardStyle() {
  .width('100%')
  .borderRadius(8)
}
```

### D8. @Extend 限制

- 必须指定目标组件
- 全局作用域（不能在 struct 内）
- 仅支持内置组件，支持带参数

```ts
// ✅ 全局作用域
@Extend(Text)
function textStyle() {
  .fontSize(16)
  .fontColor('#333')
}
```

### D9. @Builder vs @LocalBuilder

| | @Builder | @LocalBuilder |
|---|---|---|
| 参数传递 | 按引用（ByRef） | 按值拷贝（ByValue） |
| 修改参数 | 同步到调用方 | 不影响调用方 |
| 适用场景 | 双向绑定、响应式更新 | 纯展示性片段 |

```ts
// @Builder：修改 item 会触发调用方刷新
@Builder rowBuilder(item: Item) { Text(item.name) }

// @LocalBuilder：修改 item 不影响外部
@LocalBuilder localRow(item: Item) { Text(item.name) }
```

### D10. @Once——仅接收一次的 @Param

```ts
@Param @Once value: number = 0   // 父组件更新后不再同步

// 使用场景：组件初始化时接收配置，之后自行管理
```

### D11. @Event 命名与异步特性

**命名约定**：统一用 `$` 前缀，与 @Param 同名属性对应：

```ts
@Param value: number = 0
@Event $onValueChange: (v: number) => void = () => {}
```

**异步特性**：@Event 修改父组件立刻生效，但同步回子组件是异步的：

```ts
this.$onValueChange(20);
console.log(this.value);  // 仍是旧值，下次渲染前更新
```

### D12. @Provider / @Consumer 跨层级数据传递

```ts
// 祖先组件注入
@Provider('theme') theme: string = 'light'

// 后代组件消费（必须有本地默认值作为兜底）
@Consumer('theme') theme: string = 'dark'
```

**重名查找机制（就近原则）**：当多个祖先组件提供相同 alias 的 @Provider 时，@Consumer 查找最近的一个。alias 缺省时按属性名匹配。

---

## V2 装饰器使用限制速查

| 装饰器 | 使用位置 | 必须本地初始化 | 可外部传入 |
|---|---|---|---|
| @Local | @ComponentV2 | ✓ | ✗ |
| @Param | @ComponentV2 | 可选 | ✓ |
| @Event | @ComponentV2 | 可选（需默认值） | ✓ |
| @Provider | @ComponentV2 | ✓ | ✗ |
| @Consumer | @ComponentV2 | ✓（兜底值） | ✗ |
| @Monitor | @ComponentV2 或 @ObservedV2 class | — | — |
| @Computed | @ComponentV2 或 @ObservedV2 class（仅 getter） | — | — |
| @ObservedV2 | class | — | — |
| @Trace | @ObservedV2 class 属性 | — | — |
| @Once | @Param 属性（配合使用） | — | — |
| @ReusableV2 | @ComponentV2（配合使用） | — | — |
