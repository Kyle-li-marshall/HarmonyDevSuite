---
name: android-to-kmp-migrator-team
description: |
  Four-role Android-to-KMP implementation swarm that delivers production-wired vertical slices and implementation_ledger.json.
  Use after a validated migration_contract.json exists for an Android migration scope.
  Do NOT use for source analysis, independent final validation, or non-Android projects.
version: "2.0"
kind: swarm-skill
roles:
  - id: dependency-resolver
    kind: ai_agent
    purpose: Resolve the active slice's target, library, platform, and production-binding dependencies.
    skills: []
    tools: [rg, gradle]
  - id: logic-implementer
    kind: ai_agent
    purpose: Implement shared domain, data, state, effects, and required platform adapters.
    skills: []
    tools: [rg, gradle]
  - id: ui-implementer
    kind: ai_agent
    purpose: Implement contracted UI states, interactions, navigation, semantics, and resources in CMP.
    skills: []
    tools: [rg, gradle]
  - id: slice-gate
    kind: ai_agent
    purpose: Independently gate each slice before ledger entries become implemented.
    skills: []
    tools: [rg, gradle, python3, git]
---

# Android to KMP Vertical-Slice Implementer

Implement the canonical contract:

`<target>/.a2c/kmp-migration/migration_contract.json`

Maintain one implementation fact source:

`<target>/.a2c/kmp-migration/implementation_ledger.json`

There is no reference KMP application. Android source evidence defines required behavior; the existing target KMP project defines architecture, dependencies and platform seams to reuse.

The primary deliverable is production KMP/Harmony code. The ledger is a small
machine projection written after code and focused gates exist. Do not create
Markdown migration reports, status narratives or duplicate planning artifacts.

## Roles

| id | Purpose | Dispatch point | Role file |
|---|---|---|---|
| `dependency-resolver` | Close target and platform dependencies | At the start of each slice | [roles/dependency-resolver.md](roles/dependency-resolver.md) |
| `logic-implementer` | Implement data/domain/state/platform behavior | After dependency decisions | [roles/logic-implementer.md](roles/logic-implementer.md) |
| `ui-implementer` | Implement CMP UI/resources/events/navigation | After state contracts are ready | [roles/ui-implementer.md](roles/ui-implementer.md) |
| `slice-gate` | Execute independent focused gates | Before ledger status changes | [roles/slice-gate.md](roles/slice-gate.md) |

Before dispatching a teammate, read its role file and inline the `## Inline Persona for Teammate` section into the dispatch prompt.

## Required references

- [workflow.md](workflow.md)
- [references/production-wiring-policy.md](references/production-wiring-policy.md)
- [references/xml-to-cmp-mapping.md](references/xml-to-cmp-mapping.md) for UI-bearing scopes
- [references/coordinator-appbar-to-cmp.md](references/coordinator-appbar-to-cmp.md) when source or runtime code uses `CoordinatorLayout`, `AppBarLayout`, `CollapsingToolbarLayout`, scrolling behaviors/flags, pager-tab coordination, persistent bottom sheets or app-bar offset callbacks
- [references/harmony-host-runtime-contract.md](references/harmony-host-runtime-contract.md) when `ohosMain`, `ohosArm64` or `harmonyApp` is present
- [references/harmony-system-capability-routing.md](references/harmony-system-capability-routing.md) when Android platform/system APIs or a required Harmony capability is in scope
- [references/mpcore-back-navigation.md](references/mpcore-back-navigation.md) only when Harmony/OHOS uses MPCore and capability `system.navigation.back` is in the selected scope
- [references/harmonyos-kmp-foundation-libraries.md](references/harmonyos-kmp-foundation-libraries.md) only when a real target gap requires a library compatible with OHOS/HarmonyOS
- [references/external-capabilities/index.json](references/external-capabilities/index.json) when a required Harmony capability is absent from the KMP foundation catalog or depends on a native/ArkTS package; then read only the matching capability record and cookbook

When the task prompt provides `KMP shared contracts` and `KMP foundation knowledge`, prefer those task-local directories over repository-relative or globally installed copies. Before adding or replacing a dependency, read the shared foundation catalog, `foundation-api-knowledge/index.json`, and the selected cookbook. The links above are the local-development fallback.

The external-capability registry is evidence for route discovery, not blanket authorization. Re-check the target API level, ABI, package version and runtime gate named by the selected record. An ArkTS HAR or native package is not a KMP foundation library and normally closes through `arkts_bridge` or `hybrid_capi_arkts`.

## Workflow

Follow [workflow.md](workflow.md) and [bind.md](bind.md). Execute one dependency-ready vertical slice at a time and do not publish a final PASS; the validator owns that verdict.

## Execution rules

- Implement contract slices in dependency order. A slice is a user-observable vertical capability, not a UI-only or repository-only batch.
- When `contractShards` exists, load only the active slice shard and dependency shards. Follow `migrationTopology`; do not load or rewrite the complete detailed contract on every slice.
- Within each slice, work in this order: foundation → data/domain → state → CMP UI/resources → integration → slice gate.
- When a slice owns a required Harmony system capability, use platform-first order instead: SDK route inspection → production CAPI/ArkTS adapter → compile/link/HAP probe → production binding → state/CMP UI → runtime gate.
- Reuse target modules, navigation, design system, resource system, DI and production services before adding structure or dependencies.
- Put shared UI, models, behavior and resource access in `commonMain` when supported. Put platform implementations in `androidMain`, `ohosMain` or other required platform source sets.
- Keep Android Views, Context, `R.*`, lifecycle owners and Android-only libraries out of common source sets.
- Implement loading/content/empty/error/disabled/transient states and all contracted events; a happy-path static screen is incomplete.
- Add focused common tests for business/state behavior and platform tests where boundaries require them.
- Run narrow tests and every required target build command after each slice. Do not defer all compilation until the end.
- Implement every applicable `platformContracts` item: Harmony `module.json5` permissions, Ability/window setup, system bars, CMP inset ownership and device runtime checks are part of the slice, not packaging follow-up. Execute Harmony window policy through the target SDK's ArkTS `window.Window` APIs in the host; `fillMaxSize()` is not host full-screen implementation.
- Implement every non-blocked `platformCapabilityDecisions` item through its selected route. `expect/actual` without the selected CAPI, ArkTS Bridge, hybrid, KMP-library or existing production implementation is incomplete.
- For MPCore `system.navigation.back`, generate the reference's single-dispatch controller/`BackHandler` path and host-only fallback. Never wire `Compose.onBackPressed` back into `ArkUIViewController.onBackPress`.
- Preserve each shard's contracted `callEdges` and critical input `dataFlows`. A UI state change without the downstream domain/data/platform call is incomplete.
- For every `criticalLayoutContracts` item, implement the structural skeleton before leaf UI and maintain one source-to-target `layoutMappings` entry. Do not flatten anchors, overlays, constraints, collapsing regions or scroll topology.

## Production safety gate

- Production wiring must resolve to a real implementation. `Stub`, mock, fixture, preview or sample data cannot satisfy an implemented acceptance item.
- The assessed-runtime exception is a schema-valid contract decision with `decision: accepted_fixture`. Implement it behind the contract's `replacementBoundary`, preserve the listed capabilities, and set `productionWiring.implementationKind: accepted_fixture` plus the exact `dependencyDecisionId`. Do not expand the fixture beyond affected acceptance ids.
- An authorized accepted fixture is a behavior-preserving fixture, not a sample screen: keep source-derived models and the real `CMP UI -> state holder -> repository interface` path, including contracted events and navigation identity.
- Select it through an explicit debug/assessment-only binding. For affected acceptance ids, the implementation must not replace the migrated UI with a primary technical unavailable/error screen; dependency diagnostics belong in canonical artifacts and their generated report.
- Test doubles belong only in test, preview or explicitly debug-only source sets and must be injected explicitly.
- Do not replace icons with text characters such as `$`, `!`, arrows or emoji. Use target assets, Compose Multiplatform Resources or a verified vector/icon dependency.
- Do not hardcode source product strings, colors or dimensions in reusable UI when the target resource/design system can represent them.
- If an out-of-scope destination is invoked, emit/integrate the contracted navigation effect. Do not add a placeholder screen that falsely appears migrated.
- If production data, credentials, a platform adapter or target support is unavailable, mark the acceptance item `blocked` with evidence. Do not conceal the gap behind fallback demo data.
- An unreferenced Sample/Fake/Mock/Stub/fixture remains forbidden. Authorization must come from the contract, never from implementation convenience.
- For an incremental blocked dependency with a schema-valid `migrationFallback`, implement a source-derived Repository/UseCase adapter behind its `replacementBoundary`. It must return the same domain models as the future production adapter and drive the real ViewModel/state/UI/navigation path; do not hardcode fallback values in Composables or ViewModels.
- For fallback-authorized renderable acceptance ids, set `productionWiring.implementationKind: source_derived_fallback`, cite the blocked `dependencyDecisionId`, and set `productionReadiness: blocked_by_dependency`. Keep the real data/platform acceptance item `blocked`.
- Do not create or bind `BlockedRepository`, fixed `NotImplementedError`/`UnsupportedOperationException`, or another always-failing implementation as the migrated app's default path. Technical dependency diagnostics belong in canonical artifacts, while the default migrated UI renders the contracted product states.

## Ledger rules

Create one entry per acceptance item. `implemented` requires:

- exact target file/symbol/source-set references;
- `productionWiring.implementationKind: production` and the concrete binding, or `accepted_fixture` with an authorized `dependencyDecisionId`;
- for an incremental migration fallback, `source_derived_fallback` with its blocked `dependencyDecisionId` and `productionReadiness: blocked_by_dependency`;
- relevant test references;
- logs from gates actually executed for that slice.

Write or update the entry only after the referenced production files and evidence exist. In remediation mode, a code-owned issue cannot be closed by changing only the ledger or other JSON/Markdown. Fix the production path and focused tests first; the control plane records changed production sources.

The contract's source evidence, scope, behavior, slices, acceptance items and shards are immutable downstream. One narrow exception exists in remediation: when the fix request explicitly uses `contract_route_revision_required` for a named platform decision and installed target evidence disproves its route, update production code and the ledger first, then amend only that decision's target-route fields. The control plane must validate and audit the amendment; never use this exception to change required behavior or acceptance.

Create one `platformImplementations` entry per non-out-of-scope platform capability decision. An implemented entry must cite the selected route, real OHOS/ArkTS/native target files, production binding, SDK symbols, platform tests and executed gate evidence.

The ledger describes implementation readiness, not final migration PASS. Final verification belongs to `kmp-test-validator-team`.

Before completion, run the validator from the prompt-provided `KMP shared contracts` directory:

```text
python3 <KMP shared contracts>/validate_migration_artifacts.py \
  --kind ledger <target>/.a2c/kmp-migration/implementation_ledger.json
```

Without a prompt-provided path, fall back to `../kmp-migration-orchestrator/scripts/validate_migration_artifacts.py`. Validator failure means the implementation node is incomplete.

Legacy reports may be rendered deterministically from the contract and ledger for UI compatibility. The migration agent must not spend implementation time producing them.

## Files

| File | Purpose | When to read |
|---|---|---|
| [workflow.md](workflow.md) | Vertical-slice topology, detailed steps, gates, and completion criteria | Before implementation |
| [bind.md](bind.md) | Budgets, mutation boundaries, retries, and degradation rules | Before dispatch and on failures |
| [roles/](roles/) | Four implementation and gate personas | Before each role dispatch |
| [dependencies.yaml](dependencies.yaml) | Startup skills/tools contract | At pre-flight |
| [references/](references/) | UI, production wiring, Harmony host, platform, and capability guidance | When the active slice triggers the matching topic |
