# Source-backed UI Tree Construction

Build `migration_contract.json.uiContract.renderTree` from Android source before deriving behavior contracts. Keep one canonical nested tree in the migration contract; do not create a separately maintained UI-tree artifact.

## Step 1 — Resolve analysis entries

- In `selected_feature`, use the Activity, Fragment, route, custom View, or layout resolved by `scope_binding.json` as the authoritative entry. Do not ask the user to select it again.
- When a standalone single-entry analysis receives a source file, use the Activity, Fragment, or root View declared by that file.
- When a standalone single-entry analysis receives a directory and multiple candidates remain, request confirmation when interactive input is available. Otherwise prefer manifest launcher/navigation entries, then an explicitly named `MainActivity`, Activity, Fragment, or root custom View. Do not use file creation time as source semantics.
- In `full_project`, inventory every manifest/navigation/UI entry instead of choosing one.

Record every resolved entry as source evidence before expanding the tree.

## Step 2 — Expand the UI skeleton top down

Start from `onCreate`, `onCreateView`, `setContentView`, Compose `setContent`, or the custom View constructor and recursively resolve:

- `R.layout.*`, `inflate`, `<include>`, `<merge>`, ViewStub, layout qualifiers, styles and themes;
- NavigationView `app:headerLayout`, menu XML, dialog/list row XML, adapter item templates, and every layout inflated outside the root screen XML;
- code-created nodes from `addView`, dynamic `inflate`, visibility/layout mutations and custom Views;
- RecyclerView/ListView adapters, ViewHolders and item layouts;
- nested Fragments, child FragmentManagers, ViewPager/PagerAdapter and TabLayout destinations;
- DataBinding/ViewBinding expressions and BindingAdapters.

Use this minimal recursive node shape:

```json
{
  "id": "detail_control_panel",
  "type": "LinearLayout",
  "sourceEvidenceIds": ["src.layout.video_detail.control_panel"],
  "initialVisibility": "visible",
  "attrs": {
    "layout_width": "match_parent",
    "layout_height": "wrap_content",
    "orientation": "vertical",
    "padding": "@dimen/control_panel_padding"
  },
  "bindings": [],
  "events": [],
  "children": []
}
```

Rules:

- Use `visible`, `invisible`, `gone`, `runtime`, or `unknown` for `initialVisibility`.
- Preserve a container when it owns distinct visibility, event, state, ordering, overlay, scrolling, or control-group behavior.
- Use XML or explicit code/Compose construction for parent-child relationships and sibling order. Use runtime code for state transitions.
- Do not use listener registration to infer hierarchy or initial visibility.
- Every node cites concrete source evidence. Do not store prose render-tree rows or string-only children.
- For nodes backed by XML layout evidence, `attrs` is mandatory source data, not a placeholder. Preserve every attribute that affects migration fidelity: size, margin, padding, gravity/alignment, constraints, weights, background, src, tint, text appearance, text color/size/style, min/max lines, ellipsize, corner radius, elevation, divider/indicator, visibility, enabled/selected state, focus/touch target, and content description. Resolve `@dimen`, `@color`, `@drawable`, style and theme attributes when possible; otherwise keep the unresolved token and mark the resource as unknown instead of omitting it.

## Step 3 — Map UI nodes to logic chains bottom up

For each leaf node and each interactive container, trace upward from its binding or event:

- displayed data and its state/ViewModel/presenter/model source;
- click, long-click, item, gesture, focus and lifecycle callbacks;
- repository, Retrofit/API, DAO, SharedPreferences/database and other persistence calls;
- navigation, results, dialogs, permissions, Android system services and third-party SDK calls;
- branches, state mutations, async/lifecycle ownership, side effects and expected result.

Attach data bindings directly to the node:

```json
{
  "target": "text",
  "source": "viewModel.title",
  "sourceEvidenceIds": ["src.detail.title.binding"]
}
```

Attach an event to its behavior contract:

```json
{
  "trigger": "click",
  "handlerEvidenceIds": ["src.detail.toggle.listener"],
  "behaviorContractId": "behavior.detail.toggle-controls"
}
```

The referenced behavior contract owns the complete `callEdges`, `dataFlows`, branches, state mutations, side effects, navigation/platform effects, expected result and validation. Screen-level lifecycle, back, permission, background and overlay behavior must also have behavior contracts even when no leaf View owns them.

If any edge is dynamic or unresolved, keep the UI node and mark the behavior unknown with its evidence and required runtime validation.
