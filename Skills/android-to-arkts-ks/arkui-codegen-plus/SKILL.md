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

> **两级路由策略**:本表只列领域入口。component-catalog/ 和 behavior/ 有各自的 `_index.md` 提供详细文件导航。

| 场景 | 参考文件 |
|------|---------|
| build() 报错或需要写法示例 | `references/build-rules.md` |
| 装饰器使用、V1/V2 对照、决策树 | `references/component-decorator.md` |
| 渲染控制、@Computed、!! 双向绑定、生码模板 | `references/rendering-practice.md` |
| 布局选择或样式属性 | `references/styles-layout.md` |
| ArkTS 编译禁止项或 TS→ArkTS 行为差异 | `references/arkts-language.md` |
| 性能/稳定性/列表性能/资源泄漏 | `references/stability-performance.md` |
| 全局状态、持久化、V1/V2桥接 | `references/state-management.md` |
| 导航路由、NavPathStack、路由表 | `references/navigation-routing.md` |
| MVVM架构、目录结构 | `references/mvvm-architecture.md` |
| 生命周期事件 | `references/lifecycle-events.md` |
| 并发编程(TaskPool/Worker/Sendable) | `references/concurrency-patterns.md` |
| 生码前自检/高频坑/ArkTS禁止项/效果速查 | `references/quick-reference.md` |
| **写组件属性前查属性/枚举/默认值/组件选择/子节点约束/构造器陷阱** | `references/component-catalog/_index.md` → 导航到 overview/enums/layout/basic |
| **涉及滚动/焦点/手势/溢出/渲染/动画/状态等行为效果** | `references/behavior/_index.md` → 导航到具体行为卡 |

> **强制规则**：写任何组件的属性前，如果不确定属性名、枚举值或默认行为，**必须先 Read `references/component-catalog/_index.md`** 导航到对应卡片，不得凭记忆编写。涉及行为效果(滚动/焦点/手势等)时，**先 Read `references/behavior/_index.md`** 导航到对应行为卡。

---

## 生码方法论与执行清单

ArkUI 声明式 UI 的生码核心流程：**确定版本 → 选择数据流方向 → 选择布局结构 → 声明式描述 UI → 自检约束**。每一步都是对 "UI = f(State)" 模型的具象化。

生成或修改 ArkUI 代码时，按以下步骤顺序执行：

0. **组件属性查表**（强制）→ 写组件属性前，Read `references/component-catalog/` 对应卡片确认属性名、枚举值、默认值；不确定的枚举值查 `enums.md`。涉及滚动/焦点/手势的场景，Read `references/behavior/` 对应卡片了解写法→效果因果
1. **版本判断**（Part V）→ V2 是新代码默认选择，状态管理更简洁；V1 用于兼容存量代码
2. **装饰器选型** → 根据"数据在哪里使用"选择 @Local/@Param/@Event 等（见 S2 决策树）
3. **布局选型** → 根据排列方向和数据类型选择 Row/Column/List/Grid 等（见 `references/styles-layout.md` I1 决策树）
4. **声明式写 build()** → build() 只描述 UI 长什么样，不包含计算逻辑；遵守 S1 各项禁止项
5. **坑点自检** → Read `references/quick-reference.md` 检查高频坑(P1-P6)、ArkTS禁止项、效果速查是否违反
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

生码前必须了解 build() 禁止项(A1-A8)、结构要求(B1-B3)、子节点约束(C1-C3)。

> 完整规则和示例见 `references/build-rules.md`（A/B）、`references/component-catalog/_index.md`（C1-C3/构造器陷阱/组件选择）。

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

> V1/V2 完整对照表、初始化规则、D3-D12 详细规则、混用边界见 `references/component-decorator.md`。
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

> 渲染控制规则(E1-E3)、生码模板见 `references/rendering-practice.md`。
> 样式复用规则(D6-D9)、布局决策树、通用属性见 `references/styles-layout.md`。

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

生码前必须检查：UI API 用 `this.getUIContext()`（非 `this.context`）、async 函数必须标注返回类型、资源名仅允许 `[a-zA-Z0-9_]`、空指针防护用 `?.` + `??`、大列表必须 virtualScroll + cachedCount。

> 完整高频坑点表(P1-P6)和性能要点见 `references/quick-reference.md`；性能与稳定性详细规则见 `references/stability-performance.md`。

---

## S6 ArkTS 语言约束

`.ets` 文件中编译器强制禁止：`any`/`unknown`、`var`、解构、动态属性访问、对象字面量作类型、`eval()`、`@ts-ignore`、尖括号断言等。

> 完整禁止项表(16项)和替代方案见 `references/quick-reference.md`；ArkTS 行为差异见 `references/arkts-language.md`。

---

## S7 效果速查

生码前后检查：嵌套滚动需 nestedScroll、长文本需 maxLines+textOverflow 配合、枚举不能写字符串、List 子组件必须用 ListItem、Image 必须设宽高。

> 完整"我想要X效果→用Y"表和"我写了X→风险Y"警告表见 `references/quick-reference.md`。
