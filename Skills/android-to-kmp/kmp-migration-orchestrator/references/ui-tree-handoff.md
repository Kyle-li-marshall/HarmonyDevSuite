# UI Tree Handoff

Read this reference before Phase 1 when UI is in scope, and pass its contract through Phase 2 and Phase 3.

## Purpose

`ui_tree.json` is the canonical source-backed UI intermediate representation and implementation contract for UI-bearing migrations. It is not Compose-specific, XML-specific, or a loose screen inventory. If a source element renders pixels or receives user interaction, it belongs in `ui_tree.json` regardless of source technology.

It is:

- Phase 1 output from `android-project-analyst-team`.
- Phase 2 implementation checklist for `android-to-kmp-migrator-team`.
- Phase 3 fidelity audit checklist for `kmp-test-validator-team`.

## Required Artifacts

`ui_tree.json` is required for every migration scope that includes user-facing UI.

It is not applicable only when the requested scope has zero user-facing UI surfaces, such as a pure SDK/library, backend/data-only module, or build/CLI tooling module with no Activity, Fragment, View, Compose UI, WebView, widget, dialog, overlay, notification UI, or adapter-driven UI.

It is always applicable for Android projects or scopes using any of:

- XML layouts.
- ViewBinding or DataBinding.
- Imperative Android Views created or mutated in Kotlin/Java code.
- Activities, Fragments, Dialogs, BottomSheets, overlays, menus, toolbars, and player surfaces.
- RecyclerView/ListView/adapters and ViewHolder item templates.
- Jetpack Compose.
- WebView UI.
- Custom Views/canvas/shaders/animations.
- RemoteViews, Glance, widgets, and notification UI.
- Hybrid combinations of the above.

Common violation: do not mark `ui_tree.json` as not applicable because the source UI is XML/ViewBinding rather than Compose. View/XML is a primary supported input and must be represented.

Common violation: do not skip `ui_tree.json` and infer Compose UI from Activity, Fragment, or screen names. Names such as `MainFragment`, `KioskFragment`, `SearchFragment`, or `SettingsActivity` are not sufficient UI evidence.

When UI tree generation is required, Phase 1 must produce:

```text
.a2c/kmp-migration/nodes/phase1/reachable_ui_graph.json
.a2c/kmp-migration/nodes/phase1/ui_tree.json
.a2c/kmp-migration/nodes/phase1/ui_tree.schema.json
```

`ui_tree.schema.json` is a snapshot copy of the analyst team's `schemas/ui_tree.schema.json`, so future skill upgrades do not change the contract for an in-progress migration.

`reachable_ui_graph.json` is the source-backed reachability contract used to prevent container-only UI extraction. It must start from the requested scope entry points and recursively record every UI-bearing edge that can render pixels or receive input, including:

- Activity, Fragment, Dialog, BottomSheet, custom View, WebView, RemoteViews, Glance, and Compose entry points.
- Navigation helpers, fragment transactions, navigation graph destinations, route factories, deep links, and intent targets.
- `ViewPager`, `ViewPager2`, `FragmentStatePagerAdapter`, `FragmentPagerAdapter`, tab/page factories, and methods such as `getItem`, `createFragment`, or domain-specific tab factories such as `Tab.getFragment`.
- `RecyclerView`, `ListView`, `AdapterView`, paging adapters, concat/header/footer adapters, and each adapter's ViewHolder/item type.
- ViewHolder constructors, `onCreateViewHolder`, binding methods, generated binding classes, and every item layout XML inflated by those holders.
- Runtime layout selection branches such as compact/mini/list/grid/card modes, feature flags, orientation/layout qualifiers, and preference-controlled item modes.

For every dynamic edge, the graph must record source evidence, resolution status (`resolved`, `partial`, `blocked`, or `out_of_scope`), and the downstream UI artifact path or symbol. A graph that stops at a container such as `ViewPager`, `FragmentContainerView`, `RecyclerView`, `ListView`, or an adapter class without resolving its child pages/item templates is incomplete unless the unresolved edge is explicitly blocked or out of scope with impact.

The validation command and result must be recorded as evidence. A valid UI tree gate requires the command, exit code, and log path for:

```bash
node android-project-analyst-team/scripts/validate_ui_tree.mjs .a2c/kmp-migration/nodes/phase1/ui_tree.json
```

## Schema

Use `schemaVersion: 1.2`.

For 1:1 UI migrations, `ui_tree.json` must be a render contract, not only a structural tree. It must include top-level `reachableUiGraph` and `resourceGraph`, per-node `resolvedVisual`, and per-screen `stateMatrix` and `renderParity`. A structural tree without resolved resources, visual dimensions/styles, state mutations, and source-to-target render mapping is insufficient for visual parity.

The tree must cover XML, code-created Android Views, custom Views, adapters/list item templates, Compose, WebView, widgets, and hybrid screens. Each UI node should represent the concrete source component, not only its broad technology category.

For every node:

- `sourceKind` records where the node came from, such as `XML`, `CodeView`, `Compose`, `WebView`, `RemoteViews`, `Glance`, or `Unknown`.
- `type` records the real UI node/component type, such as `TextView`, `FrameLayout`, `ConstraintLayout`, `RecyclerView`, `ImageView`, `Toolbar`, `MenuItem`, `WebView`, `Text`, `Column`, `LazyColumn`, or a custom class name.
- `kind` remains a broad compatibility category for existing schema consumers. Do not use `kind` as the concrete component type.
- `view.className` or `compose.composable` should match `type` where applicable and include source evidence.

Imperative UI created in Kotlin/Java code must be represented too: `new View(...)`, `addView(...)`, `setContentView(view)`, runtime layout params, visibility/text/style mutations, click listeners, animations, custom drawing, and ViewHolder `bind` changes must appear as source-backed nodes, bindings, visual specs, or mutations.

For all UI technologies, the tree must capture source-evidenced:

- Screens and entry APIs.
- Composable names and hierarchy intent.
- Android view class names and XML/code hierarchy intent.
- Modifier chains.
- Modifier flow/ownership for composite or wrapper nodes, including where an incoming parent modifier is applied, where it is intentionally not applied, and which child/content node owns padding, fill, scroll, or size constraints.
- Parameters and slots.
- State reads and side effects.
- Visual specs: layout, style, motion, scroll/lazy list behavior, shape, color, typography, elevation, blur/shader/transition details.
- Resource refs: strings, drawables, image vectors, material icons, hardcoded literals, theme tokens, remote images.
- Data bindings and event bindings.
- Navigation routes, route params, transitions, shared elements, back behavior.
- Platform risks: Android-only APIs, custom navigation, custom transitions, Glance widgets, AIDL, TileService, WebView, reflection, shaders, blur, unmapped resources.
- Floating windows and widgets when present.

Container expansion rules:

- A `ViewPager`/`ViewPager2` node must include all source-backed page surfaces reachable from its adapter or page factory. If page count depends on persisted or remote configuration, include the default/fallback page set and record the dynamic source that can add/remove pages.
- A Fragment container node must include all statically or dynamically reachable child fragments for the requested scope, including fragment transactions and navigation helper targets.
- A `RecyclerView`/`ListView` node must include its adapter, each item view type, each ViewHolder class, each item layout template, and bind-time visual/data mutations.
- A reusable adapter item template such as a stream, playlist, channel, comment, notification, or settings row is an in-scope UI component when it appears in an in-scope screen, even if the adapter class is shared across other screens.
- If a dynamic child cannot be resolved statically, create an `UnknownDynamicUiEdge` node with source evidence, likely owners, impact, and a blocker. Do not replace it with a generic placeholder UI.

For Compose or Compose-targeted migrations, `modifierFlow` is required on any composite node, wrapper node, slot-owning component, screen content boundary, or component whose source uses a parent `Modifier` while also applying layout modifiers to children. This includes refresh/swipe wrappers, loading/empty/content wrappers, scaffold content, scroll/lazy containers, dialogs, bottom sheets, and reusable screen content composables. The field must state the wrapper contract, content contract, propagation classification, prohibited duplicate applications, and source evidence.

Example:

```json
"modifierFlow": {
  "wrapper": "default Modifier; do not pass parent content padding to LoadingContent wrapper",
  "content": "parent modifier is applied once to Column, then fillMaxSize and horizontal padding are added",
  "propagation": "contentOnly",
  "mustNotApplyTo": ["tasks.loadingContent.wrapper"],
  "notes": "Prevents Scaffold padding from being applied to both wrapper and Column.",
  "source": [{"path":"TasksScreen.kt","kind":"kotlin","symbol":"TasksContent","lineStart":143,"lineEnd":151}]
}
```

## Phase 1 Rules

`ui-analyst` must:

- Generate `.a2c/kmp-migration/nodes/phase1/reachable_ui_graph.json` for every UI-bearing scope and use it as the input coverage map for `ui_tree.json`.
- Generate `.a2c/kmp-migration/nodes/phase1/ui_tree.json` for every UI-bearing scope.
- Validate it with `android-project-analyst-team/scripts/validate_ui_tree.mjs`.
- Record the validation command, exit code, and log path in `.a2c/kmp-migration/nodes/phase1/ui-analyst.md` and `.a2c/kmp-migration/nodes/phase1/gate-audit.md`.
- Set coverage fields to `complete`, `partial`, or `blocked`.
- Explain missing or blocked UI evidence in `.a2c/kmp-migration/nodes/phase1/ui-analyst.md`.
- Report dynamic UI coverage counts in `.a2c/kmp-migration/nodes/phase1/ui-analyst.md`: page containers discovered/resolved, fragment factory edges discovered/resolved, RecyclerView/ListView surfaces discovered/resolved, adapters discovered/resolved, ViewHolder item types discovered/resolved, and item layout templates discovered/resolved.
- If the tree is marked not applicable, cite concrete source evidence that the requested scope has zero user-facing UI surfaces.

The leader must:

- Copy the schema to `.a2c/kmp-migration/nodes/phase1/ui_tree.schema.json`.
- Require the SPEC package to reference `ui_tree.json` as the authoritative UI contract for UI-bearing scopes.
- Prevent target implementation before the UI tree gate passes or is explicitly marked not applicable/blocked.

## Phase 2 Rules

`android-to-kmp-migrator-team` must receive:

- `ui_tree_path`: `.a2c/kmp-migration/nodes/phase1/ui_tree.json`
- `ui_tree_schema_path`: `.a2c/kmp-migration/nodes/phase1/ui_tree.schema.json`
- `reachable_ui_graph_path`: `.a2c/kmp-migration/nodes/phase1/reachable_ui_graph.json`

When UI is in scope:

- `spec-reviewer` checks that the reachable UI graph and tree exist for every UI-bearing scope, validate where validation scripts exist, are referenced by SPEC, and have coverage sufficient for the requested scope.
- `migration-aligner` maps every in-scope screen, node, state condition, resource, event, and navigation route to a target component, state holder, resource, handler, route, or explicit blocker.
- `migration-aligner` maps every resolved dynamic UI edge from `reachable_ui_graph.json`, including page adapter children and adapter/ViewHolder/item template surfaces, to target components or explicit blockers.
- `ui-implementer` implements every in-scope screen, node, Compose modifier/slot/state read/effect, binding surface, visual state, event, resource, adapter/list item surface, navigation trigger, widget, and floating window, or documents it as blocked/out of scope.
- `ui-implementer` must not implement a resolved `ViewPager`, `FragmentContainerView`, `RecyclerView`, `ListView`, or adapter-driven content area as a generic placeholder, prose/explanation panel, or empty card unless the corresponding dynamic children are source-backed empty/error/loading states or are explicitly blocked/out of scope.
- `ui-implementer` must follow `modifierFlow` instead of generic component conventions. If `modifierFlow.propagation` is `contentOnly`, the incoming parent modifier must not be passed to the wrapper/root named in `mustNotApplyTo`; if it is `wrapperOnly`, children must not reuse the same parent modifier chain; if it is `split`, each split must be source-backed and documented.
- `review-fixer` must lint layout equivalence for duplicate modifier application: the same incoming parent modifier, scaffold padding, safe-area/window inset padding, `fillMaxSize`, scroll, or size constraint must not be applied to both a wrapper and its descendant unless `modifierFlow.propagation` explicitly allows `wrapperAndContent` or `split` with source evidence.
- `validation-gate` compares `ui_impl_result` against the tree coverage.

When migration changes a container's layout semantics, such as `SwipeRefresh`/scrollable refresh container to `Box`/plain container, Phase 2 must write a modifier contract note in the relevant node report before implementation is accepted. The note must list affected call sites, old container behavior, new container behavior, and whether call sites must pass, withhold, or split the parent modifier.

Do not infer high-fidelity Compose UI from screen names alone. If `reachable_ui_graph.json` or `ui_tree.json` is missing, malformed, marked not applicable for a UI-bearing scope, or insufficiently covered for the requested scope, block migration until the UI contract is repaired or limit implementation to the source-backed nodes already covered by the tree.

## Phase 3 Rules

`kmp-test-validator-team` must use `ui_tree.json` for UI fidelity when available.

`fidelity-auditor` must compare migrated KMP UI against:

- Reachable dynamic UI graph edges.
- Screens and nodes.
- Compose modifiers, slots, and effects.
- Modifier flow/ownership, including absence of duplicate padding/fill/scroll/inset propagation across wrapper and child nodes.
- Visual specs.
- Resource refs.
- State conditions.
- Bindings and events.
- Navigation routes.
- Widgets and floating windows.

For each sampled UI-bearing screen, `fidelity-auditor` must trace at least one full source-to-target path from screen entry point to rendered leaf component. For list/page UIs, this means screen root -> dynamic child page/fragment -> list container -> adapter -> ViewHolder/item layout -> target Compose component. If no complete path exists for an in-scope rendered area, UI fidelity is `PARTIAL` or `BLOCKED`, not `PASS`.

If UI is in scope and `ui_tree.json` is unavailable, mark UI fidelity as `PARTIAL` or `BLOCKED` unless equivalent source-backed UI contract evidence is present.

For UI-bearing scopes, Phase 3 must cite source-backed UI contract evidence and target implementation evidence per required screen/state. Screenshots, visual diff, runtime recordings, or explicit manual visual notes are useful when already available, but the default validation path must not require APK installation, emulator driving, or screenshot capture.

The final validation report must summarize UI tree coverage, target evidence paths, optional runtime/manual evidence paths, and key missing item IDs.
