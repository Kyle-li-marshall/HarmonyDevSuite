# ArkTS 语法规则速查表

本索引用于快速定位 ArkTS 语言规范和禁用特性相关文档。

**用途**: 检测编译阻断问题（Critical 级别）

---

## 禁用特性清单

## 类型系统规则

### 泛型使用

- `arkts_code_check_references/learning-arkts/ArkTS语言介绍.md`

### 类型断言

- `arkts_code_check_references/learning-arkts/ArkTS语言介绍.md`

### 类型注解

- `arkts_code_check_references/learning-arkts/ArkTS编程规范.md`
- `arkts_code_check_references/learning-arkts/ArkTS语言介绍.md`

## 导入导出规则

- `arkts_code_check_references/learning-arkts/ArkTS编程规范.md`
- `arkts_code_check_references/learning-arkts/ArkTS语言介绍.md`

## 检测决策树

```
代码审查流程：
├─ 检测 any 类型？（含泛型默认值 T=any、约束 T extends any、断言 as any）
│  └─ YES → Critical: 禁止使用 any
├─ 检测 var 声明？
│  └─ YES → Critical: 使用 let/const
├─ 检测 undefined 类型？（: undefined / <undefined>）
│  └─ YES → Critical: 使用 null 或 void 代替
├─ 检测缺失类型注解？
│  └─ YES → Critical: 添加类型注解
├─ 检测禁用全局对象（eval/with/Proxy/Reflect）？
│  └─ YES → Critical: 移除禁用特性
├─ 检测 arguments 对象使用？
│  └─ YES → Critical: 使用 rest 参数 ...args 代替
├─ 检测 CommonJS 语法（require/module.exports）？
│  └─ YES → Critical: 改用 ESM import/export
├─ 检测 Symbol 类型使用？
│  └─ YES → Critical: ArkTS 不支持 Symbol
├─ 检测计算属性名？（obj[dynamicKey]）
│  └─ YES → Critical: 使用固定属性名
├─ 检测函数重载参数列表相同？
│  └─ YES → Critical: 重载必须有不同参数签名
├─ 检测 Worker 文件中的 export 语句？
│  └─ YES → Critical: Worker 文件禁止导出
├─ 检测装饰器组合限制？
│  ├─ @ComponentV2 中使用 V1 装饰器 → Critical: 改用 V2 装饰器
│  ├─ @Once 未搭配 @Param → Critical: 添加 @Param
│  ├─ @ObjectLink 整体赋值 → Critical: 只能修改属性，不能整体赋值
│  ├─ wrapBuilder 传入局部 @Builder → Critical: 只能传入全局 @Builder
│  └─ 持久化存储装饰器与 public/protected 混用 → Critical: 遵循装饰器规范
└─ 检测 ArkUI build()/@Builder 规则？
   └─ YES → Critical: 参见 arkts_code_check_indexes/forbidden-rules-master-index.md
```
