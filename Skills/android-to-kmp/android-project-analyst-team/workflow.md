# Workflow: Android Feature to KMP Migration Contract

## Outcome

Compile exactly one canonical artifact at `.a2c/kmp-migration/migration_contract.json`. The workflow is read-only for both input projects.

## 1. Establish scope

- Read the feature selection tree and expand selected leaf nodes.
- Record entry points, required behavior, supporting dependencies, boundaries and explicit out-of-scope destinations.
- Preserve raw identifiers and original source paths so later evidence remains traceable.

Gate: at least one concrete entry point exists, or the contract is blocked with the missing selection recorded.

## 2. Inspect source and target

Run the following bounded analyses. They may be performed concurrently only when the execution environment supports it; their outputs are facts to merge, not deliverables.

### `source-closure-analyzer`

Start at each selected entry and recursively follow UI inflation/binding, includes, adapters and ViewHolder bindings, events, state owners, use cases, repositories, APIs/DAOs, resources, navigation and platform integrations. Stop only at a recorded scope boundary or an external dependency.

### `target-capability-analyzer`

Inspect the real target KMP project before proposing mappings. Discover modules/source sets, existing libraries, DI/production wiring, resources, navigation, required targets and executable Gradle tasks. Record limitations such as missing OHOS implementations.

For each JVM/Android-only dependency, check target reuse, the Harmony KMP foundation catalog, verified KMP replacements, an `expect/actual` implementation and a bounded port. Put evidence and outcomes in `alternativesChecked`. `accepted_fixture` is valid only with explicit `scenario_contract` or `user_instruction` authorization; deterministic-fixture requirements in scenario scope, acceptance criteria or known risks are scenario authorization, while explicit caller approval is user authorization. It must report preserved behavior, `missingCapabilities`, `userImpact` and the interface named by `replacementBoundary`.

For every Android system capability reachable from the scope, inspect the target Harmony SDK/API level, native headers/libraries, ArkTS declarations, existing `harmonyApp` host and OHOS source sets. Write one `platformCapabilityDecisions` item for each required Harmony capability. Check production routes in order: existing implementation, verified KMP library, OHOS C API, ArkTS Bridge, then hybrid CAPI/ArkTS. Record exact surface/symbol evidence and planned production files/binding; do not stop at an `expect/actual` boundary.

For an incremental UI-bearing slice, a dependency that remains `blocked` after those checks may carry a source-derived `migrationFallback`. Keep the production decision blocked, select only UI/state/interaction/navigation acceptance ids that can be exercised through source-derived domain models, and keep the real data/platform acceptance ids blocked. The fallback must preserve the real repository/state/UI boundary and declare replacement-required impact; it may not be used when a production alternative is available.

Gate: every required target has a source set decision and a discovered build command, and every required Harmony platform capability has a schema-valid production route or an evidence-backed blocker.

## 3. Derive contracts

### `behavior-contract-analyzer`

- Build `uiContract.renderTree` from XML plus runtime mutations, not XML alone.
- Build `uiContract.criticalLayoutContracts` for source-backed anchors, overlays, sibling constraints, scrolling/collapse topology and state/data/orientation variants that a render tree alone would lose; use an empty array when none exist.
- Record states, bindings, events, resources and navigation effects.
- Create behavior contracts with trigger, inputs, branch conditions, mutations, side effects, async/lifecycle semantics and expected state.
- Link each fact to `sourceEvidence`.

Gate: every selected user action and observable state is either contracted or explicitly unknown.
Every critical layout contract must cite source evidence, link affected acceptance ids in both directions and define target requirements plus forbidden flattening patterns.

## 4. Plan vertical slices

### `migration-slice-planner`

For each user-observable capability, define a vertical slice that can be implemented and gated independently. Order prerequisites explicitly. Assign acceptance items for behavior, UI, navigation, resources, production wiring and target builds.

An acceptance item must include:

- stable id and kind;
- source evidence ids;
- exactly one owning slice;
- machine-executable validation where possible;
- screenshot/device evidence when UI fidelity cannot be established statically.

Do not use “file exists”, “report says complete”, or JSON field presence as feature acceptance.
When a dependency uses `accepted_fixture`, assign every affected acceptance id to that decision so implementation and validation can report the accepted difference mechanically. Acceptance items must exercise the behavior-preserving fixture through the same state, event and navigation contracts as the future production adapter; a static sample render is not preserved behavior.
When a blocked dependency has `migrationFallback`, assign its renderable acceptance ids to the fallback and its real data/platform acceptance ids to the blocked production decision. They may share a slice, but the two readiness outcomes must remain distinct.

## 5. Compile and validate

Merge all facts into `.a2c/kmp-migration/migration_contract.json` using schema version `2.0`. Resolve contradictions against source code and target build configuration, and retain uncertainty explicitly.

Run:

```bash
python3 ../kmp-migration-orchestrator/scripts/validate_migration_artifacts.py \
  --kind contract .a2c/kmp-migration/migration_contract.json
```

Completion requires exit code 0. Report the canonical artifact path and unresolved blockers only. Human-readable reports, when requested, are rendered from this contract after validation.
