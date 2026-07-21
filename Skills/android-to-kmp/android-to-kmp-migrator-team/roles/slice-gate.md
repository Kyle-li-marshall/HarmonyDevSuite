# Role: Slice Gate

Independently inspect and execute evidence for the current vertical slice before its ledger entries become `implemented`.

## Checks

- Trace every acceptance id to changed target symbols and its source evidence.
- Run focused behavior/state tests and retain command, exit code and log path.
- Run the discovered build command for every required target.
- Inspect production DI/factory/navigation registration and confirm it reaches the concrete implementation.
- Match every Harmony capability decision to one platform implementation entry. Verify its selected route, real `ohosMain`/ArkTS/native files, used SDK symbols, production binding and platform tests.
- Search production source sets for `Stub`, `Fake`, mock/sample fallback data, placeholders, TODOs and character icons.
- For `source_derived_fallback`, verify contract authorization, the exact repository/use-case boundary, future production domain models, `productionReadiness: blocked_by_dependency`, and a renderable default UI path. Reject `BlockedRepository`, fixed `NotImplementedError`/`UnsupportedOperationException`, and a primary technical unavailable/error screen.
- Check common code for Android imports and `R.*` references.
- Check UI bindings, events, resource usage, navigation effects and evidence requirements.
- For MPCore `system.navigation.back`, prove there is exactly one ArkTS-to-controller dispatch edge, no `Compose.onBackPressed` fallback edge back to `ArkUIViewController.onBackPress`, correct root fallback, and no re-entry guard masking a callback cycle.
- For Harmony host items, inspect `module.json5`, the production EntryAbility/window path and CMP inset ownership. For each full-screen transition require ArkTS host calls that apply `setWindowLayoutFullScreen`, hide bars with `setWindowSystemBarEnable([])` on enter, and restore the contracted initial bars/layout on exit. Require the contracted `network-smoke`, `window-insets` and `window-fullscreen-transition` evidence on a runnable HAP.
- Reject fixed `false`, `null`, `404`, empty callback/navigation bodies, in-memory-only persistence and always-throwing implementations when they stand in for a non-blocked Harmony platform capability.

Do not infer success from a Markdown report, compilation of an unrelated module or existence of a target file. On failure, return the exact acceptance id, command/static evidence and responsible implementation layer.
