# Canonical Artifact Ownership

| Artifact | Writer | Meaning | Forbidden override |
|---|---|---|---|
| `migration_contract.json` | `android-project-analyst-team` | Source-backed scope, target capability snapshot, UI/behavior contracts, platform capability route decisions, slices and acceptance items | SPEC, UI tree or parity Markdown/JSON |
| `implementation_ledger.json` | `android-to-kmp-migrator-team` | Acceptance-to-target code, platform route implementations, production wiring, tests and executed slice gates | Migration report or role verdict |
| `validation_result.json` | `kmp-test-validator-team` | Independent static/runtime/build/test/platform evidence and final status | Migrator status, validation prose or legacy loop verdict |

All live under the task-private `.a2c/kmp-migration/` root. References inside artifacts should be relative to that root unless the field explicitly identifies Android or target source evidence.

## Control-plane ownership

Control artifacts do not replace the three fact sources:

| Artifact | Writer | Meaning | Forbidden override |
|---|---|---|---|
| `execution_state.json` | `migration_loop.py` | Durable workflow cursor, active slice, attempts, blockers, external-resume evidence history, reopen queue and terminal state | Chat, runtime Goal, scheduler state or ledger inference |
| `work_packet.json` | `migration_loop.py` | Exact slice and acceptance ids the current implementation invocation may mutate | Implementer-selected horizontal batches |
| `slice-validation-results/*.json` | `kmp-test-validator-team` in slice mode | Independent closure decision for one slice and exact state revision | Migrator self-verdict or final-project result |

Only `migration_loop.py` advances or reopens slices. Reject a work packet or slice result when its
`stateRevision` is stale. Keep one active slice and write control artifacts atomically.

`work_packet.knowledgeRefs` is a deterministic projection of reviewed `knowledgeTags` already
attached to the active contract behavior/slice. It is advisory context, not a fourth fact source,
and cannot change acceptance ownership, required checks or platform capability decisions.

Compatibility artifacts may be emitted at their historical paths, but the platform must gate the canonical artifact first. If a compatibility projection disagrees with a canonical fact, regenerate the projection; never edit the canonical artifact merely to match the projection.

An explicitly authorized JVM/Android dependency fixture remains within these three facts: `migration_contract.json` owns the `accepted_fixture` decision and impact, `implementation_ledger.json` owns its `dependencyDecisionId` binding, and `validation_result.json` owns the visible `acceptedDifferences` plus `notEvaluatedChecks`. No separate fixture report is authoritative.

An incremental source-derived migration seam uses the same ownership model without pretending production parity: `migration_contract.json` attaches `migrationFallback` to the proven blocked dependency and limits the renderable acceptance ids, `implementation_ledger.json` records `source_derived_fallback` plus `productionReadiness: blocked_by_dependency`, and `validation_result.json` publishes matching `migrationFallbacks` evidence with a non-PASS status. The unavailable production adapter remains blocked and replaceable at the declared boundary.

A Harmony system capability uses the same ownership chain: `platformCapabilityDecisions` selects and evidences the route, `platformImplementations` records its real CAPI/ArkTS/KMP-library/existing binding and target files, and `platformCapabilityResults` links independent runtime checks. Do not create a separate capability report or treat `expect/actual` as the implementation.

`PARTIAL` remains a ledger/final-validation fact and never means that a bounded full-project
migration completed. A host interruption is `YIELDED`; repeated code-owned failure is
`NEEDS_REPLAN`; proven external inability is `WAITING_EXTERNAL`; only final independent PASS
produces `COMPLETE`.
