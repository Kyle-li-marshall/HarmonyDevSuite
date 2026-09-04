# E2E 测试执行结果审查设计

## 目标

在“测试执行 E2E 测试”流程中，将 `D:/autotest-result-reviewer-refactor-v2-architecture` 的单用例结果审查能力合并到 `SubAgents/AutoTestAgent-master`。审查默认开启，可由流程输入关闭；每个 PASS、FAIL、UNKNOWN 原始结果都必须生成独立审查记录。审查结果不能覆盖 AutoTest 原始 `status` 和 `reason`，前端直接展示执行失败原因，并提供审查报告和证据入口。

## 边界与架构

- 继续使用现有静态 `e2e-test-execution` YAML、`case-exec` Agent 和 `AutoTestAgent-master/batch.py`，不新增 Workflow、Executor、节点类型或场景分支。
- 审查器运行时放在 `SubAgents/AutoTestAgent-master/AutoTest/result_reviewer/`，保留外部项目来源说明；批量协调器读取 `task_results.jsonl`，逐用例调用审查器，写入 `review/` 产物。
- 审查状态以报告目录中的 `review-status.json`、`review-summary.json` 和 Markdown 报告为事实来源；进程内状态仅用于当前执行展示。
- 平台通过现有任务报告接口读取审查字段，并通过已有任务 artifact 安全路径机制提供 JSON、Markdown 和证据包访问。
- API Key 只能通过环境变量/秘密解析传入 AutoTest 子进程，不能写入报告目录。

## 数据流

```text
AutoTest cases
  → task_results.jsonl + summary.json
  → result_reviewer.review_batch
  → review/review-status.json
  → review/review-summary.json + test-result-review-report.md
  → review/evidence-packages/<uuid>.json
  → backend report DTO
  → TestReportDialog
```

UNKNOWN 用例保留 UNKNOWN 审查记录并跳过 LLM；PASS、FAIL 用例独立调用 `run_full_review`，单用例失败转为 `review_signal=llm_failure`，不丢失原始结果。

## UI 与接口契约

新增 workflow 输入 `enable_result_review: boolean`，默认 `true`，提交 `false` 时关闭审查。报告 case DTO 保留原始字段，并补充 `original_status`、`original_reason`、`review_status`、`review_reason`、`review_signal`、`display_reason` 和审查产物相对路径。`display_reason` 优先级为原始非空失败原因、审查根因 observation、审查错误；PASS 显示执行通过，UNKNOWN 显示无法确定执行结果。

## 非目标

- 不改变原始测试执行判定。
- 不做跨用例 cascade，不把审查展开为平台 DAG 节点。
- 不复制外部项目的缓存、测试数据、评估产物或不必要的 CLI。
