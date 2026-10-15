# 源码分析协议

此协议是本仓库的源码分析流程。A2H 或当前主会话提出源码核验项，LargeRepoTestAgent 返回可追溯源码片段和关系候选，本层不执行绑定和修复。使用已安装的 `lrta` 或运行清单给出的绝对 CLI 前缀，`--config` 放在子命令之前；JSON 字段保留英文，说明和判断理由使用中文。

协议中的 `evidence_id` 表示持久化源码片段的标识，`evidence_ids` 是这些标识的列表。源码片段及来源与模型写入的 `reason` 分开保存，后者是核验结论，不是原始源码。`requirements` 对应核验项；`evidence_package.json` 等文件共同组成源码分析结果包。中文术语调整不改变命令、字段或 schema。

## 创建请求

```bash
lrta --config configs/telegram.codesearch.example.yaml index status
lrta --config configs/telegram.codesearch.example.yaml backend status
lrta --config configs/telegram.codesearch.example.yaml evidence create --cases examples/telegram/pin_message_cases.json --case TG-PIN-001 --id tg-analysis-01
lrta --config configs/telegram.codesearch.example.yaml evidence next tg-analysis-01
```

请求固定用例语义、前置条件、查询提示和核验项，不包含绑定或修复结果。`source_ref` 指向原始用例字段，`purpose` 说明本项查询用途。`required` 为真的事项不能被反馈为不适用。每次最多 100 个核验项；如果请求和导航元数据本身超过上下文预算，工具报错，需要调用方明确拆分任务，不能自动删除测试要求。

```json
{
  "schema": "lrta.evidence-request/v1",
  "id": "PIN-001",
  "title": "置顶消息后更新置顶栏",
  "domain": "chat",
  "preconditions": ["消息属于当前打开的会话"],
  "query_hints": ["pinMessage", "didLoadPinnedMessages"],
  "requirements": [
    {
      "id": "observation",
      "description": "确认事件接收后的会话过滤及置顶栏更新",
      "source_ref": "/expected_results/0",
      "purpose": "observation",
      "required": true
    }
  ]
}
```

已有标准用例可使用 `evidence create --cases <文件> --case <用例ID> --id <任务ID>`。转换保留测试点、步骤和用例级预期，不会改写原文件。测试点和用例级预期为必需项；步骤默认需要解释，可在确认其仅为操作前提时说明不适用，不能静默忽略。

## 读取与反馈

`evidence next` 返回上下文交付 ID、快照、修订号、租约截止时间、请求路径、上下文路径和响应路径。交付 ID 标识本轮上下文，租约截止时间是本轮响应的有效提交期限。读取 request 和 context 后，只向 `response_path` 写入一个反馈 JSON，再调用 `evidence submit <任务ID> --file <响应文件>`。

反馈只更新本任务已有核验项，源码片段 ID 必须来自本任务已经持久化的源码。工具会拒绝本任务未保存的片段引用、过期交付、不同内容的重复提交以及状态仍有未解决项却声明覆盖充分的结果。完全相同的已接受反馈可幂等重试。

```json
{
  "schema": "lrta.evidence-feedback/v1",
  "task_id": "tg-analysis-01",
  "delivery_id": "delivery-实际交付ID",
  "outcome": "expand",
  "updates": [
    {
      "requirement_id": "observation",
      "status": "missing_source",
      "evidence_ids": [],
      "reason": "尚未取得事件接收后的会话过滤分支"
    }
  ],
  "exploration": {
    "queries": [
      {"purpose": "observation", "query": "didReceivedNotification didLoadPinnedMessages dialog_id"}
    ],
    "graph": {"depth": 2, "direction": "both", "kinds": ["calls", "handles"]}
  }
}
```

上面的 ID 只是格式示例，不能直接提交。`outcome` 为 `expand` 时，至少提供查询、读取窗口或图种子之一；可附带拒绝的候选和图方向。每轮最多 4 个查询、20 个读取请求、8 个种子，实际源码交付受单轮预算限制，未交付的请求保留到后续轮次。`reads` 使用 `uid`，可包含 `start_line`、`start_column`、`max_lines`、`mode`。`mode: block` 为默认值，选择完整相关语句块；按 `next` 游标续读时使用 `mode: lines`，避免再次回到前一语句块。

`graph` 支持 `depth`（0..6）、`max_nodes`（1..500）、`max_edges`（1..1000）、`fanout`（1..100）；这些是单次查询预算，达到边界后可按 `frontier` 重新选择种子继续查询。路径压缩使用同一深度。明确文件与行号时可用 `locate <相对路径> --line <行号>`，明确方法名时增加 `--name`，避免同名候选混淆。

核验项状态包括 `supported`、`missing_source`、`missing_precondition`、`external_boundary` 和 `not_applicable`。`supported` 表示模型判断已有源码支持，必须引用持久化源码片段并说明理由；候选关系本身不能替代源码。`not_applicable` 只接受非必需项。结束分析时提交 `sufficient` 或 `partial`，`exploration` 必须为空对象。`sufficient` 表示模型提交的覆盖充分状态；工具验证字段和引用一致性，不自动确认理由是否符合源码，也不表示运行测试通过。

每个 update 可附带 `checks`。每项包含 `aspect`（condition/object/action/state/result/link）、`claim`、`evidence_id`、`start_line`、`end_line` 和 `quote`。只记录当前核验项实际需要的方面，不强制所有方面都出现。启用 `require_source_checks` 后，supported 必须有 checks；工具核验原文摘录和行范围，调用方仍需判断摘录是否完整支持原始测试点，不能把格式通过当成语义通过。

绑定发现新缺口后，使用 `evidence expand <任务ID> --file <文件>`。请求字段为 `requirement_ids`、`reason`、`exploration`；对应 JSON Schema 由 `schema evidence-expansion` 输出。只重新打开指定核验项并保存补查请求，下一步仍是 `evidence next`。它会使旧交付失效，保留旧反馈及源码记录，不修改原始用例。

已有源码片段通过 `evidence read <任务ID> --id <源码片段ID>` 读取。不指定 ID 时只返回片段目录，不返回全部正文。独立 `search`、`graph` 和 `read` 是定位工具；要将其结果用在反馈中，需通过 `expand` 纳入当前任务。检索范围、后端回退、未展开的图节点和延迟读取均保留在上下文或本地 navigation 记录中。

## 检查点与恢复

```mermaid
flowchart LR
    A["固定请求与快照"] --> B["next：提供预算内的上下文"]
    B --> C["submit：校验并保存反馈"]
    C --> D["检查点：状态、未解决项、源码片段与图摘要"]
    D --> E["会话中断或压缩"]
    E --> F["restore：核对持久化状态"]
    F --> G["仍有待查项：继续 next"]
    F --> H["按 ID 恢复历史正文并换发交付"]
    G --> B
    H --> C
```

`evidence checkpoint` 显式写检查点；成功创建、采集、反馈和状态切换也会自动保存。`restore` 只验证并恢复已提交状态，不回滚、不混入其他任务。如果尚有未执行的补充检索，会返回 `next: evidence next`，不会把上一轮旧上下文冒充新查询结果。暂停状态保持暂停，需要 `resume`。

`evidence restore <任务ID> --evidence <ID>` 可重复提供 ID，数量受源码窗口上限约束。重新交付的是持久化历史正文，返回 `live_source_revalidated: false`；新源码读取仍要校验当前文件哈希。恢复后的交付 ID 与租约更新，旧未提交响应失效。

预算区分生成上下文估算和重复交付估算，均采用 JSON UTF-8 字节数除以 3。实际模型 usage 无法从 CLI 推断，字段明确标为不可用。任务请求元数据、Skill、宿主提示和导出文件不在包预算内；它们不能无条件全部塞入模型上下文。连续没有新增源码片段且未解决核验项时停止扩大检索范围，必要时提交部分分析结果。

## 后端、导出与失败

配置 `graph_mode: on_demand` 后，查询只访问固定索引；`index verify` 才是显式全仓新鲜度检查。固定快照不保证当前工作区没有新增文件。`search --all-shards` 可扩大原生文本搜索范围，codesearch 的 top-k 与后过滤仍不代表穷尽检索。

codesearch 建库命令先生成受控副本，然后绑定本地清单、受控 Git 提交、后端 `meta.json` 及已安装补丁的身份。MCP 能力由 `tools/list` 返回，检索调用 `bm25`，关系调用 `context`。`backend status` 显示已服务的索引与能力；当前没有启用语义向量检索。本地固定发行包已修复小模块线程终止崩溃和调用边源节点 ID 不一致，多模块和增量回归已通过，但真实大仓库仍需验证。首次业务验证优先使用单仓完整构建。出现 `backend_runtime_changed` 时重建后端索引并新建任务，不修改旧绑定或检查点以绕过检查。

`backend_not_built`、`backend_snapshot_mismatch` 或 `task_backend_changed` 表示后端没有建立或与任务不一致，不允许静默换库。只有配置明确允许才回退本地搜索，且保留失败原因。`stale_index` 表示来源或实现已变化；`checkpoint_mismatch` 或 `artifact_changed` 表示持久化内容不一致，不手工改 JSON 来绕过检查。

`evidence export` 支持未完成或部分任务，始终保留真实状态。导出的 `evidence_package.json` 包含仓库、快照、核验项覆盖、解析范围、后端及预算；`source_evidence.json` 保存源码正文和来源；`local_graph.json` 保存任务节点及候选边。完整 navigation 留在任务目录供审计。调用方不能只看到导出文件存在就认为核验项均已获得源码支持，也不应一次加载全部正文。

源码、用例输入和 A2H 保持不变。最终测试点到源码的绑定、历史缺陷判定与修复由 A2H 进行；本层的 `semantic_correctness_verified`、`runtime_behavior_verified` 默认均为假。
