# ArkTS 语言要点（与 TypeScript 的关键差异）

> **领域**：语言约束 | **何时加载**：遇到 ArkTS 编译错误或需要了解 TS→ArkTS 行为差异时

> 编译禁止项已统一维护在 SKILL.md S6。本文件聚焦 ArkTS 的**行为差异**（非禁止但容易犯错）和 **Sendable 并发约束**。

## ArkTS 行为差异（非禁止但容易犯错）

| 差异 | 说明 |
|------|------|
| `as` 类型断言 | 错误的 `as` 会抛 ClassCastException（不同于 TS 的编译期擦除） |
| 禁止动态添加属性 | 类字段必须在类体中声明，不能运行时新增 |
| 禁止稀疏数组 / `Array(length)` | 数组必须初始化具体元素 |
| catch 参数无类型注解 | `catch (error)` 不写类型 |
| async 函数必须标注返回类型 | `async foo(): Promise<void> {}` 而非 `async foo() {}` |
| 不允许匿名函数 | 箭头函数可以用，但裸 `function() {}` 不行 |

## Sendable 并发约束

使用 TaskPool/Worker 多线程时：
- `@Concurrent` 函数不能访问闭包变量，所有数据通过参数传入
- Sendable 类必须实现 `ISendable`，字段用 `@Sendable` 标记
- 只有 Sendable 对象可跨线程引用传递，普通对象序列化拷贝
- 详细并发模式见 `references/concurrency-patterns.md`
