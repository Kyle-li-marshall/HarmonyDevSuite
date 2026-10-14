# 增量绑定协议

新任务使用 `incremental_decisions_v2`，输出的源码绑定以原始前置成立为条件。历史任务的协议和报告保持原样；旧部分终态需使用新任务复用源码，不能直接修改旧决策。

所有命令使用清单 `cli` 前缀，任务 ID 使用 `task_id`。程序先准备材料，再启动绑定会话；首包就绪不代表绑定完成。绑定期间通过 `advance` 对缺口继续检索，不调用底层 `evidence create/next/submit/expand`。底层协议仍用于独立源码任务和后续专业 Agent。

## 输入与上下文

`request.json` 固定本条用例的全部要求。测试点 ID 沿用原始值，其他要求为 `step-N`、`expected-N`（标量为 `expected`）、`precondition-N`。若与原测试点 ID 冲突，准备阶段会拒绝，不能合并两个要求。

使用 `<cli> a2h context <task_id> --section <名称>` 查看材料。完整视图继续持久化到 `current.json`、`views/`，模型通过以下入口读取，不整读或自行解析大型文件：

| section | 内容与选项 |
| --- | --- |
| `overview` | 当前版本、计划状态、缺口计数、是否可验收 |
| `case`、`requirements` | 原始用例、全部要求的原文与 ID，必须完整读取 |
| `requirement --requirement <ID>` | 单项全部判断、引用、锚点、候选和缺口 |
| `sources [--requirement <ID>]` | 全例或单项的持久化源码目录，不包含正文 |
| `source --evidence <ID>` | 单个持久化片段，含文件、UID、行号和源码；可加 `--start-line N --max-lines N` 或 `--find <字面文本>` |
| `changes` | 相对上一决策版本变化的子断言、锚点、新候选及当前缺口 |
| `navigation` | 当前包保存的检索命中、关系图与候选关联，不是业务支持结论 |
| `pending` | 完整缺口、未验证环境假设、补查队列、续读位置及待恢复操作 |
| `advance-schema`、`finish-schema`、`bindings-schema` | 提交及锚点结构 |

响应中 `content` 是该节文本，外层 `revision` 用于提交。每次返回的实际 UTF-8 JSON 不超过 12 KiB；`next` 非空表示还有内容，其中 `task_id/section/revision/offset/content_digest` 分别对应位置参数及 `--section/--revision/--offset/--digest`，其余选择条件保持原样。例如：

```bash
<cli> a2h context <task_id> --section source --evidence <ID>
<cli> a2h context <task_id> --section source --evidence <ID> --revision <next.revision> --offset <next.offset> --digest <next.content_digest>
```

偏移按文本字符计数，直接使用返回值，不自行估算。每页拼接后得到完整选定内容，长行也可续读。续读版本保持不变；若摘要不匹配，从该节首屏重新开始。历史版本只用于读取，提交仍用最新版本。指定行范围时 `next_start_line` 表示该持久化窗口剩余范围；窗口元数据 `next` 指向尚未取回的仓库源码，通过 `advance` 定向补读，不能混淆两种续读。字面查找只检查本片段的选定行，未命中不能证明整个仓库没有实现。

候选关联不代表源码已经支持该要求，支持状态只能由模型在完整语义判断后提交。

## 补查与决策

第一轮为每个原始要求声明子断言，包括尚未取到源码的部分，完成前置条件分类后在同一 `advance` 中设置 `lock_plan: true`。程序拒绝漏项的计划。已有断言原文和分类固定，之后可以追加遗漏的源码断言。以下只展示某次增量，不是完整的首轮覆盖计划。

通过 `context --section advance-schema` 查看结构，写增量文件，再执行：

```bash
<cli> a2h advance <task_id> --file <运行目录>/delta-01.json
```

示例中的 ID、行号与源码字段需取自本任务实际上下文：

```json
{
  "schema": "lrta.a2h-advance/v1",
  "request_id": "round-01",
  "expected_revision": 0,
  "updates": [
    {
      "requirement_id": "TG-BIND-001/TP-1",
      "parts": [
        {
          "part_id": "action",
          "description": "原始断言中的完整动作要求",
          "status": "supported",
          "scope": "source",
          "reason": "已读取入口与实际实现",
          "citations": [
            {
              "aspect": "action",
              "claim": "入口调用对应动作实现",
              "evidence_id": "evidence:实际片段ID",
              "start_line": 100,
              "end_line": 106
            }
          ],
          "depends_on": ["precondition-0"]
        }
      ]
    }
  ],
  "explorations": [
    {
      "requirement_id": "TG-BIND-001/TP-2",
      "reason": "缺少状态更新后的 UI 回调",
      "exploration": {
        "queries": [{"purpose": "observation", "query": "didLoadPinnedMessages"}],
        "reads": [{"uid": "实际UID", "start_line": 220, "max_lines": 80}],
        "seeds": []
      }
    }
  ]
}
```

`parts` 是按 `part_id` 合并的增量：不提交的旧项保留，可追加遗漏源码断言；既有描述和分类不可改写。状态为 `supported/missing_source/missing_precondition/external_boundary/needs_recheck`。`supported` 必须有引用，边界和缺口必须说明原因。`needs_recheck` 仍保存原引用与锚点，但不具备完成资格；恢复判断时仅提交该部分。依赖的同一断言仅从缺口或待复核转为有支持，且描述、分类、环境条件与依赖不变时，不要求已支持的消费者重判；增加断言、改变依赖或撤销支持仍会触发受影响部分复核。

提交后 CLI 只返回版本、`ready/gap_count/invalidated_count` 与队列计数，完整结果仍在操作日志。接着按需查看 `changes`、`requirement` 或 `pending`。读到有支持的判断就保存，可与本轮补查一并提交，避免最终一次性提交全部判断。仅在确实没有新判断或续取队列时使用空 `updates`，程序不为了减少轮数强迫提交未证实结论。

前置中的环境假设示例：

```json
{
  "part_id": "fixture-messages",
  "description": "原始前置中规定的关键词消息及其会话分布",
  "scope": "environment",
  "status": "external_boundary",
  "reason": "具体消息由测试准备，代码按关键词和会话使用这些数据",
  "citations": [],
  "depends_on": [],
  "environment": {
    "owner": "测试数据准备",
    "verification": "运行前核对目标及对照会话的消息内容和数量",
    "source_relation": "搜索请求使用输入关键词和当前 dialog_id；数据存在性由准备阶段检查"
  }
}
```

该结构只能出现在 `/preconditions/` 要求内。权限判断、模式、过滤条件和业务实现保持 `scope: source`，不能因此豁免源码支持。环境假设固定后不能增加或改写；报告使用 `runtime_status: not_verified`，不接受模型自行宣称环境验证成功。底层证据包仍保留 `external_boundary`，不伪造为源码支持。

`depends_on` 使用原始要求 ID，只用于真实前提，程序在提交前检查完整图并原子拒绝依赖环。同一实现的多处覆盖复用引用即可。需要移除错误依赖时，提交新的完整 `depends_on` 和非空 `dependency_correction_reason`；变化记录在 `dependency_corrections`。断言、引用要求与原始分母保持不变。

对测试点在已读到真实实现时补充 `anchor`，字段为 `source_file/source_section/raw_identifier/confidence/calibration_notes/call_chain`；具体结构通过 `context --section bindings-schema` 查看。步骤、预期、前置只填判断与引用，不填锚点。

一次可以提交多个要求。程序每个上下文包最多组合 4 个查询、20 个定向读取、8 个图种子；剩余请求完整留在队列。不同图参数分包。继续取包用新 ID 与最新版本提交 `updates: []`、`explorations: []`。这是工作集分包，不是断言或补查请求的总量截断。

每个引用只填 `aspect/claim/evidence_id/start_line/end_line`，无需复写 `quote`。程序验证本任务的源码归属、行范围并提取原文；大段引用应缩到能支撑断言的准确范围。锚点路径和调用链行号必须落在本测试点的引用中。

## 完成

通过 `context --section finish-schema` 查看结构，执行：

```bash
<cli> a2h finish <task_id> --file <运行目录>/finish-01.json
```

```json
{
  "schema": "lrta.a2h-finish/v1",
  "request_id": "finish-01",
  "expected_revision": 3,
  "updates": [],
  "allow_partial": false
}
```

只有计划已锁定、全部原始测试点及步骤/预期/应用前置有支持、锚点为高置信度、环境假设明确登记且没有待复核或补查事项，才有 `completion.ready: true`。`finish` 的 `updates` 必须为空；最后变化先用 `advance` 保存。程序不能证明模型是否识别了自然语言中的所有隐含断言，报告区分结构/引用检查、条件成立时的源码覆盖与独立语义核验。

完整绑定模式中 `allow_partial: true` 也不能关闭未完成任务。诊断模式须由使用者在 `prepare` 或 `batch` 开始时显式传入 `--allow-partial`，策略写入受保护的运行输入；诊断结果仍如实标记部分完成。不得为了计时、上下文预算或排队提早宣称 100%。

模型会话正常返回而未完成时，控制器保留同一用例槽并继续会话，各次会话都核对实际 Skill 和用户选择的权限模式。连续 `max_no_progress_rounds` 次会话没有新增判断、有效源码或锚点进展时保存 `bindings.checkpoint.json`、`checkpoint.json`，标记未达标，等待显式 `run --resume`。仅改说明或递增决策版本不算进展；该停止条件不把缺口转成完成。

可用 `<cli> a2h status <task_id>` 查看可分页的完整缺口，与 `context --section pending` 相同，无模型调用。已有部分终态用 `prepare --reuse-task <旧任务ID> --id <新任务ID>` 建立新任务，重新校验源码；旧判断仅在 `prior-decisions.json` 供参考，不能继承完成标签或依赖。

`finish` 写入规范决策、程序生成的草稿与证据导出。控制器待本次会话成功退出并核对 Skill 调用及请求的权限模式后，调用原始 A2H 台账脚本生成最终报告。程序检查不启动额外模型核验。
