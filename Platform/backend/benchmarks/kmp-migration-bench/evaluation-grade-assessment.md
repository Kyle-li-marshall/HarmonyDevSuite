# Evaluation-Grade Assessment

This assessment checks whether the current benchmark cases are strong enough to judge feature and UI restoration, especially for the required `ohosArm64` KMP target.

## Summary

| Benchmark | Evaluation Grade | UI Oracle | Functional Oracle | Recommended Use |
| --- | --- | --- | --- | --- |
| `headline-duel-full-small-app` | Strong | Strong | Strong | Primary smoke benchmark |
| `jetcaster-home-detail` | Strong | Strong | Medium-Strong | UI/data-binding benchmark |
| `funnytranslation-basic-translate-settings` | Medium-Strong | Medium-Strong | Medium | Real-app slice benchmark |
| `sdk-newpipe-extractor-core` | Strong for logic only | Not applicable | Strong | SDK/API behavior benchmark |
| `jetcaster-player-flow` | Medium | Medium | Medium | Platform boundary benchmark |
| `nia-topic-bookmark-slice` | Medium | Medium | Medium | Large-project dependency/slicing benchmark |

## Per-Case Notes

### `headline-duel-full-small-app`

Use as a primary evaluation-grade case.

- Source and reference repositories are small enough to inspect and compare.
- Both source and reference contain Compose UI.
- Both have tests.
- Both have visual assets/screenshots.
- Scope is full small app, so feature coverage is tractable.

Required evidence for PASS:

- Initial, selected answer, loading, result, and failure UI states.
- Mocked classifier/API behavior for deterministic functional parity.
- `ohosArm64` build output: `composeApp/build/bin/ohosArm64/**/libkn.so`.
- No fake classifier result path.

### `jetcaster-home-detail`

Use as an evaluation-grade UI/data-binding benchmark, but keep scope locked.

- Source and KMP reference are both Compose-based.
- Reference has shared UI structure.
- Source repo is a multi-sample monorepo, so runner must bind to the Jetcaster sample only.
- Good for checking list/detail rendering, loading/content/error states, and visible data-binding fidelity.

Required evidence for PASS:

- Home loading/content/error screenshots.
- Detail content screenshots.
- `ui_parity_matrix.json` mapping visible fields from Android source to KMP target.
- Scope guard proving player flow was not migrated accidentally.
- `ohosArm64` build output.

### `funnytranslation-basic-translate-settings`

Use as a real-app slice benchmark, not a whole-app exact oracle.

- Source and reference are sizable real projects.
- Both have Compose UI.
- Reference has many assets/screenshots and enough KMP structure to guide migration.
- Good for translation page, settings, persistence, and network/plugin boundary pressure.
- Because the app is broad and multilingual, PASS must be slice-based.

Required evidence for PASS:

- Input, loading, success, failure, and settings UI states.
- Mocked translation/network behavior.
- Persistence ledger for settings/preferences.
- Explicit out-of-scope ledger for plugin/screen translation surfaces.
- `ohosArm64` build output.

### `sdk-newpipe-extractor-core`

Use as a logic/API benchmark, not UI benchmark.

- Source is Java SDK logic with a substantial test suite.
- Reference KMP repo exists and has Kotlin/KMP structure.
- UI parity should remain weight `0`.
- Strong if tests are fixture-backed and network is deterministic.

Required evidence for PASS:

- Golden API tests for search, suggestions, stream info, and error branches.
- Source-to-target mapping for extractor packages.
- JVM-only API scan for shared code.
- `ohosArm64` build output.

### `jetcaster-player-flow`

Use as a medium-strength platform-boundary benchmark.

- UI and state transitions are inspectable.
- Real audio playback has platform-specific behavior, so exact functional parity requires documented boundary decisions.
- Better for event/state migration than full device-level playback equivalence.

Required evidence for PASS:

- Stopped, playing, paused, seek screenshots or state snapshots.
- Player state transition tests.
- Explicit `expect/actual` or adapter boundary for playback.
- No empty `actual` implementations.
- `ohosArm64` build output.

### `nia-topic-bookmark-slice`

Use as a large-project migration stress benchmark, not the first correctness oracle.

- Source and KMP reference are large and modular.
- Good for dependency migration, slicing discipline, Hilt/Room/DataStore replacement, and bookmark state.
- Reference should be treated as structural oracle, not exact completeness oracle.
- Risk of broadening scope is high.

Required evidence for PASS:

- Scope slicing plan before implementation.
- Topic and bookmark functional parity tests.
- Dependency migration ledger for Hilt, Room, DataStore, Firebase, and AndroidX APIs.
- Selected screen screenshots or Roborazzi-style evidence.
- `ohosArm64` build output.

## Recommendation

Use these tiers:

1. Primary smoke: `headline-duel-full-small-app`.
2. UI/data binding: `jetcaster-home-detail`.
3. SDK logic: `sdk-newpipe-extractor-core`.
4. Real app pressure: `funnytranslation-basic-translate-settings`.
5. Platform boundary: `jetcaster-player-flow`.
6. Large-project stress: `nia-topic-bookmark-slice`.

Only the first three should block early skill promotion. The last three should be used after the migration flow already passes smoke and core logic gates.
