# Production Wiring Policy

An implemented acceptance item must be reachable through the target application's real production entry, dependency graph and navigation path.

## Forbidden completion shortcuts

- A `Stub`, Fake, mock, fixture, preview provider or sample JSON bound from a production source set.
- A test fake injected as the application's default repository or service.
- Silent fallback to demo content after network, database, credential or platform setup failure.
- A placeholder screen used for an out-of-scope navigation destination.
- A punctuation character, currency symbol or emoji used in place of an image/icon resource.
- A PASS claim supported only by file presence, comments, reports or an unrelated build.

Test doubles are allowed only under test sources, preview-only code or an explicitly debug-only source set. They must be injected explicitly and must not be selected by production factories or DI modules.

The assessed-runtime exception is a contract-authorized `accepted_fixture` for an unavailable JVM/Android dependency. It must cite `dependencyDecisionId`, stay behind the declared `replacementBoundary`, cover only linked acceptance ids and preserve the capabilities listed by the contract. It is an accepted difference, never production parity.

For incremental migration, a blocked production dependency may also carry a contract-owned `migrationFallback`. This is not a production implementation or accepted parity: it is a source-derived, replacement-required adapter that keeps only the listed UI/state/interaction/navigation acceptance ids renderable through the real repository boundary. The real data/platform item remains blocked and the final migration status cannot PASS.

## Behavioral fixture binding

The required runtime path is `CMP UI -> state holder -> repository interface -> accepted fixture`. Use source-derived models and implement every preserved loading, content, empty, error, retry, refresh, pagination and navigation-identity behavior named by the contract. Do not write fixture values directly in Composables.

The fixture must use an explicit debug/assessment-only factory, DI binding or source-set selection. It must not become a silent fallback after a production adapter fails. When this binding is authorized, render the migrated product UI and keep internal dependency diagnostics in canonical artifacts rather than using a technical unavailable screen as the primary UI.

A migration fallback follows the same UI/state/repository separation, uses the future production adapter's domain models, and is selected explicitly by the incremental migration factory. It must never be a runtime catch-and-fallback after production failure. `BlockedRepository`, fixed `NotImplementedError`/`UnsupportedOperationException`, and a primary technical unavailable screen are invalid integration shortcuts.

## Required evidence

Trace the application entry to the screen, state holder and concrete repository/service. Record the binding in `productionWiring`, cite target symbols, execute focused tests and build every required target. For an authorized fixture, test every preserved behavior and retain evidence while leaving `missingCapabilities` unevaluated. When real wiring depends on unavailable external input, keep the production acceptance item blocked with the missing prerequisite and user-visible impact; a contract-owned migration fallback may only complete its separately listed renderable items.
