---
name: hmos-batch-ui-align
description: Batch-convert multiple Android Activity UI snapshots to HarmonyOS ArkUI (ArkTS) pages. Use when the user wants to migrate Android UI pages to HarmonyOS in bulk, port multiple Activity screens to ArkTS, or run an Android-to-HarmonyOS UI conversion across a folder of page snapshots (page_NNNN_ActivityName). Triggers on phrases like "把安卓页面迁移到鸿蒙", "Android UI 转鸿蒙", "批量转 ArkTS", "hmos-batch-ui-align", or any request that supplies an Android project path + Harmony project path + a directory of page snapshots.
---

# hmos-batch-ui-align — Android → HarmonyOS UI Batch Conversion

Batch-convert a set of Android page snapshots (each snapshot is a `page_NNNN_ActivityName/` directory containing `meta.json` + `view.xml` + optional `screenshot.png`) into HarmonyOS ArkTS pages following MVVM architecture. State management follows the target project's paradigm — **V2 for new 0→1 conversions, V1 when the existing Harmony project already uses V1** (detected per project; see Step 5).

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
- mvvm (V1): `./references/mvvm/`
- mvvm (V2): `./references/mvvm-v2/`

The per-page sub-agent first **detects whether the target Harmony project uses state-management V1 or V2** (project-level, decided once), then reads only the matching doc set. New 0→1 conversions default to V2; a project already on V1 stays on V1. See `./references/mvvm-v2/_范式选择说明.md` for the detection rule.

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
   Run this command in the foreground and wait for it to finish. **Do not use
   `nohup`, `&`, `disown`, or another detached/background launcher.** Task
   cancellation owns the foreground process tree; detaching the crawler can
   leave it clicking the emulator after the task has been cancelled.
   This script connects to the Android emulator via ADB, BFS-traverses all reachable pages in the App, and for each page saves `screenshot.png`, `view.xml`, `meta.json` into `page_NNNN_ActivityName/` subdirectories. It also generates `index.json` and `report.html` under `ui_info_root`.
4. After execution, confirm that `index.json` has been generated under `ui_info_root`. If not, report an error and abort.

## Step 4 — Discover Pages

If the user did not explicitly list pages: use Glob `page_*_*` under `ui_info_root` to find all page subdirectories, sorted by name (`page_0001_*` first).

If the user explicitly listed pages (e.g. "1. .../page_0001_MainActivity ... 19. .../page_0019_MainActivity"): use the user's list.

### Resume from progress (checkpoint)

The batch persists progress to `${ui_info_root}/batch_progress.json` so an interrupted run can continue instead of restarting from scratch. Schema:

```json
{
  "harmony_project_dir": "<abs path>",
  "updated_at": "<ISO timestamp>",
  "pages": {
    "page_0001_MainActivity": { "status": "done",    "output": "pages/MainPage.ets", "summary": "..." },
    "page_0002_LoginActivity": { "status": "failed",  "error": "..." },
    "page_0003_SettingsActivity": { "status": "pending" }
  }
}
```

- `status` is one of `pending` | `done` | `failed`.
- If `batch_progress.json` exists **and** its `harmony_project_dir` matches the current one, read it back and merge into the discovered page set: pages marked `done` are skipped in Step 5; `pending`/`failed` pages are (re)processed.
- If it does not exist, or `harmony_project_dir` differs (different target project), start fresh — initialize every discovered page to `pending` and write the file.
- Before skipping a `done` page, sanity-check that its recorded `output` file still exists under `harmony_project_dir`. If the output is missing, treat the page as `pending` (re-convert).

After discovery, create a task for each page via TaskCreate to track progress, initializing already-`done` pages as completed. Report to the user how many pages are being resumed vs. freshly processed (e.g. "Resuming: 7 done, 12 remaining").

## Step 5 — Per-Page Conversion

**Idempotency gate (check before converting each page):** consult `batch_progress.json`. If the page's `status` is `done` and its recorded `output` file still exists under `harmony_project_dir`, **skip it** (do not spawn a sub-agent) and go to the next page. Only pages with status `pending`/`failed` (or a `done` page whose output went missing) are converted.

**For each page to convert**, invoke the Agent tool (`subagent_type: general-purpose`) to perform conversion. The prompt must include:

1. The page's `ui_info` absolute path (`{ui_info_root}/page_NNNN_ActivityName`)
2. `android_project_dir`, `harmony_project_dir`
3. Absolute paths for mappings, mvvm (V1: `references/mvvm/`) and mvvm-v2 (V2: `references/mvvm-v2/`) directories (skill-bundled) — pass both so the sub-agent can pick the set matching the project's detected paradigm
4. **Copy the full contents of `references/conversion-procedure.md` as the sub-agent's work instructions** (use Read to read it and paste into the prompt)

Why use sub-agents: single-page conversion reads many mapping/MVVM documents + Android source code. Sub-agents isolate context to avoid overwhelming the main session.

After receiving a sub-agent's conversion report:
1. **Update `batch_progress.json` immediately** (before moving to the next page) — set the page's `status` to `done` (with `output` = generated `.ets` path and a one-line `summary`) or `failed` (with `error`), and refresh `updated_at`. Writing after every page is what makes the batch resumable: a crash or interruption loses at most the one in-flight page.
2. Append a brief summary to a cumulative report and mark the corresponding task as completed.

**Execute serially** — do not parallelize (multiple sub-agents modifying the same Harmony project simultaneously will conflict). Serial execution also keeps `batch_progress.json` writes free of races.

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
- `batch_progress.json` is the single source of truth for resume. Write it after **every** page (Step 5), keyed by the target `harmony_project_dir`. Do not delete it mid-batch; it is safe to leave in place after completion (a re-run with all pages `done` becomes a no-op). To force a full re-conversion, delete `batch_progress.json` (or point at a fresh `harmony_project_dir`).
- The Step 6 build fix runs regardless of resume state — resuming skips per-page conversion, not the final unified build.
