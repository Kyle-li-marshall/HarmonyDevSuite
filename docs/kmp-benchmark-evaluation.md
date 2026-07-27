# KMP Benchmark Evaluation

This document describes the Android-to-KMP benchmark evaluation feature integrated into HarmonyAINativeSUITE.

## Purpose

The benchmark flow provides a repeatable loop for improving Android-to-KMP migration skills:

```text
convert -> evaluate -> classify failures -> improve skills -> rerun
```

It is designed for full migration benchmark runs using a fixed Android source repository, a reproducible BiFrostEco KMP target shell, and a normalized scoring report.

## User Flow

1. Open the scenario picker.
2. Select `安卓转KMP Bench评测`.
3. Choose a benchmark case, for example `headline-duel-full-small-app`.
4. Start the task.
5. The backend automatically:
   - clones the Android source repository,
   - extracts the BiFrostEco KMP shell template,
   - runs analysis, migration, and validation nodes,
   - normalizes evidence into `.a2c/kmp-migration`,
   - scores the run.

The user does not need to manually select Android and KMP paths for this scenario.

## XML UI And Android Logic Benchmark

`mifos-mobile-accounts-list-detail-nav` is the first case that explicitly evaluates both halves of a legacy Android migration:

- Android XML, Fragment, RecyclerView, and adapters to shared Compose Multiplatform UI.
- Android ViewModel, repository, API, models, mapping, and navigation behavior to shared Kotlin Multiplatform logic.

The case pins historical source and reference commits from `openMF/Mifos-mobile`. Its deterministic contract covers loading, populated, empty, error, and retry states, plus propagation of the selected account id to the detail navigation boundary. The account-detail body, authentication, and live production server are outside the first slice.

## Source-Only Benchmark Cases

`newpipe-live-list-live-detail` declares `reference: null`. The pinned NewPipe Android revision is the sole product oracle, and deterministic fixtures reproduce its Live list and live-detail states. Reference alignment is not applicable and contributes zero weight; absence of reference artifacts is not a failure.

The assessed live detail includes channel information, comments, and related-video presentation. Actual audio/video playback and related-item-to-detail navigation are outside the case boundary.

## Pipeline

```text
benchmark-prepare
analyze
migrate
validate
benchmark-artifact-normalize
benchmark-score
```

- `benchmark-prepare`: reads the benchmark contract, clones source repo, extracts KMP template.
- `analyze`: runs Android project analysis.
- `migrate`: runs Android-to-KMP migration.
- `validate`: runs KMP validation/build/test checks.
- `benchmark-artifact-normalize`: materializes canonical reports and code-level parity evidence.
- `benchmark-score`: computes score and writes final benchmark summary.

## Repository Files Required

Core backend integration:

```text
Platform/backend/config/scenarios/evaluation/full-migration-android-to-kmp-benchmark.yaml
Platform/backend/config/runtime.yaml
Platform/backend/services/workflow_compiler.py
Platform/backend/services/workflow_engine.py
Platform/backend/services/agent_executor.py
Platform/backend/services/agent_adapters.py
Platform/backend/services/pipeline_service.py
Platform/backend/routes/tasks.py
```

Frontend integration:

```text
Platform/frontend/src/views/ScenarioSelectView.vue
Platform/frontend/src/types/index.ts
Platform/frontend/src/api/index.ts
```

Benchmark suite:

```text
Platform/backend/benchmarks/kmp-migration-bench/
  suite.yaml
  benchmarks/*.yaml
  schema/benchmark.schema.json
  rubrics/*.md
  templates/BiFrostEco-KMP-template-0.2.0-OH.zip
  templates/kmp-shell.original.zip
  templates/*.md
  templates/*.yaml
  templates/*.json
```

Documentation:

```text
docs/kmp-benchmark-evaluation.md
```

## Runtime Configuration

The default config is repository-portable:

```yaml
kmp_benchmark:
  suite_path: benchmarks/kmp-migration-bench/suite.yaml
  workspace_root: data/kmp-benchmark-runs
```

Both paths are resolved relative to `Platform/backend` when they are not absolute.

Generated benchmark workspaces are runtime data and should not be committed:

```text
Platform/backend/data/kmp-benchmark-runs/
```

## Scoring Dimensions

The current scorer reports:

- `score`: overall score.
- `functional`: code-level functional parity score.
- `ui_code`: code-level UI parity score.
- `target_outputs`: required target output score.
- `build_outputs`: build artifact presence score.

Example:

```text
Score: 84
Status: PARTIAL
Functional score: 80
UI code score: 100
Target output score: 100
Failures: functional_code_parity_partial
```

## Evidence Artifacts

The normalize node writes canonical evidence under the migrated target:

```text
.a2c/kmp-migration/reports/migration-report.md
.a2c/kmp-migration/source_to_target_mapping.json
.a2c/kmp-migration/evaluation/functional_code_parity_matrix.json
.a2c/kmp-migration/reports/functional-parity-report.md
.a2c/kmp-migration/evaluation/ui_code_parity_matrix.json
.a2c/kmp-migration/nodes/phase3/fidelity-auditor.md
```

The scoring node writes:

```text
test_pipeline_outputs/<task-id>/benchmark_score/evaluation-report.json
test_pipeline_outputs/<task-id>/benchmark_score/evaluation-summary.md
```

## Current Evaluation Mode

The current UI parity check is code-only. It does not require screenshots yet.

Functional parity is also code-level and focuses on whether core Android behavior is preserved in the KMP target, especially the required `ohosArm64` target.

For example, `headline-duel-full-small-app` currently reports:

```text
Functional score: 80
Status: PARTIAL
Known difference: ohosArm64 live inference is unavailable
```

This means the app builds for `ohosArm64`, but the core live model inference behavior is not fully restored on that target.

## Files Not To Commit

Do not commit generated runtime data:

```text
Platform/backend/data/
Platform/logs/
```

Do not depend on local Codex output paths or personal absolute paths. The benchmark suite is now checked in under `Platform/backend/benchmarks/kmp-migration-bench`.
