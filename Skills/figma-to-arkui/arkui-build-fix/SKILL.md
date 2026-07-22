# React-to-ArkUI 构建修复 Skill

## 适用场景

此 skill 在 Figma to ArkUI 流水线的**构建修复循环**中被调用。当 `build` 节点（平台执行 deveco-mcp build_project）失败后，ui-generate 节点会被重置并切换到此 skill，Agent 只负责修复 ArkTS 编译错误，不重做完整的翻译流程。

## 输入

1. **build_errors.json** — 平台写入的编译错误列表，路径由 prompt_override 注入：
   ```json
   {
     "round": 1,
     "errors": [
       {"file": "entry/src/main/ets/pages/Index.ets", "line": 42, "message": "..."}
     ]
   }
   ```
2. **ArkUI 工程** — `{workspace}/{task_id}/Myapplication/`，Agent 读取并修改其中的 `.ets` 文件
3. **references/arkui-common-issues.md** — 常见问题 checklist（6 项 FAQ + 代码示例）
4. **references/arkui-knowledge-base/api-cards/*.md** — 组件 API 文档

## 执行流程

### 步骤 1：读取编译错误

读取 `build_errors.json`，理解每个错误的文件位置、行号和错误信息。

### 步骤 2：定位并修复

- 读取 `references/arkui-common-issues.md`，按 FAQ 定位问题类别
- 如涉及具体组件 API，读取对应的 `references/arkui-knowledge-base/api-cards/*.md`
- 正向定位并修复具体错误，保持已归纳出的页面结构、组件选择和视觉层级

### 步骤 3：写修复报告

将修复结果写入 `build_fix_report.json`（路径由 prompt_override 注入）：
```json
{
  "round": 1,
  "errors_addressed": ["Error: ... (Index.ets:42)"],
  "files_modified": ["entry/src/main/ets/pages/Index.ets"],
  "fix_summary": "Changed ..."
}
```

## 约束规则

- **禁止**为了通过构建而简化 UI 结构、删除真实内容、替换成占位块、降级高阶组件或重写整个页面
- **禁止**调用 MCP 工具进行构建（平台负责构建）
- **禁止**重做 react-to-arkui 的完整翻译流程（项目分析/需求澄清/实现）
- 只做局部最小修复，保持已生成的代码结构和资源不变
