# Android XML to CMP Analysis Reference

XML is only the initial render declaration. The migration contract must describe the screen users can observe at runtime.

## Trace the complete UI

- Resolve `<include>`, `<merge>`, ViewStub, NavigationView `app:headerLayout`, menu XML, dialog/list row XML, adapter item templates, styles, themes, dimensions, strings, colors, selectors and drawables.
- Treat an included layout as part of the mapped parent's structural closure; it cannot be marked out of scope while the parent remains mapped.
- Resolve each ViewBinding/DataBinding class back to the concrete layout XML that generated it. Generated binding fields and listener methods are cross-checks, not substitutes for reading the layout.
- Follow ViewBinding/DataBinding expressions and custom BindingAdapters.
- For lists, inspect the adapter, every ViewHolder, row XML, item identity, click/long-click actions, empty handling and pagination. Represent row XML as a `list_item` attachment with a recursive source-backed root, and reference that surface from the list capability.
- Search Fragment/Activity/custom-view code for every runtime mutation: visibility, enabled state, text, image, tint, alpha, selection, focus, animation and layout changes.
- Follow accessibility content descriptions, test tags and touch targets.
- Trace navigation actions, destination arguments, result callbacks and back behavior.

## Build the contract

Represent each screen's actual root hierarchy and keep detached surfaces in `attachments`. Each node retains structured source evidence, view class, raw/resolved layout facts, bindings, events, state-effect references and typed capabilities. Distinguish persistent screen state from one-shot effects such as navigation, snackbar and permission launch.

Derive parent/child grouping, sibling order and declared initial visibility from XML or explicit code-created/Compose construction. Use runtime mutations to add state transitions. A listener registration proves that a view has an event; it does not prove which panel owns the view or whether that panel is initially visible.

Map strings, images, fonts and colors to Compose Multiplatform Resources when they are cross-platform. Android-only resources or platform services require a platform boundary; common code must not depend on Android `R` identifiers. Preserve every non-`tools` XML attribute except `android:id` in `layout.rawAttrs`; put resolved style/resource values in `layout.resolvedAttrs`.

Declare layout XML as `targetPolicy: compose_structure`. For every other in-scope resource, populate
`usageNodeIds` and add the same resource id to each owning node's
`presentation.resourceRefs`. A runtime-populated list, grid, pager or tab container must
also record the source-backed item/content provider as a binding or typed capability.

For every drawable XML, inspect the root kind and transitive attribute references. A
`compose_resource` vector must record each `@color`, `@dimen`, `@drawable`, `@android:*` or
`?attr` dependency so implementation can resolve it. Classify non-vector XML such as `shape`,
`selector`, `ripple`, `layer-list`, `inset` and `animated-vector` as requiring a Compose semantic
rewrite or another supported asset format; file extension alone does not make it portable.

## Extract critical layout behavior

Populate `uiContract.criticalLayoutContracts` with an empty array for simple layouts. Add an item only when flattening the hierarchy would change user-visible behavior. Inspect both XML and runtime code for:

- `CoordinatorLayout`, `AppBarLayout`, collapsing toolbars, pagers and tab bars;
- `layout_gravity`, RelativeLayout/ConstraintLayout sibling constraints, weights and parent-edge alignment;
- multiple visible `FrameLayout` children, overlays, z-order and translation;
- nested scroll containers, scrolling behaviors and regions that consume bounded remaining space;
- layout/orientation qualifiers and data-dependent alternative renderings;
- `setLayoutParams`, translation, visibility and measured-size mutations.

For every item record `kind`, concrete subjects, source evidence, linked acceptance ids, target requirements, forbidden flattening patterns, runtime state rules and variants. Link the same id back from each affected acceptance item. Do not copy every XML attribute or create a critical-layout contract for an ordinary row/column, but preserve ordinary containers in the render tree when they own distinct visibility, event, state, or control-group behavior.

## Validation boundary

Static XML inspection cannot prove runtime behavior for dynamic content, remote images, animations or custom drawing. Record the owning states and runtime checks without claiming pixel parity. Screenshot capture and comparison belong to the standalone `kmp-ui-visual-aligner-node` capability.
