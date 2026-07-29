# Embedded UI And Logic Parity

Keep parity facts inside `migration_contract.json`; do not maintain separate parity matrices or behavior-contract files.

## UI parity

Use `uiContract` plus UI acceptance items to cover screens, reachable dynamic children, states, resources, visible field bindings, interactions, navigation effects and critical layout behavior.

For complex XML/View screens, record `criticalLayoutContracts` for anchors, overlays, sibling constraints, scrolling/collapse behavior, bounded content and state/data/orientation variants. A component inventory without these relations is not sufficient UI evidence.

## Logic parity

Use `behaviorContracts` plus behavior acceptance items to cover triggers, inputs, branches, mutations, side effects, observed execution mode, any source-backed execution details, lifecycle behavior, error handling and expected results.

Every stable call-edge, data-flow, outcome and effect id must map to target code and reappear in the independent behavior audit.

## Cross-phase closure

- Analysis links every parity fact to source evidence and an owning acceptance item/slice.
- Implementation links each acceptance item to target code and production wiring in `implementation_ledger.json`; critical UI relations additionally use `layoutMappings`.
- Validation writes executed evidence and per-acceptance results to `validation_result.json`; critical UI relations additionally use `layoutResults`.
- Required Harmony capabilities additionally close through `platformCapabilityDecisions`, route-matching `platformImplementations`, and runtime-backed `platformCapabilityResults`. A common boundary without its production actual is incomplete.

Compilation, report text and component presence do not prove structural or behavioral parity. Pixel parity is outside the canonical migration contract and is evaluated independently by `kmp-ui-visual-aligner-node`.
