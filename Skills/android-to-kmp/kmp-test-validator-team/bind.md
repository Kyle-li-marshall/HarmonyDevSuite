# Execution Guardrails

## Resource Constraints

| Item | Limit | Reason |
|---|---|---|
| `max_parallel_teammates` | 1 | C-pattern pipeline — stages run sequentially, not in parallel |
| `total_wall_clock_budget` | 30 min | Upper bound for one full validation run including all 10 stages |
| `total_token_budget` | 300k tokens | Budget across all 9 roles; prevents one stage from exhausting context |
| `max_remediation_loops` | 3 | Max fix-rerun cycles before escalating to user |
| `per_stage_wall_clock` | 5 min | Max time per stage (build-gate and test-execution may need more) |
| `build_gate_timeout` | 10 min | Build commands can take longer |
| `test_execution_timeout` | 15 min | Test suites can be large |

## Behavioral Constraints

- **Leader-as-orchestrator only**: the Leader dispatches teammates and integrates outputs. The Leader does NOT perform validation work, run builds/tests, or apply fixes.
- **Stage isolation**: Each stage MUST NOT modify upstream stage outputs — only read and produce new artifacts. The only exception is remediator, which edits KMP target files (not upstream artifacts).
- **Gate enforcement**: Stages MUST refuse to run if their required gates have not passed. Test-executor MUST NOT run if build-gate failed. Report-synthesizer MUST NOT run if workspace-state has not been refreshed.
- **No command invention**: All build/test commands MUST come from user input, project scripts, or verified Gradle task discovery. No invented commands.
- **Evidence-only findings**: All findings MUST reference specific evidence (file:line, log excerpt, test output). No unsubstantiated claims.
- **Blocker propagation**: When a node returns `blocked`, all downstream dependent nodes MUST be marked blocked in workspace state.

## Failure Handling

### (a) Teammate failure

| Failure mode | Response |
|---|---|
| Teammate timeout | Retry once (single retry only). On 2nd timeout, mark node as `failed` in workspace state, proceed to report-synthesizer with partial results. |
| Malformed teammate output (does not match Output Schema) | Re-dispatch with the schema explicitly inlined and a "your previous output was malformed" preamble. Max 1 retry. On 2nd malformed output, mark as `failed` and proceed. |
| Teammate returns `blocked` | Record blocker in workspace state. If blocker is resolvable by another node, route to that node. If not, proceed to report-synthesizer. |
| Build gate fails | Route to remediator. After fix, rerun build gate. Max 3 remediation loops. |
| Test execution fails | Route to remediator. After fix, rerun affected tests. Max 3 remediation loops. |

### (b) Input over-scale degradation

| Trigger condition | Degraded mode |
|---|---|
| Changed files > 500 | Warn user: "Large change set may require extended validation time." Proceed with full pipeline but increase wall_clock_budget. |
| Test cases > 100 | Warn user: "Large test suite may exceed time budget." Offer to run subset (critical paths only) or proceed with full suite. |
| Build time > 5 min | Record in build gate report. Do not fail — slow builds are valid. |
| Android source missing | Halt pipeline. Return `BLOCKED_MISSING_EVIDENCE` with specific missing items. |
| KMP target not multiplatform | Halt pipeline. Return `BLOCKED_NOT_MIGRATION` — this validator is migration-specific. |

### (c) Remediation loop limits

| Loop count | Action |
|---|---|
| Loop 1-2 | Apply fix, rerun affected gate/test |
| Loop 3 | Apply fix, rerun, warn user "Approaching remediation limit" |
| Loop 4+ | Halt remediation. Escalate to user with full failure history. User decides: continue fixing, accept partial validation, or abort. |

### Escalation rules

- If 3+ nodes return `failed`, the run is **FAILED** — emit partial report with explicit "FAILED: multiple node failures" header and surface to user.
- If `total_wall_clock_budget` is exceeded, halt all in-flight nodes, emit whatever partial outputs exist, and tag the report `INCOMPLETE: budget exceeded`.
- If `total_token_budget` is exceeded mid-run, halt new dispatches, allow in-flight to complete, emit partial report tagged `INCOMPLETE: token budget exceeded`.
- If remediation loop exceeds max, emit report with `REMEDIATION_EXHAUSTED` tag and full fix history.
