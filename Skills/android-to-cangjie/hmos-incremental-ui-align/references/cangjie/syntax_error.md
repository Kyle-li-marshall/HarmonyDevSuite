# 仓颉语法陷阱与已知问题

> 本文件收录会导致编译/运行失败的仓颉语法陷阱（S-001~S-017），供 Step 3 改码时查阅。
> API 详细签名查 **Cangjie SDK API 声明** `$DEVECO_CANGJIE_HOME/api/modules/*/ohos/*.cj.d`（按类型/组件名 grep），
> 配合本文件 + `dev_pattern.md` + `references/cangjie/` 下的 mapping 文档使用。

> 本文件记录已知的仓颉编译陷阱和 HarmonyOS 开发要点。
>
> ## 使用流程
> - incremental-ui-align 的主 Agent 在 Step 3.1 读取本文件，编码（Step 3.3）和编译修复（Step 4）时逐条对照
> - 发现新陷阱时按格式 append 到本文件末尾，ID 顺延，**只增不删**
>
> ## 规则 ID 编号约定
> - `S-XXX`（Seed 段）：种子模板预留段，0-99，不要在项目内修改
> - `R-XXX`（Project 段）：项目内自增段，100 起递增
>
> ## 字段说明
>
> ### Severity
> - `[ERROR]` — 违反必拒绝（reject 不可商量）
> - `[WARNING]` — 违反需 `justification` 字段说明，approved-with-justification
> - `[INFO]` — 参考性提醒，非门禁
>
> ### 验证方式（Verification Kind）
> - `code_grep_decisive` — 用 grep 即可判定（pattern 命中或不命中即结论）
> - `semantic_check` — 需语义分析（grep 仅作 fast_fail_filter，命中也未必通过）

---

## S-001 [ERROR] UI 状态更新必须在主线程

**Verification Kind**: `semantic_check`

**触发**: 在 HTTP 回调、定时器回调、FFI 回调、网络客户端 callback、Location/Sensor 等异步回调中直接读写 `@State` / `@Provide` / `@StorageLink` 变量

**症状**: 真机运行时崩溃 "State updates are not performed on the main thread. stateInfo: stateVarDecl_*"

**修复**: 用 `spawn(UIThread) { => ... }` 包裹状态更新；需 `import kit.ArkUI.*`，`UIThread` 是 `MainThreadContext.instance_`

**反例**:
```cangjie
httpRequest.request(url, opts, { err, resp =>
    this.weatherData = parseResponse(resp)  // ❌ 非 UI 线程修改 @State 触发崩溃
})
```

**正例**:
```cangjie
httpRequest.request(url, opts, { err, resp =>
    spawn(UIThread) {
        =>
        this.weatherData = parseResponse(resp)
    }
})
```

**验证指引（semantic_check）**: 枚举 diff 中所有 callback / closure 内的 `@State` 写入。每处验证是否被 `spawn(UIThread) { ... }` 包裹。**grep `spawn\(UIThread\)` 仅作 fast_fail_filter（一次都没出现 → 立刻 FAIL；命中后仍需逐处确认每个 @State 写入都被包裹）**。注意 UI 事件回调（onClick、onChange、onSelect）本身在 UI 线程，无需 spawn。

---

## S-002 [ERROR] 包名必须与目录路径完全对应

**Verification Kind**: `code_grep_decisive`

**触发**: 文件内 `package` 声明与文件所在目录路径不一致

**症状**: 编译器 ICE（NullPointerException / SIGABRT），错误信息不清晰

**修复**: 确保 `package` 声明严格匹配目录结构

**反例**:
```cangjie
// 文件位于 src/main/cangjie/services/auth/AuthService.cj
package ohos_app_cangjie_entry.services  // ❌ 缺 .auth
```

**正例**:
```cangjie
package ohos_app_cangjie_entry.services.auth
```

**验证（grep）**: 对每个修改的 .cj 文件，检查首行 `package` 声明 vs 文件路径。

---

## S-003 [ERROR] 空父目录导致子包被忽略

**Verification Kind**: `code_grep_decisive`

**触发**: 父目录不包含任何 `.cj` 文件，但子目录有 `.cj` 文件

**症状**: 子目录中的符号报 `undeclared identifier`，但文件明明存在

**修复**: 确保每一级目录都至少有一个 `.cj` 文件。父目录无业务代码时，创建占位文件

**反例**:
```
cangjie/data/           ← 无 .cj 文件（空目录）
cangjie/data/api/       ← 有 OpenMeteoClient.cj
// 结果：data.api 包整体被忽略
```

**正例**: 在 `cangjie/data/` 下创建 `data.cj`：
```cangjie
package ohos_app_cangjie_entry.data
```

**验证（grep）**: 对每个修改了 .cj 文件的目录，向上递归确认每级父目录至少有一个 .cj 文件直到 src-dir。

---

## S-004 [WARNING] 新增或移动 .cj 文件后必须清理旧构建产物

**Verification Kind**: `semantic_check`

**触发**: 新增包目录、删除 `.cj` 文件、或移动文件后直接编译

**症状**: ICE 或 stale `.cjo`/`.a` 导致链接错误

**修复**: 编译前清理中间产物：
```bash
rm -rf <target_cangjie_root>/../build/default/intermediates/cj/build/default
```

**验证指引（semantic_check）**: 检查 diff 是否新增/移动了 .cj 文件。若是，确认 commit 流程中包含 build cache 清理步骤。实现时确认已清理即可。

---

## S-005 [ERROR] 禁止在 build() / @Builder 中使用 let 声明

**Verification Kind**: `semantic_check`

**触发**: 在 `build()` 方法或 `@Builder` 标注的函数内部使用 `let` / `var` 定义局部变量

**症状**: 编译报错，提示 UI 描述块内不允许非 UI 表达式

**修复**: 将逻辑提取到 `private func`，在 UI 表达式中只调用该函数

**反例**:
```cangjie
@Builder func buildItem() {
    let name = this.getName()  // ❌ build 块内禁止 let
    Text(name)
}
```

**正例**:
```cangjie
private func getName(): String { ... }

@Builder func buildItem() {
    Text(this.getName())
}
```

**验证指引（semantic_check）**: 在 diff 中识别所有 `func build()` 和 `@Builder func ...` 函数体，扫描是否有 `let` / `var` 声明。

---

## S-006 [ERROR] 整数字面量不能直接传给 ?Length 参数

**Verification Kind**: `semantic_check`

**触发**: 将整数字面量（如 `16`、`44`）直接传给 `.height()`、`.width()`、`.padding()` 等接受 `?Length` 类型的方法

**症状**: 类型不匹配，期望 `?Length` 但收到 `Int64`

**修复**: 使用 `Length.vp(n)` 包装，或先赋值给类型为 Length 的变量再传入

**反例**:
```cangjie
Text("hello").height(44)  // ❌ Int64 不是 ?Length
```

**正例**:
```cangjie
Text("hello").height(Length.vp(44))
```

**验证指引（semantic_check）**: grep `.height(...)` / `.width(...)` / `.padding(...)` / `.margin(...)`，确认参数不是裸 Int 字面量。

---

## S-007 [ERROR] @State 数组必须使用 Array<T> 显式类型

**Verification Kind**: `code_grep_decisive`

**触发**: 使用 `@State` 修饰的数组变量依赖类型推断

**症状**: 编译错误或 @State 变化不触发 UI 刷新

**修复**: 必须使用 `Array<T>` 显式声明类型

**反例**:
```cangjie
@State var items = []  // ❌
```

**正例**:
```cangjie
@State var items: Array<String> = Array<String>()
```

**验证（grep）**: pattern `@State\s+var\s+\w+\s*=\s*\[`（命中 = FAIL）。

---

## S-008 [ERROR] 字符串大小写转换使用 toAsciiLower/toAsciiUpper

**Verification Kind**: `code_grep_decisive`

**触发**: 使用 `toLower()` / `toUpper()` 方法

**症状**: 方法不存在

**修复**: 仓颉标准库使用 `toAsciiLower()` / `toAsciiUpper()`

**验证（grep）**: pattern `\.toLower\(\)` 或 `\.toUpper\(\)`（命中 = FAIL）。

---

## S-009 [WARNING] Swiper / Slider 回调参数类型必须严格匹配

**Verification Kind**: `semantic_check`

**触发**: 回调闭包的参数类型与组件 API 定义不一致

**症状**: 类型推断失败或编译报错

**修复**: 查阅 Cangjie SDK API 声明（`$DEVECO_CANGJIE_HOME/api/modules/*/ohos/*.cj.d`，按组件名 grep，如 `Swiper` / `Slider`），确保回调签名完全匹配

**验证指引（semantic_check）**: 对所有 Swiper / Slider 回调闭包，确认参数类型与 Cangjie SDK API 声明（`.cj.d`）一致。

---

## S-010 [ERROR] HttpData 响应体可能是 ArrayData，不只是 StringData

**Verification Kind**: `semantic_check`

**触发**: 使用 `kit.NetworkKit.http` 的 `httpRequest.request()` 后只 match `HttpData.StringData(s)` 一个分支

**症状**: 真机响应体是 `ArrayData(Array<Byte>)`，落入 `case _` 分支，UI 显示 "Unexpected response format"

**修复**: match `response.result` 时同时处理 `HttpData.ArrayData(bytes)` 分支，用 `String.fromUtf8(bytes)` 转字符串；并加 `case _ => ...` 兜底

**反例**:
```cangjie
match (response.result) {
    case HttpData.StringData(jsonStr) => parse(jsonStr)
    case _ => callback(Error("Unexpected response format"))  // ❌ ArrayData 走这里
}
```

**正例**:
```cangjie
let jsonStr = match (response.result) {
    case HttpData.StringData(s) => s
    case HttpData.ArrayData(bytes) => String.fromUtf8(bytes)
    case _ => ""
}
if (!jsonStr.isEmpty()) { parse(jsonStr) }
```

**验证指引（semantic_check）**: 在所有 `httpRequest.request(...)` 的回调中，验证 `response.result` 的 match 同时覆盖 `StringData` 和 `ArrayData`。

---

## S-011 [ERROR] 主入口 @Entry 类必须在 main_pages.json 注册

**Verification Kind**: `code_grep_decisive`

**触发**: `MainAbility.onWindowStageCreate()` 调用 `windowStage.loadContent("EntryView")` 但 `entry/src/main/resources/base/profile/main_pages.json` 是空对象 `{}`

**症状**: 主页不显示，logcat 报 "WindowInfoReporter cant get singleton" / "is not in continuation or null scene_"

**修复**: 在 `main_pages.json` 注册：
```json
{
  "src": ["EntryView"]
}
```

**验证（grep）**: 检查 `main_pages.json` 的 `src[]` 数组是否包含所有 `loadContent("...")` 引用的 @Entry 类名。

---

## S-012 [ERROR] Preferences 需要 UIAbilityContext，AbilityStage 的 context 不能用

**Verification Kind**: `semantic_check`

**触发**: 在 `AbilityStage.onCreate()` 里直接调用 `Preferences.getPreferences(this.context, ...)`

**症状**: 运行时抛异常，Preferences 无法初始化

**修复**: Preferences 初始化必须放在 `UIAbility.onCreate()`（拿到 `UIAbilityContext`）。如需共享给其他模块，用全局变量保存 `this.context` 后再创建 Preferences

**反例**:
```cangjie
class MyAbilityStage <: AbilityStage {
    public override func onCreate(): Unit {
        Preferences.getPreferences(this.context, opts)  // ❌ AbilityStage 的 context 不行
    }
}
```

**正例**:
```cangjie
class MainAbility <: UIAbility {
    public override func onCreate(want: Want, launchParam: LaunchParam): Unit {
        Preferences.getPreferences(this.context, opts)  // ✅ UIAbility 的 context
    }
}
```

**验证指引（semantic_check）**: 在所有 `Preferences.getPreferences(...)` 调用处，验证 context 来源是 `UIAbility` 而非 `AbilityStage`。

---

## S-013 [ERROR] @Builder 不能修饰 private func

**Verification Kind**: `code_grep_decisive`

**触发**: 在 `@Component` 类内部用 `@Builder private func ...` 定义子构建器

**症状**: 编译报错 "unexpected modifier 'private' on function declaration in block"

**修复**: 去掉 `private` 修饰符，仓颉的 @Builder 函数默认是 component 内可见

**反例**:
```cangjie
@Builder
private func buildHeader() { ... }  // ❌
```

**正例**:
```cangjie
@Builder
func buildHeader() { ... }
```

**验证（grep）**: pattern `@Builder\s+\n?\s*private\s+func`（命中 = FAIL）。

---

## S-014 [ERROR] NavPathInfo 构造必须用命名参数

**Verification Kind**: `code_grep_decisive`

**触发**: 用位置参数调用 `NavPathInfo("name", "param")`

**症状**: 编译报错 "missing argument prefix 'name:' or 'param:' or 'onPop:'"

**修复**: 使用命名参数

**反例**:
```cangjie
this.pageStack.pushPath(NavPathInfo("search", ""))  // ❌
```

**正例**:
```cangjie
this.pageStack.pushPath(NavPathInfo(name: "search", param: ""))
```

**验证（grep）**: pattern `NavPathInfo\s*\(\s*"`（位置参数语法，命中 = FAIL）。

---

## S-015 [ERROR] @Observed 不能定义自定义 init 构造函数

**Verification Kind**: `semantic_check`

**触发**: 给 `@Observed` 修饰的类写自定义 `public init(...)`

**症状**: 编译报错或运行时行为异常

**修复**: 改用普通 class，状态通过 page 的 @State 同步；或用 default constructor

**验证指引（semantic_check）**: 在所有 `@Observed class ...` 定义中，确认没有自定义 `init` 构造函数。

---

## S-016 [ERROR] 禁止用 UInt8.toString() 拼字符（字节解析陷阱）

**Verification Kind**: `code_grep_decisive`

**触发**: 在字节循环中用 `ch.toString()`（`ch` 类型为 `UInt8`）做字符拼接，期望得到字符 `"0"`

**症状**: `UInt8.toString()` 返回的是十进制 ASCII 数值字符串（`'0'.toString()` → `"48"` 而非 `"0"`），导致解析得到垃圾整数

**修复**: 用 `String.fromUtf8(byteArray)` 整体转换，或用 `stdx.encoding.json` 等正经解析库

**反例**:
```cangjie
var numStr = ""
while (...) {
    let ch: UInt8 = json[endIdx]
    numStr += ch.toString()  // ❌ "48" 而非 "0"
}
```

**正例**:
```cangjie
import stdx.encoding.json.*
let v = JsonValue.fromStr(json).asObject()
let temp = v.get("temperature").getOrThrow().asFloat().getValue()
```

**验证（grep）**: pattern `\bch\.toString\(\)` 或更通用 `[A-Za-z_]\w*:\s*UInt8.*\.toString\(\)`（命中 = FAIL）。

---

## S-017 [ERROR] @Component 含默认空闭包参数的回调，实例化时必须传入非空回调

**Verification Kind**: `semantic_check`

**触发**: 一个 `@Component` 类定义了 `var onSearch: ... -> Unit = { _, _ => }` 这种默认空闭包字段，但调用方实例化时没传

**症状**: 运行时回调被调用但什么都不做（如 SearchPage 输入回车没反应）

**修复**: 调用方实例化时必须传入非空闭包；或者 component 在 `aboutToAppear` 中通过共享访问器（如全局 repository）自取依赖，不依赖父级注入

**反例**:
```cangjie
// SearchPage 定义
var onSearch: (String) -> Unit = { _ => }  // 默认空

// index.cj
SearchPage()  // ❌ 没传 onSearch，搜索回车无反应
```

**正例**:
```cangjie
SearchPage(onSearch: { q => this.repo.searchPlace(q, callback) })
```
或者 component 自取依赖：
```cangjie
@Component
class SearchPage {
    private var repo: ?WeatherRepository = None
    protected override func aboutToAppear() {
        this.repo = getOrCreateRepository()
    }
}
```

**验证指引（semantic_check）**: 对每个 `@Component` 类，识别其 `var X: ... -> Unit = { ... }` 默认空闭包字段。在 diff 中扫描该 component 的所有实例化点，确认要么传入非空闭包、要么 component 内部自取依赖（aboutToAppear 中初始化）。

---

<!--
后续追加规则使用 R-100 开始递增。每条规则按上述模板填写所有字段：
- ID + Severity
- Verification Kind
- 触发 / 症状 / 修复
- 反例 / 正例（必填）
- 验证指引（grep pattern 或 semantic_check 推理路径）
-->

## R-100 [ERROR] 自定义组件构造参数在父组件重渲染时不重新同步

**Verification Kind**: `semantic_check`

**触发**: 父组件 `@State` 变化触发自身 build 重跑，期望把新值经构造参数（plain var 或 `@Prop`）传入已存在的子组件实例

**症状**: 父组件自身的属性链（backgroundColor/backgroundImage 等）随状态更新，但子组件内部渲染的文本/条件分支停留在首次构造时的旧值（真机实测：HomeNavView 的城市名/图标不随 Swiper 翻页更新，而父层背景已更新）

**修复**: 用 `ForEach` 包裹子组件、把变化值编进 `keyGeneratorFunc` 的 key —— key 变化即销毁重建子组件，拿到新构造参数；或改用 `@Link`/`@Observed`+`@Publish` 共享对象

**反例**:
```cangjie
// 父 build() 内：
HomeNavView(cityName: this.cityAt(this.currentIndex).name)  // ❌ currentIndex 变了子组件不刷新
```

**正例**:
```cangjie
ForEach(
    ["${this.currentIndex}|${this.cityAt(this.currentIndex).name}"],
    itemGeneratorFunc: {_: String, _: Int64 => HomeNavView(cityName: this.cityAt(this.currentIndex).name)},
    keyGeneratorFunc: {k: String, _: Int64 => k}   // ✓ key 变 → 子组件重建
)
```

**验证指引（semantic_check）**: 找出所有"父 @State 值经构造参数传给子组件、且期望随父刷新"的调用点，确认要么走 ForEach-key 重建、要么子组件通过 @Link/@Observed 共享引用取值。
