# Workflow: Evidence-Driven KMP Migration Validation

## 1. Check the contract boundary

The `contract-checker` loads `migration_contract.json` and `implementation_ledger.json`, runs the shared validator for both, and checks:

- contract evidence paths still exist in Android source;
- target file/symbol references still exist;
- each acceptance item appears once in the ledger and keeps its owning slice;
- each required Harmony capability has exactly one `platformCapabilityDecisions` item and every non-blocked decision has exactly one route-matching `platformImplementations` item;
- required targets/build commands match the current KMP project;
- no `implemented` entry lacks tests, gate evidence or production wiring.

Invalid inputs yield `BLOCKED` with concrete artifact errors. Do not continue using legacy reports as substitutes.

## 2. Perform static source-to-target audit

The `static-migration-auditor` independently traces each acceptance item:

- source trigger/branch/state/side effect to target logic and tests;
- XML/runtime UI contract to CMP tree, state bindings, events, semantics and resources;
- each `criticalLayoutContracts` item to its real target parent/child topology, modifier/slot ownership, scroll owner, state rules and variants;
- navigation action and arguments to the real target integration seam;
- repository/service interface through DI/factory to a production implementation;
- common code through all required platform boundaries;
- each Harmony platform decision from its common boundary through the selected KMP-library, OHOS C API, ArkTS Bridge or hybrid route to the declared production binding and installed SDK symbols.
- Harmony full-screen transition through the CMP event bridge to ArkTS `window.Window` calls, including restoration of initial system bars/layout on exit; reject `fillMaxSize()` as host-window evidence.

Reject a route that ends at `expect/actual`, interface declarations, generated headers, bridge types or prose without the selected production implementation. For `ohos_capi`, inspect the native source/build linkage and declared SDK symbols. For `arkts_bridge`, inspect the `.ets` host call and generated/declared bridge surface. For hybrid routes, require both closures plus explicit error and lifecycle behavior.

Search relevant production source sets for stubs, fakes, fallback demo data, TODO/placeholder paths, character icons and Android-only APIs in common code. Record findings against acceptance ids.

For each detected fixture, require a matching `accepted_fixture` dependency decision and ledger `dependencyDecisionId`. Verify its behavior-preserving fixture binding stays behind `replacementBoundary`, is selected only for debug/assessment runtime, covers only authorized acceptance ids and preserves the declared capabilities through the real UI/state/repository path. Reject direct Composable sample data or a primary technical unavailable/error screen that bypasses that path. An unreferenced fixture is a failure.

For `source_derived_fallback`, require a blocked dependency decision with a matching `migrationFallback`, ledger `dependencyDecisionId`, `productionReadiness: blocked_by_dependency`, and the exact repository/use-case replacement boundary. Verify the fallback drives source-derived domain models through the real state/UI path and that the blocked production adapter is not represented by an always-throwing default binding. Missing or incorrect fallback wiring is `NEEDS_MIGRATION_FIX`, not an external-only blocker.

## 3. Execute behavior and target gates

The `build-test-runner` executes, rather than merely quotes:

- focused existing tests referenced by ledger entries;
- broader affected-module/common tests where practical;
- every contract `targetCapabilities.buildCommands` command.

For each check record id, acceptance ids, kind, exact command, `executed`, exit code and raw log path. A command not executed is blocked evidence unless an authorized fixture declares it in `notEvaluatedChecks`; then report it as an accepted difference. Never emit a successful `network-smoke` for deterministic data that made no real request. A zero exit code proves only what that command covers.

Execute every runtime check named by a platform capability decision when `runtimeVerificationRequired` is true. Write one `platformCapabilityResults` item per decision and link its evidence ids to those executed checks. Missing device/runtime infrastructure is `BLOCKED`; it does not turn an unverified implementation into PASS.

## 4. Execute UI and navigation evidence

The `ui-evidence-runner` validates each required state and user action on a runnable target. Capture stable screenshots and interaction evidence for loading/content/empty/error/transient states represented by the contract. Match viewport, density, font scale, locale, theme and controlled data with the Android baseline.

Use structural/semantic inspection when screenshots are not required. If a required runtime state cannot be produced, record `BLOCKED` for its acceptance id; do not infer it from preview code or a successful build.

For each critical layout id, execute a `ui-structure` or `ui-runtime` check, attach the id through `checks[].layoutContractIds`, and write exactly one `layoutResults` entry. A ledger mechanism string or successful compile is not evidence. Without comparable screenshots, limit the verdict to structural/behavioral UI fidelity and leave pixel parity not evaluated.

## 5. Route gaps without mutation

The `gap-router` groups static, build, test, UI and platform failures by `acceptanceId` and platform decision id. Each gap identifies source evidence, target evidence, responsible layer, user-visible impact and exact rerun commands. Platform layers use `harmony-capability-resolution`, `harmony-capi`, `harmony-arkts-bridge` or `harmony-production-binding` so the migration loop returns the defect to the correct implementation surface. This validator remains read-only; the implementation node owns fixes and a future validation run consumes its new ledger/logs.

## 6. Produce and validate the result

Write `.a2c/kmp-migration/validation_result.json` with one acceptance result per contract item, one layout result per critical layout contract, one platform capability result per decision, normalized checks containing raw evidence paths, an `acceptedDifferences` array, and `migrationFallbacks` evidence when used. Each migration fallback carries `dependencyDecisionId`, `missingCapabilities`, `userImpact`, `notEvaluatedChecks`, evidence ids and `replacementRequired: true`; its final status cannot be PASS. Derive `finalStatus` mechanically from the verdict policy; never accept a role's prose verdict as authority.

Run:

```bash
python3 ../kmp-migration-orchestrator/scripts/validate_migration_artifacts.py \
  --kind result .a2c/kmp-migration/validation_result.json
```

Only a schema-valid result with all required acceptance results PASS may report final PASS. Generate optional Markdown after validation from this result.
