# Workflow: Android Scope to KMP Migration Contract

## Overview

```mermaid
graph LR
  L[Leader: pre-flight and scope] --> G{Inputs valid?}
  G -- No --> B[BLOCKED with missing input]
  G -- Yes --> S[source-closure-analyzer]
  G -- Yes --> T[target-capability-analyzer]
  S --> C[behavior-contract-analyzer]
  T --> C
  C --> P[migration-slice-planner]
  P --> V[Validate migration_contract.json]
  V -- Fail --> P
  V -- Pass --> O[Canonical contract]
```

Compile exactly one canonical index at `.a2c/kmp-migration/migration_contract.json`. The workflow is read-only for Android source and target KMP projects. Detailed contract shards are parts of that contract, not parallel reports.

## Detailed Steps

### Step 0 — Pre-flight dependencies and inputs

- **Executor**: Leader
- **Input**: [dependencies.yaml](dependencies.yaml), `scope_mode`, Android root, target KMP root, optional selection/screenshots
- **Action**: report missing dependencies; require `scope_mode` exactly `full_project` or `selected_feature`; resolve all input paths
- **Output**: dependency/input status
- **Serial / Parallel**: serial
- **Quality gate**: missing required input is BLOCKED. Missing optional tools may use an explicitly reported equivalent; never narrow scope silently.

### Step 1 — Establish scope

- **Executor**: Leader
- **Input**: validated inputs
- **Action**: for `full_project`, inventory every included Gradle module, manifest/application entry, navigation root, user-visible feature, background component, and cross-cutting dependency. For `selected_feature`, bind selected leaves plus their required closure.
- **Output**: resolved entries, required/supporting scope, boundaries, raw identifiers, and paths
- **Serial / Parallel**: serial
- **Quality gate**: at least one concrete entry exists. Full-project coverage reconciles every discovered reachable module/entry; selected-feature coverage has a concrete selection or explicitly named feature.

### Step 2 — Close source and target capabilities

- **Executor**: `source-closure-analyzer` and `target-capability-analyzer`
- **Input**: resolved scope, Android source, KMP target, foundation/external capability knowledge
- **Action**: run both roles concurrently when supported. Source follows UI/events/state/data/navigation/resources/lifecycle/platform paths. Target discovers modules/source sets/build commands/DI/navigation/resources and closes every Harmony/dependency route.
- **Output**: source evidence graph plus target/dependency/platform capability decisions
- **Serial / Parallel**: parallel fan-out, then Leader consistency merge
- **Quality gate**: every source fact has path/symbol evidence; every required target has a discovered build command; every required Harmony capability has one production route or evidence-backed blocker.

### Step 3 — Derive behavior contracts

- **Executor**: `behavior-contract-analyzer`
- **Input**: source closure and target constraints
- **Action**: derive render tree, critical layout topology, states, bindings, events, semantics, navigation/back behavior, behavior branches, call edges, data flows, lifecycle/async semantics, and unknown validation needs
- **Output**: `uiContract` and `behaviorContracts`
- **Serial / Parallel**: serial after Step 2
- **Quality gate**: every observable state/action is contracted or explicitly unknown; every contract cites source evidence.

### Step 4 — Plan vertical slices

- **Executor**: `migration-slice-planner`
- **Input**: source, target, and behavior contracts
- **Action**: collapse dependency SCCs, order dependency-first slices, assign every acceptance item to one slice, and attach executable build/test/UI/platform evidence
- **Output**: `migrationTopology`, `slices`, and `acceptanceItems`
- **Serial / Parallel**: serial
- **Quality gate**: slices are acyclic and vertical; ownership is one-to-one; blocked production work and source-derived fallback acceptance remain distinct.

### Step 5 — Compile and validate the contract

- **Executor**: Leader
- **Input**: all role outputs
- **Action**: write the compact index and optional contract shards, resolve contradictions against source/target evidence, then run the shared validator with `--kind contract`
- **Output**: `.a2c/kmp-migration/migration_contract.json` plus referenced shards
- **Serial / Parallel**: serial
- **Quality gate**: validator exit code 0. On failure, return the exact field/evidence error to the owning role; do not publish a partial PASS.

## Acceptance Criteria

- The contract and all referenced shards pass schema and semantic validation.
- Every requested entry, observable behavior, critical layout, dependency, target, navigation boundary, and platform capability is covered or explicitly blocked/unknown with evidence.
- Every acceptance item cites source evidence, has one owning vertical slice, and names executable validation.
- No Markdown report, legacy SPEC, guessed task, or unverified target capability acts as an authoritative fact source.
