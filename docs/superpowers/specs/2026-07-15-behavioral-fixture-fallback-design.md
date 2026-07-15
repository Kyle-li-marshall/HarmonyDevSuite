# Android-to-KMP Behavioral Fixture Fallback Design

## Goal

When an in-scope Android/JVM dependency has no viable KMP/OHOS implementation, keep the migrated CMP UI and its state/navigation logic usable in benchmark and explicitly authorized debug assessment builds. Replace only the unavailable repository or adapter with deterministic data, and report the missing production capability through the three canonical migration artifacts.

## Decision

Use the existing `accepted_fixture` protocol. Do not add a fourth report, a second schema or a NewPipe-specific exception.

An analyzer may choose `decision: accepted_fixture` only when:

1. the scenario contract or user instruction explicitly authorizes deterministic fixture data;
2. the dependency is incompatible or unavailable on a required target;
3. target reuse, foundation libraries, verified KMP replacements, `expect/actual` and a bounded port were checked with evidence; and
4. no production alternative is available inside the selected scope.

A benchmark `scope.in_scope`, acceptance requirement or known-risk statement that explicitly requires deterministic repository/extractor fixtures counts as `allowedBy: scenario_contract`. A user instruction requesting simulated data for migrated UI counts as `allowedBy: user_instruction`.

## Runtime behavior

The implementation must preserve the real path:

`CMP UI -> state holder -> use case/repository interface -> fixture implementation`

The fixture belongs behind `replacementBoundary` and is injected only for the contract-authorized debug/assessment runtime. It must preserve the source-derived models and every declared behavior needed by affected acceptance items, such as loading, populated, empty, failure, retry, refresh, pagination and navigation identity.

The UI must not hardcode fixture values in Composables. When an authorized fixture exists, it must not replace the migrated screen with a primary technical error such as “JVM library unavailable”. Product-facing empty/error states remain testable through fixture-controlled outcomes; dependency diagnostics remain in migration artifacts.

Production parity is not claimed. A release/production adapter remains a separate replacement seam for the future real KMP/OHOS library.

## Canonical evidence

- `migration_contract.json` owns the `accepted_fixture` decision, authorization, alternatives, preserved and missing capabilities, user impact, replacement boundary and affected acceptance ids.
- `implementation_ledger.json` records `implementationKind: accepted_fixture`, `dependencyDecisionId`, concrete binding, target symbols and behavior tests.
- `validation_result.json` records the matching accepted difference and `notEvaluatedChecks`; real network/extraction checks cannot be reported as passed.

Generated read-only reports must surface the accepted difference. The installed debug UI does not need to expose internal dependency names.

## Scope

This policy applies to both benchmark migration and Android incremental migration when authorization exists. It does not authorize silent demo fallback after an unexpected production failure, static sample screens, fake network success, actual playback claims or fixtures for dependencies with an available production replacement.

## Verification

Prompt contract tests must prove that `accepted_fixture` is present in the dependency decision set and that behavior-preserving repository fixtures are preferred over technical unavailable screens when authorized. Skill contract tests must prove the analyzer, implementer and validator describe the same authorization, runtime and reporting protocol. Existing schema/semantic validator tests continue to reject unapproved fixtures and false production evidence.
