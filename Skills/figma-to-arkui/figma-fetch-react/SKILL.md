---
name: figma-fetch-react
description: 从 Figma 链接获取 React JSX 代码、参考截图和 Figma 元信息，通过 anchor-d2c-mcp CLI 调用 Figma REST API。
---

# Figma Fetch React

从 Figma 设计稿获取 React/Tailwind JSX 代码、参考截图和 Figma 节点元信息。

## 输入

- 一个包含 node-id 的 Figma URL

## 工作流

### 1. 校验输入

URL 必须包含 `node-id` 参数。不包含时停止并报告错误。

### 2. 在输出目录下执行 CLI

工作目录设为节点 outputs 目录（`${outputs.jsx}` 所在目录），`--workspace-root` 指向该目录。这样 `.figma-to-code/` 资源目录和 jsx 文件的相对位置保持不变。

获取 JSX 代码：

```bash
anchor-d2c-mcp convert "<figma-url>" --workspace-root <outputs-dir> --framework Tailwind --generation-mode jsx
```

JSON 返回代码文件路径：`{"code": ".figma-to-code/cache/generated/<hash>/tailwind.jsx", "warnings": [...]}`

获取参考截图：

```bash
anchor-d2c-mcp screenshot "<figma-url>" --workspace-root <outputs-dir> --scale 2
```

截图写入 `.figma-to-code/cache/screenshot/<fileKey>/<nodeId>/preview_2x.png`。

### 3. 复制关键产物到输出目录根

`.figma-to-code/` 目录保留原位（保证 jsx 里的相对资源路径有效），把关键文件复制到 outputs 根目录：

- jsx：从 `.figma-to-code/cache/generated/<hash>/tailwind.jsx` 复制到 `${outputs.jsx}`
- 截图：从 `.figma-to-code/cache/screenshot/<fileKey>/<nodeId>/preview_2x.png` 复制到 `${outputs.preview}`
- 元信息：从 `.figma-to-code/cache/rest/nodes/<fileKey>/<hash>.json` 复制到 `${outputs.metadata}`

### 4. 写结果

将汇总信息写入 `${outputs.result}`：

```json
{
  "figma_url": "<输入的 URL>",
  "jsx_path": "<jsx 输出路径>",
  "preview_path": "<截图输出路径>",
  "metadata_path": "<元信息输出路径>",
  "cache_dir": "<.figma-to-code 目录路径>",
  "assets_dir": "<资源目录路径>",
  "warnings": ["..."]
}
```

## 约束

- 只执行上述两个 CLI 命令和文件复制，不做翻译、构建或其他处理
- `--framework` 固定为 `Tailwind`，`--generation-mode` 固定为 `jsx`
- `--workspace-root` 必须设为节点 outputs 目录，保证 `.figma-to-code/` 在 outputs 下生成
- `.figma-to-code/` 目录必须保留，不能删除——jsx 文件里的图片引用是相对路径
- `anchor-d2c-mcp` 命令不存在时执行 `npm install -g anchor-d2c-mcp` 安装后重试
- `FIGMA_ACCESS_TOKEN` 未设置时停止并报告错误
