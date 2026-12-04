# HarmonyAINativeSUITE 技术总结

本文档基于当前仓库源码、配置和测试资产整理，用于说明 HarmonyAI Native SUITE 的技术定位、整体架构、核心模块、运行机制、扩展方式和运维约束。

## 1. 项目定位

HarmonyAI Native SUITE 是面向鸿蒙生态的本地化 AI Native 开发中台，核心目标是把 Android 工程迁移、鸿蒙工程生成、DFX 问题诊断、自动化测试、页面还原度评测、工程管理与 Skill 管理串联为可重复、可追踪、可恢复的工作流。

项目通过“静态场景目录 + DAG 工作流 + Agent/Command 节点 + Skill 注入 + 门禁与修复回边”构建一条多技术栈、全链路闭环能力：

- Android / HarmonyOS / KMP / React Native / 仓颉（Cangjie）迁移
- Figma 设计稿转 ArkUI、ComposeUI
- ArkTS、Cangjie、KMP 增量与全量迁移
- 崩溃、内存、冻结、Trace、网络、启动性能分析
- 测试用例设计、设备端到端执行、结果归因
- 页面像素与布局还原度评测
- 工程空间、历史任务、产物、日志与进程管理
- Skill、MCP、编码 Agent、真实设备和 IDE 工具集成

项目被设计为单机、单用户、可信本地工具，而不是通用多租户云平台。多数能力直接读取本机项目、调用本地 HDC/ADB、启动本地编码 Agent 子进程，并在本地持久化任务状态。

## 2. 版本与技术栈

### 2.1 版本来源

- 版本唯一来源是根目录 `pyproject.toml` 的 `[project].version`，当前为 `1.0.1`。
- 前端 Vite 读取该字段并通过 `__APP_VERSION__` 注入页面。
- 根目录 `package.json` 是 Suite Skill npm 包索引，不是应用版本声明。
- `README.md` 中的发布时间与能力说明包含 v1.0.2 内容；发布版本元数据存在漂移风险，发布前应统一更新文档与 `pyproject.toml`。

### 2.2 运行时


| 层次       | 技术                                                                              | 用途                                |
| ---------- | --------------------------------------------------------------------------------- | ----------------------------------- |
| 平台后端   | Python 3.13–3.14、FastAPI、Uvicorn、Pydantic 2                                   | API、工作流编排、进程与任务生命周期 |
| 前端       | Vue 3、TypeScript 5.7、Vite 6、Vue Router、Element Plus、Tailwind CSS 4、Vue Flow | 单页工作台和流程可视化              |
| 数据       | JSON 文件、SQLite、YAML、`.env`                                                   | 任务快照、工程空间、场景与运行配置  |
| 实时通信   | WebSocket、SSE、HTTP streaming                                                    | 任务事件、stdout、设备投屏          |
| 自动化代理 | OpenCode、JiuwenSwarm、DevEco Coder、AutoTestAgent                                | 编码、规划、GUI 自动化与会话续跑    |
| 工具集成   | HDC、ADB、MCP、Figma、DevEco/Android Studio、Playwright、Hypium                   | 设备操控、IDE 集成、D2C 和 E2E      |
| 测试       | unittest、pytest、pytest-asyncio、Vitest、Vue Test Utils、Playwright              | 后端、前端和浏览器回归              |

后端依赖通过根目录 `uv.lock` 和 `pyproject.toml` 管理；前端依赖由 `Platform/frontend/package.json` 管理；Skill 包由根目录 `package.json` 管理并安装到 `.skills/`。

## 3. 仓库结构

```text
HarmonyAINativeSUITE/
├── Platform/
│   ├── backend/                 # FastAPI、场景、工作流、任务与设备能力
│   └── frontend/                # Vue 3 管理与工作台
├── SubAgents/
│   ├── AutoTestAgent-master/    # 文本用例、GUI 执行、单/分层测试 Agent
│   ├── LargeRepoTestAgent/      # 超大仓源码检索与手工用例绑定
│   └── hometrans-cj/            # 仓颉迁移辅助与测试工具
├── .skills/                     # 仓库加载的已安装 Skill 目录
├── node_modules/                # npm Skill 包依赖
├── scripts/                    # 安装、校验、报告、安全和评测脚本
├── docs/                        # 能力矩阵、ADR、实验与技术文档
├── Platform/backend/config/     # 静态场景、端口、运行配置和 JSON Schema
├── Platform/backend/data/       # 任务、工程、MCP、会话令牌和运行产物
├── dev.sh / suite.py / suite.bat # 平台启动与跨平台入口
├── pyproject.toml               # Python 项目与依赖工作区
└── package.json                 # 可分发 Skill npm 包清单
```

### 3.1 后端关键目录


| 目录                | 职责                                                  |
| ------------------- | ----------------------------------------------------- |
| `application.py`    | 应用工厂、依赖容器、生命周期、安全中间件、SPA 挂载    |
| `routes/`           | FastAPI REST、SSE、WebSocket、设备与 Vibe Coding 接口 |
| `services/`         | 场景、任务、工作流、Agent、设备、测试和产物业务逻辑   |
| `models/`           | Pydantic 工作流、任务、工程、节点与状态模型           |
| `tools/`            | HDC、ADB、MCP、文件、Git、OpenCode 等执行工具         |
| `utils/`            | 本地安全、秘密解析、进程监督、安全路径和任务清理      |
| `config/scenarios/` | 仓库级静态场景 YAML                                   |
| `tests/`            | 后端功能、契约、安全、持久化和工作流测试              |

### 3.2 前端关键目录


| 目录               | 职责                                                              |
| ------------------ | ----------------------------------------------------------------- |
| `src/views/`       | 仪表盘、工程、场景、任务、技能、MCP、历史、配置、Vibe Coding 页面 |
| `src/components/`  | 流程图、节点日志、产物、测试、设备、遥测和终端组件                |
| `src/composables/` | 任务生命周期、日志、节点事件、流式消息与状态组合逻辑              |
| `src/features/`    | 场景可用性、任务请求、产物展示、测试报告等领域特性                |
| `src/api/`         | Axios 接口封装、会话令牌重试和 SSE/文件访问                       |
| `src/locales/`     | 中英文界面文案                                                    |
| `src/router/`      | SPA 路由                                                          |

## 4. 整体架构

```text
┌──────────────────────────────────────────────────────────┐
│ Vue 3 SPA                                                │
│ 仪表盘 / 工程 / 场景 / 任务 / Skill / MCP / 配置 / 历史 │
├──────────────────────────────────────────────────────────┤
│ HTTP / SSE / WebSocket                                   │
├──────────────────────────────────────────────────────────┤
│ FastAPI ApplicationFactory + ApplicationContainer         │
│ 场景目录 · PipelineService · ScenarioService             │
│ WorkflowCompiler · WorkflowEngine · TaskRepository       │
│ AgentExecutor · CommandRunner · TaskSupervisor           │
├───────────────┬──────────────────┬───────────────────────┤
│ Agent Adapters│ Skill Manager    │ Device / MCP / HDC     │
│ OpenCode      │ .skills/SKILL.md │ Android / HarmonyOS    │
│ DevEco Code   │ SubAgent      │ MCP Library            │
│ JiuwenSwarm   │                │ Figma / IDE             │
├───────────────┴──────────────────┴───────────────────────┤
│ File-backed task data / SQLite project data / .env config│
└──────────────────────────────────────────────────────────┘
```

架构特征：

1. `ApplicationContainer` 是进程级依赖组合根，Web 模式和 CLI 模式共用同一容器及服务实现。
2. 业务路由不再依赖全局可变的 `main.py` 单例，新代码通过 FastAPI `Depends()` 注入容器中的服务。
3. 场景只允许声明为静态 YAML；运行时自定义工作流和 `mixed/custom-orchestrate` 场景已被明确禁用。
4. 工作流中的节点类型只允许 `agent` 和 `command`。
5. 前端与后端通过本地会话令牌保护写操作，并限制默认可访问的 Host、Origin 和回环地址。

## 5. 场景与工作流

### 5.1 场景目录

场景入口是 `Platform/backend/config/scenarios.yaml`：

```yaml
version: 1
includes:
  - scenarios/**/*.yaml
```

`ScenarioCatalog` 在启动时读取、校验并原子替换内存目录。具体规则包括：

- include 模式必须位于配置目录下，禁止 `..` 和绝对路径
- 同一场景 ID 不允许重复
- 场景必须包含名称、图标、颜色、描述、类别和合法 pipeline
- 禁用场景必须提供 `availability_reason`
- 未列出场景不能处于启用状态
- 每个 pipeline 都必须通过 JSON Schema 与编译器校验

当前仓库共声明 34 个静态场景，按能力矩阵统计：

- 26 个启用场景
- 8 个因未完成验收、暂时下架或其他原因禁用
- 场景分为 D2C、DFX、E2E、评测、全量迁移、增量功能和增量迁移等组

完整列表见 `docs/capability-matrix.md`。

### 5.2 工作流模型

工作流由以下元素组成：

- `inputs`：文本、路径、文件、目录、JSON、glob、boolean 等工作流输入
- `nodes`：按 DAG 组织的 Agent 或 Command 节点
- `depends_on`：节点依赖关系
- `inputs` / `outputs`：节点输入输出及相对工作区路径
- `gates`：quick gate、model gate 和自动修复策略
- `remediation`：验证节点到前置节点的回边修复策略
- `timeout`：节点超时
- `execution_mode`：如 E2E 节点的直接执行模式

节点示例概念：

```yaml
nodes:
  - id: migrate
    type: agent
    agent:
      adapter: opencode
      skill: android-to-kmp
      requires:
        - file_system
    depends_on:
      - analyze
```

编译器会检查：

- JSON Schema 结构
- 节点 ID 格式与唯一性
- 依赖存在性、自依赖和循环
- Agent adapter、Skill 和 capability 是否可用
- 输入输出引用是否指向工作流输入或上游节点产物
- gate 与 remediation 配置
- remediation 区域是否形成合法闭环
- 节点选择的 dependency closure
- 工作流输入的类型、必填项和运行时能力要求

编译失败会收集结构化错误列表，而不是返回可部分运行的不完整 workflow。

### 5.3 DAG 调度与门禁

`WorkflowEngine` 的调度行为：

1. 根据选择节点计算依赖闭包。
2. 已成功且产物仍存在的节点可以复用。
3. 无依赖节点进入 `READY`，剩余节点保持 `PENDING`。
4. 依赖全部成功后节点变为可执行。
5. Agent 节点和 Command 节点可并行执行，只要 DAG 条件允许。
6. 节点完成后更新状态、stdout、产物、耗时和会话。

门禁包括：

- `file_exists`
- `directory_exists`
- `glob`
- `non_empty_file`
- `json_valid`
- 可选模型判断 gate
- 最大轮次的自动修复（gate auto_fix）

出现 gate 失败时，节点可把反馈写入任务目录并继续相同 Agent 会话，而不是无差别从头重建上下文。

`remediation` 是更强的声明式回边：控制节点可以根据 JSON verdict 的 `succeeded`、`remediate`、`blocked`、`failed` 分类决定继续、回退、阻塞或失败，并限制最大轮次。

## 6. 任务生命周期与持久化

### 6.1 生命周期状态

任务状态：

- `created`
- `running`
- `paused`
- `completed`
- `failed`
- `cancelled`
- `interrupted`

节点状态：

- `pending`
- `ready`
- `in_progress`
- `completed`
- `succeeded`
- `failed`
- `blocked`
- `skipped`
- `cancelled`
- `interrupted`

任务状态与节点状态分别持久化，前者表示工作流总体状态，后者表示各节点执行位置。

### 6.2 磁盘布局

每个任务使用独立目录：

```text
Platform/backend/data/tasks/<task-id>/
├── task.json
├── task.log
├── workspace/
├── nodes/
│   └── <node-id>/
│       ├── outputs/
│       ├── gates/
│       └── attempts/
├── reports/
└── tmp/
```

`task.json` 是任务事实的规范快照，由 `FileTaskRepository` 统一读写。写入流程包括：

- 修订号 CAS 校验
- 严格任务和节点路径校验
- 临时文件落盘并 `fsync`
- 原子 `os.replace`
- 更新目录缓存
- 旧版顶层 `task-*.json` 快照迁移或清理
- 文件损坏时隔离到 quarantine

这样可以降低并发回调、日志刷新和节点完成事件同时写盘时互相覆盖的风险。

### 6.3 实时状态

进程级 `TaskRuntimeRegistry` 保存以下非持久状态：

- asyncio managed task
- 子进程句柄
- stdout 缓冲区
- WebSocket 订阅者
- SSE 队列
- 设备或其他可关闭资源

持久状态保存在 `task.json`；进程重启后可恢复任务快照，但正在运行的进程句柄不跨进程恢复。

### 6.4 健壮关闭

应用关闭时，`graceful_shutdown()` 会：

1. 停止新任务准入。
2. 将运行中任务标记为 `interrupted`。
3. 将运行中的节点标记为 `interrupted`。
4. 关闭设备资源和进程组。
5. 等待或终止子进程。
6. 持久化最终快照并清理运行时注册表。

## 7. Agent 与 Skill

### 7.1 编码 Agent Adapter

默认适配器有：

- `opencode`
- `deveco-coder`
- `jiuwenswarm`

适配器统一处理：

- 可执行文件发现与兼容性检查
- Agent prompt 与 Skill 组合
- 会话启动与续跑
- JSONL/stdout 协议解析
- 诊断提取与敏感信息脱敏
- 子 Agent 会话查询
- MCP 配置注入
- 工作目录和外部目录权限边界

`AgentExecutor` 在启动前检查 capability，例如：

- `skill`
- `session_continue`
- 文件系统能力
- 特定场景或节点要求的能力

因此场景节点声明的是能力需求，而不是把具体 CLI 参数散落在业务代码中。

### 7.2 Skill 系统

`SkillManager` 从 `.skills/*/SKILL.md` 和 `.skills/*/*/SKILL.md` 加载 Skill，当前仓库包含 81 个 Skill Markdown 资产。加载时：

- Skill 名称等于目录名
- 重名 Skill 会导致目录加载失败
- 会读取伴随 SubAgent 配置
- 会识别 `.skill-source.json` 与受信任来源
- 支持绝对本地路径形式的外部 Skill
- 支持远端 Git Skill 拉取，但只接受信任域名

Skill 入口通常是 `SKILL.md`；配套脚本、模板、引用、二进制工具和 `agents/` 子代理可以与 Skill 目录共同发布。

根目录 Skill 包通过 npm 包分发；`scripts/install_skills.js` 根据包清指纹同步并更新 `.skills/`。

### 7.3 SubAgent

仓库内主要 SubAgent：

- `AutoTestAgent-master`：文本用例转执行意图、设备操控、分层决策和执行、报告审查。
- `LargeRepoTestAgent`：源码索引、代码检索、手工用例绑定和逐测试点报告。
- `hometrans-cj`：仓颉迁移逻辑、UI、测试和工具链辅助。

SubAgent 与工作流节点是两层概念：

- SubAgent 是独立执行角色或程序集合。
- Workflow Node 是平台调度和门禁的最小持久化单位。

## 8. 前端与用户流程

### 8.1 页面导航

前端路由包括：

- `/` 仪表盘
- `/project-management` 工程空间
- `/vibe-coding` 氛围编程
- `/skills` Skill 管理与编辑
- `/mcp-library` MCP 实例和 IDE 集成
- `/history` 历史任务
- `/config` 平台运行配置
- `/run/:taskId` 流程任务工作台

`/scenarios` 已重定向到仪表盘；平台场景列表以仪表盘中的预设场景入口呈现。

### 8.2 任务交互

任务工作台由以下组合模块支撑：

- `PipelineFlow` / `PipelineFlowNode`：节点拓扑与状态
- `WorkflowInputForm`：动态工作流输入
- `StdoutTerminal`：节点实时日志
- `ArtifactPanel`：产物浏览与下载
- `NodeGatePanel`：门禁状态
- `ProcessMonitorPanel`：进程管理
- `DeviceScreencastPanel`：HDC/设备实时画面
- 测试设计、执行、报告和归因对话框

前端使用 `/api/tasks/:id/stream/:nodeId` SSE 接收节点流式输出，并通过 Axios `/api/tasks` 调用进行任务管理。写操作携带本地会话令牌，收到 401 时会刷新令牌并重试一次。

### 8.3 Vibe Coding

Vibe Coding 页面允许在已有工程或任务中启动编码 Agent 会话、流式查看会话事件，并读取或继续历史会话。它与静态场景工作流共享 Agent adapter，但绕过节点编排，适合交互式开发。

## 9. REST、SSE 与 WebSocket

主要路由域：


| 路由域             | 能力                                      |
| ------------------ | ----------------------------------------- |
| `/api/scenarios`   | 场景列表、分组、详情                      |
| `/api/tasks`       | 任务、节点、产物、日志、trace、恢复、取消 |
| `/api/skills`      | Skill 列表、读取、编辑、拉取、打包        |
| `/api/subagents`   | SubAgent 文件浏览                         |
| `/api/agents`      | 编码 Agent 状态、安装、校验               |
| `/api/projects`    | 工程空间、分析、功能树、架构图            |
| `/api/devices`     | HDC 设备发现和屏幕投流                    |
| `/api/config`      | 平台运行配置、Figma、模型和秘密状态       |
| `/api/mcp-library` | MCP 实例、绑定、健康检查、IDE 模板        |
| `/api/vibe-coding` | Agent 对话、服务启动、停止和会话历史      |
| `/api/health`      | 后端健康和版本                            |
| `/api/session`     | 本地会话令牌                              |

实时接口包括：

- `/api/tasks/{task_id}/stream/{node_id}`：SSE stdout
- `/ws/tasks/{task_id}`：任务/进程事件
- `/api/devices/{device_sn}/screencast`：设备投屏 WebSocket

默认前端开发代理将 `/api`、`/ws` 转发到后端，并将外部能力代理到受控目标。

## 10. 本地安全与秘密管理

### 10.1 本地访问边界

后端默认只允许本地 Host 和 Origin，并提供：

- `/api/session` 会话令牌
- `X-Suite-Session` 写操作令牌
- CORS 白名单
- 默认回环与本机来源校验
- 敏感字段脱敏
- 安全路径分段校验

令牌持久化于 `Platform/backend/data/.session_token`，生成后在进程重启间保持一致。

### 10.2 配置与秘密

配置分为三类：

1. `Platform/backend/config/runtime.yaml`：本机运行配置，不提交真实密钥。
2. `SubAgents/AutoTestAgent-master/AutoTest/config/config.local.yaml`：测试 Agent 模型配置。
3. 根目录 `.env`：真实 API Key、Figma Token 等秘密，只保存在本机。

`runtime.yaml` 使用 `*_env` 字段引用环境变量，后端通过 `SecretResolver` 在读取时注入实际值，保存时再把明文剥离回 `.env`。未填写的新密钥不会覆盖已有密钥。

相关密钥包括视觉多模态模型、Figma、AutoTest、仓颉/Cangjie 上下文与模型服务等。日志输出和前端返回值不应暴露实际密钥。

### 10.3 路径与产物安全

任务、节点和产物都经过安全路径校验，禁止：

- 路径分隔符和空路径段
- `.` / `..`
- 不允许的 Windows 或 POSIX 绝路径
- 任务产物路径逃逸任务目录
- 扫描或下载忽略目录中的构建缓存、源码代理等无关产物

## 11. 配置与运行

### 11.1 必备环境

- Python 3.13–3.14
- Node.js 18+，推荐 Node 22.5+
- `uv`
- npm
- 至少一个编码 Agent：OpenCode、JiuwenSwarm 或 DevEco Coder
- 设备场景需要 HDC/ADB 和 DevEco/Android 工具链

### 11.2 启动模式

开发模式：

```bash
./dev.sh
```

仅后端：

```bash
./dev.sh --backend
```

生产构建并由 FastAPI 提供 SPA：

```bash
./dev.sh --build
```

跨平台 Python 启动入口：

```bash
python suite.py
python suite.py --backend
python suite.py --build
python suite.py --cli
python suite.py --install
```

默认端口：


| 服务     | 地址                                |
| -------- | ----------------------------------- |
| 前端     | `127.0.0.1:21001`                   |
| 后端     | `127.0.0.1:21002`                   |
| 健康检查 | `http://127.0.0.1:21002/api/health` |

端口定义在 `Platform/backend/config/ports.yaml`。

### 11.3 CLI

CLI 与 Web 模式共用 `ApplicationContainer`、`ScenarioCatalog`、`PipelineService` 和 `WorkflowEngine`；CLI 不启动 HTTP 服务。

主要命令包括：

```text
suite scenario list/show
suite task create/start/status/list/cancel/resume/artifacts/stdout
suite skill list/show
suite agent list
suite init
suite instructions
suite serve
suite version
```

`--json` 模式提供结构化成功或错误输出，适合外部 Agent 发现和调用场景。

外部 Agent 可以通过以下方式接入：

1. Suite 编排，Agent 执行节点。
2. 读取生成的 `AGENTS.md` 后自主调用 Suite CLI。
3. 直接导入 Suite Skill，仅使用 Skill 知识，不获得平台编排能力。

## 12. 测试与质量保障

仓库内包含：

- 47 个后端测试文件
- 28 个前端测试或规格文件
- 场景契约、工作流、门禁、修复和持久化测试
- Secret、本地安全、路径和任务所有权测试
- Android 资源、Cangjie、KMP、ArkTS、RN、Figma 和 DFX 场景测试
- Vitest 单元测试与 Playwright E2E 测试

常用验证命令：

```bash
# 后端
uv run --directory Platform/backend python -m unittest discover -s tests -p 'test_*.py'

# 前端
npm --prefix Platform/frontend test
npm --prefix Platform/frontend run typecheck
npm --prefix Platform/frontend run build

# Playwright
npm --prefix Platform/frontend exec -- playwright install chromium
npm --prefix Platform/frontend run test:e2e

# 能力矩阵、发布、密钥检查
uv run python scripts/generate_capability_matrix.py --check
uv run python scripts/check_release.py
uv run python scripts/scan_secrets.py
```

新增场景或工作流后应至少执行：

- `scripts/validate_scenario.py`
- capability matrix 生成或检查
- 对应场景契约测试
- 至少一个真实产物门禁或自动修复测试

## 13. 核心能力域

### 13.1 迁移与代码生成

- Android → KMP：需求、源码分析、增量迁移、验证、测试和报告
- Android → ArkTS：HomeTrans 完整流程、规格、UI、逻辑、视觉对齐和真机测试
- Android → Cangjie：规格、UI、逻辑、构建、审查与测试闭环
- Android → RN：审计、规格、实现、问题修复和报告
- 增量迁移：根据源码差异或功能范围生成只涉及目标改动的迁移节点
- 增量功能：解析 PRD 与设计稿，生成 ArkTS/KMP 功能代码
- D2C：Figma 页面获取、React 预览、ArkUI/ComposeUI 生成与还原度校验

### 13.2 DFX 与性能

- JS/CPP/Native Crash
- ArkTS / Native OOM
- AppFreeze
- 内存峰值、内存优化、直播内存
- 冷启动、HyperStartup
- 网络日志、Trace 分析和 Trace 格式转换

### 13.3 测试与评测

- Feature checklist 与测试用例生成
- 文本用例 E2E 执行
- 单 Agent 与分层 Agent 模型
- 多设备协同和角色绑定
- UI Fidelity / 视觉对齐
- 功能完备度与专项质量评测
- 测试报告、证据资产和智能归因

## 14. 数据与产物边界

### 14.1 数据所有权


| 数据                   | 所有者                                   |
| ---------------------- | ---------------------------------------- |
| 场景目录               | 静态 YAML + ScenarioCatalog              |
| Task 状态              | FileTaskRepository                       |
| 任务运行句柄和日志缓冲 | TaskRuntimeRegistry                      |
| 进程生命周期           | TaskSupervisor                           |
| Agent 会话             | AgentAdapter 与 Agent 自身数据库         |
| Skill 内容             | `.skills/` 和 SkillManager               |
| 工程信息               | SQLite project database                  |
| MCP 实例               | `Platform/backend/data/mcp_library.json` |
| 密钥                   | 根目录`.env`                             |
| 非密钥运行配置         | `runtime.yaml` / `config.local.yaml`     |

### 14.2 产物类别

平台支持文本、JSON、YAML、HTML、图片、APK/HAP/HAR、日志、ZIP、表格、PDF、视频和目录型产物，并对产物进行安全展示和类型识别。任务产物必须位于任务目录或明确注册的任务历史目录中。

## 15. 扩展指南

### 15.1 新增场景

1. 在 `Platform/backend/config/scenarios/<group>/` 新建 YAML。
2. 声明唯一 `id`、名称、图标、颜色、描述、类别和 pipeline。
3. 使用 `agent` 或 `command` 节点，并声明依赖。
4. 为 Agent 节点选择已有 adapter 和 Skill。
5. 声明输入、输出、gate 和 remediation。
6. 在 `scenarios.yaml` 的 glob include 范围内确保可发现。
7. 运行场景校验脚本和 capability matrix 检查。
8. 添加契约测试与至少一个成功回归场景。

### 15.2 新增 Skill

1. 在 `.skills/<category>/<skill-name>/` 创建目录或由 npm 包安装。
2. 添加 `SKILL.md` 主入口。
3. 将脚本、模板和依赖放在 Skill 自身目录。
4. 若有伴随 SubAgent，在对应目录中声明。
5. 确保名称全局唯一。
6. 在场景中通过节点的 `agent.skill` 引用。
7. 使用 `SkillManager` 或平台 Skill 页面验证加载。

### 15.3 新增 Agent Adapter

1. 在 `agent_adapters.py` 实现新的 `AgentAdapter`。
2. 声明 capability。
3. 实现可执行文件发现、命令准备、事件解析和会话能力。
4. 在 `AgentAdapterRegistry.with_defaults()` 注册。
5. 增加适配器诊断、可用性和会话测试。
6. 更新前端 Agent 类型和平台文案。

### 15.4 新增 MCP

MCP Library 可配置：

- stdio / SSE / Streamable HTTP
- 全局或项目作用域
- Agent binding
- health probe
- IDE 自动模板安装

新增模板时应区分平台、Agent 和项目作用域，并避免把真实密钥写入实例 JSON 或配置文件。

## 16. 构建与交付

### 16.1 开发构建

前端：

```bash
npm --prefix Platform/frontend run build
```

后端不需独立编译，Uvicorn 在 Python 虚拟环境中直接运行。

### 16.2 生产模式

`dev.sh --build` / `suite.py --build` 会：

1. 构建 `Platform/frontend/dist`
2. 启动后端 Uvicorn
3. FastAPI 在根路径挂载 SPA
4. 对未知前端路由回退到 `index.html`
5. `/api` 和 `/ws` 保持为后端路由，不回退成前端页面

### 16.3 发布前检查

建议按以下顺序验证：

1. 版本号和发布说明一致。
2. 能力矩阵是最新生成产物。
3. 所有已启用场景可编译。
4. Secret 扫描无真实密钥。
5. 后端测试和前端测试通过。
6. 前端生产构建通过。
7. HDC/DevEco/ADB 等本机工具配置不被提交。
8. `.env`、`runtime.yaml`、本地数据库和任务目录保持本机状态。

## 17. 已知技术约束与演进重点

### 17.1 当前约束

- 平台定位为本机单用户工具，不具备完整多租户认证。
- 静态场景禁止运行时自定义工作流，后续如开放自定义编排需加强租户、路径和能力隔离。
- 正在运行的任务进程和实时缓冲区不跨进程持久化；冷启动后任务只能恢复快照或重试。
- README 发布版本与 `pyproject.toml` 版本存在差异，需要在发布流程中统一。
- 部分场景为禁用状态，能力矩阵是可执行能力的权威来源。
- Agent 与 MCP 的实际可用性取决于本机 CLI、IDE 和设备环境。
- 大量场景依赖外部项目、SDK、模型服务或真实设备，无法只通过静态单元测试验证完整效果。

### 17.2 推荐演进

1. 增加统一发布版本检查，防止 README、package 和 Python 元数据漂移。
2. 提升工作流模板化能力，同时保持静态 catalog 的安全和可审计性。
3. 为任务快照引入定期 integrity/indexing，并增加跨版本迁移测试。
4. 把 Cangjie 的硬编码 CodeGraph Skill allowlist 改为 Skill 元数据驱动。
5. 为所有场景提供明确运行时 capability、依赖工具和资源需求。
6. 进一步统一 Agent 日志、trace、artifact 和 session 统计格式。
7. 为 MCP 实例健康状态增加可观测性指标和历史趋势。
8. 将浏览器端验收从人工禁用机制提升为自动化可用性门禁。
9. 将本地安全策略做成可测试的配置策略包，而不是散落在中间件和路由内。1

## 18. 快速定位源码


| 问题                    | 优先查阅                                                                 |
| ----------------------- | ------------------------------------------------------------------------ |
| 应用如何启动            | `Platform/backend/main.py`、`Platform/backend/application.py`            |
| 场景从哪里加载          | `services/scenario_catalog.py`、`config/scenarios.yaml`                  |
| 工作流如何校验          | `services/workflow_compiler.py`、`config/workflow.schema.json`           |
| 节点如何调度            | `services/workflow_engine.py`                                            |
| 任务状态如何保存        | `services/file_task_repository.py`、`services/task_directory_service.py` |
| Agent 如何启动          | `services/agent_executor.py`、`services/agent_adapters.py`               |
| 子进程如何监督          | `utils/task_supervisor.py`、`services/task_runtime_registry.py`          |
| Skill 如何发现          | `services/skill_manager.py`、`.skills/`                                  |
| 模型与密钥如何配置      | `services/environment_config_service.py`、根目录 `.env`                  |
| REST 接口在哪里         | `Platform/backend/routes/`                                               |
| 前端页面入口            | `Platform/frontend/src/router/index.ts`、`src/views/`                    |
| CLI 与 Web 是否共用能力 | `Platform/backend/cli/container.py`、`services/pipeline_service.py`      |
| 发布能力矩阵            | `scripts/generate_capability_matrix.py`、`docs/capability-matrix.md`     |
