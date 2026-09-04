# E2E Result Review Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 E2E 测试执行完成后默认审查全部 PASS、FAIL、UNKNOWN 用例，并在前端显示原始失败原因及审查证据。

**Architecture:** AutoTestAgent 批处理器在写入原始结果后调用 `AutoTest/result_reviewer` 批量协调器；审查产物落在当前执行报告目录的 `review/` 下。HarmonyAINativeSUITE 通过已有任务 artifact 边界读取结构化结果，通用 workflow boolean 输入负责开关，报告组件负责展示。

**Tech Stack:** Python 3.13+, stdlib reviewer runtime, FastAPI/Pydantic, Vue 3/TypeScript/Vitest, YAML static workflows.

**Spec:** `docs/superpowers/specs/2026-09-03-e2e-result-review-design.md`

## Global Constraints

- 只保留 `agent` 和 `command` 两种节点类型。
- 审查不覆盖 AutoTest 原始 `status`、`reason`。
- PASS、FAIL、UNKNOWN 都生成审查记录；UNKNOWN 不进入 LLM。
- 真实 API Key 不得写入报告、日志、JSON、Prompt 或 task.json。
- 保留工作区现有用户修改，不提交 git commit。

---

### Task 1: 审查器运行时与批量协调契约

**Files:**
- Create: `SubAgents/AutoTestAgent-master/AutoTest/result_reviewer/` runtime modules and `review_batch.py`
- Create: `SubAgents/AutoTestAgent-master/docs/result-review-source.md`
- Modify: `SubAgents/AutoTestAgent-master/batch.py`
- Test: `SubAgents/AutoTestAgent-master/tests/test_result_review_batch.py`

**Interfaces:**
- `review_batch.review_results(report_dir: str | Path, llm_client: object | None = None, reviewer: Callable | None = None) -> dict`
- `batch.execute_batch(..., enable_result_review: bool = True)`
- CLI flags `--enable-result-review` and `--disable-result-review`, with default enabled.

- [ ] **Step 1: Write failing tests** for all statuses, disabled mode, original-field preservation, and reviewer failure.
- [ ] **Step 2: Run the AutoTest reviewer test module and confirm it fails because the adapter/flag is absent.**
- [ ] **Step 3: Add the minimal batch adapter, source note, runtime imports, and optional CLI parameter.**
- [ ] **Step 4: Run the module and confirm all new tests pass.**

### Task 2: Workflow boolean input and E2E YAML contract

**Files:**
- Modify: `Platform/backend/config/workflow.schema.json`
- Modify: `Platform/backend/services/workflow_compiler.py`
- Modify: `Platform/backend/config/scenarios/e2e-test/e2e-test-execution.yaml`
- Modify: `Platform/frontend/src/types/index.ts`
- Modify: `Platform/frontend/src/features/scenarios/workflowForm.ts`
- Modify: `Platform/frontend/src/components/WorkflowInputForm.vue`
- Test: `Platform/backend/tests/test_workflow_engine.py` or focused compiler test
- Test: `Platform/frontend/tests/workflowInputForm.test.ts`

**Interfaces:** boolean input values remain booleans through normalization; default `true` appears in the form and an unchecked checkbox submits `false`.

- [ ] **Step 1: Add failing backend/frontend tests for boolean schema, default, normalization, and checkbox submission.**
- [ ] **Step 2: Run focused tests and confirm failure.**
- [ ] **Step 3: Add boolean to schema/compiler/type/form and add `enable_result_review` to YAML with default true.**
- [ ] **Step 4: Run focused tests and confirm pass.**

### Task 3: Backend report contract and safe artifact access

**Files:**
- Modify: `Platform/backend/services/test_execution_service.py`
- Modify: `Platform/backend/routes/tasks.py`
- Modify: `Platform/frontend/src/api/index.ts`
- Modify: `Platform/frontend/src/types/index.ts`
- Test: `Platform/backend/tests/test_test_execution_service.py`
- Test: `Platform/backend/tests/test_task_artifacts.py`

**Interfaces:** report detail retains raw case fields and adds review metadata; file paths are resolved below the task report root and reject traversal.

- [ ] **Step 1: Add failing service/artifact tests for review metadata, display reason precedence, and path rejection.**
- [ ] **Step 2: Run focused tests and confirm failure.**
- [ ] **Step 3: Read review files, add safe review artifact helpers/routes, and expose typed frontend URLs.**
- [ ] **Step 4: Run focused backend tests and confirm pass.**

### Task 4: Test report UI and execution-node visibility

**Files:**
- Modify: `Platform/frontend/src/components/TestReportDialog.vue`
- Modify: `Platform/frontend/src/views/PipelineRunView.vue`
- Modify: relevant locale files under `Platform/frontend/src/locales/`
- Test: `Platform/frontend/tests/scenarioSpecialComponents.test.ts` and report component test

- [ ] **Step 1: Add failing tests for agent `case-exec` button visibility and visible `reason`/review links.**
- [ ] **Step 2: Run focused tests and confirm failure.**
- [ ] **Step 3: Render original reason, review status, and artifact links without interpreting reviewer-specific fields.**
- [ ] **Step 4: Run frontend tests, typecheck, and build.**

### Task 5: Full verification

- [ ] **Step 1: Run AutoTest reviewer tests and backend focused tests.**
- [ ] **Step 2: Run backend unittest discovery.**
- [ ] **Step 3: Run frontend test, typecheck, and build commands.**
- [ ] **Step 4: Inspect git diff and confirm user modifications remain intact.**
