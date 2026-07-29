# Artifact Contract

Keep exactly three canonical fact sources under `<task>/.a2c/kmp-migration/`:

```text
migration_contract.json
implementation_ledger.json
validation_result.json
```

The platform may retain preflight scope inputs, command logs, screenshots, loop-control files, or generated read-only reports. They are evidence or compatibility projections, never parallel facts.

## Ownership

- Analysis owns `migration_contract.json`: scope, source evidence, target capabilities, UI and behavior contracts, dependency decisions, `platformCapabilityDecisions`, slices and acceptance items.
- Implementation owns `implementation_ledger.json`: acceptance-to-target traces, production bindings, `platformImplementations`, tests, gates and critical layout mappings.
- Validation owns `validation_result.json`: executed checks, per-acceptance results, `platformCapabilityResults`, critical layout results, accepted differences and final status.

Never require an Agent to maintain SPEC Markdown, UI trees, parity matrices, role reports, migration reports, or validation reports alongside these files. Generate a read-only projection from the canonical JSON only when a UI or legacy consumer needs it.

All UI-node, behavior, critical-layout and platform mappings share the same lifecycle:
`not_started -> partial -> implemented`, with `blocked` reserved for a proven external constraint.
`partial.coveredAcceptanceIds` records the completed contribution. `blocked.blockerRefs` resolves
only to a blocked contract decision or an executed normalized probe receipt with a matching raw-log
SHA-256. A cross-slice behavior remains one mapping and accumulates partial acceptance
contributions; it is never duplicated or downgraded to blocked after another slice contributed.

## Contract closure

The canonical comparison is exact and bidirectional:

```text
contract acceptance ids
= ledger acceptance ids
= validation acceptance-result ids
```

Each acceptance id belongs to exactly one contract slice. The ledger entry and validation result must name that same owner slice. Missing ids are omitted generation, unknown ids are extra generation, duplicate ids are ambiguous generation, and a mismatched slice is misplaced generation.

For UI mappings, layout XML uses `targetPolicy: compose_structure`. Every other in-scope resource
has owning `usageNodeIds`, is linked from the owning node, and appears exactly once in an
implemented node's typed `resourceMappings` with concrete target refs.

Every PASS acceptance result must close each typed `acceptanceItems[].validation[]` check for every `requiredTargets` value. Actual checks name the exact clause through `acceptanceCheckIds`; matching only an acceptance id or check kind is insufficient.

For active-slice control, `work_packet.requiredChecks` is a derived four-field projection
(`acceptanceId`, `acceptanceCheckId`, `kind`, `target`). It carries no oracle and creates no new
fact source. Slice acceptance results reference normalized receipts through `checkIds`. Add one
scoped proof only when the acceptance owns behavior, UI, layout or platform semantics; the proof
names the contract subject, covered contract refs and supporting check ids.

## Critical UI layout facts

Keep high-risk layout semantics inside `migration_contract.json.uiContract.criticalLayoutContracts`. Use an empty array when none are present. Create contracts only for source-backed behavior that a component inventory would lose, including:

- viewport anchors and bottom/top bars;
- overlapping or z-ordered children;
- sibling/constraint relationships;
- collapsing headers, pagers and bounded remaining-space regions;
- scroll ownership and nested-scroll behavior;
- orientation, window-size or data-dependent variants;
- runtime visibility, translation or layout-parameter mutations.

Every critical layout contract must link source evidence and acceptance ids in both directions. `implementation_ledger.json.layoutMappings` must contain one mapping per contract. `validation_result.json.layoutResults` must contain one independently checked result per contract.

## Harmony system capability facts

Keep every required Harmony capability in the same three facts. Analysis chooses one evidence-backed route in `platformCapabilityDecisions`, including installed SDK symbols, planned target surfaces, production binding and runtime checks. Implementation records the matching real route/files/binding in `platformImplementations`. Validation records independent runtime evidence in `platformCapabilityResults`.

An interface or `expect/actual` declaration does not close this chain. CAPI routes require native/CInterop linkage, ArkTS routes require a real `.ets` host/bridge binding, and hybrid routes require both. A production route without implementation is a migration defect; a proven unavailable SDK/device/signing prerequisite is BLOCKED.

## Evidence

Use source paths plus symbols/lines, target paths plus symbols, exact commands and raw logs. Every command check records `cwd`, `target`, `executionPhase`, exit code, log path and `logSha256`. Bundle validation rejects missing or modified logs. File existence, a prose claim, a ledger status, or a zero-exit compile alone does not prove UI structure or behavior.

Screenshots are not canonical migration artifacts. When explicitly requested, `kmp-ui-visual-aligner-node` owns its references, captures and comparison reports separately. Migration reports structural and behavioral UI fidelity only and never claim pixel parity.
