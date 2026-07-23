# Workflow: Production Android-to-KMP Vertical Slices

## Overview

```mermaid
graph LR
  L[Leader: pre-flight contract] --> N{Next slice ready?}
  N -- No --> B[BLOCKED with dependency evidence]
  N -- Yes --> D[dependency-resolver]
  D --> G[logic-implementer]
  G --> U[ui-implementer]
  U --> I[Leader: production integration]
  I --> S[slice-gate]
  S -- Fail --> F[Owning implementation role fixes]
  F --> S
  S -- Pass --> E[Update and validate ledger]
  E --> N
```

Implement one dependency-ready user-observable vertical slice at a time. The primary deliverable is production KMP/Harmony code; `.a2c/kmp-migration/implementation_ledger.json` is the canonical machine projection after code and focused gates exist.

## Detailed Steps

### Step 0 — Pre-flight dependencies and canonical contract

- **Executor**: Leader
- **Input**: [dependencies.yaml](dependencies.yaml), migration contract, Android evidence, target KMP root
- **Action**: report missing dependencies, validate the contract, resolve task-local shared contracts/foundation knowledge, and compare target capability snapshot with the current workspace
- **Output**: executable run context and initial one-entry-per-acceptance ledger
- **Serial / Parallel**: serial
- **Quality gate**: schema failure, missing source evidence, changed required targets, or invented build commands is BLOCKED; do not create parallel reports.

### Step 1 — Select the next vertical slice

- **Executor**: Leader
- **Input**: ordered topology and current ledger
- **Action**: choose the first slice whose dependencies are satisfied; load only its shard plus dependency shards; re-inspect source evidence
- **Output**: active slice with behavior/UI/navigation/platform/build gates
- **Serial / Parallel**: serial
- **Quality gate**: a slice must close an observable path through required layers and production integration; layer-only work is not a completed slice.

### Step 2 — Resolve dependencies and platform route

- **Executor**: `dependency-resolver`
- **Input**: active slice, target workspace, capability knowledge
- **Action**: reuse target capabilities first, then fill platform implementations or add verified dependencies/adapters. For Harmony capabilities, close SDK/CAPI/ArkTS/hybrid route, linkage/package probes, and production binding before dependent UI/state work.
- **Output**: target changes and production route evidence
- **Serial / Parallel**: serial before implementation
- **Quality gate**: every non-blocked capability has a concrete route for all required targets. Authorized fixtures/fallbacks retain exact contract ids and replacement boundaries.

### Step 3 — Implement data/domain/state/platform behavior

- **Executor**: `logic-implementer`
- **Input**: active slice and dependency resolution
- **Action**: implement models, parsers, use cases, repository interfaces/production implementations, state, events/effects, async/lifecycle behavior, platform adapters, focused tests, and bindings
- **Output**: complete non-UI production behavior path and tests
- **Serial / Parallel**: serial; bounded independent source-set work may run concurrently under the same slice
- **Quality gate**: contracted call edges and critical data flows reach real sinks; no no-op/fixed failure/fake production path; focused tests exist.

### Step 4 — Implement CMP UI and resources

- **Executor**: `ui-implementer`
- **Input**: UI/behavior contract and implemented state path
- **Action**: implement critical layout skeleton, all states/variants, semantics, resource-backed fields, events, navigation effects, and layout mappings
- **Output**: integrated CMP UI/resources and evidence needs
- **Serial / Parallel**: serial after state contract is executable
- **Quality gate**: every contracted state/action/layout maps to real target code; no sample screen, character icon, placeholder navigation, or Android common-code dependency.

### Step 5 — Integrate production entry path

- **Executor**: Leader
- **Input**: role outputs
- **Action**: complete real DI/factory/navigation registration and all required platform actual/host bindings; select authorized fixture/fallback only through its explicit assessment/replacement seam
- **Output**: runnable observable slice
- **Serial / Parallel**: serial
- **Quality gate**: production entry reaches concrete implementations for every non-blocked acceptance item; real blocked data/platform items remain blocked.

### Step 6 — Gate, fix, and update ledger

- **Executor**: `slice-gate`, then owning implementation role on failure
- **Input**: active slice code, candidate ledger entries, tests/build/runtime/UI evidence
- **Action**: execute focused tests, every required target build, platform/HAP/runtime checks, production/static scans, and UI/layout evidence. On code-owned failure, return to the responsible role and rerun. After PASS, write exact symbols/bindings/tests/logs and validate ledger with `--kind ledger`.
- **Output**: validated ledger state for the slice
- **Serial / Parallel**: gate may execute independent commands in parallel within [bind.md](bind.md) limits; fixes are bounded and rerun the failed gate
- **Quality gate**: validator exit code 0 and no unverified required item marked implemented. Final migration PASS remains owned by the independent validator.

## Acceptance Criteria

- Every contract acceptance item has exactly one ledger entry with accurate status and evidence.
- Implemented entries trace through real target symbols, production bindings, focused tests, executed target gates, and required UI/platform evidence.
- Every critical layout and non-blocked platform decision has one route-matching implementation entry.
- Unauthorized Stub/Fake/Mock/sample/placeholder/no-op/always-failing production paths are absent.
- Remaining blockers preserve user impact, replacement boundary, and rerun requirements instead of being concealed.
