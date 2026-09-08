---
name: autotest-agent
description: Run the repository AutoTestAgent for a declared test-execution workflow node.
---

# AutoTest Agent Bridge

Use the checked-in `SubAgents/AutoTestAgent-master` implementation to execute the
test intent or test-case input named in the prompt. Result review is a separate
workflow node; this Skill must only produce the raw AutoTest execution facts.

## Execution method

When the node declares a `progress` output, first materialize the task's test
cases and report directory as an internal Skill step. This keeps preparation
out of the workflow graph while preserving the same task-local artifacts:

```bash
python "${workflow.inputs.platform_root}/scripts/prepare_autotest_cases.py" \
  --task-dir "${workflow.inputs.task_dir}" \
  --output "${workflow.inputs.task_dir}/workspace/test_execution/testcases.jsonl" \
  --reports-dir "${workflow.inputs.task_dir}/workspace/test_execution/reports/run"
```

If preparation fails, stop and write a truthful failure result. After it
succeeds, run the repository wrapper so the batch stdout is written to the
declared progress file and the final result is written to the declared JSON
output:

```bash
python "${workflow.inputs.platform_root}/scripts/run_autotest_batch.py" \
  --task-dir "${workflow.inputs.task_dir}/workspace/test_execution/reports/run" \
  --testcases "${workflow.inputs.task_dir}/workspace/test_execution/testcases.jsonl" \
  --work-dir "${workflow.inputs.platform_root}/SubAgents/AutoTestAgent-master" \
  --device "<device-serial-if-provided>" \
  --category "intent-test" \
  --progress-file "${outputs.progress}" \
  --result "${outputs.result}" \
  --disable-result-review
```

Always use `--disable-result-review` here. The following
`intelligent-attribution` workflow node invokes the merged result reviewer
exactly once after raw execution completes. The batch runner still writes
`task_results.jsonl` and `summary.json`; the reviewer owns the `review/`
artifacts.

When the node prompt says `Memory playback: true`, add `--playback` to this
wrapper command. Omit the flag for `false` so normal execution remains the
default.

Replace `<device-serial-if-provided>` with the non-empty device serial from the
node prompt; omit `--device` when it is empty. The preparation paths above are
fixed task-local paths; do not invent another path or use a placeholder. Review artifacts are written
below the current execution report directory:

- `review/review-summary.json`
- `review/test-result-review-report.md`
- `review/evidence-packages/<case>.json`

Keep `result.json` valid JSON and preserve the raw AutoTest `status`, `reason`,
and `task_results.jsonl`; review metadata is additive and must not replace raw
execution facts. Use relative artifact paths in JSON outputs so reports remain
portable across task directories.

- Verify the device and HAP prerequisites before execution.
- Never fabricate device interaction, screenshots, pass counts, or reports.
- Preserve the AutoTestAgent raw report under the declared node output directory.
- Write the declared `result` output as valid JSON containing the real command,
  device, case totals, pass/fail counts, report paths, and blocking reason.
- Emit structured JSON progress lines during setup, execution, attribution, and
  report generation.
- Fail when required device or application prerequisites are unavailable.
