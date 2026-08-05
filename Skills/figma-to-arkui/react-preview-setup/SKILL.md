---
name: react-preview-setup
description: Clone React 预览模板工程，接入 Figma 导出的 JSX 代码和资源目录，采集手机模式截图与架构格式布局树。
---

# React Preview Setup

Clone React 预览模板工程，把 Figma 导出的 JSX 代码和 `.figma-to-code/` 资源接入工程，启动 dev server 并用 Playwright 采集与 Figma 设计稿同尺寸的截图和布局树。

模板工程自带纯透传壳（`App.jsx` 只渲染 `FigmaComponent`，根容器尺寸从 `public/figma-meta.json` 动态读取）、采集脚本（`scripts/capture.cjs`，viewport 尺寸从 `figma-meta.json` 动态读取）和布局树查看器（`layout-viewer.html`，加载同目录的截图和布局树 JSON）。

## 输入

- jsx 文件路径（上游 figma-fetch 节点产出）
- `.figma-to-code/` 资源目录路径（上游 figma-fetch 节点产出）
- Figma 元信息 JSON 路径（上游 figma-fetch 节点产出，含画布尺寸）

## 工作流

### 快速路径：使用编排脚本（推荐）

本 Skill 自带编排脚本 `scripts/setup_pipeline.py`，可一步完成 clone + JSX 包装 + 资源复制 + npm install + build + 采集。**优先使用脚本，仅在构建失败需要修复时才手动介入。**

在 bash 工具中执行（替换实际路径）：

```bash
python "<skill_dir>/scripts/setup_pipeline.py" all \
  --jsx "<jsx_path>" \
  --cache "<cache_path>" \
  --metadata "<metadata_path>" \
  --target-dir "<workspace>/react-preview" \
  --output-dir "<node_output_dir>" \
  --result-json "<node_output_dir>/result.json"
```

脚本完成后，跳到步骤 7 复制产出与写结果（脚本已复制产出到 output-dir）。

若脚本中途失败（通常是 build 或 capture 步骤），按失败信息定位：
- `prepare` 失败：检查输入路径是否正确
- `build` 失败：检查 JSX 语法，做最小修复后单独重跑 `build` 子命令
- `capture` 失败：检查浏览器/端口，单独重跑 `capture` 子命令

也可以分步调用脚本的子命令：

```bash
# 仅 clone + 接入 + install
python "<skill_dir>/scripts/setup_pipeline.py" prepare \
  --jsx "<jsx_path>" --cache "<cache_path>" --metadata "<metadata_path>" \
  --target-dir "<workspace>/react-preview"

# 仅构建验证
python "<skill_dir>/scripts/setup_pipeline.py" build --project-dir "<workspace>/react-preview"

# 仅采集（dev server + capture + kill）
python "<skill_dir>/scripts/setup_pipeline.py" capture \
  --project-dir "<workspace>/react-preview" --output-dir "<node_output_dir>"
```

### 手动路径：逐步执行（构建失败时修复用）

以下步骤仅在脚本失败、需要手动定位和修复时按序执行。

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

### 4. 接入 Figma 元信息

把上游产出的 Figma 元信息 JSON 复制到 React 工程的 `public/figma-meta.json`。`App.jsx` 从中读取画布尺寸（`documents[0].document.absoluteBoundingBox.width/height`），保证根容器与 Figma 设计稿尺寸一致；`capture.cjs` 也从该文件读取 viewport 尺寸，保证截图与设计稿同分辨率。

**禁止读取该文件内容（如 `Get-Content -Raw`、`cat` 等）。该文件体积可达数 MB，直接读取会把整个内容塞进 LLM 上下文导致 stream 请求挂死。只允许用文件复制命令（`Copy-Item`/`cp`）搬运，运行时由 `App.jsx` 和 `capture.cjs` 自行解析。**

若文件缺失或读取失败，回退默认 393×852。

### 5. 编译验证

在 React 工程根目录执行：

```bash
npm install
npm run build
```

编译失败时，检查 jsx 语法错误、资源路径错误、import/export 错误，做最小修复后重新编译。最多 3 轮。

### 6. 采集截图与布局树

**禁止用 `Start-Job` 或不等待的方式后台启动 dev server。** bash tool 是同步阻塞的，`npm run dev` 是长驻进程不会退出，不等待返回会导致 bash tool 永远卡在 running 状态。下方的推荐写法使用 `Start-Process -PassThru` 启动后立即继续，但在同一条命令内用 `taskkill /T /F` 关闭整个进程树，确保命令最终返回。

**必须在同一条 bash 命令中启动 dev server、等待就绪、采集、然后关闭 dev server**，让整条命令最终返回。推荐写法：

```powershell
# 启动 dev server 到后台，等就绪后采集，最后清理进程树
$proc = Start-Process -FilePath "cmd.exe" -ArgumentList "/c npm run dev" -WorkingDirectory $rp -PassThru -WindowStyle Hidden
# 等待 dev server 就绪（最多 25s，探测 5173-5180）
$url = $null
for ($i = 0; $i -lt 25; $i++) {
  Start-Sleep -Seconds 1
  for ($port = 5173; $port -le 5180; $port++) {
    try { $r = Invoke-WebRequest "http://localhost:$port" -TimeoutSec 2 -UseBasicParsing; if ($r.StatusCode -eq 200) { $url = "http://localhost:$port/"; break } } catch {}
  }
  if ($url) { break }
}
if (-not $url) {
  Write-Output "DEV_SERVER_NOT_READY"
  if ($proc -and -not $proc.HasExited) { taskkill /PID $proc.Id /T /F 2>&1 | Out-Null }
  exit 1
}
Write-Output ("dev server ready at: " + $url)
# 采集
Write-Output "=== npm run capture ==="
$captureOut = npm run capture -- $url 2>&1 | Out-String
Write-Output $captureOut
$captureExit = $LASTEXITCODE
# 关闭 dev server 进程树（必须用 taskkill /T，不能用 Stop-Process）
if ($proc -and -not $proc.HasExited) {
  taskkill /PID $proc.Id /T /F 2>&1 | Out-Null
  Write-Output "dev server killed"
} else {
  Write-Output "dev server already exited"
}
Write-Output ("capture exit code: " + $captureExit)
exit $captureExit
```

注意：
- 必须在**同一条** bash 命令内完成"启动→就绪→采集→关闭"，不能拆成多条 bash 调用
- **必须用 `taskkill /PID <pid> /T /F` 关闭 dev server，禁止用 `Stop-Process`。** `Stop-Process` 只杀目标进程本身，不杀子进程树，会导致 npm/vite 子进程成为孤儿并继续持有 pipe 句柄，bash tool 因等待 pipe EOF 而永久卡死。`taskkill /T` 会终止整个进程树。
- dev server 端口可能被占而递增（5173→5174→...），就绪检测要逐个探测
- 采集完成后**必须**在同一命令内 kill 掉 dev server 整棵进程树，不能遗留
- 如果上一轮残留的 dev server 仍占用端口，先 `Get-NetTCPConnection -State Listen -LocalPort 5173 | Select-Object -ExpandProperty OwningProcess | ForEach-Object { taskkill /PID $_ /T /F }` 清理

`capture.cjs` 会用 Playwright 以手机模式访问 dev server，优先使用系统 Chrome/Edge，回退到 Playwright Chromium。产出两个文件到工程根目录：

- `page-screenshot-mobile.png`：整页截图，CSS 像素分辨率，与布局树坐标一致
- `layout-tree-arch-mobile.json`：架构格式布局树，含 type/bounds/样式/文本/图片 src 的嵌套树

若 `npm run capture` 报找不到浏览器，执行 `npx playwright install chromium` 安装后重试。

### 7. 复制产出与写结果

把工程根目录的采集产出复制到节点 outputs 声明路径：

- `page-screenshot-mobile.png` → `${outputs.screenshot}`
- `layout-tree-arch-mobile.json` → `${outputs.layout_tree}`
- `layout-viewer.html` → `${outputs.layout_viewer}`

将工程路径、接入信息、编译结果和采集产出路径写入 `${outputs.result}`：

```json
{
  "project_path": "<react-preview 工程路径>",
  "jsx_path": "<接入后的 jsx 路径>",
  "cache_dir": "<接入后的 .figma-to-code 路径>",
  "build_passed": true,
  "build_dir": "<dist 目录路径>",
  "preview_url": "<dev server URL>",
  "screenshot": "<截图路径>",
  "layout_tree": "<布局树路径>",
  "layout_viewer": "<布局树查看器路径>"
}
```

## 约束

- 禁止修改 jsx 代码结构、UI 布局等内容，只对 jsx 代码做最小包装适配，例如用个 function 包装
- `.figma-to-code/` 目录必须保留在工程根目录下，保证 jsx 里的相对资源路径有效
- 编译失败时只做局部最小修复，不重写整个 jsx 文件
- 禁止为了通过编译删除真实内容、替换为占位块或简化 UI 结构
- dev server 和采集进程必须由当前调用等待或取消，不能脱离父调用存活
- 采集依赖 `public/figma-meta.json` 提供画布尺寸，缺失时回退默认尺寸并记录 warning
