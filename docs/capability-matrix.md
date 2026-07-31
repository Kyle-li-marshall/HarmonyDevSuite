# Scenario capability matrix

> 此文件由 `scripts/generate_capability_matrix.py` 从
> `Platform/backend/config/scenarios/**/*.yaml` 自动生成。

| Group | Scenario | Status | Nodes | Skills | Source |
| --- | --- | --- | ---: | --- | --- |
| d2c | `d2c-figma-to-arkui` — Figma to ArkUI | enabled | 6 | `figma-fetch-react`, `react-preview-setup`, `react-to-arkui`, `ui-reconstruction-score` | `Platform/backend/config/scenarios/d2c/d2c-figma-to-arkui.yaml` |
| d2c | `d2c-figma-to-composeui` — Figma to ComposeUI | enabled | 4 | `workflow-generalist` | `Platform/backend/config/scenarios/d2c/d2c-figma-to-composeui.yaml` |
| dfx | `dfx-appfreeze` — AppFreeze问题分析 | enabled | 1 | `appfreeze-analysis` | `Platform/backend/config/scenarios/dfx/dfx-appfreeze.yaml` |
| dfx | `dfx-arkts-oom` — ArkTS OOM问题分析 | enabled | 1 | `jsleak-analysis` | `Platform/backend/config/scenarios/dfx/dfx-arkts-oom.yaml` |
| dfx | `dfx-arkts-oom-source` — ArkTS OOM问题分析（可结合源码） | enabled | 1 | `harmonyos-arkts-memory-leak-diagnosis` | `Platform/backend/config/scenarios/dfx/dfx-arkts-oom-source.yaml` |
| dfx | `dfx-cppcrash` — CPP Crash问题分析 | enabled | 1 | `cppcrash-analysis` | `Platform/backend/config/scenarios/dfx/dfx-cppcrash.yaml` |
| dfx | `dfx-jscrash` — JS Crash问题分析 | enabled | 1 | `jscrash-analysis` | `Platform/backend/config/scenarios/dfx/dfx-jscrash.yaml` |
| dfx | `dfx-native-oom` — Native OOM问题分析 | enabled | 1 | `nativeleak-analysis` | `Platform/backend/config/scenarios/dfx/dfx-native-oom.yaml` |
| e2e-test | `android-to-kmp-e2e` — 安卓逻辑 → KMP(包含功能E2E测试) | disabled: 尚未完成浏览器端到端验收 | 7 | `android-project-analyst-team`, `android-source-analysis`, `android-to-kmp-migrator-team`, `autotest-agent`, `kmp-test-validator-team`, `testcase-gen` | `Platform/backend/config/scenarios/e2e-test/android-to-kmp-e2e.yaml` |
| e2e-test | `e2e-test-design` — 测试设计 | enabled | 2 | `feature-checklist-gen`, `testcase-gen` | `Platform/backend/config/scenarios/e2e-test/e2e-test-design.yaml` |
| e2e-test | `e2e-test-execution` — 测试执行 | enabled | 3 | `autotest-agent`, `workflow-generalist` | `Platform/backend/config/scenarios/e2e-test/e2e-test-execution.yaml` |
| evaluation | `eval-functional-completeness` — 功能完备度评测 | disabled: 尚未完成浏览器端到端验收 | 4 | `android-source-analysis`, `workflow-generalist` | `Platform/backend/config/scenarios/evaluation/eval-functional-completeness.yaml` |
| evaluation | `eval-quality` — 专项质量评测 | disabled: 尚未完成浏览器端到端验收 | 4 | `autotest-agent`, `workflow-generalist` | `Platform/backend/config/scenarios/evaluation/eval-quality.yaml` |
| evaluation | `eval-ui-fidelity` — 页面还原度评测 | enabled | 2 | `figma-fetch-react` | `Platform/backend/config/scenarios/evaluation/eval-ui-fidelity.yaml` |
| evaluation | `full-migration-android-to-kmp-benchmark` — 安卓转KMP Bench评测 | enabled | 7 | `android-project-analyst-team`, `android-to-kmp-migrator-team`, `kmp-test-validator-team`, `workflow-generalist` | `Platform/backend/config/scenarios/evaluation/full-migration-android-to-kmp-benchmark.yaml` |
| evaluation | `kmp-ui-visual-align-debug` — KMP UI视觉对齐调试 | disabled: 尚未完成浏览器端到端验收 | 1 | `kmp-ui-visual-aligner-node` | `Platform/backend/config/scenarios/evaluation/kmp-ui-visual-align-debug.yaml` |
| full-migration | `full-migration-android-to-arkts` — 安卓转ArkTS（HomeTrans完整流程） | enabled | 7 | `hmos-batch-ui-align`, `hmos-convert-pipeline`, `hmos-incremental-ui-align`, `hmos-spec-generate`, `hmos-test-case-generation` | `Platform/backend/config/scenarios/full-migration/full-migration-android-to-arkts.yaml` |
| full-migration | `full-migration-android-to-kmp` — 安卓转KMP | enabled | 6 | `android-project-analyst-team`, `android-to-kmp-migrator-team`, `autotest-agent`, `kmp-test-validator-team`, `testcase-gen` | `Platform/backend/config/scenarios/full-migration/full-migration-android-to-kmp.yaml` |
| full-migration | `full-migration-android-to-kmp-validate-loop` — 安卓转KMP（仅迁移验证） | enabled | 3 | `android-project-analyst-team`, `android-to-kmp-migrator-team`, `kmp-test-validator-team` | `Platform/backend/config/scenarios/full-migration/full-migration-android-to-kmp-validate-loop.yaml` |
| incremental-feature | `incremental-feature-arkts` — 鸿蒙增量生成ArkTS | disabled: 尚未完成浏览器端到端验收 | 4 | `android-project-analyst-team`, `hmos-convert-pipeline`, `hmos-fix-build-errors`, `workflow-generalist` | `Platform/backend/config/scenarios/incremental-feature/incremental-feature-arkts.yaml` |
| incremental-feature | `incremental-feature-kmp` — 鸿蒙增量生成KMP | disabled: 尚未完成浏览器端到端验收 | 4 | `android-project-analyst-team`, `android-to-kmp-migrator-team`, `kmp-test-validator-team`, `workflow-generalist` | `Platform/backend/config/scenarios/incremental-feature/incremental-feature-kmp.yaml` |
| incremental-migration | `incremental-android-to-arkts` — 安卓增量转ArkTS（HomeTrans完整流程） | enabled | 7 | `hmos-batch-ui-align`, `hmos-convert-pipeline`, `hmos-incremental-ui-align`, `hmos-spec-generate`, `hmos-test-case-generation` | `Platform/backend/config/scenarios/incremental-migration/incremental-android-to-arkts.yaml` |
| incremental-migration | `incremental-android-to-kmp` — 安卓增量转KMP | enabled | 7 | `android-project-analyst-team`, `android-to-kmp-migrator-team`, `autotest-agent`, `kmp-test-validator-team`, `testcase-gen`, `workflow-generalist` | `Platform/backend/config/scenarios/incremental-migration/incremental-android-to-kmp.yaml` |

Total: 23 scenarios.
