# Mifos Accounts KMP Benchmark Design

## Objective

Add one representative end-to-end Android-to-KMP benchmark case to the existing `kmp-migration-bench` suite. The case evaluates both migration dimensions:

- Android XML/View UI to shared Compose Multiplatform UI.
- Android-specific application logic to shared Kotlin Multiplatform logic.

The benchmark uses the Mifos Mobile accounts list flow because it combines a conventional Fragment/RecyclerView screen with state management, repository access, model mapping, error handling, and navigation.

## Benchmark Identity

- Case id: `mifos-mobile-accounts-list-detail-nav`
- Layer: `L3_MULTI_MODULE`
- Scope type: `project_slice`
- Source project: `openMF/Mifos-mobile`
- Source revision: the last verified buildable revision where the selected accounts-list flow is implemented with Android XML/View infrastructure.
- Reference revision: a verified buildable revision where the corresponding flow is implemented with CMP UI and KMP shared logic.

Both revisions must be pinned to immutable commit SHAs before the case is considered execution-ready. Branch names may be recorded for discovery but must not be the final reproducibility contract.

## Functional Boundary

### In scope

- Accounts-list screen entry point.
- Loading, populated, empty, and recoverable error states.
- Retry action after a load failure.
- Account row rendering and stable identity.
- Selecting an account and passing its account identifier to the detail destination.
- ViewModel or state-holder behavior for initial load and retry.
- Repository and API boundary required to load accounts.
- DTO-to-domain mapping and user-visible error mapping.
- Deterministic fixtures or mock transport for all required states.

### Out of scope

- Rendering or migrating the account-detail page body.
- Authentication and production session acquisition.
- Transfers, beneficiaries, transaction history, and offline synchronization.
- Live production-server availability.
- Unrelated Mifos features and modules.

The detail route is a boundary assertion only: the benchmark verifies navigation and the account id, then stops.

## Source-to-Target Expectations

The benchmark records explicit mappings for these migration units:

| Android source concern | KMP/CMP target concern |
| --- | --- |
| XML screen and item layouts | `commonMain` composables |
| Fragment screen controller | shared screen/component boundary plus thin platform entry point |
| RecyclerView Adapter/ViewHolder | `LazyColumn` item rendering |
| Android ViewModel and observable state | shared ViewModel/state holder using coroutine state |
| Android repository/API implementation | shared repository and KMP-compatible client boundary |
| Android DTO/model mapping | shared DTO/domain mapping |
| Navigation action and arguments | shared navigation event with account id |

Platform-specific entry points and transport engines may remain in platform source sets. UI state, business decisions, repository contract, domain models, and mapping logic must not be duplicated per platform.

## Evaluation Contract

### Required UI evidence

- UI tree or code-parity evidence for the accounts-list screen and row.
- Screenshots for loading, populated, empty, and error states when the execution environment supports capture.
- Evidence that retry is connected to a real state transition.
- Evidence that selecting a row emits navigation with the selected account id.

### Required logic evidence

- Deterministic tests for successful account loading.
- Deterministic tests for empty results.
- Deterministic tests for failure followed by retry.
- Mapping tests for fields visible in the account row.
- Navigation-event test for the selected account id.
- Source-to-target mapping covering UI, state, repository, API, and model layers.

### Targets

- `ohosArm64`: required.
- Android: optional reference signal.
- iOS: optional reference signal.
- Desktop and web: not applicable for the first case.

### Scoring weights

| Dimension | Weight |
| --- | ---: |
| API and logic parity | 25 |
| UI parity | 25 |
| Build and target readiness | 20 |
| Source-set correctness | 15 |
| Dependency migration | 10 |
| Code quality | 5 |

Reference alignment is represented through the UI and logic parity evidence rather than receiving a separate weight, so the total remains 100.

## Hard Gates

- The source and reference commits are immutable and verified.
- A slicing plan exists before conversion.
- The required `ohosArm64` target compiles.
- Shared UI for the selected flow resides in `commonMain`.
- Shared state, repository contract, domain model, mapping, and business behavior reside in KMP shared source sets.
- Loading, populated, empty, error, and retry behavior are verified deterministically.
- Account selection passes the correct account id.
- Static hard-coded accounts do not replace the in-scope repository behavior.
- Authentication or server availability is isolated with fixtures rather than silently bypassed.

## Integration

Add a benchmark YAML under `Platform/backend/benchmarks/kmp-migration-bench/benchmarks/` and register the case in `suite.yaml`. Reuse the existing pipeline without adding scenario nodes:

```text
benchmark-prepare
analyze
migrate
validate
benchmark-artifact-normalize
benchmark-score
```

The benchmark schema must accept the new contract, the suite loader must expose it to the existing benchmark selector, and automated tests must verify registration, weight totals, scope boundaries, required gates, and immutable revisions.

## Error Handling and Reproducibility

- Repository checkout failure is a preparation failure, not a migration score.
- A missing or non-buildable pinned revision blocks activation of the case.
- External backend failures do not affect the benchmark because account responses are fixture-backed.
- If the historical XML and CMP versions differ in visible product requirements, the case contract follows the intersection documented in the source-to-target mapping; differences must not be silently scored as migration failures.
- The case starts as `draft` until both commits, paths, build commands, and fixtures are verified. It becomes `active` only after the contract test and preparation smoke test pass.

## Verification

Implementation verification consists of:

1. Schema validation of the benchmark YAML.
2. A suite-registration test that resolves the case by id.
3. Contract assertions for weights, targets, in-scope states, hard gates, and pinned revisions.
4. A preparation smoke test that checks out both revisions and resolves the declared source/reference paths.
5. Existing backend benchmark and scenario tests to guard against regression.

