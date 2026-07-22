# React JSX 编译修复 Skill

## 适用场景

此 skill 在 Figma to ArkUI 流水线的 **React 预览编译修复循环** 中被调用。当 `react-preview` 节点（平台执行 npm run build）失败后，Agent 被调用来修复 React JSX 编译错误，不重做完整的翻译流程。

## 输入

1. **build_errors.json** — 平台写入的编译错误列表，路径由 prompt_override 注入（位于 fix-loop 输出目录 `<task_dir>/react-preview/round-N/` 下）：
   ```json
   {
     "round": 1,
     "project_path": "<task_dir>/react_preview",
     "jsx_path": "<task_dir>/react_preview/src/figma/FigmaNode.jsx",
     "assets_dir": "<task_dir>/react_preview/public/assets",
     "available_assets": ["figma_image_hero_ref.png", "figma_vector_root_8_8274.svg"],
     "errors": [
       {"file": "src/figma/FigmaNode.jsx", "line": 0, "message": "..."}
     ]
   }
   ```
2. **React 工程** — `<task_dir>/react_preview/`，Agent 读取并修改其中的 `src/figma/FigmaNode.jsx`
3. **静态资源目录** — `<task_dir>/react_preview/public/assets/`，包含已复制好的图片和 SVG 文件
4. **fix-loop 输出目录** — `<task_dir>/react-preview/round-N/`，Agent 在此目录写 `fix_report.json`（与 `build_errors.json` 同目录）

## 执行流程

### 步骤 1：读取编译错误

读取 `build_errors.json`，理解每个错误的错误信息和文件位置。

### 步骤 2：定位并修复

常见错误类型及修复策略：

#### 2.1 资源路径错误

MCP 生成的 JSX 中图片路径可能不正确（如相对路径、绝对路径、或变量引用）。

- **错误示例**：`<img src="./figma_image_hero_ref.png" />`
- **修复为**：`<img src="/assets/figma_image_hero_ref.png" />`
- 参考 `build_errors.json` 中的 `available_assets` 列表，确保文件名匹配

#### 2.2 JSX 语法错误

- 未闭合标签
- 属性名不规范（如 `class` → `className`）
- 样式对象格式错误

#### 2.3 导入/导出错误

- 缺少 import 语句
- 默认/命名导出不匹配
- 文件扩展名问题

### 步骤 3：写修复报告

将修复结果写入 `fix_report.json`（与 `build_errors.json` 同目录）：
```json
{
  "round": 1,
  "errors_addressed": ["Error: Cannot resolve module ./figma_image_hero_ref.png"],
  "files_modified": ["src/figma/FigmaNode.jsx"],
  "fix_summary": "Fixed asset paths to use /assets/ prefix"
}
```

## 约束规则

- **禁止**重写整个 JSX 文件，只做局部最小修复
- **禁止**简化 UI 结构、删除真实内容、替换成占位块
- **禁止**调用 MCP 工具进行构建（平台负责构建）
- **禁止**修改 `src/App.jsx`、`src/main.jsx` 等模板文件，只修改 `src/figma/FigmaNode.jsx`
- 静态资源路径必须使用 `/assets/<filename>` 格式（Vite public 目录约定）
- 保持已生成的 DOM 结构和样式不变，只修复编译错误
