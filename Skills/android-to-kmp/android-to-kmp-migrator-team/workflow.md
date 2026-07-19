# Workflow: Production Android-to-KMP Slices

## 1. Preflight

Read `.a2c/kmp-migration/migration_contract.json`, validate it, then compare its target capability snapshot with the current KMP workspace. Stop on schema failure, missing source evidence, changed required targets or invented build commands.

Create `.a2c/kmp-migration/implementation_ledger.json` with one `not_started` entry per acceptance item. Do not create parallel role reports.

## 2. Select the next vertical slice

Choose the first slice whose dependencies are satisfied. Inspect its source evidence directly before editing. Confirm the acceptance items cover behavior, UI/resources, navigation, production wiring and required targets as applicable.

## 3. Implement in dependency order

Keep every step scoped to the selected slice:

1. **foundation** — minimal Gradle/source-set/platform seams required by the contract; reuse existing target choices. For Harmony targets, read `harmony-system-capability-routing.md`, implement each selected `platformCapabilityDecisions` route, and close `module.json5` permissions and window host policy. Keep window calls in the ArkTS host; expose only the smallest typed event bridge needed for CMP to request a contracted runtime transition.
2. **data/domain** — models, parsers, use cases, repository contracts and real production implementations. For an authorized `accepted_fixture`, implement a behavior-preserving fixture behind `replacementBoundary`, retain the `dependencyDecisionId`, and keep fixture values out of Composables. For an incremental blocked dependency with `migrationFallback`, keep the production adapter blocked and implement the source-derived replacement-required adapter behind the same production interface.
3. **state** — state holder, events, async/lifecycle behavior and one-shot effects with focused tests.
4. **CMP UI/resources** — compile the contracted layout skeleton first, then add semantic components, all states/variants, bindings, events, navigation calls and cross-platform resources. Map every `criticalLayoutContracts` id in `layoutMappings`. An authorized fixture renders the migrated product UI; do not expose a primary technical unavailable/error screen for its dependency.
5. **integration** — real DI/factory/navigation entry registration and platform actuals for every required target. Select an authorized fixture only through an explicit debug/assessment binding. Select a contract-owned incremental migration fallback explicitly through the repository factory; the future production adapter must replace only that binding without changing UI, state or navigation code. Never bind an always-throwing unavailable implementation.
6. **slice gate** — tests, target builds, platform implementation closure, current HAP packaging, capability runtime evidence and UI evidence where required.

Do not split these into independent “completed” layer phases: a slice remains `not_started` or `partial` until the observable path reaches production integration.

## 4. Gate the slice

Follow [roles/slice-gate.md](roles/slice-gate.md). At minimum:

- run focused common tests for the slice;
- run the contract’s discovered build command for every required target;
- verify every non-out-of-scope `platformCapabilityDecisions` item has one matching `platformImplementations` entry whose route, files, production binding and SDK symbols agree with the contract;
- run Harmony `network-smoke`, `window-insets` and `window-fullscreen-transition` device checks when named by `platformContracts`; HAP assembly is not a substitute. Do not run or claim a check listed by an accepted fixture as not evaluable;
- scan changed production source sets for stubs, fake/sample fallback data, TODO placeholders, Android APIs in common code and character icons;
- reject `BlockedRepository`, fixed `NotImplementedError`/`UnsupportedOperationException`, and any default binding that deterministically converts a migration dependency gap into the primary technical error UI;
- verify each event reaches state or a one-shot effect and each rendered field is state/resource-backed;
- for an authorized fixture, exercise every declared preserved state and navigation identity through repository/state APIs and list real network/extraction checks in `notEvaluatedChecks` rather than running fake smoke checks;
- verify every critical layout mapping preserves target topology, modifier/slot ownership, scroll ownership, state rules and variants; compilation alone is insufficient;
- when a baseline screenshot exists, capture comparable target states and retain evidence paths;
- when runtime UI evidence is unavailable, keep UI acceptance unverified for the validator rather than claiming parity.

On failure, fix within the current slice and rerun the failing command. Record the final executed commands and logs, including failed attempts when useful for diagnosis.

## 5. Update the ledger

Mark an acceptance item `implemented` only after its code path is integrated and slice gates pass. Record target file/symbol/source-set, concrete production binding, tests and gate log paths. For an authorized fixture, record `implementationKind: accepted_fixture` and its `dependencyDecisionId`. For a contract-owned incremental migration fallback, only its listed renderable items may be `implemented`; record `implementationKind: source_derived_fallback`, the blocked decision id and `productionReadiness: blocked_by_dependency`, while the real data/platform item remains `blocked`. Never downgrade a required item silently.

Maintain `layoutMappings` alongside acceptance entries. Use exactly one mapping for each `criticalLayoutContracts` id; keep `partial` or `blocked` when source state rules, variants, scroll behavior or structural relationships remain unimplemented.

Validate after every completed slice:

```bash
python3 ../kmp-migration-orchestrator/scripts/validate_migration_artifacts.py \
  --kind ledger .a2c/kmp-migration/implementation_ledger.json
```

Repeat until all contract slices are implemented or explicitly blocked. Hand the contract, ledger, changed target and raw logs to the independent validator.
