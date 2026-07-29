---
name: kmp-migration-orchestrator
description: Coordinate complete Android-to-KMP migrations as a runtime-neutral, resumable two-level loop over dependency-ordered vertical slices. Use for whole-workflow analysis, implementation, slice validation, remediation, final validation, interruption recovery, and completion routing across Codex, OpenCode, DevEco Code, or another agent host. Do not use inside an isolated analysis, implementation, or validation node.
---

# KMP Migration Loop Orchestrator

Coordinate the whole migration as the shared contract owner. Keep host-specific scheduling outside
this skill and keep the durable execution cursor in the target project.
The three canonical fact sources are `migration_contract.json`,
`implementation_ledger.json` and `validation_result.json`; every compatibility projection is
derived from them and cannot replace them. `PARTIAL` is never a completed workflow state.

## Read first

- [Runtime-neutral loop protocol](references/loop-protocol.md)
- [Canonical and control artifacts](references/canonical-artifacts.md)
- [Runtime adapters](references/runtime-adapters.md) only when configuring automatic continuation

## Fact flow

1. Invoke `android-project-analyst-team` read-only to write
   `.a2c/kmp-migration/migration_contract.json`.
2. Initialize the control plane with `scripts/migration_loop.py`.
3. Repeat the outer slice loop. Invoke `android-to-kmp-migrator-team` only with the current
   `work_packet.json`, then invoke `kmp-test-validator-team` in `slice` mode from a fresh read-only
   context.
4. After every slice is implemented, request final validation, then invoke
   `kmp-test-validator-team` in `full_project` mode from a fresh read-only context.
5. Apply the final result. Reopen owner slices on code-owned failure; stop successfully only on
   final PASS.

The platform may route artifacts between isolated node invocations. A runtime Goal, task, hook,
chat or scheduler is only a heartbeat and never owns migration truth.

## Control commands

Use the task-local copy of the shared script when supplied. For local use:

```text
python3 scripts/migration_loop.py --target <target> init
python3 scripts/migration_loop.py --target <target> resume
python3 scripts/migration_loop.py --target <target> request-validation
python3 scripts/migration_loop.py --target <target> verify-current --result <slice-result>
python3 scripts/migration_loop.py --target <target> replan --strategy <materially-different-plan>
python3 scripts/migration_loop.py --target <target> resume-external --slice <slice-id> --evidence <proof>
python3 scripts/migration_loop.py --target <target> resume-external --final --evidence <proof>
python3 scripts/migration_loop.py --target <target> can-finalize
python3 scripts/migration_loop.py --target <target> request-final-validation
python3 scripts/migration_loop.py --target <target> apply-final-result --result <validation-result>
python3 scripts/migration_loop.py --target <target> status
```

Interpret the machine `result` exactly:

- `WORK_READY`: run only the named work packet.
- `SLICE_VALIDATION_REQUIRED`: run an independent validator in slice mode.
- `NEEDS_REPLAN`: record a materially different strategy; do not call it blocked.
- `WAITING_EXTERNAL`: no independent ready work remains and external evidence is required. After
  the prerequisite changes, record proof with `resume-external`; never edit state manually.
- `FINAL_READY`: call `request-final-validation`; do not dispatch the validator yet.
- `FINAL_VALIDATION_REQUIRED`: run or resume full-project validation at the returned result path.
- `COMPLETE`: report migration completion.
- `YIELDED`: resume later from the persisted command.
- `INVALID_STATE`: stop mutation and repair the control boundary.

## Two-level loop invariants

### Outer slice loop

- Keep exactly one active slice.
- Select only a slice whose `dependsOn` slices are implemented.
- Use `migrationTopology.orderedSliceIds` only as the deterministic tie-breaker.
- Do not advance until the independent slice result is APPROVE.
- Continue unrelated ready slices when another slice is externally blocked.
- Permit `request-final-validation` only when every slice is implemented.
- Persist `final_ready -> final_validating` before dispatching the full-project validator.

### Inner implement-validate loop

- Let the work packet, not the implementer, define the active acceptance ids.
- Treat `work_packet.requiredChecks` as the contract-derived check × target matrix for the active
  acceptance set. `requiredCommands` remains an execution hint and never replaces the contract
  oracle or target matrix.
- Route only source-triggered reviewed knowledge through `work_packet.knowledgeRefs`; knowledge is
  advisory and cannot change scope, acceptance ownership or the platform route.
- Run fast static/compile/focused-test checks before independent validation.
- Require provisional production mappings and gate evidence in the ledger before validation.
- On REJECT, issue a remediation packet for the failed acceptance ids and retain the same slice.
- After the same failure signature reaches its attempt cap, enter `NEEDS_REPLAN`; attempt exhaustion
  is not an external blocker and not a successful handoff.
- On runtime interruption, persist `YIELDED`. Never convert interruption or budget exhaustion into
  migration completion.

## Shared assets

Fact schemas and validators:

- [migration contract schema](assets/migration_contract.schema.json)
- [implementation ledger schema](assets/implementation_ledger.schema.json)
- [final validation schema](assets/validation_result.schema.json)
- [semantic artifact validator](scripts/validate_migration_artifacts.py)
- [normalized command runner](scripts/run_validation_check.py)

Control schemas and runner:

- [execution state schema](assets/execution_state.schema.json)
- [work packet schema](assets/work_packet.schema.json)
- [slice validation result schema](assets/slice_validation_result.schema.json)
- [migration loop controller](scripts/migration_loop.py)

Run semantic validation at every node boundary. JSON parsing or required-field presence alone is
not a gate.

For UI-bearing acceptances, the slice verifier derives only the observable
screen/surface/node closure for runtime UI evidence. Binding and resource identity are static
production facts: validate them from current target symbols, Compose Resource files/accessors and
consumer APIs. Source drawable XML must be a standalone Android vector with no `@...`/`?...`
attribute references. Never derive resource proof from an app-authored registry or
`A2C_UI_COVERAGE` self-report. An `APPROVE`
UI proof must exactly match the structural closure and an executed `ui-structure` or `ui-runtime`
raw log must contain the same `A2C_UI_COVERAGE` record.

## Ownership and routing

- Analysis owns source scope, target capability facts, slice DAG, acceptance ownership and gates.
- Implementation edits only the target KMP workspace and owns provisional code-to-acceptance
  mappings. It cannot close a slice or choose another one.
- Slice validation is read-only and owns APPROVE/REJECT/BLOCKED for the active slice revision.
- Final validation is read-only and owns the final PASS/FAIL/PARTIAL/BLOCKED fact.
- The control plane alone advances, reopens, invalidates dependents and declares `COMPLETE`.
- Contract, ledger and final result acceptance-id sets must be exactly equal. Every id has one owner
  slice and every PASS closes every typed required check.
- A stale work packet or validation result whose `stateRevision` differs from execution state is
  invalid.
- Required commands run through `run_validation_check.py`; compile PASS requires exact execution
  matrix commands plus hash-backed logs.
- `verify-current` validates the slice evidence itself: each PASS closes every required check ×
  target, referenced receipts are successful and scoped, raw logs exist and match SHA-256, and
  behavior/UI/layout/platform subjects have the required scoped proof. A declared verdict is not
  trusted on its own.
- Validation failures route by acceptance id, owner slice, responsible layer and rerun commands.
  Validators never apply fixes.
- `status` reports mapping counts separately for `not_started`, `partial`, `blocked` and
  `implemented`. Never count untouched mappings as external blockers.

## Production and blocker integrity

- `expect/actual` is a boundary, not proof of a selected production platform route.
- Close every required Harmony capability through
  `platformCapabilityDecisions -> platformImplementations -> platformCapabilityResults`.
- Use only evidenced production routes: `reuse_existing`, verified `kmp_library`, `ohos_capi`,
  `arkts_bridge`, or `hybrid_capi_arkts`.
- Authorize fixtures and source-derived migration fallbacks only through matching contract
  decisions. They never make unavailable production capability appear complete.
- Classify `EXTERNALLY_BLOCKED` only with executed/unavailable external evidence, an unblock
  condition and resume commands. Missing code, build defects, difficulty, context limits and
  attempt/budget exhaustion are not external blockers.
- A workflow with any unresolved external proof may report `WAITING_EXTERNAL`, never `COMPLETE`.
- Final PASS requires a schema-valid `validation_result.json`, zero-exit required checks and PASS
  for every acceptance item.
- Treat the existing effective Harmony bundle name as immutable during migration. Never copy the
  Android application id into `app.json5` or a product override. Signing configuration and release
  identity management stay outside the migration loop.

## Compatibility projections

Generate SPEC Markdown, UI trees, parity matrices, reports and gap files only as projections of the
fact and control artifacts. A projection cannot override contract, ledger, raw evidence, execution
state or validation results.

## Conditional target references

Read only when the contract requires them:

- [Harmony targets](references/harmonyos-targets.md)
- [Harmony runtime packaging](references/harmonyos-runtime-packaging.md)
- [KMP networking compatibility](references/kmp-networking-engine-compatibility.md)
- [Harmony system capability routing](../android-to-kmp-migrator-team/references/harmony-system-capability-routing.md)

Feature selection and scope binding are platform preflight inputs. Once compiled, their required
facts live only in `migration_contract.json`.

## Conditional migration knowledge

Analysis may attach supported `knowledgeTags` to source-backed behaviors and slices. The control
plane projects only the active slice's tags into `work_packet.knowledgeRefs`, whose paths are
relative to the task-local `KMP foundation knowledge` directory. Implementers and validators load
only those files. Missing unrelated knowledge is not a blocker; a missing file named by the active
packet is `INVALID_STATE`. Knowledge references guide implementation and test design but never
create acceptance criteria or override source, target or Harmony capability evidence.
