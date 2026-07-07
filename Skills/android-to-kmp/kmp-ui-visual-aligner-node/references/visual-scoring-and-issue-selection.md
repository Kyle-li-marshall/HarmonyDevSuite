# Visual Scoring And Issue Selection

Use this reference after KMP screenshots have been generated.

## Principle

Separate evidence from judgment:

- Deterministic scripts provide reproducible evidence: dimensions, normalized comparison, heatmap, side-by-side image, and simple scores.
- The agent selects final issues by inspecting semantic UI regions, not by blindly following pixel deltas.

This mirrors the scoring pattern from Commando SkillHub: score first, then return at most two actionable UI issues.

## Semantic Regions

Before selecting issues, split the screen into regions:

- Status/system area: time, battery, signal, camera cutout, emulator chrome.
- App header: title, search, toolbar, tabs, top actions.
- Fixed controls: chips, segmented controls, tab bars, sticky filters.
- Main content: list, grid, cards, text blocks, media.
- Overlays: dialogs, sheets, scrims, loading states.
- Bottom area: bottom navigation, player, snackbar, anchored action panel.

Do not report status/system differences as issues. Use them only to infer safe-area and full-screen mistakes.

## Comparability

Use comparability to decide whether the screenshots represent the same UI state:

- `0.90-1.00`: same route/state; normal scoring.
- `0.70-0.89`: comparable with dynamic media, minor scroll, or data differences.
- `0.40-0.69`: partially comparable; report route/state/fixture limitations.
- `<0.40`: different route/state; do not use the score as restoration quality.

Do not lower comparability for a real layout bug. For example, a bottom bar floating too high is a layout issue, not a different state.

## Global Scale Tolerance

Do not report small uniform scale or resolution differences when:

- Anchors are preserved.
- Text is readable and not clipped.
- Spacing relationships are consistent.
- Visible item count is materially equivalent.
- The screen still reads as the same UI at normal review size.

Report scale-related problems only when they cause concrete failures: clipped text, overlap, wrong anchor, wrong visible item count, or distorted media.

## Issue Selection

Return zero, one, or two issues. Never return more than two.

Prefer:

1. Wrong route/state or missing/extra fixed UI.
2. Bottom/top/center anchor failure.
3. Overlay/scrim/z-order failure.
4. Major region offset.
5. Text clipping, wrapping, alignment, or size failure.
6. Media crop/aspect/placeholder failure.
7. Color/opacity/style differences with clear user impact.

Suppress:

- Tiny icon shifts.
- Compression/antialiasing noise.
- Slight uniform scale.
- Dynamic remote image differences when the image slot, crop, and layout are correct.
- Pure status bar/time/battery differences.

Each issue must include:

- `area`: named UI region.
- `problem`: implementation defect in engineering terms.
- `likely_code_area`: likely component, modifier, style, or state owner to inspect.
- `severity`: `low`, `medium`, `high`, or `critical`.
- `evidence`: screenshot, heatmap, side-by-side, or score report path.

