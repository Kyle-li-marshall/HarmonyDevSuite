---
name: kmp-ui-visual-aligner-node
description: Single orchestration node for Android-to-KMP UI visual alignment. Use when Codex is given a KMP project path plus one or more Android reference screenshot paths and must add or repair Compose preview/screenshot capture, generate KMP screenshots, compare against the Android screenshot, and apply targeted UI fixes before broader validation.
---

# KMP UI Visual Aligner Node

## Purpose

Run one standalone UI visual alignment node independently of canonical migration validation. The node is intentionally narrow and debuggable:

1. Add or repair a deterministic KMP/Android Compose preview screenshot path.
2. Inspect the Android source project, when available, to extract source-backed UI structure, resources, and initial state.
3. Generate KMP screenshots through Gradle.
4. Compare KMP screenshots against user-supplied Android reference screenshots.
5. Apply targeted, source-backed UI fixes and rerun the node until aligned, blocked, or the loop limit is reached.

This node does not replace or change the canonical migration verdict. It is an independent visual repair loop for screens where the user can supply Android screenshots manually.

## Inputs

Required:

- `kmp_project_path`: target KMP project root.
- `android_reference_screenshot_path`: Android source/reference screenshot path. Accept either one file or a directory of screenshots.

Optional:

- `android_source_project_path`: Android source project root. Strongly prefer this for Android-to-KMP migration and benchmark work; use it to inspect XML layouts, resources, Activity/Fragment setup, adapters, and state/data initialization before choosing UI fixes.
- `scope`: screen/state name such as `home`, `detail`, `empty`, `dark`.
- `preview_entrypoint`: preferred Composable or app entrypoint if known.
- `viewport`: width/height/density. Default to the Android reference screenshot dimensions when possible.
- `output_dir`: default `.a2c/kmp-migration/nodes/ui-visual-aligner/`.
- `multimodal_model_config`: Suite runtime config path and model metadata for semantic screenshot inspection. In HarmonyAINativeSUITE this is normally `Platform/backend/config/runtime.yaml` under `platform.ui_visual_alignment.multimodal_model`.

The multimodal model config is separate from ordinary coding/text models. Use it only for visual semantic inspection and issue selection. Never print its API key in logs or reports.

## Artifacts

Write all node artifacts under:

```text
<kmp_project_path>/.a2c/kmp-migration/nodes/ui-visual-aligner/
```

Required outputs:

- `input-contract.json`: normalized inputs, screenshot inventory, viewport assumptions.
- `android-ui-source-contract.json`: Android source-backed screen contract when `android_source_project_path` is available; otherwise write an explicit skipped/blocker contract with the reason.
- `preview-plan.md`: detected app entrypoints, existing previews/tests, and chosen screenshot strategy.
- `screenshot-run.md`: commands executed, screenshot outputs, pass/fail status.
- `score-report/<visual_id>/score.json`: deterministic screenshot evidence from `scripts/ui_visual_score.py`.
- `score-report/<visual_id>/heatmap.png` and `side-by-side.png`: visual evidence for semantic inspection.
- `visual-issues.json`: at most two semantic, actionable UI issues selected after inspecting screenshots and score artifacts.
- `visual-alignment-report.md`: findings, fixes, remaining gaps, and rerun commands.

When fixes are applied, also write:

- `remediation-log.md`: changed files, reason for each fix, evidence, and rerun status.

## Node Workflow

### Step 1: Normalize Inputs

- Verify `kmp_project_path` exists and contains a Gradle wrapper or Gradle project.
- Verify each Android reference screenshot exists and is readable.
- If `android_source_project_path` is provided, verify it exists and contains an Android project or module; if it is unavailable, record the missing source in `input-contract.json` and do not pretend screenshot-only repair is source-backed.
- Create the artifact directory.
- Write `input-contract.json` with absolute paths.
- If multiple screenshots are supplied, derive stable `visual_id`s from filenames.

### Step 2: Extract Android Source UI Contract

When `android_source_project_path` is available, inspect the Android source before selecting visual fixes. Write:

```text
<artifact-dir>/android-ui-source-contract.json
```

The contract must include source file paths and evidence for:

- Screen entrypoints: launcher/route Activity, Fragment, Compose entry, or navigation destination related to `scope`.
- Layout topology: XML root, included layouts, major regions, RecyclerView/ViewPager/TabLayout/CoordinatorLayout relationships, and first-viewport section order.
- Resource map: background images, vector/png drawables, icons, colors, styles/themes, text appearances, dimens, and any resource aliases used by the screen. Start from `.a2c/kmp-migration/nodes/phase1/resource_parity_matrix.json` when it exists, then fill gaps from Android source.
- Adapter/component map: adapters, view holders, item layouts, custom views, and binding code that determine repeated sections.
- Initial state/data: default city/account/tab, loading/empty/error handling, fixture/sample data, API response mapping, permissions/location/speech gates, and scroll position assumptions.
- Screenshot alignment notes: which source-backed state best matches each Android reference screenshot and what remains unknown.

If source inspection is impossible, write `android-ui-source-contract.json` with `status: "SKIPPED_NO_ANDROID_SOURCE"` or `status: "BLOCKED"` and the exact reason. Do not use this to block screenshot capture; it blocks only source-backed repair.

Use this contract to choose fixes. The screenshot is the visual oracle, but Android source and Phase 1 contracts are the structural oracle.

Before scanning Android source from scratch, read these existing migration contracts when present:

- `.a2c/kmp-migration/nodes/phase1/ui_tree.json`: consume `resource_refs`, `runtime_binding`, and first-viewport structure when available.
- `.a2c/kmp-migration/nodes/phase1/resource_parity_matrix.json`: consume required/optional resource mappings and target paths.
- `.a2c/kmp-migration/nodes/phase2/resource_fill_status.json`: consume migrated, substituted, and missing resource status.

If a required first-viewport resource is missing from KMP, prefer migrating the real source resource or reporting the exact blocker over approximating it.

### Step 3: Discover Existing UI And Screenshot Capability

Inspect the KMP project for:

- Compose app entrypoints: `fun App()`, `JetcasterApp`, `MainScreen`, `NavHost`, `setContent`.
- Existing `@Preview` functions.
- Existing `androidUnitTest`, Roborazzi, Paparazzi, screenshot tests, or Compose UI test dependencies.
- Existing Gradle tasks matching `roborazzi|paparazzi|screenshot|record|verify|testDebugUnitTest`.

Prefer existing project conventions. Do not add Roborazzi if an equivalent screenshot path already exists and can generate PNGs automatically.

### Step 4: Add Or Repair Preview Screenshot Capture

If no automated screenshot path exists, use the Roborazzi pattern in [references/roborazzi-compose-preview-capture.md](references/roborazzi-compose-preview-capture.md).

Before hand-editing Gradle files, run the bootstrap script in dry-run mode, then apply it when the report is acceptable:

```bash
<python> scripts/setup_roborazzi_capture.py \
  --project <kmp_project_path> \
  --module <module-name-if-known> \
  --package <test-package-if-known> \
  --entrypoint-call "App()" \
  --visual-id <visual_id> \
  --reference <android-reference.png> \
  --dry-run
```

If the dry-run report has no blocking warnings, rerun without `--dry-run`. The script performs common idempotent setup:

- add missing Maven repositories and version catalog entries;
- apply the Roborazzi plugin and Android unit test dependencies;
- enable Android resources for unit tests;
- add `recordA2kPreviewScreenshots`;
- generate `A2kPreviewScreenshotTest.kt` with Robolectric context initialization;
- normalize known Android-only vector color references such as `@android:color/white` and `?attr/colorControlNormal`.

If the script cannot safely detect the module, package, or Gradle structure, use its JSON report as the checklist and apply the remaining edits manually.

Minimum requirements:

- Add Android JVM screenshot dependencies only to Android test/debug scopes.
- Add one focused screenshot test per `visual_id`.
- Use a deterministic viewport close to the Android reference screenshot.
- Wait for stable UI content before capture.
- Output screenshots under:

```text
<kmp_project_path>/<module>/build/outputs/a2k-preview-screenshots/<visual_id>.png
```

If a project has multiple `@Preview`s:

- Do not rely on Android Studio to enumerate/export previews.
- Convert each important preview/screen-state into an explicit screenshot test method.
- Name screenshots by `visual_id`, state, theme, and viewport, for example `home_discover_phone.png`.

If the target Composable is ambiguous, choose the real app entrypoint first. Use narrower screen Composables only when the screenshot needs a specific state that the app entrypoint cannot reach deterministically.

### Step 5: Generate KMP Screenshots

Run the discovered or added command. For the Roborazzi pattern, use:

```bash
./gradlew :<module>:clean :<module>:recordA2kPreviewScreenshots
```

If Gradle caches the test and no PNG is generated, disable up-to-date/build-cache for the screenshot-related test task and record task, then rerun.

Store command logs under:

```text
.a2c/kmp-migration/logs/visual/
```

### Step 6: Score And Inspect Screenshots

Follow the scoring pattern used by Commando SkillHub: deterministic image metrics are evidence, not the final judge. The final alignment decision must come from semantic region inspection plus at most two actionable issues.

Before semantic inspection, load the Suite multimodal config when available:

```yaml
platform:
  ui_visual_alignment:
    multimodal_model:
      enabled: true
      name: <vision-capable-model>
      base_url: <openai-compatible-base-url>
      api_key: <secret>
      provider: openai
```

If `enabled` is true but `name`, `base_url`, or `api_key` is missing, write `visual-issues.json` and `visual-alignment-report.md` with verdict `BLOCKED` for semantic inspection rather than guessing from text-only reasoning. Deterministic score artifacts may still be produced.

Use the bundled scoring script. Prefer a workspace Python/virtualenv with Pillow available, such as `<repo>/.venv/bin/python`; if `python3` lacks Pillow, do not treat that as a visual failure.

```bash
<python-with-pillow> scripts/ui_visual_score.py \
  --reference <android-reference.png> \
  --candidate <kmp-generated.png> \
  --out <artifact-dir>/score-report/<visual_id> \
  --profile mobile-app
```

Rules:

- Match screenshots by `visual_id`.
- Check `android-ui-source-contract.json` before selecting issues. Prefer source-backed root causes such as missing drawable resource, wrong include/section order, wrong adapter item layout, wrong initial route/state, or missing style/dimens over screenshot-only symptoms.
- Check `resource_parity_matrix.json` and `resource_fill_status.json` before declaring a resource missing. If the Android source matrix lists a concrete file, the issue is "resource not migrated" rather than "resource unavailable".
- First inspect the Android reference screenshot and KMP screenshot directly.
- Segment the UI into semantic regions before selecting issues: status/system area, app header/search/tabs, main content, repeated cards/list/grid/media, overlays/dialogs, bottom navigation or anchored panels.
- Ignore phone status indicators such as time, signal, Wi-Fi, operator, battery, and simulator chrome. Use them only to reason about safe-area/full-screen alignment.
- Treat small uniform scale or resolution differences as acceptable when anchors, hierarchy, spacing relationships, readability, and visible item count remain equivalent.
- Do not claim equivalence when screenshots have different route, state, theme, locale, data fixture, or scroll position.
- Treat missing KMP screenshots as a node failure, not as a visual pass.

The scoring script writes deterministic evidence:

- image sizes and normalized dimensions.
- global visual score, edge score, color score, mean absolute error, and height delta.
- heatmap and side-by-side review image.

After deterministic scoring, run the bundled semantic inspector. This is the step that actually uses the Suite-configured multimodal model; do not replace it with the coding agent's text-only judgment.

```bash
<python-with-yaml> scripts/semantic_visual_inspect.py \
  --runtime-config <HarmonyAINativeSUITE>/Platform/backend/config/runtime.yaml \
  --reference <android-reference.png> \
  --candidate <kmp-generated.png> \
  --score <artifact-dir>/score-report/<visual_id>/score.json \
  --out <artifact-dir>/visual-issues.json \
  --visual-id <visual_id>
```

If the script returns `BLOCKED`, stop semantic repair for that `visual_id` and report the exact reason. Do not fall back to the coding/text model for screenshot issue selection.

Do not let low raw image score alone drive code changes. Use the score artifacts to find candidate regions, then use `semantic_visual_inspect.py` to choose zero, one, or two issues.

Write `visual-issues.json`:

```json
{
  "overall": 84.2,
  "comparability": 0.93,
  "issues": [
    {
      "area": "bottom navigation",
      "problem": "The bottom navigation is floating too high and overlaps the content list.",
      "likely_code_area": "Check Scaffold bottomBar, navigation container padding, and safe-area/inset handling.",
      "severity": "high",
      "evidence": "score-report/home/side-by-side.png"
    }
  ]
}
```

Issue selection rules:

- Output at most two issues. Prefer one strong issue over two weak issues.
- Output `[]` if no visible, meaningful, code-actionable issue remains.
- Do not report status bar/time/battery differences.
- Do not report pure uniform scaling unless it causes clipping, overlap, wrong anchors, unreadable text, or materially different visible content.
- Prefer root-cause issues over symptoms: "bottom bar not anchored" is better than "bottom bar is 40 px too high".

### Step 7: Auto-Fix Selected UI Issues

Apply only narrow fixes for issues selected in `visual-issues.json` and supported by screenshot evidence, source/KMP code, and migration artifacts. Common fix classes:

- Layout: padding, spacing, width/height, scroll/inset, clipped content, bottom bar overlap.
- Typography: font size, weight, line count, overflow, text color.
- Color/theme: background, surface, selected/unselected state colors.
- Resources/images: target field parsed but not rendered, missing image loader, placeholder-only rendering.
- Safe area/full-screen: content under status bar, missing edge-to-edge handling, incorrect inset consumption.
- State: wrong route, tab, list state, loading/empty/error state, dialog/sheet visibility, or scroll position.

When Android source is available:

- Prefer migrating or mapping real source resources over approximating them with gradients, placeholder colors, or invented icons.
- Preserve Android source section order and first-viewport hierarchy unless the KMP target has a documented platform-specific reason to differ.
- If the source shows a drawable/style/dimens/adapter that is missing in KMP, report the exact source path and either migrate it or mark that specific resource as blocked.

Do not invent fake data to make screenshots look closer. If Android shows real source data, route the equivalent target data into the renderer. If data is unavailable, report a blocker or accepted difference with impact.

After each fix, rerun screenshot generation and scoring. Limit to 3 repair loops per `visual_id` unless the user explicitly asks to continue.

### Step 8: Report Node Result

Write `visual-alignment-report.md` with:

- Inputs and screenshot pairs.
- Android source contract summary and whether repairs were source-backed or screenshot-only.
- Preview/screenshot capture changes.
- Commands run and generated PNG paths.
- Score metrics, heatmap paths, side-by-side paths, and selected visual issues.
- Fixes applied.
- Remaining gaps and whether they are fixable, blocked, or accepted differences.
- Final verdict: `PASS`, `FAIL`, `PARTIAL`, or `BLOCKED`.

## Boundaries

- Do not run full migration validation unless the user asks.
- Do not require original Android APK/emulator automation. The Android side may be a manually supplied screenshot.
- Do not claim pixel-perfect parity; report measured visual similarity and remaining visible differences.
- Do not silently change unrelated screens, architecture, dependency strategy, or platform code.
- Preserve user changes in the worktree.
