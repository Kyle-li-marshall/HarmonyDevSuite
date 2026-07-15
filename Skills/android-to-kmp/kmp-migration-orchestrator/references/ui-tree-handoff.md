# Embedded UI Contract Handoff

The authoritative UI handoff lives inside `migration_contract.json.uiContract`. Do not require a separately maintained UI tree.

## Analysis handoff

Populate:

- `screens` and `renderTree` with reachable Activities, Fragments, dialogs, pager pages, adapters, ViewHolders, item templates, custom views and overlays;
- `stateMatrix`, `bindings`, `events`, `navigation` and `resources` from XML plus runtime code;
- `criticalLayoutContracts` for relationships that a component list cannot preserve.

Inspect includes/merge, layout qualifiers, styles/dimensions, DataBinding/ViewBinding, adapter binding, visibility, translation, LayoutParams changes and navigation factories. A render tree that stops at a pager/list/container is incomplete.

Use critical layout contracts selectively for viewport anchors, overlays, sibling constraints, collapse/scroll topology, bounded regions and source-backed variants. Each item must name target requirements, forbidden flattening patterns, state rules when present, source evidence and acceptance ids.

## Implementation handoff

Read the embedded UI contract directly. Build the structural skeleton first, compile it, then add state-driven leaf content. Record every critical relation in `implementation_ledger.json.layoutMappings`; do not create a second UI mapping document.

## Validation handoff

Trace embedded UI facts to target symbols and independently validate every critical layout contract through `validation_result.json.layoutResults`. Component presence is insufficient when source behavior specifies position, overlap, scroll ownership, visibility rules or data/orientation variants.

Screenshots may supplement this handoff but are not a default prerequisite. Without comparable images, do not claim pixel parity.
