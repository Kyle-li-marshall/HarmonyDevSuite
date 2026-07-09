# UI And Logic Parity Contract

Read this reference whenever UI, navigation, interaction, business logic, state, data flow, or lifecycle behavior is in scope.

## Principle

Migration must be driven by source-backed parity IDs, not prose-only summaries. Each in-scope UI surface and behavior must be extracted in Phase 1, mapped and implemented in Phase 2, and validated in Phase 3 using the same IDs.

`partial` is not a passing status unless every missing item is explicitly `out_of_scope`, `blocked`, or an accepted difference with source evidence and user-visible impact.

## Required Artifacts

Write these artifacts under `.a2c/kmp-migration/nodes/phase1/`:

```text
ui_parity_matrix.json
logic_behavior_contract.json
```

The matrices are source-backed contracts. They complement `ui_tree.json`; they do not replace it.

## UI Parity Matrix

Each in-scope screen, dialog, bottom sheet, menu, dynamic child page/fragment, adapter item, widget, overlay, WebView surface, and reusable visual component must have stable IDs:

- `ui_id`: stable ID such as `UI.Home.content.list.item.title`.
- `source`: file, symbol, layout, composable, view holder, binding method, and line range when available.
- `entry_points`: activity/fragment/composable/navigation route/deep link/intent.
- `states`: loading, empty, content, error, offline, permission denied, unauthenticated, refreshing, selected, disabled, expanded/collapsed, first-run, and any source-specific state.
- `visual_contract`: hierarchy, size, spacing, padding, typography, color, elevation, shape, image behavior, scroll/lazy behavior, animation/transition, system bars/insets, orientation, and density-sensitive behavior.
- `resources`: strings, plurals, drawables, icons, images, fonts, dimensions, colors, theme attributes, remote image placeholders.
- `interactions`: click, long-click, gestures, text input, focus/IME, pull-to-refresh, pagination, selection, drag/reorder, dialogs, menus, back behavior.
- `navigation_effects`: route/intent/deep link results, back-stack behavior, parameters, result callbacks.
- `data_bindings`: state owners, observable fields/flows/live data, adapter data, visibility/text/image mutations, runtime styling.
- `verification`: screenshot/manual/runtime evidence expected for each state and interaction.

Field-level render binding requirements:

- Every user-visible source field, including titles, subtitles, thumbnails/images, counts, dates, badges, progress, state messages, and runtime style fields, must be represented in `data_bindings` with a field-level source-to-renderer chain.
- A source-to-renderer chain must identify the source producer or binding method, source field, target repository/API/model field, target state holder, Compose parameter or equivalent presentation boundary, target renderer component, and expected render behavior.
- For images and thumbnails, the chain must distinguish source-equivalent remote/local image data from fallback placeholders. A non-empty source-equivalent image URL/path that reaches the target model must be rendered by a real image loader or platform adapter unless explicitly blocked, out of scope, or accepted as a documented difference.
- Parsing, storing, or mapping a field into a target model is not enough to satisfy UI parity when the source renders that field. If no target UI component consumes the field, classify the item as `parsed_but_not_rendered`, which is a mismatch, not implemented parity.
- The no-fake-data rule does not prohibit rendering real source-equivalent fields that already exist in the migrated data model. Rendering such fields is required parity work, not fake-data generation.

Dynamic UI parity requirements:

- Every `ViewPager`/`ViewPager2` page, tab/page factory output, fragment transaction destination, navigation helper target, and navigation graph destination reachable from the requested scope must have a screen/page UI ID or be explicitly blocked/out of scope.
- Every `RecyclerView`/`ListView`/adapter item view type reachable from an in-scope screen must have a component UI ID. The ID must cite the adapter, ViewHolder, item layout XML or generated binding, and bind method that mutates text, image, visibility, styling, or click behavior.
- Shared adapters and item templates are in scope when rendered by an in-scope screen, even if their class is shared with out-of-scope screens.
- If a dynamic edge is unresolved, create an `unknown_dynamic_ui` parity ID with source evidence, impact, and required follow-up. Do not omit it.

## Logic Behavior Contract

Each in-scope behavior must have stable IDs:

- `behavior_id`: stable ID such as `BEH.Search.submit.validQuery`.
- `source`: file, class/function, branch, callback, coroutine/Rx chain, lifecycle method, or test evidence.
- `trigger`: UI event, lifecycle callback, background job, push/notification, deep link, repository update, timer, or external API event.
- `preconditions`: auth/session/network/cache/database/permission/feature flag/state requirements.
- `inputs`: parameters, intent extras, saved state, preferences, DB rows, API responses, clock/timezone, locale.
- `decision_points`: branches, guards, validation rules, retries, debounce/throttle, pagination, cancellation, error handling.
- `expected_outputs`: UI state changes, navigation effects, API calls, DB writes, preferences, emitted flows, analytics/logging, notifications, files, background work.
- `side_effects`: analytics, logging, telemetry, toasts/snackbars, permission prompts, media playback, downloads/uploads, cache invalidation.
- `async_lifecycle`: coroutine scope/Rx subscription/threading, cancellation, lifecycle restart behavior, configuration-change behavior, process-death behavior.
- `error_matrix`: network, timeout, server error, parsing error, empty data, permission denied, DB/file failure, cancellation, retry exhaustion.
- `verification`: automated or manual test case IDs needed to prove the behavior.

## Phase Gates

### Phase 1 Extraction Gate

- `ui_parity_matrix.json` is required when UI is in scope.
- `logic_behavior_contract.json` is required when behavior, state, data flow, navigation, persistence, or lifecycle behavior is in scope.
- Matrices must cite source evidence. Inferred behavior without source evidence is `unknown`, not verified.
- Every in-scope screen/feature has at least one UI or behavior ID. Empty matrices block migration.
- Every resolved UI-bearing edge from `reachable_ui_graph.json` has at least one UI parity ID, including dynamic child pages/fragments and adapter/ViewHolder/item templates. Missing IDs block migration unless marked blocked/out of scope with impact.

### Phase 2 Implementation Gate

- Every parity ID has target evidence: implemented, reused existing target behavior, out_of_scope, blocked, or accepted_difference.
- Implementation reports must include coverage counts for UI states, interactions, navigation effects, behavior branches, errors, side effects, and lifecycle/async behavior.
- A buildable target with missing parity IDs is not ready for validation.
- Generic placeholder/prose/diagnostic UI cannot satisfy a parity ID for a resolved dynamic child page, adapter item template, or source-backed content surface.
- Field-level render bindings must have target evidence for the full source-to-renderer chain. `parsed_but_not_rendered` fields block `ready_for_validation: true` unless explicitly blocked, out of scope, or accepted as a documented difference with impact.

### Phase 3 Validation Gate

- UI validation must cover source-backed UI IDs for each required visual state and interaction class using `ui_tree.json`, `ui_parity_matrix.json`, source resource evidence, and target implementation evidence.
- UI validation must cover the same dynamic chain recorded in `reachable_ui_graph.json`. For list/page screens, validation evidence must connect the screen/page ID to its list container, adapter/ViewHolder/item-template ID, and target Compose component.
- UI validation must audit field-level source-to-renderer chains for visible data bindings. If the chain stops at repository/model/state and no target renderer consumes the field, the parity item fails and must route to remediation or a documented blocker/accepted difference.
- Runtime/manual evidence paths should be cited when already available. The default validation path must not require installing source/target APKs, driving emulators, or producing screenshot diffs.
- A claim that a state or interaction visually matches must cite exact screen/state/interaction IDs and target evidence. Pixel-level parity is not evaluated unless the user explicitly requested extended screenshot review.
- Logic validation must cover behavior IDs with automated tests where practical; manual-only cases require justification and expected/actual evidence.
- KMP tests that pass without exercising Android source-backed expected behavior do not prove parity.
- Passing build or smoke tests do not prove parity. Each parity ID must have expected Android evidence and observed KMP evidence.
- Any UI or logic mismatch must route to remediation or be reported as a blocker/accepted difference with impact.

## Report Requirements

Migration and validation reports must include:

- UI parity coverage: screens, states, resources, interactions, navigation effects, and unresolved UI IDs.
- Logic parity coverage: behavior IDs, decision branches, error cases, side effects, lifecycle/async behavior, and unresolved behavior IDs.
- Evidence paths for `ui_parity_matrix.json`, `logic_behavior_contract.json`, implementation mapping, validation logs, optional runtime/manual notes, and test results.
