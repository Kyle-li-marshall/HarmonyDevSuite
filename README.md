# HarmonyAINativeSUITE
---

**"SUITE is all you need， Harmony AI Native SUITE is all you needed\."**

> 当前发布版本：`1.0.1`（唯一版本源：[pyproject.toml](pyproject.toml) 的 `[project].version`）

### 🗞️ News

🚀 2026\-07.15 — v1.0.1 基础能力支持：工程管理、Vibe Coding；生码和迁移能力支持：ATKmp（增量）、ATArkTs（增量）、文本用例E2E执行

🚀 2026\-06.23 — v1.0.0 基础能力支持：仪表盘、预设场景、历史任务管理；生码和迁移能力支持：ATKmp、ATArkTs

---

## 项目介绍
---

### 产品边界声明

> 本版本是**单机、单用户、可信本地开发工具**，不是多人或云端平台。详见 [ADR-0001](docs/adr/0001-single-machine-single-user-boundary.md)。
>
> 当前版本：默认监听 `127.0.0.1`，不提供账号体系，不支持公网或局域网共享访问。多用户能力是另一条独立产品路线，不在本版本实现。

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
│  opencode / claude / deveco-coder / jiuwenswarm │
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
- opencode CLI（`npm install -g opencode-ai`）或 jiuwenswarm CLI

### 安装与启动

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

4、安装Devecocode
```bash
npm i -g @deveco/deveco-code
```

## 环境配置

启动前端和后端后，推荐访问 [http://localhost:21001/config](http://localhost:21001/config)，在左侧 **配置** 页面统一维护运行环境、视觉模型、Figma Token 和测试 Agent 模型。非秘密配置与秘密引用写入 YAML；页面中输入的真实密钥只写入根目录 `.env`（Git 忽略、权限 `0600`）：

| 配置范围 | 配置文件 | 主要用途 |
| --- | --- | --- |
| 平台运行配置 | `Platform/backend/config/runtime.yaml` | DevEco/HDC 路径、视觉模型元数据、秘密环境变量名、Benchmark 工作目录等 |
| 测试 Agent 配置 | `SubAgents/AutoTestAgent-master/AutoTest/config/config.local.yaml` | E2E 测试 Agent 模式、模型服务和秘密环境变量名 |
| 本机秘密 | `.env` | API Key、Figma Token 等真实值；也可由同名进程环境变量覆盖 |

> API Key 和 Token 在页面/API 返回时只暴露“是否已配置”，不回显真实值。编辑已有配置时，密钥输入框留空并保存会保留原值。请勿提交 `.env`，也不要把真实密钥写进 YAML、README、Issue 或日志。

### 必填项速查

| 使用能力 | 需要配置 | 说明 |
| --- | --- | --- |
| 文本用例 E2E 测试（Single） | `autotest.agent_mode: single`、`unified_model` | 单 Agent 完成测试决策与执行，必须填写模型名称、Base URL 和 API Key |
| 文本用例 E2E 测试（Layered） | `autotest.agent_mode: layered`、`decision_model`、`execute_model` | Decision Agent 负责规划，Execute Agent 负责 GUI 操作；两个模型都需要可用的 API Key |
| UI 视觉对齐/截图分析 | `ui_visual_alignment.multimodal_model` | 配置支持图片输入的多模态模型；关闭 `enabled` 后不会调用 |
| Figma URL 自动取图 | `figma.token` | 填写有目标设计文件读取权限的 Figma Personal Access Token |
| Figma 手工素材模式 | 无需 Figma Token | 在场景中上传设计稿截图和布局树即可 |
| HarmonyOS 真机测试 | `tools.hdc_path` | 指向 DevEco Studio SDK 中的 `hdc` 可执行文件 |
| DevEco 工具链 | `tools.deveco_path` | 指向 DevEco Studio 安装目录 |

同一模型服务下，`unified_model`、`decision_model` 和 `execute_model` 可以使用相同的 API Key；如果执行模型来自另一服务，则分别填写对应 Key。

### 平台与 Figma 配置示例

`Platform/backend/config/runtime.yaml` 示例：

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

配置页面中的视觉模型与 Figma Token：

![视觉模型与 Figma Token 配置](img/config-visual-figma.jpg)

### 测试 Agent 配置示例

测试 Agent 的本地覆盖文件为：

```text
SubAgents/AutoTestAgent-master/AutoTest/config/config.local.yaml
```

单层模式只使用 `unified_model`：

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
![image.png](https://raw.atomgit.com/user-images/assets/10074028/70941f18-97c3-4233-8825-56c9a2024cb5/image.png 'image.png')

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

当前 Catalog 共声明 **23** 个静态场景，其中 **15** 个可执行、**8** 个因缺少浏览器端到端验收而禁用。

| 场景组 | 场景数 |
| --- | ---: |
| `d2c` | 2 |
| `dfx` | 6 |
| `e2e-test` | 3 |
| `evaluation` | 5 |
| `full-migration` | 3 |
| `incremental-feature` | 2 |
| `incremental-migration` | 2 |

完整场景、节点、Skill、可用状态与 YAML 来源见
[自动生成的能力矩阵](docs/capability-matrix.md)。

> 本区块由 `scripts/generate_capability_matrix.py` 生成，禁止手工修改。
<!-- END GENERATED SCENARIO CAPABILITIES -->

---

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
