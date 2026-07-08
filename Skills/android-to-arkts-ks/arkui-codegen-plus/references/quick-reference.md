# 生码速查手册

> **领域**：综合速查 | **何时加载**：生码前自检、生码后验证、遇到高频坑点或 ArkTS 编译错误时

---

## P. HarmonyOS 高频坑点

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

> 完整空指针防护、列表性能、资源释放、@ReusableV2 示例见 `stability-performance.md`。

---

## S. ArkTS 编译禁止项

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

> ArkTS 行为差异（`as` 断言运行时校验、禁止动态添加属性、catch 无类型注解等）和 Sendable 并发约束见 `arkts-language.md`。

---

## Q1. "我想要X效果" → 用Y

| 期望效果 | 关键属性/枚举 |
|---|---|
| 内层列表到底后外层接管滚动 | `List.nestedScroll({scrollForward: PARENT_FIRST, scrollBackward: SELF_FIRST})` |
| TextInput 自动获焦弹键盘 | `.enableKeyboardOnFocus(true)`(默认即 true,不设也会弹) |
| 指定某个 TextInput 为初始焦点 | `.defaultFocus(true)` |
| 软键盘弹起不遮挡输入框 | `windowStage.getUIContext().setKeyboardAvoidMode(KeyboardAvoidMode.OFFSET)` |
| 卡片圆角裁剪子内容超出部分 | 父容器 `.clip(true)` + `.borderRadius(12)` |
| 长文本超出显示省略号 | `.maxLines(1)` + `.textOverflow({overflow: TextOverflow.Ellipsis})`（两者必须配合） |
| 图片等比填充不裁剪留白 | `.objectFit(ImageFit.Contain)` |
| SVG 图标着色 | `.renderMode(ImageRenderMode.Template)` + `.fillColor(color)` |
| 列表项 header 吸顶 | `List.sticky(Sticky.Header)` |
| 底部 Tab 导航 | `Tabs({barPosition: BarPosition.End}).barMode(BarMode.Fixed)` |
| 列表滑动到边界无弹簧效果 | `.edgeEffect(EdgeEffect.None)`（List 默认 Spring 会吞掉父容器手势；Scroll 默认 None） |
| Text 内容可复制 | `.copyOption(CopyOptions.LocalDevice)`（默认 None 不可复制） |
| 密码输入框掩码 | `TextInput.type(InputType.Password)`（默认 Normal 不掩码） |
| 表单回车键显示"下一步" | `TextInput.enterKeyType(EnterKeyType.Next)`（默认 Done） |

---

## Q2. "我写了X" → 会产生Y（风险警告）

| 写法 | 真机风险 | 正确做法 |
|---|---|---|
| `Scroll { List {} }` 不加 nestedScroll | 滚动卡死,内层到底后外层不接管 | 加 `.nestedScroll({scrollForward: PARENT_FIRST, scrollBackward: SELF_FIRST})` |
| 多个 TextInput 都不设 defaultFocus | 焦点乱跳到第一个,Tab 顺序混乱 | 指定初始焦点 `.defaultFocus(true)` |
| 嵌套滚动场景 List 用默认 edgeEffect(Spring) | 弹簧效果吞掉父容器手势 | 改 `.edgeEffect(EdgeEffect.None)` |
| Image 不设宽高 | 大图撑爆布局,尺寸跟随图源 | 显式设宽高或用父容器约束 |
| Text 只设 textOverflow 不设 maxLines | 无效,文本仍溢出 | 必须同时设 `.maxLines(n)` |
| `@State` 数组直接 push 后 UI 不刷新 | V1 需 @Observed+@ObjectLink,V2 需 @Trace | 用对应版本的深度观测装饰器 |
| 枚举写字符串 `.scrollBar('auto')` | 编译错误 | 用枚举类型 `.scrollBar(BarState.Auto)` |
| RelativeContainer 子组件不设 .id() | 锚点引用失败,布局堆在左上角 | 每个子组件必须 `.id('xxx')` |
| List 直接放 Text/Image(非 ListItem) | 编译错误/运行异常 | 必须包裹 `ListItem { Text() }` |
| Grid 同时不设 columnsTemplate 和 rowsTemplate | 不滚动,子项按 1 列排列 | 至少设一个模板 |

> 以上条目的机制解释和完整推导见 `behavior/` 和 `component-catalog/` 对应文件。
