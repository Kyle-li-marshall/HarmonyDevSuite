# Execution Guardrails

## Resource Constraints

| Item | Limit | Reason |
|---|---|---|
| `max_parallel_teammates` | 5 | Matches parallel fan-out in preparation stage (theme, resources, navigation, platform API, state model) |
| `total_wall_clock_budget` | 60 min | Upper bound for one full migration run including all sequential stages and review/fix loops |
| `total_token_budget` | 500k tokens | Budget across all 10 roles; prevents one teammate from exhausting context |
| `per_role_token_budget` | 80k per role | Asymmetric: implementation roles (ui-implementer, logic-implementer) need more than analysis roles |
| `max_review_fix_iterations` | 3 | Maximum review/fix loop iterations before escalating to user |
| `max_validation_reruns` | 3 | Maximum validation failure reruns before escalating to user |

## Behavioral Constraints

- **Leader-as-orchestrator only**: the Leader dispatches teammates and integrates outputs. The Leader does NOT implement migration work, write code, or substitute any role's work.
- **C-pattern stage isolation**: Each stage MUST NOT modify upstream stage outputs — only consume and produce new outputs. Implementation roles cannot rewrite preparation outputs.
- **B-pattern slice isolation**: The preparation-coordinator works on 5 disjoint slices (theme, resources, navigation, platform API, state model). Each slice is independent and cannot see other slices' intermediate state.
- **Review/fix loop discipline**: The review-fixer role can only apply fixes within the declared module/node scope and allowed files. It cannot expand scope or modify files outside its jurisdiction.
- **No TODO placeholders**: No migration implementation may leave TODO placeholders as completion output. All incomplete work must be flagged as limitations or manual steps.
- **Single-project invariant**: All migrated code must stay inside one KMP target project. No migrated sub-module may become a standalone project.
- **Platform boundary enforcement**: Android-only APIs must not leak into shared source sets. Use expect/actual or platform source sets.
- **Minimal-change gate**: Only dependency-resolver may justify build configuration changes. All other roles treat build config as read-only.

## Failure Handling

### (a) Teammate failure

| Failure mode | Response |
|---|---|
| Teammate timeout | Retry once (single retry only). On 2nd timeout, mark role's section in the Final Report as `[ROLE MISSING — teammate timed out]` and proceed with the remaining roles' outputs. |
| Malformed teammate output (does not match Output Schema) | Re-dispatch with the schema explicitly inlined and a "your previous output was malformed" preamble. Max 1 retry. On 2nd malformed output, mark as `[ROLE MISSING — malformed output]` and proceed. |
| Teammate returns BLOCKED verdict | Surface blocker to user with full context. Do not proceed until user resolves. |
| Teammate returns NEEDS_RERUN verdict | Check rerun_requests field and dispatch responsible node with request context. Track rerun count; escalate after max iterations. |
| Review-fixer exceeds max iterations | Escalate to user with full review history and ask how to proceed (accept partial, manual fix, or abort). |
| Validation-gate reports build failure | Route compile errors to responsible nodes. Track rerun count; escalate after max validation reruns. |

### (b) Input over-scale degradation

| Trigger condition | Degraded mode |
|---|---|---|
| Migration scope > 50 screens | Warn user that migration is large; suggest breaking into smaller scopes. Proceed only with user confirmation. |
| Changed files > 500 | Fall back to module-by-module migration instead of whole-project. Warn user before starting. |
| Legacy project has no SPEC | Require user to provide at least a PRD before proceeding. SPEC is mandatory for alignment. |
| Target KMP project invalid | Halt immediately. User must provide valid KMP project before migration can proceed. |
| Critical dependency missing per pre-flight | User already chose to proceed in Step 0 — record the missing dep in the Final Report as limitation. |
| Android-only API with no KMP equivalent | Flag as limitation; document in manual steps; do not block migration for non-critical APIs. |

### Escalation rules

- If 50%+ of roles return `[ROLE MISSING]`, the run is **FAILED** — emit a partial report with explicit "FAILED: insufficient role coverage" header and surface to user.
- If `total_wall_clock_budget` is exceeded, halt all in-flight teammates, emit whatever partial outputs exist, and tag the report `INCOMPLETE: budget exceeded`.
- If `total_token_budget` is exceeded mid-run, halt new dispatches, allow in-flight to complete, emit partial report tagged `INCOMPLETE: token budget exceeded`.
- If completion-checker reports > 20% gaps, surface to user with gap list and ask whether to proceed with partial migration or rerun specific nodes.
- If validation-gate reports > 10 compile errors after max reruns, surface to user with error list and ask whether to proceed with manual fixes or abort.

### Rerun tracking

Every rerun must be recorded in `migration_workspace_state.json` with:
- Timestamp
- Node name
- Reason for rerun
- Input state at rerun time
- Output after rerun
- Cumulative rerun count for this node

If cumulative rerun count exceeds max for any node, escalate to user.
