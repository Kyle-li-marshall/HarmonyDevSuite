# Execution Guardrails

## Resource Constraints

| Item | Limit | Reason |
|---|---|---|
| `max_parallel_teammates` | 2 | A vertical slice is dependency-ordered; only bounded independent source-set or gate work may overlap. |
| `total_wall_clock_budget` | 240 min | Allows production implementation plus target/Harmony gates across multiple slices. |
| `total_token_budget` | 480k tokens | Bounds the four-role implementation loop while preserving contract fidelity. |
| `per_failure_signature_limit` | From `execution_state.maxAttemptsPerFailure` | The control plane, not this node, decides when repeated failure requires replanning. |

## Behavioral Constraints

- **Leader owns integration**: roles change only their active slice surfaces; the Leader integrates DI/navigation/entry paths and writes the ledger after gates.
- **Vertical-slice isolation**: do not mark foundation, data, state, or UI layer batches complete independently of their observable production path.
- **Contract immutability**: source evidence, behavior, slices, acceptance items, and shards are downstream read-only except the explicitly audited narrow platform-route revision described in `SKILL.md`.
- **Production before status**: code and focused tests precede ledger updates; JSON/Markdown-only remediation cannot close a code-owned issue.
- **Final-verdict separation**: the slice gate controls ledger readiness; the independent validator alone may publish migration PASS.
- **Control-plane separation**: never write `execution_state.json`, `work_packet.json`, a slice validation result or final validation result. Return code/evidence to the orchestrator.
- **Host-neutral yield**: timeout, context pressure or budget exhaustion preserves code and ledger as a resumable invocation result; it never changes a slice to blocked or complete.

## Failure Handling

### Teammate or gate failure

| Failure mode | Response |
|---|---|
| Role timeout | Retry once with only the active work packet/shards and exact expected output inlined. On second timeout, keep code-owned entries partial and yield; use blocked only for separately proven external prerequisites. |
| Malformed role output | Re-dispatch once with the role schema. Do not infer changed files or bindings from prose. |
| Build/test/static gate failure | Route to the responsible dependency, logic, UI, or integration surface; fix production code/tests, rerun the focused failing command, then rerun the slice gate. Report the stable failure signature; the control plane applies the attempt cap. |
| Required device/runtime infrastructure absent | Preserve static/build evidence and mark runtime acceptance blocked; never convert it to PASS. |

### Input over-scale degradation

| Trigger | Degraded mode |
|---|---|
| Many dependency-ordered slices | Process one slice and its dependency shards at a time; retain all remaining ledger entries as not started. |
| Slice still exceeds working context | Split its implementation work by existing contract layer boundaries, but reunify it under one slice gate before status changes. |
| Budget expires | Stop mutation, validate the current provisional ledger where possible, and yield the active packet with exact unfinished acceptance ids and resume commands. Do not select a new slice or call the migration complete. |

Never degrade by dropping acceptance items, binding samples, replacing destinations with placeholders, or weakening target/platform gates.
