# Embedded UI Contract Handoff

The authoritative UI handoff is `migration_contract.json` schema `3.0`. Do not maintain a parallel UI tree.

## Analysis handoff

Treat selected files as discovery seeds, not the complete UI boundary. Build `sourceManifest` first:

- hash every `sourceEvidence` file and record the source revision;
- classify all evidence as reachable from explicit entry evidence;
- record typed closure edges for code calls, layout inflation, ViewBinding, XML includes, menus, dialogs, adapters, rows, pager pages and navigation;
- keep unresolved references explicit. Do not silently drop them.

Expand the UI skeleton top down from each Activity, Fragment, route, inflated layout or code-created root.
Map UI nodes to logic chains bottom up through bindings, handlers, state owners and behavior contracts.

Populate one object per `uiContract.screens` entry. Every screen owns:

- one recursive `root`;
- zero or more `attachments` for drawers, dialogs, menus, overlays, headers, list items and pager pages;
- references to its state machines, navigation contracts and acceptance items.

Do not place menu actions, dialogs or off-screen reusable rows into the visual child hierarchy unless Android actually parents them there.

Every recursive node records `id`, `name`, `nodeKind`, `viewClass`, `analysisStatus`, structured `source`, `initialVisibility`, `layout`, `presentation`, `bindings`, `events`, `stateEffectIds`, `capabilities` and object-valued `children`.

- `source.primaryEvidenceId` and `selector` locate the source fact. `addedByEvidenceId` records cross-file/code insertion.
- `layout.size` records structured width/height modes and constraints. `layout.rawAttrs` preserves every non-`tools` XML attribute except `android:id`, with namespace and raw value. `layout.resolvedAttrs` records independently resolved style/resource values when available.
- `presentation.purpose` and `appearance` are optional summaries for agent readability, never substitutes for source/layout/resource facts.
- Events reference typed `behaviorContracts`; do not encode behavior as prose steps on the node.
- List, tab, animation, tracking and formatting semantics belong in typed `capabilities`. List item/empty-state references must close to attachments/states; each tab item records its title reference, optional content surface and source evidence.

State belongs in `stateMachines`. Each state effect names one node and exact changed properties. Every effect is linked back from that node's `stateEffectIds`. Navigation is a typed edge with source screen, destination kind, arguments, trigger behavior and source evidence.

Populate `layoutClosure` for every in-scope `res/layout` evidence item. Follow root layouts into includes, NavigationView headers, dialogs, list rows, adapter/ViewHolder templates, nested fragments and pager pages. Every mapped XML element must occur in exactly one screen root or attachment tree.

Use `criticalLayoutContracts` only for relationships a node inventory cannot preserve: viewport anchors, overlays, sibling constraints, scroll/collapse topology, adaptive variants and runtime layout mutation.

## Implementation handoff

Implement screen roots and attachments top down. Preserve hierarchy, visibility, every `layout.rawAttrs` property, resolved resource identity, state effects, events and typed capabilities. Follow behavior/data/navigation references rather than inventing local UI behavior.

Record one `implementation_ledger.json.uiNodeMappings` entry per node. `mappedAttrs` exactly covers `layout.rawAttrs`; targets identify real files and symbols. The ledger is a migration claim, not validation proof.

## Validation handoff

Validate generated source independently of ledger claims. For every node, `validation_result.json.codeAudits` names the inspected target file/symbol, contracted attrs/state/events verified there and executable evidence. Final PASS requires complete PASS code-audit coverage.

For every `targetPolicy: compose_resource` resource, reuse the existing contract facts instead of
adding a visual contract: resolve its source resource name and kind, require a real target
`composeResources` file, the generated `Res.<kind>.<name>` accessor, and a consumer API appropriate
to the kind (`painterResource` with `Icon`/`Image`, `stringResource`, or `Font`). A `Text` literal,
character icon, resource-name placeholder, `*UiRegistry` or `*UiRef` cannot satisfy resource
mapping. Source drawable XML must have a `<vector>` root and no attribute value beginning with
`@` or `?`; resolve fixed dependencies and express dynamic tint in Compose. Runtime UI coverage contains structural screen/surface/node ids only; it never substitutes
for this static resource trace.

Report compile, package, install, runtime, UI structure, behavior, data and navigation status separately in `dimensionResults`. A required dimension cannot be hidden by a successful compile.

This handoff proves source-backed structural and behavioral UI fidelity, not pixel parity. Screenshot capture and comparison are a separate `kmp-ui-visual-aligner-node` workflow and do not alter the canonical migration verdict.
