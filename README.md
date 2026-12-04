# HarmonyAINativeSUITE
---

**"SUITE is all you need， Harmony AI Native SUITE is all you needed\."**

> 当前发布版本：`1.0.2`（唯一版本源：[pyproject.toml](pyproject.toml) 的 `[project].version`）

### 🗞️ News

🚀 2026\-08.15 — v1.0.2 基础能力支持：Skill管理；生码和迁移能力支持：D2C（Figma to ArkUI/Figma to ComposeUI）、DFX相关Skill、安卓转仓颉；优化了转KMP和转ArkTS的生码能力

🚀 2026\-07.15 — v1.0.1 基础能力支持：工程管理、Vibe Coding；生码和迁移能力支持：ATKmp（增量）、ATArkTs（增量）、文本用例E2E执行

🚀 2026\-06.23 — v1.0.0 基础能力支持：仪表盘、预设场景、历史任务管理；生码和迁移能力支持：ATKmp、ATArkTs

---

## 项目介绍
---

### 愿景

打造鸿蒙AI原生开发数据飞轮生态与一站式迁移开发平台，覆盖ATK、D2C、混合场景一键迁移、代码生成、评测迭代、智能进化及Skill套件全生命周期管理能力，全方位赋能安卓工程鸿蒙化、KMP跨端改造高效落地。

### 定位

**Harmony AI Native SUITE** 鸿蒙原生迁移开发解决方案中台，聚合多场景工程迁移、质量评测、自动化测试、智能检索、Skill套件全链路管理核心能力，内置生态核心场景、Skill工具能力、SubAgent智能代理。

### SUITE 能力释义

**S \- Smart 智能化**：AI智能解析工程代码、自动识别迁移风险、智能生成适配代码，实现迁移过程全流程智能赋能

**U \- Universal 全域兼容**：全域兼容Android、KMP、ArkTS多技术栈，覆盖单文件、模块、超大工程、混合工程全场景迁移适配

**I \- Integrated 深度集成**：深度串联代码解析、迁移转换、质量评测、自动化测试、资产生成工具链，实现一体化闭环作业

**T \- Total 全场景**：全覆盖ATK迁移、D2C转换、混合工程适配、工程评测、E2E测试、用例生成等鸿蒙迁移核心场景

**E \- Efficient 高效率**：一键批量迁移、极速工程检索、自动化资产生成，极致压缩鸿蒙应用迁移改造周期

### 共建

Harmony AI Native SUITE 由鸿蒙突击队原生孵化、主导研发，诚邀同行加入、携手共建、共创共赢。

一个人走得更快，一群人走得更远。加入我们，一起打造极致高效的鸿蒙跨端迁移开发工具套件！

## 项目优势
---

**🧠 功能优势**：功能矩阵完备、交互简洁易用，全覆盖鸿蒙迁移研发生命周期，助力开发者高效完成Android转鸿蒙、KMP跨端、RN跨端改造工作

**📚 组织优势**：开源共建、多部门协同迭代，具备完善的版本维护、问题修复、技术支撑机制，为项目长期开发运维提供强力保障

**🤝 能力优势**：全能力开源共享，支持内置场景便捷接入、页面在线直接试用，同时支持Skill能力打包导出，可灵活集成至各类Agent与研发流水线

## 整体方案
---

Harmony AI Native SUITE 以多场景Skill工具集\+智能SubAgent代理为核心，构建多层Loop能力，全链路闭环解决方案，一站式解决Android工程鸿蒙化、KMP跨端迁移等全流程难题，适配不同规模、不同技术栈的工程项目改造需求。

### 架构

```
┌─────────────────────────────────────────────┐
│                 Frontend (Vue 3)             │
│  Element Plus + Tailwind CSS + Vite          │
│  Port: 21001                                  │
├─────────────────────────────────────────────┤
│                 Backend (FastAPI)             │
│  Python + WebSocket + SSE                    │
│  Port: 21002                                  │
├─────────────────────────────────────────────┤
│              Agent Layer                      │
│  opencode / copilot / claude / deveco-coder / jiuwenswarm │
│  + Skills (.claude/skills + .deveco/skills + .opencode/) │
├─────────────────────────────────────────────┤
│           Target Projects                     │
│  Android Source / HarmonyOS / KMP /RN            │
└─────────────────────────────────────────────┘
```

## 快速开始
---

### 环境要求

- Python 3.13+（推荐 3.13 或 3.14；要求 `>=3.13,<3.15`）
- Node.js 18+（推荐 22.5+）
- npm
- [uv](https://docs.astral.sh/uv/)（统一 Python 依赖与虚拟环境）
- OpenCode CLI（`npm install -g opencode-ai`）、GitHub Copilot CLI（`npm install -g @github/copilot`）、DeepSeek Harness CLI（`npm install -g @deepseek-ai/dsh`）或 JiuwenSwarm CLI

### 安装与启动

#### 一键启动（推荐）

```bash
# 首次运行会自动安装前后端依赖，之后直接启动
./dev.sh

# 仅启动后端
./dev.sh --backend

# 生产模式：构建前端静态包，由后端提供 SPA 服务
./dev.sh --build
```

启动后访问 `http://127.0.0.1:21001` 即可使用。按 `Ctrl+C` 停止所有服务。

#### 手动分步启动

如果需要单独控制前后端进程，可使用手动方式：

```bash
# 1. 创建虚环境并安装后端依赖（uv 是唯一依赖源）
uv sync --all-groups

# 2. 启动后端（端口 21002，默认监听 127.0.0.1）
uv run --directory Platform/backend python -m uvicorn main:app --host 127.0.0.1 --port 21002

# 3. 安装前端依赖
npm --prefix Platform/frontend ci

# 4. 启动前端（端口 21001，默认监听 127.0.0.1）
npm --prefix Platform/frontend run dev
```

### 验证

```bash
# 后端离线测试
uv run --directory Platform/backend python -m unittest discover -s tests -p 'test_*.py'

# 前端测试、类型检查、生产构建
npm --prefix Platform/frontend test
npm --prefix Platform/frontend run typecheck
npm --prefix Platform/frontend run build

# 浏览器 E2E 与视觉回归（首次运行前需安装 Playwright Chromium）
npm --prefix Platform/frontend exec -- playwright install chromium
npm --prefix Platform/frontend run test:e2e

# 元数据和安全检查
uv run python scripts/generate_capability_matrix.py --check
uv run python scripts/check_release.py
uv run python scripts/scan_secrets.py
```

### 其他依赖准备
## 依赖工具安装
1、参考官网安装deveco studio：

https://developer.huawei.com/consumer/cn/download/deveco-studio

2、参考官网安装android studio：

https://developer.android.google.cn/studio?hl=zh-cn

3、安装Opencode（按需选一条命令安装）
```bash
npm i -g opencode-ai@latest
```

4、安装 GitHub Copilot CLI（npm 安装要求 Node.js 22+）
```bash
npm i -g @github/copilot
copilot login
```

5、安装Devecocode
```bash
npm i -g @deveco/deveco-code
```

SUITE 会以非交互 JSONL 模式启动 Copilot CLI，使用 `copilot login` 完成认证。默认允许在工作区内读写文件和运行 shell 命令，不默认放开 URL 或全路径访问；工作流声明的外部目录会单独传给 CLI。工作流节点可在 `agent.options.permissions` 中用 `allow_tools`、`deny_tools`、`allow_urls`、`deny_urls`、`allow_all_tools`、`allow_all_paths`、`allow_all_urls` 或 `assisted_approval` 调整权限。

6、安装 DeepSeek Harness（当前发布版本要求 Node.js 24.9+）
```bash
npm i -g @deepseek-ai/dsh
dsh --version
```

DSH 是开发预览版。SUITE 使用 `dsh headless --json`；在启动 SUITE 后端前配置 `DEEPSEEK_API_KEY` 等所选模型提供商的凭据，headless 默认不使用 Web 界面保存的登录凭据。状态检测只确认 CLI 可执行，不验证凭据。默认使用 `workspace-write` 和 `never` 审批策略：工作区和流程授权的外部目录可写，需要人工审批的操作会被拒绝；可通过节点 `agent.options.permission_mode: read-only` 切换为只读。DSH 的沙箱有平台限制，不能作为唯一安全边界。当前适配器不注入工作流 MCP 或 Skill companion agents，要求这些能力的场景未开放 DSH；如加载的 Skill 附带 companion agents，执行会明确报错。模型需在 DSH headless 配置中设置，不能通过节点 `model` 参数设置。详情见 [DSH headless 文档](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/bundle/headless/README.md)。

## 环境配置

启动前端和后端后，推荐访问 [http://localhost:21001/config](http://localhost:21001/config)，在左侧 **配置** 页面统一维护运行环境、视觉模型、Figma Token 和测试 Agent 模型。非秘密配置与秘密引用写入 YAML；页面中输入的真实密钥只写入根目录 `.env`（Git 忽略、权限 `0600`）：

| 配置范围 | 配置文件 | 主要用途 |
| --- | --- | --- |
| 平台运行配置 | `Platform/backend/config/runtime.yaml` | DevEco/HDC 路径、视觉模型元数据、秘密环境变量名、Benchmark 工作目录等 |
| 测试 Agent 配置 | `SubAgents/AutoTestAgent-master/AutoTest/config/config.local.yaml` | E2E 测试 Agent 模式、模型服务和秘密环境变量名 |
| 本机秘密 | `.env` | API Key、Figma Token 等真实值；也可由同名进程环境变量覆盖 |

`runtime.yaml` 是本机配置并已被 Git 忽略。首次配置可复制
`Platform/backend/config/runtime.example.yaml`，也可以直接通过配置页面生成。
示例中的 Benchmark 相对路径会基于 `Platform/backend` 解析，避免 Windows/macOS
之间互相提交绝对路径。

> API Key 和 Token 在页面/API 返回时只暴露“是否已配置”，不回显真实值。编辑已有配置时，密钥输入框留空并保存会保留原值。请勿提交 `.env`，也不要把真实密钥写进 YAML、README、Issue 或日志。

### 必填项速查

| 使用能力 | 需要配置 | 说明 |
| --- | --- | --- |
| 文本用例 E2E 测试（Single） | `autotest.agent_mode: single`、`unified_model` | 单 Agent 完成测试决策与执行，必须填写模型名称、Base URL 和 API Key |
| 文本用例 E2E 测试（Layered） | `autotest.agent_mode: layered`、`decision_model`、`execute_model`；可选 `unified_model` | 结果审查优先使用 `unified_model`，未单独配置时复用已有规划/执行模型；Decision Agent 负责规划，Execute Agent 负责 GUI 操作 |
| UI 视觉对齐/截图分析 | `ui_visual_alignment.multimodal_model` | 独立配置支持图片输入的多模态模型 |
| HomeTrans 真机自测 | `autotest.unified_model` | 与平台 Single 模式 AutoTest 共用同一套 E2E 模型配置 |
| Figma URL 自动取图 | `figma.token` | 填写有目标设计文件读取权限的 Figma Personal Access Token |
| Figma 手工素材模式 | 无需 Figma Token | 在场景中上传设计稿截图和布局树即可 |
| HarmonyOS 真机测试 | `tools.hdc_path` | 指向 DevEco Studio SDK 中的 `hdc` 可执行文件 |
| DevEco 工具链 | `tools.deveco_path` | 指向 DevEco Studio 安装目录 |

同一模型服务下，`unified_model`、`decision_model` 和 `execute_model` 可以使用相同的 API Key；如果执行模型来自另一服务，则分别填写对应 Key。

### 平台与 Figma 配置示例

`Platform/backend/config/runtime.example.yaml` 示例：

```yaml
tools:
  # macOS 示例；Windows/Linux 请替换为本机实际路径
  hdc_path: /Applications/DevEco-Studio.app/Contents/sdk/default/openharmony/toolchains/hdc
  deveco_path: /Applications/DevEco-Studio.app

autotest:
  # Hypium MCP 冷启动较慢时可适当调大，单位为秒
  hypium_mcp_startup_timeout_seconds: 60

ui_visual_alignment:
  multimodal_model:
    enabled: true
    name: qwen-vl-max
    base_url: https://dashscope.aliyuncs.com/compatible-mode/v1
    api_key_env: UI_VISUAL_MODEL_API_KEY
    provider: openai
    temperature: 0.1
    max_tokens: 4096

figma:
  token_env: FIGMA_ACCESS_TOKEN
```

字段说明：

- `base_url`：模型服务的 OpenAI 兼容 API 地址，通常以 `/v1` 结尾。
- `provider`：调用适配器名称；OpenAI 兼容接口通常填写 `openai`。
- `figma.token_env`：Figma Token 的环境变量名；真实值来自进程环境或根 `.env`，Token 所属账号必须能访问对应文件。
- `hypium_mcp_startup_timeout_seconds`：Hypium MCP 启动超时时间，建议保持在 `30–120` 秒。
- 页面配置中未展示的 `feature_tree`、`kmp_benchmark`、`arkts_benchmark`、`harmony_signing` 等高级路径仍可在 `runtime.yaml` 中维护。

配置页面中的视觉对齐模型、AutoTest/HomeTrans E2E 模型与 Figma Token：

![视觉模型与 Figma Token 配置](img/config-visual-figma.jpg)

### Android Studio IDE MCP 连接

在 MCP 市场中选择 Android Studio 后，平台会发现 IDE 的本机监听端口，并分别对
`/sse`（SSE）、`/mcp` 和 JetBrains 的 `/stream`（Streamable HTTP）执行真实 MCP 初始化握手。
未发现标准入口时，可填写 IDE 服务端提供的完整本机地址、选择协议并点击“验证地址”；
只有验证通过后才允许写入 OpenCode / DevEco Code 配置。支持 IPv4、IPv6 回环地址和
HTTPS；不支持远程地址、URL 内的凭据或会话查询参数。

Android Studio 的 **Tools → AI → MCP Servers → Enable MCP Servers** 和
**Agent Permissions → Use MCP** 是 IDE 内部 Agent 的客户端设置，不会把 IDE 开放给
外部 Agent。必须另有兼容当前 IDE 的 MCP 服务端。内部 Agent 的会话服务、Android CLI
端口和 IDE 内置 Web 服务都不能直接当作通用 MCP 入口。若没有外部服务端，应先按
其官方说明安装或启用兼容服务；平台无法仅凭“IDE 已打开”创建该服务。
例如 JetBrains 官方 [MCP Server 插件](https://plugins.jetbrains.com/plugin/26071-mcp-server)
安装并重启 IDE 后，会提供独立的 **Tools → MCP Server** 页面；
请使用插件管理器为当前 IDE 匹配的兼容版本，并保留命令执行确认。

检测失败时，界面会展示诊断信息，而不会把所有失败都解释成“服务未启用”。
界面的工具列表是模板示例，实际能力取决于服务端。

若出现 `Database is not empty and has no session table`，可能是系统 OpenCode
与 IDE 内置 OpenCode 的数据库格式不兼容。不要删除数据库或手动补表。
确认版本冲突后，可在仓库根目录的 `.env` 中显式指定 SUITE 专用数据库：

```dotenv
OPENCODE_DB=/absolute/path/to/opencode-suite-v1.db
```

重启 SUITE 后，OpenCode 任务、会话读取及 MCP 健康检查统一使用该数据库；
MCP 配置仍使用原配置文件。原数据库和历史会话不迁移、不删除，新会话独立保存。
此设置只作用于 SUITE，不改变 Android Studio 内置 Agent 或其他终端的默认数据库。
也可通过启动 SUITE 的进程环境指定 `OPENCODE_DB`，优先级高于 `.env`；
相对文件名按 OpenCode 的规则位于 `$XDG_DATA_HOME/opencode/`（默认
`~/.local/share/opencode/`）下。

### 测试 Agent 配置示例

测试 Agent 的本地覆盖文件为：

```text
SubAgents/AutoTestAgent-master/AutoTest/config/config.local.yaml
```

单层模式只使用 `unified_model`；HomeTrans 真机自测也复用该配置，UI 视觉对齐使用上面的独立模型：

```yaml
agent_mode: single

unified_model:
  name: glm-5.2
  base_url: https://dashscope.aliyuncs.com/compatible-mode/v1
  api_key_env: AUTOTEST_UNIFIED_MODEL_API_KEY
  provider: openai
  temperature: 0.1
  top_p: 0.9
  frequency_penalty: 0.5
```

分层模式使用决策模型和 GUI 执行模型：

```yaml
agent_mode: layered

decision_model:
  name: glm-5.2
  base_url: https://dashscope.aliyuncs.com/compatible-mode/v1
  api_key_env: AUTOTEST_DECISION_MODEL_API_KEY
  provider: openai
  temperature: 0.0
  top_p: 0.1
  frequency_penalty: 1.0

execute_model:
  name: gui-plus-2026-02-26
  base_url: https://dashscope.aliyuncs.com/compatible-mode/v1
  api_key_env: AUTOTEST_EXECUTE_MODEL_API_KEY
  provider: mai-ui
  max_steps: 3
```

配置页面中的测试 Agent 模型：

![测试 Agent 模型配置](img/config-autotest-agent.jpg)

配置完成后，在页面点击 **保存** 即可生效；已经启动的测试任务不会读取中途修改的配置，建议保存后再新建任务。

访问 http://localhost:21001 即可使用。

### 端口配置

| 服务 | 端口 | 配置文件 |
|------|------|----------|
| 前端 (Vite) | 21001 | `Platform/backend/config/ports.yaml` |
| 后端 (FastAPI) | 21002 | `Platform/backend/config/ports.yaml` |

## 关键能力
---

支持ATK、D2C、Android\-KMP混合工程等多场景一键迁移适配
![image.png](https://raw.gitcode.com/user-images/assets/10639727/d592c8f6-82f3-4c59-865e-23f4ffad2944/image.png 'image.png')

![image.png](https://raw.atomgit.com/user-images/assets/10074028/9a090066-3dd1-46aa-a37b-203d0f813818/image.png 'image.png')

![image.png](https://raw.atomgit.com/user-images/assets/10074028/559e036e-ef70-4240-8d14-466b864171db/image.png 'image.png')

![image.png](https://raw.gitcode.com/user-images/assets/10074028/7af5f097-9ea7-4ee7-af9e-9d6b0e3be11c/image.png 'image.png')

![image.png](https://raw.gitcode.com/user-images/assets/10074028/b17f77ef-d01b-48c7-bb87-7a798ba19153/image.png 'image.png')



## 仓库目录说明

```Plain Text
HarmonyAINativeSUITE
├── Platform            # 前后端平台工程
├── Skills              # 全部工具能力套件总目录
│   ├── android-to-arkts-ks    # 快手SKILL套件：Android 转 ArkTS
│   ├── android-to-arkts-official # 鸿蒙官方SKILL套件：Android 转ArkTS
│   └── android-to-kmp         # ATK预置模块SKILL：Android 转KMP
├── SubAgents           # 智能AI代理模块（当前内嵌 AutoTestAgent 工程）
└── .gitignore          # Git版本忽略配置
```

## 源码检索与手工用例绑定

[LargeRepoTestAgent（LRTA）](SubAgents/LargeRepoTestAgent/README.md) 提供独立 CLI：输入源码目录和手工用例，建立或复用索引，通过 CodeSearch 检索和 A2H Skill 绑定，按缺口补查，输出逐测试点结果与耗时报告。

在 SUITE 根目录安装并激活统一环境，然后进入 LRTA 目录操作：

```bash
uv sync --group lrta --locked --inexact
source .venv/bin/activate
cd SubAgents/LargeRepoTestAgent
lrta --help
```

CodeSearch 安装、宿主配置和完整运行步骤见 [LRTA 快速上手](SubAgents/LargeRepoTestAgent/docs/quickstart.md)。当前 CLI 支持 Linux/WSL2；模型服务与认证由使用者配置。索引、日志及任务报告留在本地，完整源码绑定与设备执行结果分别判断。该入口独立于平台场景调度。

## Skill方式集成
支持基于场景一件打包下载Skill，并支持接入各类Code Agent，按如下方式放置Skill
| 工具 | 检测方式 | Skills 目录 |
| --- | --- | --- |
| OpenClaw | `~/.openclaw` 或 `openclaw` CLI | `~/.openclaw/skills` |
| Claude Code | `~/.claude` 或 `claude` CLI | `~/.claude/skills` |
| DevEco Code | `~/.config/deveco` 或 `deveco` CLI | `~/.config/deveco/skills` |
| OpenCode | `~/.config/opencode` 或 `opencode` CLI | `~/.config/opencode/skills` |
| Codex | `~/.codex` 或 `codex` CLI | `~/.codex/skills` |
| Cursor | `~/.cursor` 或 `cursor` CLI | `~/.cursor/skills` |
| JiuwenSwarm | `~/.jiuwenswarm` 或 `jiuwenswarm-acp` / `jiuwenclaw-cli` CLI | `~/.jiuwenswarm/agent/workspace/skills` |

## CLI 模式
---

HarmonyAINativeSUITE 支持通过命令行（CLI）直接调用全部能力，无需启动 Web 服务。CLI 模式与 Web 模式共享同一套服务层代码，适合脚本自动化和外部 Agent 集成。

### 跨平台安装

**前置条件**（与 Web 模式相同）：
- Python 3.13+，[uv](https://docs.astral.sh/uv/)，Node.js 18+，npm
- 至少一个编码 Agent（opencode / jiuwenswarm / deveco-coder）

**Mac / Linux：**

```bash
# 克隆仓库后，一键安装所有依赖
python suite.py --install

# 或手动安装
uv sync --all-groups
npm install && node scripts/install_skills.js
```

**Windows：**

```cmd
REM 克隆仓库后，一键安装
python suite.py --install

REM 或使用 dev.bat 安装并启动
dev.bat --backend
```

### CLI 快速开始

```bash
# Mac / Linux
./suite scenario list                     # 列出所有可用场景
./suite scenario show dfx-jscrash         # 查看场景详情
./suite skill list                        # 列出已安装 Skill
./suite agent list                        # 列出可用编码 Agent

# 创建并启动任务
./suite task create \
  --scenario dfx-jscrash \
  --agent opencode \
  --source /path/to/android/project \
  --target /path/to/output

./suite task start task-xxxxxxxx          # 启动并实时输出

# 查看任务状态和产物
./suite task status task-xxxxxxxx
./suite task artifacts task-xxxxxxxx

# Windows 等价命令
suite.bat scenario list
suite.bat --json task create --scenario ... --agent ... --source ... --target ...
```

### Agent 集成

CLI 支持 `--json` 全局标志，输出结构化 JSON，便于外部 Agent（Claude、Cursor 等）程序化调用：

```bash
# 生成 Agent 集成指南（Markdown 格式，包含所有命令、场景和 Skill 信息）
./suite instructions --output AGENT_GUIDE.md

# 外部 Agent 使用 --json 获取结构化输出
./suite --json scenario list
./suite --json task create --scenario dfx-jscrash --agent opencode \
  --source /path/to/project --target /path/to/output
# → {"status": "ok", "data": {"task_id": "task-abcd1234", ...}}

./suite --json task status task-abcd1234
# → {"status": "ok", "data": {"status": "completed", "nodes": [...]}}
```

**JSON 输出格式：**

```json
// 成功
{"status": "ok", "data": { ... }}

// 错误
{"error": {"code": "TASK_NOT_FOUND", "message": "Task task-xxxx not found"}}
```

### 命令参考

| 命令 | 说明 |
| --- | --- |
| `scenario list [--group <g>]` | 列出所有可用场景 |
| `scenario show <id>` | 查看场景详情（节点、输入、输出） |
| `task create --scenario --agent --source --target [options]` | 创建任务 |
| `task start <task_id> [--no-follow] [--timeout <s>]` | 启动任务并等待完成 |
| `task status <task_id>` | 查看任务状态和节点进度 |
| `task list [--status <status>]` | 列出所有任务 |
| `task cancel <task_id>` | 取消运行中的任务 |
| `task resume <task_id>` | 从失败/取消恢复 |
| `task artifacts <task_id> [--node <node_id>]` | 查看任务产物 |
| `task stdout <task_id> <node_id> [--lines <n>]` | 查看节点 stdout |
| `skill list` / `skill show <name>` | 列出/查看已安装 Skill |
| `agent list` | 列出可用编码 Agent 及 capability |
| `init` | 安装 `suite` 为全局命令（一次性配置） |
| `instructions [--format agents\|markdown] [--output <file>]` | 生成 AGENTS.md 或集成指南 |
| `serve [--port <port>]` | 启动 Web 服务模式 |
| `version` | 输出版本号 |

### CLI 与 Web 模式关系

- **共享同一套服务**：CLI 和 Web 调用相同的 `ApplicationContainer`、`PipelineService`、`WorkflowEngine`，任务数据存储在同一目录
- **CLI 不启动 HTTP 服务**：跳过 FastAPI 路由、中间件和前端 SPA，直接调用服务层
- **任务互通**：CLI 创建的任务可在 Web 历史中查看，反之亦然（但不应同时运行）
- **安装一次即可**：CLI 和 Web 共享同一套依赖和配置

### Agent 接入指南

Suite CLI 支持任何能读取 Markdown 并执行 Shell 命令的本地编码 Agent 接入。以下以 **DevEco Code** 为例介绍三种接入方式，opencode、Codex CLI 等其他本地 Agent 同理：

#### 方式一：Suite 编排，Agent 执行

Suite CLI 作为编排器，按场景 DAG 自动为每个节点 spawn Agent 子进程，注入对应 Skill 和 Prompt。用户只需一条命令完成完整迁移流程：

```bash
# 1. 查看可用场景
./suite scenario list

# 2. 创建任务，指定 DevEco Code 为执行 Agent
./suite task create \
  --scenario full-migration-android-to-kmp \
  --agent deveco-code \
  --source /path/to/android/project \
  --target /path/to/kmp/output

# 3. 启动任务，实时查看 stdout 输出
./suite task start task-xxxxxxxx

# 4. 查看产物
./suite task artifacts task-xxxxxxxx
```

此方式下，Suite 的 `WorkflowEngine` 会：
- 按节点依赖顺序（DAG）逐个或并行启动 Agent 子进程
- 为每个节点注入对应的 Skill 内容（`SKILL.md`）和渲染后的 Prompt
- 自动执行门禁检查（输出文件存在性、JSON 校验等）
- 支持门禁失败自动修复和 remediation 回边

用户无需手动操作 Agent，全程由 Suite 编排。

#### 方式二：Agent 自动发现 Suite CLI（推荐 Agent 集成方式）

Suite CLI 可以生成 `AGENTS.md` 文件，Agent 会自动读取该文件并据此自主调用 Suite CLI 能力。用户只需一次性生成，之后在 Agent 中正常对话即可。

**一次性配置：**

```bash
# 1. 将 suite 安装为全局命令（添加到 PATH，任意目录可用）
cd /path/to/HarmonyAINativeSUITE
./suite init
# 按提示将 ~/.local/bin 加入 PATH（仅需一次）

# 2. 在工作目录生成 AGENTS.md
cd /path/to/your/project
./suite instructions --output AGENTS.md

# 或放到 opencode 全局配置目录（对所有项目生效）
./suite instructions --output ~/.config/deveco/AGENTS.md
```

生成的 `AGENTS.md` 包含：
- **何时使用 Suite CLI** — 用户提到迁移、DFX、评估等关键词时自动触发
- **如何调用每条命令** — 精确的命令语法和参数说明
- **所有可用场景** — ID、名称、描述、输入参数、节点列表
- **决策指南** — 根据用户请求关键词匹配对应场景
- **JSON 输出格式** — 如何解析 `task_id` 和 `status`

**日常使用（无需任何额外操作）：**

以 DevEco Code 为例：

```bash
# 启动 DevEco Code
deveco

# 然后直接对话，例如：
# 用户: "帮我把 /path/to/android 项目迁移到鸿蒙"
# Agent: （自动读取 AGENTS.md，发现 full-migration-android-to-kmp 场景，
#         调用 suite --json task create --scenario ... --agent deveco-coder ...，
#         启动任务，轮询状态，返回结果）
```

> Agent 读取 `AGENTS.md` 后，会根据用户的需求自动决定何时调用 Suite CLI、使用哪个场景、传入什么参数，用户无需手动执行任何 Suite 命令。该文件是 Agent 无关的，opencode、Codex CLI 等任何支持读 Markdown + 执行 Shell 命令的本地 Agent 均可直接使用。

#### 方式三：Suite Skill 直接导入 Agent

把 Suite 的 Skill 复制到 Agent 的 skill 目录，让 Agent 直接使用 Suite 的业务知识：

```bash
# 查看已安装的 Skill
./suite skill list

# 复制到 Agent 的 skill 目录（路径因 Agent 而异）
cp -r .skills/jscrash-analysis ~/.config/deveco/skills/

# 查看 Skill 内容
./suite skill show jscrash-analysis
```

复制后，Agent 在处理鸿蒙相关任务时可直接引用该 Skill 的 `SKILL.md` 内容。

#### 三种方式对比

| 方式 | 适用场景 | 优点 | 缺点 |
| --- | --- | --- | --- |
| 方式一：Suite 编排 | 完整迁移流程（多节点 DAG） | 全自动编排，门禁自动修复，无需手动操作 | 需按 Suite 场景流程执行 |
| 方式二：AGENTS.md 自动发现 | Agent 自主决策何时调用 Suite | 一次配置永久生效，用户正常对话即可 | 依赖 Agent 读取 AGENTS.md |
| 方式三：Skill 导入 | 只需要 Skill 知识，不需要编排 | 最轻量，Agent 直接使用 | 无编排和门禁能力 |

> 方式一和方式二可以组合使用：先生成 `AGENTS.md` 让 Agent 发现可用场景，Agent 调用 Suite CLI 创建任务后，Suite 内部再以方式一编排 Agent 执行各节点。

## 生成效果
---

下面展示同一组页面在原生 Android、迁移后鸿蒙和迁移后 Android 中的效果对比。示例选择 [NewPipe](https://github.com/TeamNewPipe/NewPipe) 应用进行迁移，使用 OpenCode + Qwen3.7 Max 执行。

| 页面 | Android 原工程 | 迁移后鸿蒙效果 | 迁移后 Android 效果 |
| --- | --- | --- | --- |
| 截图 1 | <img src="img/native-android-1.png" alt="Android 原工程截图 1" width="220"> | <img src="img/migrated-ohos-1.jpg" alt="迁移后鸿蒙截图 1" width="220"> | <img src="img/migrated-android-1.jpg" alt="迁移后 Android 截图 1" width="220"> |
| 截图 2 | <img src="img/native-android-2.png" alt="Android 原工程截图 2" width="220"> | <img src="img/migrated-ohos-2.jpg" alt="迁移后鸿蒙截图 2" width="220"> | <img src="img/migrated-android-2.jpg" alt="迁移后 Android 截图 2" width="220"> |
| 截图 3 | <img src="img/native-android-3.png" alt="Android 原工程截图 3" width="220"> | <img src="img/migrated-ohos-3.jpg" alt="迁移后鸿蒙截图 3" width="220"> | <img src="img/migrated-android-3.jpg" alt="迁移后 Android 截图 3" width="220"> |

<!-- BEGIN GENERATED SCENARIO CAPABILITIES -->
## 当前场景能力

当前 Catalog 共声明 **34** 个静态场景，其中 **26** 个可执行、**8** 个因缺少浏览器端到端验收而禁用。

| 场景组 | 场景数 |
| --- | ---: |
| `d2c` | 2 |
| `dfx-performance` | 8 |
| `dfx-stability` | 6 |
| `e2e-test` | 3 |
| `evaluation` | 5 |
| `full-migration` | 6 |
| `incremental-feature` | 2 |
| `incremental-migration` | 2 |

完整场景、节点、Skill、可用状态与 YAML 来源见
[自动生成的能力矩阵](docs/capability-matrix.md)。

> 本区块由 `scripts/generate_capability_matrix.py` 生成，禁止手工修改。
<!-- END GENERATED SCENARIO CAPABILITIES -->

---
## 特性清单与版本计划
| 能力模块 | 功能特性说明 | 版本号 | 版本状态 |
| ---- | ---- | ---- | ---- |
| SUITE基础能力基座 | • 用户交互&账号体系：支持邮箱、手机号注册账号 | v1.0.0 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| SUITE基础能力基座 | • 仪表盘：搭建产品核心仪表盘基座 | v1.0.0 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| SUITE基础能力基座 | • 预设场景：支持各类预设场景一键启动 | v1.0.0 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| SUITE基础能力基座 | • 历史任务管理：支持历史任务增删改查 | v1.0.0 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| SUITE基础能力基座 | • 模型配置：支持SUITE依赖模型参数配置 | v1.0.0 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| SUITE基础能力基座 | • 工程管理：优化首页展示，呈现核心功能入口与推荐内容 | v1.0.1 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| SUITE基础能力基座 | • 氛围编程：Web页面直连opencode、deveco code，打通云端编程能力 | v1.0.1 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| SUITE基础能力基座 | • 技能库管理：支持SKILL增删改查、一键下载安装全流程管理 | v1.0.2 | <span style="color:#009944;font-weight:bold">**已发布**</span>|
| SUITE基础能力基座 | • 节点自定义编排：支持基于节点维度进行自定义业务编排 | v1.1.0 | 待发布 |
| 开发Loop能力 | • 全量ATKmp转换：支持全量安卓工程转KMP工程 | v1.0.0 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 开发Loop能力 | • 全量ATArkTs转换：支持全量安卓工程转ArkTs工程 | v1.0.0 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 开发Loop能力 | • 开发Loop：基于源代码智能分析，生成L1-LX多级功能清单树 | v1.0.1 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 开发Loop能力 | • 工程增量转换：支持安卓工程增量转KMP工程 | v1.0.1 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 开发Loop能力 | • 工程增量转换：支持安卓工程增量转ArkTs工程 | v1.0.1 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 开发Loop能力 | • ATCangJie全量/增量转换：支持安卓工程转仓颉工程 | v1.0.2 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 开发Loop能力 | • Figma转ComposeUI：设计稿一键生成ComposeUI代码 | v1.0.2 |<span style="color:#009944;font-weight:bold">**已发布**</span> |
| 开发Loop能力 | • Figma转Ark-UI：设计稿一键生成鸿蒙Ark-UI代码 | v1.0.2 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 开发Loop能力 | • ATRN全量/增量转换：支持安卓工程转RN工程（含三方库转换） | v1.0.3 | 待发布 |
| 开发Loop能力 | • Figma转RN代码：设计稿一键生成RN前端代码 | v1.0.3 | 待发布 |
| 开发Loop能力 | • Figma转CangJie-UI代码：设计稿一键生成仓颉UI代码 | v1.0.2 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 开发Loop能力 | • 鸿蒙原生设备操控：提供鸿蒙原生设备操控MCP能力 | v1.0.2 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 评测能力 | • 像素级页面还原度评测 | v1.0.2 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 评测能力 | • 像素+布局级双维度页面还原度评测 | v1.0.2 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 评测能力 | • 功能正确性评测：基于GUI用例实现自动化功能校验 | v1.0.2 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 评测能力 | • 综合质量评测-稳定性：提供Testing稳定性测试能力 | v1.0.2 | 待发布 |
| 评测能力 | • 综合质量评测-性能：提供Testing性能测试能力 | v1.0.2 | 待发布 |
| 评测能力 | • 综合质量评测-UX：提供Testing UX体验测试能力 | v1.0.2 | 待发布 |
| 测试Loop能力 | • 文本用例E2E执行：支持文本测试用例端到端自动化执行，打通测试闭环 | v1.0.1 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 测试Loop能力 | • 支持自动生成测试用例 | v1.0.2 | <span style="color:#009944;font-weight:bold">**已发布**</span>  |
| 测试Loop能力 | • 支持合并测试用例冗余步骤 | v1.0.3 | 待发布 |
| 测试Loop能力 | • 支持测试用例标准化改写 | v1.0.3 | 待发布 |
| 测试Loop能力 | • 用例执行脚本基于Memory+缓存优化，提升执行效率 | v1.0.3 | 待发布 |
| 测试Loop能力 | • 支持视频播控等实时交互场景自动化操控 | v1.0.3 | 待发布 |
| 测试Loop能力 | • 测试结果智能归因：自动对测试问题进行归因分析 | v1.0.3 | 待发布 |
| DFX Loop能力 | • ArkTS OOM问题分析：输入内存快照，自动诊断JS内存泄漏并输出报告 | v1.0.2 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| DFX Loop能力 | • ArkTS OOM问题分析（可结合源码）：七阶段深度诊断，支持源码AST解析、并行SubAgent归因、修复建议 | v1.0.2 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| DFX Loop能力 | • Native OOM问题分析：输入Native内存采样数据，定位PSS/DMA/GPU泄漏根因 | v1.0.2 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| DFX Loop能力 | • JS Crash问题分析：输入JS Crash日志，智能排查修复JS崩溃问题 | v1.0.2 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| DFX Loop能力 | • CPP Crash问题分析：输入CPP Crash日志，智能排查修复CPP崩溃问题 | v1.0.2 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| DFX Loop能力 | • AppFreeze问题分析：输入AppFreeze冻屏日志，定位线程堆栈/Binder/EventHandler根因 | v1.0.2 | <span style="color:#009944;font-weight:bold">**已发布**</span> |


## 参与共建
---

欢迎Fork项目、提交PR优化能力、提交Issue反馈问题与需求，携手共建鸿蒙AI原生迁移工具生态，共创开源共赢价值。

## 参考链接
---

- [鸿蒙官方ArkTs迁移Skills](https://gitcode.com/SMAT/HomeTrans)
- [快手鸿蒙 AI Coding Skills](https://github.com/KwaiAppTeam/ks-arkts-skills)
- [kmp-migration ATK迁移](https://gitcode.com/OpenHarmonyToolkitsPlaza/kmp-migration)
- [JiuwenSwarm 官方页面](https://openjiuwen.com/jiuwenswarm)
- [OpenCode 官方文档](https://opencode.ai/docs/)
- [OpenCode 配置文档](https://opencode.ai/docs/config)
