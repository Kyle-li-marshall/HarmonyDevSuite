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
│  opencode / claude / deveco-coder / jiuwenswarm │
│  + Skills (.claude/skills + .deveco/skills + .opencode/) │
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

# 1.1安装测试执行环境依赖
pip install hypium -i https://mirrors.huaweicloud.com/repository/pypi/simple
pip install xdevice -i https://mirrors.huaweicloud.com/repository/pypi/simple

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
| Claude Code | `~/.claude` 或 `claude` CLI | `~/.claude/skills` |
| DevEco Code | `~/.config/deveco` 或 `deveco` CLI | `~/.config/deveco/skills` |
| OpenCode | `~/.config/opencode` 或 `opencode` CLI | `~/.config/opencode/skills` |
| Codex | `~/.codex` 或 `codex` CLI | `~/.codex/skills` |
| Cursor | `~/.cursor` 或 `cursor` CLI | `~/.cursor/skills` |
| Gemini | `~/.gemini` 或 `gemini` CLI | `~/.gemini/skills` |
| JiuwenSwarm | `~/.jiuwenswarm` 或 `jiuwenswarm-acp` / `jiuwenclaw-cli` CLI | `~/.jiuwenswarm/agent/workspace/skills` |

## 更多参考
---

安装完成后，JiuwenSwarm、OpenCode、Claude Code、DevEco Code、Codex、Cursor、Gemini 等编码 Agent 可直接识别并调用上述 Skill。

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

### 图例

| 标识 | 含义 |
|------|------|
| ✅ 已支持 | 功能完整，可正常使用 |
| 🟡 部分支持 | 核心功能可用，部分能力待完善 |
| 🔴 待完善 | 功能框架已搭建，但尚不可用 |
| ⚫ 未开始 | 尚未开发 |

---

### 一、场景能力

#### 1. 全量迁移

| 场景 | ID | 状态 | 说明 |
|------|----|------|------|
| 安卓转 KMP | `full-migration-android-to-kmp` | ✅ | 已支持 |
| 安卓转 ArkTS | `full-migration-android-to-arkts` | ✅ | 已支持 |

#### 2. 增量迁移

| 场景 | ID | 状态 | 说明 |
|------|----|------|------|
| 安卓增量转 KMP | `incremental-android-to-kmp` | 🔴 | Pipeline 已定义，Skill 未接入 |
| 安卓增量转 ArkTS | `incremental-android-to-arkts` | ✅ | 已开放入口，使用 ArkTS 转换与构建修复 pipeline |

#### 3. 增量功能生成

| 场景 | ID | 状态 | 说明 |
|------|----|------|------|
| 鸿蒙增量生成 KMP | `incremental-feature-kmp` | 🔴 | Pipeline 已定义，PRD/设计稿解析未实现 |
| 鸿蒙增量生成 ArkTS | `incremental-feature-arkts` | 🔴 | Pipeline 已定义，PRD/设计稿解析未实现 |

#### 4. D2C (Design to Code)

| 场景 | ID | 状态 | 说明 |
|------|----|------|------|
| Figma to ComposeUI | `d2c-figma-to-composeui` | 🔴 | Figma 解析未实现 |
| Figma to ArkUI | `d2c-figma-to-arkui` | 🔴 | Figma 解析未实现 |

#### 5. 评测场景

| 场景 | ID | 状态 | 说明 |
|------|----|------|------|
| 功能完备度评测 | `eval-functional-completeness` | 🔴 | 对比分析逻辑未实现 |
| 页面还原度评测 | `eval-ui-fidelity` | 🔴 | 截图对比未实现 |
| 专项质量评测 | `eval-quality` | 🔴 | 静态分析/性能/安全扫描未实现 |

#### 6. E2E 测试

| 场景 | ID | 状态 | 说明 |
|------|----|------|------|
| 测试设计 | `e2e-test-design` | 🔴 | Pipeline 已定义，用例审查未实现 |
| 测试执行 | `e2e-test-execution` | 🔴 | Pipeline 已定义，用例执行未对接 |
| 安卓→KMP E2E | `android-to-kmp-e2e` | 🔴 | Pipeline 已定义，完整链路待联调 |

#### 7. DFX 智能定位&修复

| 场景 | ID | 状态 | 说明 |
|------|----|------|------|
| Crash 问题定位 | `dfx-crash` | 🔴 | Fault Log 解析未实现 |
| Freeze 问题定位 | `dfx-freeze` | 🔴 | Freeze Log 解析未实现 |
| OOM 问题定位 | `dfx-oom` | 🔴 | 堆内存分析未实现 |

#### 8. 意图测试

| 场景 | ID | 状态 | 说明 |
|------|----|------|------|
| 场景意图测试 | `intent-test` | ✅ | 完整支持：源码分析→功能清单→测试意图→自动执行 |

---

### 二、平台能力

| 功能 | 状态 | 说明 |
|------|------|------|
| 场景选择与配置 | ✅ | 支持场景浏览、节点选择、路径配置、Agent 选择 |
| Pipeline 执行引擎 | ✅ | 单进程 E2E 执行、节点状态跟踪、Skill 自动检测 |
| 任务管理 | ✅ | 创建、取消、持久化、历史记录 |
| 实时日志 | ✅ | WebSocket 推送、分页查询、自动滚动、节点过滤 |
| 流程图导航 | ✅ | 节点状态可视化、循环节点、点击切换 |
| 产物查看 | ✅ | ArtifactPanel 支持功能树、测试意图等 JSON 产物 |
| 进程监控 | ✅ | PID 跟踪、进程终止、Agent 类型识别 |
| 功能清单弹窗 | ✅ | Markdown 渲染、任务级产物目录 |
| 测试用例弹窗 | ✅ | 按 domain 分组、依赖类型标签、统计数据 |
| 测试执行弹窗 | ✅ | 用例选择、启动/取消、状态轮询、执行日志 |
| 远程真机 | 🔴 | 弹窗已创建，设备投屏功能未实现 |
| Prompt 预览与编辑 | ✅ | 创建前预览 E2E prompt、自定义编辑、output_path 自动修正 |
| 任务输出目录隔离 | ✅ | 每个任务独立 `test_pipeline_outputs/<task_id>/` 目录 |
| 旧产物自动清理 | ✅ | 任务启动前清理目标项目根目录下的旧产物 |
| 多 Agent 支持 | 🟡 | opencode 完整支持；claude 支持基础执行；jiuwenswarm/deveco-coder 未适配 |

---

### 三、编排能力

| 功能 | 状态 | 说明 |
|------|------|------|
| 自定义编排页面 | 🔴 | 页面已创建，拖拽编排未实现 |
| 节点库 | 🔴 | 组件已创建，节点模板未完善 |
| 自定义 Pipeline 执行 | 🟡 | 后端 `create_custom_task` 已实现，前端编排 UI 未完成 |
| 循环节点 | ✅ | 支持 `is_loop` + `sub_nodes` + `max_rounds` |
| direct 执行模式 | ✅ | 支持 `execution_mode: direct` 节点（用户交互式执行） |
| 条件分支 | ⚫ | 不支持条件跳转 |
| 并行节点 | ⚫ | 不支持并行执行 |

---

### 四、Skill 管理

| 功能 | 状态 | 说明 |
|------|------|------|
| Skill 编辑器页面 | 🔴 | 页面已创建，编辑/保存功能未实现 |
| Skill 列表 API | 🟡 | 后端 `/api/skills` 已实现，返回 `.claude/skills` 目录 |
| Skill 自动部署 | ✅ | 任务执行前自动将 Skills 复制到目标项目 |
| Skill 检测与激活 | ✅ | 通过 `__SKILL__:` 标记自动激活对应节点 |

### 五、后端服务

| 服务 | 状态 | 说明 |
|------|------|------|
| FastAPI 应用 | ✅ | 完整的 REST API + WebSocket |
| 任务持久化 | ✅ | JSON 文件存储（`data/task-*.json`） |
| 场景配置 | ✅ | YAML 配置，支持 16 个场景 |
| Agent 执行引擎 | ✅ | 支持 opencode / claude，subprocess 管理 |
| Pipeline 编排 | ✅ | 节点状态机、Skill 检测、循环支持 |
| 测试执行服务 | 🟡 | 基础框架已实现，真实测试执行待对接 |
| Agent 状态监控 | 🟡 | 基础状态查询已实现 |
| 日志捕获 | ✅ | stdout 实时捕获 + 分页查询 |
| 设备管理 | ⚫ | 路由占位，未实现 |

---

### 六、前端页面

| 页面 | 路由 | 状态 | 说明 |
|------|------|------|------|
| 仪表盘 | `/` | ✅ | 任务统计、最近任务列表 |
| 场景选择 | `/scenarios` | ✅ | 场景卡片、节点选择、路径配置、Prompt 预览 |
| 任务执行 | `/tasks/:taskId` | ✅ | 流程图、日志终端、节点列表、产物面板、进程监控 |
| 历史任务 | `/history` | ✅ | 任务列表、状态筛选、详情查看 |
| 自定义编排 | `/orchestrate` | 🔴 | 页面已创建，编排功能未实现 |
| Skill 管理 | `/skills` | 🔴 | 页面已创建，编辑功能未实现 |

---

### 七、Agent 适配

| Agent | 执行方式 | 状态 | 说明 |
|-------|----------|------|------|
| opencode | `opencode run --format json` | ✅ | 完整支持，JSON 流解析、Skill 标记检测 |
| Claude Code | `claude -p --output-format stream-json` | 🟡 | 支持基础执行，Context Overflow 重试 |
| jiuwenswarm | — | 🔴 | 未适配 |
| deveco-coder | — | 🔴 | 未适配 |

---

### 八、国际化

| 语言 | 状态 | 说明 |
|------|------|------|
| 中文 | ✅ | 完整支持 |
| 英文 | 🟡 | 部分翻译，场景名称和按钮待补全 |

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
