# HarmonyAINativeSUITE 工程评估总报告

> 评估日期：2026-07-23  
> 架构方案修订：2026-07-25  
> 评估基线：`main@f1b25b5`  
> 评估方式：只读代码审查、仓库度量、后端单元测试、前端类型检查/测试/生产构建  
> 约束：未修改任何业务代码；未读取或披露工作区中的真实密钥

## 1. 结论先行

HarmonyAINativeSUITE 已经具备可运行的产品雏形和相当丰富的迁移、评测、自动化能力，KMP 迁移契约与回迁闭环尤其有较多自动化测试保护。但当前工程不适合直接作为“可被局域网或互联网访问的通用平台”发布，也不适合继续以堆叠分支的方式扩展新场景。

当前最重要的判断不是“是否要把 6308 行的服务拆小”，而是先明确产品边界：

- 如果它是单机、单用户、可信本地环境中的开发工具，应明确坚持本地安全模型，默认只监听 loopback，并给所有高权限写操作增加本地会话保护。
- 如果它要成为多人或云端平台，现有无身份、无授权、任意本地工程访问、进程级全局状态的基础不能沿用，需要另立多用户架构项目；不能通过在现有路由上补一个登录页来解决。

在“单机开发平台”这一最小合理假设下，当前状态评定如下：

| 维度 | 评分（10 分） | 判断 |
| --- | ---: | --- |
| 功能完整度 | 7 | 21 个预设场景、85 个后端端点，核心链路较丰富 |
| 领域测试 | 7 | KMP 契约、节点边界、回迁循环测试较强 |
| 构建可用性 | 5 | 前端可构建，但安装说明、Python 版本和依赖源互相冲突 |
| 架构可演进性 | 3 | 调度、路由、运行时、持久化、具体场景高度耦合 |
| 可靠性 | 3 | 进程内状态、无锁 JSON 覆盖、重启状态推断存在数据风险 |
| 安全性 | 2 | 高权限 API 无认证，CORS 和监听策略过宽，存在目录逃逸风险 |
| 可观测性 | 3 | 有过程日志，但缺少统一事件、关联 ID、错误统计和有效健康检查 |
| 前端可维护性 | 4 | 类型检查通过，但超大视图、脆弱源码字符串测试和大首包并存 |
| 仓库治理 | 2 | 224.3 MiB 受控文件、100 MiB JAR、70 MiB 近重复资料、无根许可证 |
| 文档可信度 | 3 | 快速开始不可复现，版本与“已发布能力”描述不一致 |

综合判断：**功能原型阶段后期，工程化基线尚未闭合**。应先用 4～6 个小步关闭安全、可复现构建、测试和状态持久化问题，再开始模块拆分。

已确定的重构方向是：Platform 只做静态 YAML 流程编排，流程节点收敛为 Agent 和 Command 两类；业务能力进入 Skill，Agent 差异进入 Adapter，HDC/MCP/Git/Figma/DevEco 等独立能力进入公共工具。新增复用现有能力的流程只提交一个 YAML。任务继续使用独立目录和一个 task.json，不引入 SQLite、Artifact 抽象或运行时动态流程。

## 2. 评估范围与事实基线

### 2.1 仓库组成

仓库实际上包含四类不同生命周期的资产：

1. `Platform/`：Vue 3 前端与 FastAPI 后端，是主产品运行时。
2. `Skills/`：迁移、分析、验证等 Skill 及大规模知识资料。
3. `SubAgents/AutoTestAgent-master/`：完整内嵌的 AutoTestAgent 工程，包含自己的后端、前端、测试和依赖描述。
4. `Platform/backend/benchmarks/`：KMP benchmark 定义、完整模板和压缩包。

这四类资产目前统一放在一个 Git 仓库，却没有清晰定义“源码依赖、运行时依赖、生成物、第三方镜像、可下载资源”之间的边界。

### 2.2 规模

| 指标 | 当前值 |
| --- | ---: |
| Git 跟踪文件 | 4,379 |
| Git 跟踪内容体积 | 224.3 MiB |
| `.git` pack | 260.12 MiB |
| 主平台 Python/TS/Vue 总行数 | 56,946 |
| 后端生产 Python | 31,990 行 |
| 后端测试 Python | 8,310 行 |
| 前端 `src` | 16,631 行 |
| 后端 API 端点 | 85 |
| 超过 1000 行的核心源码文件 | 14 |
| `pipeline_service.py` | 6,308 行 |
| `agent_runner.py` | 3,365 行 |
| `routes/tasks.py` | 2,216 行 |
| `PipelineRunView.vue` | 2,698 行 |
| 跟踪的 JAR | 25 个，共约 100 MiB |
| 两份 HarmonyOS 参考资料目录 | 各约 35 MiB |
| 两份资料中内容哈希相同的文件 | 1,408 个 |

### 2.3 验证结果

| 检查 | 结果 |
| --- | --- |
| `npm exec vue-tsc -- --noEmit` | 通过 |
| Vite 生产构建（输出到 `/tmp`） | 通过，有大 chunk 警告 |
| 前端 `node --test tests/*.test.mjs` | 13 项中 10 通过、3 失败 |
| 后端 `unittest discover` | 运行 257 项；254 通过、3 个模块导入错误 |
| 后端 `pytest` | 无法启动：环境未安装 `pytest` |

后端 3 个导入错误分别来自：

- `starlette.testclient` 需要当前环境未安装的 `httpx2`；
- benchmark 契约测试需要未安装的 `jsonschema`；
- MCP Library 测试同样被 `httpx2` 阻断。

前端 3 个失败均来自 `pipelineRunFlowLayout.test.mjs`，说明实现与源码字符串契约已经漂移。生产构建虽成功，但主入口 chunk 为 1,163.46 kB（gzip 381.92 kB），`PipelineRunView` chunk 为 351.14 kB（gzip 114.85 kB），主 CSS 为 401.19 kB。

本次没有运行需要真机、DevEco、外部模型、Figma 或联网安装的端到端测试；这些依赖没有可复现的本地替身。

## 3. 当前架构

```text
Vue 页面/组件
    │ REST + WebSocket + SSE
    ▼
FastAPI 路由（85 个端点）
    │ 大量通过 `from main import ...` 获取全局单例
    ▼
PipelineService / AgentRunner / 各场景 Service
    ├── 进程内任务、进程、订阅者、队列字典
    ├── asyncio 子任务与本地子进程
    ├── JSON 任务文件
    ├── SQLite 工程库
    ├── 目标工程与任务产物目录
    └── 外部 CLI / MCP / DevEco / HDC / AutoTestAgent
```

核心问题是边界混合：

- `PipelineService` 同时负责领域编排、进程管理、状态机、WebSocket 广播、产物规则、KMP 循环、D2C 循环、设备安装和 JSON 持久化。
- `AgentRunner` 同时负责命令构造、Skill 安装、工作区准备、提示词生成、多个 Agent 协议解析和进程输出格式化。
- 路由层不只是 HTTP 适配器；`routes/tasks.py`、`routes/projects.py`、`routes/devices.py` 中包含大量业务规则和进程逻辑。
- JSON 任务库、SQLite 工程库、目标工程中的 `.a2c`/`test_pipeline_outputs` 共同组成事实来源，没有统一的一致性规则。

## 4. 问题清单

优先级定义：

- **P0 / 发布阻断**：在扩大使用范围前必须处理，可能导致任意文件修改、密钥泄漏或任务事实错误。
- **P1 / 近期处理**：持续开发会快速放大成本，或在重启、并发、安装时造成高概率故障。
- **P2 / 计划治理**：不立即阻断本地使用，但应进入明确迭代。

### 4.1 P0：安全边界与产品能力不匹配

#### SEC-01：高权限 API 无认证，且默认允许任意跨域调用

证据：

- `Platform/backend/main.py:67-74` 默认 `CORS_ALLOWED_ORIGINS="*"`，允许所有方法和请求头。
- `Platform/frontend/vite.config.ts:6-12` 和启动脚本使开发前端监听 `0.0.0.0`。
- 后端 API 能修改 Skill、配置和 Agent 配置，安装全局 npm 包，启动/终止 Agent 与设备进程，读取本地工程。
- `README.md:307` 声称账号体系已经发布，但工程中没有登录、会话、鉴权或授权中间件。

影响：

- 访问恶意网页时，浏览器可尝试跨域调用本机服务；当前后端会主动允许。
- 同一局域网用户可通过监听在全网卡上的开发前端代理调用本机高权限 API。
- “账户已发布”的文档会造成错误安全预期。

结论：在未实现多用户安全模型前，应把产品明确约束为本机单用户工具，并强制 loopback、受限 Origin/Host 和本地会话令牌。完整账号系统不是当前最短路径。

#### SEC-02：Skill/SubAgent 路径解析可逃逸允许目录

证据：

- `routes/skills.py:14-17` 直接拼接未校验的 `category` 和 `skill_name`。
- `routes/skills.py:115-117`、`:135-137` 使用字符串 `startswith` 判断路径归属；`/x/skill-copy` 会被误认为位于 `/x/skill` 内。
- `routes/subagents.py` 允许 `subagent_name` 直接参与路径拼接，`..` 可使候选目录变成 `SubAgents` 的父目录；后续仍使用同样的字符串前缀判断。
- Skill 路由包含写接口，SubAgent 路由包含递归列举与读取接口。

影响：构造后的路径可能读写预期 Skill/SubAgent 根目录之外的文件。该问题不依赖业务逻辑是否从前端暴露特殊名称。

正确做法：只接受服务端目录索引中已存在的资产 ID；所有路径使用 `Path.resolve()` 后的 `relative_to()`/`is_relative_to()` 校验，禁止符号链接逃逸，并为编码后的 `..`、同前缀兄弟目录、绝对路径和 symlink 建立回归测试。

#### SEC-03：密钥写入受 Git 跟踪的运行时配置

证据：

- `Platform/backend/config/runtime.yaml` 是受 Git 跟踪文件。
- 配置 API 会把视觉模型 API Key 和 Figma Token 以明文写回该文件。
- 当前工作区中该文件已经处于修改状态。为避免泄密，本评估没有读取工作区版本内容。

影响：真实密钥容易随一次普通 `git add .` 被提交；历史删除也无法撤销已经泄漏的密钥。

正确做法：保留 `runtime.yaml` 中的工具路径、流程默认值以及 Agent provider、model、base URL 和推理参数，只删除其中真实 API Key/Token。根目录增加被忽略的 `.env` 和受跟踪的空值 `.env.example`，秘密值按“进程环境变量 → `.env`”解析。YAML 只保存 `api_key_env`/`token_env` 引用；配置 API 可继续维护非密钥配置，但读取时只返回密钥来源和“是否已配置”。

### 4.2 P1：任务状态与持久化不可靠

#### REL-01：运行时状态是类级全局字典

`PipelineService` 在 `pipeline_service.py:54-59` 将任务、异步任务、进程、stdout、WebSocket、SSE 队列定义为类属性。

后果：

- 多个 `PipelineService` 实例共享状态，测试和未来应用工厂会互相污染。
- 无法安全使用多个 Uvicorn worker；不同进程看不到彼此任务。
- 运行时状态、持久化状态和 HTTP 服务生命周期被绑定在一个对象中。

#### REL-02：任务 JSON 无锁、非原子覆盖

`pipeline_service.py:6176-6184` 把持久化放入线程后，直接以 `"w"` 覆盖目标 JSON：

- 同一任务的多次异步持久化可能交错；
- 进程在截断后退出会留下损坏文件；
- 没有版本号或 compare-and-swap，旧状态可能覆盖新状态；
- 启动加载在 `pipeline_service.py:6307-6308` 静默吞掉所有异常，损坏任务会直接从历史记录消失。

#### REL-03：重启恢复会伪造终态

`pipeline_service.py:6272-6285` 在启动时：

- 把一般运行中任务直接改为失败；
- 仅根据中文场景名“功能清单树生成”把运行中任务直接改为完成，而不验证产物或节点事实。

“服务重启”与“业务失败”不是同一个状态；“进程曾运行”也不能推出“任务完成”。应引入 `interrupted`/`recovery_required` 状态和可验证的恢复策略。

#### REL-04：缺少受控关闭和后台任务监督

`main.py:58-62` 的 lifespan 只有启动加载，没有 shutdown：

- 不统一停止 Agent/测试/设备子进程；
- 不等待或取消后台任务；
- 不刷新最后状态；
- 项目分析等若干 `asyncio.create_task()` 没有统一持有、错误收集和重启策略。

### 4.3 P1：构建与测试不可复现

#### BUILD-01：Python 和安装入口互相冲突

- README 要求 Python 3.11（`README.md:83,92`）。
- 根 `pyproject.toml:6` 要求 Python 3.13+。
- 内嵌 AutoTestAgent 声明 Python 3.10+。
- README 使用不存在的 `requestments.txt`（`README.md:96`）。
- 根、后端和 AutoTestAgent 各有一套依赖描述，版本范围不同。
- 根 `pyproject.toml:41-44` 查找根目录下的 `AutoTest*`，但实际包位于 `SubAgents/AutoTestAgent-master/AutoTest`；当前环境中 `find_spec("AutoTest")` 返回 `None`。

#### TEST-01：没有统一测试命令和 CI

- 根目录没有 CI、Makefile/justfile、pre-commit、pytest 配置或测试依赖组。
- 前端 `package.json:6-10` 没有 `test`、`lint`、`format` 脚本。
- 后端测试混用 `unittest` 风格，但测试依赖没有声明完整。
- 现有前端源码字符串测试已经 3 项失败，且没有被 `npm run build` 触发。

结果是“构建通过”不等于“仓库健康”，新贡献者也无法用一个命令复现维护者环境。

### 4.4 P1：模块边界已经阻碍修改

#### ARCH-01：四个超大热点承载过多变化原因

| 文件 | 行数 | 变化原因示例 |
| --- | ---: | --- |
| `pipeline_service.py` | 6,308 | KMP、D2C、任务状态、进程、产物、WS、持久化 |
| `agent_runner.py` | 3,365 | Agent 协议、提示词、Skill、工作区、输出解析 |
| `routes/tasks.py` | 2,216 | 任务 API、产物 API、测试 API、Vibe Coding |
| `PipelineRunView.vue` | 2,698 | 任务状态、日志、产物、Skill、设备、布局与全部交互 |

问题不只是行数，而是任何场景需求都必须修改共享热点，导致回归范围无法局部化。

#### ARCH-02：依赖方向倒置

多个路由运行时执行 `from main import pipeline_service`，项目路由还直接调用 `_persist_task` 等私有方法。`main.py` 同时创建对象和装配路由，形成隐式循环依赖。

正确方向应是：

```text
HTTP adapter -> application use case -> domain service -> repository/runner port
```

而不是路由、主模块、服务互相获取全局对象。

#### ARCH-03：存在并行且不一致的“空间站”模型

`models.py` 和 `workspace_service.py` 定义 Root/Project/Scenario/Task 四层 Workspace，但主路由和前端实际主要使用 SQLite `projects` 与 `test_pipeline_outputs`；`WorkspaceService` 没有被主运行路径引用。

这会形成双重概念模型。应选择一个权威模型，不应继续同时演进。

### 4.5 P1：异步 API 中包含阻塞和无界操作

- Skill 文件、配置文件、SQLite、部分子进程操作在 `async def` 路由中同步执行。
- 上传接口 `routes/upload.py:25-26` 一次性把文件全部读入内存，再同步写磁盘；没有大小、类型、配额或清理时限。
- 工程分析递归遍历任意本地目录并逐文件计行；GET `/projects` 还可能触发文件生成、复制、数据库更新和后台分析。
- Skill 下载先在内存中完整构建 ZIP。

小工程时不明显，大工程或并发请求会阻塞事件循环并造成内存/磁盘耗尽。

### 4.6 P2：前端测试与性能债务

- `PipelineRunView.vue` 将多个领域状态集中在一个组件，难以单独测试。
- 现有若干测试通过读取 `.vue` 源码并匹配字符串验证行为，重命名或等价重构都会失败，无法证明运行时 UI 正确。
- 全量注册 Element Plus 和全量样式造成较大入口包。
- Vite 已做路由级懒加载，但共享入口仍超过默认 500 kB 警戒线。

应先迁移测试方法，再拆组件；直接拆视图会让当前脆弱测试产生大量噪声。

### 4.7 P2：仓库与供应链治理不足

#### REPO-01：二进制和重复资料直接进入 Git

- 25 个 JAR 共约 100 MiB，其中单个 FFmpeg 平台包约 16～21 MiB。
- 两份 HarmonyOS 资料目录各约 35 MiB，1,408 个文件内容完全相同。
- benchmark 同时包含展开模板、原始 ZIP 和多个版本 ZIP。

这使每次 clone、fetch、历史重写和安全审计都承担长期成本。

#### SUPPLY-01：运行时下载依赖缺少固定版本与校验

代码和文档存在 `@latest`、`npx -y`、全局 `npm install -g`。外部 CLI、JAR、Skill 参考资料缺少统一的版本清单、SHA-256 和来源/许可证记录。

这是独立的仓库/供应链治理问题。本轮流程重构不实现 Skill/工具版本锁、digest 或任务依赖快照，只统一 Skill 加载和公共工具归位。

#### GOV-01：根项目没有许可证

根 README 邀请开源共建并内嵌多个外部来源的 Skill，但仓库根没有 LICENSE/NOTICE；仅 AutoTestAgent 子目录有自己的 LICENSE。发布和二次分发边界不明确。

### 4.8 P2：文档与实现不一致

- README 的 Python 版本和安装命令不可用。
- 根项目版本 `0.1.0`、FastAPI 版本 `1.0.0`、前端版本 `1.0.0`、README 新闻版本 `1.0.1`。
- README 声称账号体系已发布，但没有实现。
- README 的目录说明称 `SubAgents` 有 5+ 子代理，当前实际主要内嵌一个完整 AutoTestAgent 工程。

文档不是装饰；对于能启动本地进程和写工程文件的平台，错误的安全与安装描述会直接制造风险。

## 5. 重构后的目标架构

目标不是为每个业务流程建立一套实现，而是把 Platform 收敛为一个静态流程编排器。除明确下线运行时动态编排接口外，现有 REST/WS/SSE 契约渐进兼容。

```text
FastAPI app factory
  ├── routers（校验、鉴权、DTO、状态码）
  └── ApplicationContainer
        ├── TaskApplicationService
        ├── ScenarioCatalog
        │     └── config/scenarios/**/*.yaml
        ├── WorkflowCompiler
        ├── WorkflowEngine
        │     ├── AgentNode
        │     │     └── AgentExecutor
        │     │           └── AgentAdapterRegistry
        │     └── CommandNode
        │           └── CommandRunner
        ├── FileTaskRepository（每任务一个 task.json）
        ├── TaskDirectoryService
        ├── TaskRuntimeRegistry
        ├── TaskSupervisor
        ├── SkillManager
        ├── Common Tools（HDC/MCP/Git/Figma/DevEco/文件）
        └── SecretResolver（进程环境/.env）
```

这里没有 KMP、D2C、测试等业务 Workflow 类，也没有 ArtifactStore、SQLite 流程库或运行时动态 WorkflowFactory。业务差异只允许落在流程 YAML 和 Skill 中。

### 5.1 核心职责与依赖方向

| 模块 | 只负责 | 明确不负责 |
| --- | --- | --- |
| ScenarioCatalog | 加载、分组、列举静态 YAML | 运行时创建流程、解释业务 |
| WorkflowCompiler | 校验 schema、DAG、选择节点、输入引用和 Adapter 能力 | 执行 Agent 或命令 |
| WorkflowEngine | 调度两类节点、状态转换、门禁和下游启动 | 拼业务 Prompt、识别 KMP/D2C |
| AgentExecutor | 调用选定 AgentAdapter，统一成功/失败/取消/超时 | Skill 注入细节、业务流程 |
| AgentAdapter | Agent 命令、任务权限、Skill/MCP 注入、非密钥模型参数适配、SecretResolver、事件解析、能力声明 | scenario/node 特判、持久化真实密钥 |
| CommandRunner | 执行 YAML 中声明的任意本地命令并收集结果 | 业务命令注册表、命令白名单 |
| SkillManager | 统一发现和加载 Skill | Skill 版本锁定、digest、业务调度 |
| FileTaskRepository | 原子读写 task.json 和 revision | 保存进程句柄、解析节点输出 |
| TaskDirectoryService | 创建任务目录并提供节点路径 | 定义 Artifact/ArtifactRef |
| TaskRuntimeRegistry | 当前进程句柄、缓冲和订阅者 | 持久化任务事实 |
| TaskSupervisor | 创建、取消、等待和优雅关闭 | 远程 Job attach、资源租约 |

依赖方向固定为：

```text
routers
  → TaskApplicationService
    → ScenarioCatalog + WorkflowCompiler + WorkflowEngine
      → AgentExecutor → AgentAdapter → SkillManager/Common Tools
      → CommandRunner

TaskApplicationService + WorkflowEngine
  → FileTaskRepository + TaskDirectoryService

AgentExecutor + CommandRunner
  → TaskSupervisor → TaskRuntimeRegistry
```

任何 YAML、Skill、Adapter、Repository 或公共工具都不能反向 import 路由或 `main`。WorkflowEngine 也不能 import 具体流程名。

#### 配置边界

| 配置内容 | 唯一来源 | 是否受 Git 跟踪 |
| --- | --- | --- |
| 工具路径、流程默认值 | runtime.yaml | 是 |
| Agent provider、model、base URL、推理参数 | runtime.yaml/既有 Agent 配置层 | 是，但不得含真实密钥 |
| API Key、Access Token | 进程环境变量或根 `.env` | `.env` 否 |
| 密钥变量名引用 | runtime.yaml 的 `api_key_env`/`token_env` | 是 |
| 节点输入输出、Prompt、门禁 | 流程 YAML | 是 |
| 任务级权限、Skill/MCP 注入结果 | 任务目录中的临时 Agent 配置 | 否 |

`SecretResolver` 只负责按引用解析秘密值，优先级为“进程环境变量 → `.env` → 未配置”。AgentAdapter 可以继续使用 Platform 保存的非密钥 Agent 配置，但不得把解析出的秘密值写回 runtime.yaml、Prompt、日志、事件或 task.json。配置 API 更新非密钥字段时写 runtime.yaml；更新密钥时只原子写 `.env`，且永不回显。

### 5.2 YAML 流程契约与执行过程

`Platform/backend/config/scenarios.yaml` 应拆为目录；根文件仅作为静态 includes 入口：

```text
Platform/backend/config/
├── scenarios.yaml
└── scenarios/
    ├── migration/
    │   ├── android-to-harmony.yaml
    │   └── react-to-arkui.yaml
    ├── testing/
    │   └── device-regression.yaml
    └── assessment/
        └── engineering-review.yaml
```

流程节点只有 `agent` 和 `command`。节点直接声明依赖、输入、输出、Prompt 和门禁，不增加 Artifact/ArtifactRef：

```yaml
id: android-to-harmony
inputs:
  source_project:
    type: directory
    required: true
nodes:
  - id: migrate
    type: agent
    agent:
      adapter: opencode
      skill: android-to-harmony
      requires: [skill, mcp]
    inputs:
      project:
        path: "${workflow.inputs.source_project}"
        type: directory
    outputs:
      report:
        path: "nodes/migrate/outputs/report.json"
        type: json
        required: true
    prompt: |
      使用已加载 Skill 处理 ${inputs.project}。
      将结构化报告写入 ${outputs.report}。
    gates:
      quick:
        - type: file_exists
          path: "${outputs.report}"
        - type: json_valid
          path: "${outputs.report}"
      model:
        enabled: true
        prompt: "检查报告是否有结论、证据和未解决问题。"
```

执行过程固定为：

1. ScenarioCatalog 加载静态 YAML，WorkflowCompiler 校验 schema、节点 ID、依赖和 DAG。
2. 用户可选择完整流程或部分节点；Compiler 校验选中子图的依赖闭包、输入引用和上下游类型，但不要求尚未执行的上游输出文件已存在。
3. 任务创建前校验流程级输入和 Agent capability；每个节点启动前再校验实际路径、类型和上游门禁结果。条件不满足时不调用该节点的 Agent/Command，其下游跳过，其他独立有效分支可继续。
4. Agent 节点将 YAML 模板、实际输入路径和输出路径渲染为 `prompt.md`，AgentAdapter 完成 Skill/MCP 注入后由 AgentExecutor 调用。
5. Command 节点执行 YAML 中的命令；命令不做白名单限制，但只能来自受信任的本地静态 YAML。
6. Skill 用结构化 JSON 事件输出 phase、message、round、progress 和相关文件，Adapter 追加到节点 `events.jsonl`；普通文本进入 stdout.log。
7. 每个节点先通过内置执行门禁：Agent 结果成功，Command 正常结束；required 输出还会自动产生存在性门禁。
8. 再运行 YAML quick gate 和可选 model gate。任何门禁失败都把节点置为 failed；只有全部输出和门禁通过后，WorkflowEngine 才允许下一个节点启动。

Skill 内部的构建、修复、重试和再次验证属于 Agent 的一次能力执行，不展开成平台节点。这样平台只表达因果关系，不复制业务算法。

节点状态应至少区分 `pending`、`ready`、`running`、`succeeded`、`failed`、`blocked`、`skipped` 和 `cancelled`。输入前置条件失败是 blocked，上游失败导致未运行是 skipped，执行或门禁失败才是 failed；三者不能混为一个“执行失败”。

### 5.3 每任务目录与状态边界

继续采用“一任务一个 JSON”，不迁移 SQLite：

```text
data/tasks/<task-id>/
├── task.json
├── task.log
├── workspace/
├── nodes/<node-id>/
│   ├── prompt.md
│   ├── stdout.log
│   ├── stderr.log
│   ├── events.jsonl
│   ├── result.json
│   ├── outputs/
│   └── gates/
│       ├── quick-check.json
│       └── model-check.json
├── reports/
└── tmp/
```

| 数据 | 唯一 owner | 生命周期 |
| --- | --- | --- |
| 任务/节点状态、revision、输入输出路径 | FileTaskRepository/task.json | 跨进程重启 |
| Prompt、日志、结构化事件、节点输出和门禁 | TaskDirectory | 随任务保留 |
| asyncio Task、Popen、订阅者和 ring buffer | TaskRuntimeRegistry | 当前进程 |
| 创建、取消、等待和关闭 | TaskSupervisor | 当前执行周期 |

task.json 使用同目录临时文件、fsync 和原子替换；损坏文件进入 quarantine。服务重启时，缺少完成证据的运行中任务标记为 `interrupted`，不根据流程名猜测成功。当前不保存 Workflow/Skill/工具版本、digest 或依赖快照。

### 5.4 接入新流程是否复杂

需要区分“新增流程”和“新增能力”：

#### 情况 A：复用已有 Agent、Skill、公共工具和通用表单

只需：

1. 新增一个流程 YAML；
2. 声明输入、两类节点、输出、Prompt 和门禁；
3. 运行 YAML schema/编译测试；
4. 做一次流程契约测试。

此时 Router、WorkflowEngine、AgentExecutor、CommandRunner、FileTaskRepository 和前端生产代码的净变化目标均为 0。这是“新增流程只写 YAML”的适用范围。

#### 情况 B：需要新的业务知识或操作方法

新增或修改一个 Skill，再在流程 YAML 中引用。Skill 可以调用既有公共工具，并由 SkillManager 统一加载；不需要增加业务 Executor 或 Workflow 类。

#### 情况 C：需要新的 Agent

新增一个 AgentAdapter，声明其 Skill、MCP、结构化事件等 capability，并通过统一 Adapter 契约测试。已有流程 YAML 只需改 adapter 配置，不修改 Engine。

#### 情况 D：需要新的独立工具或特殊界面

- 无场景依赖的 HDC、MCP、Git、Figma、DevEco 能力进入公共工具库，供 Skill 或 Command 节点调用。
- 普通输入由通用表单直接生成；设备选择、Figma 节点选择等无法通用表达时，增加一个显式注册的特殊组件。

因此，不能承诺所有需求都只改 YAML。准确承诺是：**新增一个复用既有能力、既有输入组件的流程只改 YAML；新增平台能力时修改对应的唯一扩展点。**

### 5.5 流程管理是否快捷

ScenarioCatalog 以静态 YAML 为唯一流程目录。管理面可以一次获得：

- 稳定流程 ID、名称、分组和说明；
- 是否启用以及校验失败原因；
- 输入定义和 `ui` 提示；
- 节点 DAG、Agent capability 和 Skill 要求；
- 声明输出、quick/model gate 和默认超时；
- 当前 Agent、Skill 和公共依赖是否可用。

因此可以自然提供：

- `GET /api/scenarios` 或现有等价接口列举可用流程及不可用原因；
- 启动时检测重复 ID、非法依赖、输入引用错误、缺失 Skill/Adapter capability；
- 通过 YAML 字段启停流程；
- 从 Catalog 生成或校验 README 能力矩阵和前端通用表单；
- 按目录、分组、流程 ID 快速定位配置，不再搜索 6,000 行 Service 分支。

不保留运行时动态流程：新增或修改流程需要提交 YAML，并通过应用重启或明确的静态配置 reload 生效。这个限制是有意的，它用较低的灵活性换取可评审、可测试和可追踪。

### 5.6 预计收益与维护成本

下列数字是重构验收目标，不是未经测量的承诺；应在迁移 3 类代表流程后用真实数据校准。

| 指标 | 当前基线 | 重构目标 | 预计收益 |
| --- | --- | --- | --- |
| 新增复用现有能力的流程 | 通常修改 3～5 个共享热点 | 1 个 YAML + 测试 | 生产代码改动点减少 70%～90% |
| 新流程接入时间 | 约 1～3 人日，依赖熟悉超大 Service | 约 0.5～1 人日 | 缩短 50%～75% |
| 单流程回归范围 | PipelineService、AgentRunner、Router、共享视图 | YAML 编译、Skill、Adapter 契约和通用引擎 | 相关测试范围减少 50%～70% |
| 执行问题定位 | 日志和输出分散，需按节点名猜路径 | 每节点 prompt/log/events/result/outputs/gates | 定位时间预计减少 30%～60% |
| 输入错误成本 | Agent 启动后才暴露 | 节点启动前校验 | 无效模型/命令调用减少 60%～90% |
| 通用流程前端接入 | 手工修改共享视图 | YAML 通用表单 | 普通流程前端改动减少约 80% |

运行时增加的 YAML 编译、路径检查和 quick gate 通常是毫秒级，相对模型、构建和设备调用可忽略。启用 model gate 会额外增加一次模型调用的延迟和费用，因此只能由 YAML 按节点选择，不能默认全开。

一次性成本主要是 ScenarioCatalog/Compiler、两类节点执行器、任务目录迁移、Adapter 契约、前端通用表单和现有流程迁移。若 3 个代表流程迁移后仍需在 Engine 中加入 scenario ID 分支，说明抽象失败，应停止扩大迁移范围。

### 5.7 四条长期不变量

1. **YAML 只负责流程编排**：描述节点、依赖、输入输出、Prompt 和门禁，不负责进程管理、Agent 协议或场景实现代码。
2. **Skill 负责业务能力**：特殊知识、操作方法以及 Agent 内部 build/fix/retry 循环进入 Skill，不进入 WorkflowEngine。
3. **Adapter 只适配 Agent**：处理 Agent 命令、任务权限、Skill/MCP 注入、非密钥模型参数映射、密钥引用解析、事件解析和 capability，不出现 scenario/node 业务分支。
4. **平台公共层不认识具体流程**：FileTaskRepository、TaskDirectory、TaskSupervisor、WorkflowEngine、SkillManager 和公共工具均不得依赖 KMP、D2C、测试等具体场景。

需要同时禁止：

- 创建新的万能 Orchestrator，把原 PipelineService 逻辑原样搬过去；
- 为 benchmark、Figma、构建或设备增加业务节点类型和专用 Executor；
- 让 CommandRunner 维护业务命令注册表；
- 用全局 Service Locator 替代 `from main import ...`；
- 让 task.json、RuntimeRegistry 和节点 result.json 重复保存相互冲突的状态；
- 为了“插件化”引入运行时 Python 模块发现、热加载或第三方插件协议；
- 把“未来可能需要”的能力提前做成万能接口。

### 5.8 明确边界、暂缓事项与已接受代价

**本轮明确不做**：

- 运行时动态流程；新增流程必须新增并提交 YAML。
- Artifact/ArtifactRef/ArtifactStore。
- JSON 到 SQLite 的迁移；保持每任务一个 task.json。
- Workflow、Skill、工具版本锁、digest 和任务依赖快照。
- Command 白名单或业务命令注册表。
- 将 Agent 内部循环拆成更多流程节点。
- 在 runtime.yaml、流程 YAML、Prompt、日志或任务 JSON 中保存 Agent API Key/Token 等真实秘密值。

**暂缓并记录为待规划事项**：

- 设备、端口和独占资源 ResourceManager/lease；
- 节点中途人工输入、审批、暂停和 `WAITING_INPUT`；
- 统一 EventBus/EventStore；
- 远程异步 Agent Job attach 和跨重启恢复；
- 可复用预定义节点引用。

**80% 通用表单 + 20% 特殊组件**：

- YAML 的输入 schema 和 `ui` 提示覆盖路径、文本、布尔、枚举、数字等通用交互。
- 设备选择、Figma 节点树、功能清单树等保留显式特殊组件注册。
- 不追求 100% 表单 DSL；复杂业务交互继续用普通 Vue 组件实现。

**已接受但必须可见的代价**：

- 不保存 Skill/YAML 版本快照意味着历史任务可以回放当时的 Prompt、日志、事件和输出，但不能保证用当前 Skill 精确复现当时行为。
- 每任务 JSON 简单直观，但全量跨任务查询需要扫描目录；若任务规模达到万级或出现多用户查询，再重新评估索引/SQLite，而不是现在预埋双持久化。
- Command 不限制意味着安全边界是“可信本地 YAML + 仓库评审 + 本机用户权限”；不得重新开放由外部请求直接提交任意流程 YAML。
- 未实现资源租约时，并发设备/端口流程仍可能冲突；在真实冲突出现前通过流程说明和现有串行策略规避。

### 5.9 从 skill-up 借鉴什么，不照搬什么

skill-up 最值得借鉴的是结构边界，不是它的评测领域模型：

| skill-up 的做法 | 本工程的借鉴方式 |
| --- | --- |
| `eval.yaml` 有明确 schema version、Loader、Validator 和 preflight | 为 workflow YAML 建立 Schema、ScenarioCatalog 和 WorkflowCompiler，错误在执行前暴露 |
| Agent 通过统一接口和 factory 隔离 Codex、Claude Code、Qwen 等差异 | AgentExecutor 只调用 AgentAdapter；Adapter 处理任务权限、Skill/MCP 注入、非密钥模型参数映射、SecretResolver 和输出解析 |
| Skill 引用、MCP 和 Agent 非密钥配置是声明式输入 | YAML 声明节点需要的 Skill/MCP capability，runtime.yaml 保留可评审的非密钥 Agent 配置，密钥只来自环境 |
| 每次 iteration/case 有稳定 workspace 和 result/log/output 目录 | 每任务一个目录、每节点固定 prompt/log/events/result/outputs/gates 子目录 |
| 路径校验、配置校验和 E2E contract test 比较完整 | 把 YAML 编译、路径边界、Adapter、门禁和目录布局作为契约测试 |
| Runner 只按稳定阶段推进，报告从结构化结果生成 | WorkflowEngine 只做节点状态推进，前端和报告读取结构化 task/node 记录 |

明确不照搬：

- 不照搬 skill-up 的 Environment、Case、Judge、Benchmark 等评测专用 schema；HarmonyAINativeSUITE 的 YAML 只保留通用节点编排。
- 不照搬其 Artifact 收集模型；本工程直接使用 YAML 输入输出路径和固定任务目录。
- 不把 custom engine、script judge、retry/parallelism 等概念扩展成新的平台节点类型。
- 不因 skill-up 的 engine version 字段引入 Skill/工具版本锁、digest 或任务依赖快照。
- 不把 skill-up 的单一评测 Runner 演化为新的万能 PipelineService；执行仍严格分为 Agent 和 Command 两类。

因此可以借到“写 YAML 即运行”的低接入成本，同时避免把另一个工程的评测业务模型带进当前平台。

## 6. 优先级与收益

| 顺序 | 工作主题 | 主要收益 |
| ---: | --- | --- |
| 1 | 路径安全、本地访问边界、上传限制 | 关闭文件读写与本地高权限 API 风险 |
| 2 | 密钥、依赖、测试入口 | 让安装、验证和提交可复现 |
| 3 | 每任务目录、原子 JSON、实例状态、重启语义 | 防止任务丢失、串扰、产出散落和伪造完成 |
| 4 | Supervisor 与优雅关闭 | 让进程和异步任务生命周期可控 |
| 5 | 应用工厂与依赖注入 | 切断 `main` 全局单例和循环依赖 |
| 6 | FileTaskRepository/RuntimeRegistry 分离 | 明确持久化事实与当前进程句柄 |
| 7 | 静态 YAML、两类节点、输入输出和门禁 | 新增复用型流程只提交 YAML |
| 8 | AgentAdapter、SkillManager、公共工具归位 | 隔离 Agent 差异并移除场景专用执行器 |
| 9 | Skill 结构化事件和节点过程存档 | 让执行过程可回放、问题可定位 |
| 10 | 80% 通用表单 + 20% 特殊组件 | 降低普通流程前端接入成本 |
| 11 | 许可证和发布文档 | 闭合分发与能力声明 |

每一步的精确范围、验证命令、回滚条件见《渐进式修复与重构方案》。

## 7. 验收定义

当以下条件同时成立，才可认为工程化基线闭合：

- 默认只能从本机可信入口访问；所有写操作、进程操作和设备操作有统一保护。
- 所有资产路径无法通过 `..`、编码、同前缀目录或 symlink 逃逸。
- 密钥不进入任何受 Git 跟踪文件。
- runtime.yaml 继续保存非密钥 Agent/Platform 配置，但真实 API Key/Token 只存在于进程环境或被忽略的根 `.env`。
- 配置 API 可分别更新非密钥配置和 `.env` 密钥，读取时只返回 configured/source，不回显秘密值。
- 一个全新环境能按单一文档完成安装，并以单一命令运行后端测试、前端测试、类型检查和构建。
- 主分支所有离线测试为绿色，外部依赖测试被明确标记和隔离。
- 任务持久化是原子、可恢复、可诊断的；服务重启不会把未验证任务标为完成。
- 每个新任务拥有独立目录；Prompt、日志、Skill 事件、节点输出、门禁和报告都有稳定位置。
- 持久化仍为一任务一个 task.json，不存在 JSON/SQLite 双写或双事实源。
- 后端可以通过 app factory 创建两个互不污染的测试实例。
- 流程只有 Agent 和 Command 两类节点，WorkflowEngine 中不存在场景 ID 或节点 ID 业务分支。
- 任一选中节点输入或 Agent capability 不满足时，该节点不会启动。
- 节点输出只有在 quick gate 和可选 model gate 通过后，才能触发下游节点。
- 使用已有 Skill、Adapter、公共工具和通用表单新增流程时，只增加一个 YAML 和对应测试。
- AgentAdapter 只做 Agent 适配；业务逻辑进入 Skill；公共工具不依赖具体流程。
- 运行时动态流程接口已明确下线，流程清单只来自受评审的静态 YAML。
- 80% 通用表单和 20% 特殊组件都有行为测试，未知 Skill 事件也能原样查看。
- `PipelineService` 不再同时拥有持久化、运行时进程、WebSocket 和全部场景实现。
- 根仓库具有明确许可证和第三方 NOTICE。
