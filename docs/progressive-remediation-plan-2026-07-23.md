# HarmonyAINativeSUITE 渐进式修复与重构方案

> 配套总报告：`docs/engineering-assessment-2026-07-23.md`  
> 架构方案修订：2026-07-25  
> 原则：小步、可验证、可回滚；先恢复工程约束，再调整结构  
> 默认产品假设：单机、单用户、可信本地开发工具

## 1. 执行规则

### 1.1 每一步的硬约束

1. 一个步骤只解决一种主要风险，不夹带功能需求。
2. 每个 PR 建议控制在 500 行净变化以内；纯移动文件可例外，但不得同时改行为。
3. 除明确下线“运行时动态编排”外，保持现有 REST/WS/SSE 契约；其他契约变化必须单独列出兼容窗口。
4. 先补表征测试，再移动代码；迁移事实来源时优先保留旧格式兼容读，不同时维护两个可写事实源。
5. 每一步必须能在 1～3 个工作日内完成、验证并独立回滚。
6. 当某一步的验收失败时停止，不继续叠加后续重构。
7. 不允许把步骤 5～10 合并为一次“大架构升级”。

### 1.2 每个 PR 的统一验证门

在步骤 4 建立统一脚本后，每个 PR 至少执行：

```bash
uv run --directory Platform/backend python -m unittest discover -s tests -p 'test_*.py'
npm --prefix Platform/frontend test
npm --prefix Platform/frontend run typecheck
npm --prefix Platform/frontend run build
```

涉及路径、安全或进程生命周期时，必须额外运行对应安全/集成测试。涉及外部设备和模型的测试不得混入默认离线门，应放入明确的 `integration`/`device` 分组。

## 2. 分步方案

## 步骤 0：确认产品边界并冻结基线

**目标**：在写代码前消除“本地工具还是云平台”的根本歧义。

**改动范围**：

- 新增 ADR：当前版本是单机单用户本地工具。
- 文档明确：不支持公网/局域网共享，不具备账号体系。
- 记录当前验证基线：后端 254 通过 + 3 导入错误，前端 10 通过 + 3 失败，类型和构建通过。
- 建立问题 ID 清单，与总报告中的 `SEC/REL/BUILD/...` 对齐。

**验证**：

- 团队对 ADR 评审通过。
- README 不再同时表达“账号系统已发布”和“本地无需认证”。

**回滚**：仅文档变更，可直接回滚。

**停止条件**：如果目标实际上是多人 SaaS，停止本计划；先设计租户、身份、授权、隔离执行器和远程资产存储。本计划后续的单机方案不适用于 SaaS。

## 步骤 1：封闭资产路径逃逸

**目标**：在不改正常 API 的情况下，先关闭任意文件读写风险。

**改动范围**：

- 新增唯一的 `SafePathResolver`（或等价纯函数模块）。
- `category`、`skill_name`、`subagent_name` 只能来自服务端扫描得到的资产索引，禁止 `.`、`..`、分隔符和绝对路径。
- 目标路径 `resolve()` 后必须能 `relative_to(allowed_root.resolve())`。
- 明确 symlink 策略：默认拒绝最终路径或任一父级逃出根目录。
- Skill 读取、写入、下载和 SubAgent 列举/读取全部复用该解析器。
- 不在此步骤重构 Skill 页面或路由结构。

**新增测试**：

- 正常嵌套文件读写。
- URL 编码和双重编码的 `..`。
- 绝对路径。
- 与合法目录同前缀的兄弟目录，如 `skill-copy` 对 `skill`。
- 指向根目录外的 symlink。
- `subagent_name=..` 和带 `-master` 的边界。

**验证**：

```bash
uv run --directory Platform/backend python -m unittest discover \
  -s tests -p 'test_asset_path_security.py'
```

所有恶意样例返回 400/403，合法 Skill 编辑行为保持不变。

**回滚**：回滚解析器调用即可；测试保留用于防止旧漏洞重新出现。

## 步骤 2：收紧本地访问边界

**目标**：让“本地高权限工具”的网络暴露与产品假设一致。

**改动范围**：

- 前端和后端默认监听 `127.0.0.1`，不再默认 `0.0.0.0`。
- CORS 默认只允许实际前端 Origin；删除通配 Origin、方法和请求头。
- 校验 `Host`/`Origin`，拒绝非本地来源。
- 启动时生成短期本地会话令牌；所有写操作、进程操作、安装操作和 WebSocket 握手都校验。
- 健康检查和必要只读静态资源可保留无令牌访问。
- 将显式 `--listen-lan` 设计为未来能力，当前不实现或必须给出高风险提示。

**新增测试**：

- 合法本地 Origin + 有效令牌成功。
- 恶意 Origin、缺失令牌、错误 Host 失败。
- WebSocket、SSE 和普通 REST 都覆盖。
- GET 健康检查仍可用。

**验证**：

```bash
curl -i http://127.0.0.1:21002/api/health
curl -i -X PUT -H 'Origin: https://example.invalid' \
  -H 'Content-Type: application/json' \
  http://127.0.0.1:21002/api/config -d '{}'
```

第二个请求必须被拒绝，前端正常操作不受影响。

**回滚**：保留 loopback 默认；若令牌集成有问题，只回滚令牌中间件，不恢复通配 CORS。

## 步骤 3：隔离密钥并限制上传

**目标**：保留现有 Platform/Agent 非密钥配置能力，只把秘密值从受跟踪文件中剥离，并阻止无界文件造成的内存/磁盘风险。

**改动范围**：

- 保留受 Git 跟踪的 `Platform/backend/config/runtime.yaml`，继续承载工具路径、流程默认值以及 Agent 的 provider、model、base URL、temperature、max tokens 等非密钥配置。
- 根目录新增被忽略的 `.env`，提交只含字段说明和空值的 `.env.example`；`.gitignore` 使用 `.env`、`.env.*`、`!.env.example`。
- 应用启动时显式加载根 `.env`，且不覆盖进程已有环境变量。秘密值解析优先级固定为：进程环境变量 → `.env` → 未配置。
- `.env` 只保存 API Key、Access Token 等秘密值，例如 `UI_VISUAL_MODEL_API_KEY`、`FIGMA_ACCESS_TOKEN`；工具路径、模型名称、Base URL 和流程参数不迁入 `.env`。文件权限设为 `0600`。
- `runtime.yaml` 中删除真实 `api_key`/`token` 值，改为非密钥引用字段，例如 `api_key_env: UI_VISUAL_MODEL_API_KEY`、`token_env: FIGMA_ACCESS_TOKEN`。
- AgentAdapter 保留读取 Platform Agent 配置并构造 Agent 调用的能力；只通过 `SecretResolver` 按环境变量名取得密钥，不把密钥放入 YAML、Prompt、日志或任务 JSON。
- 配置 API 继续保存非密钥 Agent/Platform 配置到 `runtime.yaml`；读取时只返回 `configured: true/false` 和 secret source，不返回真实密钥。
- 为保持现有配置页能力，非空密钥更新由 `SecretResolver` 原子写入 `.env`，空值表示保留原值；当同名进程环境变量已存在时，API 不覆盖它，并明确返回只读来源。
- 提供一次性迁移工具：只把旧 `runtime.yaml` 中的 API Key/Token 写入 `.env`，随后清空 YAML 中对应真实值并写入 env 引用；不得移动或改写其他 Agent、工具和流程配置。
- 上传使用流式分块写入；设置单文件大小、允许扩展名/MIME、总配额和过期清理策略。
- 临时文件先写 `.part`，校验完成后原子改名。

**新增测试**：

- 进程环境变量覆盖 `.env`，非密钥配置仍来自 `runtime.yaml`。
- 迁移前后 Agent provider、model、base URL、参数、工具路径和流程默认值完全一致。
- 一次性迁移只移动 API Key/Token，且迁移过程和日志不输出秘密值。
- 空密钥更新保留旧值；进程环境来源的密钥不能被配置 API 覆盖。
- 响应和日志不出现密钥。
- 超限、伪造扩展名、未知类型上传失败。
- 中断上传不留下正式文件。
- `git ls-files` 不包含 `.env`；受跟踪的 `runtime.yaml` 不包含任何真实秘密值。

**验证**：

```bash
git grep -nE '(api_key|token):[[:space:]]+[^<[:space:]]' -- \
  ':!*.example.*' ':!docs/**'
git check-ignore .env
git ls-files .env
```

最后一条不得输出任何路径。再通过配置 API 分别修改非密钥模型配置和测试密钥，确认前者只修改 `runtime.yaml`，后者只修改被忽略的 `.env`，响应中只出现“已配置”。

**回滚**：一个兼容版本内仍可读取旧 YAML 密钥字段但禁止继续写入，并在启动时给出迁移提示；非密钥配置读写行为保持不变。

## 步骤 4：建立单一安装源与绿色质量门

**目标**：让任何开发者能在干净环境复现安装和验证。

**改动范围**：

- 选择并统一 Python 版本。建议以当前 lock 为准固定 `>=3.13,<3.15`，并在 3.13/3.14 上实际验证；README、pyproject、CI 保持一致。
- 根 `pyproject.toml` 成为唯一手工维护的 Python 依赖源。
- 增加 `dev` 组：测试 runner、TestClient 依赖、`jsonschema`、静态检查工具。
- 修正 AutoTestAgent 的包路径：采用 uv workspace/path dependency，或明确保持子进程运行而不宣称根包包含 `AutoTest`。二选一，不保留失效的 setuptools 配置。
- 删除或自动生成 `requirements.txt`/后端 requirements，避免三份手工漂移。
- 前端增加 `test`、`typecheck`、`lint` 脚本。
- 修复 3 个后端导入错误和 3 个前端失败测试。
- 新增最小 CI：后端离线测试、前端测试、类型检查、构建。

**验证**：

```bash
uv sync --all-groups
uv run --directory Platform/backend python -m unittest discover -s tests -p 'test_*.py'
npm --prefix Platform/frontend ci
npm --prefix Platform/frontend test
npm --prefix Platform/frontend run typecheck
npm --prefix Platform/frontend run build
```

全部退出码为 0；README 的命令从空环境逐条可执行。

**回滚**：依赖变更和测试修复分两个提交；若依赖方案不成立，可回滚 workspace 配置而保留绿色测试脚本。

## 步骤 5：建立一任务一目录与安全 JSON 持久化

**目标**：继续使用“一任务一个 JSON”，同时消除覆盖损坏、实例串扰和执行产出散落的问题。本轮不引入 SQLite。

**任务目录约定**：

```text
Platform/backend/data/tasks/<task-id>/
├── task.json                       # 任务、节点状态、revision、输入输出路径
├── task.log                        # 任务级日志
├── workspace/                      # 任务独占的中间工作目录
├── nodes/
│   └── <node-id>/
│       ├── prompt.md               # YAML 渲染后的最终 Prompt（Agent 节点）
│       ├── stdout.log
│       ├── stderr.log
│       ├── events.jsonl            # Skill 结构化过程事件
│       ├── result.json             # 节点执行结果
│       ├── outputs/                # YAML 声明的节点输出
│       └── gates/
│           ├── quick-check.json
│           └── model-check.json
├── reports/                        # 面向用户的最终报告
└── tmp/                            # 可清理临时文件
```

任务输入可以引用用户选择的外部工程，但所有中间文件、节点输出、Prompt、日志、门禁结果和最终报告必须进入任务目录。不得继续写入多个无统一归属的历史输出目录。

**改动范围**：

- 把 `PipelineService` 的 `_tasks`、进程表、缓冲、订阅者和队列改为实例属性。
- 创建任务时先创建独占任务目录，再写入首版 `task.json`。
- 为每个 `task_id` 建立异步锁或串行 writer。
- `task.json` 采用“同目录临时文件 → flush/fsync → `os.replace`”。
- payload 保留 `schema_version` 和单调递增 `revision`，不增加 Workflow/Skill 版本快照或 digest。
- 加载损坏 JSON 时记录错误并移动到 quarantine，不再静默消失。
- 重启发现 `running` 时改为 `interrupted`；不得根据场景名称推断为完成。
- 迁移旧任务时只调整目录和读取兼容，不引入第二种持久化事实源。

**新增测试**：

- 两个 Service 实例状态隔离。
- 并发写同一任务最终 revision 最大且 JSON 完整。
- 写入中断后旧文件仍可读取。
- 损坏文件可诊断、可隔离。
- 每个新任务只在自己的目录中写执行产出。
- 重启中的任务不会被自动标为完成。

**验证**：

```bash
uv run --directory Platform/backend python -m unittest discover \
  -s tests -p 'test_task_*persistence*.py'
```

**回滚**：保留旧 JSON schema 和旧任务目录读取兼容；新任务始终使用新目录。

## 步骤 6：引入 TaskSupervisor 和优雅关闭

**目标**：统一管理当前进程内的 asyncio Task 和子进程生命周期，不扩展远程任务恢复、资源租约或人工暂停能力。

**改动范围**：

- 新增 `TaskSupervisor`，唯一负责 create/cancel/wait/collect error。
- 所有后台任务登记 `task_id`、节点 ID、名称、创建时间和 owner。
- FastAPI shutdown 按顺序执行：停止接收新任务 → 标记 interrupted → 取消后台任务 → 终止进程组 → 写回 task.json。
- 给 `completed`、`failed`、`cancelled`、`timed_out`、`killed`、`shutdown_interrupted` 定义稳定状态映射。
- 项目分析、Agent 执行和 Command 执行逐个迁移到 Supervisor。
- 本阶段不实现跨重启 attach、不实现设备/端口 ResourceManager。

**明确产物**：

- `TaskSupervisor` 的 `submit`、`cancel`、`wait`、`shutdown` 和只读查询接口。
- `ManagedTask`/`RuntimeHandle`，只保存当前进程句柄，不写入 task.json。
- 可注入的假进程和假 Agent，稳定测试 SIGTERM、超时、异常和强杀。

**新增测试**：

- 正常关闭无遗留 asyncio Task。
- 父子进程树都被终止。
- shutdown 超时会升级强杀并写回 interrupted。
- 后台异常被收集，不产生 “Task exception was never retrieved”。

**回滚**：先包装现有调用点，逐个迁移；不一次性删除旧接口。

## 步骤 7：应用工厂、AgentExecutor 与 CommandRunner

**目标**：切断 `from main import ...` 和全局单例，建立两类节点共用的执行边界。

**改动范围**：

- 新增 `create_app(settings, container)`；`main.py` 只读取配置、装配容器和导出 app。
- `ApplicationContainer` 显式持有 ScenarioCatalog、WorkflowEngine、FileTaskRepository、TaskSupervisor、AgentExecutor、CommandRunner 和 AgentAdapterRegistry。
- 路由只通过 FastAPI dependency 获取应用服务，不直接 import `main` 或调用私有持久化方法。
- `AgentExecutor` 只负责选择 AgentAdapter、调用 Agent、收集标准结果和接入 Supervisor。
- AgentAdapter 负责 Agent 命令、任务级权限、Skill/MCP 注入、非密钥模型参数适配、通过 SecretResolver 获取密钥、结构化输出解析和能力声明。
- `CommandRunner` 执行 YAML 中声明的命令行。由于流程只来自受信任的本地 YAML，本轮不限制 executable、参数或 Shell 表达式。
- HDC、MCP、Skill 加载、Git、Figma、DevEco 等独立能力整理为公共工具库，可由 Skill 调用，也可由 Command 节点调用。
- 本阶段只支持本地可等待的 Agent 执行，不设计远程异步 Job attach。

**统一节点结果**：

```python
@dataclass(frozen=True)
class NodeRunResult:
    status: NodeStatus
    started_at: datetime
    finished_at: datetime
    exit_code: int | None
    output_paths: Mapping[str, str]
    error: str | None
```

`NodeRunResult` 只表达执行事实；节点状态和下游启动仍由 WorkflowEngine 决定。

**新增测试**：

- 同一进程创建两个 app，配置、任务目录和 AgentAdapter 不互相污染。
- 路由导入不创建目录、进程或 Agent。
- 所有 AgentAdapter 通过成功、失败、超时、取消、Skill/MCP 注入契约测试。
- CommandRunner 的 stdout、stderr、退出码、超时和取消可稳定复现。

**回滚**：保留 `main.app = create_app(...)` 和旧 Facade；执行实现可逐个委托回旧方法。

## 步骤 8：建立 FileTaskRepository 与 RuntimeRegistry

**目标**：在继续使用每任务一个 JSON 的前提下，分离可恢复任务事实和当前进程句柄。

**改动范围**：

- `FileTaskRepository` 是 task.json 的唯一读写入口。
- `TaskRuntimeRegistry` 只保存 asyncio Task、Popen、stdout ring buffer 和 WS/SSE 订阅者。
- 路由、WorkflowEngine、AgentExecutor 和 CommandRunner 不直接读写 task.json。
- 每次节点状态变化通过 Repository 更新 revision，并原子覆盖 task.json。
- 启动时扫描任务目录加载 task.json；损坏任务进入 quarantine。
- 本轮不双写 SQLite、不迁移 SQLite、不建立 EventStore。

**数据归属**：

| 数据 | 唯一 owner | 存储位置 |
| --- | --- | --- |
| 任务/节点状态、输入输出路径、revision | FileTaskRepository | task.json |
| 节点 Prompt、结果、门禁、结构化过程记录 | TaskDirectory | nodes/<node-id>/ |
| asyncio Task、Popen、内存日志缓冲、订阅者 | RuntimeRegistry | 当前进程内存 |
| 外部源工程和目标工程路径 | task.json 输入字段 | 用户指定位置 |

**新增测试**：

- Repository 并发 revision 冲突不会导致旧状态覆盖新状态。
- RuntimeRegistry 内容不会被写入 task.json。
- 删除或重启一个 Service 实例不会污染另一个实例。
- 旧任务 JSON 仍可列举、读取和删除。

**回滚**：Repository 可继续委托旧 JSON 方法；不涉及数据库回滚。

## 步骤 9：建立静态 YAML 声明式流程引擎

**目标**：新增流程只增加一个 YAML；业务知识和 Agent 内部操作进入 Skill，平台不再为 KMP、D2C、评测等场景增加专用 Workflow 类。

### 9A：拆分并统一加载场景 YAML

- 将 736 行 `scenarios.yaml` 拆为 `config/scenarios/<group>/<scenario>.yaml`。
- 根 `scenarios.yaml` 只作为静态 includes 入口。
- 新增 `ScenarioCatalog`，统一加载、校验重复 ID、查询和分组。
- 不保留运行时动态流程；删除或下线 `mixed`、`custom-orchestrate` 等动态编排入口。
- 新增流程必须提交 YAML 文件并通过校验。
- 后续可增加“预定义节点 + YAML 引用节点”的复用机制，本轮先允许节点直接写在流程 YAML 中。

### 9B：定义两类节点和 WorkflowCompiler

```yaml
nodes:
  - id: analyze
    type: agent
    agent:
      adapter: opencode
      skill: android-project-analyst-team

  - id: final-check
    type: command
    command: "./scripts/final-check.sh ${nodes.analyze.outputs.report}"
```

- 节点类型只有 `agent` 和 `command`。
- WorkflowCompiler 校验节点 ID、依赖、输入引用、上下游类型兼容、输出路径和 DAG；这里不要求尚未执行的上游输出文件已经存在。
- 保留用户选择部分节点的能力。任务创建前校验流程级输入和选中子图的依赖闭包；如果从子图中排除了某个上游节点，则其下游输入必须由已有文件或流程输入补齐。
- 每个节点真正启动前再次解析运行时输入；路径不存在、类型不满足或上游输出未通过门禁时，只阻止该节点及其下游，不调用 Agent/Command。无依赖的其他有效分支可继续执行。
- 节点状态至少区分 `pending`、`ready`、`running`、`succeeded`、`failed`、`blocked`、`skipped`、`cancelled`：输入前置条件失败记为 blocked，上游失败导致未执行记为 skipped，执行或门禁失败才记为 failed。
- AgentAdapter 保持现有能力差异，由 Adapter 声明 Skill、MCP、多模态等能力；选择的 Agent 不满足节点要求时编译失败。
- 不引入运行时 Workflow 类、WorkflowFactory 或按业务场景注册实现。

### 9C：YAML 输入、输出与 Prompt 构造

每个节点直接声明输入和输出，不增加 Artifact/ArtifactRef 抽象：

```yaml
- id: migrate
  type: agent
  inputs:
    project:
      path: "${workflow.inputs.android_project}"
      type: directory
    contract:
      path: "${nodes.analyze.outputs.contract}"
      type: json
  outputs:
    report:
      path: "nodes/migrate/outputs/migration-report.json"
      type: json
      required: true
  prompt: |
    使用已加载的 Skill 完成迁移。
    输入工程：${inputs.project}
    迁移契约：${inputs.contract}
    输出报告必须写入：${outputs.report}
```

- WorkflowEngine 在每个节点启动前解析实际输入；缺失、类型错误、路径越界或引用的上游节点未成功时直接阻止该节点启动。
- Prompt 由 YAML 模板、已解析输入路径、输出路径和 Skill 上下文构造，并写入节点目录的 prompt.md。
- Agent 依赖模型能力理解 Prompt 并执行，Platform 不再为具体场景拼接 Prompt。
- 每个节点只能写入 YAML 声明的任务目录输出位置；外部目标工程写入仍以任务输入授权路径为准。

### 9D：节点门禁

每个节点完成后执行门禁；门禁不通过时节点失败，下游节点不得启动。

```yaml
gates:
  quick:
    - type: file_exists
      path: "${outputs.report}"
    - type: json_valid
      path: "${outputs.report}"
  model:
    enabled: true
    model: "${workflow.gate_model}"
    prompt: |
      检查 ${outputs.report} 是否满足以下要求：
      - 包含明确结论
      - 包含可验证证据
```

- 每个节点都有内置执行门禁：Agent 必须返回成功，Command 必须正常结束；有 required 输出时自动增加输出存在性门禁。
- 快速门禁第一阶段支持文件存在、目录存在、glob 命中、非空文件和 JSON 可解析。
- 模型门禁可选，用独立 Agent 调用检查输出内容。
- quick gate 和 model gate 结果分别写入节点 gates 目录。
- 只有内置执行门禁、required 输出门禁、YAML quick gate 和可选 model gate 全部通过，节点才进入 succeeded。
- Skill 内部的 build/fix/retry 不展开为 Workflow 节点；Workflow 只根据最终输出和门禁结果判断成功。

### 9E：Skill 结构化过程事件

- Skill 通过统一 JSON 事件格式输出 phase、message、round、progress 和相关文件。
- AgentAdapter 解析结构化事件，追加写入 `nodes/<node-id>/events.jsonl`。
- 无法解析的普通输出继续写 stdout.log，不影响执行。
- 前端可以回放 events.jsonl 展示节点内部进度，但本轮不建立统一 EventBus/EventStore。

示例：

```json
{"type":"progress","phase":"build","round":2,"message":"修复 JSX 编译错误","progress":65}
```

### 9F：迁移现有流程并删除场景特判

- 先迁移单 Skill 场景，再迁移多 Agent 节点场景，最后迁移包含 Command 和模型门禁的场景。
- 无 Skill 的隐式节点必须补充 Skill 或明确 Command。
- 将 `_build_*_prompt` 的业务内容迁入 YAML/Skill。
- 将 `scenario_id`、`node.id`、`execution_mode` 业务分支移出 PipelineService。
- 将节点产出路径和要求迁入 YAML，路由不再按节点 ID 推断文件。
- `PipelineService` 最终缩为兼容 Facade，委托 ScenarioCatalog、WorkflowEngine、Repository、AgentExecutor 和 CommandRunner。

**验收标准**：

- 使用已有 AgentAdapter 和公共工具新增流程时，只增加一个 YAML 文件。
- 新流程不修改 Router、WorkflowEngine、Repository、AgentExecutor 或既有流程。
- 输入不满足的选中节点不会启动 Agent/Command，其下游被跳过，独立有效分支不受影响。
- 每个节点都有独立 Prompt/命令日志、输出目录、结构化过程记录和门禁结果。
- 现有公开 API 除明确移除的动态编排能力外保持兼容。

**回滚**：按场景逐个切换到新 Engine；未迁移场景暂时委托旧 PipelineService。

## 步骤 10：升级前端测试并形成“80% 通用 + 20% 特殊”界面

**目标**：用 YAML 元数据驱动大多数流程界面，同时为设备、Figma、特征树等确有特殊交互的场景保留显式扩展点。

**执行顺序**：

1. 引入 Vitest + Vue Test Utils（或当前团队统一的等价工具）。
2. 把 6 个 `.mjs` 源码字符串测试逐个改为组件、composable 或纯函数行为测试。
3. 先修复当前 3 个失败测试，明确是实现回归还是过期断言。
4. 从 `PipelineRunView` 依次抽取：
   - `useTaskLifecycle`
   - `useNodeOutputs`
   - `useTaskLogs`
   - `useNodeEvents`
   - `NodeOutputBrowser`
   - `NodeGatePanel`
   - `TaskHeaderActions`
   - `TaskWorkspace`
5. 建立通用流程表单：根据流程 YAML 的 `inputs`、类型、required 和 `ui` 提示渲染文本、路径、选择器等通用控件。
6. 建立通用执行页：根据节点、依赖、状态、输出、门禁和 events.jsonl 展示流程图和执行过程。
7. 只为无法被通用字段表达的交互注册特殊组件，例如设备选择、Figma 节点选择、功能清单树；特殊组件通过稳定 key 显式映射，不把业务判断写进通用视图。
8. 每次只抽一个 composable 或组件，不改行为；最后再做 Element Plus 按需导入和 manualChunks。

**边界**：

- 通用表单覆盖目标为约 80%，特殊组件约 20%；这不是强制比例，而是防止两种退化：为所有场景做专页，或为了“全通用”制造复杂表单 DSL。
- 前端不解释 Skill 业务事件，只按结构化字段展示；未知事件保留原始 JSON。
- 本轮沿用现有 REST/WS/SSE 推送方式，不引入 EventBus/EventStore。

**验证**：

- 用户行为测试覆盖：加载任务、输入校验、状态更新、取消、切换节点、预览输出、查看门禁、回放 Skill 事件和 WebSocket 断线恢复。
- 至少选择一个纯通用流程和一个特殊组件流程做端到端测试。
- 新增仅含通用输入的流程时，前端生产代码变化为 0。
- 视觉无变化可用关键页面截图对比。
- 首包目标：入口 JS gzip < 250 kB，单路由 chunk gzip < 100 kB；先看量化趋势，不为达数字牺牲可维护性。

**回滚**：旧视图作为容器保留，抽出的组件可逐个内联回去。

## 步骤 11：统一 Skill 加载与公共工具归位

**目标**：让 Skill 作为业务能力的唯一承载方式，并把不依赖场景的能力集中为公共工具；本轮不做 Skill/工具版本固定、digest 或任务依赖快照。

**改动范围**：

- 建立统一 `SkillManager`，负责扫描、按名称解析、加载和向 AgentAdapter 提供 Skill。
- AgentAdapter 只处理不同 Agent 的任务权限、Skill/MCP 注入、模型参数映射和密钥引用解析，不解释 Skill 的业务内容。
- HDC、MCP client、Git、Figma、DevEco、文件处理等无场景依赖能力进入公共工具库。
- Skill 可调用公共工具；Command 节点也可直接调用仓库脚本或外部命令。
- 合并重复的 Skill 参考资料，多个 Skill 引用同一 canonical knowledge 目录，避免仓库持续膨胀。
- 不建立 Skill manifest 版本锁、SHA-256 锁定、运行时下载协议或每任务 Skill 快照。
- 不直接重写 Git 历史；历史瘦身如确有需要，作为独立运维事项评估。

**验证**：

- 同一个 Skill 可被所有声明相应 capability 的 AgentAdapter 加载。
- 缺失 Skill 或 Adapter 不支持所需能力时，流程在启动前失败，不创建运行中节点。
- SkillManager、公共工具和 Adapter 均不包含 scenario ID、node ID 或 KMP/D2C 等流程分支。
- 两份重复知识资料合并后，引用它们的 Skill 行为不变。

**回滚**：SkillManager 先包装现有加载方法，逐个迁移；公共工具按调用点迁移，不批量删除旧入口。

## 步骤 12：许可证、版本与发布文档闭环

**目标**：让发布物、代码和文档表达同一个事实，不把本阶段明确排除的 Skill/工具锁定重新引入发布门。

**改动范围**：

- 确定根许可证；为第三方 Skill、AutoTestAgent、JAR、字体和模板建立 NOTICE。
- 建立应用自身的单一版本源，由构建过程注入前端和 FastAPI。
- README 只保留经自动化 smoke test 验证的安装命令。
- 能力矩阵从 `ScenarioCatalog` 加载的静态 YAML 生成或校验，禁止手工宣称未实现能力。
- 发布检查包括：许可证、secret scan、依赖锁文件、离线测试和构建；不要求 Skill/工具 digest 或任务依赖快照。

**验证**：

- API `/health`、前端 About、包元数据、release tag 版本一致。
- README clean-install smoke test 通过。
- 根 LICENSE 和 NOTICE 覆盖全部分发资产。
- 能力矩阵与实际可加载的流程 YAML 一致。

**回滚**：版本注入与文档生成可独立回滚；已确认的第三方归属信息不得删除。

## 3. 本轮明确不做与待规划事项

### 3.1 明确不做

- 不保留运行时动态流程；新增流程必须新增并提交 YAML 文件。
- 不为任务保存 Workflow、Skill、工具版本、digest 或依赖快照。
- 不引入 Artifact/ArtifactRef/ArtifactStore；节点输入输出路径和类型直接由 YAML 声明。
- 不把每任务 JSON 迁移到 SQLite；继续使用一任务一个 `task.json`。
- 不限制 Command 节点命令；信任本地仓库中的静态 YAML，风险由代码评审和本机权限边界承担。
- 不为每类 Agent 设计业务 Executor；只有一个 AgentExecutor，差异由 AgentAdapter 处理。
- 不把 Agent 内部 build/fix/retry 循环拆成流程节点；这类业务过程属于 Skill。
- 不建立 Skill/工具版本锁定、运行时动态插件发现或热加载协议。
- 不把 Agent API Key、Token 等秘密值写入 runtime.yaml、流程 YAML、Prompt、日志或任务 JSON；非密钥 Agent 配置继续保留。

### 3.2 暂时不做，记录为待规划事项

| 待规划能力 | 当前处理 | 未来触发条件 |
| --- | --- | --- |
| 设备、端口和独占资源租约 | 仅保留现有调用方式，不建立 ResourceManager | 并发任务出现稳定的资源冲突 |
| 运行中人工输入、审批和暂停 | 节点只能运行、成功、失败、取消 | 出现必须人工确认后继续的真实流程 |
| 统一 EventBus/EventStore | 继续写 task.json、日志和节点 events.jsonl | 多消费者、跨任务查询或审计需求出现 |
| 远程/异步 Agent Job attach 与跨重启恢复 | 仅支持本地可等待进程，重启标记 interrupted | 接入不能同步等待的远程 Agent |
| 可复用预定义节点 | 当前节点完整写在流程 YAML 中 | YAML 重复达到可量化阈值后再引入引用 |

这些事项不预留空接口或万能字段；触发条件出现后单独写 ADR，避免今天为未知需求支付持续维护成本。

## 4. 四条长期不变量

1. **YAML 只负责流程编排**：描述节点、依赖、输入输出、Prompt 和门禁，不负责进程管理、Agent 协议或场景实现代码。
2. **Skill 负责业务能力**：特殊知识、操作方法以及 Agent 内部的 build/fix/retry 循环进入 Skill，不进入 WorkflowEngine。
3. **Adapter 只适配 Agent**：处理 Agent 命令、任务权限、Skill/MCP 注入、模型参数映射、密钥引用解析、事件解析和能力声明，不出现 scenario/node 业务分支。
4. **平台公共层不认识具体流程**：FileTaskRepository、TaskDirectory、TaskSupervisor、WorkflowEngine、SkillManager 和公共工具均不得依赖 KMP、D2C、测试等具体场景。

代码评审只要发现违反上述任一条，就应视为架构回退，而不是“临时兼容”。

## 5. 明确产物总清单

| 类别 | 必须交付的产物 |
| --- | --- |
| 架构决策 | 单机可信本地边界 ADR；静态流程和两类节点 ADR；本轮不做事项清单 |
| 配置与密钥 | 保留的非密钥 runtime.yaml、根 `.env.example`、`.gitignore` 规则、SecretResolver、仅迁移 API Key/Token 的工具和配置来源查询 API |
| YAML 契约 | workflow JSON Schema；输入、输出、Prompt、依赖、gate、Agent capability 和 `ui` 字段说明；合法/非法示例 |
| 流程配置 | 拆分后的 `config/scenarios/**/*.yaml`；根 includes 文件；现有场景迁移映射表 |
| 编排核心 | ScenarioCatalog、WorkflowCompiler、WorkflowEngine；节点状态机；选中子图与两阶段输入校验 |
| 执行核心 | AgentExecutor、AgentAdapterRegistry、CommandRunner、统一 NodeRunResult |
| Agent 适配 | 各 AgentAdapter；任务权限和 Skill/MCP 注入；非密钥模型参数适配；SecretResolver 接入；capability 声明；结构化事件解析 |
| Skill 与工具 | SkillManager；HDC/MCP/Git/Figma/DevEco/文件公共工具；重复知识资料归并 |
| 任务与运行时 | FileTaskRepository、TaskDirectoryService、TaskRuntimeRegistry、TaskSupervisor；一任务一目录迁移 |
| 过程记录 | prompt.md、stdout/stderr.log、events.jsonl、result.json、outputs、quick/model gate 结果和 reports |
| 前端通用层 | YAML 通用表单、通用节点执行页、NodeOutputBrowser、NodeGatePanel、Skill 事件时间线 |
| 前端扩展层 | 特殊组件注册表；设备、Figma、特征树等首批特殊组件 |
| 兼容迁移 | PipelineService 兼容 Facade；旧任务 JSON/目录兼容读；动态编排 API 下线说明 |
| 测试 | YAML 编译、部分节点选择、两阶段输入校验、两类执行器、Adapter capability、门禁、事件、原子 JSON、关停和前端行为测试 |
| 文档 | 新增流程指南、Skill 编写/事件协议指南、AgentAdapter 接入指南、任务目录排障指南 |

明确不属于本轮交付的内容包括 SQLite、Artifact 抽象、EventBus/EventStore、ResourceManager、人工暂停/输入、远程 Agent attach、Skill/工具版本快照和动态流程编辑器。

## 6. 可选分支：如果未来必须多人/云端化

不要在上述单机应用中直接增加邮箱/手机号登录。多人平台至少需要单独设计：

- 用户、组织、角色与项目授权；
- 每个任务的隔离执行器和最小文件系统权限；
- 不允许服务器读取任意主机路径；
- 密钥托管与租户隔离；
- 对象存储中的产物与审计日志；
- 队列、worker lease、幂等任务和分布式取消；
- 限额、计费、防滥用和网络出口策略。

这是一条新的产品架构路线，不能作为后续小步骤偷渡进当前渐进重构。

## 7. 建议里程碑

| 里程碑 | 包含步骤 | 退出条件 |
| --- | --- | --- |
| M1 安全可用 | 0～3 | 本地边界明确，路径、跨域、密钥、上传风险关闭 |
| M2 可重复开发 | 4 | clean install 与全部离线门绿色 |
| M3 可靠运行 | 5～6 | 原子状态、正确重启语义、优雅关闭 |
| M4 可演进底座 | 7～8 | app factory、显式依赖、事实/运行时分离 |
| M5 声明式流程 | 9～10 | 两类节点、YAML 输入输出/门禁、80% 通用界面 |
| M6 能力归位与发布 | 11～12 | Skill 统一加载、公共工具归位、许可证和版本闭环 |

不建议给 M5 设“必须把某文件降到 N 行”的伪目标。正确指标是：新增复用现有能力的流程时只增加一个 YAML；修改某个 Skill 或 AgentAdapter 时，不修改其他流程和公共编排核心。

## 8. 第一轮建议排期

首轮只执行步骤 0～4，不触碰大规模模块拆分：

| 周次 | 工作 | 可交付结果 |
| --- | --- | --- |
| 第 1 周 | 步骤 0、1、2 | 产品边界 ADR、路径安全、loopback/CORS/本地会话保护 |
| 第 2 周 | 步骤 3、4 | 密钥隔离、上传限制、统一依赖和绿色 CI |

完成后重新度量：

- 安全回归测试是否覆盖全部高权限入口；
- clean install 是否真正通过；
- 后端与前端离线测试是否 100% 绿色；
- 是否仍有工作区密钥文件被 Git 跟踪；
- 是否出现正常用户流程回归。

只有这些指标全部通过，才开始步骤 5 的状态可靠性改造。
