---
name: react-preview-setup
description: Clone React 预览模板工程，接入 Figma 导出的 JSX 代码和资源目录。
---

# React Preview Setup

Clone React 预览模板工程，把 Figma 导出的 JSX 代码和 `.figma-to-code/` 资源接入工程。

## 输入

- jsx 文件路径（上游 figma-fetch 节点产出）
- `.figma-to-code/` 资源目录路径（上游 figma-fetch 节点产出）

## 工作流

### 1. Clone React 模板工程

在工作目录执行：

```bash
git clone https://gitcode.com/OpenHarmonyToolkitsPlaza/ReactDomeTemplate.git ./react-preview
```

### 2. 接入 JSX 代码

模板工程入口 `src/App.jsx`。把上游产出的 jsx 内容包装成 React 函数组件，覆盖 `src/figma/FigmaComponent.jsx`：

```jsx
function FigmaComponent() {
  return (
    {/* 上游 jsx 内容 */}
  )
}

export default FigmaComponent
```

注意 jsx 文件是裸 DOM（`<div>...</div>`），不是函数组件，必须包装后才能接入。

### 3. 接入资源目录

把上游产出的 `.figma-to-code/` 目录复制（或软链接）到 React 工程根目录下。jsx 文件里的图片引用是相对路径 `.figma-to-code/cache/assets/...`，必须在工程根目录下保留这个目录结构。

### 4. 编译验证

在 React 工程根目录执行：

```bash
npm install
npm run build
```

编译失败时，检查 jsx 语法错误、资源路径错误、import/export 错误，做最小修复后重新编译。最多 3 轮。

### 5. 写结果

将工程路径、接入信息和编译结果写入 `${outputs.result}`：

```json
{
  "project_path": "<react-preview 工程路径>",
  "jsx_path": "<接入后的 jsx 路径>",
  "cache_dir": "<接入后的 .figma-to-code 路径>",
  "build_passed": true,
  "build_dir": "<dist 目录路径>"
}
```

## 约束

- 禁止修改 jsx 代码结构、UI 布局等内容，只对 jsx 代码做最小包装适配，例如用个 function 包装
- `.figma-to-code/` 目录必须保留在工程根目录下，保证 jsx 里的相对资源路径有效
- 编译失败时只做局部最小修复，不重写整个 jsx 文件
- 禁止为了通过编译删除真实内容、替换为占位块或简化 UI 结构
