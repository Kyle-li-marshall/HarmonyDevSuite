# HarmonyAINativeSUITE KMP Benchmark Integration

## Conclusion

The benchmark work should improve HarmonyAINativeSUITE directly, because that suite already contains the Android-to-KMP skill chain, task execution surface, artifact management, and evaluation-oriented product direction. The implementation uses HarmonyAINativeSUITE as the orchestration and reporting platform, while keeping this benchmark suite as a standalone, versionable evaluation contract under `Platform/backend/benchmarks/kmp-migration-bench`.

Do not replace the benchmark suite with HarmonyAINativeSUITE. Instead:

- HarmonyAINativeSUITE owns task creation, execution, UI, logs, artifacts, and historical comparison.
- `kmp-migration-bench` owns benchmark cases, source/target pairs, scoring rules, failure taxonomy, and report schema.
- `BiFrostEco-KMP-template-0.2.0-OH.zip` owns the reproducible KMP target shell.

## Why This Helps HarmonyAINativeSUITE

The current benchmark suite strengthens the same weak points that matter in HarmonyAINativeSUITE:

- Reproducible migration inputs instead of ad hoc demo projects.
- Fixed Android/KMP/Harmony target matrix.
- A clean BiFrostEco KMP shell zip that can be unpacked per run.
- Required migration artifacts under `.a2c/kmp-migration`.
- Build and validation gates that distinguish hard failures from partial success.
- A normalized scoring model for regression tracking.
- A failure taxonomy that can feed skill optimization.

That means improvements found through these benches can be converted into SUITE skill changes, especially under:

- `Skills/android-to-kmp/kmp-migration-orchestrator`
- `Skills/android-to-kmp/android-to-kmp-migrator-team`
- `Skills/android-to-kmp/kmp-test-validator-team`

## Recommended Architecture

```mermaid
flowchart LR
  A["Benchmark suite.yaml"] --> B["HarmonyAINativeSUITE benchmark runner"]
  C["Benchmark case YAML"] --> B
  D["BiFrostEco KMP template zip"] --> B
  B --> E["Create isolated run workspace"]
  E --> F["Unpack target KMP shell"]
  E --> G["Clone or mount Android source"]
  F --> H["Run android-to-kmp orchestrator"]
  G --> H
  H --> I["Run validator and build gates"]
  I --> J["Score with rubric"]
  J --> K["Write evaluation report"]
  K --> L["SUITE UI / artifacts / history"]
```

## Implementation Plan

### Phase 1: Add Benchmark Scenario To SUITE

Create a new scenario in HarmonyAINativeSUITE, tentatively named `kmp-benchmark`.

Inputs:

- Path to `suite.yaml`.
- Case id or case glob.
- Workspace root for run outputs.
- Optional source checkout cache directory.
- Optional target template override.

Outputs:

- Per-run manifest.
- Per-case evaluation report.
- Build logs.
- Validator logs.
- `.a2c/kmp-migration` artifacts.
- Score summary JSON.

### Phase 2: Runner Contract

For each benchmark case:

1. Read `suite.yaml`.
2. Resolve `default_target_template.zip_path`.
3. Unpack the clean BiFrostEco zip into a fresh target workspace.
4. Resolve benchmark source repo and source commit.
5. Run the Android-to-KMP orchestrator with:
   - Android source path.
   - KMP target path.
   - benchmark scope.
   - expected targets: Android, iOS, HarmonyOS.
6. Run validation gates.
7. Score the result.
8. Save report using `templates/evaluation-report.schema.json`.

### Phase 3: SUITE UI Integration

Add a benchmark result page or reuse existing task detail pages with these sections:

- Case metadata.
- Target template version.
- Migration status.
- Build matrix.
- Validation evidence.
- Score breakdown.
- Functional score and functional parity report.
- UI code parity score and optional visual evidence.
- Failure taxonomy tags.
- Links to generated artifacts.
- Historical score comparison by skill version.

### Phase 4: Skill Optimization Loop

Use failed runs to update the Android-to-KMP skills in HarmonyAINativeSUITE:

1. Group failures by taxonomy.
2. Identify repeated failure classes.
3. Patch the relevant skill instructions or helper scripts.
4. Rerun the same benchmark subset.
5. Compare score delta.
6. Promote only improvements that do not regress earlier cases.

## Minimal Runner Pseudocode

```text
load suite.yaml
for each selected benchmark:
  create run directory
  unzip target template
  checkout source repo at pinned commit
  run kmp-migration-orchestrator
  run build gates
  run validator
  score using rubric
  write evaluation report
  publish artifacts to HarmonyAINativeSUITE
```

## Concrete Mapping

| Benchmark Capability | HarmonyAINativeSUITE Mapping |
| --- | --- |
| `suite.yaml` | Scenario config input |
| `benchmarks/*.yaml` | Per-case task definition |
| `templates/BiFrostEco-KMP-template-0.2.0-OH.zip` | Default target project shell |
| `rubrics/scoring.md` | Scoring engine rules |
| `rubrics/failure-taxonomy.md` | Failure labels in reports |
| `.a2c/kmp-migration` | Run artifacts |
| `templates/evaluation-report.schema.json` | Persisted evaluation result |

## Recommended First Milestone

Implement the first milestone with only one case:

- `benchmarks/headline-duel-full-small-app.yaml`
- clean BiFrostEco target shell zip
- Android, iOS, HarmonyOS build gate reporting
- score summary only, no UI polish

This gives a fast end-to-end proof that HarmonyAINativeSUITE can execute the benchmark contract. After that, expand to Jetcaster and NewPipeExtractor.

## Design Decision

Use HarmonyAINativeSUITE as the benchmark execution platform, but keep the benchmark suite portable. This keeps the evaluation data reusable outside SUITE, while allowing SUITE to provide the product-level workflow: task runs, artifacts, history, and skill iteration.
