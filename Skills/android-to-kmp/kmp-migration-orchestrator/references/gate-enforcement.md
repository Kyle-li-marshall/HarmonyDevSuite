# Gate Enforcement And Evidence

Gate only `migration_contract.json`, `implementation_ledger.json`, and `validation_result.json`. Other files are inputs, raw evidence, loop control, or generated display projections.

## Evidence rules

- Cite Android path plus symbol/line for source facts.
- Cite target path plus symbol/source set for implementation facts.
- Record exact executed commands, exit codes and raw logs.
- Do not accept file existence, JSON validity, a role verdict, or compile success as behavior/UI proof.
- Keep validation read-only and independent from implementation claims.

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

## Visual evidence boundary

Comparable screenshots and pixel scoring are opt-in. The default gate can PASS structural/behavioral UI fidelity using source-to-target topology plus executed checks, but must record pixel parity as not evaluated.
