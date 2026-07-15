---
name: hmos-batch-ui-align
description: Batch-convert multiple Android Activity UI snapshots to HarmonyOS ArkUI (ArkTS) pages. Use when the user wants to migrate Android UI pages to HarmonyOS in bulk, port multiple Activity screens to ArkTS, or run an Android-to-HarmonyOS UI conversion across a folder of page snapshots (page_NNNN_ActivityName). Triggers on phrases like "把安卓页面迁移到鸿蒙", "Android UI 转鸿蒙", "批量转 ArkTS", "hmos-batch-ui-align", or any request that supplies an Android project path + Harmony project path + a directory of page snapshots.
---

# hmos-batch-ui-align — Android → HarmonyOS UI Batch Conversion

Batch-convert a set of Android page snapshots (each snapshot is a `page_NNNN_ActivityName/` directory containing `meta.json` + `view.xml` + optional `screenshot.png`) into HarmonyOS ArkTS pages following MVVM architecture.

## Step 0 — Environment Variables Check (run first)

The final build (Step 6, via `hmos_fix_build_errors`) resolves the DevEco location along the standard chain — **OS environment variable first, then `~/.hometrans/config.json`, then ask the user** (read env vars with `echo "$VAR"` on macOS/Linux; `$env:VAR` in PowerShell on Windows):

| Variable | config.json fallback | Needed for | Valid when |
|---|---|---|---|
| `DEVECO_HOME` *(or `DEVECO_SDK_HOME`)* | `env.DEVECO_HOME` / `env.DEVECO_SDK_HOME` | Step 6 unified build | resolves to a valid DevEco install |

If neither the env var nor `~/.hometrans/config.json` yields a valid DevEco install, **ask the user** for the DevEco Studio install path before proceeding (suggest running `ht init` to persist it as a machine environment variable).

## Step 1 — Parse User Request

Extract 4 paths from the user's message (natural language, no fixed format):

| Variable | Meaning | Typical Phrases |
|---|---|---|
| `android_project_dir` | Android source project root | "Android project path", "安卓项目", "source project" |
| `harmony_project_dir` | HarmonyOS target project root | "target Harmony project", "鸿蒙项目", "output project" |
| `ui_info_root` | **Parent directory containing all `page_NNNN_*` subdirectories** | "page screenshots and view tree", "page snapshots", "page folder" |
| `pages` (optional) | User-explicitly listed page subset | When user lists `1. .../page_0001_X` ... take these |
| `apk_path` (optional) | Full path of the Android APK corresponding to `android_project_dir`. Passed through to `hmos-resources-convert` in Step 2 to skip the Gradle build and decompile this APK directly with apktool to extract resources | "APK path", "apk文件", "安卓apk" |

**`references_dir` and MVVM document directories always use skill-bundled relative paths** — **do not** accept user-provided overrides:

- mappings: `./references/mappings/`
- mvvm: `./references/mvvm/`

If any required path cannot be extracted from the user's message, **ask the user** — do not guess.

## Step 2 — Resource Conversion

Invoke the `hmos-resources-convert` skill with the following parameters (all snake_case, matching that skill's declared inputs):
1. `android_project_dir` = `android_project_dir`
2. `harmony_project_dir` = `harmony_project_dir`
3. `resource_mapping_path` = generate the resource mapping document under `harmony_project_dir` at `${harmony_project_dir}/resource_mapping.md`
4. `apk_path` = `apk_path` — **only if the user provided it**. When passed through, `hmos-resources-convert` skips the Gradle build and decodes this APK directly to extract resources. Omit this parameter entirely when `apk_path` was not provided.

This skill batch-converts Android resources (strings, colors, drawables, images, etc.) to HarmonyOS resource format and generates the mapping document.

## Step 3 — Page Exploration

1. Check if `ui_info_root` already contains `page_*` subdirectories. If yes, inform the user "N page snapshots already exist, skipping exploration" and skip this step.
2. Otherwise, determine the target App package name (`package`). If the user didn't provide it, extract the `package` attribute from `AndroidManifest.xml` in `android_project_dir`; if still unavailable, ask the user.
3. Execute with Bash (TypeScript version, run directly with Node ≥ 22.18 / 23.6 which natively strips types — no build step, no dependencies):
   ```
   node ./scripts/android_parse_fast.ts --package <package_name> --output <ui_info_root_absolute_path>
   ```
   This script connects to the Android emulator via ADB, BFS-traverses all reachable pages in the App, and for each page saves `screenshot.png`, `view.xml`, `meta.json` into `page_NNNN_ActivityName/` subdirectories. It also generates `index.json` and `report.html` under `ui_info_root`.
4. After execution, confirm that `index.json` has been generated under `ui_info_root`. If not, report an error and abort.

## Step 4 — Discover Pages

If the user did not explicitly list pages: use Glob `page_*_*` under `ui_info_root` to find all page subdirectories, sorted by name (`page_0001_*` first).

If the user explicitly listed pages (e.g. "1. .../page_0001_MainActivity ... 19. .../page_0019_MainActivity"): use the user's list.

After discovery, create a task for each page via TaskCreate to track progress.

## Step 5 — Per-Page Conversion

**For each page**, invoke the Agent tool (`subagent_type: general-purpose`) to perform conversion. The prompt must include:

1. The page's `ui_info` absolute path (`{ui_info_root}/page_NNNN_ActivityName`)
2. `android_project_dir`, `harmony_project_dir`
3. Absolute paths for mappings and mvvm directories (skill-bundled)
4. **Copy the full contents of `references/conversion-procedure.md` as the sub-agent's work instructions** (use Read to read it and paste into the prompt)

Why use sub-agents: single-page conversion reads many mapping/MVVM documents + Android source code. Sub-agents isolate context to avoid overwhelming the main session.

After receiving a sub-agent's conversion report, append a brief summary to a cumulative report and mark the corresponding task as completed.

**Execute serially** — do not parallelize (multiple sub-agents modifying the same Harmony project simultaneously will conflict).

## Step 6 — Unified Build Fix

After all page conversions are complete, call the `hmos_fix_build_errors` skill **only once at the end** (passing `harmony_project_dir`) to make the entire project compile. Do not fix per-page (wasteful, and sub-agents are instructed to skip this step).

## Step 7 — Summary Report

Output an overview:

```
## Batch Conversion Overview
- Pages processed: N
- Successful: M   Failed/partial: K
- Final build status: SUCCESS / PARTIAL

### Per-Page Results
| Page | Activity | Output File | Status |
|---|---|---|---|
| 0001 | MainActivity | pages/MainPage.ets | ✓ |
| ... | | | |

### Manual Follow-up TODOs
- (Aggregate mocked items / unimplemented navigation / business logic from sub-reports)
```

## Key Constraints

- **Never** let a per-page sub-agent call `hmos_fix_build_errors`; do it once in Step 6 only.
- If the user's `harmony_project_dir` lacks entry/resources subdirectories or the target project doesn't exist, stop and ask — do not generate code.
- If input paths are Windows paths (with backslashes), pass them as-is to sub-agents; internal Read/Glob support them.