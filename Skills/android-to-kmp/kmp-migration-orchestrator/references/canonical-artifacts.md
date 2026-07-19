# Canonical Artifact Ownership

| Artifact | Writer | Meaning | Forbidden override |
|---|---|---|---|
| `migration_contract.json` | `android-project-analyst-team` | Source-backed scope, target capability snapshot, UI/behavior contracts, platform capability route decisions, slices and acceptance items | SPEC, UI tree or parity Markdown/JSON |
| `implementation_ledger.json` | `android-to-kmp-migrator-team` | Acceptance-to-target code, platform route implementations, production wiring, tests and executed slice gates | Migration report or role verdict |
| `validation_result.json` | `kmp-test-validator-team` | Independent static/runtime/build/test/platform evidence and final status | Migrator status, validation prose or legacy loop verdict |

All live under the task-private `.a2c/kmp-migration/` root. References inside artifacts should be relative to that root unless the field explicitly identifies Android or target source evidence.

Compatibility artifacts may be emitted at their historical paths, but the platform must gate the canonical artifact first. If a compatibility projection disagrees with a canonical fact, regenerate the projection; never edit the canonical artifact merely to match the projection.

An explicitly authorized JVM/Android dependency fixture remains within these three facts: `migration_contract.json` owns the `accepted_fixture` decision and impact, `implementation_ledger.json` owns its `dependencyDecisionId` binding, and `validation_result.json` owns the visible `acceptedDifferences` plus `notEvaluatedChecks`. No separate fixture report is authoritative.

An incremental source-derived migration seam uses the same ownership model without pretending production parity: `migration_contract.json` attaches `migrationFallback` to the proven blocked dependency and limits the renderable acceptance ids, `implementation_ledger.json` records `source_derived_fallback` plus `productionReadiness: blocked_by_dependency`, and `validation_result.json` publishes matching `migrationFallbacks` evidence with a non-PASS status. The unavailable production adapter remains blocked and replaceable at the declared boundary.

A Harmony system capability uses the same ownership chain: `platformCapabilityDecisions` selects and evidences the route, `platformImplementations` records its real CAPI/ArkTS/KMP-library/existing binding and target files, and `platformCapabilityResults` links independent runtime checks. Do not create a separate capability report or treat `expect/actual` as the implementation.
