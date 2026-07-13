# 功能测试自动修复大循环 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在现有 KMP 增量迁移流水线中增加基于真实功能测试报告的自动诊断、限定范围修复、选择性回归和最终全量回归。

**Architecture:** 新增独立的 `FunctionalTestLoopService` 负责报告归一化、循环决策和轮次产物，`TestExecutionService` 继续负责运行 AutoTest，`PipelineService` 只负责串联功能测试大循环与现有 migrate/validate 小循环。首版仅对确定性的产品失败自动修复，环境、用例和未知失败直接停止。

**Tech Stack:** Python 3.12、FastAPI 后端服务、Pydantic、asyncio、unittest、JSON/JSONL 产物。

---

### Task 1: 功能测试报告归一化与循环决策

**Files:**
- Create: `Platform/backend/services/functional_test_loop.py`
- Create: `Platform/backend/tests/test_functional_test_loop.py`

- [ ] **Step 1: 写失败测试，覆盖退出码 0 但用例 FAIL**

```python
def test_report_with_failed_case_requires_functional_fix(self):
    report_dir = self.write_results([{"uuid": "INT001", "status": "FAIL", "reason": "页面错误"}])
    result = FunctionalTestLoopService().evaluate_execution(report_dir, return_code=0)
    self.assertEqual("FUNCTIONAL_FAILURE", result.status)
    self.assertEqual(["INT001"], result.failed_case_ids)
```

- [ ] **Step 2: 运行测试并确认因服务不存在而失败**

Run: `cd Platform/backend && ../../.venv/bin/python -m unittest tests.test_functional_test_loop -v`

Expected: FAIL/ERROR，提示 `functional_test_loop` 或 `evaluate_execution` 不存在。

- [ ] **Step 3: 实现归一化模型与确定性判断**

```python
class FunctionalExecutionResult(BaseModel):
    status: Literal["PASSED", "FUNCTIONAL_FAILURE", "INFRA_FAILURE", "INCOMPLETE"]
    failed_case_ids: list[str] = Field(default_factory=list)
    cases: list[dict[str, Any]] = Field(default_factory=list)
    reason: str = ""

def evaluate_execution(self, reports_dir: Path, return_code: int) -> FunctionalExecutionResult:
    cases = self.load_case_results(reports_dir)
    if return_code != 0:
        return FunctionalExecutionResult(status="INFRA_FAILURE", reason=f"AutoTest exited with {return_code}")
    if not cases:
        return FunctionalExecutionResult(status="INCOMPLETE", reason="task_results.jsonl is missing or empty")
    failed = [str(case.get("uuid")) for case in cases if case.get("status") == "FAIL"]
    return FunctionalExecutionResult(
        status="FUNCTIONAL_FAILURE" if failed else "PASSED",
        failed_case_ids=failed,
        cases=cases,
    )
```

- [ ] **Step 4: 增加 PASSED、INFRA_FAILURE、INCOMPLETE 测试并运行**

Run: `cd Platform/backend && ../../.venv/bin/python -m unittest tests.test_functional_test_loop -v`

Expected: 全部 PASS。

- [ ] **Step 5: 提交**

```bash
git add Platform/backend/services/functional_test_loop.py Platform/backend/tests/test_functional_test_loop.py
git commit -m "feat: normalize functional test results"
```

### Task 2: 生成大循环修复请求与影响测试计划

**Files:**
- Modify: `Platform/backend/services/functional_test_loop.py`
- Modify: `Platform/backend/tests/test_functional_test_loop.py`

- [ ] **Step 1: 写失败测试，覆盖轮次产物和失败用例必选规则**

```python
def test_write_fix_request_and_impact_plan_keeps_failed_cases(self):
    service = FunctionalTestLoopService()
    root = self.root / ".a2c/kmp-migration"
    request = service.write_round_artifacts(root, 1, result, intents)
    plan = json.loads((request.parent / "impact_test_plan.json").read_text())
    self.assertEqual(["INT001"], plan["selectedCaseIds"])
    self.assertEqual("product_defect", request_data["failedCases"][0]["failureType"])
```

- [ ] **Step 2: 运行并确认缺少写入 API**

Run: `cd Platform/backend && ../../.venv/bin/python -m unittest tests.test_functional_test_loop -v`

Expected: FAIL，提示 `write_round_artifacts` 不存在。

- [ ] **Step 3: 实现轮次目录和结构化产物**

```python
def round_root(self, artifact_root: Path, round_num: int) -> Path:
    return artifact_root / "loops" / "functional-test" / f"round-{round_num}"

def write_round_artifacts(self, artifact_root, round_num, result, intents):
    root = self.round_root(artifact_root, round_num)
    root.mkdir(parents=True, exist_ok=True)
    selected = list(dict.fromkeys(result.failed_case_ids))
    self.write_json(root / "functional_test_gap_report.json", {...})
    self.write_json(root / "functional_fix_request.json", {...})
    self.write_json(root / "impact_test_plan.json", {"selectedCaseIds": selected})
    return root / "functional_fix_request.json"
```

首版仅在 AutoTest 结果明确为 `FAIL` 且存在用例 ID 时生成 `product_defect`；没有证据时保持 `unknown` 并停止自动修复。

- [ ] **Step 4: 运行服务测试**

Run: `cd Platform/backend && ../../.venv/bin/python -m unittest tests.test_functional_test_loop -v`

Expected: 全部 PASS。

- [ ] **Step 5: 提交**

```bash
git add Platform/backend/services/functional_test_loop.py Platform/backend/tests/test_functional_test_loop.py
git commit -m "feat: create functional remediation artifacts"
```

### Task 3: 让测试执行服务暴露结构化完成结果

**Files:**
- Modify: `Platform/backend/services/test_execution_service.py`
- Modify: `Platform/backend/tests/test_test_execution_service.py`

- [ ] **Step 1: 写失败测试，证明报告 FAIL 不能等同 PASSED**

```python
def test_completed_process_with_failed_report_exposes_functional_failure(self):
    result = service._evaluate_completed_execution(report_dir, return_code=0)
    self.assertEqual("FUNCTIONAL_FAILURE", result.status)
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd Platform/backend && ../../.venv/bin/python -m unittest tests.test_test_execution_service -v`

Expected: FAIL，提示 `_evaluate_completed_execution` 不存在。

- [ ] **Step 3: 接入 FunctionalTestLoopService**

```python
result = self._functional_loop.evaluate_execution(reports_dir, returncode)
exec_record["functional_result"] = result.model_dump()
exec_record["status"] = "completed" if result.status in {"PASSED", "FUNCTIONAL_FAILURE"} else "failed"
```

保留完成事件，使 PipelineService 能在事件触发后读取 `functional_result`；`FUNCTIONAL_FAILURE` 表示执行成功但产品行为失败，不在此层直接把整个任务置为失败。

- [ ] **Step 4: 运行测试**

Run: `cd Platform/backend && ../../.venv/bin/python -m unittest tests.test_test_execution_service tests.test_functional_test_loop -v`

Expected: 全部 PASS。

- [ ] **Step 5: 提交**

```bash
git add Platform/backend/services/test_execution_service.py Platform/backend/tests/test_test_execution_service.py
git commit -m "feat: expose functional test outcomes"
```

### Task 4: 编排大循环与现有小循环

**Files:**
- Modify: `Platform/backend/services/pipeline_service.py`
- Modify: `Platform/backend/services/agent_runner.py`
- Modify: `Platform/backend/config/scenarios.yaml`
- Create: `Platform/backend/tests/test_pipeline_functional_test_loop.py`

- [ ] **Step 1: 写失败集成测试，覆盖全量失败 → 修复 → 小循环 → 选择性回归 → 全量**

```python
def test_functional_failure_runs_fix_validation_selected_then_full(self):
    result = asyncio.run(service._run_functional_test_remediation_loop(...))
    self.assertTrue(result)
    self.assertEqual([None, ["INT001"], None], fake_test_service.selected_ids_calls)
    self.assertEqual(1, fake_runner.functional_fix_calls)
    self.assertEqual(1, fake_runner.validation_calls)
```

- [ ] **Step 2: 运行并确认编排 API 不存在**

Run: `cd Platform/backend && ../../.venv/bin/python -m unittest tests.test_pipeline_functional_test_loop -v`

Expected: FAIL，提示 `_run_functional_test_remediation_loop` 不存在。

- [ ] **Step 3: 实现大循环编排**

```python
for functional_round in range(1, max_rounds + 1):
    outcome = await run_test_execution(selected_ids)
    if outcome.status == "PASSED":
        if selected_ids is not None:
            selected_ids = None
            continue
        return True
    if outcome.status != "FUNCTIONAL_FAILURE":
        return await fail_task(outcome.reason)
    fix_request = loop_service.write_round_artifacts(...)
    if functional_round == max_rounds:
        return await fail_task("functional_remediation_exhausted")
    await run_functional_fix(fix_request)
    if not await run_migrate_validate_small_loop():
        return False
    selected_ids = loop_service.load_impact_case_ids(fix_request.parent)
```

功能修复调用只传当前节点 Prompt 和 `functional_fix_request.json` 路径。小循环继续使用现有 `_run_migrate_validate_edge_loop`，不得复制验证逻辑。

- [ ] **Step 4: 增加 Agent functional-fix Prompt 和场景轮次字段**

```text
FUNCTIONAL FIX MODE
- Read functional_fix_request.json.
- Fix only listed product_defect items.
- Do not edit test reports or expand scope.
- Write functional_fix_report.json with changedFiles and unresolvedIssues.
```

场景配置增加 `max_functional_rounds: 3`，但不新增 UI 节点。

- [ ] **Step 5: 增加环境失败、轮次耗尽和小循环失败测试**

Run: `cd Platform/backend && ../../.venv/bin/python -m unittest tests.test_pipeline_functional_test_loop tests.test_pipeline_migrate_validate_loop -v`

Expected: 全部 PASS。

- [ ] **Step 6: 提交**

```bash
git add Platform/backend/services/pipeline_service.py Platform/backend/services/agent_runner.py Platform/backend/config/scenarios.yaml Platform/backend/tests/test_pipeline_functional_test_loop.py
git commit -m "feat: add functional test remediation loop"
```

### Task 5: 全量回归与服务重启

**Files:**
- Verify only.

- [ ] **Step 1: 运行完整后端测试**

Run: `cd Platform/backend && ../../.venv/bin/python -m unittest discover -s tests -p 'test_*.py'`

Expected: 所有测试 PASS。

- [ ] **Step 2: 运行静态编译与 diff 检查**

Run: `cd Platform/backend && ../../.venv/bin/python -m py_compile services/functional_test_loop.py services/test_execution_service.py services/pipeline_service.py services/agent_runner.py`

Run: `git diff --check`

Expected: 两条命令退出码均为 0。

- [ ] **Step 3: 在没有活动任务时重启后端并确认端口**

Run: `lsof -nP -iTCP:21002 -sTCP:LISTEN`

Expected: 新后端进程监听 `127.0.0.1:21002`；若仍有活动任务，不重启并明确告知用户。
