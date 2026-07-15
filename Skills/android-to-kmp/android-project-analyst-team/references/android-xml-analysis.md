# Android XML to CMP Analysis Reference

XML is only the initial render declaration. The migration contract must describe the screen users can observe at runtime.

## Trace the complete UI

- Resolve `<include>`, `<merge>`, ViewStub, styles, themes, dimensions, strings, colors, selectors and drawables.
- Follow ViewBinding/DataBinding expressions and custom BindingAdapters.
- For lists, inspect the adapter, every ViewHolder, row XML, item identity, click/long-click actions, empty handling and pagination.
- Search Fragment/Activity/custom-view code for every runtime mutation: visibility, enabled state, text, image, tint, alpha, selection, focus, animation and layout changes.
- Follow accessibility content descriptions, test tags and touch targets.
- Trace navigation actions, destination arguments, result callbacks and back behavior.

## Build the contract

Represent semantic component types and hierarchy rather than mechanically translating Android View classes. Each node should retain source evidence, bindings, events and state-dependent properties. Distinguish persistent screen state from one-shot effects such as navigation, snackbar and permission launch.

Map strings, images, fonts and colors to Compose Multiplatform Resources when they are cross-platform. Android-only resources or platform services require a platform boundary; common code must not depend on Android `R` identifiers.

## Extract critical layout behavior

Populate `uiContract.criticalLayoutContracts` with an empty array for simple layouts. Add an item only when flattening the hierarchy would change user-visible behavior. Inspect both XML and runtime code for:

- `CoordinatorLayout`, `AppBarLayout`, collapsing toolbars, pagers and tab bars;
- `layout_gravity`, RelativeLayout/ConstraintLayout sibling constraints, weights and parent-edge alignment;
- multiple visible `FrameLayout` children, overlays, z-order and translation;
- nested scroll containers, scrolling behaviors and regions that consume bounded remaining space;
- layout/orientation qualifiers and data-dependent alternative renderings;
- `setLayoutParams`, translation, visibility and measured-size mutations.

For every item record `kind`, concrete subjects, source evidence, linked acceptance ids, target requirements, forbidden flattening patterns, runtime state rules and variants. Link the same id back from each affected acceptance item. Do not copy every XML attribute or create a contract for an ordinary row/column.

## Establish visual evidence

When the Android application is runnable, capture a baseline screenshot for each acceptance state using stable data and device configuration. Record viewport, density, font scale, locale and theme. A target screenshot is comparable evidence only when those conditions match.

Static XML inspection cannot prove runtime fidelity for dynamic content, remote images, animations or custom drawing. Mark those cases for device validation instead of claiming parity.
