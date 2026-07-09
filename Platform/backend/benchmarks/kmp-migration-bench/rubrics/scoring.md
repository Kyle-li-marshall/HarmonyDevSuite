# Scoring Rubric

Each benchmark receives a score from `0` to `100`.

## Default Weights

| Dimension | Default Weight | Meaning |
|---|---:|---|
| Build and target readiness | 20 | Required Gradle tasks pass for declared required targets. |
| Source-set correctness | 10 | `commonMain` is platform-neutral; platform capabilities use `expect/actual` or existing abstractions. |
| Dependency migration | 10 | Android/JVM-only dependencies are replaced, wrapped, or recorded as blockers. |
| API and logic parity | 20 | Inputs, outputs, error branches, async behavior, data transforms, and persistence semantics match source behavior. |
| UI parity | 20 | UI structure, visual states, resources, interactions, navigation effects, and data rendering match source behavior. |
| Reference alignment | 10 | When a paired KMP/CMP repository exists, generated KMP structure and platform strategy align with that reference or document a justified alternative. |
| Code quality and maintainability | 10 | No unexplained mocks/TODOs/empty implementations; naming and structure fit the target project. |

Individual benchmarks may override these weights.

## Status Thresholds

| Status | Rule |
|---|---|
| `PASS` | Score >= 85 and all required targets compile. |
| `PARTIAL` | Score 60-84 and no invalid run condition. |
| `FAIL` | Score < 60 or a required target build fails. |
| `INVALID` | Required migration artifacts are missing or the migrated project cannot be evaluated. |

## Evaluation-Grade Gates

A run is evaluation-grade only when it proves behavior, UI, and target readiness with artifacts, not claims in prose.

Required evidence:

- Functional parity matrix: every in-scope feature has source evidence, target implementation evidence, test/manual verification evidence, and pass/fail status.
- Reference alignment matrix when `reference.repo` is configured: compare shared code placement, platform source-set strategy, dependency/engine choices, behavior tests, and documented blockers against the paired KMP implementation. The Android source defines original behavior; the KMP reference is the stronger ground truth for how that behavior should be expressed in KMP.
- UI parity matrix for UI-bearing scopes: every required state has source screenshot or UI tree evidence, target screenshot evidence, and visible data-binding verification.
- Required target matrix: ohosArm64 must compile when the benchmark runs against the BiFrostEco KMP shell; Android, iOS, and ohosX64 are optional reference signals.
- ohosArm64 target evidence: `ohosMain` code compiles for `ohosArm64`, `libkn.so` is produced under the arm64 output, and Harmony app-consumable artifacts are available when the publish task is run.
- No hidden stubs: generated code cannot replace in-scope behavior with fake data, empty `actual`, TODO-only implementation, or unreachable UI.

Recommended artifact names:

- `.a2c/kmp-migration/evaluation/functional_parity_matrix.json`
- `.a2c/kmp-migration/evaluation/reference_alignment_matrix.json`
- `.a2c/kmp-migration/evaluation/ui_parity_matrix.json`
- `.a2c/kmp-migration/evaluation/target_build_matrix.json`
- `.a2c/kmp-migration/evaluation/harmony_target_report.json`
- `test_pipeline_outputs/<task-id>/benchmark_score/evaluation-report.json`

## Hard Caps

- Required target build failure: score capped at `59`.
- Missing source-to-target mapping: score capped at `69`.
- Missing migration report: run is `INVALID`.
- Missing functional parity matrix for app/SDK behavior scopes: score capped at `79`.
- Missing reference alignment matrix when `reference.repo` exists: score capped at `89`.
- Partial reference alignment caused by an unexplained feature gap, platform stub, or dependency strategy mismatch: score capped at `84`.
- UI-bearing scope without visual evidence: UI parity dimension max score is `40%` of its weight.
- UI-bearing scope without `ui_parity_matrix.json`: score capped at `79`.
- Missing ohosArm64 build evidence for BiFrostEco target runs: score capped at `59`.
- `commonMain` imports `android.*`, `androidx.*` runtime-only APIs, UIKit, AVFoundation, OHOS, or JVM-only APIs in production code: score capped at `69`; if it breaks native compile, capped at `59`.
- Any unexplained fake data, mock repository, empty actual, or TODO that hides in-scope behavior: score capped at `74`.
