# 功能测试自动修复大循环设计

## 目标

在现有 Android 到 KMP 增量迁移流水线外增加功能测试自动修复大循环。首轮执行全量功能测试；发现真实产品缺陷后，AI 在限定范围内修复代码，重新通过迁移/验证小循环，再执行失败用例和影响用例；选择性回归通过后执行最终全量回归。

## 循环关系

现有小循环继续负责代码层正确性：

```text
incremental-migrate ↔ validate
```

新增大循环负责设备功能正确性：

```text
全量功能测试
  → 测试报告结构化诊断
  → 功能修复
  → migrate/validate 小循环
  → 失败用例与影响用例回归
  → 最终全量回归
```

大循环不得绕过小循环。功能修复完成后必须先通过代码检查、构建、HAP 打包和安装，才能再次启动设备测试。

## 测试结果语义

功能测试结果不能只依据 AutoTest 进程退出码。平台必须同时读取 `task_results.jsonl` 和 `summary.json`，并归一化为：

- `PASSED`：报告完整且所有用例通过；
- `FUNCTIONAL_FAILURE`：测试正常结束，但至少一个用例失败；
- `INFRA_FAILURE`：设备、HDC、安装、AutoTest 进程或报告产出异常；
- `INCOMPLETE`：测试结果缺失，无法确定通过或失败。

只有 `FUNCTIONAL_FAILURE` 可以触发 AI 业务代码修复。基础设施失败和结果不完整必须终止或阻塞大循环，不能让 AI 猜测并修改业务代码。

## 输入文件

功能测试诊断读取：

```text
test_execution/reports/<exec-id>/task_results.jsonl
test_execution/reports/<exec-id>/summary.json
test_execution/reports/<exec-id>/<case-dir>/**/*.html
test_execution/reports/<exec-id>/<case-dir>/**/*截图及日志*
testcase_design/test_intents.json
```

范围与契约读取：

```text
source_analysis/scope_binding.json
.a2c/kmp-migration/spec/prd.md
.a2c/kmp-migration/spec/design.md
.a2c/kmp-migration/spec/verification.md
.a2c/kmp-migration/nodes/phase1/ui_tree.json
.a2c/kmp-migration/nodes/phase1/ui_parity_matrix.json
.a2c/kmp-migration/nodes/phase1/logic_behavior_contract.json
```

小循环结果读取：

```text
.a2c/kmp-migration/loops/migrate-validate/round-<n>/validation_gap_report.json
.a2c/kmp-migration/loops/migrate-validate/round-<n>/migration_fix_request.json
.a2c/kmp-migration/loops/migrate-validate/round-<n>/migration_fix_report.json
```

## 大循环产物

每轮产物写入：

```text
.a2c/kmp-migration/loops/functional-test/round-<n>/
```

包含：

- `functional_test_gap_report.json`：归一化失败、分类和证据；
- `functional_fix_request.json`：允许 AI 修复的问题和文件范围；
- `functional_fix_report.json`：修改文件、已修问题、未修问题及风险；
- `impact_test_plan.json`：失败用例及影响用例集合；
- `regression_result.json`：选择性或全量回归结果。

## 失败分类

每个失败用例必须归类为：

- `product_defect`：目标应用行为与契约不符，允许自动修复；
- `test_case_defect`：用例步骤或断言错误，不修改产品代码；
- `environment_failure`：设备、HDC、网络或测试环境错误；
- `unknown`：证据不足，不允许自动修复。

只有全部阻塞问题均为 `product_defect` 时才自动进入修复；混合类型中存在环境、用例或未知问题时，大循环停止并展示诊断结果。

## 影响用例计算

选择性回归集合为：

```text
原失败用例 + 修改文件关联用例 + 同功能叶子 smoke 用例
```

影响关系按以下顺序计算：

1. `test_intents.json` 中显式的 `targetRefs`、`sourceRefs`；
2. 用例 `featurePath` 与 `scope_binding.json` 功能叶子；
3. 修改文件与 UI 树、行为契约之间的映射；
4. AI 在 `functional_fix_report.json` 中建议的用例。

后端必须确定性校验：用例 ID 真实存在、原失败用例不能被遗漏、测试范围不能跳出当前 scope。无法计算影响集时至少重跑原失败用例。

## 状态机与轮次

- 首轮始终执行全量功能测试；
- 功能失败后生成诊断和修复请求；
- 功能修复后执行小循环，最多 3 轮；
- 小循环通过后执行选择性回归；
- 选择性回归通过后执行一次最终全量回归；
- 最终全量回归发现新问题时可以进入下一轮大循环；
- 大循环默认最多 3 轮，轮次不因小循环重试而重置；
- 达到上限仍有功能失败时任务失败，并保留完整报告。

## 节点状态

第一版复用现有节点：

- `incremental-migrate` 展示功能修复轮次；
- `validate` 展示功能修复后的代码验证轮次；
- `test-execution` 展示全量或选择性回归模式；
- `report` 只在最终全量回归通过或大循环终止后执行。

功能用例失败不是基础设施异常。`test-execution` 当前轮应记录为“测试完成但存在失败”，由大循环接管；只有基础设施错误才直接把任务置为失败。

## 后端改动

修改：

- `Platform/backend/services/test_execution_service.py`：按报告内容确定测试结果，返回失败用例 ID，支持选择性重跑；
- `Platform/backend/services/pipeline_service.py`：编排大循环、小循环和最终全量回归；
- `Platform/backend/services/agent_runner.py`：增加限定范围的 `functional-fix` 模式；
- `Platform/backend/config/scenarios.yaml`：声明功能测试反馈循环和默认轮次。

新增：

- `Platform/backend/services/functional_test_loop.py`；
- `Platform/backend/tests/test_functional_test_loop.py`；
- `Platform/backend/tests/test_pipeline_functional_test_loop.py`。

## 安全边界

- AI 只能修复 `functional_fix_request.json` 中的 `product_defect`；
- 修改范围必须属于 `scope_binding.json` 或记录明确的直接依赖证据；
- 修复 Agent 不得修改测试报告和历史轮次产物；
- 平台不自动回滚目标工程已有修改；
- 测试报告缺失、环境失败或分类不确定时禁止自动改代码。

## 验收测试

- 进程退出码为 0、但 `task_results.jsonl` 含 FAIL 时进入大循环；
- 环境失败不会触发业务代码修复；
- 功能修复后必须先运行小循环；
- 小循环失败时不启动设备测试；
- 选择性回归包含所有原失败用例；
- 选择性回归通过后触发最终全量回归；
- 最终全量通过后才执行报告节点；
- 达到最大轮次时任务明确失败；
- 现有 migrate/validate 并发行为保持不变。
