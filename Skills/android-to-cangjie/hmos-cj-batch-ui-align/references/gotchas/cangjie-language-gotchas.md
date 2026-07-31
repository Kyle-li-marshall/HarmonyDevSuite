# 仓颉语言语法陷阱

> Java/Kotlin → 仓颉（Cangjie）语言层迁移的高频坑。转换任何 `.cj` 代码前过一遍。

---

## 1. 枚举定义语法

仓颉枚举成员用 `|` 起始（不是 `case`），带关联值也用 `|`。

| ❌ 错误（Java/Kotlin/Swift 风格） | ✅ 正确（仓颉） |
|---|---|
| `enum Weather { case Celsius; case Fahrenheit }` | `enum Weather { \| Celsius \| Fahrenheit }` |
| `case Year(Int)` | `\| Year(Int)` |

报错：`expected '|'` 或语法解析失败。

---

## 2. match 分支必须带枚举类型名前缀

仓颉 `match` 分支用 `case EnumName.Member =>`，**不能**像 Swift 那样省略枚举名写 `case .Celsius =>`。

- ❌ `match (w) { case .Celsius => ... }`
- ✅ `match (w) { case Weather.Celsius => ... }`

**字符串 match 用 `case _` 兜底**（无需穷尽）：
```cangjie
match (name) {
    case "ic_cloudy" => @r(app.media.ic_cloudy)
    case _ => @r(app.media.ic_cloudy)   // 兜底
}
```

---

## 3. 枚举比较用 match，不要用 `==`

仓颉枚举（尤其带关联值的）用 `==` 比较容易踩坑，规范写法是 `match`：

- ❌ `if (state == State.Loading) { ... }`
- ✅ `match (state) { case State.Loading => ... case _ => ... }`

> 简单无关联值枚举在某些版本可 `==`，但为统一与安全，迁移时一律用 `match`。

---

## 4. Option 类型：`?String` 而非 `String?`

仓颉的可空类型语法是把 `?` 放在类型**前面**。

| ❌ 错误 | ✅ 正确 |
|---|---|
| `String?` | `?String` |
| `Int?` | `?Int` |

可空解包用 `match`，不用 `if let`：
```cangjie
match (opt) {
    case Some(x) => // 使用 x
    case None => // 空值分支
}
```

---

## 5. 包导入：一律通配符整包导入

**用户明确偏好**：所有 `import` 用 `.*` 整包导入，不逐个写。逐个导入啰嗦且易漏（漏导宏/类型 → `undeclared identifier`）。

| ❌ 错误 | ✅ 正确 |
|---|---|
| `import ohos.component.Column` | `import ohos.component.*` |
| `import ohos.state_macro_manage.Component` | `import ohos.state_macro_manage.*` |
| `import ohos.component.AppResource` | `import kit.LocalizationKit.*` |

生成/修改 `.cj` 文件时：把已有逐个 `import 包.X` 合并为 `import 包.*`；新文件顶部直接用通配符。

---

## 6. 函数返回类型标注：用 `:` 不用 `->`

仓颉函数签名返回类型用冒号，参数列表也是 `(name: Type)`。

| ❌ 错误（Rust/Swift 风格） | ✅ 正确（仓颉） |
|---|---|
| `func foo() -> Int` | `func foo(): Int` |
| `func add(a: Int, b: Int) -> Int` | `func add(a: Int, b: Int): Int` |

---

## 7. 默认参数：仅命名参数可有默认值，用 `!` 标记

仓颉中**只有命名参数**（用 `!` 声明）才能有默认值。位置参数不能有默认值。

- ❌ `func foo(p: String = "x")`（位置参数带默认值）
- ✅ `func foo(p!: String = "x")`（命名参数带默认值）

调用时命名参数用 `foo(p: "y")`。

---

## 8. 类构造调用：位置参数 vs 命名参数

普通类构造用位置参数；命名参数需在形参处用 `!` 声明、调用处用 `name: value`。

| 场景 | 写法 |
|---|---|
| 纯位置参数 | `MyClass(value)` |
| 混合 | `MyClass(value, named!: v)` |
| 全命名 | `MyClass(a!: v1, b!: v2)` |

> 注意：**UI 组件构造**是特例，见 [cangjie-ui-gotchas.md](./cangjie-ui-gotchas.md) §「组件构造用命名参数」——组件构造全用命名参数，但形参处**不写 `!`**（由 `@Component` 宏处理）。

---

## 9. 数组字面量用 `[...]`

- ❌ `Array<String>("a", "b")` 或 `Array<String>(["a","b"])` 作为字面量
- ✅ `["a", "b"]`（类型可推断时）；需显式类型 `Array<String>(["a", "b"])` 或 `var xs: Array<String> = ["a", "b"]`

---

## 10. `toString()` 在枚举上需 `override`

枚举若要打印/转字符串，`toString()` 方法必须加 `override`，否则报 `should implement interface ToString`。

- ❌ 枚举里 `func toString(): String { ... }`
- ✅ 枚举里 `override func toString(): String { ... }`

> 这是 2026-06-24 实战遇到的第 1 类编译错误（`WeatherModels.cj` 5 个枚举）。

---

## 11. 导入名易错：`TextAlign` 不是 `TextAlignment`

仓颉 ArkUI 的文本对齐枚举是 `TextAlign`（不是 `TextAlignment`）。`Align` 在 `ohos.component` 下并非有效符号（旧代码误导入会报 `not accessible in ohos.component`）。

- ❌ `import ... TextAlignment` / 使用 `TextAlignment.Center`
- ✅ `TextAlign.Center`（随 `import ohos.component.*` 引入）

> 2026-06-24 第 2 类错误，6 个文件踩中。

---

## 12. 三元运算符 `?:` 在 仓颉 DSL 中不支持——改用 `if-else` 表达式

仓颉的 DSL（`build()` 方法中的组件描述代码）**不支持三元运算符 `cond ? a : b`**，会报 `expected '.', '(', '[', '{' or '?' after '?'` 和 `expected operator or end of expression, found ":"`。必须改用 `if (cond) { a } else { b }` 表达式。

- ❌ 三元运算符：
  ```cangjie
  Text(this.title)
      .fontColor(index == 0 ? 0xFF212121 : 0xFFA4A4A4)   // 编译错误
  ```
- ✅ `if-else` 表达式：
  ```cangjie
  Text(this.title)
      .fontColor(if (index == 0) { 0xFF212121 } else { 0xFFA4A4A4 })
  ```

**常见场景**：组件参数（如 `.fontColor()`、`.backgroundColor()`）中的条件值、`@Component` 构造调用中的条件参数。

```cangjie
// 组件构造参数中也需用 if-else
HourlyWeatherView(
    maxTemp: if (this.data.daily.size > 0) { this.data.daily[0].tempMax } else { "" },
    // ...
)
```

> 2026-07-13 实战验证：`WeatherContentPage.cj` 中 3 处三元运算符、`HomeNavView.cj` 中 1 处，全部改为 `if-else` 后编译通过。
> **注意**：此限制仅出现在 UI DSL 上下文中（`build()` 方法内）。普通仓颉函数中的三元运算符可能正常工作，但迁移时建议统一用 `if-else` 避免混淆。

---

## 13. `Array<T>` 构造函数需要双参数：`(size, init)`

仓颉的 `Array<T>(size: Int64, init: (Int64) -> T)` 构造函数**需要 2 个参数**：数组大小和初始化函数。不能只传一个参数。

- ❌ 只传一个参数：
  ```cangjie
  Array<Int64>(this.totalPages)    // 报错：expected 2 arguments, found 1
  ```
- ✅ 传入大小和初始化函数：
  ```cangjie
  Array<Int64>(this.totalPages, { i: Int64 => i })
  ```

**常见场景**：用 `ForEach` 渲染固定数量的指示器（如分页圆点）时，需要一个范围数组作为数据源。

```cangjie
// 分页指示器
ForEach(Array<Int64>(this.totalPages, { i: Int64 => i }), { _: Int64, index: Int64 =>
    Row {}
        .width(6.vp).height(6.vp)
        .borderRadius(3)
        .backgroundColor(if (this.currentPage == index) { 0xFFFAFAFA } else { 0xFFCCCCCC })
})
```

> 2026-07-13 实战验证：`HomeNavView.cj` 中 `Array<Int64>(this.totalPages)` 改为 `Array<Int64>(this.totalPages, { i: Int64 => i })` 后编译通过。

---

## 参考与交叉链接

- 语言层查询用 Context7 `/cangjielanguage/cangjie_docs`（**不要**与 UI 库混用）。
- UI 相关陷阱见 [cangjie-ui-gotchas.md](./cangjie-ui-gotchas.md)。
- **状态宏（@State/@Prop/@Link/@Builder）展开报错**（`undeclared identifier`/`None` 歧义/跨包引用失败）的解法见 [cangjie-ui-gotchas.md](./cangjie-ui-gotchas.md) §A2/A2b。**禁止弃用状态宏改 `var`/内联绕过编译错误**（产出静态死页面、丢失组件复用）。
- 速查简版见 `../../SKILL.md`「常见语法陷阱」表与 `../conversion-procedure.md`。
