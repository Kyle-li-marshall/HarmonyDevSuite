# Workflow: Independent Evidence-Driven KMP Validation

## Overview

```mermaid
graph LR
  L[Leader: pre-flight] --> C[contract-checker]
  C -- Invalid --> B[BLOCKED artifact errors]
  C -- Valid --> S[static-migration-auditor]
  C -- Valid --> T[build-test-runner]
  C -- Valid --> U[ui-evidence-runner]
  S --> G[gap-router]
  T --> G
  U --> G
  G --> R[Leader: validation_result.json]
  R --> V[Validate result]
  V -- Fail --> R
  V -- Pass --> O[PASS / FAIL / PARTIAL / BLOCKED]
```

Validate independently and read-only. Source, target production/test code, build files, contract, and ledger are immutable to every validator role. The only authoritative output is `.a2c/kmp-migration/validation_result.json`.

## Detailed Steps

### Step 0 — Pre-flight dependencies and immutable inputs

- **Executor**: Leader
- **Input**: [dependencies.yaml](dependencies.yaml), contract, ledger, Android/KMP roots, implementation logs, optional baselines
- **Action**: report missing dependencies, resolve shared validator/foundation paths, and snapshot input locations
- **Output**: read-only validation context
- **Serial / Parallel**: serial
- **Quality gate**: missing canonical inputs is BLOCKED. No validator role may create tests or repair code/artifacts.

### Step 1 — Check canonical boundary

- **Executor**: `contract-checker`
- **Input**: canonical inputs and roots
- **Action**: run schema/semantic validation and verify evidence paths, acceptance/slice ownership, target symbols, tests/logs, build commands, production wiring, and platform decision mappings
- **Output**: valid boundary or precise artifact errors
- **Serial / Parallel**: serial
- **Quality gate**: invalid boundary stops downstream execution with affected acceptance ids; legacy reports cannot substitute.

### Step 2 — Perform independent static audit

- **Executor**: `static-migration-auditor`
- **Input**: validated inputs and source/target trees
- **Action**: trace every acceptance item, critical layout, dependency/fixture/fallback, navigation path, production binding, and Harmony host/CAPI/ArkTS/hybrid/MPCore route; scan for incomplete paths
- **Output**: acceptance-addressed static traces and defects
- **Serial / Parallel**: parallel with Steps 3 and 4 after Step 1
- **Quality gate**: every finding contains source/target evidence, severity, impact, and required runtime check; declarations and compilation are not parity proof.

### Step 3 — Execute existing tests, builds, and platform commands

- **Executor**: `build-test-runner`
- **Input**: contract commands and ledger test/log references
- **Action**: execute focused tests, affected-module checks, every required target build, and every required platform runtime command
- **Output**: normalized checks with exact command, cwd, executed status, exit code, log, and acceptance ids
- **Serial / Parallel**: independent commands may run in parallel within [bind.md](bind.md) limits
- **Quality gate**: unexecuted required command is non-PASS; environment blockers remain distinct from code-owned failures; fixture traffic cannot satisfy real checks.

### Step 4 — Execute UI, navigation, and device evidence

- **Executor**: `ui-evidence-runner`
- **Input**: contracted states/actions/layouts, runnable target, optional matched Android baseline
- **Action**: exercise required states, navigation, semantics, screenshots, layout topology, Harmony window/insets/fullscreen/network, and back priority under matched configuration
- **Output**: UI/layout/platform evidence or explicit blockers
- **Serial / Parallel**: parallel with Steps 2 and 3 where environment permits
- **Quality gate**: required unreachable state/evidence remains BLOCKED; preview code and successful builds cannot replace runtime proof.

### Step 5 — Route gaps without mutation

- **Executor**: `gap-router`
- **Input**: all static/build/test/UI/platform findings
- **Action**: normalize gaps by acceptance/platform id, observed/expected behavior, responsible layer, impact, suggested fix scope, and focused rerun commands
- **Output**: deterministic migration routes and environment-only blockers
- **Serial / Parallel**: serial integration
- **Quality gate**: no file is edited; the implementation node owns fixes and code-owned gaps route to migration; only genuine external runtime/infrastructure absence remains environment-only BLOCKED.

### Step 6 — Produce and validate final result

- **Executor**: Leader
- **Input**: normalized evidence and gap routing
- **Action**: write one acceptance result per contract item, one layout result per critical layout, one platform result per decision, checks/evidence, accepted differences, and fallback evidence; derive verdict mechanically; run shared validator with `--kind result`
- **Output**: `.a2c/kmp-migration/validation_result.json`
- **Serial / Parallel**: serial
- **Quality gate**: schema/semantic validator exit code 0. PASS requires every required item/result/check to satisfy the SKILL verdict policy.

## Acceptance Criteria

- Validation remains read-only and no role remediates or adds tests.
- All required acceptance, layout, target-build, behavior, UI, and platform results have executed or explicitly blocked evidence.
- Code-owned defects are not masked by infrastructure blockers; authorized differences/fallbacks cannot create false production PASS.
- Final status is mechanically consistent with evidence and the validated `validation_result.json` is the only final fact source.
