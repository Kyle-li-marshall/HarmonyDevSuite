# 检索与绑定批次

Python 调度最多四个独立 Claude Code 会话，每个处理完整用例；完成一条后立即补位。默认要求所有原始测试点和源码要求齐全，没有待复核项或未解决缺口，才接受完整结果。

## 配置与启动

准备自己的配置，字段见 [配置说明](../configs/README.md)。通用模板开启来源核验与统计，不设置累计补查轮数或 Token 硬上限；无进展控制仍保留检查点。模板中的源码路径必须按使用者项目修改。

```bash
# 从源码开始建库，每批只建立一次共享 LRTA 索引与 CodeSearch 库。
lrta --config configs/my-repo.local.yaml a2h batch \
  --cases /path/to/manual-cases.json --id binding-001 --rebuild

# 复用已匹配的库，使用新批次 ID。
lrta --config configs/my-repo.local.yaml a2h batch \
  --cases /path/to/manual-cases.json --id binding-002 --concurrency 4
```

`--claude`、`--model`、`--settings`、`--permission-mode` 覆盖对应宿主配置。默认使用 `claude` 和宿主的模型设置，权限为 `default`。非交互运行需要用户在宿主设置中授权所需工具；需要全权限时显式传入 `--permission-mode bypassPermissions`。所有会话的实际权限必须与请求一致。

`--rebuild` 要求空运行目录，且不配置外部 `codesearch_index`，不会删除旧产物。省略该选项时核对来源与后端身份；实际不兼容仍拒绝复用。仅绑定实现更新时，可用 `index reuse --revision <建库时的LRTA提交>` 证明索引解释未变化。该命令需要可核对的本地 Git 基线；没有已有索引时直接建库。

## 增量处理

1. 程序创建任务并准备首批源码，不调用模型。
2. 宿主调用绑定适配和 A2H 原始 Skill，声明全量覆盖计划并锁定。
3. `a2h context` 按要求和片段分页提供材料、变化和缺口；单次实际返回不超过 12 KiB，完整内容可续取。
4. `a2h advance` 提交新增判断和批量补查。程序提取引文、保留已有证据与判断，不要求重复提交全部结果。
5. 原要求和依赖稳定且没有缺口时，`a2h finish` 接受空增量并执行完整性验收，控制器保存原生 A2H 台账及报告。

同一前置仅补足支持不会使已支持项失效；新增断言、改变真实依赖或撤销支持仍使受影响项待复核。完整状态持续保存，源码候选和图连通本身不构成语义支持。详情见 [增量协议](../.claude/skills/a2h-case-binding/references/incremental_binding.md)。

## 并发与恢复

四并发由程序调度，不通过模型或子 Agent 分配任务。每条用例有独立的插件、状态和日志。CodeSearch 对短期检索客户端串行访问，模型等待期间不持有该锁；不宣称同库多进程四读已经验收。

单条失败保留报告，其他用例继续。Ctrl+C 停止补位并终止宿主进程组。未完成时保留原始分母与缺口，可显式恢复：

```bash
lrta --config configs/my-repo.local.yaml a2h run <任务ID> --resume
```

模型正常退出但任务仍有进展时继续处理同一用例；连续无新增进展则保存检查点，不伪造完整结果。仅显式 `--allow-partial` 开启诊断模式。原批次报告保留当时的成绩，单任务恢复不倒改历史批次计时。

## 报告

主报告为 `<runtime_dir>/a2h-batches/<批次ID>/report.json`。

| 字段 | 口径 |
| --- | --- |
| `build_seconds` | 共享建库或索引检查，只记录一次 |
| `cases[].queue_seconds` | 等待用例槽的时间 |
| `cases[].initial_retrieval_seconds` | 首批材料准备时间 |
| `cases[].binding_with_gap_retrieval_seconds` | 首包就绪后，模型绑定、定向补查与程序验收 |
| `cases[].retrieval_binding_seconds` | 获得槽后整条用例的处理时间 |
| `binding_wall_seconds`、`e2e_seconds` | 批次实际经过时间，不相加重叠的单例耗时 |
| `host_configuration` | 请求的启动器、模型及权限模式，不含认证内容 |
| `point_counts`、`all_points_complete` | 原始测试点下的完整、部分、受阻、未绑定计数 |

独立任务另存实际权限、成功 Skill、会话历史、恢复次数和可观测工具/API 计时。API 与工具区间可能重叠；缺失数据保持未知。Token 按会话和消息去重，完整会话 usage 用于补足消息缺失字段。统计不额外请求模型。

本报告只涵盖检索绑定流程。源码完整绑定不等于独立语义正确性或设备执行验证。
