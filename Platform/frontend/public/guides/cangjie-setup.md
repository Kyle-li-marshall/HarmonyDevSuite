# HarmonyAINativeSUITE 仓颉迁移平台 — 从零配置指南

> 目标：在一台干净的 Windows 11 机器上，从零配置到跑通"安卓转仓颉"（full-migration-android-to-cangjie）流水线。
>
> 本文档基于真实可跑通的环境（Python 3.13.5 + Node 24.11 + uv 0.10.7 + opencode 1.18.3 + codegraph 1.2.0 Cangjie fork）编写，所有路径、版本、配置项均经实测验证。

---

## 0. 开始前必读：术语 + 终端

### 0.1 术语速解（遇到不懂的词先看这里）

| 术语 | 一句话解释 |
|---|---|
| **ohos** | OpenHarmony OS，鸿蒙开源操作系统（仓颉代码的目标运行时）|
| **仓颉 / Cangjie** | 鸿蒙原生开发语言（类似 Swift 之于 iOS），`.cj` 文件 |
| **DevEco Studio** | 华为官方 IDE（类似 Android Studio），含鸿蒙 SDK + hdc + 构建工具 |
| **仓颉 SDK** | 编译 `.cj` 代码所需的编译器 + 标准库（cjc + runtime），鸿蒙官网下载，与 DevEco 版本对应 |
| **stdx** | 仓颉的扩展标准库动态库（`lib-macro_stdx.*.so` 等），gitcode Cangjie-stdx 仓下载，与 SDK 版本对应 |
| **codegraph** | 代码图谱索引工具（基于 SQLite），仓颉 spec-generate 用它查代码结构 |
| **MCP** | Model Context Protocol，AI agent 调用外部工具的协议；codegraph 通过 MCP 给 opencode agent 提供查询能力 |
| **opencode** | AI agent CLI（执行节点任务的代理），加载 skill + MCP 工具干活 |
| **uv** | Python 依赖/虚拟环境管理器（替代 pip + venv），平台唯一 Python 依赖源 |
| **jbr** | JetBrains Runtime（DevEco 自带 JDK，用于 Gradle 构建）|

### 0.2 终端选择（Windows 关键）

本文命令分两种风格，**请用对应终端执行**：

- **bash 命令块**（`./dev.sh`、`cp`、`rm`、`mkdir -p` 等）→ 用 **Git Bash**（装 Git 时自带，开始菜单搜 "Git Bash"）
- **PowerShell 命令块**（`powershell -...`、`winget ...`、`nvm ...`）→ 用 **PowerShell** 或 **Windows Terminal**

> ⚠️ Windows 上 `cp`/`rm`/`chmod` 在 PowerShell 里是 `Copy-Item`/`Remove-Item` 的别名（部分能用但不完全等价），**bash 命令请务必用 Git Bash 跑**，避免踩坑。
>
> Windows 没有 Unix `chmod 0600`。`.env` 文件权限在 Windows 上不强制 0600（gitignore 已忽略不入库即可），无需设权限。

---

## 1. 总览：平台四层 + 前置要求

HarmonyAINativeSUITE 是鸿蒙 AI 原生迁移开发平台。**仓颉流水线**（Android→Cangjie 鸿蒙）跑通需要四层：

| 层 | 组件 | 作用 | 必装 |
|---|---|---|---|
| 平台 | 后端 FastAPI（:21002）+ 前端 Vue3（:21001）| 任务调度、节点编排、UI | ✅ |
| Agent | opencode CLI + 大语言模型 | 执行各节点 skill 的 AI 代理 | ✅ |
| 工具 | codegraph（Cangjie fork）+ DevEco Studio + 仓颉 SDK + stdx | 代码图谱索引、编译构建、SDK | ✅ |
| 配置 | runtime.yaml + .env + opencode.jsonc | 路径、密钥、MCP 注册 | ✅ |

**前置硬性要求**：
- 操作系统：Windows 11（Mac/Linux 也可，路径需改；本文以 Windows 为准）
- 磁盘：≥ 30GB（DevEco + 仓颉 SDK + 模拟器镜像较大）
- 网络：能访问 gitcode.com（拉仓 + 下载 stdx）、github.com（codegraph fork）、npm registry、你选的大模型 API 服务
- Android 源工程（仓颉流水线输入）：需是可编译的 Android 工程（含 `AndroidManifest.xml` / `build.gradle`）。可用自己的工程，或任一开源 Android demo。
- 密钥：需提前申请 **Context7 API Key**（仓颉文档检索 MCP，向 context7 申请）+ 一个 **OpenAI 兼容的大语言模型 API Key**（部分步骤需多模态大模型，其他步骤用一般大语言模型；厂商自选，只要提供 OpenAI 兼容接口即可）。无 Key 会卡在第 6 节配置。

---

## 2. 基础环境：Python / Node / Git / uv

### 2.1 Python 3.13+
```powershell
# 用 winget（最简）或去 python.org 下载
winget install Python.Python.3.13
# 验证（新开终端）
python --version   # 应输出 3.13.x
```
> 约束：`>=3.13, <3.15`（见 pyproject.toml requires-python）。3.12 及以下不行。

### 2.2 Node.js 22.5–24.x
```powershell
# 用 nvm-windows 管理（推荐，因为 codegraph 运行时对 Node 版本敏感）
winget install CoreyButler.NVMforWindows
nvm install 22.23.1   # 装这一个明确版本即可（24.x 也行，二选一）
nvm use 22.23.1
node --version   # 应输出 v22.x 或 v24.x
```
> **关键约束**：codegraph Cangjie fork 运行时要求 Node **22.5–24.x**。Node 25 被 codegraph 上游封禁（V8 wasm JIT bug），Node <22.5 缺内置 `node:sqlite`。平台本身前端可用 Node 18+，但 codegraph 会跑不起来。

### 2.3 Git
```powershell
winget install Git.Git
git --version   # 应输出 2.40+
```

### 2.4 uv（Python 依赖与虚拟环境管理器）
```powershell
# 官方安装脚本
powershell -ExecutionPolicy Bypass -c "irm https://astral.sh/uv/install.ps1 | iex"
# 验证（新开终端）
uv --version   # 应输出 0.10+ 
```
> uv 是平台**唯一** Python 依赖源（pyproject.toml 锁定）。不要用 pip 直接装后端依赖，用 `uv sync`。

---

## 3. 克隆仓库 + 安装平台依赖

### 3.1 克隆仓库
```bash
# 选一个根目录，如 D:\X2CJ（在 Git Bash 里跑）
cd /d/X2CJ
git clone git@gitcode.com:OpenHarmonyToolkitsPlaza/HarmonyAINativeSUITE.git
cd HarmonyAINativeSUITE
```

### 3.2 后端依赖（uv sync）
```bash
# 在仓库根目录
uv sync --all-groups
```
> 这会创建 `.venv` 并按 pyproject.toml + uv.lock 安装所有后端依赖（fastapi/uvicorn/pydantic/jpype1/av/Pillow 等）。`--all-groups` 含 platform 依赖组（av/numpy/jpype1）。

### 3.3 前端依赖
```bash
npm --prefix Platform/frontend ci
```
> `ci` 严格按 package-lock.json 装，比 `install` 稳定。

### 3.4 验证依赖装全
```bash
# 后端离线测试（应全 PASS）
uv run --directory Platform/backend python -m pytest tests/test_cangjie_pipeline_contract.py -v
# 前端构建（应成功）
npm --prefix Platform/frontend run build
```

---

## 4. Agent 层：opencode + codegraph

### 4.1 opencode CLI
```bash
npm i -g opencode-ai@latest
opencode --version   # 应输出 1.18+
```
> 确保 `npm prefix -g` 输出的目录在 PATH 中（Windows 通常为 `%APPDATA%\npm`），否则 `opencode`/`codegraph` 命令找不到。若 `opencode --version` 报"命令未找到"，把 `%APPDATA%\npm` 加到系统 PATH 后重开终端。

### 4.2 codegraph（Cangjie fork，必装，否则仓颉流水线跑不了）
```powershell
# 仓库自带安装脚本，clone Cangjie fork + 编译 + 全局安装 + 固定运行时 Node
powershell -ExecutionPolicy Bypass -File scripts/install-codegraph-cj.ps1
# 若提示已装但不是 Cangjie fork，强制重装：
powershell -ExecutionPolicy Bypass -File scripts/install-codegraph-cj.ps1 --force
# 验证
codegraph --version   # 应输出 1.2.0
```
> **为什么不用 `npm i -g codegraph`**：npm registry 的 codegraph 是上游版（无 Cangjie 支持）。本脚本从 `github.com/PoivronMax/codegraph` 的 `feat/cangjie-support` 分支 clone + build + 全局装，并把启动 shim 固定到运行时 Node（避免 PATH 上的 Node 25 误拉起）。
>
> "fork" = 他人基于上游 codegraph 修改的版本（加了 Cangjie 语法支持），从其 GitHub 分支源码编译安装，不是 npm 包。

### 4.3 注册 codegraph MCP 到 opencode（一条命令，无需手动编辑配置）

装完 codegraph 二进制（4.2）后，用 codegraph 自带的 `install` 子命令把 MCP 注册到 opencode 全局配置（会自动往 `~/.config/opencode/opencode.jsonc` 写 `mcp.codegraph` 块，**无需手动编辑该文件**）：

```bash
codegraph install -t opencode -l global -y
```

> 这条命令幂等——重复跑不破坏已有配置，只确保 codegraph MCP 已注册。

验证：
```bash
opencode mcp list   # 应看到 codegraph connected
```

### 4.4 配置 opencode 的模型 provider（手动编辑一次）

codegraph MCP 注册是自动的，但 **opencode 的模型 provider**（agent 用哪个大模型）需要手动配置一次。编辑 `~/.config/opencode/opencode.jsonc`（Windows 路径 `C:\Users\<你的用户名>\.config\opencode\opencode.jsonc`，若目录不存在先 `mkdir -p ~/.config/opencode`），写入以下内容（替换为你申请的模型 key/URL/名称）：

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "provider": {
    "openai-compatible": {
      "options": {
        "apiKey": "your-API-Key",        // 替换为你申请的大模型 API Key
        "baseURL": "your-URL"            // 替换为该模型的 OpenAI 兼容 baseURL
      },
      "models": {
        "your-model-name": { "name": "your-model-name" }  // 替换为该模型的名称
      }
    }
  },
  "model": "openai-compatible/your-model-name",           // 替换为实际模型的名称
  "small_model": "openai-compatible/your-model-name",     // 替换为实际模型的名称
  "permission": {
    "external_directory": { "D:\\X2CJ\\*": "allow" }  // 授予项目所在目录操作权限，按你的实际根目录改
  }
}
```
> 说明：平台不绑定特定模型厂商——只要提供 **OpenAI 兼容接口**（apiKey + baseURL + 模型名）的大语言模型即可。部分步骤（如 UI 对齐）需要多模态大模型，其他步骤用一般大语言模型。具体用哪个厂商的模型，由你按需选择并填入上面的 provider 配置。

---

## 5. 仓颉工具链：DevEco Studio + 仓颉 SDK + stdx

> ⚠️ 本节的路径是**目标位置**——装完后这些路径要原样填进第 6 节 runtime.yaml。建议先装，把实际路径记下来，再配 runtime.yaml。

### 5.1 DevEco Studio（含仓颉 SDK 兼容包入口）
从 https://developer.huawei.com/consumer/cn/download/deveco-studio 下载安装（安装后含 `jbr`、`sdk`、`bin` 等）。

装好后，在 DevEco Studio 里配置**仓颉兼容包**（开启仓颉 SDK 兼容包使用）：
- 打开 DevEco Studio → 任意项目 → File → Settings → 自定义属性（或在项目设置里）
- 加一行：`cangjie.compatible.sdk.location=<仓颉兼容包绝对路径>`
- "仓颉兼容包" = 你从华为仓颉开发者渠道获取的兼容包目录（指向仓颉 SDK 的兼容层）。若你不确定路径，先跳过此配置，后续在 DevEco 中按提示补。

### 5.2 仓颉 SDK + stdx 动态库

仓颉 SDK 和 stdx 是两个独立产物，分别从不同来源下载，且版本要对应：

**仓颉 SDK**：去鸿蒙官网（https://developer.huawei.com/consumer/cn/download/）下载与你的 DevEco Studio 版本对应的仓颉 SDK。装到如 `C:\Users\<你的用户名>\.cangjie-sdk\6.1\cangjie`，目录结构应含 `api/`、`build-tools/`、`docs/` 等。`deveco_cangjie_path` 配置项指向此目录。

**仓颉 stdx 动态库**：去 gitcode 的 Cangjie-stdx 代码仓（搜索 "Cangjie-stdx" 仓库）下载其 Release 中发布的、与你装的仓颉 SDK 版本对应的 stdx 包。解压到如 `D:\Cangjie\stdx\linux_ohos_aarch64_cjnative\dynamic\stdx`，目录含 `lib-macro_stdx.actors.macros.so`、`libboundscheck.so` 等。`cangjie_stdx_path` 配置项指向此目录。

> 为何 Windows 用 `linux_ohos_aarch64` 变体？当前仓颉 stdx 主要提供 linux_ohos 变体（用于交叉编译到 aarch64 鸿蒙设备）。Windows 本地若无原生变体，先用 linux_ohos 变体做索引/交叉编译参考。

> ⚠️ **Windows 已知限制**：当前 Windows 仓颉 SDK 可能缺 `windows_x86_64_cjnative` 的 ohos API 包（只有 `linux_ohos_*` 变体）。这会导致 Windows 上编译 `ohos.arkui.state_management.*` 时编译器 SIGSEGV（异常码 11）。ui-migrate 节点跑 build 时会命中此问题，build 标 BLOCKED。**不影响 spec-generate / ui 转换 / 代码产出，只影响最终编译验证**。要完整跑通 build，需在 macOS/Linux 上构建，或等 Windows ohos 包补齐。

### 5.3 hdc（HarmonyOS Device Connector）
在 DevEco SDK 的 toolchains 下：`<DevEco>\sdk\default\openharmony\toolchains\hdc.exe`。真机/模拟器调试用，`tools.hdc_path` 配置项指向此 exe。

### 5.4 Android Studio + 模拟器（抓取 Android UI 页面用）
从 https://developer.android.google.cn/studio 下载安装。仓颉 ui-migrate 节点步骤3 通过 adb 抓取 Android 页面快照，需要 Android 模拟器或真机在线。
> adb 随 Android Studio 装在 `<AndroidStudio>\platform-tools\adb.exe`，会自动进 PATH。终端跑 `adb version` 验证。runtime.yaml 里 `adb_path: ''` 留空即可（平台从 PATH 找）。
> ⚠️ **USB 调试授权**：模拟器/真机首次连接时 adb 会显示 `unauthorized`，需在设备上点"允许 USB 调试"授权对话框。**无头模拟器无法点授权**，会导致 ui-migrate 卡死在 adb 等待。务必用有窗口的模拟器。

---

## 6. 平台配置：runtime.yaml + .env

### 6.1 runtime.yaml（本机运行配置）
从模板复制（在 Git Bash 里，仓库根目录下）：
```bash
cp Platform/backend/config/runtime.example.yaml Platform/backend/config/runtime.yaml
```
> runtime.yaml 在 .gitignore 里（本机配置不入仓）。

**模板里的非仓颉 block**（tools/autotest/feature_tree/kmp_benchmark/harmony_signing/ui_visual_alignment/figma）按需保留即可，仓颉场景大多不用改。**但模板没有仓颉 `cangjie` block**——仓颉流水线用户必须手动加到文件**顶层**（与 tools/figma 等同级，缩进 0）。

> 以下 `cangjie` block 里 `<你的用户名>` = 你的 Windows 用户名（如 `Aperzer`），`<DevEco>` = 第 5.1 节 DevEco 实际安装路径。所有路径请与第 5 节实际安装结果一致。

完整仓颉配置如下（编辑 `Platform/backend/config/runtime.yaml`，在文件末尾追加或加在顶层任意位置）：

```yaml
tools:
  hdc_path: D:\CangjieAgent\01_devecostudio\DevEco Studio\sdk\default\openharmony\toolchains\hdc.exe    # 此处为示例，根据实际安装位置调整
  deveco_path: D:\CangjieAgent\01_devecostudio\DevEco Studio # 此处为示例，根据实际安装位置调整

autotest:
  hypium_mcp_startup_timeout_seconds: 60

feature_tree:
  source_path: ''

kmp_benchmark:
  suite_path: Platform/backend/benchmarks/kmp-migration-bench/suite.yaml
  workspace_root: Platform/backend/data/kmp-benchmark-runs

harmony_signing:
  debug_source: ''

ui_visual_alignment:
  multimodal_model:
    enabled: true
    name: GLM-5.2     # 此处为示例，根据实际模型名调整
    base_url: http://113.46.219.251:8080/v1   # 此处为示例，根据实际 URL 调整
    api_key_env: UI_VISUAL_MODEL_API_KEY   # 密钥引用 .env 中的变量名，不写明文
    provider: openai  # 此处为示例，根据实际提供商调整
    temperature: 0.1
    max_tokens: 4096

figma:
  token_env: FIGMA_ACCESS_TOKEN   # 不用 figma 可留空

# ===== 仓颉流水线必填 block（模板里没有，手加到顶层）=====
cangjie:
  deveco_home: D:\CangjieAgent\01_devecostudio\DevEco Studio    # 此处为示例，根据实际路径调整
  deveco_cangjie_path: C:\Users\<你的用户名>\.cangjie-sdk\6.1\cangjie   # 此处为示例，根据实际路径调整
  cangjie_stdx_path: D:\Cangjie\stdx\linux_ohos_aarch64_cjnative\dynamic\stdx   # 此处为示例，根据实际路径调整
  context7_api_key_env: CANGJIE_CONTEXT7_API_KEY       # 引用 .env 中的变量名，不写明文
  autotest_api_key_env: CANGJIE_AUTOTEST_API_KEY       # 引用 .env 中的变量名
  hometrans_tool_path: ''                # 留空用项目内置 SubAgents/hometrans-cj（见 11.遗留问题）
  plugin_root: ''                        # 留空，平台自动解析到 SubAgents/hometrans-cj
  device_sn: ''                          # 真机调试填设备序列号，模拟器留空
  glm_api_key: sk-xxxxxxxxxxxxxxxx       # 直接填真实值（平台用 mask 清空展示，不入 .env）
  glm_base_url: http://113.46.219.251:8080/v1   # 此处为示例，根据实际情况调整
  glm_model_name: GLM-5.2                # 此处为示例，根据实际情况调整
  adb_path: ''                           # adb 在 PATH 里就行，留空
  gradle_java_home: D:\CangjieAgent\01_devecostudio\DevEco Studio\jbr   # 此处为示例，根据实际情况调整
```

> **关键规则（SEC-03）**：密钥**绝不**写明文到 runtime.yaml。所有 `*_env` 字段只填**环境变量名**，真实值放 `.env`（见 5.2）。runtime.yaml 可入仓，.env 不入仓。

### 6.2 .env（本机秘密，仅放 *_env 引用的密钥）
仓库根目录已有 `.env.example`（含 `UI_VISUAL_MODEL_API_KEY`/`FIGMA_ACCESS_TOKEN`/`AUTOTEST_*` 等）。复制为 `.env` 再补仓颉引用的密钥：

```bash
cp .env.example .env   # Git Bash 里跑
```
然后编辑 `.env`，补充以下仓颉场景需要的密钥（在 .gitignore 里，不入仓，Windows 无需设权限）：

```bash
# Context7 API Key（仓颉文档检索 MCP，向 context7 申请）
CANGJIE_CONTEXT7_API_KEY=ctx7sk-xxxxxxxxxxxxxxxxxxxxxxxx

# AutoTest API Key（仓颉自测用，无真机可留空）
CANGJIE_AUTOTEST_API_KEY=

# UI 视觉对齐模型 API Key（多模态大模型，与 glm 同源可同值）
UI_VISUAL_MODEL_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxx

# Figma Token（不用 figma 可留空）
FIGMA_ACCESS_TOKEN=
```
> 注意：仓颉 `glm_api_key` **不放 .env**——它直接填在 runtime.yaml 的 `cangjie.glm_api_key` 字段（平台用 mask 清空展示，runtime.yaml 在 gitignore 不入库）。只有 `*_env` 后缀的字段（如 `context7_api_key_env`）才引用 .env 变量名。
> runtime.yaml 里 `*_env` 字段引用的变量名必须在此 `.env` 中有对应条目，否则后端启动会标 `*_configured: false`。也可用同名系统环境变量覆盖 `.env`。

---

## 7. 启动平台 + 验证

### 7.1 启动（二选一）


**方式 A：一键脚本（Mac/Linux 推荐；Windows 有坑，见下方警告）**
```bash
./dev.sh          # 同时启动前后端（Git Bash 里跑）
# 或仅后端：./dev.sh --backend
# 生产模式（构建前端静态包，后端提供 SPA）：./dev.sh --build
```
> ⚠️ **Windows 用户注意**：`dev.sh` 当前硬编码 `VENV_PYTHON=".venv/bin/python"`（Unix 路径），但 Windows 上 `uv sync` 生成的是 `.venv/Scripts/python.exe`（`.venv/bin/python` 不存在）。直接跑 `./dev.sh` 会触发依赖重装或 exec 失败。**Windows 用户请用方式 B（手动分步）**，或先把 `dev.sh` 第 12 行改为 `VENV_PYTHON="$REPO_DIR/.venv/Scripts/python.exe"` 再跑方式 A。

**方式 B：手动分步（Windows 推荐，最稳）**
```bash
# 终端1（Git Bash）：后端（端口 21002）
uv run --directory Platform/backend python -m uvicorn main:app --host 127.0.0.1 --port 21002

# 终端2（Git Bash）：前端（端口 21001）
npm --prefix Platform/frontend run dev
```

### 7.2 验证
- 后端 health：浏览器开 `http://127.0.0.1:21002/api/health`，应返回 `{"status":"ok","version":"<pyproject 版本>"}`（当前为 1.0.1）
- 前端：浏览器开 `http://127.0.0.1:21001`，应见仪表盘
- 配置页：`http://127.0.0.1:21001/config`，检查仓颉各项 `*_configured: true`

### 7.3 常见启动失败
| 报错 | 原因 | 解决 |
|---|---|---|
| `Form data requires "python-multipart"` | 后端依赖未装全 | `uv sync --all-groups` |
| `Could not import module "main"` | 工作目录不对 | 必须在 `Platform/backend` 下跑，或用 `--directory` |
| `/api/health` 502/连接拒绝 | 后端未起或端口错 | 前端 proxy 到 21002，确认后端在 21002 |
| 前端 Vite `Failed to resolve import "../config/pipelineNodeConfig"` | 漏提交文件（commit 3e8b253 遗留）| 已在 cangjie_spec 分支修复，确认分支正确 |

---

## 8. 跑通仓颉流水线（#18 实测）

### 8.1 准备 Android 源工程 + 需求文件
准备一个可编译的 Android 工程（含 `app/src/main/AndroidManifest.xml` + `build.gradle`）。可用自己的工程，或任一开源 Android demo，放在如 `D:\X2CJ\WeatherApp`。

写需求描述文件（每项需求 = 标题行 + 描述，空行分隔），如保存为 `D:\X2CJ\WeatherApp\weather-app.req.txt`：
```
主界面-授予位置权限并启用定位
App 启动后请求位置权限，授权后显示当前位置天气。

设置-歌词-悬浮窗状态栏歌词
开关，默认关闭。打开后悬浮窗滚动展示歌词。
```
> 记住这个文件路径，下面 7.3 填进 `requirement_description_file` 字段。文件名/位置随意，能填对路径即可。

另准备一个仓颉输出目录（会自动建，不用手动创建），如 `D:\X2CJ\app\test1`。

### 8.2 启动 Android 模拟器（ui-migrate 步骤3 抓取需要）
- Android Studio → Device Manager → 启动一个模拟器（**有窗口模式，非无头**）
- 终端验证：
  ```bash
  adb devices
  # 应看到 emulator-XXXX  device（不是 unauthorized）
  ```
> 若显示 `unauthorized`：在设备/模拟器上点"允许 USB 调试"授权对话框。无头模拟器无法授权，会导致 ui-migrate 卡死。

### 8.3 在平台跑仓颉任务
1. 浏览器开 `http://127.0.0.1:21001` → 左侧导航进"预设场景"页 → 找到"安卓转仓颉"（full-migration-android-to-cangjie）卡片 → 点进入
2. 在场景详情页，节点列表勾选 **spec-generate**（首次只勾这一个，验证最小闭环）
3. 下方表单填三个字段：
   - `Android Project Path` = `D:\X2CJ\WeatherApp`（你的 Android 源工程根）
   - `Target Project Path` = `D:\X2CJ\app\test1`（仓颉输出目录，自动建）
   - `迁移需求文件` = `D:\X2CJ\WeatherApp\weather-app.req.txt`（7.1 写的需求文件实际路径）
4. 点"启动任务"
5. 预期：spec-generate 节点成功，产出 `Platform/backend/data/tasks/<task-id>/nodes/spec-generate/outputs/specs/` 下多份 `-SPEC.md` + `.trace/` 文件
6. 验证 codegraph MCP 正常：点节点详情看日志/stdout，应有 `codegraph_codegraph_explore` 工具调用，不卡 390s

### 8.4 跑 ui-migrate（需 Android 设备授权 + 模拟器在线）
勾 ui-migrate + spec-generate 两节点并行跑：
- ui-migrate 步骤3 抓页面（adb 设备已授权）→ 步骤5 转换 → 步骤6 build（Windows 上可能因 SDK 缺 ohos 包 BLOCKED，属环境限制，不影响代码产出）
- spec-generate 正常用 codegraph 产 specs
> 平台已对非 codegraph 消费节点（ui-migrate）禁用 codegraph MCP，避免并行抢 SQLite db 锁（"database is locked"）。若仍遇此错，删 `D:\X2CJ\WeatherApp\.codegraph\codegraph.db-shm` + `.db-wal` 锁文件后重跑。

### 8.5 后续节点（logic-dev 等）
当前 logic-dev/build/review-loop/test-loop 节点的 skill 调用有已知问题（prompt 缺 ARG 注入 / 节点冗余），占位透传方案待执行。在方案落地前，**建议只跑到 spec-generate + ui-migrate**，完整 logic-coding 全链暂不可用。

---

## 9. 配置项速查表（仓颉场景）

| 配置项 | 位置 | 示例值 | 说明 |
|---|---|---|---|
| `tools.hdc_path` | runtime.yaml | `<DevEco>\sdk\default\openharmony\toolchains\hdc.exe` | hdc 工具路径 |
| `tools.deveco_path` | runtime.yaml | `<DevEco>` | DevEco 安装根 |
| `cangjie.deveco_home` | runtime.yaml | 同上 | 仓颉 env 注入用 |
| `cangjie.deveco_cangjie_path` | runtime.yaml | `C:\Users\<你的用户名>.cangjie-sdk\6.1\cangjie` | 仓颉 SDK 根 |
| `cangjie.cangjie_stdx_path` | runtime.yaml | `D:\Cangjie\stdx\...\stdx` | stdx 动态库 |
| `cangjie.context7_api_key_env` | runtime.yaml | `CANGJIE_CONTEXT7_API_KEY` | 引用 .env 变量名 |
| `cangjie.glm_api_key` | runtime.yaml | `sk-xxx`（直接填真实值，平台 mask 展示） | 大模型 API Key（不入 .env） |
| `cangjie.glm_base_url` | runtime.yaml | `http://113.46.219.251:8080/v1` | 大模型服务 baseURL（OpenAI 兼容） |
| `cangjie.glm_model_name` | runtime.yaml | `GLM-5.2` | 大模型名（按你选的模型填） |
| `cangjie.gradle_java_home` | runtime.yaml | `<DevEco>\jbr` | Gradle 构建用 JDK |
| `CANGJIE_CONTEXT7_API_KEY` | .env | `ctx7sk-xxx` | Context7 真实密钥 |
| opencode `mcp.codegraph` | ~/.config/opencode/opencode.jsonc | 由 `codegraph install -t opencode -l global -y` 自动写入 | MCP 注册（无需手动编辑） |
| opencode `provider` | 同上 | `openai-compatible` + apiKey/baseURL | 大模型接入（手动配一次） |

---

## 10. 版本要求汇总

| 组件 | 要求版本 | 实测版本 | 约束来源 |
|---|---|---|---|
| Python | `>=3.13,<3.15` | 3.13.5 | pyproject.toml |
| Node.js | 22.5–24.x（codegraph 运行时）| 24.11.0 | install-codegraph-cj.ps1 |
| Git | 任意现代版 | 2.49.0 | — |
| uv | 0.10+ | 0.10.7 | dev.sh |
| opencode | 1.18+ | 1.18.3 | README |
| codegraph | 1.2.0（Cangjie fork）| 1.2.0 | install-codegraph-cj.ps1 |
| DevEco Studio | 最新 | — | 官网下载 |
| 仓颉 SDK | 6.1 | 6.1 | cangjie 路径 |
| 前端 Element Plus | ^2.9.0 | — | package.json |
| 后端 FastAPI | `>=0.115.0` | — | pyproject.toml |

---

## 11. 故障排查

- **codegraph MCP 卡死 / database is locked**：非 codegraph 节点（ui-migrate）不应拉 codegraph，若仍拉，确认你装的代码版本含 codegraph 节点级禁用修复。清锁：删 `.codegraph/codegraph.db-shm` + `.db-wal`。
- **ui-migrate 卡在 "设备显示为未授权"**：Android 模拟器/真机未授权 USB 调试。用有窗口模拟器，点"允许 USB 调试"。
- **ui-migrate build 报 50 个语法错误（Text/Image 构造函数）**：Windows 仓颉 SDK 缺 `windows_x86_64_cjnative` ohos API 包。在 macOS/Linux 构建或等 SDK 补齐。代码产出本身不受影响。
- **opencode mcp list 不显示 codegraph**：未注册 MCP 或 codegraph 不在 PATH。重跑 `codegraph install -t opencode -l global -y`，确认 codegraph 在 PATH（`codegraph --version`）。
- **后端启动 "module not found"**：`uv sync --all-groups` 未跑或虚环境未激活。用 `uv run` 启动而非裸 `python`。

---

## 12. 遗留问题（已知，后续修复）

以下问题已知但不在本文档修复范围，记录在此供后续跟进：

1. **`hometrans_tool_path` 字段双轨**：runtime.yaml 的 `cangjie.hometrans_tool_path` 当前是双轨设计——留空时由 self-tester 子代理 walk-up 定位 tools（默认走项目内置 `SubAgents/hometrans-cj`）；填了则用外部路径。该字段仍活跃（非死字段），服务于"用户自定义 tools 目录"场景。建议后续统一只走内置并删字段，减少配置复杂度。

2. **前端仓颉配置项 GLM 特指命名**：`EnvironmentConfigView.vue` 仓颉迁移配置的三个字段（API Key / Base URL / 模型名）当前 label 和 i18n key 用 `cangjieGlmApiKey` / `cangjieGlmBaseUrl` / `cangjieGlmModelName`，后端字段名 `glm_api_key` / `glm_base_url` / `glm_model_name`，OS env `GLM_API_KEY`。但平台实际不绑定 GLM——只要 OpenAI 兼容大模型即可。
   - **低风险改（建议先做）**：前端 label/i18n 文案中性化（如"大模型 API Key"），字段名保持。
   - **breaking 改（后续 major 版本）**：后端字段名 `glm_*` → `llm_*` + OS env `GLM_API_KEY` → `LLM_API_KEY`，下游 SKILL/README 多处引用需同步迁移。

---

## 附录：命令速查

```bash
# 启动
./dev.sh                                          # 前后端一起
uv run --directory Platform/backend python -m uvicorn main:app --host 127.0.0.1 --port 21002   # 仅后端
npm --prefix Platform/frontend run dev            # 仅前端

# 验证
uv run --directory Platform/backend python -m pytest tests/test_cangjie_pipeline_contract.py -v
npm --prefix Platform/frontend run build
curl http://127.0.0.1:21002/api/health

# codegraph
codegraph --version
codegraph install -t opencode -l global -y   # 注册 MCP 到 opencode（幂等）
opencode mcp list                            # 验证 codegraph connected

# Android 设备
adb devices

# 清 codegraph 锁
rm D:\X2CJ\WeatherApp\.codegraph\codegraph.db-shm D:\X2CJ\WeatherApp\.codegraph\codegraph.db-wal
```
