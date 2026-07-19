---
name: kmp-test-validator-team
description: Independently and read-only validate an incremental Android-to-KMP migration from its contract, implementation ledger, source, target code, tests, builds and UI/device evidence.
metadata:
  version: "2.0"
  kind: team-skill
  roles: contract-checker,static-migration-auditor,build-test-runner,ui-evidence-runner,gap-router
---

# Independent KMP Migration Validator

This skill is read-only for Android source and target KMP production/test code. It validates implementation; it does not remediate, add tests, rewrite reports or turn unverifiable claims into PASS.

## Canonical inputs and output

- `.a2c/kmp-migration/migration_contract.json`
- `.a2c/kmp-migration/implementation_ledger.json`
- Android source root and current target KMP root
- raw implementation gate logs and optional Android baseline screenshots
- output: `.a2c/kmp-migration/validation_result.json`

The result is the only final validation fact source. Human-readable validation reports are projections of it.

## Roles

1. `contract-checker` validates both inputs, ensures every contract acceptance id has exactly one ledger entry and owning slice, and verifies every required Harmony capability decision has one matching platform implementation.
2. `static-migration-auditor` traces Android evidence to target symbols, verifies production wiring and the selected Harmony KMP-library/CAPI/ArkTS/hybrid binding, and scans for stubs/fakes/placeholders, Android APIs in common code, resource shortcuts and missing state/event/navigation paths.
3. `build-test-runner` executes existing focused tests and the contract's discovered build command for every required target. It records the actual command, execution status, exit code and raw log path.
4. `ui-evidence-runner` exercises all reachable contracted UI states and navigation paths. It compares screenshots only under matched configuration and never treats compilation as UI proof.
5. `gap-router` produces acceptance-addressed gaps, responsible layer and rerun commands for the implementation node. It never edits the target.

## Verdict policy

Final `PASS` requires all of the following:

- canonical inputs pass schema and semantic validation;
- every required acceptance item has a target trace and concrete production binding;
- all required commands were actually executed, exited zero and retained logs;
- each behavior acceptance is covered by an executed relevant test or stronger runtime evidence;
- each UI acceptance has runtime/device/screenshot evidence when the contract requires it;
- each critical layout contract has one PASS `layoutResults` entry backed by an executed `ui-structure` or `ui-runtime` check that traces actual target topology, state rules and variants;
- every non-blocked `platformCapabilityDecisions` item has one matching PASS `platformCapabilityResults` entry, real production binding and target files consistent with its selected route;
- every platform decision with `runtimeVerificationRequired: true` has an executed zero-exit runtime check named by that decision; compilation or an `expect/actual` declaration is not platform evidence;
- no required acceptance item is failed, skipped, unknown or blocked;
- no uncontracted production Stub/fake/sample fallback, placeholder screen, character icon or Android-only common-code dependency invalidates the path; an `accepted_fixture` must be authorized by the contract and linked from the ledger by `dependencyDecisionId`;
- each Harmony host contract has manifest/permission and window-policy traces plus executed `network-smoke`/`window-insets`/`window-fullscreen-transition` device evidence when required; dynamic full-screen must trace to ArkTS `setWindowLayoutFullScreen` and `setWindowSystemBarEnable` enter/restore calls;
- an `ohos_capi` route traces from the common boundary through the OHOS source set/native interop to installed SDK headers/libraries and symbols; an `arkts_bridge` route traces through generated/declared bridge surfaces to a real `.ets` host binding; a hybrid route proves both sides and their lifecycle/error semantics.

For every authorized behavior-preserving fixture, trace `CMP UI -> state holder -> repository interface -> fixture`, verify the debug/assessment-only binding and exercise every preserved state/event/navigation capability. Reject Composable-hardcoded sample content and a primary technical unavailable/error screen that bypasses the authorized UI path. Copy `missingCapabilities` and `userImpact` into `acceptedDifferences`, list unavailable checks in `notEvaluatedChecks`, and cite executed fixture-behavior evidence. A contract-scoped fixture may PASS its assessed behavior, but it must never make an unavailable real-network or platform capability appear executed.

For every incremental `source_derived_fallback`, trace `CMP UI -> state holder -> repository interface -> fallback`, verify it is authorized by a blocked decision's `migrationFallback`, uses the future production domain models, preserves the declared states/events/navigation, and leaves the real data/platform acceptance item blocked. Publish matching `migrationFallbacks` evidence and require final status `PARTIAL` or `BLOCKED`, never `PASS`. A default `BlockedRepository`, fixed `NotImplementedError`/`UnsupportedOperationException`, or primary technical unavailable/error screen is a repairable migration failure and must route to `incremental-migrate`.

`FAIL` means evidence proves nonconformance. `BLOCKED` means required evidence or infrastructure could not be executed, so correctness remains unknown. Missing screenshots must not fail non-visual scopes, but required visual parity without comparable evidence is `BLOCKED`, never PASS.

## Procedure

Follow [workflow.md](workflow.md) and the role files. Preserve all commands and logs even when a later gate fails. Do not reuse a status written by the migrator as validation evidence.

When the task prompt provides `KMP shared contracts` and `KMP foundation knowledge`, use those task-local copies as authoritative. Use the foundation catalog and API index when auditing whether dependency decisions and imports are real rather than guessed.

Validate the final result with the validator from `KMP shared contracts`:

```text
python3 <KMP shared contracts>/validate_migration_artifacts.py \
  --kind result <target>/.a2c/kmp-migration/validation_result.json
```

Without a prompt-provided path, fall back to `../kmp-migration-orchestrator/scripts/validate_migration_artifacts.py`. A result that fails this validation cannot be published as PASS.
