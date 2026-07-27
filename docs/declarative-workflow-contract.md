# 声明式工作流契约

本契约定义 `Platform/backend/config/scenarios/**/*.yaml` 中 `scenario.pipeline`
的稳定格式。机器可读版本位于
`Platform/backend/config/workflow.schema.json`，运行时由 `WorkflowCompiler`
执行引用、DAG、路径、类型和 Adapter 能力等语义校验。

## 不变量

- 流程只能包含 `agent` 和 `command` 两类节点。
- YAML 只描述编排；业务知识及节点内部重试归 Skill，Agent 差异归 Adapter。
- 新增静态流程只新增一个场景 YAML，不修改 Router、WorkflowEngine 或执行器。
- 输出路径必须是任务目录内的静态相对路径，不允许运行时引用或路径逃逸。
- 节点输入可引用 `${workflow.inputs.<name>}` 或已声明依赖祖先的
  `${nodes.<node-id>.outputs.<name>}`。
- Prompt/Command 中使用 `${inputs.<name>}`、`${outputs.<name>}`；
  `${workflow.inputs.<name>}` 可用于传入已声明流程输入。
- 未通过执行门禁、required 输出门禁、quick gate 或可选 model gate 的节点
  不会进入 `succeeded`，其下游不会启动。

## 流程输入

每个流程输入声明 `type`、`required`、可选 `default` 和 `ui`。支持类型：
`any`、`path`、`file`、`directory`、`json`、`text`、`glob`。

`ui` 仅是展示元数据，不改变运行时语义：

```yaml
inputs:
  source_project:
    type: directory
    required: true
    ui:
      label: 源工程
      component: path-picker
      placeholder: 选择已有工程目录
```

通用组件使用稳定的 `component` key；无法用通用控件表达的设备、Figma 节点、
功能树等交互，才由前端特殊组件注册表显式映射。

## 节点输入与输出

```yaml
nodes:
  - id: analyze
    name: 分析
    type: agent
    depends_on: []
    inputs:
      project:
        path: ${workflow.inputs.source_project}
        type: directory
        required: true
    outputs:
      report:
        path: nodes/analyze/outputs/report.json
        type: json
        required: true
    agent:
      adapter: ${workflow.inputs.agent_adapter}
      skill: android-project-analyst-team
      requires: [skill, structured_events]
    prompt: |
      分析 ${inputs.project}，将结果写入 ${outputs.report}。
    gates:
      quick:
        - type: json_valid
          path: ${outputs.report}
      model:
        enabled: false
```

节点输入支持与流程输入相同的类型。节点输出支持 `file`、`directory`、`json`
和 `text`。运行时在节点启动前验证真实输入；缺失或类型错误时该节点为
`blocked`，依赖它的节点为 `skipped`，独立有效分支继续执行。

## Command 节点

```yaml
  - id: summarize
    name: 汇总
    type: command
    depends_on: [analyze]
    inputs:
      analysis:
        path: ${nodes.analyze.outputs.report}
        type: json
        required: true
    outputs:
      result:
        path: nodes/summarize/outputs/result.json
        type: json
        required: true
    command: >-
      "${workflow.inputs.python_executable}" summarize.py
      "${inputs.analysis}" "${outputs.result}"
    gates:
      quick:
        - type: json_valid
          path: ${outputs.result}
      model:
        enabled: false
```

Command 来自受代码评审保护的仓库静态 YAML。它与 Agent 节点一样受
TaskSupervisor 取消、超时、日志、输出范围和门禁约束。

## 门禁与过程记录

quick gate 支持：

- `file_exists`
- `directory_exists`
- `glob`
- `non_empty_file`
- `json_valid`

每个节点目录至少保留 `prompt.md` 或 `command.sh`、`stdout.log`、
`stderr.log`、`events.jsonl`、`outputs/` 以及 `gates/` 下的前置条件、
执行、quick 和 model 结果。无法解析为结构化事件的输出只进入 stdout。

## 非法反例

以下配置必须在执行前失败：

```yaml
nodes:
  - id: migrate
    name: 非法迁移
    type: agent
    depends_on: []
    outputs:
      report:
        path: ../../outside.json
        type: json
        required: true
    agent:
      adapter: opencode
    prompt: 写入 ${outputs.report}
```

原因是输出逃逸任务目录。其他拒绝条件包括：重复/非法节点 ID、未知或循环
依赖、引用非祖先节点输出、未声明引用、缺失 Skill、Adapter 能力不足、
动态 `custom` 流程、第三种节点类型和不受支持的 gate。
