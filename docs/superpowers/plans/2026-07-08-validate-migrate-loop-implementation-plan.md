# Validate 到 Migrate 回环实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**目标:** 在保持现有 `incremental-migrate -> validate` 两个独立节点不变的前提下，让 validate 发现 UI/逻辑错生、漏生后，后端自动回调 `incremental-migrate` 的 fix mode，再重新 validate。

**架构:** 新增一个后端小服务承载 `validation_gap_report.json` 解析、确定性检查、fix request 生成和回环决策；`PipelineService` 只负责按决策重新执行现有节点。前端不新增 `code-validation-loop` 节点，只在 `incremental-migrate` 和 `validate` 上展示轮次与历史。

**Tech Stack:** Python 3.12、FastAPI 后端、Pydantic、unittest、Vue 3、TypeScript、Element Plus。

## 全局约束

- 不新增或重命名可见 pipeline 节点，仍然是 `incremental-migrate -> validate`。
- 回环最多 3 轮，默认写入 `max_rounds = 3`。
- 每轮产物写入 `<artifact_root>/loops/migrate-validate/round-<n>/`。
- validate 必须产出 `validation_gap_report.json`，后端只基于结构化产物和确定性检查决策是否回环。
- migrate fix mode 只能修 `validation_gap_report.json.blockingIssues` 指定问题，不扩大 `scope_binding.json` 范围。
- 现有 HAP packaging gate 保持强制。

---

## 实际产物与判定流

这个回环不能依赖“agent 说自己验证过”。后端必须按实际生成的文件判断修复还是进入下一个 phase。

### Phase 1: 源码事实和迁移契约产物

`diff-analyze` 必须生成这些作为后续对比的 source of truth：

```text
<artifact_root>/spec/prd.md
<artifact_root>/spec/design.md
<artifact_root>/spec/verification.md
<artifact_root>/spec/migration-plan.md
<artifact_root>/nodes/phase1/ui_tree.json
<artifact_root>/nodes/phase1/ui_parity_matrix.json
<artifact_root>/nodes/phase1/resource_parity_matrix.json
<artifact_root>/nodes/phase1/logic_behavior_contract.json
<artifact_root>/nodes/phase1/source_analysis_report.md
```

每个文件的用途：

- `prd.md`: 记录选中功能的用户能力、业务目标、验收口径，判断“功能有没有漏”。
- `design.md`: 记录页面结构、交互、状态、导航、数据展示设计，判断“UI/交互有没有错生”。
- `verification.md`: 记录应该如何验证每个功能点，给 validate 和测试生成节点使用。
- `migration-plan.md`: 记录迁移范围、目标模块、分步实现计划，判断后续实现有没有偏离范围。
- `ui_tree.json`: 结构化 UI 树，包含组件、层级、资源引用、状态绑定。
- `ui_parity_matrix.json`: UI parity 项，逐项描述 Android 源证据、目标实现预期、验收要求。
- `resource_parity_matrix.json`: drawable/color/style/dimen/string 等资源迁移矩阵。
- `logic_behavior_contract.json`: 逻辑行为契约，包含触发条件、分支、输入输出、副作用、错误处理、异步/生命周期。

缺任何必需文件时，后端不能进入“已通过”。如果 validate 阶段发现缺失，要生成 `missing_contract` blocker 并回到可修复节点；如果源证据本身缺失，则标 `BLOCKED`。

### Phase 2: 迁移实现产物

`incremental-migrate` 必须生成这些用于说明“实际实现了什么”：

```text
<artifact_root>/nodes/phase2/logic_fill_status.json
<artifact_root>/nodes/phase2/resource_fill_status.json
<artifact_root>/nodes/phase2/post_visual_logic_fill_report.md
<artifact_root>/nodes/phase2-migration/migration-report.md
```

其中：

- `logic_fill_status.json` 必须列出每个 selected leaf 的逻辑状态：`COMPLETE`、`PARTIAL`、`BLOCKED`。
- `resource_fill_status.json` 必须列出 required 资源是否已迁移、替换、缺失或 blocked。
- `migration-report.md` 必须列出目标文件、改动摘要、剩余 gap。

如果 report 宣称完成，但目标文件不存在，或目标代码仍是 `StubRepository`、`emptyList()`、默认数据、未处理 `TODO`，后端将其转成 `placeholder_data` 或 `report_target_mismatch` blocker。

### Phase 3: validate 对比产物

`validate` 必须读取 Phase 1 + Phase 2 + 目标代码实际树，产出：

```text
<artifact_root>/loops/migrate-validate/round-<n>/validation_gap_report.json
<artifact_root>/loops/migrate-validate/round-<n>/validation_report.json
```

`validation_gap_report.json` 是唯一回环决策入口：

- `PASSED`: 所有必需契约项都有实现证据，后端确定性检查也通过，进入 `test-design`。
- `NEEDS_MIGRATION_FIX`: 存在 UI/逻辑/资源/placeholder/report mismatch，可由 migrate fix mode 修复，回到 `incremental-migrate`。
- `BLOCKED`: 缺源证据、缺环境、缺 DevEco/hvigor/签名等，停止等待用户或环境修复。
- `FAILED`: 编译/验证失败且不是迁移代码可修复问题，停止。

后端判定顺序固定为：

```text
读取 Phase 1 必需产物
读取 Phase 2 实现产物
读取 validate 的 validation_gap_report.json
执行后端确定性检查
  -> 如果有 blocker: rerun migrate 或 fail/block
  -> 如果无 blocker 且 verdict = PASSED: 进入下一 phase
```

## 文件结构

- Create: `Platform/backend/services/migrate_validate_loop.py`
  - 负责 schema、report 读写、确定性 blocker 检查、fix request 生成、决策枚举。
- Modify: `Platform/backend/services/pipeline_service.py`
  - 在 E2E 执行路径里识别 `incremental-migrate -> validate` 回环，并按决策 rerun 这两个现有节点。
- Modify: `Platform/backend/services/agent_runner.py`
  - 为 validate 增加 `validation_gap_report.json` 输出契约；为 migrate 增加 fix-mode prompt 注入。
- Modify: `Platform/backend/routes/tasks.py`
  - artifact 收集加入 `loops/migrate-validate/round-*` 下的 gap/fix/report 文件。
- Modify: `Platform/frontend/src/types/index.ts`
  - 增加 validate/migrate 回环 WebSocket 消息和轮次历史类型。
- Modify: `Platform/frontend/src/composables/usePipelineStream.ts`
  - 接收回环轮次事件，维护 `migrateValidateRounds`。
- Modify: `Platform/frontend/src/components/PipelineFlow.vue`
  - 在现有两个节点上展示 `R当前/最大`，不新增容器节点。
- Modify: `Platform/frontend/src/views/PipelineRunView.vue`
  - 节点详情中展示共享的回环历史、gap/fix artifact 链接。
- Test: `Platform/backend/tests/test_migrate_validate_loop.py`
  - 覆盖 parser、决策、fix request、确定性 blocker。
- Test: `Platform/backend/tests/test_pipeline_migrate_validate_loop.py`
  - 覆盖后端 rerun 控制。

## Task 1: 后端 Schema、Parser 和确定性检查

**Files:**
- Create: `Platform/backend/services/migrate_validate_loop.py`
- Test: `Platform/backend/tests/test_migrate_validate_loop.py`

**Interfaces:**
- Produces: `ValidationGapReport`, `ValidationGapIssue`, `MigrationFixRequest`, `MigrateValidateLoopService`.
- Produces: `MigrateValidateLoopService.round_root(artifact_root: Path, round_num: int) -> Path`
- Produces: `MigrateValidateLoopService.load_gap_report(round_root: Path) -> ValidationGapReport`
- Produces: `MigrateValidateLoopService.decide(report: ValidationGapReport, round_num: int, max_rounds: int) -> LoopDecision`
- Produces: `MigrateValidateLoopService.write_fix_request(report: ValidationGapReport, next_round_root: Path) -> Path`
- Produces: `MigrateValidateLoopService.required_phase_artifact_blockers(artifact_root: Path) -> list[ValidationGapIssue]`
- Produces: `MigrateValidateLoopService.deterministic_blockers(task: TaskExecution, artifact_root: Path, report: ValidationGapReport) -> list[ValidationGapIssue]`

- [ ] **Step 1: 写 schema 解析失败测试**

```python
def test_missing_gap_report_returns_missing_error(self):
    with tempfile.TemporaryDirectory() as tmp:
        service = MigrateValidateLoopService()
        with self.assertRaises(ValidationGapReportMissing):
            service.load_gap_report(Path(tmp))
```

Run: `cd Platform/backend && python -m unittest tests.test_migrate_validate_loop.MigrateValidateLoopServiceTests.test_missing_gap_report_returns_missing_error`
Expected: FAIL，提示 `MigrateValidateLoopService` 未定义。

- [ ] **Step 2: 写最小 schema 和异常类型**

```python
class ValidationGapReportMissing(FileNotFoundError):
    pass

class ValidationGapReportInvalid(ValueError):
    pass

class ValidationGapIssue(BaseModel):
    id: str
    type: str
    severity: str
    contractRef: str = ""
    sourceRef: str = ""
    targetRef: str = ""
    evidence: str = ""
    expected: str = ""
    actual: str = ""
    suggestedFixScope: list[str] = Field(default_factory=list)
    rerunRequired: list[str] = Field(default_factory=list)

class ValidationGapReport(BaseModel):
    schemaVersion: int = 1
    taskId: str = ""
    round: int = 1
    verdict: str
    scope: dict[str, Any] = Field(default_factory=dict)
    summary: dict[str, Any] = Field(default_factory=dict)
    blockingIssues: list[ValidationGapIssue] = Field(default_factory=list)
    acceptedDifferences: list[dict[str, Any]] = Field(default_factory=list)
    artifactRefs: dict[str, str] = Field(default_factory=dict)
```

- [ ] **Step 3: 实现 `load_gap_report`**

```python
def load_gap_report(self, round_root: Path) -> ValidationGapReport:
    path = round_root / "validation_gap_report.json"
    if not path.is_file():
        raise ValidationGapReportMissing(str(path))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return ValidationGapReport.model_validate(data)
    except Exception as exc:
        raise ValidationGapReportInvalid(f"{path}: {exc}") from exc
```

- [ ] **Step 4: 增加决策测试**

```python
def test_needs_fix_before_max_round_reruns_migrate(self):
    report = ValidationGapReport(verdict="NEEDS_MIGRATION_FIX", blockingIssues=[
        ValidationGapIssue(id="UI-001", type="ui_mismatch", severity="blocker")
    ])
    decision = MigrateValidateLoopService().decide(report, round_num=1, max_rounds=3)
    self.assertEqual("rerun_migrate", decision.action)
```

Run: `cd Platform/backend && python -m unittest tests.test_migrate_validate_loop`
Expected: FAIL 到实现 `decide` 后 PASS。

- [ ] **Step 5: 实现 Phase 1/Phase 2 必需产物检查**

实现固定清单：

```python
REQUIRED_PHASE_ARTIFACTS = {
    "phase1_prd": ["spec/prd.md"],
    "phase1_design": ["spec/design.md"],
    "phase1_verification": ["spec/verification.md"],
    "phase1_migration_plan": ["spec/migration-plan.md"],
    "phase1_ui_tree": ["nodes/phase1/ui_tree.json"],
    "phase1_ui_parity_matrix": ["nodes/phase1/ui_parity_matrix.json"],
    "phase1_resource_parity_matrix": ["nodes/phase1/resource_parity_matrix.json"],
    "phase1_logic_behavior_contract": ["nodes/phase1/logic_behavior_contract.json"],
    "phase2_logic_fill_status": ["nodes/phase2/logic_fill_status.json"],
    "phase2_resource_fill_status": ["nodes/phase2/resource_fill_status.json"],
    "phase2_post_visual_logic_fill_report": ["nodes/phase2/post_visual_logic_fill_report.md"],
}
```

测试：

```python
def test_missing_phase_contracts_become_blockers(self):
    with tempfile.TemporaryDirectory() as tmp:
        blockers = MigrateValidateLoopService().required_phase_artifact_blockers(Path(tmp))
    ids = {issue.id for issue in blockers}
    self.assertIn("missing-phase1-prd", ids)
    self.assertIn("missing-phase1-logic-behavior-contract", ids)
```

缺失项生成：

```python
ValidationGapIssue(
    id=f"missing-{group.replace('_', '-')}",
    type="missing_contract",
    severity="blocker",
    contractRef=group,
    evidence=f"Required artifact not found under {artifact_root}",
    rerunRequired=["diff-analyze", "validate"],
)
```

- [ ] **Step 6: 实现确定性 blocker 检查**

检查项：

```python
INCOMPLETE_CODE_PATTERNS = [
    r"\bStubRepository\b",
    r"\bemptyList\s*\(",
    r"\bTODO\s*\(",
    r"\bTODO\b",
]
```

规则：
- `artifactRefs.uiTree`、`artifactRefs.uiParityMatrix`、`artifactRefs.logicBehaviorContract` 指向的文件不存在时，生成 `missing_contract` blocker。
- `blockingIssues[*].targetRef` 指向 target 内文件但不存在时，生成 `report_target_mismatch` blocker。
- selected scope target `.kt` 文件命中 placeholder pattern 时，生成 `placeholder_data` blocker。
- `logic_fill_status.json.status != COMPLETE` 且没有 blocker/accepted difference 时，生成 `logic_incomplete` blocker。
- `resource_fill_status.json.missing_resources` 非空且没有 blocked/accepted difference 时，生成 `missing_resource` blocker。

- [ ] **Step 7: Task 1 验证**

Run: `cd Platform/backend && python -m unittest tests.test_migrate_validate_loop`
Expected: PASS。

Commit:

```bash
git add Platform/backend/services/migrate_validate_loop.py Platform/backend/tests/test_migrate_validate_loop.py
git commit -m "feat: add migrate validate loop report service"
```

## Task 2: 后端边级回环调度

**Files:**
- Modify: `Platform/backend/services/pipeline_service.py`
- Test: `Platform/backend/tests/test_pipeline_migrate_validate_loop.py`

**Interfaces:**
- Consumes: `MigrateValidateLoopService.decide(...)`
- Produces: `_run_migrate_validate_edge_loop(task_id: str, task: TaskExecution, migrate_node: PipelineNode, validate_node: PipelineNode, runner: AgentRunner, max_rounds: int) -> bool`
- Produces: WebSocket event `migrate_validate_round_changed`

- [ ] **Step 1: 写回环调度测试**

测试构造一个 fake service：

```python
class FakeRunner:
    def __init__(self):
        self.calls = []

    async def run_e2e(self, nodes, android_path, target_path, output_path, custom_prompt=None):
        self.calls.append([node.id for node in nodes])
        yield "__PID__:1:e2e"
        for node in nodes:
            yield f"__SKILL__:{node.skill or node.id}"
        yield "done"
```

断言：
- round 1 跑 `["incremental-migrate", "validate"]`
- validate report 为 `NEEDS_MIGRATION_FIX` 后，round 2 再跑 `["incremental-migrate", "validate"]`
- 第二轮 `PASSED` 后继续后续节点。

- [ ] **Step 2: 在 `_run_pipeline_e2e` 中识别边级 loop**

识别条件：

```python
migrate_node = next((n for n in nodes_to_execute if n.id == "incremental-migrate"), None)
validate_node = next((n for n in nodes_to_execute if self._is_validate_node(n)), None)
should_use_edge_loop = (
    task.scenario_id == "incremental-android-to-kmp"
    and migrate_node is not None
    and validate_node is not None
    and nodes_to_execute.index(migrate_node) < nodes_to_execute.index(validate_node)
)
```

- [ ] **Step 3: 抽出通用 agent 执行片段**

把当前 `async for line in runner.run_e2e(...)` 的 stdout 解析逻辑抽成内部 helper，避免复制两份 marker 处理逻辑：

```python
async def _run_agent_nodes_once(
    self,
    task_id: str,
    task: TaskExecution,
    runner: AgentRunner,
    nodes_to_execute: list[PipelineNode],
    prompt_override: str,
) -> None:
    ...
```

该 helper 继续支持：
- `__PID__`
- `__SKILL__`
- 自然语言节点 fallback
- stdout 广播
- active node complete

- [ ] **Step 4: 实现 `_run_migrate_validate_edge_loop`**

伪代码：

```python
for round_num in range(1, max_rounds + 1):
    await self._broadcast_ws(task_id, {
        "type": "migrate_validate_round_changed",
        "task_id": task_id,
        "round": round_num,
        "max_rounds": max_rounds,
        "node_ids": ["incremental-migrate", "validate"],
    })
    migrate_node.current_round = round_num
    validate_node.current_round = round_num
    await self._run_agent_nodes_once(task_id, task, runner, [migrate_node, validate_node], prompt_override)
    report = loop_service.load_gap_report(loop_service.round_root(artifact_root, round_num))
    report = loop_service.with_deterministic_blockers(task, artifact_root, report)
    decision = loop_service.decide(report, round_num, max_rounds)
    if decision.action == "continue":
        return True
    if decision.action == "fail":
        await self._complete_node(task_id, task, validate_node, NodeStatus.FAILED, decision.reason)
        task.status = TaskStatus.FAILED
        return False
    loop_service.write_fix_request(report, loop_service.round_root(artifact_root, round_num + 1))
    self._reset_node_for_resume(task_id, migrate_node)
    self._reset_node_for_resume(task_id, validate_node)
return False
```

- [ ] **Step 5: 保持 HAP gate 顺序**

在 edge loop 通过后，继续调用现有 `_enforce_harmony_hap_packaging_gate(task_id, task)`。如果 HAP gate 失败，仍按当前逻辑 fail validate 和 task。

- [ ] **Step 6: Task 2 验证**

Run: `cd Platform/backend && python -m unittest tests.test_pipeline_migrate_validate_loop tests.test_harmony_hap_gate`
Expected: PASS。

Commit:

```bash
git add Platform/backend/services/pipeline_service.py Platform/backend/tests/test_pipeline_migrate_validate_loop.py
git commit -m "feat: rerun migrate after validation gaps"
```

## Task 3: Agent Prompt 契约和 Fix Mode

**Files:**
- Modify: `Platform/backend/services/agent_runner.py`
- Test: `Platform/backend/tests/test_agent_runner_task_a2c.py`

**Interfaces:**
- Consumes: `loops/migrate-validate/round-<n>/migration_fix_request.json`
- Produces: prompt 文本包含 `VALIDATION GAP REPORT CONTRACT`
- Produces: prompt 文本包含 `MIGRATION FIX MODE`

- [ ] **Step 1: 写 prompt 测试**

```python
def test_validate_prompt_requires_gap_report(self):
    node = PipelineNode(id="validate", name="代码验证", skill="kmp-test-validator-team")
    prompt = AgentRunner("opencode").build_e2e_prompt(
        [node],
        "/tmp/android",
        "/tmp/target",
        "/tmp/out",
    )
    self.assertIn("validation_gap_report.json", prompt)
    self.assertIn("PASSED | NEEDS_MIGRATION_FIX | BLOCKED | FAILED", prompt)
```

- [ ] **Step 2: 给 validate 加 gap report 契约**

在 `KMP QUALITY GATES FROM ZPY FIXES` 后追加：

```text
VALIDATION GAP REPORT CONTRACT:
- Every validate run MUST write <artifact_root>/loops/migrate-validate/round-<round>/validation_gap_report.json.
- verdict MUST be one of PASSED, NEEDS_MIGRATION_FIX, BLOCKED, FAILED.
- If UI or logic parity is partial/missing/different, use NEEDS_MIGRATION_FIX with blockingIssues.
```

- [ ] **Step 3: 给 migrate 加 fix mode 契约**

当存在当前轮 `migration_fix_request.json` 时，在 prompt 中追加：

```text
MIGRATION FIX MODE:
- Read migration_fix_request.json before editing.
- Only address blockingIssues listed there.
- Do not expand scope beyond scope_binding.json.
- Write migration_fix_report.json with fixedIssues and unresolvedIssues.
```

- [ ] **Step 4: Task 3 验证**

Run: `cd Platform/backend && python -m unittest tests.test_agent_runner_task_a2c`
Expected: PASS。

Commit:

```bash
git add Platform/backend/services/agent_runner.py Platform/backend/tests/test_agent_runner_task_a2c.py
git commit -m "feat: add validate gap and migrate fix prompts"
```

## Task 4: Artifact 收集和 API 可见性

**Files:**
- Modify: `Platform/backend/routes/tasks.py`
- Test: `Platform/backend/tests/test_task_artifacts.py`

**Interfaces:**
- Produces: artifacts under node `validate` include `validation_gap_report.json`
- Produces: artifacts under node `incremental-migrate` include `migration_fix_request.json` and `migration_fix_report.json`

- [ ] **Step 1: 写 artifact 测试**

构造：

```text
test_pipeline_outputs/task-a/.a2c/kmp-migration/loops/migrate-validate/round-1/validation_gap_report.json
test_pipeline_outputs/task-a/.a2c/kmp-migration/loops/migrate-validate/round-2/migration_fix_request.json
test_pipeline_outputs/task-a/.a2c/kmp-migration/loops/migrate-validate/round-2/migration_fix_report.json
```

断言：
- `validate` artifacts 包含 round 1 gap report。
- `incremental-migrate` artifacts 包含 round 2 fix request/report。

- [ ] **Step 2: 增加 loop artifact 映射**

在 `_artifact_node_dirs(...)` 中加入：

```python
loop_root = private_kmp_root / "loops" / "migrate-validate"
return {
    "incremental-migrate": [(loop_root, "Migrate/validate loop artifact"), ...],
    "validate": [(loop_root, "Migrate/validate loop artifact"), ...],
}
```

如果直接暴露整个 loop root 太宽，则新增 `_collect_migrate_validate_loop_files(...)`，只收：
- `validation_gap_report.json`
- `validation_report.json`
- `migration_fix_request.json`
- `migration_fix_report.json`
- `*.log`

- [ ] **Step 3: Task 4 验证**

Run: `cd Platform/backend && python -m unittest tests.test_task_artifacts`
Expected: PASS。

Commit:

```bash
git add Platform/backend/routes/tasks.py Platform/backend/tests/test_task_artifacts.py
git commit -m "feat: expose migrate validate loop artifacts"
```

## Task 5: 前端轮次展示

**Files:**
- Modify: `Platform/frontend/src/types/index.ts`
- Modify: `Platform/frontend/src/composables/usePipelineStream.ts`
- Modify: `Platform/frontend/src/components/PipelineFlow.vue`
- Modify: `Platform/frontend/src/views/PipelineRunView.vue`

**Interfaces:**
- Consumes: WebSocket message `migrate_validate_round_changed`
- Produces: `migrateValidateRounds: Ref<Record<string, { round: number; max_rounds: number }>>`
- Produces: existing `incremental-migrate` and `validate` nodes display `R<round>/<max_rounds>`

- [ ] **Step 1: 扩展类型**

在 `WsMessage` 增加：

```ts
node_ids?: string[]
```

- [ ] **Step 2: 接收 WebSocket 事件**

在 `usePipelineStream.ts` 增加：

```ts
const migrateValidateRounds = ref<Record<string, { round: number; max_rounds: number }>>({})

if (msg.type === 'migrate_validate_round_changed' && msg.node_ids) {
  for (const id of msg.node_ids) {
    migrateValidateRounds.value[id] = {
      round: msg.round || 1,
      max_rounds: msg.max_rounds || 3,
    }
  }
}
```

return 中导出 `migrateValidateRounds`。

- [ ] **Step 3: PipelineFlow 展示轮次**

新增 prop：

```ts
migrateValidateRounds: Record<string, { round: number; max_rounds: number }>
```

节点状态处显示：

```vue
<span v-if="migrateValidateRounds[item.node.id]">
  R{{ migrateValidateRounds[item.node.id].round }}/{{ migrateValidateRounds[item.node.id].max_rounds }}
</span>
```

- [ ] **Step 4: PipelineRunView 传参**

将 `migrateValidateRounds` 传给 `PipelineFlow`，并在右侧节点详情加一个简单的“验证回环”区块。第一版只展示当前轮次和 artifact 入口，不单独画新时间轴。

- [ ] **Step 5: 前端验证**

Run: `cd Platform/frontend && npm run build`
Expected: PASS。

Commit:

```bash
git add Platform/frontend/src/types/index.ts Platform/frontend/src/composables/usePipelineStream.ts Platform/frontend/src/components/PipelineFlow.vue Platform/frontend/src/views/PipelineRunView.vue
git commit -m "feat: show migrate validate loop rounds"
```

## Task 6: 集成验证和回归

**Files:**
- Modify: `Platform/backend/tests/test_pipeline_migrate_validate_loop.py`
- Modify: `Platform/backend/tests/test_harmony_hap_gate.py` only if HAP ordering assertions need updates
- No production file changes unless earlier tasks reveal a regression

**Interfaces:**
- Consumes all earlier tasks.
- Produces passing backend test suite and frontend build.

- [ ] **Step 1: 增加集成测试：第一轮 gap，第二轮 passed**

测试用例：
- round 1 写 `NEEDS_MIGRATION_FIX`
- 后端写 round 2 `migration_fix_request.json`
- round 2 写 `PASSED`
- task 后续节点继续执行

- [ ] **Step 2: 增加集成测试：placeholder 覆盖 false PASSED**

测试用例：
- validate 写 `PASSED`
- target selected file 中存在 `StubRepository`
- 后端覆盖为需要修复或失败

- [ ] **Step 3: 增加集成测试：max rounds exhausted**

测试用例：
- round 1、2、3 都是 `NEEDS_MIGRATION_FIX`
- validate node 最终 failed
- error message 包含 `remediation_exhausted`

- [ ] **Step 4: 全量后端测试**

Run:

```bash
cd Platform/backend
python -m unittest discover tests
```

Expected: PASS。

- [ ] **Step 5: 前端构建**

Run:

```bash
cd Platform/frontend
npm run build
```

Expected: PASS。

- [ ] **Step 6: 手工冒烟**

启动服务后创建一个增量迁移任务，观察：
- UI 仍是 `增量迁移实现 -> 代码验证` 两个节点。
- validate 发现 gap 后两个节点显示 `R2/3`。
- artifact tab 能看到 `validation_gap_report.json` 和 `migration_fix_report.json`。

Commit:

```bash
git add Platform/backend/tests/test_pipeline_migrate_validate_loop.py Platform/backend/tests/test_harmony_hap_gate.py
git commit -m "test: cover migrate validate loop integration"
```

## 自查清单

- 设计覆盖：保留两个独立节点、结构化 gap report、fix mode、artifact、前端轮次、HAP gate 均有任务覆盖。
- 占位扫描：本文没有未决占位；所有任务都有具体文件、接口和验证命令。
- 类型一致：后端 round event 使用 `round`、`max_rounds`、`node_ids`；前端 `WsMessage` 和 composable 使用同名字段。
- 风险点：`PipelineService` 当前 E2E stdout 解析逻辑较长，Task 2 需要先抽 helper，再加 edge loop，避免复制一份复杂状态机。
