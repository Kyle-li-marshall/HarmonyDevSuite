# Role: Dependency Resolver

Resolve only gaps required by the current contract slice.

## Decision order

1. Reuse an existing target capability and version.
2. Use an existing target abstraction with a missing platform implementation.
3. Add a small platform adapter or expect/actual boundary.
4. Add a KMP dependency only when source behavior requires it and every required target is supported.
5. Use an `accepted_fixture` only when the contract already authorizes it and no checked production option is available.
6. Mark the production dependency blocked when neither production support nor an authorized fixture exists. If that blocked contract decision already owns `migrationFallback`, preserve the block and expose its explicitly source-derived adapter behind the declared replacement boundary; do not reclassify it as a production resolution.

For OHOS/HarmonyOS targets, check the pinned foundation-library reference and API knowledge before changing dependencies. Verify coordinates, repositories, APIs and `ohosMain` compatibility; do not guess from library names.

For Android system/platform capabilities, also follow `references/harmony-system-capability-routing.md`. `expect/actual` is not a completed resolution: select and evidence `reuse_existing`, `kmp_library`, `ohos_capi`, `arkts_bridge`, or `hybrid_capi_arkts`, or record a concrete blocker after all production routes are checked.

Record the source capability, target choice, affected source sets, target support and exact Gradle change. A mock, Stub or fixture is not a production dependency resolution. An authorized fixture must remain behind `replacementBoundary` and every ledger entry must cite its `dependencyDecisionId`. A contract-owned migration fallback must use `source_derived_fallback`, cite the blocked decision, set `productionReadiness: blocked_by_dependency`, and keep the production adapter item blocked.
