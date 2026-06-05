// 测试用例：detect_non_null_assertion（已删除）
// 已删除：ArkTS 文档明确允许非空断言运算符 `!`（ArkTS语言介绍.md 第 2109 行）
// - `a!.value` 是合法 ArkTS 语法（编译通过，运行时非空则正常访问）
// - `prop!: Type` 仅在 @Sendable 类中禁止，普通类合法
// - 596 个真实 ETS 文件触发 19 次，100% 误报
