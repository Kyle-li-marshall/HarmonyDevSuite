# HarmonyAINativeSUITE 工程指南

本文件适用于整个仓库。它面向参与本工程开发和评审的自动化 Agent 与开发者，描述当前架构、长期不变量、开发约束以及新增流程的标准方式。

若本文件与更具体目录中的 `AGENTS.md` 冲突，以更深层目录的文件为准；若本文件与代码现状不一致，先确认是否为未完成迁移，再同时修正实现和文档，不能把偏离架构的现状当作新规范。

## 1. 产品边界

HarmonyAINativeSUITE 是单机、单用户、可信本地开发工具，不是多租户或云端平台。

- 后端和前端默认只监听 `127.0.0.1`。
- 不新增账号、组织、租户、RBAC 或公网部署能力。
- 不因“未来可能需要”预留远程 Job、跨重启 attach、资源租约、运行时插件或万能扩展字段。
- 本地静态流程 YAML 被视为受信任代码；Command 节点可以执行其中声明的命令，但 YAML 变更必须接受代码评审。
- 设备、端口和其他独占资源目前沿用现有调用方式；只有出现可量化的并发冲突后，才通过独立 ADR 设计 ResourceManager。

产品边界的权威说明见 `docs/adr/0001-single-machine-single-user-boundary.md`。

## 2. 架构总览

平台正在从场景专用大服务收敛为静态声明式流程编排器。新增业务流程的默认路径是“流程 YAML + Skill”，不是新增 Workflow 类或在共享服务中增加场景分支。

```text
Vue 3 frontend
  → REST / WebSocket / SSE
FastAPI routers
  → ApplicationContainer
    → ScenarioCatalog
      → config/scenarios/**/*.yaml
    → WorkflowCompiler
    → WorkflowEngine
      → AgentExecutor
        → AgentAdapterRegistry
          → SkillManager
          → SecretResolver
      → CommandRunner
    → FileTaskRepository
    → TaskDirectoryService
    → TaskSupervisor
      → TaskRuntimeRegistry
```

当前 23 个静态流程统一由 `WorkflowEngine` 执行；旧 `AgentRunner`、非声明式 Pipeline 执行器和 D2C/KMP/Fidelity 场景 Service 已删除。`PipelineService` 仅保留静态流程的任务生命周期兼容 Facade，历史无类型任务只读且禁止启动或恢复。新增功能必须进入静态 YAML、Skill、Adapter 或无场景依赖的公共工具。

## 3. 目录与所有权

| 路径 | 职责 |
| --- | --- |
| `Platform/backend/application.py` | 应用工厂、`ApplicationSettings`、`ApplicationContainer` 和依赖装配 |
| `Platform/backend/routes/` | HTTP/WS 边界：鉴权、DTO、参数校验、状态码和服务调用 |
| `Platform/backend/config/scenarios.yaml` | 静态场景目录入口，只保存 `version` 和 `includes` |
| `Platform/backend/config/scenarios/` | 每个可执行流程的静态 YAML |
| `Platform/backend/config/workflow.schema.json` | 流程 YAML 的基础 schema |
| `Platform/backend/services/scenario_catalog.py` | 原子加载、分组和拒绝重复/非法场景 |
| `Platform/backend/services/workflow_compiler.py` | 校验 JSON Schema、节点、DAG、引用、选择子图、输入、Skill 和 Adapter capability |
| `Platform/backend/services/workflow_engine.py` | 调度两类节点、状态转换、门禁、日志和过程文件 |
| `Platform/backend/services/pipeline_service.py` | 静态流程任务的创建、启动、恢复、取消和通用事件兼容 Facade；不得包含场景分支 |
| `Platform/backend/services/agent_executor.py` | Agent 的统一执行边界 |
| `Platform/backend/services/agent_adapters.py` | Agent 命令、权限、Skill/MCP 注入、模型参数和事件解析 |
| `Platform/backend/services/command_runner.py` | 执行受信任 YAML 中声明的本地命令 |
| `Platform/backend/services/skill_manager.py` | 原子发现、加载 `SKILL.md` 内容并拒绝重复名称 |
| `Platform/backend/tools/` | 无场景依赖的 HDC、MCP、Git、Figma、DevEco 和文件公共能力 |
| `Platform/backend/services/file_task_repository.py` | `task.json` 的唯一持久化入口 |
| `Platform/backend/services/task_directory_service.py` | 任务和节点目录的安全路径与创建 |
| `Platform/backend/services/task_runtime_registry.py` | 当前进程中的 Task、进程、缓冲和订阅者句柄 |
| `Platform/backend/utils/task_supervisor.py` | 后台任务与子进程的创建、取消、等待和关闭 |
| `Skills/` | 业务知识、业务操作方法和 Agent 内部循环 |
| `Platform/frontend/src/components/` | 通用展示和交互组件 |
| `Platform/frontend/src/composables/` | 可复用的任务生命周期、日志、输出和事件行为 |
| `Platform/frontend/src/features/scenarios/` | 通用流程表单及显式特殊组件注册表 |
| `Platform/backend/tests/` | 后端契约、边界和回归测试 |
| `Platform/frontend/tests/` | 前端组件、composable 和纯函数行为测试 |
| `docs/` | ADR、工程评估、迁移方案和发布说明 |

`SubAgents/AutoTestAgent-master/`、JAR、字体、模板等包含外部来源或独立子系统的内容，修改前必须确认许可证、NOTICE 和上游归属，不能按普通自研文件处理。

## 4. 四条长期不变量

以下任意一条被破坏，都属于架构回退，不能以“临时兼容”为理由合入。

1. **YAML 只负责流程编排。** 它描述输入、节点、依赖、输出、Prompt、超时和门禁，不管理进程、不实现 Agent 协议、不承载 Python 业务算法。
2. **Skill 负责业务能力。** 特殊知识、操作方法以及 build/fix/retry/validate 等 Agent 内部循环进入 Skill，不进入 WorkflowEngine。
3. **Adapter 只适配 Agent。** Adapter 处理命令、任务级权限、Skill/MCP 注入、模型参数、秘密引用、事件解析和 capability，不出现 scenario ID、node ID、KMP、D2C 等业务分支。
4. **平台公共层不认识具体流程。** Repository、TaskDirectory、TaskSupervisor、WorkflowEngine、SkillManager 和公共工具不得依赖具体场景。

由此派生的禁止项：

- 不新增第三种节点类型；节点只有 `agent` 和 `command`。
- 不新增场景专用 Executor、Workflow 类、WorkflowFactory 或业务命令注册表。
- 不在 Router、WorkflowEngine、AgentExecutor、Repository 中按场景 ID 或节点 ID 分支。
- 不恢复运行时动态流程创建、修改、组合或热加载 API。
- 不创建新的万能 Orchestrator，也不把 `PipelineService` 原逻辑整体搬到新类。
- 不引入 Artifact、ArtifactRef、ArtifactStore；输入输出直接使用 YAML 中声明的路径和类型。
- 不把 Agent 内部迭代展开成平台 DAG 节点。
- 不为尚未发生的需求建立通用插件协议、运行时 Python 模块发现或热加载。

### 4.1 新架构开发要求

- **新增功能必须基于新架构实现。** 新流程进入静态 YAML 与 Skill，新 Agent 协议进入 Adapter，无场景依赖能力进入公共工具，运行时句柄进入 Supervisor/RuntimeRegistry；禁止向 `PipelineService` 或 Router 增加业务分支，也禁止恢复已删除的 `AgentRunner`、非声明式执行器或场景 Service。
- **修改既有代码时优先使用新架构。** 只要改动范围允许，就应在同一变更中把真实生产调用迁移到上述权威边界，不能因为旧代码已经存在而继续复制旧模式。
- 只有当迁移明显超出当前需求边界或缺少可验证条件时，才允许对兼容层做最小修复；此类修改不得扩大兼容层职责，必须写明暂不迁移的原因、退出条件，并用测试证明新架构路径不依赖该兼容逻辑。

## 5. 依赖和代码边界

依赖方向固定为：

```text
routers
  → application services / compatibility facade
    → ScenarioCatalog + WorkflowCompiler + WorkflowEngine
      → AgentExecutor → AgentAdapter
      → CommandRunner

WorkflowEngine
  → FileTaskRepository + TaskDirectoryService

AgentExecutor + CommandRunner
  → TaskSupervisor → TaskRuntimeRegistry
```

具体约束：

- 新 Router 通过 FastAPI dependency 从 `app.state.container` 获取服务，禁止 `from main import ...` 获取全局单例。
- 导入 Router 或 Service 不能创建目录、启动线程、创建 asyncio Task、拉起子进程或访问 Agent。
- `main.py` 只读取配置、装配应用并导出 `app`。
- 服务依赖通过构造函数注入；测试应能创建两个互不污染的 `ApplicationContainer`。
- YAML、Skill、Adapter、Repository 和公共工具不能反向 import Router 或 `main`。
- 同一能力只有一个权威入口。迁移旧入口时，先把真实生产调用切到新入口，再删除或明确隔离旧入口。
- 兼容代码只减不增；若必须临时调用兼容层，要写清退出条件并用测试证明新流程不会进入该路径。

## 6. 任务事实、运行时状态和进程生命周期

### 6.1 数据所有权

| 数据 | 唯一 owner | 生命周期 |
| --- | --- | --- |
| 任务/节点状态、revision、输入输出路径、Agent session、门禁修复轮次 | `FileTaskRepository` / `task.json` | 跨进程重启 |
| Prompt、stdout/stderr、事件、结果、输出和门禁 | `TaskDirectoryService` 管理的任务目录 | 随任务保留 |
| asyncio Task、Popen/PID、端口、设备流、缓冲和订阅者 | `TaskRuntimeRegistry` | 当前进程 |
| 创建、取消、等待、异常收集和优雅关闭 | `TaskSupervisor` | 当前执行周期 |

不得在 `task.json` 中保存 asyncio Task、Popen、订阅者或其他当前进程句柄；也不得在 RuntimeRegistry 中复制持久化业务事实。

### 6.2 任务目录

新任务使用：

```text
Platform/backend/data/tasks/<task-id>/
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

- 所有 task ID、node ID 和资产名都必须先通过安全路径校验。
- 节点输出必须位于任务目录中声明的位置；写外部目标工程只允许使用任务输入明确授权的目标路径。
- `FileTaskRepository` 使用 revision、同目录临时文件、fsync 和原子替换。
- 损坏或目录 ID 与 payload ID 不一致的任务文件进入 quarantine，不能静默忽略或猜测修复。
- 服务重启时，缺少完成证据的运行中任务标记为 `interrupted`，不能根据流程名推断成功。

### 6.3 后台任务与子进程

- 生产后台任务统一经 `TaskSupervisor.submit()` 创建，并登记 `task_id`、`node_id`、名称、创建时间和 owner。
- Agent、Command、测试执行和项目分析启动的子进程必须登记到 Supervisor，并在成功、失败、取消和超时路径中回收。
- Agent 状态探测、HomeGraph、设备截图/投屏和 Vibe Coding 也必须服从同一 Supervisor/RuntimeRegistry；Router 和 Service 不得维护第二套 PID、端口或刷新状态表。
- 子进程应创建独立进程组；取消和关闭先发终止信号，超时后升级强杀父子进程树。
- 禁止维护第二张 `_running_async_tasks` 或进程表。
- FastAPI 关闭顺序固定为：停止接收新任务 → 将运行任务标记为 interrupted → 取消后台任务 → 终止进程组 → 持久化 `task.json`。
- 内部短生命周期的 spawn race、stdout/stderr drain 可以使用局部 asyncio Task，但必须在当前调用中等待或取消，不能脱离父调用存活。

## 7. 静态流程契约

### 7.1 场景目录

`Platform/backend/config/scenarios.yaml` 只包含：

```yaml
version: 1
includes:
  - scenarios/**/*.yaml
```

每个场景放在 `Platform/backend/config/scenarios/<group>/<scenario-id>.yaml`。运行时不允许创建或修改流程；新流程必须成为可评审、可测试、受 Git 跟踪的 YAML。

`ScenarioCatalog` 在启动时原子加载全部文件，并拒绝：

- 不满足 `workflow.schema.json` 的场景；
- 重复场景 ID；
- 缺失场景元数据；
- 不安全或越界 include；
- 动态 `mixed`、`custom-orchestrate` 流程；
- 非法节点、引用、依赖或 DAG。

### 7.2 节点与引用

- 节点类型只能是 `agent` 或 `command`。
- 节点 ID 使用字母、数字、连字符或下划线，且必须能作为安全目录名。
- `depends_on` 必须形成 DAG。
- 流程输入引用使用 `${workflow.inputs.<name>}`。
- 当前节点输入引用使用 `${inputs.<name>}`。
- 当前节点输出引用使用 `${outputs.<name>}`。
- 上游输出引用使用 `${nodes.<node-id>.outputs.<name>}`，且该节点必须是当前节点的祖先。
- 输出路径必须是任务目录内的相对路径，不能使用绝对路径或 `..`。
- `agent.adapter` 可以直接写 Adapter 名称，也可以引用流程输入。
- Agent 节点必须声明 Prompt；业务 Prompt 位于 YAML 或 Skill，不能由共享 Service 按场景拼接。
- Command 节点命令来自受信任的静态 YAML，不在 `CommandRunner` 中建立白名单或业务命令映射。

### 7.3 状态和门禁

节点状态至少区分：

- `pending`：尚未具备运行条件；
- `ready`：依赖与输入已满足；
- `running`：正在执行；
- `succeeded`：执行、required 输出和全部门禁通过；
- `failed`：执行或门禁失败；
- `blocked`：自身输入前置条件不满足；
- `skipped`：上游失败或未选中导致不执行；
- `cancelled`：用户取消或关闭中断。

输入不合法时不得先创建 running 节点。一个分支 blocked/failed 不应阻止无依赖的其他有效分支运行。

门禁顺序：

1. Agent/Command 执行结果；
2. required 输出存在性；
3. YAML quick gate；
4. 可选 model gate。

quick gate 当前支持 `file_exists`、`directory_exists`、`glob`、`non_empty_file` 和 `json_valid`。门禁结果写入节点 `gates/`，失败时下游不得启动。

Agent 节点门禁失败时，如果 Adapter 声明 `session_continue` 且节点已返回 session，Engine 使用同一 session 自动修复并重新执行门禁。总轮数由 `gates.auto_fix.max_rounds` 配置，包含首次执行，默认 3、范围 1..10，设为 1 等价于关闭自动修复。每轮失败证据写入 `nodes/<id>/attempts/<remediation-round>/gate-attempts/<gate-round>/gate-feedback.json`，并通过固定续跑 Prompt 交给 Agent；`task.json.gate_retry_states[node_id]` 是唯一持久化轮次事实。Command 节点、缺少 continue capability/session、Agent 非零退出和超时不进入门禁自动修复。门禁自动修复属于单节点局部循环，与 7.4 的跨节点 remediation 状态和轮次相互独立。

Skill 的结构化过程事件采用 JSONL，至少可包含 `type`、`phase`、`message`、`round`、`progress` 和相关文件。Adapter 解析成功的事件写入 `events.jsonl`；未知或普通文本保留在 stdout，前端不得解释具体 Skill 的业务语义。

### 7.4 remediation 回边

判定节点（agent 或 command）可以声明 `remediation` 块，按其结构化输出的 verdict 驱动一次"判定→修复→再判定"循环，普通依赖仍保持 DAG，回边只属于控制流，不参与依赖图环检测。

```yaml
- id: migrate
  type: agent
  depends_on: [diff-analyze]
  inputs:
    remediation_feedback:
      path: ${remediation.feedback}
      type: json
      required: false
- id: validate
  type: agent
  depends_on: [migrate]
  outputs:
    result:
      path: nodes/validate/outputs/result.json
      type: json
      required: true
  remediation:
    back_to: migrate
    label: 修复验证缺口
    max_rounds: 3
    decision:
      output: result
      json_pointer: /verdict
      outcomes:
        succeeded: [PASSED]
        remediate: [NEEDS_MIGRATION_FIX]
        blocked: [BLOCKED]
        failed: [FAILED]
```

语义固定：

- `max_rounds: 3` 表示最多执行三轮 `back_to..controller`，包含首轮，不是首轮加三次重试。
- `decision.output` 必须是判定节点本地、required、JSON 类型输出；`json_pointer` 从该输出取标量 verdict。
- 四组 `outcomes` 值必须互斥；命中 `remediate` 且未达 `max_rounds` 时回退到 `back_to`，达到上限时判定节点 `failed` 且错误码 `remediation_exhausted`。
- Agent 非零退出、超时、输入缺失、判定文件缺失或未知 verdict 都不回退，分别归为 `failed`/`blocked`/`failed(remediation_decision_invalid)`。
- `back_to` 必须是判定节点的祖先；依赖图仍必须无环；`remediation` 不加入 `depends_on`。
- 修复区域为 `back_to` 到判定节点路径上的所有节点；首版禁止重叠区域，且区域中除判定节点外不允许直接输出到区域外节点，避免其他分支消费上一轮旧产物。
- `${remediation.feedback}` 引用由 Engine 注入上一轮判定节点 attempt 目录下的 `remediation-feedback.json` 路径，只允许在对应 remediation 区域内的节点上使用。反馈文档包含判定节点的已解析输入、声明输出、decision、verdict 和 outcome，不假设判定输出名为 `result`。
- 每轮 attempt 文件落盘到 `nodes/<id>/attempts/<N>/`，节点根目录的 `prompt.md`、`stdout.log`、`outputs/` 作为当前轮投影；`task.json` 中 `remediation_states[controller_id]` 是唯一持久化的轮次事实，前端不得在节点上各自保存一份。
- Agent 节点的 `session_id` 是 `task.json` 中的节点级持久化事实。第二轮起，若 Adapter 声明 `session_continue` 且节点已有 session，Engine 必须续跑该 session，只发送由上一轮反馈文档生成的固定续跑 Prompt；不支持续跑或缺少 session 时才重新执行完整 YAML Prompt。session 提取和续跑命令属于 Adapter 协议，YAML 和 Engine 不解析具体 Agent 输出格式。
- 平台公共层、Router、Repository、TaskSupervisor 不得按 controller/back_to 节点 ID 分支；新增 remediation 流程只需写 YAML，不需要改 Engine、Compiler 或前端代码。

## 8. 如何新增流程

先判断需求属于哪一种扩展：

| 需求 | 正确扩展点 |
| --- | --- |
| 复用已有 Agent、Skill、工具和通用输入 | 只新增一个场景 YAML 和契约测试 |
| 新业务知识或操作方法 | 新增/修改 Skill，再由 YAML 引用 |
| 新 Agent 协议 | 新增 AgentAdapter 和统一契约测试 |
| 新的无场景依赖能力 | 增加公共工具，供 Skill 或 Command 调用 |
| 普通文本、路径、JSON 或枚举输入 | 使用 YAML `inputs.*.ui` 和通用表单 |
| 设备、Figma 节点等无法通用表达的交互 | 在稳定 key 的特殊组件注册表中显式注册 |

### 8.1 新增 YAML

复制同组中最接近的场景作为参考，但删除无关字段和节点，不复制场景专用兼容逻辑。最小结构示例：

```yaml
scenario:
  id: example-review
  name: 示例审查
  icon: 🔍
  color: "#2563EB"
  description: 审查一个本地工程并输出结构化报告
  category: 评估
  group: assessment
  supported_agents:
    - opencode
    - jiuwenswarm
    - deveco-coder
  inputs:
    - source_project
  outputs:
    - report
  pipeline:
    inputs:
      source_project:
        type: directory
        required: true
        ui:
          label: 源工程
          description: 选择需要审查的本地工程目录
      agent_adapter:
        type: text
        required: true
    nodes:
      - id: review
        name: 工程审查
        type: agent
        depends_on: []
        inputs:
          project:
            path: "${workflow.inputs.source_project}"
            type: directory
            required: true
        outputs:
          report:
            path: nodes/review/outputs/report.json
            type: json
            required: true
        agent:
          adapter: "${workflow.inputs.agent_adapter}"
          skill: workflow-generalist
          requires:
            - skill
            - structured_events
        prompt: |
          使用已加载的 Skill 审查 ${inputs.project}。
          将真实、可验证的 JSON 报告写入 ${outputs.report}。
        gates:
          quick:
            - type: file_exists
              path: "${outputs.report}"
            - type: json_valid
              path: "${outputs.report}"
          model:
            enabled: false
```

注意：

- 示例中的 `workflow-generalist` 是仓库内已有 Skill；实际流程必须引用真实存在且可被 `SkillManager` 发现的 Skill，不要提交占位名称。
- 选择部分节点时，Compiler 会补齐依赖闭包；若显式排除上游，则必须由流程输入或已有文件补足下游输入。
- required 输出只声明最终契约，不要把 Skill 内部临时文件全部暴露成节点输出。
- 如果需要执行仓库脚本，使用 `command` 节点并把脚本纳入版本控制；不要在 Python 中为该场景新增命令分支。
- 新增复用型流程时，Router、WorkflowEngine、Repository、AgentExecutor、CommandRunner 和前端生产代码的预期净变化均为 0。

### 8.2 新增或修改 Skill

- Skill 目录必须包含 `SKILL.md`。
- `SkillManager` 只发现 `Skills/<name>/SKILL.md` 或 `Skills/<group>/<name>/SKILL.md`，一次性加载内容并拒绝同名 Skill；不要再嵌套更深。
- Skill 名称必须与 YAML 中 `agent.skill` 完全一致。
- Compiler 必须在任务进入运行态前解析 Skill；Adapter 只消费 `LoadedSkill`，不得自行查找或读取 `SKILL.md`。
- Skill 承载业务知识和内部执行循环；不要让 Skill 反向修改平台状态或直接写 `task.json`。
- Skill 可以调用无场景依赖的公共工具，也可以要求 Agent 执行仓库脚本。
- 多个 Skill 共享的参考资料应放入 canonical knowledge 目录并显式引用，不复制相同大文件。
- 不引入 Skill 版本锁、digest、运行时下载或每任务 Skill 快照。
- 修改 Skill 时至少增加或更新一个 Skill 契约测试，验证必需文件、引用和关键输出约束。

### 8.3 新增 AgentAdapter

- 在 `agent_adapters.py` 的统一协议下实现，不新增 Agent 专用业务 Executor。
- 明确声明 `skill`、`mcp`、`structured_events`、`session_continue` 等 capability。
- 只负责 Agent 命令、工作目录、任务权限、Skill/MCP 注入、模型参数、秘密引用和事件解析。
- 所有真实秘密通过 `SecretResolver` 获取，不得进入命令日志、Prompt、事件或 task.json。
- 通过成功、非零退出、超时、取消、进程树清理、Skill/MCP 注入和事件解析契约测试。
- 缺少 Adapter 或 capability 必须在节点启动前失败，不能先创建 running 节点。

### 8.4 新增公共工具

- 工具必须无场景依赖，不接受 scenario ID 或业务 node ID 来决定行为。
- 先查找并复用现有 HDC、MCP、Git、Figma、DevEco 和文件能力，禁止复制实现。
- 工具只表达底层操作和结构化结果，不编排业务步骤。
- 长时间运行的命令必须接入 TaskSupervisor 或由 CommandRunner 执行。
- 文件工具必须使用安全路径校验，明确允许根、覆盖语义和大小限制。
- 工具错误应稳定、可诊断，不通过日志文本猜测成功。

### 8.5 新增前端交互

- YAML `inputs` 和 `ui` 元数据优先由 `WorkflowInputForm.vue` 渲染。
- 通用执行状态、输出、门禁和事件分别复用现有 composable 与组件。
- 只有通用字段无法表达的交互才可以修改 `features/scenarios/specialComponents.ts`。
- 特殊组件通过稳定 key 显式注册；通用视图中禁止散落 `scenarioId === ...` 分支。
- 前端只展示结构化事件的通用字段，未知事件保留原始 JSON。
- 新增仅含通用输入的流程时，前端生产代码必须保持不变。

### 8.6 新流程测试

至少覆盖：

1. `ScenarioCatalog` 能加载 YAML，场景 ID 唯一且来源可定位；
2. `WorkflowCompiler` 接受合法 DAG，并拒绝循环、未知引用、非法路径和不满足的 capability；
3. 缺失流程输入时节点不启动；
4. required 输出和 quick gate 失败时节点失败、下游跳过；
5. 独立有效分支不受其他 blocked 分支影响；
6. Prompt、日志、events、result、outputs 和 gates 写入各自节点目录；
7. 若有特殊前端交互，覆盖组件注册、输入校验和任务请求归一化；
8. 公开 API 行为保持兼容，除非需求明确下线旧接口。

流程特有断言放在新的契约测试中；不要通过向通用 Engine 测试加入场景 ID 特判来“覆盖”业务。

## 9. 安全、配置和秘密

- 所有本地文件输入先 `expanduser()`、`resolve()`，再检查允许根和文件类型；拒绝 `..`、绝对资产名、符号链接逃逸和目录 ID/payload ID 不一致。
- 上传必须有大小、扩展名、MIME 和目标目录限制，不能一次性无界读入内存。
- 默认监听和前端代理保持 loopback；扩大网络边界必须先更新安全 ADR 和威胁模型。
- 工具路径、默认值和非秘密模型参数放在 `runtime.yaml` 或既有非秘密配置层。
- API Key、Access Token 等真实秘密只来自进程环境或根 `.env`，由 `SecretResolver` 解析。
- Git 跟踪的配置只保存 `api_key_env`、`token_env` 等变量名引用，不保存真实值。
- API 不回显秘密；更新非秘密字段不能覆盖已有秘密。
- 禁止把秘密写入 YAML、Prompt、日志、事件、task.json、截图、测试夹具、README、Issue 或提交历史。
- 发现历史秘密时先轮换，再清理当前树；Git 历史重写是独立高风险运维事项，不能顺手执行。

## 10. 前端约束

- 使用 Vue 3、TypeScript、Vite、Vitest 和 Vue Test Utils。
- 行为逻辑优先放在 composable 或纯函数中，组件负责渲染和组合。
- 不新增源码字符串匹配式 `.mjs` 测试；测试真实组件、composable、状态转换和用户行为。
- Element Plus 使用按需导入；不要恢复全量 JS/CSS 注册。
- 路由级功能保持动态加载，避免把重型图形、Markdown 或 Element 组件重新塞入入口 chunk。
- 当前性能门槛：入口业务 JS gzip 小于 250 kB，单路由 chunk gzip 小于 100 kB。若超标先量化来源，不为追数字破坏可维护性。
- `src/components.d.ts` 由组件自动导入插件生成，不手工维护重复声明。
- WebSocket/SSE 必须处理断线、重连、取消和旧连接消息；旧 socket 不得覆盖新任务状态。

## 11. 质量门与常用命令

Python 应用依赖组与本地包入口统一在根 `pyproject.toml` 注册，整个 uv workspace 只使用根 `uv.lock` 和 `.venv`；应用版本的唯一事实是根 `pyproject.toml` 中的 `[project].version`；前端使用 `Platform/frontend/package-lock.json`。

独立 CLI 子系统可作为显式 workspace 成员，在自己的 `pyproject.toml` 声明包元数据和运行依赖，由根依赖组引入并统一解析。子目录不得维护第二份锁文件或开发环境；子包版本只描述该独立工具，不作为 SUITE 应用版本。平台依赖继续由根项目维护，不拆入工具包。

安装：

```bash
uv sync --all-groups
npm --prefix Platform/frontend ci
```

后端完整测试：

```bash
uv run --directory Platform/backend python -m unittest discover \
  -s tests -p 'test_*.py'
```

工作流核心回归：

```bash
uv run --directory Platform/backend python -m unittest \
  tests.test_workflow_engine \
  tests.test_execution_boundaries \
  tests.test_skill_manager \
  tests.test_repository_registry \
  tests.test_task_supervisor
```

前端测试、类型检查和构建：

```bash
npm --prefix Platform/frontend test
npm --prefix Platform/frontend run typecheck
npm --prefix Platform/frontend run build
```

浏览器 E2E 与视觉回归：

```bash
npm --prefix Platform/frontend run test:e2e
```

能力矩阵、基本发布元数据和秘密门禁：

```bash
uv run python scripts/generate_capability_matrix.py --check
uv run python scripts/check_release.py
uv run python scripts/scan_secrets.py
```

提交前至少运行与改动直接相关的测试；涉及共享编排、持久化、生命周期、依赖、构建配置或发布资料时，必须运行完整对应质量门。不能用“测试文件存在”“命令开始运行”或无覆盖的静态搜索代替通过结果。
