# ArkTS 编译错误诊断手册

**用途**: 快速诊断编译失败原因并提供修复方案

---

## 常见编译错误映射表

| 错误模式 | 根本原因 | 修复方案 | 参考文档 |
|---------|---------|---------|----------|
| 使用 any 类型 | ArkTS 禁止 any 类型以保证类型安全 | 使用具体类型或接口 | `arkts_code_check_references/应用框架/ArkTS（方舟编程语言）/ArkTS编译工具链/方舟字节码/方舟字节码基本原理.md` |
| 使用 var 声明 | ArkTS 仅支持 let 和 const | 将 var 替换为 let 或 const | `arkts_code_check_references/应用框架/ArkTS（方舟编程语言）/ArkTS编译工具链/ArkGuard字节码混淆工具/ArkGuard字节码混淆原理及功能.md` |
| 使用 undefined 类型 | ArkTS 不允许将 undefined 作为类型声明 | 使用 `null` 或 `void` 代替 | `arkts_code_check_references/learning-arkts/ArkTS语言介绍.md` |
| 使用 arguments 对象 | ArkTS 不支持 arguments 对象 | 使用 rest 参数 `...args: T[]` 代替 | `arkts_code_check_references/learning-arkts/ArkTS语言介绍.md` |
| Worker 文件包含 export 语句 | Worker 文件不能向外导出成员 | 移除 export 关键字，Worker 文件仅供内部使用 | `arkts_code_check_references/应用框架/ArkTS（方舟编程语言）/ArkTS并发/` |
| @ObjectLink 变量整体赋值 | @ObjectLink 是只读引用，不允许整体替换 | 修改对象的具体属性而非整体赋值 | ArkUI状态管理文档 |
| @Once 未搭配 @Param 使用 | @Once 只能修饰同时有 @Param 的属性 | 同时添加 `@Param @Once` 双装饰器 | ArkUI装饰器文档 |
| @ComponentV2 中使用 V1 状态装饰器 | V1/V2 状态管理体系不兼容 | 改用对应的 V2 装饰器（如 @Local、@Param） | ArkUI状态管理V2文档 |
| 持久化存储装饰器使用不当 | 持久化装饰器有严格的使用限制 | 不与 public/protected 混用，不修饰 Function 类型，必须本地初始化 | ArkUI持久化存储文档 |
| wrapBuilder 传入局部 @Builder | wrapBuilder 只能包装全局 @Builder 函数 | 将 @Builder 函数声明移到全局作用域 | ArkUI Builder文档 |
| 函数重载参数列表相同 | ArkTS 不允许多个重载签名有相同参数列表 | 确保每个重载签名的参数类型或数量不同 | `arkts_code_check_references/learning-arkts/ArkTS语言介绍.md` |

## 通用诊断流程

1. **识别错误类型**: 类型错误、语法错误、导入错误
2. **定位问题代码**: 查看错误信息中的文件路径和行号
3. **查找根本原因**: 使用本手册映射表查找对应规则
4. **应用修复方案**: 按照建议修改代码
5. **验证修复**: 重新编译确认问题解决
