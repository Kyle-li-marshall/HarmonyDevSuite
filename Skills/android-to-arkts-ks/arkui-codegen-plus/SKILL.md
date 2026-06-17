---
name: arkui-codegen-plus
autoTrigger: true
description: |
  ArkUI 声明式 UI 编程的方法库——提供能力全景认知、选型决策树和编译器约束规则。
  自动触发：生成组件、写页面、ArkUI、build、@Component、@ComponentV2、@Entry、
  @Builder、@Styles、@Extend、@State/@Prop/@Link、@Local/@Param/@Event、@Monitor、
  @Computed、鸿蒙、HarmonyOS、ets文件、AppStorageV2、PersistenceV2、
  Navigation路由、V1/V2桥接、ArkTS语法差异查询。
---

# ArkUI/ArkTS 代码生成方法库

生成或修改 ArkTS UI 代码时，**必须**遵守以下编译器约束。本文件为方法引导与精炼规则清单；详细示例和完整参考拆分到 references/ 子目录按需加载。

## ArkUI 能力全景

ArkUI 是声明式 UI 框架，核心范式为 **UI = f(State)**——界面是状态的函数，状态变化自动驱动 UI 刷新。主要能力领域：

| 领域 | 核心机制 | 选型要点 | 参考文档 |
|------|---------|---------|---------|
| **组件模型** | `@Component`/`@ComponentV2` + `struct` + `build()` | 声明式描述 UI 层次结构 | `component-decorator.md` |
| **状态管理** | V1(`@State`/`@Prop`/`@Link`) vs V2(`@Local`/`@Param`/`@Event`) | V2 新代码默认；V1 兼容存量 | `state-management.md` |
| **布局系统** | Row/Column/Stack/Flex/List/Grid/WaterFlow | 按排列方向和数据量选容器 | `styles-layout.md` |
| **渲染控制** | if/else + Repeat/ForEach + LazyForEach/virtualScroll | 小列表 ForEach；大列表 virtualScroll | `rendering-practice.md` |
| **样式系统** | 链式属性 / @Styles(通用) / @Extend(组件专属) | 复用样式避免重复 | `styles-layout.md` |
| **导航路由** | Navigation + NavPathStack | 单栏/分栏自适应，禁止多 UIAbility | `navigation-routing.md` |
| **生命周期** | UIAbility → 页面 → 组件 → NavDestination 四层 | 按层级选择对应回调 | `lifecycle-events.md` |
| **并发** | TaskPool(常规耗时) vs Worker(>3min/持久化) | 耗时类型决定方案 | `concurrency-patterns.md` |
| **架构模式** | MVVM (Model → ViewModel → View) | 数据与 UI 分层解耦 | `mvvm-architecture.md` |
| **性能与安全** | virtualScroll / @ReusableV2 / cachedCount / 资源释放 | 大列表场景必须虚拟滚动 | `stability-performance.md` |

## 按需加载参考文件

| 场景 | 能力领域 | 参考文件 | 内容 |
|------|---------|---------|------|
| build() 报错或需要写法示例 | 组件基础 | `references/build-rules.md` | 禁止项速查 + Repeat/ForEach/if/@Builder 关键写法 |
| 装饰器使用、V1/V2 对照、决策树、迁移、@Monitor/@Once/@Event | 状态管理 | `references/component-decorator.md` | V1/V2对照表、选择决策树、初始化规则、混用边界、V2限制速查 |
| 渲染控制、@Computed 规则、!! 双向绑定、!!组件兼容性、生码模板 | 渲染控制 | `references/rendering-practice.md` | 渲染语法 + !!兼容性表 + V1/V2 生码完整模板 |
| 查询组件能力概览、构造器签名陷阱、属性不存在、枚举值易错 | 组件基础 | `references/component-reference.md` | 组件选择决策 + 构造器陷阱 + 属性不存在速查 + 枚举值易错表 |
| 布局选择或样式属性 | 布局与样式 | `references/styles-layout.md` | 布局决策树 + 通用属性 + @Styles/@Extend |
| ArkTS 编译禁止项或 TS→ArkTS 行为差异 | 语言约束 | `references/arkts-language.md` | 行为差异 + Sendable 约束 |
| 性能/稳定性防坑、列表性能、组件复用 | 性能与安全 | `references/stability-performance.md` | 空指针/循环/资源释放/列表性能/资源引用 |
| 全局状态、持久化、V1/V2桥接、状态分层 | 状态管理 | `references/state-management.md` | AppStorageV2/PersistenceV2/LocalStorage/V1迁移/混用桥接 |
| 导航路由、NavPathStack、路由表配置、param ArkTS约束 | 导航路由 | `references/navigation-routing.md` | Navigation操作速查、路由表、跨包导航、Tabs、param对象字面量约束 |
| MVVM架构、目录结构、ViewModel模式 | 架构模式 | `references/mvvm-architecture.md` | 目录规范、Model/View/ViewModel模板、命名约定 |
| 生命周期事件（UIAbility/页面/组件/NavDestination） | 生命周期 | `references/lifecycle-events.md` | 三层生命周期对照、V2装饰器、组件冻结 |
| 并发编程（TaskPool/Worker/Sendable） | 并发 | `references/concurrency-patterns.md` | TaskPool vs Worker决策、@Concurrent规则、@Sendable |

> **规则**：遇到上述场景时，Read 对应的参考文件获取详细信息。简单场景下本文件中的精炼规则清单已足够。

---

## 生码方法论与执行清单

ArkUI 声明式 UI 的生码核心流程：**确定版本 → 选择数据流方向 → 选择布局结构 → 声明式描述 UI → 自检约束**。每一步都是对 "UI = f(State)" 模型的具象化。

生成或修改 ArkUI 代码时，按以下步骤顺序执行：

1. **版本判断**（Part V）→ V2 是新代码默认选择，状态管理更简洁；V1 用于兼容存量代码
2. **装饰器选型** → 根据"数据在哪里使用"选择 @Local/@Param/@Event 等（见 S2 决策树）
3. **布局选型** → 根据排列方向和数据类型选择 Row/Column/List/Grid 等（见 `references/styles-layout.md` I1 决策树）
4. **声明式写 build()** → build() 只描述 UI 长什么样，不包含计算逻辑；遵守 S1 各项禁止项
5. **坑点自检** → 检查 S5 高频坑 + S6 禁止项是否违反
6. **混用检查** → 确认 struct 内无跨版本装饰器混用

---

## Part V: 版本判断（生码前必须执行）

ArkUI 有 V1 和 V2 两套状态管理体系，**同一 struct 内绝对禁止混用**。生成或修改代码前，必须先确定目标版本：

**判断流程（按优先级依次检查，命中即停止）：**

1. **目标文件已存在** → 读文件头部，检测 `@ComponentV2` 或 `@Component` → 锁定版本
2. **同目录有其他 .ets 文件** → 检测邻近文件的装饰器 → 跟随已有版本
3. **处于 harmony-legacy-dev 流水线** → 读 `repo_context.md` 中「ArkUI 状态管理版本」字段
4. **用户提供了含装饰器的代码片段** → 按代码片段中的装饰器确定
5. **以上均无信号** → 默认使用 V2

确定后所有生码均以此版本为准。V1 使用 `@Component/@State/@Prop/@Link/@Watch` 等，V2 使用 `@ComponentV2/@Local/@Param/@Event/@Monitor` 等，完整对照见 S2。

**防混用强制检查（生码后执行）：**
- `@ComponentV2` struct 内出现任何 V1 装饰器 → 编译错误
- `@Component` struct 内出现任何 V2 装饰器 → 编译错误
- 跨版本 struct 之间传值 → 必须调用桥接 API（见 `references/state-management.md`）

---

## S1 组件基础

声明式 UI 的基石：定义组件结构、约束 build() 语法、控制子节点关系。

### 组件声明

- **D1** `@ComponentV2` / `@Component` 必须修饰 struct（非 class），struct 必须含 build()，禁止 export default

### build() 方法体限制（最高频）

build() 内只允许 **UI 描述语句**（组件声明 + 链式属性/事件 + 条件/循环渲染）。

- **A1** 禁止声明局部变量 — 提升到类属性或 `aboutToAppear` 预计算；简单表达式可直接内联
- **A2** 禁止 console.log — 移到生命周期或事件回调
- **A3** 禁止 switch — 用 if/else if 替代
- **A4** 禁止 for/while 循环 — 用 Repeat / Repeat.virtualScroll() 替代
- **A5** 禁止调用普通函数 — 用 @Builder 装饰的方法替代
- **A6** 禁止赋值状态变量 — 放到事件回调（如 onClick）
- **A7** 禁止 return / async / await — 用 if 条件包裹 UI
- **A8** 禁止本地作用域块 `{}` — 直接写组件

### build() 结构要求

- **B1** 只能有一个根组件
- **B2** @Entry 组件的根必须是容器组件（Column/Row/Stack 等，不能是 Text/Image）
- **B3** Repeat 不能作为根组件 — 必须包裹在 List/Column 等容器中

### 组件子节点约束

- **C1** 原子组件无子节点 — Text/Image/Blank/TextInput/TextArea/Divider/Progress/Toggle/Rating/Slider
- **C2** 单子组件限制 — Button/Badge/MenuItem 只允许一个子组件，多内容需包裹 Row/Column
- **C3** 特定子组件类型 — Tabs→TabContent, List→ListItem/ListItemGroup, Grid→GridItem

> 详细示例见 `references/build-rules.md`（A/B）、`references/component-decorator.md`（C/D1）。

---

## S2 状态管理

"UI = f(State)"的核心：数据向哪个方向流动，就选对应方向的装饰器。V2 为默认选项。

### 装饰器选型决策树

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

### V1/V2 装饰器对照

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

### 装饰器核心规则

- **D3** 一个属性只能有一个状态装饰器
- **D4** @Local 必须本地初始化且禁止外部传入；@Param 可本地初始化也可外部传入
- **D5** @Monitor 监听的属性必须是状态变量；IMonitorValue 字段是 `now`（不是 `after`）
- **D10** @Once 与 @Param 连用 — 父组件更新后不再同步，用于"初始化一次"场景
- **D11** @Event 统一 `$` 前缀命名（如 `$onChange`）— 异步：调用后本轮 @Param 仍为旧值
- **D12** @Provider/@Consumer 就近匹配，Consumer 必须有本地默认值兜底
- **F7** `!!` 双向绑定替代 V1 的 `$$`（仅限 @Local/@Param，禁止与 @Computed 连用）

> 完整对照表、选择决策树、初始化规则、混用边界见 `references/component-decorator.md` D2-D5/D10-D12。
> 全局状态、持久化、V1/V2 桥接见 `references/state-management.md`。

---

## S3 布局与样式

UI 的视觉呈现：选择正确的容器组件组合，复用样式避免重复。

### 布局选择决策

| 场景 | 推荐组件 |
|------|---------|
| 水平/垂直排列 | Row / Column |
| 层叠/遮罩/悬浮 | Stack |
| 需要换行/弹性伸缩 | Flex |
| 长列表滚动 | List + Repeat.virtualScroll() |
| 网格布局 | Grid + GridItem |
| 标签页 | Tabs + TabContent |

### 渲染控制

- **E1** 条件渲染用 if/else（禁止 switch/三元嵌套组件）
- **E2** Repeat 必须提供 `.key()` 生成唯一标识，禁止用 index 做 key
- **E3** 大数据量列表使用 `Repeat(...).virtualScroll()`，无需实现 IDataSource

### 样式复用

- **D6** @Builder 不能用箭头函数、不能 async
- **D7** @Styles 无参数、只能用通用属性
- **D8** @Extend 必须指定目标组件、全局作用域、仅支持内置组件
- **D9** @Builder 按引用传参（修改影响调用方）；@LocalBuilder 按值传参（纯展示用）

> 布局决策树、通用属性、样式属性见 `references/styles-layout.md`。
> 渲染语法 + 完整生码模板见 `references/rendering-practice.md`。
> @Builder/@Styles/@Extend 详细示例见 `references/component-decorator.md` D6-D9。

---

## S4 导航路由

页面间跳转与栈管理，统一使用 Navigation + NavPathStack。

- 使用 Navigation（组件导航），**禁止** Router（页面路由）
- **禁止**用多个 UIAbility 模拟多 Activity
- NavPathStack 核心操作：pushPathByName / pop / popToName / replacePathByName
- 路由注册：router_map.json + module.json5 缺一不可
- Tabs 底部导航：barPosition(BarPosition.End) + barMode(BarMode.Fixed)

> 完整 Navigation 操作速查、路由表配置、跨包导航见 `references/navigation-routing.md`。
> NavDestination 生命周期见 `references/lifecycle-events.md`。

---

## S5 性能与防坑

实际迁移和生产环境中的高频问题，生码前必须检查。

### HarmonyOS 高频坑点

| # | 错误模式 | 正确做法 |
|---|---------|---------|
| P1 | UI相关API用 `this.context`（ToastDialog/promptAction等报错） | `this.getUIContext()` 传入；非UI场景仍用 `this.context` |
| P2 | `controller = new CustomDialogController({})` — builder参数造成循环依赖 | `controller?: CustomDialogController` + null guard调用 |
| P3 | `async foo() {}` — ArkTS强制要求返回类型 | `async foo(): Promise<void> {}` |
| P4 | `preferences.get()` 返回Promise<ValueType>误当string | 用同步API：`getPreferencesSync()` + `.getSync('key', default)` |
| P5 | `router.pushUrl('pages/XXX')` 与main_pages.json注册路径不一致 | 路径必须与 `main_pages.json` 中注册值完全一致 |
| P6 | `$r('app.media.icon_add_9.9')` — 资源名含点号 | 资源名仅允许 `[a-zA-Z0-9_]`，非法文件须先重命名 |

### 性能与稳定性要点

- 禁止直接访问可能为空的属性 → 用可选链 `?.` 和空值合并 `??`
- build() 禁止耗时操作 → 移到 aboutToAppear 或异步处理
- @Monitor/@Watch 监听回调内修改同一属性必须加条件守卫，防无限循环
- aboutToDisappear 中释放定时器/订阅/Overlay；禁止 async/await、禁止修改 @Link
- 大列表：virtualScroll + cachedCount(5) + @ReusableV2/@Reusable
- 只 @Trace 需要观察的属性，不需要 UI 刷新的数据不加状态装饰器

> 完整空指针防护、列表性能、资源释放、@ReusableV2 示例见 `references/stability-performance.md`。

---

## S6 ArkTS 语言约束

以下特性在 `.ets` 文件中**编译器强制禁止**，违反即编译失败：

| 禁止项 | 替代方案 |
|-------|---------|
| `any` / `unknown` | 明确类型或声明 interface |
| `var` 声明 | `let` 或 `const` |
| 对象字面量作为类型 `{ name: string }` | 声明 `interface` |
| 解构声明 `const { a, b } = obj` | 逐字段赋值 `let a = obj.a` |
| 动态属性访问 `obj[key]` | `Map<K,V>` 或点操作符 |
| 缺失类型注解 | 函数参数/返回值/变量必须标注类型 |
| 泛型省略类型参数 `Array` | `Array<string>` 或 `string[]` |
| `eval()` / `with` | 重新设计逻辑 |
| `globalThis` | 模块级变量或 AppStorageV2 |
| `@ts-ignore` | 修复类型错误 |
| `Proxy` / `Reflect`(部分) | 仅允许 Reflect.get/set/has/ownKeys |
| 类表达式 `const C = class {}` | 命名类声明 |
| `throw` 非 Error 对象 | `throw new Error('msg')` |
| 尖括号断言 `<Type>value` | `value as Type` |
| `@Concurrent` 函数访问闭包变量 | 通过参数传入 |
| async 函数必须标注返回类型 | `async foo(): Promise<void> {}` |

> ArkTS 行为差异（`as` 断言运行时校验、禁止动态添加属性、catch 无类型注解等）和 Sendable 并发约束见 `references/arkts-language.md`。
