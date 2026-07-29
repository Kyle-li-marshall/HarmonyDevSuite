# Gate Enforcement And Evidence

Gate only `migration_contract.json`, `implementation_ledger.json`, and `validation_result.json`. Other files are inputs, raw evidence, loop control, or generated display projections.

## Evidence rules

- Cite Android path plus symbol/line for source facts.
- Cite target path plus symbol/source set for implementation facts.
- Require exact equality between contract, ledger and result acceptance-id sets.
- Bind each PASS check to the exact typed contract clause through `acceptanceCheckIds` and cover every required target.
- Record exact executed commands, cwd, target, phase, exit codes, raw logs and log SHA-256.
- Do not accept file existence, JSON validity, a role verdict, or compile success as behavior/UI proof.
- Keep validation read-only and independent from implementation claims.

Run commands through `run_validation_check.py` from `KMP shared contracts`. Do not hand-write successful check objects. A compile dimension may PASS only when every executable required target in `targetCapabilities.executionMatrix` has a successful check with the exact contracted compile command.

## Critical layout enforcement

For each `uiContract.criticalLayoutContracts` item:

1. Confirm its source evidence covers XML hierarchy/attributes and relevant runtime mutation code.
2. Confirm linked acceptance items reference the same layout contract id.
3. Confirm `implementation_ledger.json.layoutMappings` contains exactly one real target mapping.
4. Inspect parent/child topology, modifier/slot ownership, scroll ownership, state rules and variants in target code.
5. Execute and retain a `ui-structure` or `ui-runtime` check whose `layoutContractIds` contains the id.
6. Write exactly one `validation_result.json.layoutResults` entry.

Reject common false-positive mappings:

- viewport-anchored content emitted as an ordinary child of a scrolling `Column`;
- `FrameLayout`/layered content flattened into sequential rows;
- RelativeLayout/ConstraintLayout sibling relations replaced by source order;
- collapsing header, pager and tabs collapsed into one unbounded scroll owner;
- nested vertical scrollables or arbitrary fixed heights used to avoid constraints;
- source data/layout variants reduced to one hardcoded branch;
- a mechanism name in the ledger with no matching target structure.

## Harmony capability enforcement

For every required `platformCapabilityDecisions` item:

1. Verify the selected route and symbols against installed target SDK/library evidence.
2. Match exactly one `platformImplementations` entry with the same route.
3. Inspect the real OHOS/native/ArkTS files and production registration/binding; reject an interface, generated type or `expect/actual` pair without its implementation.
4. Require CAPI/CInterop linkage for `ohos_capi`, a real `.ets` host binding for `arkts_bridge`, and both for `hybrid_capi_arkts`.
5. Execute the declared runtime check when required and link it from exactly one `platformCapabilityResults` entry.

Compilation and HAP assembly alone do not prove a platform capability works.

## Visual capability boundary

Canonical migration gates cover source-backed structure, state, interaction and runtime behavior. Screenshot capture and pixel comparison belong to the standalone `kmp-ui-visual-aligner-node` capability and neither block nor upgrade the migration verdict.
