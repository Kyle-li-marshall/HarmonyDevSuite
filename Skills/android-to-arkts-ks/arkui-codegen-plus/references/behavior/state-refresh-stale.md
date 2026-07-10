# 状态变更不刷新

> **领域**:行为效果 | **何时加载**:遇到修改了数据但 UI 不刷新,或嵌套对象/数组属性变化后界面不更新时

## 场景

修改了对象的属性、数组的元素,或子组件的数据,但 UI 没有相应更新。常见于嵌套对象属性修改、数组 push/splice 后不刷新、子组件状态不联动等。这是 ArkUI 最高频疑问。

---

## 机制(来源:官方 API + state-management-v1v2-scenario-development.md)

### 1. V1 状态观测深度限制

V1(`@Component`)的状态装饰器**只观测第一层**:
- `@State` 观测变量本身的赋值(`this.obj = newObj` → 刷新),但**不观测对象内部属性的变化**(`this.obj.name = 'new'` → 不刷新),除非 class 被 `@Observed` 装饰
- `@Observed` + `@ObjectLink` 配合可实现嵌套类属性观测,但**每一层都必须标注**
- 数组的 `push`/`splice` 等方法调用 → V1 的 `@State` 数组**可以观测到**(框架拦截了数组方法),但数组元素的属性变化**不可观测**

### 2. V2 状态观测机制

V2(`@ComponentV2`)用 `@ObservedV2` + `@Trace` 实现属性级精准观测:
- `@Trace` 装饰的属性,变化时精准触发 UI 刷新
- **每一层 class 都必须用 `@ObservedV2`**,被 `@Trace` 标注的属性才可观测
- V2 不需要 `@ObjectLink`,直接在 `@ComponentV2` 中引用 `@ObservedV2` class 的 `@Trace` 属性即可
- 外层 class **不需要**任何装饰器,只有内层需要 `@ObservedV2` + `@Trace`

### 3. @Param 禁止直接修改

V2 的 `@Param` 从父组件接收值,但**子组件不能直接修改 `@Param` 变量**(编译期报错)。必须通过 `@Event` 回调通知父组件修改。

### 4. 数组观测差异

| 操作 | V1 `@State` 数组 | V2 `@Trace` 数组 |
|---|---|---|
| `this.arr.push(item)` | ✅ 可观测(框架拦截方法) | ❌ 不可观测(需 @Trace) |
| `this.arr[i].name = 'new'` | ❌ 不可观测 | ✅ 可观测(若元素 class 有 @Trace) |
| `this.arr = newArr` | ✅ 可观测(整体赋值) | ✅ 可观测(若 @Trace) |

---

## 推断现象(从机制逻辑推导)

### 现象一:V1 修改对象属性不刷新

```typescript
@Component
struct Page {
  @State user: User = new User('张三')   // User 未被 @Observed 装饰

  build() {
    Column() {
      Text(this.user.name)
      Button('改名').onClick(() => {
        this.user.name = '李四'   // ❌ 修改对象属性
      })
    }
  }
}
```

**推导链:**
1. `@State` 只观测第一层 → `this.user = newObj` 可刷新,但 `this.user.name = '李四'` 不可观测
2. User class 未被 `@Observed` 装饰 → 属性变化不触发刷新
3. **真机现象:点击按钮后,Text 仍显示"张三",UI 不刷新**

### 现象二:V2 忘记给内层 class 加 @ObservedV2

```typescript
class Address {
  @Trace city: string = '北京'   // 有 @Trace 但 class 未加 @ObservedV2
}

@ObservedV2
class User {
  @Trace name: string = '张三'
  address: Address = new Address()
}

@ComponentV2
struct Page {
  @Local user: User = new User()

  build() {
    Column() {
      Text(this.user.address.city)
      Button('改城市').onClick(() => {
        this.user.address.city = '上海'   // ❌ Address 未加 @ObservedV2
      })
    }
  }
}
```

**推导链:**
1. User 加了 `@ObservedV2`,Address **没加** `@ObservedV2`
2. `@Trace` 只在 `@ObservedV2` class 内才生效
3. Address 的 `@Trace city` 实际上**不可观测** → 修改不触发刷新
4. **真机现象:点击"改城市"后,Text 仍显示"北京"**

### 现象三:V2 数组 push 后不刷新

```typescript
@ObservedV2
class Item {
  @Trace name: string = ''
}

@ComponentV2
struct Page {
  @Local items: Item[] = []

  build() {
    Column() {
      Repeat(this.items)
        .each((ri: RepeatItem<Item>) => { Text(ri.item.name) })
        .key((item: Item) => item.name)
      Button('添加').onClick(() => {
        this.items.push(new Item())   // ❌ V2 数组 push 不可观测
      })
    }
  }
}
```

**推导链:**
1. V2 中 `@Local items` 不是 `@Trace` → 数组本身的变更(push)不可观测
2. **真机现象:点击"添加"后,列表不增加新项**

### 现象四:V2 子组件直接修改 @Param

```typescript
@ComponentV2
struct ChildComp {
  @Param count: number = 0

  build() {
    Button(`count: ${this.count}`)
      .onClick(() => {
        this.count++   // ❌ 编译报错:@Param 禁止直接修改
      })
  }
}
```

**推导链:**
1. `@Param` 是只读入参 → 直接修改触发编译错误
2. **真机现象:编译失败,无法运行**

---

## 正确写法

### 场景一:V1 嵌套对象观测

```typescript
@Observed
class User {
  name: string = ''
  constructor(name: string) { this.name = name }
}

@Component
struct ChildView {
  @ObjectLink user: User    // 子组件用 @ObjectLink 接收

  build() {
    Text(this.user.name)
  }
}

@Component
struct Page {
  @State user: User = new User('张三')

  build() {
    Column() {
      ChildView({ user: this.user })   // 传给子组件
      Button('改名').onClick(() => {
        this.user.name = '李四'   // ✅ @Observed + @ObjectLink 可观测
      })
    }
  }
}
```

### 场景二:V2 嵌套对象观测(每层 @ObservedV2 + @Trace)

```typescript
@ObservedV2
class Address {
  @Trace city: string = '北京'    // ✅ class 加了 @ObservedV2
}

@ObservedV2
class User {
  @Trace name: string = '张三'
  @Trace address: Address = new Address()   // @Trace 引用类型
}

@ComponentV2
struct Page {
  @Local user: User = new User()

  build() {
    Column() {
      Text(this.user.address.city)
      Button('改城市').onClick(() => {
        this.user.address.city = '上海'   // ✅ 可观测
      })
    }
  }
}
```

> 注意:V2 中外层 class(如 `Order` 持有 `User`)不需要任何装饰器,只有内层需要 `@ObservedV2`。但中间层的引用属性需要 `@Trace`。

### 场景三:V2 数组刷新(整体赋值)

```typescript
@ComponentV2
struct Page {
  @Local items: Item[] = []

  build() {
    Column() {
      Repeat(this.items)
        .each((ri: RepeatItem<Item>) => { Text(ri.item.name) })
        .key((item: Item) => item.name)
      Button('添加').onClick(() => {
        // ✅ 整体赋值触发刷新(创建新数组)
        this.items = [...this.items, new Item()]
      })
    }
  }
}
```

### 场景四:V2 父子双向(@Param + @Event)

```typescript
@ComponentV2
struct ChildComp {
  @Param count: number = 0
  @Event $count: (val: number) => void = () => {}   // $ 前缀命名

  build() {
    Button(`count: ${this.count}`)
      .onClick(() => {
        this.$count(this.count + 1)   // ✅ 通过 @Event 通知父组件
      })
  }
}

@ComponentV2
struct Parent {
  @Local count: number = 0

  build() {
    ChildComp({ count: this.count, $count: (v: number) => { this.count = v } })
  }
}
```

或用 `!!` 双向绑定语法糖:

```typescript
ChildComp({ count: this.count!! })
```

---

## 决策树

```
修改了数据但 UI 不刷新?
│
├─ V1(@Component)
│   ├─ 修改对象属性(@State 的 obj.xxx) → 需要 @Observed + @ObjectLink
│   ├─ 数组 push/splice → @State 数组可观测(框架拦截)
│   ├─ 数组元素属性变化 → 需要 @Observed + @ObjectLink
│   └─ 整体赋值(this.obj = newObj / this.arr = newArr) → @State 可观测
│
├─ V2(@ComponentV2)
│   ├─ 修改 @Trace 属性 → 检查 class 是否加了 @ObservedV2(每层都要)
│   ├─ 中间层引用属性 → 检查中间层的引用属性是否加了 @Trace
│   ├─ 数组 push → 不可观测,改用整体赋值 this.items = [...this.items, newItem]
│   ├─ 数组元素属性变化 → 元素 class 需 @ObservedV2 + @Trace
│   └─ 子组件修改入参 → @Param 禁止直接改,用 @Event 回调
│
└─ @Monitor/@Watch 回调不触发 → 检查监听的属性是否是状态变量(@Local/@Trace 等)
```

---

## 速查清单

| 场景 | V1 做法 | V2 做法 |
|---|---|---|
| 对象属性修改 | `@Observed` + `@ObjectLink` | `@ObservedV2` + `@Trace`(每层) |
| 数组增删 | `@State` 可直接 push | 整体赋值 `this.items = [...]` |
| 数组元素属性 | `@Observed` + `@ObjectLink` | 元素 class `@ObservedV2` + `@Trace` |
| 子→父双向 | `@Link` | `@Param` + `@Event` 或 `!!` |
| 子组件改入参 | `@Link` 允许 | `@Param` 禁止,必须 `@Event` |
| 嵌套多层 | 每层 `@Observed` | 每层 `@ObservedV2` + `@Trace` |

> V1/V2 装饰器完整对照表见 `component-decorator.md` S2。
> 全局状态/持久化见 `state-management.md`。

---

## @Monitor/@Watch 无限循环

在状态变量变化监听回调(@Monitor/@Watch)中修改被监听的变量本身,导致监听再次触发→修改→触发→...无限循环。常见于计数器自增、限流重置、联动计算等。

### 机制(来源:官方 API + stability-performance.md K4)

#### 1. V2 @Monitor

```typescript
@Monitor('count')
onChange(mon: IMonitor) {
  // count 变化时触发
}
```

- 监听 `@Local`/`@Param`/`@Trace` 等状态变量
- 一次事件中多次变化,只以最终结果判断是否触发(合并触发)
- `IMonitorValue` 字段是 `now`(变化后值)和 `before`(变化前值),不是 `after`
- **在回调内修改被监听的变量 → 会再次触发监听**

#### 2. V1 @Watch

```typescript
@State @Watch('onChange') count: number = 0
onChange() {
  // count 变化时触发
}
```

- 监听 `@State` 等状态变量本身和第一层属性变化
- **在回调内修改被监听的变量 → 会再次触发监听**

#### 3. 循环触发机制

```
count 变化 → @Monitor/@Watch 触发 → 回调内修改 count → count 变化 → 再次触发 → ...
```

系统有**防死循环保护**(达到一定深度后停止),但仍然会导致:
- 性能卡顿(多次无效触发)
- 状态值非预期(被多次修改)
- 逻辑错误(不该执行的副作用多次执行)

### 推断现象(从机制逻辑推导)

#### 现象一:计数器自增无限循环

```typescript
@Local count: number = 0

@Monitor('count')
onCountChange(mon: IMonitor) {
  this.count++   // ❌ 修改被监听的变量
}
```

**推导链:**
1. 某事件改 count: 0→1 → @Monitor 触发
2. 回调内 count++ → 1→2 → count 又变了 → @Monitor 再次触发
3. 回调内 count++ → 2→3 → 再次触发 → ...
4. 系统防死循环保护介入,最终停止,但 count 已被自增多次
5. **真机现象:count 值远超预期,可能卡顿后停止**

#### 现象二:联动重置无限循环

```typescript
@State @Watch('onNameChange') name: string = ''

onNameChange() {
  if (this.name.length > 10) {
    this.name = this.name.substring(0, 10)   // ❌ 截断后重新赋值
  }
}
```

**推导链:**
1. 用户输入 11 个字符 → name 变化 → @Watch 触发
2. 回调内截断 name → name 变化(从 11 字符变 10 字符)→ @Watch 再次触发
3. 回调内检查 length <= 10 → 不截断 → 不再修改 → 循环停止
4. 虽然有条件守卫最终停止,但多触发了一次
5. **真机现象:多一次无效触发,轻微性能损耗**(如果条件写错则无限循环)

#### 现象三:IMonitorValue 字段名写错

```typescript
@Monitor('count')
onCountChange(mon: IMonitor) {
  const after = mon.before(0)?.after   // ❌ 字段名应该是 now
  // after 是 undefined → 逻辑错误
}
```

**推导链:**
1. `IMonitorValue` 的字段是 `now`(变化后)和 `before`(变化前)
2. 用 `.after` → undefined → 后续逻辑出错
3. **真机现象:监听回调逻辑异常,取不到变化后的值**

### 正确写法

#### 场景一:加条件守卫

```typescript
@Local count: number = 0

@Monitor('count')
onCountChange(mon: IMonitor) {
  if (this.count < 100) {    // ✅ 条件守卫:只在 < 100 时自增
    this.count++
  }
}
```

**效果:** count 自增到 100 后停止,不再触发。

#### 场景二:不在回调内修改被监听的变量

```typescript
@Local name: string = ''
@Local truncated: boolean = false   // ✅ 用独立变量标记

@Monitor('name')
onNameChange(mon: IMonitor) {
  if (this.name.length > 10 && !this.truncated) {
    this.truncated = true    // ✅ 标记已处理,不直接改 name
    this.name = this.name.substring(0, 10)
  }
  this.truncated = false     // 重置标记
}
```

#### 场景三:正确使用 IMonitorValue

```typescript
@Monitor('count')
onCountChange(mon: IMonitor) {
  const before = mon.before(0)?.value   // 变化前值
  const now = mon.before(0)?.now        // ✅ 变化后值(不是 after)
  console.info(`count: ${before} → ${now}`)
}
```

#### 场景四:用 @Computed 替代联动计算

```typescript
@Local width: number = 100
@Local height: number = 50

// ✅ 用 @Computed 自动计算,无需 @Monitor 联动
@Computed get area(): number {
  return this.width * this.height
}
```

> 注意:@Computed 不能与 `!!` 双向绑定连用。

### 决策树

```
需要在监听回调中修改状态变量吗?
│
├─ 是 → 必须加条件守卫(防止无限循环)
│   ├─ 自增/自减 → if (this.count < limit) { this.count++ }
│   ├─ 截断/重置 → 用独立标记变量,处理完重置
│   └─ 联动计算 → 改用 @Computed(自动缓存,无循环风险)
│
├─ 不需要 → 直接在回调中做副作用(日志/请求/埋点),安全
│
└─ 监听回调取变化值 → 用 mon.before(0)?.now(不是 after)
```

### 速查清单

| 检查项 | 常见错误 | 正确做法 |
|---|---|---|
| 回调内修改被监听变量 | 直接 `this.count++` | 加条件守卫 `if (count < limit)` |
| 联动计算 | @Monitor 内改另一个状态 | 用 @Computed 自动计算 |
| IMonitorValue 字段名 | `.after` | `.now`(变化后值) |
| @Computed + !! | 同时使用 | 不能同时使用(@Computed 不能双向绑定) |
| V1 @Watch 监听深度 | 期望监听深层属性 | @Watch 只监听第一层,深层用 @Observed+@ObjectLink |
