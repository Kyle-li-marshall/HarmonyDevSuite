# HarmonyAINativeSUITE
---

**"SUITE is all you need， Harmony AI Native SUITE is all you needed\."**

内源首页 \| HarmonyAINativeSUITE \| Quick Start \| Download \| 我要提问

### 🗞️ News

 🚀 2026\-06.23 — 提供ATK/D2C/混合场景一键迁移能力，用例自动生成能力，全面升级KMP跨端迁移适配能力 
 
 🚀 2026\-06.05 — 正式发布Harmony AI Native SUITE能力体系，上线40\+Skill工具、5\+SubAgent智能代理，支持全场景迁移评测与E2E测试能力

---

## 项目介绍
---

### 愿景

打造鸿蒙AI原生开发数据飞轮生态与一站式迁移开发平台，覆盖ATK、D2C、混合场景一键迁移、代码生成、评测迭代、智能进化及Skill套件全生命周期管理能力，全方位赋能安卓工程鸿蒙化、KMP跨端改造高效落地。

### 定位

**Harmony AI Native SUITE** 鸿蒙原生迁移开发解决方案中台，聚合多场景工程迁移、质量评测、自动化测试、智能检索、Skill套件全链路管理核心能力，内置5\+生态核心场景、40\+Skill工具能力、5\+SubAgent智能代理。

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

**🧠 功能优势**：功能矩阵完备、交互简洁易用，全覆盖鸿蒙迁移研发生命周期，助力开发者高效完成Android转鸿蒙、KMP跨端改造工作

**📚 组织优势**：开源共建、多部门协同迭代，具备完善的版本维护、问题修复、技术支撑机制，为项目长期开发运维提供强力保障

**🤝 能力优势**：全能力开源共享，支持内置场景便捷接入、页面在线直接试用，同时支持Skill能力打包导出，可灵活集成至各类Agent与研发流水线

## 整体方案
---

Harmony AI Native SUITE 以多场景Skill工具集\+智能SubAgent代理为核心，构建**代码解析→工程迁移→质量评测→自动化测试→资产输出**全链路闭环解决方案，一站式解决Android工程鸿蒙化、KMP跨端迁移全流程难题，适配不同规模、不同技术栈的工程项目改造需求。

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
│  opencode / deveco-coder / jiuwenswarm       │
│  + Skills (.deveco/skills + .opencode/)      │
├─────────────────────────────────────────────┤
│           Target Projects                     │
│  Android Source / HarmonyOS / KMP             │
└─────────────────────────────────────────────┘
```

## 快速开始
---

### 环境要求

- Python 3.11+
- Node.js 18+
- npm 或 pnpm
- opencode CLI（`npm install -g opencode-ai`）或 jiuwenswarm CLI

### 安装与启动

```bash
# 1. 安装后端依赖
cd Platform/backend
pip install fastapi uvicorn pydantic pyyaml websockets

# 2. 启动后端（端口 21002）
python -m uvicorn main:app --host 127.0.0.1 --port 21002

# 3. 安装前端依赖
cd ../frontend
npm install

# 4. 启动前端（端口 21001）
npm run dev
```

访问 http://localhost:21001 即可使用。

### 端口配置

| 服务 | 端口 | 配置文件 |
|------|------|----------|
| 前端 (Vite) | 21001 | `Platform/backend/config/ports.yaml` |
| 后端 (FastAPI) | 21002 | `Platform/backend/config/ports.yaml` |

## 关键能力
---

1、支持ATK、D2C、Android\-KMP混合工程等多场景一键迁移适配
![image.png](https://raw.gitcode.com/user-images/assets/10074028/e983301d-be2c-4dd6-a6c7-e990aa17ffdd/image.png 'image.png')

![image.png](https://raw.gitcode.com/user-images/assets/10074028/899a0fbe-10e8-4cc0-90c5-14fa4f281073/image.png 'image.png')

![image.png](https://raw.gitcode.com/user-images/assets/10074028/37ca15b6-20a9-41f5-bb04-73ebe913cd8f/image.png 'image.png')

![image.png](https://raw.gitcode.com/user-images/assets/10074028/3231a4e3-1de7-4017-b320-57478c576472/image.png 'image.png')

2、提供全维度工程迁移质量综合评测，智能识别风险与优化点

3、内置E2E端到端自动化功能测试能力，保障迁移工程稳定性

4、支持超大工程代码、依赖、问题点快速检索与精准定位

5、自动生成工程功能清单与测试用例，降低人工成本

6、标准化Skill套件全生命周期管理，支持能力迭代与版本管控
![image.png](https://raw.gitcode.com/user-images/assets/10074028/aca90c38-1175-4341-af06-d58d2cd1854f/image.png 'image.png')

7、多SubAgent智能协同，实现迁移、检测、优化、输出全流程智能化

## 仓库目录说明

```Plain Text
HarmonyAINativeSUITE
├── Platform            # 前后端平台工程
├── Skills              # 全部工具能力套件总目录
│   ├── android-to-arkts-ks    # 快手SKILL套件：Android 转 ArkTS
│   ├── android-to-arkts-official # 鸿蒙官方SKILL套件：Android 转ArkTS
│   └── android-to-kmp         # ATK预置模块SKILL：Android 转KMP
├── SubAgents           # 智能AI代理模块（5+智能子代理）
└── .gitignore          # Git版本忽略配置
```

## 快速上手
---

1、克隆项目仓库

```Plain Text
git clone https://gitcode.com/OpenHarmonyToolkitsPlaza/HarmonyAINativeSUITE.git
```

2、进入核心迁移模块

```Plain Text
cd HarmonyAINativeSUITE/Skills/android-to-kmp
```

3、支持在线页面直接试用、Skill能力打包集成两种使用模式，快速落地工程迁移改造

## Skill方式集成
支持基于场景一件打包下载Skill，并支持接入各类Code Agent，按如下方式放置Skill
| 工具 | 检测方式 | Skills 目录 |
| --- | --- | --- |
| OpenClaw | `~/.openclaw` 或 `openclaw` CLI | `~/.openclaw/skills` |
| DevEco Code | `~/.config/deveco` 或 `deveco` CLI | `~/.config/deveco/skills` |
| OpenCode | `~/.config/opencode` 或 `opencode` CLI | `~/.config/opencode/skills` |
| Codex | `~/.codex` 或 `codex` CLI | `~/.codex/skills` |
| Cursor | `~/.cursor` 或 `cursor` CLI | `~/.cursor/skills` |
| Gemini | `~/.gemini` 或 `gemini` CLI | `~/.gemini/skills` |
| JiuwenSwarm | `~/.jiuwenswarm` 或 `jiuwenswarm-acp` / `jiuwenclaw-cli` CLI | `~/.jiuwenswarm/agent/workspace/skills` |

## 更多参考
---

安装完成后，JiuwenSwarm、OpenCode、DevEco Code、Codex、Cursor、Gemini 等编码 Agent 可直接识别并调用上述 Skill。

用户可以先阅读下面两个端到端指南，它们会从工具安装、API Key 配置、A2K skills 安装开始，一步步发起 Android → KMP 迁移：

- [使用 JiuwenSwarm 执行 Android → KMP 迁移](docs/jiuwenswarm-migration-guide.md)
- [使用 OpenCode 执行 Android → KMP 迁移](docs/opencode-migration-guide.md)

## 生成效果
---

下面展示同一组页面在原生 Android、迁移后鸿蒙和迁移后 Android 中的效果对比。示例选择 [NewPipe](https://github.com/TeamNewPipe/NewPipe) 应用进行迁移，使用 OpenCode + Qwen3.7 Max 执行。

| 页面 | Android 原工程 | 迁移后鸿蒙效果 | 迁移后 Android 效果 |
| --- | --- | --- | --- |
| 截图 1 | <img src="img/native-android-1.png" alt="Android 原工程截图 1" width="220"> | <img src="img/migrated-ohos-1.jpg" alt="迁移后鸿蒙截图 1" width="220"> | <img src="img/migrated-android-1.jpg" alt="迁移后 Android 截图 1" width="220"> |
| 截图 2 | <img src="img/native-android-2.png" alt="Android 原工程截图 2" width="220"> | <img src="img/migrated-ohos-2.jpg" alt="迁移后鸿蒙截图 2" width="220"> | <img src="img/migrated-android-2.jpg" alt="迁移后 Android 截图 2" width="220"> |
| 截图 3 | <img src="img/native-android-3.png" alt="Android 原工程截图 3" width="220"> | <img src="img/migrated-ohos-3.jpg" alt="迁移后鸿蒙截图 3" width="220"> | <img src="img/migrated-android-3.jpg" alt="迁移后 Android 截图 3" width="220"> |

## 特性清单与状态
---

| 标识 | 含义 |
|------|------|
| ✅ 已支持 | 功能完整，可正常使用 |
| 🟡 部分支持 | 核心功能可用，部分能力待完善 |
| 🔴 待完善 | 功能框架已搭建，但尚不可用 |
| ⚫ 未开始 | 尚未开发 |

| 类别 | 条目 | 状态 | 说明 |
|------|------|------|------|
| 场景能力 | 全量迁移、意图测试 | ✅ | 安卓转 KMP / ArkTS、源码分析到自动测试闭环 |
| 场景能力 | 增量迁移、增量功能生成、D2C、评测、E2E、DFX | 🔴 | Pipeline 或页面已规划，核心能力待接入 |
| 平台能力 | 场景配置、Pipeline、任务、日志、流程图、产物、进程监控 | ✅ | 核心执行闭环可用 |
| 平台能力 | 功能清单、测试用例、测试执行、Prompt 预览、输出隔离、旧产物清理 | ✅ | 任务产物与执行辅助能力可用 |
| 平台能力 | 多 Agent、远程真机 | 🟡 / 🔴 | opencode 完整支持，DevEco Code 基础支持；真机投屏待实现 |
| 编排能力 | 循环节点、direct 执行、自定义 Pipeline | ✅ / 🟡 | 基础编排可用，自定义 UI 待完善 |
| 编排能力 | 自定义编排页面、节点库、条件分支、并行节点 | 🔴 / ⚫ | 页面与模板待完善，分支和并行暂未支持 |
| Skill 管理 | 自动部署、检测激活、列表 API、编辑器 | ✅ / 🟡 / 🔴 | 部署和激活可用，列表与编辑能力继续完善 |
| 后端服务 | FastAPI、任务持久化、场景配置、Agent 执行、Pipeline、日志 | ✅ | REST API、WebSocket、JSON 存储和节点状态机可用 |
| 后端服务 | 测试执行、Agent 状态、设备管理 | 🟡 / ⚫ | 基础框架已具备，真实执行和设备管理待补齐 |
| 前端页面 | 仪表盘、场景选择、任务执行、历史任务 | ✅ | 主流程页面可用 |
| 前端页面 | 自定义编排、Skill 管理 | 🔴 | 页面已创建，核心编辑能力待实现 |
| Agent 适配 | opencode、DevEco Code、jiuwenswarm、deveco-coder | ✅ / 🟡 / 🔴 | opencode 完整支持，DevEco Code 基础支持，其余待适配 |
| 国际化 | 中文、英文 | ✅ / 🟡 | 中文完整支持，英文文案待补全 |

---

## API 概览

### 任务管理

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/tasks` | 获取任务列表 |
| POST | `/api/tasks` | 创建任务 |
| GET | `/api/tasks/{id}` | 获取任务详情 |
| POST | `/api/tasks/{id}/cancel` | 取消任务 |
| POST | `/api/tasks/{id}/kill-process` | 终止进程 |
| GET | `/api/tasks/{id}/processes` | 获取进程列表 |
| GET | `/api/tasks/{id}/artifacts/{type}` | 获取产物（feature_tree / test_intents） |
| GET | `/api/tasks/{id}/feature-checklist` | 获取功能清单（Markdown） |
| GET | `/api/tasks/{id}/test-intents` | 获取测试意图（原始 JSON） |

### 测试执行

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/tasks/{id}/test-execution/intents` | 获取意图摘要（分组+统计） |
| POST | `/api/tasks/{id}/test-execution/start` | 启动测试执行 |
| GET | `/api/tasks/{id}/test-execution/status` | 查询执行状态 |
| POST | `/api/tasks/{id}/test-execution/cancel` | 取消执行 |
| GET | `/api/tasks/{id}/test-execution/stdout` | 获取执行日志 |

### 场景与 Skill

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/scenarios` | 获取场景列表 |
| GET | `/api/skills` | 获取 Skill 列表 |
| GET | `/api/agents/status` | 获取 Agent 状态 |

### 实时通信

| 方法 | 路径 | 说明 |
|------|------|------|
| WS | `/api/ws/{task_id}` | WebSocket 实时日志推送 |
| GET | `/api/tasks/{id}/stdout/{node_id}` | 分页查询节点日志 |

---

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | Vue 3 + TypeScript + Vite |
| UI 框架 | Element Plus + Tailwind CSS |
| 状态管理 | Vue Composition API |
| 实时通信 | WebSocket + SSE |
| 后端 | Python + FastAPI + Uvicorn |
| 数据存储 | JSON 文件（无数据库依赖） |
| Agent | opencode-ai / jiuwenSwarm |

---

## 参与共建
---

欢迎Fork项目、提交PR优化能力、提交Issue反馈问题与需求，携手共建鸿蒙AI原生迁移工具生态，共创开源共赢价值。

## 参考链接
---

- [鸿蒙官方ArkTs迁移Skills](https://gitcode.com/SMAT/HomeTrans)
- [快手鸿蒙 AI Coding Skills](https://github.com/KwaiAppTeam/ks-arkts-skills)
- [kmp-migration ATK迁移S](https://gitcode.com/OpenHarmonyToolkitsPlaza/kmp-migration)
- [JiuwenSwarm 官方页面](https://openjiuwen.com/jiuwenswarm)
- [OpenCode 官方文档](https://opencode.ai/docs/)
- [OpenCode 配置文档](https://opencode.ai/docs/config)
