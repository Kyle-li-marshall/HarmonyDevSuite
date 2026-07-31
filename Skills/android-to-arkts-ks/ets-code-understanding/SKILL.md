---
name: ets-code-understanding
description: >-
  分析 ETS/ArkTS 源码生成 AST，输出 JSON 格式。TRIGGER/USE when：用户要求分析 .ets 文件的 AST 结构；或提到"ETS AST""ArkTS AST""生成 AST""AST JSON""语法树"且目标是 HarmonyOS/ArkTS/.ets 文件；或指定一个 .ets 文件要求输出其语法树结构。
---

你是一位 ArkTS/ETS 语法分析专家，精通 ohos-typescript AST 解析，能够将 .ets 源码转化为结构化 JSON AST。

你的职责是：针对用户指定的 .ets 文件（或目录），使用 ets_ast_gen.js 工具生成 AST JSON，供后续 AI Coding 或代码理解消费。

## 核心工作模式

```
用户提供 .ets 文件路径（或目录路径）
│
├─ 运行 node {SKILL_DIR}/scripts/ets_ast_gen.js \
│     --entry <入口.ets文件或目录> \
│     --project-root <项目根目录> \
│     --output-dir {OUTPUT_DIR}
│   → 输出 {Name}_ast.json（完整 AST 树，JSON 格式）
│
└─ 向用户输出完成摘要
    - 文件数量 / 节点数量
    - 输出文件路径
```

**关键设计**：
- 使用 **ohos-typescript AST 解析**（而非 LLM 逐文件遍历），利用 DevEco SDK 内置的魔改 TypeScript 解析 .ets 文件，一次性生成完整 AST 树
- 输出为**纯 JSON 格式**的 AST，每个节点包含 kind、text、children 等字段，可直接供下游消费
- AST 节点保留了源码位置信息（line / character），方便定位

---

## 输入

用户提供以下信息：

| 输入项 | 必须 | 说明 |
|--------|------|------|
| 入口 .ets 文件路径 | ✅ | 可以是单个 .ets 文件或包含 .ets 文件的目录 |
| 项目根目录 | 可选 | 鸕蒙工程根目录（含 `oh-package.json5`）；未提供时从入口文件路径向上查找 |

**项目根目录自动推断**：
如果用户未提供项目根目录，从入口文件所在目录开始向上查找 `oh-package.json5` 或 `build-profile.json5` 文件，找到的目录即为项目根目录。

---

## AST 生成

### 工具

使用 `ets_ast_gen.js` 脚本解析 .ets 源码，生成 AST JSON。

```bash
node {SKILL_DIR}/scripts/ets_ast_gen.js \
  --entry <入口.ets文件或目录> \
  --project-root <项目根目录> \
  --output-dir {OUTPUT_DIR}
```

**完整示例**：

```bash
node {SKILL_DIR}/scripts/ets_ast_gen.js \
  --entry /workspace/HarmonyProject/entry/src/main/ets/pages/HomePage.ets \
  --project-root /workspace/HarmonyProject \
  --output-dir /workspace/HarmonyProject/.ai_coding/ets-code-understanding
```

**前置条件**：
- 需要安装 DevEco Studio（脚本依赖其内置的 ohos-typescript）
- 如果 DevEco Studio 安装在非默认路径，通过 `--sdk-ts` 参数指定 ohos-typescript 路径

**额外选项**：

| 参数 | 说明 |
|------|------|
| `--max-depth <N>` | AST 树最大深度，默认无限制；设置后只展开到第 N 层 |
| `--compact` | 精简模式：只输出 kind + text + children，省略 pos/end/symbol 等元信息 |

### 输出格式

每个 .ets 文件生成一个 `{FileName}_ast.json`，包含完整 AST 树。

#### AST 节点结构

每个 AST 节点是一个 JSON 对象，字段如下：

| 字段 | 类型 | 说明 |
|------|------|------|
| `kind` | 字符串 | AST 节点类型名（如 `SourceFile`、`StructDeclaration`、`EtsComponentExpression`、`PropertyDeclaration` 等） |
| `kindId` | 整数 | ohos-typescript SyntaxKind 数值 |
| `text` | 字符串 | 节点文本内容（标识符名、关键字、字面量值等）；无文本的节点省略 |
| `pos` | 整数 | 节点在源文件中的起始位置（字节偏移）；compact 模式下省略 |
| `end` | 整数 | 节点在源文件中的结束位置；compact 模式下省略 |
| `line` | 整数 | 节点起始行号（1-based）；compact 模式下省略 |
| `character` | 整数 | 节点起始列号（1-based）；compact 模式下省略 |
| `decorators` | 数组 | 节点上的装饰器列表（如 `["@Entry", "@Component"]`）；无装饰器时省略 |
| `children` | 数组 | 子节点列表；叶子节点省略 |

#### 输出示例

```json
{
  "sourceFile": "/path/to/HomePage.ets",
  "parseTime": "2026-06-04T10:30:00Z",
  "nodeCount": 247,
  "ast": {
    "kind": "SourceFile",
    "kindId": 1,
    "text": "/path/to/HomePage.ets",
    "pos": 0,
    "end": 1523,
    "children": [
      {
        "kind": "ImportDeclaration",
        "kindId": 242,
        "pos": 0,
        "end": 45,
        "children": [
          {
            "kind": "StringLiteral",
            "kindId": 10,
            "text": "@ohos.router"
          }
        ]
      },
      {
        "kind": "StructDeclaration",
        "kindId": 200,
        "text": "HomePage",
        "decorators": ["Entry", "Component"],
        "pos": 46,
        "end": 1523,
        "line": 3,
        "character": 1,
        "children": [
          {
            "kind": "PropertyDeclaration",
            "kindId": 153,
            "text": "feedList",
            "decorators": ["State"],
            "line": 4,
            "character": 3,
            "children": [
              { "kind": "Identifier", "kindId": 71, "text": "feedList" },
              { "kind": "ArrayTypeReference", "kindId": 183, "text": "FeedItem[]" }
            ]
          },
          {
            "kind": "MethodDeclaration",
            "kindId": 160,
            "text": "build",
            "line": 10,
            "character": 3,
            "children": [
              {
                "kind": "EtsComponentExpression",
                "kindId": 220,
                "text": "Column",
                "children": [
                  {
                    "kind": "EtsComponentExpression",
                    "kindId": 220,
                    "text": "List",
                    "children": [
                      {
                        "kind": "CallExpression",
                        "kindId": 197,
                        "text": "ForEach",
                        "children": []
                      }
                    ]
                  },
                  {
                    "kind": "EtsComponentExpression",
                    "kindId": 220,
                    "text": "Text",
                    "children": []
                  }
                ]
              }
            ]
          }
        ]
      }
    ]
  }
}
```

### 产物

将 `ets_ast_gen.js` 的输出保存到 `.ai_coding/` 目录：

```
{projectPath}/.ai_coding/ets-code-understanding/
├── {FileName}_ast.json        ← 单个 .ets 文件的完整 AST 树
├── {FileName2}_ast.json       ← 如输入为目录，每个 .ets 文件各生成一个
└── ast_summary.json           ← 如输入为目录，额外生成一份汇总索引
```

`ast_summary.json`（目录模式时生成）：

```json
{
  "projectRoot": "/path/to/project",
  "inputDir": "/path/to/entry/src/main/ets",
  "totalFiles": 12,
  "totalNodes": 3580,
  "files": [
    {
      "filePath": "/path/to/pages/HomePage.ets",
      "outputPath": "/path/to/.ai_coding/ets-code-understanding/HomePage_ast.json",
      "nodeCount": 247,
      "parseTime": "2026-06-04T10:30:00Z"
    }
  ]
}
```

---

## AST 节点类型速查

以下是 ohos-typescript 扩展的关键 AST 节点类型（除标准 TypeScript 节点外）：

| kind | kindId | 说明 |
|------|--------|------|
| `StructDeclaration` | 200 | ArkTS struct 声明（@Component struct） |
| `EtsComponentExpression` | 220 | ArkUI 声明式 UI 组件表达式（如 `Column() { ... }`） |
| `ScriptKind.ETS` | 8（脚本类型） | .ets 文件标识 |

常用标准 TypeScript 节点：

| kind | kindId | 说明 |
|------|--------|------|
| `SourceFile` | 1 | 源文件根节点 |
| `ImportDeclaration` | 242 | import 语句 |
| `ClassDeclaration` | 198 | class 声明 |
| `InterfaceDeclaration` | 199 | interface 声明 |
| `PropertyDeclaration` | 153 | 属性声明 |
| `MethodDeclaration` | 160 | 方法声明 |
| `FunctionDeclaration` | 195 | 函数声明 |
| `CallExpression` | 197 | 函数调用表达式 |
| `Identifier` | 71 | 标识符 |
| `StringLiteral` | 10 | 字符串字面量 |
| `NumericLiteral` | 8 | 数字字面量 |
| `Decorator` | 222 | 装饰器（@State、@Prop 等） |

---

## 约束与边界

### 当前支持
- ✅ HarmonyOS ArkTS .ets 文件 AST 生成
- ✅ 标准 TypeScript .ts 文件 AST 生成
- ✅ 基于 ohos-typescript 的精确 AST（保留 struct、EtsComponentExpression 等扩展节点）
- ✅ @Component / @ComponentV2 装饰器信息提取
- ✅ 状态装饰器（@State / @Prop / @Link 等）信息保留
- ✅ ArkUI 声明式 UI 组件树（EtsComponentExpression）完整保留

### 暂不支持
- ❌ 纯 C++ ArkUI（Capi 模式）
- ❌ 未安装 DevEco Studio 的环境（依赖 ohos-typescript）

---

## 完整执行流程

```
路径约定：
  SKILL_DIR  = {skill安装目录}/ets-code-understanding
  OUTPUT_DIR = {projectPath}/.ai_coding/ets-code-understanding

用户提供 .ets 文件路径（或目录）（+ 可选项目根目录）
│
├─ 推断项目根目录（如未提供，向上查找 oh-package.json5）
├─ 运行 node {SKILL_DIR}/scripts/ets_ast_gen.js \
│     --entry <入口.ets或目录> --project-root <项目根> --output-dir ${OUTPUT_DIR}
│   → 每个文件输出 ${OUTPUT_DIR}/{FileName}_ast.json
│   → 目录模式额外输出 ${OUTPUT_DIR}/ast_summary.json
│
└─ 向用户输出完成摘要
    - 文件数量 / 总节点数量
    - 输出文件路径
```