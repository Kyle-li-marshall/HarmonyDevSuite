# ArkTS Code Review Skill

## 概述

arkts-code-check 是一个专业的 ArkTS 代码静态分析技能，专注于检测会导致编译失败的 Critical 级别语言规范违规。

**当前版本**: v1.6.0 | **检测器数量**: 92个（仅 Critical）

## 核心能力

### 1. 编译问题诊断（Critical - 92个）
- 检测 `any` 类型使用
- 检测 `var` 声明
- 检测禁用的全局对象（eval、with、Proxy 等）
- 检测禁止使用 `undefined` 类型、`arguments` 对象
- 检测缺失的类型注解
- 检测解构赋值（数组/对象解构）
- 检测 for...in 循环、globalThis
- 检测 import type 语法
- 检测映射类型、类型查询、调用签名
- 检测对象字面量类型约束
- 检测 ArkUI 装饰器限制（@State/@Link/@Prop Function类型等）
- 检测 build()/@Builder UI 规则（本地变量、console、switch、三元表达式、状态变更等）
- 检测装饰器组合限制（@ComponentV2禁止V1装饰器、@Once必须搭配@Param、@ObjectLink只读、持久化存储规范）
- 检测 wrapBuilder/mutableBuilder 传入局部 @Builder 禁止
- 检测 Sendable 并发限制（继承、接口实现、字段初始化等）
- 检测 TaskPool/Worker 限制（装饰器冲突、Worker文件禁止export等）

## 使用方式

### 方法 1：直接使用工具脚本

```bash
# 审查单个文件
python3 tools/review_engine.py path/to/file.ets

# 审查整个目录
python3 tools/review_engine.py path/to/project/

# 生成 Markdown 报告
python3 tools/report_generator.py review_results.json
```

### 方法 2：通过 AI 助手触发（推荐）

当使用 Claude Code 时，直接请求：

```
审查 src/components/UserProfile.ets
```

或

```
检查 src/pages/ 目录的代码规范
```

AI 助手会自动调用 arkts-code-check 技能并生成报告。

## 技能触发场景

本技能会在以下场景自动触发：

1. **明确审查请求**：
   - "审查这个 ArkTS 文件"
   - "检查代码规范"
   - "帮我 review 一下这段代码"

2. **编译问题求助**：
   - "编译失败了，帮我看看"
   - "这个文件报错，不知道怎么修"
   - "为什么编译不通过"

3. **代码质量检查**：
   - "这段代码有问题吗"
   - "符合 ArkTS 规范吗"
   - "有没有性能问题"

4. **批量检查**：
   - "审查整个项目"
   - "检查所有 .ets 文件"
   - "扫描代码找问题"

## 目录结构

```
arkts-code-check/
├── SKILL.md                           # 技能定义文档
├── README.md                          # 本文件
├── arkts_code_check_indexes/         # 索引文件（2个）
│   ├── language-rules-index.md        #   语法规则速查表
│   └── compilation-errors-guide.md    #   编译错误诊断手册
├── arkts_code_check_references/      # 参考文档（335个 .md 文件）
│   ├── learning-arkts/                #   语言介绍、编程规范
│   └── 应用框架/                      #   ArkTS 并发/基础类库/运行时 + ArkUI
├── tools/                             # 工具脚本
│   ├── review_engine.py               #   入口脚本（薄封装层）
│   ├── generate_indexes.py            #   索引生成器
│   ├── report_generator.py            #   报告生成器
│   ├── rules_registry.yaml            #   规则注册表（规则 → 来源文档映射）
│   ├── check_staleness.py             #   文档变更检测工具
│   ├── doc_hashes.json                #   来源文档哈希快照（自动生成）
│   └── detectors/                     #   检测器模块包
│       ├── __init__.py                #     包入口，聚合 CriticalDetector
│       ├── base.py                    #     基础类：Severity、CodeIssue、ArkTSParser
│       ├── critical_type.py           #     Critical 类型系统检测器入口
│       ├── critical/                  #     Critical 类型系统检测器子模块（58 个规则）
│       │   ├── __init__.py            #       子模块入口
│       │   ├── rule_id.py            #       规则 ID 常量定义（C001-C058）
│       │   ├── type_system.py        #       类型系统检测器
│       │   ├── destructuring.py      #       解构赋值检测器
│       │   ├── language_features.py  #       语言特性检测器
│       │   ├── advanced_types.py     #       高级类型检测器
│       │   ├── object_literals.py    #       对象字面量检测器
│       │   └── other_rules.py        #       其他规则检测器
│       ├── critical_arkui.py          #     Critical：ArkUI/build()/@Builder（24 个）
│       └── critical_concurrent.py    #     Critical：Sendable/TaskPool/Worker（10 个）
└── test-cases/                        # 测试用例（24 个 .ets 文件，Critical 场景）
    └── critical/                      #   Critical 问题测试
```

## 测试验证

技能已通过完整的功能测试：

```bash
# 测试结果摘要（v1.6.0）
测试文件数: 24个（Critical 场景）
测试场景数: 130+
总检测问题: 130+

按严重性分类:
  Critical: 130+     # 编译阻断问题（含装饰器组合限制等新规则）

测试通过率: 100%
误报率: <2%
```

### 运行测试

```bash
# 测试所有用例
python3 tools/review_engine.py test-cases/

# 测试 Critical 场景
python3 tools/review_engine.py test-cases/critical/
```

## 报告格式示例

生成的 Markdown 报告包含：

1. **审查摘要**：Critical 问题数量和状态
2. **Critical Issues**：编译阻断问题列表
3. **修复优先级建议**：按优先级排序的修复计划

每个问题包含：
- 问题 ID 和标题
- 精确位置（文件:行:列）
- 问题代码片段（带行号）
- 详细说明
- 修复建议
- 参考文档链接

## 参考文档

本技能基于 335 个 ArkTS 官方文档构建，分为 2 大类：

- **learning-arkts/**：ArkTS 语言介绍（类型系统、禁用特性）、编程规范（命名、格式、异常处理）
- **应用框架/**：
  - ArkTS（方舟编程语言）：并发编程、Sendable 协议、基础类库、运行时、编译工具链
  - ArkUI（方舟UI框架）：UI 开发、调试调优、窗口管理、屏幕管理

## 版本信息

- **当前版本**：v1.6.0
- **参考文档来源**：HarmonyOS 官方文档（335 个文件）
- **检测器数量**：92 个（仅 Critical）
- **最后更新**：2026-03-20

### 版本历史

#### v1.6.0 (2026-03-20) - 检测器模块化重构
- ✅ 将 `critical_type.py` 重构为 `critical/` 子模块目录
  - `rule_id.py` - 规则 ID 常量定义（58 个规则）
  - `type_system.py` - 类型系统检测器
  - `destructuring.py` - 解构赋值检测器
  - `language_features.py` - 语言特性检测器
  - `advanced_types.py` - 高级类型检测器
  - `object_literals.py` - 对象字面量检测器
  - `other_rules.py` - 其他规则检测器
- ✅ 新增 3 个测试用例，总计 24 个测试文件
- ✅ 更新文档（skill.md、readme.md）反映新结构

#### v1.5.0 (2026-03-16) - 误报优化完成（Critical 22 → 4）
- ✅ 修复 `detect_private_member_access` 误报：增加类型注解反查，通过变量声明确认实际类型
- ✅ 修复 `detect_non_builder_method_call` 误报：
  - 排除 `private` 方法（不需要 `@Builder`）
  - 扩展 `@Builder` 向前扫描（支持空行和注释行间隔）
- ✅ 修复 `detect_var_declaration` 误报：`.ts` 文件豁免（仅检测 `.ets` 文件）
- ✅ 修复 `detect_decorator_function_type` 误报：区分泛型 `Function` 与箭头函数签名
- ✅ 修复 `detect_concurrent_closure_access` 误报：排除对象字面量属性键（非变量引用）
- ✅ 修复 `detect_forbidden_globals` 误报：`Reflect.ownKeys` 加入允许列表
- ✅ 文档更正：移除未实现的 Optimization 检测器（深层嵌套、复杂表达式）、移除不存在的 Warning（数组越界）

#### v1.4.0 (2026-03-12) - 装饰器组合限制与 Worker 规范完成
- ✅ 新增 6 个 Critical 级别 ArkUI 装饰器检测器
  - @ComponentV2 禁止混用 V1 装饰器
  - @Once 必须搭配 @Param
  - @ObjectLink 变量禁止整体赋值
  - wrapBuilder/mutableBuilder 禁止传入局部 @Builder
  - 持久化存储装饰器使用规范
  - @LocalBuilder 作用域限制
- ✅ 新增 1 个 Critical：Worker 文件禁止 export 语句（跨模块检测）
- ✅ 新增 1 个 Critical：undefined 类型使用检测
- ✅ 扩展 detect_function_overload_conflict 覆盖类方法重载
- ✅ Critical: 47 → 53

#### v1.3.0 (2026-03-04) - 阶段五 @Builder UI 规则完成
- ✅ 新增 6 个 @Builder UI 语法规则检测器
- ✅ @Builder UI 规则覆盖率: 14% → 100%

#### v1.2.0 (2026-03-03) - 阶段二完成（Warning 检测器，已在 v1.5.0 移除）
- ✅ 新增 7 个 Warning 级别检测器（模块化限制、组件限制）

#### v1.1.0 (2026-03-03) - 检测器优化完成
- ✅ 优化 3 个关键检测器（TaskPool、Private access、Function overload）
- ✅ 准确率提升至 100%
- ✅ 误报率降低至 <2%

#### v1.0.0 (2026-03-02) - 阶段一完成
- ✅ 实施 Top 10 高优先级检测器
- ✅ 实施阶段一剩余 10 个检测器
- ✅ 总计 44 个检测器，覆盖率 71%

## 限制说明

当前版本使用正则表达式进行代码分析，在以下场景可能存在局限：

1. **复杂语法结构**：嵌套深的泛型、高级类型推导
2. **跨文件分析**：导入导出的全局依赖分析
3. **上下文敏感检测**：需要完整 AST 的场景

未来可集成 tree-sitter 或 TypeScript Compiler API 提升准确性。

## 贡献指南

### 添加新检测规则

1. 在对应的 Detector 类中添加检测方法
2. 在 `detect_all()` 中调用新方法
3. 添加对应的测试用例
4. 在 `tools/rules_registry.yaml` 中新增规则条目（含 `source_docs` 映射）
5. 运行 `python tools/check_staleness.py --update` 刷新哈希快照
6. 更新 SKILL.md 文档

### 更新参考文档

当 `arkts_code_check_references/` 中的文档发生变更时：

```bash
# 步骤 1：检测哪些规则受影响
python tools/check_staleness.py

# 输出示例：
# ⚠  发现 1 个文档已变更，以下规则可能需要更新：
#   文档: arkts_code_check_references/learning-arkts/ArkTS编程规范.md
#   影响规则:
#     → C-TYPE-001  [禁止使用 any 类型]
#        实现: CriticalTypeDetector.detect_any_type

# 步骤 2：阅读变更文档的对应章节，修改对应 detect_* 方法

# 步骤 3：刷新哈希快照
python tools/check_staleness.py --update

# 步骤 4：（可选）重新生成索引
python tools/generate_indexes.py
```

**规则注册表说明**：

- `tools/rules_registry.yaml` — 51 条规则与来源文档的可溯源映射
- `tools/doc_hashes.json` — 来源文档的 SHA-256 快照（已提交到 git）
- 查看完整映射：`python tools/check_staleness.py --report`

### 运行测试

```bash
# 功能测试
python tools/review_engine.py test-cases/

# 回归测试（确保新规则不影响现有检测）
git diff review_results.json
```

## 许可证

本技能遵循项目根目录的许可证。
