# Validate to Migrate Loop Design

Date: 2026-07-08
Status: design approved for approach B with separate migrate and validate nodes, pending implementation plan

## Context

The incremental Android-to-KMP scenario currently runs `incremental-migrate` and then `validate` as linear pipeline nodes. The `kmp-test-validator-team` skill can classify UI, logic, data flow, and control flow as `match`, `partial`, `missing`, or `different`, and it has an internal remediation loop for build/test failures. That internal loop is not enough for migration quality issues such as incorrectly generated UI, missing feature behavior, placeholder data paths, or logic that does not match the Android source.

We need a platform-visible loop where validation findings can drive another targeted migration pass.

## Goals

- If `validate` detects blocking UI or logic inconsistency, automatically loop back to `incremental-migrate`.
- Make the loop visible in task history, node status, and per-round artifacts.
- Use structured validation output, not prose-only logs, as the platform decision input.
- Keep each repair pass scoped to the selected feature and the validation findings.
- Preserve the existing HAP packaging gate and task-private `.a2c/kmp-migration` artifact root.

## Non-Goals

- Do not build a complete deterministic UI or logic diff engine in the first iteration.
- Do not rerun full-project migration when only a selected feature slice is in scope.
- Do not let the repair pass broaden scope beyond `scope_binding.json`.
- Do not treat successful compilation as proof of functional or UI parity.

## Recommended Architecture

Keep `incremental-migrate` and `validate` as separate pipeline nodes. Do not merge them into a new `code-validation-loop` container node, and do not rename the visible nodes. The platform loop is an edge-level rerun rule between the existing nodes:

```text
scope-bind
  -> diff-analyze
  -> incremental-migrate
  -> validate
       if validation_gap_report.verdict == NEEDS_MIGRATION_FIX:
         rerun incremental-migrate in fix mode
         rerun validate
  -> test-design
  -> test-execution
```

The loop should be controlled by backend state, not by frontend decoration. The frontend renders round badges and round history on the existing `incremental-migrate` and `validate` nodes.

Default maximum rounds: 3.

## Round Artifacts

Each loop round writes artifacts under the task-private KMP root:

```text
<artifact_root>/loops/migrate-validate/round-<n>/
  migration_fix_request.json
  migration_fix_report.json
  validation_gap_report.json
  validation_report.json
  stdout/
```

The first round may omit `migration_fix_request.json` because it is the initial migration pass. Later rounds must include it.

## Validation Gap Report

`validate` must produce a machine-readable `validation_gap_report.json`.

Schema:

```json
{
  "schemaVersion": 1,
  "taskId": "task-...",
  "round": 1,
  "verdict": "PASSED | NEEDS_MIGRATION_FIX | BLOCKED | FAILED",
  "scope": {
    "scopeBindingPath": ".../scope_binding.json",
    "featureScopeSelectionPath": ".../feature_scope_selection.json",
    "selectedPaths": []
  },
  "summary": {
    "blocking": 0,
    "major": 0,
    "minor": 0,
    "knownDifferences": 0
  },
  "blockingIssues": [
    {
      "id": "UI-001",
      "type": "ui_mismatch | logic_mismatch | missing_behavior | missing_resource | placeholder_data | report_target_mismatch | build_failure | hap_packaging_failure",
      "severity": "blocker | major | minor",
      "contractRef": "ui_tree.json#/nodes/...",
      "sourceRef": "Android source file or source contract reference",
      "targetRef": "KMP target file or missing target path",
      "evidence": "Observed mismatch with file/log references",
      "expected": "Source-backed expected behavior",
      "actual": "Observed KMP behavior",
      "suggestedFixScope": ["relative/path.kt"],
      "rerunRequired": ["validate", "hap-packaging"]
    }
  ],
  "acceptedDifferences": [],
  "artifactRefs": {
    "uiTree": ".../ui_tree.json",
    "uiParityMatrix": ".../ui_parity_matrix.json",
    "logicBehaviorContract": ".../logic_behavior_contract.json",
    "resourceParityMatrix": ".../resource_parity_matrix.json",
    "validationReport": ".../validation_report.json"
  }
}
```

Decision rules:

- `PASSED`: continue to `test-design`.
- `NEEDS_MIGRATION_FIX`: loop back to `incremental-migrate` if round count remains.
- `BLOCKED`: stop the loop and mark the task blocked or failed with the exact prerequisite.
- `FAILED`: stop the loop unless the failure is explicitly repairable by migration fix mode.

## Backend Loop Control

The backend should own loop decisions after each validate pass.

Algorithm:

```text
for round in 1..max_rounds:
  run incremental-migrate node
  run validate node
  read validation_gap_report.json

  if verdict == PASSED:
    continue pipeline after validate

  if verdict == NEEDS_MIGRATION_FIX and round < max_rounds:
    create migration_fix_request.json from blockingIssues
    rerun incremental-migrate node in fix mode
    continue

  if verdict == NEEDS_MIGRATION_FIX and round == max_rounds:
    fail or partial-complete validate with remediation_exhausted

  if verdict in BLOCKED or FAILED:
    stop and surface report
```

Backend deterministic checks should run before accepting `PASSED`:

- Required phase 1 contracts exist when UI or logic is in scope: `ui_tree.json`, `ui_parity_matrix.json`, `logic_behavior_contract.json`, and `resource_parity_matrix.json`.
- `validation_gap_report.json` exists and has a valid verdict.
- A report cannot claim implementation in target files that do not exist.
- Obvious placeholder completions such as `StubRepository`, final `emptyList()` data, unhandled `TODO`, or default-only screen state are blockers when in selected scope.
- Required resources in `resource_parity_matrix.json` must be migrated, blocked with impact, or accepted as a documented difference.
- Existing HAP packaging gate remains mandatory when `harmonyApp` exists.

## Migrate Fix Mode

When the loop re-enters `incremental-migrate`, the agent prompt should include `migration_fix_request.json` and switch behavior from generation mode to fix mode.

Fix mode constraints:

- Only address issues listed in `blockingIssues`.
- Only edit files inside `suggestedFixScope`, selected target files, or direct dependencies recorded in `scope_binding.json`.
- Do not regenerate unrelated screens or sibling feature leaves.
- Do not replace source-backed behavior with new mocks, placeholders, or invented data.
- Write `migration_fix_report.json` with each issue id, changed files, evidence, and unresolved blockers.

`migration_fix_report.json` schema:

```json
{
  "schemaVersion": 1,
  "round": 2,
  "inputGapReport": ".../round-1/validation_gap_report.json",
  "fixedIssues": [
    {
      "id": "UI-001",
      "status": "fixed | partial | blocked",
      "changedFiles": [],
      "evidence": "What changed and why it satisfies the contract"
    }
  ],
  "unresolvedIssues": [],
  "newRisks": []
}
```

## Frontend Behavior

The scenario flow should continue to show separate `incremental-migrate` and `validate` nodes. Each node should show the current round and expose round history:

```text
incremental-migrate R1 -> validate R1: 5 blocking issues
incremental-migrate R2 fix -> validate R2: 2 blocking issues
incremental-migrate R3 fix -> validate R3: passed
```

Clicking either node should reveal the shared round history:

- validation gap summary
- fixed and unresolved issue counts
- links to `validation_gap_report.json`
- links to `migration_fix_report.json`
- validation and HAP packaging logs

If the loop exhausts max rounds, show the final unresolved issue list instead of only a generic failure.

## Error Handling

- Missing `validation_gap_report.json`: mark validate failed with `validation_gap_report_missing`.
- Malformed report: mark validate failed with `validation_gap_report_invalid`.
- Report says `PASSED` but deterministic backend checks find blockers: override to `NEEDS_MIGRATION_FIX` or `FAILED` depending on repairability.
- Fix mode changes files outside allowed scope: fail the round and show offending files.
- Repeated same blocker across rounds: mark `remediation_stalled` after the second unchanged repeat.
- User cancellation should stop the current agent process tree and persist completed round artifacts.

## Testing Strategy

Backend tests:

- Backend reruns `incremental-migrate` when validate writes `NEEDS_MIGRATION_FIX`.
- Backend continues past `validate` when validate writes `PASSED`.
- Validate fails cleanly when max rounds are exhausted.
- Missing or malformed gap report fails validate.
- Deterministic checks override false `PASSED`.
- Fix request includes only blocking issues and preserves scope paths.

Frontend tests:

- Round badges render on the existing `incremental-migrate` and `validate` nodes.
- Round details show gap and fix artifacts.
- Exhausted validation loop shows unresolved blockers.

Integration tests:

- Simulate a first validate pass with UI mismatch and a second pass with `PASSED`.
- Simulate placeholder target code and verify backend blocks false completion.
- Simulate `harmonyApp` target without fresh HAP and verify the existing HAP gate still fails.

## Rollout Plan

1. Add schema helpers and backend report parsing.
2. Add backend edge-loop support for `incremental-migrate -> validate` without changing visible node IDs.
3. Add validate prompt requirements for `validation_gap_report.json`.
4. Add migrate fix-mode prompt wiring.
5. Add frontend round display and artifact links.
6. Add tests for loop decisions, deterministic blockers, and UI display.

## Initial Decision

Use `max_rounds = 3` for the first version. If runs become too expensive, reduce the scenario default to 2 while allowing manual resume from the failed loop round.
