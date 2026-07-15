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

The sole assessed-runtime exception is a contract-authorized `accepted_fixture` for an unavailable JVM/Android dependency. It must cite `dependencyDecisionId`, stay behind the declared `replacementBoundary`, cover only linked acceptance ids and preserve the capabilities listed by the contract. It is an accepted difference, never production parity.

## Required evidence

Trace the application entry to the screen, state holder and concrete repository/service. Record the binding in `productionWiring`, cite target symbols, execute focused tests and build every required target. For an authorized fixture, test every preserved behavior and retain evidence while leaving `missingCapabilities` unevaluated. If real wiring depends on unavailable external input and no fixture is authorized, mark the acceptance item blocked with the missing prerequisite and user-visible impact.
