# Workflow: Independent Evidence-Driven KMP Validation

## Overview

```mermaid
graph LR
  L[Leader: bind slice or full-project mode] --> C[contract-checker]
  C -- Invalid --> B[BLOCKED artifact errors]
  C -- Valid --> S[static-migration-auditor]
  C -- Valid --> T[build-test-runner]
  C -- Contract requires UI/runtime proof --> U[ui-evidence-runner]
  S --> G[gap-router]
  T --> G
  U --> G
  G --> M{Validation mode}
  M -- slice --> Q[Leader: revision-bound slice result]
  M -- full_project --> R[Leader: validation_result.json]
  Q --> V[Validate slice result against live state]
  R --> V[Validate result]
  V -- Fail --> M
  V -- Pass --> O[APPROVE / REJECT / BLOCKED or final verdict]
```

Validate independently and read-only. Source, target production/test code, build files, contract,
ledger and control state are immutable to every validator role. Slice mode owns one
revision-bound closure result; full-project mode owns `.a2c/kmp-migration/validation_result.json`.

## Detailed Steps

### Step 0 — Bind mode and immutable inputs

- **Executor**: Leader
- **Input**: [dependencies.yaml](dependencies.yaml), `validation_mode`, contract, ledger, Android/KMP roots, implementation logs, optional baselines; slice mode also receives execution state and work packet
- **Action**: require mode exactly `slice` or `full_project`, report missing dependencies, resolve shared validator/foundation paths, and snapshot input locations. In slice mode reject stale revisions and bind the complete acceptance set owned by the active slice. In full-project mode require `FINAL_VALIDATION_REQUIRED` and persisted `final_validating` state.
- **Output**: read-only validation context
- **Serial / Parallel**: serial
- **Quality gate**: missing canonical inputs is BLOCKED. Stale/mismatched slice control is INVALID_STATE. No validator role may create tests or repair code/artifacts.

### Step 1 — Check canonical boundary

- **Executor**: `contract-checker`
- **Input**: canonical inputs and roots
- **Action**: run schema/semantic validation; require exact contract/ledger acceptance-id closure and verify acceptance/slice ownership, target symbols, tests/logs, build commands, production wiring, and platform decision mappings. In slice mode restrict verdict ownership to the active slice while checking shared dependencies for regressions.
- **Output**: valid boundary or precise artifact errors
- **Serial / Parallel**: serial
- **Quality gate**: invalid boundary stops downstream execution with affected acceptance ids;
  mapping `not_started`/`partial`/`blocked`/`implemented` states must match their coverage and
  blocker references, and legacy reports cannot substitute.

### Step 2 — Perform independent static audit

- **Executor**: `static-migration-auditor`
- **Input**: validated inputs and source/target trees
- **Action**: open generated source and trace every screen/attachment node, acceptance item, critical layout, dependency/fixture/fallback, navigation path, production binding, and Harmony host/CAPI/ArkTS/hybrid/MPCore route
- **Output**: one code audit per UI node plus acceptance-addressed static traces and defects
- **Serial / Parallel**: parallel with Steps 3 and 4 after Step 1
- **Quality gate**: code audits exactly cover contract nodes and their attrs/state/events; behavior
  audits verify trigger and execution semantics, including every tagged delivery/lifecycle/retry
  field, and exactly cover every input, call-edge id, data-flow id, outcome id and effect id; PASS
  UI audits also trace every linked binding and resource through current target symbols. Compose
  Resources require a real asset, generated accessor and kind-appropriate consumer. Source
  drawable XML must have a `<vector>` root and no `@...`/`?...` Android resource/theme attribute
  values. Reject production `InternalResourceApi` opt-ins, direct
  `DrawableResource`/`ResourceItem` construction and hand-authored generated resource paths;
  cross-module access must use a public generated `Res` API or owning-module wrapper. Runtime
  coverage remains structural and excludes binding/resource self-reports. Evidence checks name the
  behavior or UI subject and all covered ids; every finding contains
  source/target evidence, severity, impact, and required runtime check; declarations and
  compilation are not parity proof.

### Step 3 — Execute existing tests, builds, and platform commands

- **Executor**: `build-test-runner`
- **Input**: contract commands and ledger test/log references
- **Action**: execute focused tests, affected-module checks, every required target build, and every required platform runtime command through `run_validation_check.py`.
- **Output**: normalized checks with exact typed check ids, `acceptanceCheckIds`, target, phase, command, cwd, executed status, exit code, hash-backed log, and acceptance ids
- **Serial / Parallel**: independent commands may run in parallel within [bind.md](bind.md) limits
- **Quality gate**: unexecuted required command is non-PASS; environment blockers remain distinct from code-owned failures; fixture traffic cannot satisfy real checks.

### Step 4 — Execute UI, navigation, and device evidence

- **Executor**: `ui-evidence-runner`
- **Input**: contracted states/actions/layouts and runnable target
- **Action**: only when typed contract checks require it, exercise required states, navigation, semantics, layout topology, Harmony window/insets/fullscreen/network, and back priority under controlled configuration
- **Output**: UI/layout/platform evidence or explicit blockers
- **Serial / Parallel**: parallel with Steps 2 and 3 where environment permits
- **Quality gate**: required unreachable state/evidence remains BLOCKED; preview code and successful builds cannot replace runtime proof.

### Step 5 — Route gaps without mutation

- **Executor**: `gap-router`
- **Input**: all static/build/test/UI/platform findings
- **Action**: normalize gaps as missing, incorrect, extra or misplaced generation, compile failure, or environment blocker; include acceptance/platform id, observed/expected behavior, responsible layer, impact, suggested fix scope, and focused rerun commands
- **Output**: deterministic migration routes and environment-only blockers
- **Serial / Parallel**: serial integration
- **Quality gate**: no file is edited; the implementation node owns fixes and code-owned gaps route to migration; only genuine external runtime/infrastructure absence remains environment-only BLOCKED.

### Step 6 — Produce and validate the mode-specific result

- **Executor**: Leader
- **Input**: normalized evidence and gap routing
- **Action**: in slice mode write one acceptance result per item owned by the active slice, reference normalized receipts through `checkIds`, add scoped behavior/UI/layout/platform `proofs` only when required, include external blockers and a stable failure signature, then validate it against the live state revision. In full-project mode write one acceptance result per contract item, one layout result per critical layout, one platform result per decision, checks/evidence, accepted differences and fallback evidence, then run the shared validator with `--kind result`.
- **Output**: revision-bound slice result or `.a2c/kmp-migration/validation_result.json`
- **Serial / Parallel**: serial
- **Quality gate**: mode-specific validator exit code 0. Slice APPROVE requires semantic check × target closure, successful scoped receipts, matching raw-log hashes and required scoped proofs; final PASS requires every required item/result/check in its scope to satisfy the SKILL verdict policy.

## Acceptance Criteria

- Validation remains read-only and no role remediates or adds tests.
- All required acceptance, layout, target-build, behavior, UI, and platform results have executed or explicitly blocked evidence.
- Code-owned defects are not masked by infrastructure blockers; authorized differences/fallbacks cannot create false production PASS.
- Slice verdict or final status is mechanically consistent with evidence and only closes its declared scope.
