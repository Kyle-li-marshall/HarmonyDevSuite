# 仓颉工程开发范式 — Dev Pattern

> 本文件收录仓颉工程的路由/架构开发范式（D-001~D-012），供 Step 3 改码时查阅。
> API 详细签名查 **Cangjie SDK API 声明** `$DEVECO_CANGJIE_HOME/api/modules/*/ohos/*.cj.d`（按类型/组件名 grep），
> 配合本文件 + `syntax_error.md` + `references/cangjie/` 下的 mapping 文档使用。

> 本文件记录**仓颉鸿蒙工程的实现范式**——
> 即"违反不一定崩，但偏离会让代码难以维护 / 接入既有路由"的工程惯例。
>
> 与 `syntax_error.md` 的分工：
> - **`syntax_error.md`** 收录会**直接编译失败 / 运行时崩溃**的语法陷阱（`S-XXX` ERROR 主导）
> - **本文件**收录**架构/接入/调用方式**层面的范式（`D-XXX`，ERROR / WARNING / INFO 都有）
>
> ## 使用流程
>
> - incremental-ui-align 主 Agent 在 Step 3.1 读取本文件，实现页面 / 路由 / 共享栈代码（Step 3.3）前逐条对照
> - 发现新范式时按格式 append 到本文件末尾，ID 顺延，**只增不删**
>
> ## 规则 ID 编号约定
>
> - `D-XXX`（Seed 段）：种子模板预留段，0-99，不要在项目内修改
> - `D-XXX`（Project 段）：项目内自增段，100 起递增（与 Seed 同字母前缀，靠编号区分；保持与 syntax_error_seed 的 S/R 分段风格平行）
>
> ## 字段说明
>
> ### Severity
>
> - `[ERROR]` — 违反必拒绝（reject 不可商量）
> - `[WARNING]` — 违反需 `justification` 字段说明，approved-with-justification
> - `[INFO]` — 参考性提醒 / 选用对照，非门禁
>
> ### Verification Kind
>
> - `code_grep_decisive` — grep 即可决定 verdict
> - `semantic_check` — 必须语义分析（grep 仅作 fast_fail_filter）
> - `selection_guide` — 选择题型规则，没有"对错"只有"是否合理"

---

## D-001 [ERROR] `pageMap` 必须是**顶层 `@Builder` 函数**

**Verification Kind**: `code_grep_decisive`

**触发**：把 `pageMap` 写成 `@Component` 类的成员方法（`func pageMap(...)` 在类体内、`@Builder` 在类内修饰）。

**症状**：仓颉 `@Component` 宏与成员级 `@Builder` 组合不稳定，常见报错：

- `CustomView` / `ObservedProperty` 相关宏展开失败
- `navDestination` 签名不匹配
- 编译能过但运行时跳转无效

**修复**：把 `pageMap` 提到文件顶层，作为独立的 `@Builder func`。建议放在专门的 `route_page_map.cj` / `app_page_map.cj` 等路由文件中，与根组件分离。

**反例**：

```cangjie
@Entry
@Component
class EntryView {
    @Provide var appStack: NavPathStack = NavPathStack()

    @Builder
    func pageMap(name: String, detailParam: Any) {  // ❌ 类成员级 @Builder
        if (name == "pageOne") { PageOne() }
    }

    func build() {
        Navigation(this.appStack) { ... }.navDestination(this.pageMap)
    }
}
```

**正例**：

```cangjie
// route_page_map.cj
package ohos_app_cangjie_entry.app.navigation

import kit.ArkUI.*
import ohos.arkui.state_macro_manage.Builder

@Builder
public func pageMap(name: String, detailParam: Any) {  // ✓ 顶层
    if (name == "pageOne") {
        PageOne()
    } else if (name == "pageTwo") {
        PageTwo()
    } else {
        FallbackPage()
    }
}
```

---

## D-002 [ERROR] 详情页根容器必须是 `NavDestination()`

**Verification Kind**: `code_grep_decisive`

**触发**：业务页（被 `pageMap` 派发的子页面）的 `build()` 用 `Column` / `Row` / `Stack` 等普通容器作为根。

**症状**：

- 跳转到该页面时，鸿蒙不会触发 `onShown` / `onHidden` 等 NavDestination 生命周期
- `onReady` 拿不到 `NavDestinationContext`，路由参数取不到
- 返回行为异常（顶部状态栏不刷新、动画错乱）

**修复**：详情页 `build()` 第一层必须是 `NavDestination()`，再在其内放业务布局。`NavDestination` 上挂 `.title(...)` / `.hideTitleBar(...)` / `.onReady(...)` 等属性。

**正例**：

```cangjie
@Component
class PageOne {
    @Consume var appStack: NavPathStack

    func build() {
        NavDestination() {       // ✓ 根必须是 NavDestination
            Column() {
                Text("详情内容")
                Button("返回").onClick({ _ => this.appStack.pop(animated: true) })
            }
        }
        .hideTitleBar(true)
    }
}
```

---

## D-003 [WARNING] `pageMap` 签名固定为 `func pageMap(name: String, detailParam: Any)`

**Verification Kind**: `code_grep_decisive`

**触发**：偏离这个签名（例如改成 `(name: String)` 单参，或把 `detailParam` 改成具体类型 `String`）。

**症状**：`Navigation.navDestination(...)` 调用编译报"签名不匹配"。

**修复**：保持签名为 `func pageMap(name: String, detailParam: Any)`。如果业务需要强类型 param，在 pageMap **内部** `as String` / `as MyType` 拆包，不要修改外部签名。

如果项目有多个业务栈，按业务域拆 `home_page_map.cj` / `settings_page_map.cj` 时**每个 pageMap 都保持相同签名**。

**例外**：未来仓颉绑定如果升级了签名（如出现 `detailParam: Option<Any>`），以真实构建结果为准，**先查 SDK API 声明（`.cj.d`）/ 真实编译验证**再改。

---

## D-004 [ERROR] `navDestination` 接 `pageMap` 必须用 `bind(pageMap, this)`

**Verification Kind**: `code_grep_decisive`

**触发**：把顶层 `pageMap` 直接传给 `Navigation.navDestination`（`.navDestination(pageMap)`）而不加 `bind`。

**症状**：

- 跳转后页面内 `this` 上下文丢失，`@Consume` 拿不到栈
- 部分仓颉绑定版本报"this not in scope"或运行时空引用

**修复**：

```cangjie
Navigation(this.appStack) {
    this.buildRootScene()
}
.navDestination(bind(pageMap, this))   // ✓ 必须 bind this
```

`bind` 来自 `kit.ArkUI.*`，确保文件 `import kit.ArkUI.*`。

---

## D-005 [WARNING] `pageMap` 必须有 `else` 兜底分支

**Verification Kind**: `code_grep_decisive`

**触发**：`pageMap` 用 `if (name == ...) else if (...) else if (...)` 链但**没有最终 `else`**，或最终 `else` 体为空。

**症状**：用户传入未识别的路由名时，页面切到一片白屏或框架抛异常。

**修复**：最终 `else` 分支必须返回一个非空 `NavDestination`——可以是 `FallbackPage()` / `NotFoundPage()` / 任意一个稳定的兜底组件。

```cangjie
@Builder
public func pageMap(name: String, detailParam: Any) {
    if (name == "pageOne") {
        PageOne()
    } else if (name == "pageTwo") {
        PageTwo()
    } else {
        FallbackPage()   // ✓ 兜底
    }
}
```

---

## D-006 [WARNING] `pop` 调用用 `pop(animated: true)`；不要假设支持 `pop(result, animated)`

**Verification Kind**: `semantic_check`

**触发**：调用 `this.appStack.pop(result, animated: true)` 想把返回结果写回来源页的 `onPop`。

**症状**：

- 仓颉公开文档（截至当前 SDK 版本）写有 `NavPathInfo.onPop` 和 `PopInfo.result`，但**实际仓颉绑定版本**可能只公开 `pop(animated)` 单参签名，传 `result` 编译报错或被静默丢弃
- 真实构建报"参数数量错误"或"未知方法重载"

**修复**：

1. **第一次**用 `pop(result, ...)` 之前，**必须真实编译验证**（参见 D-012）。
2. 验证失败时改成：来源页用 `@Provide / @Consume` 的状态变量、或全局 store 接收回写，不依赖 `pop result` 通道。
3. 单参版总是安全：`this.appStack.pop(animated: true)`。

---

## D-007 [INFO] 路由名应**集中**在 `route_names.cj` 常量

**Verification Kind**: `selection_guide`

**触发**：直接散字符串：`pushPathByName("pageOne", ...)` 在 N 个文件里出现 N 次。

**问题**：重命名时容易漏改 / 拼写错误难发现 / IDE 跳转无效。

**推荐**：

```cangjie
// app/navigation/route_names.cj
package ohos_app_cangjie_entry.app.navigation

public class RouteNames {
    public static let pageOne: String = "pageOne"
    public static let pageTwo: String = "pageTwo"
    public static let settings: String = "settings"
}
```

调用方：

```cangjie
this.appStack.pushPathByName(RouteNames.pageOne, "hello")
```

`pageMap` 内部也用同一组常量做分支判断。

---

## D-008 [INFO] `pushPath` / `pushPathByName` / `NavigationOptions` / `onPop` 选用对照

**Verification Kind**: `selection_guide`

| 场景 | 推荐 API |
|---|---|
| 最简单的入栈，无定制 | `pushPathByName("name", param)` |
| 需要 NavPathInfo 显式控制 | `pushPath(NavPathInfo(name: ..., param: ...))` |
| 需要指定 launchMode / 动画 | `pushPath(NavPathInfo(...), options: NavigationOptions(launchMode: ..., animated: ...))` |
| 需要在来源页收到目标页 pop 时回调 | `pushPath(NavPathInfo(name: ..., param: ..., onPop: { info => ... }))` |

`launchMode` 取值（确认 KB 后选）：

- `LaunchMode.Standard` — 默认，每次都正常入栈
- `LaunchMode.NewInstance` — 总是新建实例，不复用同名页面
- `LaunchMode.MoveToTopSingleTon` — 栈中有同名页则移到栈顶；没有则等同 Standard
- `LaunchMode.PopToSingleTon` — 栈中有同名页则连续弹栈直到该页回到栈顶；没有则等同 Standard

注意：`pushPathByName` 简化签名，**不**支持 `onPop` 回调，需要回调时必须用 `pushPath(NavPathInfo(..., onPop: ...))` 完整版。

---

## D-009 [WARNING] 共享 `NavPathStack` 优先用 `@Provide` / `@Consume`

**Verification Kind**: `semantic_check`

**触发**：每个详情页在 `onReady({ context => ... })` 里临时把 `context.pathStack` 存到自己的 `@State` 字段——多页都这么干。

**问题**：

- 每页持有自己的栈引用，状态分散
- 改成多栈架构（mixed_shell）时不知道该改哪条引用
- 难以测试

**推荐**：

```cangjie
// 根组件持栈
@Entry @Component
class EntryView {
    @Provide var appStack: NavPathStack = NavPathStack()
    ...
}

// 详情页消费
@Component
class PageOne {
    @Consume var appStack: NavPathStack    // ✓ 直接拿
    ...
}
```

例外：**显式多栈**场景（如 `mixed_shell`，每个 Tab 用独立栈），每个 Tab 自己 `@Provide` 一个本 Tab 的 `tabStack: NavPathStack`，下属页面 `@Consume` 这个 tabStack。`@Provide / @Consume` 模式不变，只是栈实例分多个。

---

## D-010 [WARNING] 一页一文件

**Verification Kind**: `selection_guide`

**触发**：把 N 个 `@Component class XxxPage` 堆在同一个 `.cj` 文件里（常见于 hello world 阶段加页面没拆）。

**问题**：

- 文件膨胀，几页之后增量编译变慢
- 并行开发不同功能时改同一个文件冲突频繁
- IDE 文件跳转/搜索定位困难

**推荐**：每个 `@Component` 业务页用独立 `.cj` 文件，文件名按业务含义命名（`settings_page.cj` / `repository_detail_page.cj`），不强制按类名 snake_case。

**例外**：紧密耦合的小辅助组件（只被同页面用）可以与主页面同文件。

---

## D-011 [WARNING] `onReady` 中读取 `context.pathInfo.param` 必须 `match` 解包 `?String`

**Verification Kind**: `semantic_check`

**触发**：直接 `let param: String = context.pathInfo.param`——把 `?String`（即 `Option<String>`）当 `String` 用。

**症状**：编译报类型不匹配；或运行时跳转到该页时如果路由没传 param，访问字段炸。

**修复**：

```cangjie
.onReady({ context =>
    let param: String = match (context.pathInfo.param) {
        case Some(value) =>
            match (value as String) {
                case Some(text) => text
                case None => ""              // ✓ 双层解包
            }
        case None => ""
    }
    // ...
})
```

更便利做法：在文件顶层写一个 `func routePayloadFromContext(context: NavDestinationContext): String { ... }` 工具函数复用。

复杂参数（多字段）：

- 轻量：定界符拼字符串 + 在工具函数里 `split`
- 中等：JSON 字符串 + `stdx.encoding.json`（需先部署 stdx）
- 重型：把数据放共享 store，`param` 只传 ID

---

## D-012 [INFO] 真实构建验证命令

**Verification Kind**: `selection_guide`

**触发**：改完路由 / 加完页面 / 改完 pageMap 后只做静态阅读。

**问题**：仓颉绑定层差异导致语法看上去正确但实际编译失败（参见 D-006）。

**必须跑**（macOS / DevEco Studio 默认路径）：

```bash
/Applications/DevEco-Studio.app/Contents/tools/node/bin/node \
  /Applications/DevEco-Studio.app/Contents/tools/hvigor/bin/hvigorw.js \
  --mode module -p product=default -p module=entry@default assembleHap \
  --analyze=normal --parallel --incremental --daemon
```

判断标准：

- 看到 `BUILD SUCCESSFUL` 才算完
- 报"宏展开 / CustomView / ObservedProperty"相关错 → 回到 D-001（顶层 `@Builder`）
- 报"`pageMap` 签名不匹配" → 回到 D-003
- 报"`pop` 参数数量错误" → D-006（当前绑定不支持带 result 的 pop）
- 报"`this` not in scope" → 回到 D-004（bind(pageMap, this)）

非 macOS / 自定义 DevEco 路径：参见 `harmonyos-build` skill 找当前平台命令。

---

## 与其他文档的边界

- **`syntax_error.md`** 收录会编译失败的语法错（如 S-014 NavPathInfo 必须命名参数、S-013 @Builder 不能修饰 private）——和本文件互补，不重叠
- **`references/cangjie/` 下的 mapping 文档** 收录 Android→仓颉的布局/组件/交互映射——本文件不收映射表
- **Cangjie SDK API 声明**（`$DEVECO_CANGJIE_HOME/api/modules/*/ohos/*.cj.d`，按类型/组件名 grep）是查 `Navigation` / `NavPathStack` / `NavDestinationContext` 等 API 详细签名的入口——本文件不收 API 签名，只收"在仓颉里这件事怎么做才稳"
