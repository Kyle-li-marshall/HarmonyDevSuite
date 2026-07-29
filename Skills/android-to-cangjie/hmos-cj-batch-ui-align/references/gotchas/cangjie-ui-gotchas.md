# 仓颉 ArkUI 陷阱

> Android View / ArkTS → 仓颉 ArkUI（Cangjie UI）迁移的高频坑。转换 UI 组件、布局、状态、资源前必读。
> 报错行号常指向 `.cj.macrocall` 展开代码、与源码对不上——**根因 90% 是缺 import**，先查 import 再查别的。

---

## A. 宏与 import（坑最密集区）

### A1. 任何 `@` 宏都必须先 import，否则 `undeclared identifier`

UI 宏（`@Component` / `@Entry` / `@State` / `@Prop` / `@Link` / `@Builder` / `@Provide` / `@Consume` / `@r` 等）**不是全局可用**，来自 `ohos.state_macro_manage` 包。

- ❌ 不导包直接写 `@State var x: Int = 0` → `undeclared identifier 'State'`
- ✅ `import ohos.state_macro_manage.*`（一次导入所有宏）

### A2. 宏展开后有**隐式依赖**（最易踩的坑）

光导宏包不够。宏在编译期**展开后**会引用若干类型/函数，它们不在 `ohos.state_macro_manage`，必须额外 import，否则在宏展开阶段报错（行号对不上源码，但根因是缺 import）。

| 宏 | 展开后依赖 | 来自包 | 缺失时报错 |
|---|---|---|---|
| `@Component` / `@State` / `@Prop` / `@Link` | `ObservedProperty` / `SubscriberManager` / `LocalStorage` / `CustomView` | `ohos.state_manage`（`CustomView` 在 `ohos.component`） | `undeclared identifier 'ObservedProperty'` |
| `@r(...)` | `__GenerateResource__` / `AppResource` | `kit.LocalizationKit` | `undeclared identifier '__GenerateResource__'` |

**凡用 UI 宏的 `.cj` 文件，顶部应配齐整套 import**（用户偏好通配符 `.*`）：
```cangjie
import ohos.base.*                // AppLog / LengthProp
import ohos.component.*           // Column/Text/Image/CustomView/FlexAlign 等
import ohos.state_manage.*        // ObservedProperty/SubscriberManager/LocalStorage（状态宏展开依赖）
import ohos.state_macro_manage.*  // 宏本身
import kit.LocalizationKit.*      // __GenerateResource__/AppResource（@r 展开依赖）
```

> 2026-06-24 实战第 3/5/6/7 类错误全是这套 import 没配齐。

### A2b. 禁止弃用宏避难（重要执行纪律）

遇状态宏/组件宏展开报错，**必须先求解、禁止直接弃用宏改 `var`/内联绕过**。按报错类型分治：

| 报错 | 根因 | 解法（不得跳过） |
|---|---|---|
| `undeclared identifier 'ObservedProperty'` / `'SubscriberManager'` / `'LocalStorage'` | 缺 `ohos.state_manage` import | 按 §A2 表补 `import ohos.state_manage.*` |
| `None` 多构造函数歧义 / 行号对不上源码的展开报错 | 宏展开后符号冲突，**疑似**通配符 import 引入冲突符号或宏隐式 `parent: Option<CustomView>` 参与重载（未经独立验证，仅为疑似路径之一） | 先用 Context7 查 `@State` 正确用法（UI 库 `/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb`）；若仍无法确定根因，最小化复现示例（剥离到单个 `.cj` 文件）再查；通配符 import 冲突是**疑似路径之一**，非已验证根因——可尝试改具名 import 验证，但不得在查证前弃用 @State |
| 跨包引用失败（如 `HourlyForecastItem` 跨包未解析） | 包声明/路径/import 配置错 | 查包名与 `package` 声明一致、补具名 import，**禁止简化为内联状态变量绕过** |
| `@Builder` 方法参数传递错误 | 5.1 SDK `@Builder` 不能调自定义组件（见 §A4） | 按 §A4 解法处理，**禁止弃用 @Builder 改全内联** |

**严禁的避难写法**：
- ❌ 弃 `@State` 改 `var`（UI 变静态死页面，不响应数据变化）
- ❌ 跨包引用失败改内联状态变量（丢失组件复用）
- ❌ `@Builder` 报错改全内联（丢失组件复用）

若 Context7 不可用，回退到本地文档 `{skill_dir}/cangjie-ohos-docs-main/` 查询，**仍不得弃用宏**。

> 2026-07-23 实战教训（task-1ef40863）：agent 遇 `@State` 宏展开 `None` 歧义，未查本节 §A、未查 Context7，直接"移除 @State 改 var"；遇 `HourlyForecastItem` 跨包引用失败"简化为内联"；遇 `@Builder` 参数错"内联所有 UI 代码移除参数化 @Builder"。三处避难导致产出 UI 不响应数据变化、丢失组件复用，属无效产物。本节 §A2 的 import 解法本可解决多数报错。

### A3. `@Prop` 默认值——5.1 SDK 的 bug（非语言规则）

| 目标 SDK | `@Prop` 能否有默认值 |
|---|---|
| **5.1** | ❌ 不能。`@Prop var x: String = ""` 会编译失败/行为异常。写 `@Prop var x: String`（不带默认值） |
| **7.0+** | ✅ 可以正常带默认值 |

**生成代码前必须先确认目标 DevEco/SDK 版本**：
- 5.1：`@Prop` 变量去掉 `= ""` / `= 0` / `= Array<...>()`，改由父组件传入或 `init` 中赋值。
- 7.0+：可带默认值。

> 这是 SDK bug 而非语言规则，文档里要标注版本，避免误记成"仓颉 `@Prop` 永不能有默认值"。
> 当前项目 `root/MyApplication6` 大量 `@Prop var x: String = ""`，说明目标 SDK ≥ 7.0；`components/DayForecastItem.cj` 的 `@Prop var day: String` 无默认值是早期规避此 bug 的遗留写法。

### A4. `@Builder` 方法中不能调用自定义 `@Component` 组件（5.1 SDK）

`@Builder` 宏展开时**不会**为自定义 `@Component` 组件自动添加 `parent` 参数和 `ObservedProperty` 包装，导致编译报 `missing arguments` 错误。

- ❌ 在 `@Builder` 方法中直接调用自定义组件：
  ```cangjie
  @Builder
  func buildCards() {
      Row {
          WeatherInfoCardView(           // 自定义 @Component
              title: this.vm.windCard.title,
              value: this.vm.windCard.value,
              // ...
          )
          .layoutWeight(1)
      }
  }
  ```
  报错：`error: missing arguments for parameter list '(Enum-Option<Class-CustomView>, Class-ObservedProperty<Struct-String>, ...)' in call` — 期望 7 个参数（含 `parent`、`localStorage`），实际只传了 5 个。

- ✅ **展开为内联 UI 代码**（用内置组件 `Row`/`Column`/`Text`/`Image` 重建组件的 `build()` 内容）：
  ```cangjie
  @Builder
  func buildCards() {
      Row {
          Row {
              Image(uiIconResource(this.vm.windCard.iconName))
                  .width(24.vp).height(24.vp).alignSelf(ItemAlign.Center)
              Column {
                  Text(this.vm.windCard.title).fontSize(14).fontColor(@r(app.color.textPrimary))
                  Text(this.vm.windCard.value).fontSize(14).fontColor(@r(app.color.textPrimary))
              }.margin(left: 8).alignItems(HorizontalAlign.Start).layoutWeight(1)
              Image(trendIconResource(this.vm.windCard.trend)).width(16.vp).height(16.vp)
              Text(this.vm.windCard.diff).fontSize(12).fontColor(@r(app.color.black)).margin(left: 4)
          }
          .padding(top: 10, right: 10, bottom: 10, left: 10)
          .backgroundColor(@r(app.color.backgroundPink))
          .borderRadius(12)
          .layoutWeight(1)
      }
  }
  ```

**对比：能正常使用自定义组件的场景**：
| 调用位置 | 是否正常 | 原因 |
|---|---|---|
| `build()` 方法中 | ✅ | `@Component`/`@Entry` 宏正确添加 `parent` + `ObservedProperty` |
| `ForEach` 生成函数中 | ✅ | `ForEach` 宏正确处理组件创建 |
| `@Builder` 方法中 | ❌ | `@Builder` 宏不添加 `parent` 参数和 `ObservedProperty` 包装 |

> 2026-06-29 实战验证：`WeatherInfoCardView`（`@Prop` 组件）在 `@Builder` 方法中调用报 4 个 `missing arguments` 错误；展开为内联 UI 后编译通过。`HourlyForecastItemView`（同为 `@Prop` 组件）在 `ForEach` 中调用正常。
> **规避策略**：转换时若自定义组件只在 `@Builder` 中使用，直接内联展开其 `build()` 内容；若需复用，考虑使用子包结构（`components/` 子包）或将调用移到 `build()` 方法中。

---

## B. 资源引用 `@r`

### B1. `@r` 资源名必须是编译期字面量，不能插值

`@r(app.media.xxx)` 里的 `xxx` **不能用变量或字符串插值**。`@r` 是编译期宏，运行时变量无法解析。

- ❌ `Image(@r(app.media.${weatherIcon}))` → `Resource not found: app.media.$`（末尾 `$` 说明插值被当成空）
- ✅ `Image(@r(app.media.ic_cloudy))`（字面量）

### B2. 动态资源用 `match` 映射到字面量

图标名/颜色名/字符串名来自运行时变量（如 `@Prop weatherIcon`、Mock 数据字段）时，用 `match` 把名字映射到编译期 `@r` 字面量，返回 `AppResource`：
```cangjie
import kit.LocalizationKit.*
import ohos.state_macro_manage.*

public func iconResource(name: String): AppResource {
    match (name) {
        case "ic_cloudy" => @r(app.media.ic_cloudy)
        case "ic_sunny"  => @r(app.media.ic_sunny)
        case _           => @r(app.media.ic_cloudy)   // 兜底
    }
}
// 使用：Image(iconResource(name))
```
若图标来自枚举，直接 `match` 枚举更省事且天然穷尽。

### B3. `AppResource` 不在 `ohos.component`

- ❌ `import ohos.component.AppResource` → `'AppResource' is not accessible in package 'ohos.component'`
- ✅ `import kit.LocalizationKit.*`（`resource_manager` 模块在该 kit 内）

---

## C. 组件方法签名（高频编译错误源）

### C1. `.onClick()` 回调必须带 `ClickEvent` 参数

组件 `.onClick()` 回调签名是 `(ClickEvent) -> Unit`，**必须接收一个 `ClickEvent` 参数**。

- ❌ `.onClick({ => ... })`（无参）→ `expected '(Class-ClickEvent) -> Unit', found '() -> Unit'`
- ✅ `.onClick({ _ => ... })` 或 `.onClick({ evt => ... })`

**区分**：若 `onClick` 是**自定义函数的命名参数**（如 `func buildSettingsItem(onClick: () -> Unit)`），传给它的是 `() -> Unit`，此时 `{ => ... }` 无参是**正确**的，别误改成 `{ _ => }`。
判断标准：**带点号的 `.onClick(...)` 是组件方法（要 ClickEvent）；`onClick:` 作为命名参数传给自定义函数的是普通回调（按其签名）**。

### C2. `ForEach` 生成函数必须**双参数**

`ForEach(dataSource, itemGeneratorFunc: (T, Int64) -> Unit)` 的生成函数签名是 `(T, Int64) -> Unit`（item + index）。

- ❌ `{ item: T => ... }`（单参数）→ `unable to infer generic argument of this function`
- ✅ `{ item: T, _: Int64 => ... }`（不用 index 用 `_`）；需要 index 时 `{ item: T, index: Int64 => ... }`

### C3. `.padding()` / `.margin()` 用四边命名参数，无 `all:`

5.1 SDK 的 `.padding()` **没有 `all:` 命名参数**（那是 ArkTS 写法），签名期望 4 边 `(Length, Length, Length, Length)`。

- ❌ `.padding(all: X)` → `expected 4 arguments, found 1`
- ✅ 四边相同：`.padding(top: X, right: X, bottom: X, left: X)`；按需：`.padding(top: X, bottom: X)`
- `.margin()` 等尺寸类方法同理用 `top:` / `bottom:` / `left:` / `right:` 命名参数。

### C4. 组件构造用命名参数（特例，不带 `!`）

UI 组件构造**全用命名参数**：`MyComponent(prop1: v1, prop2: v2)`。
与普通类构造的区别：组件的 `@Prop` / `@State` 形参处**不写 `!`**（由 `@Component` 宏处理），调用处仍用 `name: value`。

---

## D. 对齐方法与枚举类型（严格对应，不能混用）

三个对齐方法各接受**不同枚举**，混用报 `expected 'Enum-X', found 'Enum-Y'`。

| 方法 | 接受枚举 | 取值 | 用途 |
|---|---|---|---|
| 容器 `alignItems(value)` | `HorizontalAlign` | `Start/Center/End` | Column 设子项**水平**对齐 |
| 容器 `alignItems(value)` | `VerticalAlign` | `Top/Center/Bottom` | Row 设子项**垂直**对齐 |
| 容器 `justifyContent(value)` | `FlexAlign` | `Start/Center/End/SpaceBetween/SpaceAround/SpaceEvenly/...` | 主轴对齐 |
| 子项 `alignSelf(value)` | `ItemAlign` | `Auto/Start/Center/End/...` | 子项自身交叉轴对齐 |

速记：**容器对齐用 `HorizontalAlign`/`VerticalAlign`/`FlexAlign`，子项自身对齐用 `ItemAlign`**。

- ❌ `.alignSelf(VerticalAlign.Center)` → `expected 'Enum-ItemAlign', found 'Enum-VerticalAlign'`
- ✅ `.alignSelf(ItemAlign.Center)`

---

## E. 布局容器映射注意

### E1. `LinearLayout` orientation → 选 `Column`/`Row`，无 orientation 属性

Android `android:orientation="vertical|horizontal"` 在仓颉没有对应属性，**直接选不同组件**：vertical → `Column`，horizontal → `Row`。

### E2. `android:gravity`（容器内子项对齐）→ `justifyContent` + `alignItems` 组合

- 主轴对齐：`.justifyContent(FlexAlign.Center/Start/End/...)`
- 交叉轴对齐：Column 用 `.alignItems(HorizontalAlign.Center)`；Row 用 `.alignItems(VerticalAlign.Center)`

### E3. `layout_gravity`（子项自身）→ `.align()`，通用属性；`.alignSelf()` 仅 Flex 子项

- 通用：`.align(Alignment.Center/Top/Bottom/Start/End)`
- `alignSelf(ItemAlign.X)` **仅用于 `Flex` 子项**，不要在通用布局段混入。

### E4. `RelativeLayout` → `RelativeContainer` + `.alignRules(...)`

alignRules 接受 `AlignRuleOption`，用锚点 + 对齐枚举描述相对关系（父容器锚点字符串 `"__container__"`，兄弟用其 id 字符串）。注意 `layout_alignParentEnd` / `layout_toEndOf` 等**方向的语义**（Start/End 而非 Left/Right），RTL 下需谨慎。

---

## F. UI 组件包归属

- `ohos.component.*` 是 UI 组件/枚举（`Column`/`Text`/`Image`/`FlexAlign`/`ImageFit` 等）的**主包**。
- `kit.UIKit.*` 是它的**重导出名**，两者等价、任选其一（推荐 `ohos.component.*`）。

---

## G. 映射表可信度（Context7 核对）

用 Context7（x2cj 库）核对 `../mappings/android-to-harmonyOS-ui-atomic-component-mapping-reference.md`，发现的错误分两类：**已修正的**（G1–G4，源表已改，此处留作历史与规律提示）和**核对方法**（G6，最易踩的隐蔽错误模式）。转换时**不要盲信映射表**，关键 API 用 Context7 复核（UI 用 `/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb`，见 H 节）。

### G1. `Text` 被错配 `placeholder`/`placeholderColor`（已修正）

源表第 32、34 行原写 `Text('').placeholder(...)`。**事实**：`placeholder`/`placeholderColor` 是 `TextInput`/`TextArea`/`Search` 的成员，`Text` 无。x2cj 证据：`TextInput`/`TextArea` 的 `init(placeholder!: String = "", text!: String = "", controller!: ...)`，`placeholder` 是构造命名参数。**源表现已改为"无直接对应"并指向 TextInput。**
- ❌ `Text('').placeholder('...')`
- ✅ 提示文案归属 `EditText → TextInput` 段：`TextInput(placeholder: '...')`（构造参数）或 `TextInput().placeholder('...')`

### G2. `.margin(top)`/`.padding(top)` 误把参数名当类型转换（已修正，14 处）

源表"类型转换"列原写 `.margin(top)`/`.padding(top)`，`top` 只是参数名。该列应为 `dp → vp`，方法名列写 `.margin()`/`.padding()`。与 C3 同源。**源表现已改为 `.margin()`/`.padding()`。**

### G3. `Date(...)` 占位符残稿 + TS 风格 Date（已修正）

源表 DatePicker/TimePicker/CalendarPicker 段原写 `Date(31, $4, $5)` 等 `$N` 残稿，且 `Date(年,月,日)` 是 TS 风格。**事实**：仓颉日期是 `DateTime`（`std.time`），构造 `DateTime.of(year:, month:, dayOfMonth:)`，属性 `year`/`month`/`dayOfMonth`/`hour`/`minute`/`second`；Android `month` 0-11，仓颉 1-12。**源表现已全改为 `DateTime.of(...)` 并注明月份差异 + `import std.time.*`。**

### G4. `Button.type(ButtonType.X)` 默认值随版本变化（源表已补注）

`ButtonType` = `Normal/Capsule/Circle/ROUNDED_RECTANGLE`，API 18 前默认 `Capsule`，18+ 默认 `ROUNDED_RECTANGLE`。**源表第 330 行已补注版本说明。**

### G6. 方法名存在但**归属组件错位**（最隐蔽，核对重点）

映射表里有些方法名在仓颉里**确实存在**，但被错配到了**不属于它的组件**——光看映射表很难发现，必须查 Context7 确认"该方法是否真的属于目标组件"。已发现的错配（源表均已修正）：

| 错配的方法 | 映射表错写在 | 实际归属 | 正确写法/替代 |
|---|---|---|---|
| `selectionBackgroundColor` | `Text`（textColorHighlight） | `TextInput`/`TextArea`/`Search`（API 19+），方法名是 `selectedBackgroundColor` | 源表已参照 34 行风格：保留正确方法名 `.selectedBackgroundColor()` + 注明归属 TextInput/TextArea/Search（非 Text） |
| `.direction()` | `Text`（textDirection） | Canvas 上下文方法 `ctx.direction(CanvasDirection)`，非 Text | Text 改"无直接对应" |
| `.selectAll()` | `Text`（selectAllOnFocus） | `TextInput`/`TextArea` 的方法 | Text 改"无直接对应"，仅输入框适用 `TextInput().onFocus({ _ => ctrl.selectAll() })` |

> 注：`.shadow(radius!, color!, offsetX!, offsetY!)` 是**通用属性**（`cj-universal-attribute-imageeffect`），所有组件含 `Text` 都能用，**不算错配**——映射表原写 `Text.shadow(...)` 是对的。Text 另有 `.textShadow(ShadowOptions(...))` 用于文字阴影（带 `shadowType` 参数），二者皆可，通用 `.shadow()` 更简单。`shadow` 的 `radius` 是 `Float64` 不是 `Length`，不要带 `.vp`。

**核对方法**：对映射表"HarmonyOS 属性"列的每个 `.method()`，用 Context7 查 `"<组件> component <method> method signature"`，确认返回的示例里该方法是挂在**目标组件**上（如 `Text(...).xxx()`），而非别的组件或通用属性。若查不到目标组件的用法，即为错配。

### G5. 已核对**正确**的部分（可作为可信基准）

以下经 Context7 核对一致，可放心参照映射表：
- `Text` 的 `fontColor / fontSize / fontWeight / fontFamily / textAlign / maxLines / textOverflow / letterSpacing / textCase / textShadow / fontStyle / textIndent / lineHeight / constraintSize / baselineOffset / decoration / copyOption`
- `Button('text')` 与 `Button(){ 子组件 }` 两种构造、`ButtonType` 枚举
- `Toggle(ToggleType.Switch, isOn: ...)` 构造、`.onChange((isOn: boolean) => ...)` 签名
- `Select(options: Array<SelectOption>)` 构造、`selected` / `value` / `onSelect(index, value?)`
- `Rating(rating, indicator)` + `.stars()` / `.stepSize()` / `.onChange((value: number) => ...)`
- `Slider(options?: SliderOptions)`
- `ImageFit`（None/Cover/Contain/Fill）、`ImageRenderMode`、`objectRepeat` 映射方向

---

## H. Context7 查询库选择（避免查错库）

| 用途 | 库 ID | 说明 |
|---|---|---|
| **仓颉 UI / ArkUI**（首选） | `/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb` | 专为 Java/Android → 仓颉迁移构建，**仓颉原生 `.cj` 代码片段**（非 TS），与本 skill 用途完全匹配。⚠️ 第 3 段是**连字符** `cangjie-x2cj`（下划线写法 `cangjie_x2cj` 会报 `Library not found`——曾因此误判库失效） |
| ArkUI 备选 | `/pei0912/arkui_docs` | ArkUI 官方文档，但片段是 **ArkTS** 版（非仓颉原生），API 签名需自行转译，仅在 x2cj 库查不到时用 |
| 仓颉**语言**语法 | `/cangjielanguage/cangjie_docs` | 枚举/match/Option/泛型/闭包/导入等语言层问题 |

**UI 查询和语言查询不要混用库**——UI 问题查 x2cj 库，语言问题查 cangjie_docs 库。Context7 每问限 3 次 `query-docs`，问题要集中。

---

## I. 沉浸式布局（Immersive Mode）

### I1. `expandSafeArea` 参数必须用命名参数 `types:` / `edges:`，不能位置传参

`expandSafeArea` 签名是 `func expandSafeArea(types!: Array<SafeAreaType>, edges!: Array<SafeAreaEdge>): This`，参数是**命名参数**（带 `!`），必须用 `types:` / `edges:` 传值。

- ❌ `.expandSafeArea([SafeAreaType.SYSTEM], [SafeAreaEdge.TOP])` → 编译报错
- ❌ `.expandSafeArea(SafeAreaType.SYSTEM, SafeAreaEdge.TOP)` → 编译报错
- ✅ `.expandSafeArea(types: [SafeAreaType.SYSTEM], edges: [SafeAreaEdge.TOP])`

需要 `import kit.UIKit.*`（`SafeAreaType` / `SafeAreaEdge` 在该 kit 内）。

### I2. `expandSafeArea` 只扩展**绘制区域**，不改变**布局边界**

`expandSafeArea` 文档明确："不改变布局情况下扩展其绘制区域至安全区外"。设置后 view tree 中组件的 `bounds` **不会变**，但视觉上图片/背景会延伸到状态栏下。

- 组件边界与非安全区域**重合**时才能延伸（如设备状态栏高度 100px，组件在屏幕中绝对偏移需在 0~100 之间）
- **仅作用于当前组件，不向子组件传递**——所有需要延伸的组件都要单独设置

### I3. 沉浸式效果需要**窗口级 + 组件级双 API 配合**

单独使用任一 API 都无法实现完整沉浸式效果：

| API | 层级 | 作用 | 单独使用效果 |
|-----|------|------|-------------|
| `windowStage.getMainWindow().setWindowLayoutFullScreen(true)` | 窗口级 | 整个窗口布局不避让状态栏/导航栏 | 底部不再避让导航栏，但顶部仍从状态栏下方开始 |
| `.expandSafeArea(types: [SafeAreaType.SYSTEM], edges: [SafeAreaEdge.TOP])` | 组件级 | 组件绘制区域延伸到状态栏下 | 需窗口已开启沉浸式布局才生效 |

**正确用法**：
```cangjie
// main_ability.cj — 窗口级
public override func onWindowStageCreate(windowStage: WindowStage): Unit {
    let mainWindow = windowStage.getMainWindow()
    mainWindow.setWindowLayoutFullScreen(true)   // 开启沉浸式布局
    windowStage.loadContent("MainPage")
}

// MainPage.cj — 组件级（背景图延伸到状态栏下）
Image(@r(app.media.header_background))
    .width(100.percent)
    .height(100.percent)
    .objectFit(ImageFit.Cover)
    .expandSafeArea(types: [SafeAreaType.SYSTEM], edges: [SafeAreaEdge.TOP])
```

> 2026-06-29 实战验证：单独 `expandSafeArea` 无效（bounds 不变，视觉无变化）；单独 `setWindowLayoutFullScreen` 底部生效但顶部仍避让状态栏；两者配合后背景图成功延伸到状态栏下方。

### I4. `setWindowLayoutFullScreen` 需要 `import ohos.window.*`

`WindowStage` / `Window` / `setWindowLayoutFullScreen` 在 `ohos.window` 包中。

```cangjie
import ohos.window.*   // WindowStage / Window / setWindowLayoutFullScreen
```

---

## J. DevEco 编译报错信息不可靠，必须查询知识库确认

DevEco Studio 的仓颉编译器报错信息**可能不准确**——错误消息、行号、甚至错误类别都可能与实际根因不对应。常见的误导模式包括：

- **行号偏移**：报错行号指向 `.cj.macrocall` 展开后的代码，与源码行号对不上
- **错误消息笼统**：如 `expected type name after ':'` 实际可能是语法结构不被支持（如 `TextInput {}` 内不能用 `@r()`）
- **误报组件嵌套关系**：如报 `List can only have child [ListItem, ListItemGroup]`，实际是 `ForEach` 写法不对（缺少 `itemGeneratorFunc:` 命名参数或回调签名不匹配），而非 `List` 不支持 `ForEach`
- **级联错误**：一个根因引发多条不相关报错，修一个根因即可全部消除

**正确做法**：遇到编译报错时，**不要仅凭报错信息猜测修复方式**，必须查询仓颉知识库确认正确语法：

1. **仓颉 UI / ArkUI** → 查 context7 库 `/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb`（仓颉原生 `.cj` 代码片段）
2. **仓颉语言语法** → 查 context7 库 `/cangjielanguage/cangjie_docs`（官方语言参考）
3. **本地速查** → 查 `hmos-fix-build-errors/references/` 下的 `cangjie-syntax-reference.md`、`cangjie-stdlib-cheatsheet.md`、`harmonyos-cangjie-project.md`

查询时用关键 API/类型名 + 错误关键词组合检索，以文档示例的**实际写法**为准进行修复，而非以报错消息的字面意思为准。

> 2026-07-09 实战验证：`List + ForEach + ListItem` 报错为"List 不能包含 ForEach"，初判改用 `Scroll + Column` 规避；后查 context7 确认仓颉 `List` 支持 `ForEach` 嵌套，正确写法是 `ForEach(dataSource, itemGeneratorFunc: { item: T, _: Int64 => ListItem() { ... } })`，根因是 `ForEach` 缺少 `itemGeneratorFunc:` 命名参数和双参数回调签名。类似地，`.padding { left: 16 }` 报错为"expected type name"，实际正确写法是 `.padding(left: 16)` 命名参数，不需要 `EdgeInsets` 包装。

---

## 参考与交叉链接

- 语言层陷阱见 [cangjie-language-gotchas.md](./cangjie-language-gotchas.md)。
- 速查简版见 `../../SKILL.md`「常见语法陷阱」表与 `../conversion-procedure.md`。
- 回退方案（Context7 不可用时）：`../../cangjie-ohos-docs-main/` 本地文档，UI API 在 `docs/API_Reference/source_zh_cn/arkui-cj/`。
