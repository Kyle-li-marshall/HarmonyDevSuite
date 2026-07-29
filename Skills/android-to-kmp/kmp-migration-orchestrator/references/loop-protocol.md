# Runtime-Neutral Migration Loop Protocol

## Contents

1. Control plane and fact plane
2. Outer slice loop
3. Inner implement-validate loop
4. State transitions
5. Attempt and blocker policy
6. Final validation routing
7. Completion reports

## 1. Control plane and fact plane

Keep migration facts separate from execution control.

Fact plane:

- `migration_contract.json`: immutable source-backed scope, slice DAG, acceptance ownership and gates.
- `implementation_ledger.json`: provisional production mappings and executed implementation evidence.
- `validation_result.json`: final independent project verdict.

Control plane:

- `execution_state.json`: durable cursor and state machine.
- `work_packet.json`: the only slice/acceptance set an implementer may mutate.
- `slice-validation-results/*.json`: independent slice closure decisions.

Never infer the active slice from ledger status. Never change contract facts to make control
state advance.

## 2. Outer slice loop

Run the following bounded-goal loop:

```text
resume
  -> select the first dependency-ready slice
  -> run its inner loop
  -> close it only after independent APPROVE
  -> select the next dependency-ready slice
  -> when every slice is implemented, run final validation
  -> reopen owning slices on final FAIL
  -> finish only on final PASS
```

Treat `migrationTopology.orderedSliceIds` as a deterministic tie-breaker, not permission to
skip unsatisfied dependencies. Keep one active slice. If an externally blocked slice prevents a
dependent slice, continue every independent ready slice before reporting `WAITING_EXTERNAL`.

## 3. Inner implement-validate loop

Use one work packet at a time:

```text
WORK_READY
  -> implement only packet acceptance ids
  -> bind packet requiredChecks as the check × target closure matrix
  -> load only packet knowledgeRefs as advisory guidance
  -> run fast static/compile/focused-test gates
  -> update provisional ledger mappings from real code/evidence
  -> request independent slice validation
  -> APPROVE: close slice
  -> REJECT: issue a remediation packet for failed acceptance ids
  -> BLOCKED: require exact external blocker evidence
```

The implementer cannot approve its own slice. The validator is read-only. A successful compile or
package is necessary when contracted but cannot prove UI, behavior, data or navigation parity.
Knowledge references cannot add acceptance items or replace contract/runtime evidence.

The slice result uses the same normalized command receipts as final validation. Acceptance results
refer to receipt ids through `checkIds`; they do not introduce a second evidence-id namespace.
`verify-current` independently checks receipt scope, execution, target, raw-log hash and contract
matrix closure. Scoped `proofs` are required only for behavior, UI, layout or platform subjects;
their oracle and required targets remain authoritative only in the contract.

For a UI proof, `coverageRefs` exactly equals the contract-derived structural closure
(`screen:`, `surface:` and `node:`) for its subject. Bindings and resources are verified
independently from current target code and packaged resources; they are not runtime coverage
tokens. The referenced successful `ui-structure`/`ui-runtime` raw log must contain:

```text
A2C_UI_COVERAGE {"subjectId":"<id>","coverageRefs":["screen:<id>","node:<id>","binding:<id>","resource:<id>"]}
```

The check that emits the record must inspect target structure or runtime semantics. A shell launch,
an echoed contract payload, or a production `*UiRegistry`/`*UiRef` that re-registers contract ids is
not UI evidence.

## 4. State transitions

Slice transitions:

```text
not_started -> ready -> in_progress -> validating -> implemented
                                      |          |
                                      |          -> externally_blocked
                                      -> in_progress
                                      -> needs_replan
```

Workflow transitions:

```text
running -> yielded -> running
running -> needs_replan -> running
running -> waiting_external
waiting_external -> running          # resume one externally blocked slice
waiting_external -> final_ready      # retry environment-only final validation
running -> final_ready -> final_validating -> complete
final_validating -> running  # final rejection reopens owner slices
```

`partial` is a ledger implementation fact, not a stable slice state or a successful workflow
terminal. Runtime interruption produces `yielded` plus a resume command.

## 5. Attempt and blocker policy

Count repeated failures by stable failure signature. After the configured limit, enter
`needs_replan`; retain all evidence and require a materially different strategy before retrying.
Attempt exhaustion is not an external blocker and never completes the migration.

Use `externally_blocked` only when all unresolved acceptance items:

- depend on a prerequisite outside code owned by the migration task;
- name executed failure evidence or an unavailable command and why;
- name an unblock condition and exact resume command;
- leave every independent acceptance item implemented.

Examples include missing SDK artifacts, credentials, device access or an unavailable required
service. Unimplemented code, build defects, task difficulty, context limits and budget exhaustion
are not external blockers.

When the prerequisite becomes available, do not edit `execution_state.json`. Record fresh proof and
reopen only the affected scope:

```text
python3 scripts/migration_loop.py --target <target> \
  resume-external --slice <slice-id> --evidence <proof>

python3 scripts/migration_loop.py --target <target> \
  resume-external --final --evidence <proof>
```

The slice form emits a remediation `WORK_READY` packet for the formerly blocked acceptance ids.
The final form returns to `FINAL_READY`; request and rerun the entire independent final validation.
Neither transition treats the supplied proof as PASS—the normal implementation and validation
gates must execute again. `externalResumeHistory` retains the assertion and state revision trail.

## 6. Final validation routing

Permit `request-final-validation` only when every slice is `implemented`. Persist
`final_ready -> final_validating`, run a fresh full-project validator, and then apply its result. A
final PASS requires the final result to contain PASS for every contract acceptance item.

On final FAIL or PARTIAL with code-owned failures:

1. map each failed acceptance id to its owner slice;
2. reopen that slice;
3. invalidate already-implemented transitive dependents;
4. issue a remediation packet;
5. rerun slice closure and final validation.

On environment-only BLOCKED, retain implemented code and report `WAITING_EXTERNAL` with the
unexecuted evidence and resume commands. After the prerequisite changes, use
`resume-external --final`, request final validation again and collect fresh evidence. Never report
`COMPLETE`.

## 7. Completion reports

Report one of:

- `COMPLETE`: all slices implemented and final independent validation PASS.
- `WAITING_EXTERNAL`: no independent work remains and every unresolved proof has external evidence.
- `NEEDS_REPLAN`: the same failure signature reached its attempt cap.
- `YIELDED`: the host stopped this invocation; include the durable resume command.
- `INVALID_STATE`: contract hash, ownership, revision or transition invariants failed.

Include slice coverage, acceptance coverage, required-target results, external blockers and the
resume command. Do not use phrases equivalent to "migration complete" for non-COMPLETE states.
