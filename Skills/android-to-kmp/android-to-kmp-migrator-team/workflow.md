# Workflow: Production Android-to-KMP Vertical Slices

## Overview

```mermaid
graph LR
  L[Leader: pre-flight contract + work packet] --> W{Packet revision valid?}
  W -- No --> X[INVALID_STATE]
  W -- Yes --> D[resource + dependency resolver]
  D --> G[logic-implementer]
  G --> U[ui-implementer]
  U --> I[Leader: production integration]
  I --> S[slice-gate]
  S -- Fail --> F[Owning implementation role fixes]
  F --> S
  S -- Pass --> E[Update and validate provisional ledger]
  E --> R[Return control for independent slice validation]
```

Implement exactly the active runtime-neutral work packet. The primary deliverable is production
KMP/Harmony code; `.a2c/kmp-migration/implementation_ledger.json` is the canonical machine
projection after code and focused gates exist. The control plane and an independent validator own
slice advancement.

## Detailed Steps

### Step 0 — Pre-flight dependencies, contract, state and work packet

- **Executor**: Leader
- **Input**: [dependencies.yaml](dependencies.yaml), migration contract, execution state, work packet, Android evidence, target KMP root
- **Action**: report missing dependencies, validate the contract, resolve task-local shared contracts/foundation knowledge, load only files named by `work_packet.knowledgeRefs`, compare target capability snapshot with the current workspace, require the packet revision/active slice/acceptance ids to match execution state and contract ownership, and bind `work_packet.requiredChecks` as the derived check × target closure matrix
- **Output**: executable run context and initial one-entry-per-acceptance ledger
- **Serial / Parallel**: serial
- **Quality gate**: a stale or mismatched packet is INVALID_STATE. Schema failure, missing source evidence, changed required targets, or invented build commands prevents implementation; do not create parallel reports or select replacement work.

### Step 1 — Bind the active vertical slice

- **Executor**: Leader
- **Input**: validated work packet, ordered topology and current ledger
- **Action**: bind exactly the packet slice and acceptance ids; verify its dependencies are implemented in execution state; load only its shard plus dependency shards; re-inspect source evidence
- **Output**: active slice with behavior/UI/navigation/platform/build gates
- **Serial / Parallel**: serial
- **Quality gate**: do not add another slice or acceptance id. A slice must close an observable path through required layers and production integration; layer-only work is not ready for validation.

### Step 2 — Resolve resources, dependencies and platform route

- **Executor**: `dependency-resolver`
- **Input**: active slice, target workspace, capability knowledge
- **Action**: derive the exact source-resource set referenced by the active slice. If non-empty,
  convert and place real strings/colors/dimensions/images/vectors/fonts/raw/audio assets, verify
  generated accessors and every required target, then reuse target capabilities or add verified
  dependencies/adapters. For Harmony capabilities, close SDK/CAPI/ArkTS/hybrid route,
  linkage/package probes, and production binding before dependent UI/state work. Preserve the
  effective target bundle name and leave signing configuration outside migration.
- **Output**: resource closure, target changes and production route evidence; do not create a
  separate resource report
- **Serial / Parallel**: serial before implementation
- **Quality gate**: every in-scope resource has a real target asset/access route or an
  evidence-backed blocker, and every non-blocked capability has a concrete route for all required
  targets. Authorized fixtures/fallbacks retain exact contract ids and replacement boundaries.

### Step 3 — Implement data/domain/state/platform behavior

- **Executor**: `logic-implementer`
- **Input**: active slice and dependency resolution
- **Action**: implement models, parsers, use cases, repository interfaces/production implementations, state, events/effects, contracted source-backed execution behavior, platform adapters, focused tests, and bindings
- **Output**: complete non-UI production behavior path and tests
- **Serial / Parallel**: serial; bounded independent source-set work may run concurrently under the same slice
- **Quality gate**: contracted trigger and execution semantics resolve to real target symbols;
  tagged delivery/inactive-subscriber/replay, scope/cancellation, retry/backpressure and cleanup
  semantics are preserved; call edges and critical data flows reach real sinks; outcomes and
  effects preserve operation/value semantics; no no-op/fixed failure/fake production path;
  focused tests exist.

### Step 4 — Implement CMP UI and resources

- **Executor**: `ui-implementer`
- **Input**: UI/behavior contract, implemented state path and resource closure from Step 2
- **Action**: implement critical layout skeleton, all states/variants, semantics, consume the
  resolved `Res`/platform resource APIs, events, navigation effects, and layout mappings
- **Output**: integrated CMP UI/resources and evidence needs
- **Serial / Parallel**: serial after state contract is executable
- **Quality gate**: every contracted state/action/layout maps to real target code; every
  resource-backed field consumes the resolved asset rather than recreating or naming it as text;
  no sample screen, character icon, placeholder navigation, or Android common-code dependency.

### Step 5 — Integrate production entry path

- **Executor**: Leader
- **Input**: role outputs
- **Action**: complete real DI/factory/navigation registration and all required platform actual/host bindings; select authorized fixture/fallback only through its explicit assessment/replacement seam
- **Output**: runnable observable slice
- **Serial / Parallel**: serial
- **Quality gate**: production entry reaches concrete implementations for every non-blocked acceptance item; real blocked data/platform items remain blocked.

### Step 6 — Internal gate, fix, and update provisional ledger

- **Executor**: `slice-gate`, then owning implementation role on failure
- **Input**: active slice code, candidate ledger entries, tests/build/runtime/UI evidence
- **Action**: execute focused tests and every `requiredChecks` row, including target builds, platform/HAP/runtime checks, production/static scans, and UI/layout-structure evidence. On code-owned failure, return to the responsible role and rerun. After internal PASS, write exact symbols/bindings/tests/logs and validate the provisional ledger with `--kind ledger`.
- **Output**: production code and provisional ledger ready for a fresh read-only slice validator;
  untouched mappings remain `not_started`, partial mappings name their contributed acceptance ids,
  and blocked mappings cite a resolvable contract decision or executed probe receipt
- **Serial / Parallel**: gate may execute independent commands in parallel within [bind.md](bind.md) limits; fixes are bounded and rerun the failed gate
- **Quality gate**: artifact validator exit code 0 and no unverified required item marked implemented. Return control without changing execution state; independent slice validation owns closure.

## Acceptance Criteria

- Every contract acceptance item has exactly one ledger entry with accurate status and evidence.
- Implemented entries trace through real target symbols, production bindings, focused tests, executed target gates, and required UI/platform evidence.
- Every critical layout and non-blocked platform decision has one route-matching implementation entry.
- Unauthorized Stub/Fake/Mock/sample/placeholder/no-op/always-failing production paths are absent.
- Remaining blockers preserve user impact, replacement boundary, and rerun requirements instead of being concealed.
- No file outside the active packet's target surface changed, and no implementation role advanced or closed the slice.
