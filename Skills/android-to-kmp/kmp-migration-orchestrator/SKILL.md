---
name: kmp-migration-orchestrator
description: Shared schemas, semantic gates and routing rules for the real Android analysis, KMP implementation and independent validation nodes. Use for whole-workflow coordination, not inside an isolated node.
---

# KMP Migration Shared Contract Owner

This skill is the shared contract owner for full and incremental Android-to-KMP workflows. It does not duplicate the detailed work of the three real node skills and must not be activated inside a single-node execution.

## Canonical fact flow

1. `android-project-analyst-team` reads Android source plus the existing target KMP project and writes `.a2c/kmp-migration/migration_contract.json`.
2. `android-to-kmp-migrator-team` implements dependency-ordered vertical slices and writes `.a2c/kmp-migration/implementation_ledger.json`.
3. `kmp-test-validator-team` independently validates source, target, tests, builds and UI evidence, then writes `.a2c/kmp-migration/validation_result.json`.

The platform may route these artifacts between isolated node agents. Each node may read the schemas and validator in this skill without invoking this orchestration workflow.

## Shared assets

- [references/canonical-artifacts.md](references/canonical-artifacts.md)
- [assets/migration_contract.schema.json](assets/migration_contract.schema.json)
- [assets/implementation_ledger.schema.json](assets/implementation_ledger.schema.json)
- [assets/validation_result.schema.json](assets/validation_result.schema.json)
- [scripts/validate_migration_artifacts.py](scripts/validate_migration_artifacts.py)

Run the semantic validator at every node boundary. JSON parsing or required-field presence alone is not a valid gate.

## Routing invariants

- Analysis is read-only and owns scope/source/target/acceptance facts.
- Implementation may edit only the target KMP workspace and owns provisional code-to-acceptance mappings.
- Validation is read-only and owns final PASS/FAILED/BLOCKED evidence.
- Validation failures route back by acceptance id, owning slice, responsible layer and rerun commands. The validator never applies fixes itself.
- Every required Harmony system capability closes through `platformCapabilityDecisions` -> `platformImplementations` -> `platformCapabilityResults`. `expect/actual` is only a boundary; it is not a selected production route or proof of implementation.
- Production Harmony routes are `reuse_existing`, verified `kmp_library`, `ohos_capi`, `arkts_bridge`, or `hybrid_capi_arkts`. Each route names installed SDK/API evidence, real target files and binding, and required runtime checks. Missing implementation routes back to migration; unavailable external infrastructure remains BLOCKED.
- MPCore back handling is the conditional capability `system.navigation.back`, not a mandatory workflow phase. When applicable it closes through the same three artifacts, uses `reuse_existing` only for evidenced installed controller/handler APIs, and requires a single ArkTS-to-KMP dispatch plus a non-recursive host/system fallback.
- A downstream node never reconstructs or silently repairs source evidence, scope, behavior, slices, acceptance items or contract shards. During remediation only, an explicit `contract_route_revision_required` issue may revise the named platform decision's target-route fields after installed target evidence disproves the route; the control plane validates and records an amendment audit.
- A fixture is valid only when analysis owns an explicit `accepted_fixture` decision, implementation cites its `dependencyDecisionId`, and validation publishes the matching accepted difference. Otherwise it is an implementation failure.
- For an incremental UI-bearing slice whose real platform dependency is proven `blocked`, analysis may attach a `migrationFallback` to that blocked decision. This is a source-derived, replacement-required migration seam: implementation may complete only its listed UI/state/navigation acceptance ids through `source_derived_fallback`, must keep production readiness blocked, and validation must publish matching `migrationFallbacks` evidence with a non-PASS final status.
- A migration fallback never changes the real dependency decision from `blocked`, never satisfies the blocked data/platform acceptance item, and must not surface a technical unavailable/error screen as the default migrated UI.
- Final PASS can only come from schema-valid `validation_result.json` backed by executed zero-exit checks and PASS for every required acceptance item.
- Exhausting the bounded remediation budget with readable artifacts is a `PARTIAL` handoff, not a terminal execution failure. Preserve working code, the latest gap report and resumable fix scope; reserve terminal failure for unusable/corrupt control artifacts or an unrecoverable agent/process failure.

## Compatibility projections

Existing Suite consumers may still need SPEC Markdown, UI tree, parity matrices, migration reports, validation gap files or rendered reports. Treat each as a compatibility projection generated from the three canonical facts. A projection may aid display or older tooling, but it cannot override the contract, ledger, raw command evidence or validation result.

## Target-specific references

Read these only when the contract indicates they apply:

- [references/harmonyos-targets.md](references/harmonyos-targets.md)
- [references/harmonyos-runtime-packaging.md](references/harmonyos-runtime-packaging.md)
- [references/kmp-networking-engine-compatibility.md](references/kmp-networking-engine-compatibility.md)
- [../android-to-kmp-migrator-team/references/harmony-system-capability-routing.md](../android-to-kmp-migrator-team/references/harmony-system-capability-routing.md)

Feature selection and scope binding remain platform preflight inputs. Once compiled, their required facts live in `migration_contract.json`; downstream nodes should not maintain a second scope truth.
