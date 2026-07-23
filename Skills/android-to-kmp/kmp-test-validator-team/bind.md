# Execution Guardrails

## Resource Constraints

| Item | Limit | Reason |
|---|---|---|
| `max_parallel_teammates` | 3 | Static audit, command execution, and UI evidence may run concurrently only after contract validation. |
| `total_wall_clock_budget` | 180 min | Allows multi-target builds and device evidence without encouraging skipped checks. |
| `total_token_budget` | 360k tokens | Bounds five read-only roles and evidence synthesis. |
| `command_retry_limit` | 1 infrastructure retry | Separates transient environment failures from repeated code-owned failure. |

## Behavioral Constraints

- **Strict read-only boundary**: no role edits Android/KMP production code, tests, build files, contract, or ledger. Only `validation_result.json` and raw validation logs/evidence may be created.
- **Stage isolation**: contract validation precedes static/build/UI fan-out. Gap routing consumes role outputs but cannot remediate.
- **Fresh evidence**: do not reuse migrator status or quoted commands as validation facts; required commands and runtime actions must be executed in this run unless explicitly blocked.
- **Verdict integrity**: missing required evidence is BLOCKED or non-PASS; environment absence cannot mask simultaneous code-owned defects.
- **Implementation ownership**: all fixes route back to the migration node; a later validation run consumes updated code, ledger, and fresh evidence.

## Failure Handling

### Teammate or evidence failure

| Failure mode | Response |
|---|---|
| Role timeout | Retry once with the validated acceptance subset and exact output schema. On second timeout, mark its required evidence BLOCKED. |
| Malformed evidence | Re-dispatch once; never synthesize missing commands, exit codes, screenshots, or paths. |
| Build/test/UI code failure | Preserve exact evidence and route through `gap-router` to migration. Validator does not fix or rerun after a code change in the same read-only run. |
| Device/runtime unavailable | Record environment blocker and the exact unexecuted checks; continue independent static/build work where valid. |

### Input over-scale degradation

| Trigger | Degraded mode |
|---|---|
| Large acceptance set | Validate dependency-ordered contract shards/batches, then reconcile one result per acceptance id before final verdict. |
| Many independent commands | Run up to three concurrently while preserving separate working directories/logs and deterministic attribution. |
| Budget expires | Stop new checks, emit a schema-valid PARTIAL/BLOCKED result with all unexecuted required evidence listed. |

If canonical inputs are invalid, stop before downstream roles. If result validation fails, no verdict may be published as PASS.
