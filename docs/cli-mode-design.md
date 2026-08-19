# CLI 模式改造设计文档

> 版本: 1.0 | 日期: 2026-08-19

## 1. 背景与目标

### 1.1 背景

HarmonyAINativeSUITE 当前仅支持 Web 模式（FastAPI 后端 + Vue 3 前端），通过 `dev.sh` 一键启动。用户必须打开浏览器才能使用 Suite 的迁移、评测、测试等能力。

### 1.2 目标

1. **新增 CLI 模式，与 Web 模式共存** — 用户可通过命令行直接调用 Suite 全部能力，无需启动 Web 服务
2. **让用户能在自己的 Agent 上接入 Suite 能力** — CLI 输出结构化 JSON（`--json`），供外部 Agent（Claude、Cursor、Copilot 等）程序化调用
3. **改动最小化** — 复用现有 `ApplicationContainer`，不新增架构层、不修改服务层核心逻辑
4. **安装便捷、跨平台** — Mac/Windows 统一安装流程，提供详细 README

### 1.3 非目标

- 不替换或废弃 Web 模式
- 不新增 Agent 协议或万能插件系统
- 不在 CLI 中实现 Web 专属能力（Vibe Coding 嵌入、设备投屏等实时交互）
- 不修改 `WorkflowEngine`、`AgentExecutor`、`CommandRunner` 等核心服务

## 2. 现状分析

### 2.1 架构关键点

| 要点 | 说明 |
| --- | --- |
| `ApplicationContainer` 与 FastAPI 解耦 | 容器可独立构造（测试已证明），不依赖 `create_app()` |
| 初始化序列固定 | `skill_manager.load()` → `scenario_service.load()` → `pipeline_service.load_all_tasks()` |
| 任务 API 完整 | `PipelineService` 提供 `create_task`/`start_task`/`get_task`/`list_tasks`/`cancel_task`/`resume_from_failed`/`get_stdout` |
| 进程等待 | `TaskSupervisor.wait(task_id, timeout)` 可阻塞等待任务完成 |
| 优雅关闭 | `graceful_shutdown(container, timeout)` 保证 RUNNING→INTERRUPTED 持久化 + 进程树回收 |
| stdout 读取 | `PipelineService.get_stdout(task_id, node_id)` 返回内存缓冲行列表 |
| 任务目录结构 | `data/tasks/<id>/nodes/<node>/{stdout.log, events.jsonl, outputs/, gates/}` |

### 2.2 现有 CLI 脚手架

`Platform/backend/cli/__main__.py` 已定义：
- 全局参数：`--json`、`--data-dir`、`--skills-dir`、`--env-file`、`--quiet`、`--verbose`
- 规划命令组：skill、device、deveco、file、resource、session、workflow、scenario、git、mcp、agent、task、instructions
- 容器懒加载机制：`_needs_container` / `_needs_init` 标记

**缺失文件**（导入即失败）：
- `cli/container.py` — `build_container()` / `init_container()` / `PROJECT_ROOT`
- `cli/output.py` — `print_json_error()` / `log()`
- `cli/commands/` — 全部命令模块

### 2.3 跨平台现状

- `dev.sh` 是 bash 脚本，Mac/Linux 可用，Windows 需 Git Bash/WSL
- 脚本内已有 `OSTYPE` 检测和 Windows venv 路径处理，但未提供 `.bat` 等价物
- `pyproject.toml` 无 `[project.scripts]` 入口

## 3. 设计方案

### 3.1 整体架构

#### 3.1.1 改造前：仅 Web 模式

```
┌──────────────────────────────────────────────────────────────┐
│                        用户（浏览器）                         │
└──────────────────────────┬───────────────────────────────────┘
                           │ HTTP / WebSocket / SSE
                           ▼
┌──────────────────────────────────────────────────────────────┐
│  Vue 3 前端 (Vite dev server :21001)                         │
│  Element Plus + Tailwind + Vue Router                        │
│  composables: usePipelineStream / useTaskLifecycle / ...     │
└──────────────────────────┬───────────────────────────────────┘
                           │ 代理 /api /ws → :21002
                           ▼
┌──────────────────────────────────────────────────────────────┐
│  FastAPI 后端 (uvicorn :21002)                               │
│  ┌──────────────────────────────────────────────────────┐    │
│  │  Middleware: CORS + LocalSecurityMiddleware          │    │
│  │  SessionTokenStore (会话令牌校验)                      │    │
│  └────────────────────────┬─────────────────────────────┘    │
│  ┌────────────────────────▼─────────────────────────────┐    │
│  │  Routes (13 个 Router)                                │    │
│  │  scenarios / tasks / stdout / websocket / agents /   │    │
│  │  skills / subagents / devices / config / projects /  │    │
│  │  upload / mcp_library / vibe_coding                   │    │
│  └────────────────────────┬─────────────────────────────┘    │
│  ┌────────────────────────▼─────────────────────────────┐    │
│  │  ApplicationContainer                                 │    │
│  │  ├── ScenarioCatalog + ScenarioService               │    │
│  │  ├── WorkflowCompiler + WorkflowEngine                │    │
│  │  ├── AgentExecutor → AgentAdapterRegistry             │    │
│  │  ├── CommandRunner                                     │    │
│  │  ├── SkillManager                                      │    │
│  │  ├── SecretResolver                                    │    │
│  │  ├── PipelineService (任务生命周期 Facade)              │    │
│  │  ├── FileTaskRepository + TaskDirectoryService         │    │
│  │  ├── TaskRuntimeRegistry + TaskSupervisor              │    │
│  │  └── SessionTokenStore                                 │    │
│  └──────────────────────────────────────────────────────┘    │
│  ┌──────────────────────────────────────────────────────┐    │
│  │  SPAStaticFiles (前端 dist 挂载在 "/")                 │    │
│  └──────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────────────┐
│  静态资源 & 配置                                              │
│  config/scenarios/**/*.yaml | .skills/*/SKILL.md             │
│  data/tasks/<id>/ | .env | runtime.yaml | config/ports.yaml  │
└──────────────────────────────────────────────────────────────┘
```

**启动入口**：`dev.sh` → `uvicorn main:app` → `main.py` 构造 `ApplicationContainer` → `create_app()` 装配 FastAPI。

**初始化序列**（FastAPI lifespan）：
`session_token_store.load_or_create()` → `skill_manager.load()` → `scenario_service.load()` → `pipeline_service.load_all_tasks()`

#### 3.1.2 改造后：CLI 模式 + Web 模式共存

```
┌──────────────────────────────────────────────────────────────┐
│                     用户 / 外部 Agent                         │
│              (浏览器 | Claude | Cursor | 脚本)                │
└──────────────┬───────────────────────────┬───────────────────┘
               │                           │
    ┌──────────▼──────────┐    ┌───────────▼───────────┐
    │   CLI 模式 (新增)    │    │  Web 模式 (不变)       │
    │                      │    │                        │
    │ suite / suite.bat    │    │ dev.sh / dev.bat       │
    │ python -m cli        │    │ uvicorn main:app       │
    │                      │    │                        │
    │ ┌──────────────────┐│    │ ┌────────────────────┐ │
    │ │ cli/__main__.py  ││    │ │ Vue 3 前端 (:21001)│ │
    │ │ argparse + --json││    │ │ Element Plus + WS  │ │
    │ └───────┬──────────┘│    │ └─────────┬──────────┘ │
    │         │           │    │           │ 代理 /api   │
    │ ┌───────▼──────────┐│    │ ┌─────────▼──────────┐ │
    │ │ cli/container.py ││    │ │ FastAPI (:21002)    │ │
    │ │ build_container()││    │ │ CORS + Security MW  │ │
    │ │ init_container() ││    │ │ 13 个 Router        │ │
    │ └───────┬──────────┘│    │ │ SPAStaticFiles      │ │
    │         │           │    │ └─────────┬──────────┘ │
    │ ┌───────▼──────────┐│    │           │            │
    │ │ cli/runner.py    ││    │           │            │
    │ │ 轮询 stdout 缓冲  ││    │           │            │
    │ │ 信号处理 + 清理   ││    │           │            │
    │ └───────┬──────────┘│    │           │            │
    └─────────┼───────────┘    └───────────┼────────────┘
              │                            │
              │  ┌─────────────────────────┘
              │  │  两条路径汇聚到同一个容器
              ▼  ▼
    ┌──────────────────────────────────────────────────┐
    │         ApplicationContainer (共享，不改代码)      │
    │                                                  │
    │  ┌───────────────────────────────────────────┐    │
    │  │  场景 & 编译 (只读)                        │    │
    │  │  ScenarioCatalog ← config/scenarios/      │    │
    │  │  ScenarioService → list/get_scenario()    │    │
    │  │  WorkflowCompiler → compile_or_raise()    │    │
    │  └───────────────────────────────────────────┘    │
    │  ┌───────────────────────────────────────────┐    │
    │  │  任务生命周期 (Facade)                     │    │
    │  │  PipelineService                           │    │
    │  │    create_task() ← TaskRequest             │    │
    │  │    start_task() → TaskSupervisor.submit()  │    │
    │  │    get_task() / list_tasks()              │    │
    │  │    cancel_task() / resume_from_failed()    │    │
    │  │    get_stdout() ← runtime_registry 缓冲    │    │
    │  └─────────────┬─────────────────────────────┘    │
    │                │                                  │
    │  ┌─────────────▼─────────────────────────────┐    │
    │  │  执行引擎 (业务无关)                       │    │
    │  │  WorkflowEngine.execute()                 │    │
    │  │    DAG 波次并行调度 + 门禁 + remediation    │    │
    │  │  AgentExecutor → AgentAdapterRegistry     │    │
    │  │    (opencode / jiuwenswarm / deveco-coder) │    │
    │  │  CommandRunner → 受信任 YAML 命令           │    │
    │  └─────────────┬─────────────────────────────┘    │
    │                │                                  │
    │  ┌─────────────▼─────────────────────────────┐    │
    │  │  运行时 & 持久化                            │    │
    │  │  TaskSupervisor → 进程组创建/取消/回收       │    │
    │  │  TaskRuntimeRegistry → asyncio Task/Popen  │    │
    │  │  FileTaskRepository → task.json 原子读写    │    │
    │  │  TaskDirectoryService → 安全路径校验        │    │
    │  └───────────────────────────────────────────┘    │
    │  ┌───────────────────────────────────────────┐    │
    │  │  Skill & Secret (共享配置)                  │    │
    │  │  SkillManager ← .skills/*/SKILL.md       │    │
    │  │  SecretResolver ← .env                    │    │
    │  └───────────────────────────────────────────┘    │
    └──────────────────────────────────────────────────┘
              │
              ▼
    ┌──────────────────────────────────────────────────┐
    │  静态资源 & 配置 (共享，不改代码)                   │
    │  config/scenarios/**/*.yaml | .skills/*/SKILL.md│
    │  data/tasks/<id>/ | .env | runtime.yaml         │
    └──────────────────────────────────────────────────┘

    ┌──────────────────────────────────────────────────┐
    │  CLI 专属（新增，不进入容器）                       │
    │  cli/output.py     → JSON/文本输出               │
    │  cli/runner.py     → 轮询 + 信号处理              │
    │  cli/commands/*    → argparse 子命令              │
    └──────────────────────────────────────────────────┘
```

#### 3.1.3 与原有架构的关系

| 层次 | Web 模式 | CLI 模式 | 关系说明 |
| --- | --- | --- | --- |
| **入口** | `dev.sh` → `uvicorn main:app` | `suite` → `python -m cli` | 两条独立入口，互不依赖 |
| **HTTP 边界** | FastAPI + 13 个 Router + 中间件 | **无** — 跳过全部 HTTP 层 | CLI 不创建 FastAPI app，不注册路由，不走 CORS/会话令牌 |
| **前端** | Vue 3 SPA + WebSocket/SSE | **无** — 直接输出到终端 | CLI 用 `cli/runner.py` 轮询 stdout 缓冲代替 WS/SSE |
| **容器装配** | `main.py` → `ApplicationContainer(settings)` | `cli/container.py` → `build_container()` | **同一类**，同一构造方式，同一初始化序列（CLI 跳过 `session_token_store`） |
| **初始化** | FastAPI lifespan: skill→scenario→tasks | `init_container()`: skill→scenario→tasks | 序列一致，CLI 不需要会话令牌 |
| **任务创建** | `POST /api/tasks` → `ps.create_task()` | `cli/commands/task.py` → `ps.create_task()` | **调用同一方法**，CLI 构造 `TaskRequest` 后直接传给 `PipelineService` |
| **任务启动** | `POST /api/tasks/:id/start` → `ps.start_task()` | `cli/runner.py` → `ps.start_task()` → `ps.get_stdout()` 轮询 | **调用同一方法**；Web 用 WS 回调广播，CLI 用轮询读取内存缓冲 |
| **stdout 实时输出** | WS `stdout_line` 事件 / SSE 流 | 轮询 `ps.get_stdout()` 增量输出 | PipelineService 的 `on_stdout` 回调写入 `runtime_registry.stdout_buffers`，两种模式读同一数据源 |
| **优雅关闭** | FastAPI lifespan → `graceful_shutdown()` | `cli/runner.py` → `graceful_shutdown()` | **调用同一函数**，保证 RUNNING→INTERRUPTED 持久化 + 进程树回收 |
| **服务层** | `PipelineService` / `WorkflowEngine` / `AgentExecutor` / `CommandRunner` / `TaskSupervisor` / `FileTaskRepository` | 完全相同 | **零改动**，CLI 和 Web 共享全部服务实现 |
| **配置** | `runtime.yaml` / `.env` / `config/scenarios/` / `.skills/` | 完全相同 | **零改动**，共享同一套配置文件和数据目录 |
| **数据目录** | `data/tasks/<id>/` | 完全相同 | **零改动**，CLI 创建的任务与 Web 创建的任务在同一目录，结构一致 |

**核心结论**：CLI 模式是 Web 模式的"无 HTTP 边界"等价物。两者共享 `ApplicationContainer` 和全部服务层代码，差异仅在入口层和输出层。CLI 不新增任何服务类、不修改任何服务方法签名、不引入新的数据路径。

#### 3.1.4 CLI 调用链路（与 Web 调用链路对照）

```
Web 模式调用链:
  浏览器 → axios → POST /api/tasks
    → routes/tasks.py → Depends(get_pipeline_service)
      → PipelineService.create_task(request, scenario_service)
      → PipelineService.start_task(task_id)
        → TaskSupervisor.submit(_run_declarative_workflow)
          → WorkflowEngine.execute(...)
            → AgentExecutor.execute / CommandRunner.execute
    → WebSocket broadcast: node_status_changed / stdout_line

CLI 模式调用链:
  终端 / 外部 Agent → python -m cli task create --scenario ... --agent ...
    → cli/commands/task.py → 构造 TaskRequest
      → PipelineService.create_task(request, scenario_service)    ← 同一方法
      → cli/runner.py: PipelineService.start_task(task_id)       ← 同一方法
        → TaskSupervisor.submit(_run_declarative_workflow)       ← 同一路径
          → WorkflowEngine.execute(...)                          ← 同一引擎
            → AgentExecutor.execute / CommandRunner.execute      ← 同一执行器
      → cli/runner.py: 轮询 PipelineService.get_stdout()        ← 读同一缓冲
    → 终端 stdout / JSON 输出
```

两条链路从 `PipelineService` 开始完全重合，CLI 仅在入口和输出两端有独立逻辑。

### 3.2 CLI 模块结构

完成现有脚手架，新增以下文件：

```
Platform/backend/cli/
├── __init__.py              # 已存在（空）
├── __main__.py              # 已存在（微调）
├── container.py             # 新增 — 容器构建与初始化
├── output.py                # 新增 — 统一输出（JSON/文本）
├── runner.py                # 新增 — 异步任务运行器（实时 stdout）
└── commands/                # 新增 — 命令子包
    ├── __init__.py
    ├── scenario.py          # 场景列表/详情
    ├── task.py              # 任务创建/启动/状态/取消/恢复/产物
    ├── skill.py             # Skill 列表/详情
    ├── agent.py             # 可用 Agent 列表
    └── instructions.py      # 生成 Agent 集成指南
```

**不实现的命令组**（从 `__main__.py` 移除导入）：device、deveco、file、resource、session、workflow、git、mcp。这些是底层工具命令，CLI 首版聚焦核心流程编排能力，后续按需补充。

### 3.3 各模块设计

#### 3.3.1 `cli/container.py`

```python
"""Container builder for CLI mode — reuses ApplicationContainer without FastAPI."""
```

核心函数：

| 函数 | 职责 |
| --- | --- |
| `build_container(data_dir, skills_dir, env_path)` | 构造 `ApplicationSettings` + `ApplicationContainer`，返回容器实例 |
| `init_container(container)` | 执行初始化序列：`skill_manager.load()` → `scenario_service.load()` → `pipeline_service.load_all_tasks()` |
| `shutdown_container(container)` | 调用 `graceful_shutdown(container, timeout=10.0)`，保证进程树回收 |

关键设计：
- `build_container` 构造 `ApplicationSettings` 时，默认值与 `ApplicationSettings.defaults()` 一致，但允许通过 CLI 参数覆盖 `data_dir`/`skills_dir`/`env_path`
- `init_container` 跳过 `session_token_store.load_or_create()`（Web 专属，CLI 不需要会话令牌）
- 返回的容器与 `ApplicationContainer` 完全相同，不包装、不代理

#### 3.3.2 `cli/output.py`

```python
"""Unified output helpers for JSON and text modes."""
```

核心函数：

| 函数 | 职责 |
| --- | --- |
| `log(msg)` | 输出到 stderr（不干扰 JSON stdout 解析） |
| `print_json(data)` | 格式化输出 JSON 到 stdout |
| `print_json_error(code, message)` | 输出错误 JSON `{"error": {"code": ..., "message": ...}}` |
| `print_table(rows, columns)` | 文本模式表格输出 |
| `print_kv(key, value)` | 文本模式键值输出 |

设计原则：
- `--json` 模式：所有正常输出走 stdout，结构为 `{"status": "ok", "data": ...}`；错误走 stderr 或 `{"error": {...}}`
- 默认文本模式：人类可读的表格/列表
- `--quiet`：只输出错误
- `--verbose`：输出调试信息

#### 3.3.3 `cli/runner.py`

```python
"""Async task runner — bridges PipelineService lifecycle to terminal output."""
```

这是 CLI 模式的核心连接层。`PipelineService._run_declarative_workflow` 内部定义的回调（`on_stdout`、`on_status` 等）不可注入，但 CLI 可以：

**方案：轮询 + 文件读取（最小改动）**

```python
async def run_task_to_completion(
    container: ApplicationContainer,
    task_id: str,
    *,
    follow: bool = True,       # 实时输出 stdout
    poll_interval: float = 0.5,
) -> TaskExecution:
    """Start task, stream stdout to terminal, wait for completion."""
    ps = container.pipeline_service
    
    # 记录已输出的行数，避免重复
    node_offsets: dict[str, int] = {}
    
    await ps.start_task(task_id)
    
    while True:
        task = ps.get_task(task_id)
        if task is None:
            raise RuntimeError(f"Task {task_id} disappeared")
        
        if follow:
            # 读取每个节点的 stdout 缓冲增量
            for node in task.pipeline.nodes:
                lines = ps.get_stdout(task_id, node.id)
                offset = node_offsets.get(node.id, 0)
                for line in lines[offset:]:
                    print(line, flush=True)
                node_offsets[node.id] = len(lines)
        
        if task.status in {TaskStatus.COMPLETED, TaskStatus.FAILED, 
                           TaskStatus.CANCELLED, TaskStatus.INTERRUPTED}:
            break
        
        await asyncio.sleep(poll_interval)
    
    return task
```

**优点**：
- 零改动 `PipelineService`，完全复用现有 API
- stdout 来自内存缓冲（`runtime_registry.stdout_buffers`），实时性取决于轮询间隔
- 任务结束后可直接读取 `nodes/<id>/stdout.log` 获取完整日志

**替代方案（不采用）**：在 `PipelineService` 上增加可选回调参数。虽然更优雅，但违反"最小改动"原则，且 `_run_declarative_workflow` 的回调闭包结构改动影响面较大。

#### 3.3.4 命令清单

##### `scenario` — 场景管理

```bash
# 列出所有可用场景
harmony-suite scenario list [--group <group>] [--json]

# 查看场景详情（含节点、输入、输出定义）
harmony-suite scenario show <scenario_id> [--json]
```

实现：
- `list` → `container.scenario_service.list_scenarios()`，按 group 分组展示
- `show` → `container.scenario_service.get_scenario(id)`，展示节点 DAG、输入定义、输出定义

##### `task` — 任务生命周期

```bash
# 创建任务
harmony-suite task create \
  --scenario <scenario_id> \
  --agent <opencode|jiuwenswarm|deveco-coder|claude> \
  --source <android_project_path> \
  --target <target_project_path> \
  [--device <device_sn>] \
  [--nodes <node_id,node_id,...>] \
  [--input key=value ...] \
  [--json]

# 启动任务并等待完成（实时输出 stdout）
harmony-suite task start <task_id> [--no-follow] [--timeout <seconds>] [--json]

# 查看任务状态
harmony-suite task status <task_id> [--json]

# 列出所有任务
harmony-suite task list [--status <status>] [--json]

# 取消任务
harmony-suite task cancel <task_id> [--json]

# 从失败恢复
harmony-suite task resume <task_id> [--json]

# 查看任务产物
harmony-suite task artifacts <task_id> [--node <node_id>] [--json]

# 查看节点 stdout
harmony-suite task stdout <task_id> <node_id> [--lines <n>] [--json]
```

实现：
- `create` → 构造 `TaskRequest`，调用 `ps.create_task(request, scenario_service)`，输出 task_id
- `start` → 调用 `runner.run_task_to_completion()`，实时输出 stdout，结束时打印状态和产物路径
- `status` → `ps.get_task(task_id)`，输出任务状态、各节点状态、产物路径
- `list` → `ps.list_tasks()`，表格展示
- `cancel` → `ps.cancel_task(task_id)`
- `resume` → `ps.resume_from_failed(task_id)` + `runner.run_task_to_completion()`
- `artifacts` → 遍历 `data/tasks/<id>/nodes/*/outputs/` 和 `workspace/`，输出文件列表
- `stdout` → `ps.get_stdout(task_id, node_id)`，输出指定行数

`--input` 参数解析：`key=value` 形式，支持多次指定，合并到 `workflow_inputs` dict。

##### `skill` — Skill 管理

```bash
# 列出已安装 Skill
harmony-suite skill list [--json]

# 查看 Skill 内容
harmony-suite skill show <skill_name> [--json]
```

实现：
- `list` → `container.skill_manager.skills`（`dict[str, LoadedSkill]`），输出名称和路径
- `show` → `container.skill_manager.resolve(name)`，输出 `SKILL.md` 内容

##### `agent` — 可用 Agent

```bash
# 列出可用编码 Agent
harmony-suite agent list [--json]
```

实现：
- 遍历 `CodingAgentType` 枚举，检查 `AgentAdapterRegistry` 中已注册的 adapter
- 输出 adapter 名称、支持的 capability（skill、mcp、structured_events、session_continue）

##### `instructions` — 生成 Agent 集成指南

```bash
# 生成 Agent 集成指南（Markdown 格式）
harmony-suite instructions [--output <file_path>] [--json]
```

实现：
- 生成一份 Markdown 文档，包含：
  - Suite CLI 命令速查表
  - 可用场景列表及其输入参数
  - 可用 Skill 列表
  - 可用 Agent 列表
  - 典型使用示例（创建任务 → 启动 → 查看产物）
- 外部 Agent 可读取此文件了解如何调用 Suite

### 3.4 `__main__.py` 调整

现有 `__main__.py` 需要以下调整：

1. **移除未实现命令组的导入**：只导入 `scenario`、`task`、`skill`、`agent`、`instructions`
2. **添加 `serve` 子命令**：启动 Web 模式（便捷入口，等价于 `python -m uvicorn main:app`）
3. **添加 `version` 子命令**：输出版本号

```python
# 调整后的命令注册
from cli.commands import (
    scenario,
    task,
    skill,
    agent,
    instructions,
)

# 新增 serve 命令（不需要容器）
subparsers.add_parser("serve", help="Start web server mode")
# 新增 version 命令（不需要容器）
subparsers.add_parser("version", help="Print version")
```

### 3.5 跨平台启动脚本

#### 3.5.1 根目录启动脚本

新增 `suite.py`（Python 脚本，Mac/Windows 通用）：

```python
#!/usr/bin/env python3
"""HarmonyAINativeSUITE cross-platform launcher.

Usage:
    python suite.py              # 启动 Web 模式（等价 dev.sh）
    python suite.py --cli        # 启动 CLI 交互模式
    python suite.py --build      # 构建前端 + 生产模式
    python suite.py --backend    # 仅后端
    python suite.py --install    # 安装依赖
"""
```

职责：
- 检测操作系统（`sys.platform`），处理 venv 路径差异
- `--install`：执行 `uv sync --all-groups` + `npm install` + `node scripts/install_skills.js` + `npm --prefix Platform/frontend ci`
- 默认/`--backend`/`--build`：启动 Web 模式（复用 `dev.sh` 逻辑的 Python 等价物）
- `--cli`：进入 CLI 交互模式（`python -m cli`）

同时保留 `dev.sh`（Mac/Linux 用户习惯），新增 `dev.bat`（Windows 用户）。

#### 3.5.2 `dev.bat`（Windows 批处理）

```batch
@echo off
REM HarmonyAINativeSUITE Windows launcher
REM Usage: dev.bat / dev.bat --backend / dev.bat --build / dev.bat --cli
```

逻辑与 `dev.sh` 对等，使用 Windows 命令（`taskkill`、`netstat`、`%OSTYPE%` 无需检测）。

#### 3.5.3 CLI 便捷包装

在 `pyproject.toml` 中添加 `[project.scripts]` 入口（可选，需调整打包配置）：

```toml
[project.scripts]
harmony-suite = "cli.__main__:main"
```

**注意**：当前 `pyproject.toml` 的 `[tool.setuptools.packages.find]` 仅包含 `AutoTest*`，不包含 `Platform/backend` 下的模块。要使 `harmony-suite` 可作为全局命令，有两种方案：

| 方案 | 优点 | 缺点 |
| --- | --- | --- |
| A. 不加 entry point，用 `uv run --directory Platform/backend python -m cli` | 零打包改动 | 命令较长 |
| B. 添加 shell/bat 包装脚本到根目录 | 命令简短，跨平台 | 需维护额外脚本 |

**推荐方案 B**：根目录添加 `suite`（Mac/Linux shell 函数）和 `suite.bat`（Windows），内部调用 `uv run --directory Platform/backend python -m cli "$@"`。

```bash
#!/usr/bin/env bash
# suite — CLI wrapper
exec uv run --directory Platform/backend python -m cli "$@"
```

```batch
@echo off
REM suite.bat — CLI wrapper
uv run --directory Platform/backend python -m cli %*
```

### 3.6 优雅关闭与信号处理

CLI 模式必须在 Ctrl-C / SIGTERM 时正确清理：

```python
# cli/runner.py 中注册信号处理
import signal

def _setup_signal_handler(container):
    def handler(signum, frame):
        raise KeyboardInterrupt
    
    signal.signal(signal.SIGINT, handler)
    signal.signal(signal.SIGTERM, handler)

# runner 退出路径
try:
    task = await run_task_to_completion(container, task_id)
finally:
    await graceful_shutdown(container, timeout=10.0)
```

Windows 兼容：`signal.SIGTERM` 在 Windows 上存在但行为不同，使用 `signal.SIGBREAK` 作为补充。`asyncio.run()` 在 Windows 上使用 `ProactorEventLoop`，需确保 `create_subprocess_exec` 正常工作（`TaskSupervisor` 已处理 `CREATE_NEW_PROCESS_GROUP`）。

### 3.7 安装流程

#### 首次安装（所有平台）

```bash
# 1. 克隆仓库
git clone <repo-url>
cd HarmonyAINativeSUITE

# 2. 安装 Python 依赖（需要 uv）
uv sync --all-groups

# 3. 安装 Skill npm 包
npm install
node scripts/install_skills.js

# 4.（可选）安装前端依赖（仅 Web 模式需要）
npm --prefix Platform/frontend ci
```

或一键安装：
```bash
python suite.py --install
```

#### CLI 使用

```bash
# Mac/Linux
./suite scenario list

# Windows
suite.bat scenario list

# 或直接
uv run --directory Platform/backend python -m cli scenario list
```

#### Agent 集成示例

外部 Agent（如 Claude）可通过以下方式接入：

```bash
# 1. 生成集成指南
./suite instructions --output CLAUDE.md

# 2. Agent 读取指南后，按需调用
./suite --json scenario list
./suite --json task create --scenario full-migration-android-to-kmp \
  --agent opencode --source /path/to/android --target /path/to/kmp
./suite --json task start task-abcd1234 --timeout 3600
./suite --json task artifacts task-abcd1234
```

`--json` 输出格式规范：

```json
{
  "status": "ok",
  "data": { ... }
}
```

错误时：
```json
{
  "error": {
    "code": "TASK_NOT_FOUND",
    "message": "Task task-xxxx not found"
  }
}
```

## 4. 改动范围

### 4.1 新增文件

| 文件 | 说明 |
| --- | --- |
| `Platform/backend/cli/container.py` | CLI 容器构建与初始化 |
| `Platform/backend/cli/output.py` | 统一输出工具 |
| `Platform/backend/cli/runner.py` | 异步任务运行器 |
| `Platform/backend/cli/commands/__init__.py` | 命令子包 |
| `Platform/backend/cli/commands/scenario.py` | 场景命令 |
| `Platform/backend/cli/commands/task.py` | 任务命令 |
| `Platform/backend/cli/commands/skill.py` | Skill 命令 |
| `Platform/backend/cli/commands/agent.py` | Agent 命令 |
| `Platform/backend/cli/commands/instructions.py` | 集成指南生成 |
| `suite.py` | 跨平台启动脚本 |
| `suite` | Mac/Linux CLI 包装（shell） |
| `suite.bat` | Windows CLI 包装 |
| `dev.bat` | Windows Web 模式启动 |

### 4.2 修改文件

| 文件 | 改动 | 说明 |
| --- | --- | --- |
| `Platform/backend/cli/__main__.py` | 移除未实现命令组导入，添加 `serve`/`version` 命令 | 调整导入和 subparser 注册 |
| `README.md` | 新增 CLI 使用章节 | 安装、命令速查、Agent 集成示例 |
| `pyproject.toml` | 无改动（不加 entry point） | 保持现有打包配置 |

### 4.3 不改动的文件

- `Platform/backend/application.py` — 容器和应用工厂不变
- `Platform/backend/services/pipeline_service.py` — 服务层不变
- `Platform/backend/services/workflow_engine.py` — 引擎不变
- `Platform/backend/services/agent_executor.py` — 执行器不变
- `Platform/backend/services/agent_adapters.py` — 适配器不变
- `Platform/backend/routes/` — 路由不变
- `Platform/frontend/` — 前端不变
- `Platform/backend/config/` — 配置不变
- `dev.sh` — 保留不动（Mac/Linux 用户入口不变）

## 5. 命令详细设计

### 5.1 `scenario list`

```
harmony-suite scenario list [--group <group>] [--json]
```

输出示例（文本模式）：
```
Group         ID                           Name           Category
─────────────────────────────────────────────────────────────────────
full-migration full-migration-android-to-kmp 安卓转KMP      全量迁移
full-migration full-migration-android-to-arkts 安卓转ArkTS 全量迁移
dfx           dfx-jscrash                  JS崩溃分析      故障分析
...
```

JSON 模式：
```json
{
  "status": "ok",
  "data": {
    "scenarios": [
      {
        "id": "full-migration-android-to-kmp",
        "name": "安卓转KMP",
        "group": "full-migration",
        "category": "全量迁移",
        "description": "输入安卓工程，输出KMP鸿蒙工程",
        "supported_agents": ["opencode", "jiuwenswarm", "deveco-coder"],
        "inputs": ["android_project"],
        "outputs": ["kmp_project"]
      }
    ]
  }
}
```

### 5.2 `scenario show`

```
harmony-suite scenario show <scenario_id> [--json]
```

输出内容：
- 场景元信息（ID、名称、描述、分组、分类）
- 支持的 Agent 列表
- 流程输入定义（名称、类型、是否必填、默认值、UI 组件）
- 节点列表（ID、名称、类型、依赖、输出定义、门禁）
- DAG 结构（节点间依赖关系）

### 5.3 `task create`

```
harmony-suite task create \
  --scenario <scenario_id> \      # 必填
  --agent <agent_type> \          # 必填：opencode|jiuwenswarm|deveco-coder|claude
  --source <project_path> \       # 必填：安卓源工程路径
  --target <project_path> \       # 必填：目标工程路径
  [--device <device_sn>] \        # 可选：设备序列号
  [--nodes <n1,n2,n3>] \          # 可选：只执行指定节点（依赖闭包自动补齐）
  [--input key=value] \           # 可选：流程输入覆盖，可多次指定
  [--language zh|en] \            # 可选：报告语言，默认 zh
  [--json]
```

`--input` 解析规则：
- `key=value` 格式，支持多次
- 值自动推断类型：`true`/`false` → bool，纯数字 → int，其余 → string
- 合并到 `TaskRequest.workflow_inputs`

输出（JSON 模式）：
```json
{
  "status": "ok",
  "data": {
    "task_id": "task-abcd1234",
    "scenario_id": "full-migration-android-to-kmp",
    "task_dir": "Platform/backend/data/tasks/task-abcd1234",
    "nodes": ["analyze", "migrate", "validate", "test-design", "test-execution", "report"]
  }
}
```

### 5.4 `task start`

```
harmony-suite task start <task_id> [--no-follow] [--timeout <seconds>] [--json]
```

行为：
1. 调用 `ps.start_task(task_id)`
2. `--follow`（默认）：轮询 stdout 缓冲，实时输出到终端
3. `--no-follow`：仅启动，不等待，立即返回
4. `--timeout`：超时后取消任务
5. 完成后输出最终状态和产物路径

输出（文本模式，实时）：
```
[INFO] Starting task task-abcd1234...
[analyze] Running...
[analyze] > Analyzing Android project structure...
[analyze] > Found 42 Kotlin files, 18 resources...
[analyze] ✓ Succeeded (12.3s)
[migrate] Running...
...
[INFO] Task completed: COMPLETED
[INFO] Artifacts: Platform/backend/data/tasks/task-abcd1234/workspace/
```

### 5.5 `task status`

```
harmony-suite task status <task_id> [--json]
```

输出（文本模式）：
```
Task: task-abcd1234
Scenario: full-migration-android-to-kmp
Status: COMPLETED
Created: 2026-08-19 10:30:00
Started: 2026-08-19 10:30:05
Ended:   2026-08-19 10:45:23
Duration: 918s

Nodes:
  analyze         SUCCEEDED  12.3s
  migrate         SUCCEEDED  453.2s
  validate        SUCCEEDED  234.1s
  test-design     SUCCEEDED  45.6s
  test-execution  SUCCEEDED  123.4s
  report          SUCCEEDED  12.1s

Outputs:
  workspace/  → Platform/backend/data/tasks/task-abcd1234/workspace/
  report.md   → Platform/backend/data/tasks/task-abcd1234/reports/report.md
```

### 5.6 `task artifacts`

```
harmony-suite task artifacts <task_id> [--node <node_id>] [--json]
```

实现：遍历任务目录 `nodes/*/outputs/` 和 `workspace/`，输出文件列表（路径、大小、类型）。

### 5.7 `instructions`

```
harmony-suite instructions [--output <file_path>] [--json]
```

生成内容包含：
1. **CLI 命令速查** — 所有命令和参数
2. **可用场景** — 场景 ID、名称、输入参数、支持的 Agent
3. **可用 Skill** — Skill 名称和路径
4. **可用 Agent** — Agent 名称和 capability
5. **典型流程示例** — 从创建到获取产物的完整命令序列
6. **JSON 输出规范** — 供 Agent 程序化解析

输出到 `<file_path>` 或 stdout（默认）。

## 6. 跨平台兼容性

### 6.1 Python 层面

| 问题 | 处理 |
| --- | --- |
| 进程组创建 | `TaskSupervisor` 已处理：Mac/Linux 用 `start_new_session=True`，Windows 用 `CREATE_NEW_PROCESS_GROUP` |
| 信号处理 | Mac/Linux: `SIGINT`/`SIGTERM`；Windows: `SIGINT`/`SIGBREAK` |
| asyncio 事件循环 | `asyncio.run()` 自动选择：Windows 默认 `ProactorEventLoop`（支持子进程） |
| 路径分隔符 | 统一使用 `pathlib.Path`，不硬编码 `/` 或 `\` |
| venv 路径 | Mac/Linux: `.venv/bin/python`；Windows: `.venv/Scripts/python.exe` |

### 6.2 脚本层面

| 脚本 | 平台 | 用途 |
| --- | --- | --- |
| `dev.sh` | Mac/Linux | Web 模式（已有，保留） |
| `dev.bat` | Windows | Web 模式（新增） |
| `suite.py` | 所有 | 跨平台安装+启动 |
| `suite` | Mac/Linux | CLI 包装 |
| `suite.bat` | Windows | CLI 包装 |

### 6.3 测试兼容性

CLI 测试需在 Mac 和 Windows 上运行。使用 `unittest`（已有测试框架），避免平台特定断言。路径相关测试使用 `pathlib.Path`。

## 7. 测试计划

### 7.1 单元测试

| 测试文件 | 覆盖范围 |
| --- | --- |
| `tests/test_cli_container.py` | `build_container`/`init_container`/`shutdown_container` |
| `tests/test_cli_output.py` | JSON/文本输出格式 |
| `tests/test_cli_commands.py` | 各命令的参数解析和输出 |

### 7.2 集成测试

| 测试 | 覆盖范围 |
| --- | --- |
| `test_cli_scenario_list` | 场景列表命令输出正确 |
| `test_cli_task_create` | 创建任务后 task.json 存在且状态正确 |
| `test_cli_task_status` | 状态查询输出正确 |
| `test_cli_instructions` | 生成的指南包含必要信息 |

### 7.3 回归验证

确保 CLI 模式不影响 Web 模式：
- 现有全部后端测试通过（`python -m unittest discover`）
- 现有全部前端测试通过（`npm test`）
- Web 模式启动正常（`./dev.sh`）

## 8. README 更新计划

在 `README.md` 中新增以下章节：

```markdown
## CLI 模式

### 安装

（跨平台安装步骤，Mac/Windows 分别说明）

### 快速开始

（最小示例：scenario list → task create → task start → task artifacts）

### 命令参考

（完整命令列表和参数说明）

### Agent 集成

（如何生成 instructions 文件，如何用 --json 模式让外部 Agent 调用）

### 跨平台说明

（Mac/Windows 差异说明）
```

## 9. 风险与对策

| 风险 | 等级 | 对策 |
| --- | --- | --- |
| stdout 轮询有延迟 | 低 | 默认 0.5s 轮询，`--verbose` 模式可调；任务结束后可读完整 `stdout.log` |
| Windows 信号处理差异 | 中 | 使用 `SIGINT` + `KeyboardInterrupt` 捕获；`asyncio.run()` 自带 Windows 兼容 |
| CLI 与 Web 同时操作同一 data_dir | 低 | 单机单用户设计，CLI 和 Web 不应同时运行；文档说明 |
| `instructions` 生成的指南过时 | 低 | 指南内容从运行时数据动态生成（场景列表、Skill 列表），不硬编码 |
| 未实现的命令组（device/git/mcp 等） | 低 | `__main__.py` 移除导入，后续按需补充，不影响核心功能 |

## 10. 实施步骤

1. **`cli/container.py` + `cli/output.py`** — 基础设施
2. **`cli/commands/scenario.py` + `cli/commands/skill.py` + `cli/commands/agent.py`** — 只读命令
3. **`cli/runner.py` + `cli/commands/task.py`** — 任务生命周期
4. **`cli/commands/instructions.py`** — Agent 集成指南
5. **`cli/__main__.py` 调整** — 移除未实现导入，添加 serve/version
6. **`suite.py` + `suite` + `suite.bat` + `dev.bat`** — 跨平台脚本
7. **`README.md` 更新** — CLI 使用文档
8. **测试** — 单元测试 + 集成测试 + 回归验证

每步完成后运行对应测试，确保不引入回归。
