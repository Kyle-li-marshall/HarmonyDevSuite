---
name: hmos-cj-ui-diff
description: "Atomic capability — dual-side UI diff analysis. Given a task directory of captured page pairs (android_page_* or ios_page_* as the source side, and hmos_page_*), it writes a structured component analysis for each source page and each HarmonyOS page (reading the HarmonyOS Cangjie .cj source when a page was not captured), then produces a per-page comparison table using the source platform (Android or iOS) as ground truth. Output is per-page UI_Analysis*.md plus UI_comparison.md (the diff table that drives downstream fixes). All reasoning is done by the main Agent; scripts are not involved. Targets HarmonyOS Cangjie. This is a building block invoked by hmos-incremental-ui-align after its capture phase. Use when you already have captured dual-side page snapshots and need the structured source↔HarmonyOS diff."
---

# hmos-ui-diff — Dual-Side UI Diff Analysis

Turn captured page pairs into structured analyses and a component-level source↔HarmonyOS diff table, where the source side is **Android or iOS** (detected from the directory prefix: `android_page_*` or `ios_page_*`; `{source}` below denotes that prefix). Covers Step 2.1–2.4 of the alignment pipeline. Entirely main-Agent multimodal reasoning (read screenshot + view tree → write Markdown); no scripts.

## Inputs

| Input | Required | Meaning |
|---|---|---|
| `task_dir` | yes | Directory containing the captured `{source}_page_{i}_{name}/` and `hmos_page_{i}_{name}/` pairs (output of hmos-ui-capture-targeted). |
| `harmony_project_dir` | yes | HarmonyOS project root, used to read Cangjie `.cj` source when a HarmonyOS page was not captured (empty dir). |

## Critical Rules
- A source-side `UI_Analysis.md` MUST be generated for EVERY page, even if the HarmonyOS capture is empty.
- A HarmonyOS `UI_Analysis.md` (or `UI_Analysis_from_code.md`) MUST be generated for EVERY page.
- `UI_comparison.md` MUST contain a real Markdown diff table (not just a status note).
- **Dimension rule (2.1/2.2/2.3)**: every size/position value must include the raw view-tree value + the conversion to vp:
  - **Android**: raw px (from view-tree bounds) + density (e.g. 3x) + converted vp (px ÷ density). Format: `126px (3x → 42vp)`.
  - **iOS**: XCUI `x`/`y`/`width`/`height` are in **points**, which map **1:1 to vp**. Format: `42pt (→ 42vp)`. (`meta.json.clickable_elements` bounds and screenshots are pixels: pixels = points × `meta.json.scale`.)
  - Never write a bare number without its unit and conversion.

**Reading an iOS view tree (XCUI schema)**: element tags are `XCUIElementType*` (`Button`/`Cell`/`StaticText`/`Image`/`Table`/`CollectionView`/`NavigationBar`/`TabBar`…); readable text lives in `label` / `value` / `name` attributes (there is no `text` attribute); the accessibility id is `name`. Core Graphics custom-drawn views appear as opaque blocks — analyze those from the screenshot.

For each page pair `<{source}_page_{i}_{name}, hmos_page_{i}_{name}>`, use the template at `references/UI_Analysis_Template.md`:

### Step 2.1 — Source-Side (Android/iOS) UI Analysis
Read the `screenshot(_n)` and `view tree(_n)` under `{source}_page_{i}_{name}/`. List every component in a table: position, color, icon, size, shape, text content, alignment (center/left/right), and all other visual attributes.
**Output**: write to `{source}_page_{i}_{name}/UI_Analysis.md` (confirm the file was created). NEVER skippable — even if the HarmonyOS counterpart is empty.

### Step 2.2 — HarmonyOS UI Analysis (with source fallback)
- If `hmos_page_{i}_{name}/` has screenshots and view trees → analyze them same as 2.1. **Output**: `hmos_page_{i}_{name}/UI_Analysis.md`.
- If `hmos_page_{i}_{name}/` is empty (page not captured) → read the HarmonyOS Cangjie source under `harmony_project_dir` to find the corresponding page implementation; extract all components, properties, layout, colors, dimensions, text from the `.cj` code. **Output**: `hmos_page_{i}_{name}/UI_Analysis_from_code.md`.
- DO NOT write a placeholder like "page not captured" — produce a real analysis from the source.

### Step 2.3 — Diff Comparison Table
**Input requirement**: you MUST Read the already-written `{source}_page_{i}_{name}/UI_Analysis.md` and the HarmonyOS `UI_Analysis.md` (or `UI_Analysis_from_code.md`) before writing the comparison. Do NOT generate the comparison directly from raw view trees / screenshots / source — it must derive from the two Analysis documents.

Using the source-side (Android/iOS) analysis as ground truth, compare each component and list differences in a table following `references/Comparison_Template.md`.
**Quality requirements**:
- Must be a Markdown table with `|` delimiters listing every component.
- If the HarmonyOS page is missing entirely, each diff column must state the source-side target value as the implementation spec, not just "缺失". Format: `HarmonyOS: 缺失 → 目标: {源侧的具体值}` (e.g. `Alignment Diff = HarmonyOS: 缺失 → 目标: 左对齐`, `Text Color Diff = HarmonyOS: 缺失 → 目标: #333333`). A column that only says "缺失" without a target value is INVALID.
- A comparison that only says "page not captured" / "needs implementation" without a component-level table is INVALID.

**Output**: write the table to `hmos_page_{i}_{name}/UI_comparison.md`.

### Step 2.4 — Output Verification (main Agent)
1. Glob all `**/UI_Analysis*.md` — confirm one exists for every `{source}_page_*` and every `hmos_page_*`.
2. Glob all `**/UI_comparison.md` — confirm one exists for every `hmos_page_*`.
3. For each `UI_comparison.md`, Read the first ~10 lines and confirm it contains a Markdown table (has `|`).
4. If any file is missing or invalid, re-run the relevant step for that page pair before finishing.

## Outputs

```
task_dir/
├── {source}_page_{i}_{name}/UI_Analysis.md        ({source} = android or ios)
├── hmos_page_{i}_{name}/UI_Analysis.md            (captured)  OR
├── hmos_page_{i}_{name}/UI_Analysis_from_code.md  (from .cj source)
└── hmos_page_{i}_{name}/UI_comparison.md          (the diff table — drives downstream fixes)
```

## Notes / Boundaries
- HarmonyOS target language is **Cangjie**; the source fallback reads `.cj`.
- This skill stops at the comparison tables. Aggregating them into a fix checklist and editing code is the caller's downstream concern.
