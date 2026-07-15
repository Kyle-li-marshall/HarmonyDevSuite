# KMP Migration Benchmark Suite

This benchmark suite evaluates Android-to-KMP migration skills through a repeatable loop:

```text
convert -> evaluate -> classify failures -> improve skills -> rerun
```

The suite is intentionally built around paired repositories whenever possible: an Android source project and an existing KMP/CMP migration or reference implementation.

## Directory Layout

```text
kmp-migration-bench/
  benchmarks/          Benchmark case definitions
  rubrics/             Shared scoring and failure taxonomy
  schema/              JSON Schema for benchmark YAML files
  templates/           Run artifact templates
```

## HarmonyAINativeSUITE Integration

Use HarmonyAINativeSUITE as the benchmark execution and reporting platform. In the remote repository this suite lives at:

```text
Platform/backend/benchmarks/kmp-migration-bench
```

Runtime configuration should point `kmp_benchmark.suite_path` to `benchmarks/kmp-migration-bench/suite.yaml` relative to `Platform/backend`.

Integration notes are in:

```text
harmonyainative-suite-integration.md
```

Evaluation-grade case assessment is in:

```text
evaluation-grade-assessment.md
```

## First Batch

| ID | Layer | Android Source | KMP/CMP Reference | Scope |
|---|---|---|---|---|
| `sdk-newpipe-extractor-core` | L0 SDK | `teamnewpipe/newpipeextractor` | `yushosei/NewPipeExtractor-KMP` | search, suggestions, stream info |
| `newpipe-live-list-live-detail` | L3 multi-module | pinned `TeamNewPipe/NewPipe` dev revision | none (source-only) | Live kiosk → live detail, including channel information, comments, and related videos; playback excluded |
| `headline-duel-full-small-app` | L1 app | `GemmaLaraSavill/headline-duel` | `GemmaLaraSavill/headline-duel-kmp` | full small app |
| `jetcaster-home-detail` | L2 app | `android/compose-samples/Jetcaster` | `kotlin-hands-on/jetcaster-kmp-migration` | home and podcast detail |
| `jetcaster-player-flow` | L2 app | `android/compose-samples/Jetcaster` | `kotlin-hands-on/jetcaster-kmp-migration` | player flow |
| `nia-topic-bookmark-slice` | L3 multi-module | `android/nowinandroid` | `lihenggui/nowinkmp` | topic and bookmark slice |
| `mifos-mobile-accounts-list-detail-nav` | L3 multi-module | pinned `openMF/Mifos-mobile` XML revision | pinned same-repository CMP/KMP revision | accounts list, shared state/repository logic, and detail navigation boundary |
| `funnytranslation-basic-translate-settings` | L4 real app | `FunnySaltyFish/FunnyTranslation` | `FunnySaltyFish/Transtation-KMP` | translate page and settings |

`reference: null` is intentional for source-only cases. Their pinned Android source and deterministic behavioral evidence are the evaluation oracle; a missing KMP reference checkout is not a failure.

## Default Target Template

Benchmarks that need our special Android+iOS+HarmonyOS KMP target should use the clean zip template:

```text
templates/BiFrostEco-KMP-template-0.2.0-OH.zip
```

Template details are recorded in:

```text
templates/bifrosteco-kmp-shell.yaml
templates/bifrosteco-kmp-shell.md
```

The original user-provided archive is preserved as `templates/kmp-shell.original.zip`. The clean zip removes local caches and machine-specific files, then validates with `./gradlew projects`.

## Evaluation Loop

For each benchmark:

1. Clone source and reference repos at pinned commits.
2. Run source inventory and scope analysis.
3. Run the migration skill pipeline against the benchmark scope.
4. Build and test required targets, primarily ohosArm64 for BiFrostEco benchmark runs.
5. Compare generated artifacts with the benchmark contracts and reference implementation.
6. Produce a machine-readable evaluation report.
7. Classify every failure using `rubrics/failure-taxonomy.md`.
8. Update skills only when a failure is attributable to workflow, prompt, or gate behavior.
9. Rerun the same benchmark and compare deltas.

## Pass Rules

Use `rubrics/scoring.md` for the full scoring model. The hard gates are:

- A required target build failure caps the score at `59`.
- A missing migration report or missing source-to-target mapping makes the run `INVALID`.
- UI parity can currently be evaluated in code-only mode via `ui_code_parity_matrix.json`; screenshot/pixel evidence is an optional later gate.
- Functional parity must produce a functional score and report via `functional_code_parity_matrix.json` and `functional-parity-report.md`.
- `commonMain` platform API pollution is a blocker unless explicitly documented as generated test code outside production source sets.

## Run Artifact Contract

Each run should produce:

```text
runs/<benchmark-id>/<run-id>/
  input/
    benchmark.yaml
    prompt.md
    source_commit.txt
    reference_commit.txt
  output/
    migrated_project/
    migration_report.md
    source_to_target_mapping.json
    changed_files.json
  evaluation/
    evaluation-report.json
    evaluation-summary.md
    failure-taxonomy.json
  logs/
    phase1-analysis.log
    phase2-migration.log
    phase3-validation.log
    build/
    tests/
```
