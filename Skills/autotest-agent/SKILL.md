---
name: autotest-agent
description: Run the repository AutoTestAgent for a declared test-execution workflow node.
---

# AutoTest Agent Bridge

Use the checked-in `SubAgents/AutoTestAgent-master` implementation to execute the
test intent or test-case input named in the prompt.

## Execution method

When the node declares a `progress` output, run the repository wrapper using the
resolved node inputs so the batch stdout is written to the declared progress
file and the final result is written to the declared JSON output:

```bash
python "${workflow.inputs.platform_root}/scripts/run_autotest_batch.py" \
  --task-dir "${inputs.reports_dir}" \
  --testcases "${inputs.testcases}" \
  --work-dir "${workflow.inputs.platform_root}/SubAgents/AutoTestAgent-master" \
  --device "<device-serial-if-provided>" \
  --category "intent-test" \
  --progress-file "${outputs.progress}" \
  --result "${outputs.result}" \
  --enable-result-review
```

The result-review switch is explicit. The resolved workflow value is
`${workflow.inputs.enable_result_review}`: use `--enable-result-review` when
it is true or omitted, and use
`--disable-result-review` when it is false. The batch runner reviews every raw
`PASS`, `FAIL`, and `UNKNOWN` result by default. `UNKNOWN` still receives a
review record but must not invoke the LLM.

Replace `<device-serial-if-provided>` with the non-empty device serial from the
node prompt; omit `--device` when it is empty. The `prepare-cases` workflow node
creates the resolved `testcases` file and `reports_dir` before this node starts;
do not invent another path or use a placeholder. Review artifacts are written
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
