# XML to Compose Multiplatform Mapping

Use this guide after the Android analysis contract has combined XML with runtime behavior. The goal is behavioral and semantic parity, not a one-to-one widget rewrite.

## Structural mappings

- Linear/Frame/Constraint containers usually become the smallest suitable `Row`, `Column`, `Box` or custom layout; preserve measured intent, ordering and overlays.
- RecyclerView becomes a keyed lazy list/grid. Port adapter item identity, each ViewHolder binding, item states and actions.
- View visibility becomes conditional composition when removal is intended, or explicit visibility/alpha/layout handling when space must remain.
- SwipeRefreshLayout maps to the target-supported pull-refresh component; do not invent gesture handling if a verified cross-platform API exists.
- TextInput, checkbox, switch and selectable rows must preserve enabled/read-only/error/focus semantics and event timing.

## Build the skeleton first

Read every `uiContract.criticalLayoutContracts` item before writing leaf UI. Implement and compile the screen skeleton first: viewport anchors, fixed regions, bounded remaining-space content, overlays, sibling constraints, collapse behavior and scroll owners. Then fill state-driven content.

- Map `viewport_anchor` to a real anchored slot or alignment whose content is excluded/reserved correctly; never emit it as an ordinary child of a scrolling `Column`.
- Map `overlay` with `Box`, popup/layer APIs or an equivalent custom layout; preserve z-order and hit targets.
- Map `sibling_constraint` by preserving the relationship, not XML source order.
- Map collapsing headers, pagers and tabs as bounded cooperating regions; do not flatten them into one scroll stream.
- Implement every source-backed state/data/orientation variant. A single hardcoded channel/item/layout branch is incomplete.

Record one `implementation_ledger.json.layoutMappings` entry per contract with target file/symbol/source set, actual mechanism, state handling, scroll handling and gate evidence. A mechanism name without matching code does not satisfy the mapping.

## State and semantics

Use one state-driven render path for loading, content, empty, error and transient overlays. Preserve accessibility semantics, content descriptions, roles, touch targets and stable test identifiers. Navigation and snackbars are effects, not durable screen state.

## Measurement and scrolling

- Assign a single vertical scroll owner to each screen region. Do not place `LazyColumn` or another vertically scrollable child under `Column(Modifier.verticalScroll())`.
- Give lazy lists and tab/page content bounded constraints. In a fixed header + tabs layout, keep the root `Column` bounded and size `HorizontalPager` or the selected tab with the remaining `weight` rather than making the root vertically scrollable.
- Put headers that must scroll with list items inside the same lazy container using `item { ... }`. Do not solve nested scrolling with arbitrary fixed heights.
- Reject an arbitrary fixed height used to make pager/list measurement compile; preserve bounded remaining-space ownership instead.
- Audit every `LazyColumn`, `LazyVerticalGrid`, `verticalScroll`, pager and custom layout path on the actual device target; a successful compile does not validate runtime measurement constraints.

## Resources and platforms

Put cross-platform strings, images, colors and fonts in Compose Multiplatform Resources and use generated resource accessors from common code. Convert compatible vector/raster assets rather than replacing them with glyphs. Platform-only resources need an explicit adapter in `androidMain`, `ohosMain` or the corresponding platform source set.

Do not import Android `R`, Context, Drawable, View or lifecycle APIs into common source sets. When an API differs by platform, keep CMP rendering shared and isolate only the platform capability.

## Evidence

Compare all contracted states against baseline screenshots under the same viewport, density, font scale, locale and theme. Static mapping cannot prove custom drawing, remote images, animations or runtime measurement; retain device evidence requirements for those cases.
