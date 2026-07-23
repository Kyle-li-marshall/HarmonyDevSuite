# Execution Guardrails

## Resource Constraints

| Item | Limit | Reason |
|---|---|---|
| `max_parallel_teammates` | 2 | Only source and target discovery are independent; behavior and planning consume their outputs. |
| `total_wall_clock_budget` | 120 min | Supports multi-module source closure without silently reducing requested scope. |
| `total_token_budget` | 360k tokens | Bounds four roles while allowing contract shards for large projects. |
| `per_role_wall_clock` | 45 min | Prevents one discovery path from starving contract compilation. |

## Behavioral Constraints

- **Leader-as-orchestrator**: the Leader resolves inputs, dispatches roles, reconciles evidence, writes the canonical contract, and runs validation. It must not replace a missing role with unsupported prose.
- **Phase visibility**: source and target roles run independently during discovery. Behavior receives both validated outputs; slice planning receives source, target, and behavior outputs.
- **Read-only boundary**: no role edits Android source or target KMP files.
- **Evidence wins**: contradictions are resolved against raw source and target build configuration; unresolved runtime behavior remains unknown with a validation need.
- **Single fact source**: intermediate notes and compatibility reports never outrank `migration_contract.json` and its referenced shards.

## Failure Handling

### Teammate failure

| Failure mode | Response |
|---|---|
| Timeout | Retry once with the active module/slice narrowed only for execution, not scope. On second timeout, record the uncovered closure as BLOCKED. |
| Malformed or evidence-free output | Re-dispatch once with the role output schema and missing evidence ids inlined. On second failure, block contract completion. |
| Conflicting role outputs | Re-open the cited source/target evidence. If runtime-only, retain the conflict as unknown and add an executable validation need. |

### Input over-scale degradation

| Trigger | Degraded mode |
|---|---|
| Contract index becomes too large for one context | Partition detailed behavior by dependency-ordered `contractShards`; keep full scope in the canonical index. |
| Source graph exceeds one pass | Process Gradle modules/SCCs in bounded batches and reconcile all discovered entries before completion. |
| Optional `rg` or Gradle listing unavailable | Use equivalent read-only search/configuration inspection and record the limitation; never reduce scope. |

If more than half the required closure remains unverified or the wall/token budget expires, emit a BLOCKED contract state with exact uncovered modules/entries rather than a partial PASS.
