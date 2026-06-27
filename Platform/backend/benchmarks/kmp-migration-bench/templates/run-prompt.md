# KMP Migration Benchmark Run Prompt

Benchmark: `{{benchmark_id}}`

Use the configured Android source repository from `benchmark.yaml`.
Do not read or inspect the paired KMP/CMP reference repository during migration.
The reference repository is reserved for benchmark scoring after migration outputs are produced.

Run the migration using the benchmark scope only.

Required outputs:

- `.a2c/kmp-migration/spec/`
- `.a2c/kmp-migration/nodes/phase1/`
- `.a2c/kmp-migration/nodes/phase2/`
- `.a2c/kmp-migration/nodes/phase3/`
- `.a2c/kmp-migration/reports/final-report.md`
- `source_to_target_mapping.json`
- `changed_files.json`
- build and test logs for every required target

Do not mark the run complete unless the benchmark hard gates have been evaluated.
