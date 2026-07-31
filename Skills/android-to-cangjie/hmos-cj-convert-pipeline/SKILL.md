---
name: hmos-cj-convert-pipeline
description: "Run the Android/iOS-to-HarmonyOS conversion pipeline — all agents in sequence with progress, duration, and defect tracking. Auto-detects whether the source project is Android (Kotlin/Java) or iOS (Swift). Includes Stage 3c for auto-generating test cases from requirement docs and the source project. Trigger phrases include 'full Android-to-HarmonyOS pipeline', 'full iOS-to-HarmonyOS pipeline', 'run the conversion pipeline end-to-end', 'hmos-convert-pipeline', 'HarmonyOS conversion', or any request to convert an Android or iOS project to HarmonyOS with all stages (logic → build → review → fix → rebuild → test case generation → self-test loop)."
argument-hint: <android_dir|ios_dir> <harmony_dir> <spec_file> [assets_output] [test_case] [pre_test_case] [max_rounds_review] [max_rounds_test] [skip_test] [skip_test_case_gen] [signed=true|false]
---

# Full Conversion Pipeline

Run all conversion agents in sequence, passing outputs between stages and recording cumulative progress after each step.

**Raw arguments**: $ARGUMENTS

---

## Argument Parsing

**First extract named arguments, then parse the rest positionally.**

- **Named argument** `signed` (`signed=true|false`, also accepts `signed:true|false`): controls whether the build stages produce a **signed** or **unsigned** HAP. Default `true`. Because it is named, it may appear **anywhere** in `$ARGUMENTS` regardless of positional order — strip it out first (along with its value), then treat the remaining tokens as the positional args below. 
`--signed` is a shortcut for `signed=true`.
`--unsigned` is a shortcut for `signed=false`.

Parse the remaining `$ARGUMENTS` as positional tokens:

- **Arg 1** (source project — `android_project_dir` **or** `ios_project_dir`): Path to the source project (required). Provide exactly **one**: either an Android/Kotlin/Java project (`android_project_dir`) **or** an iOS/Swift project (`ios_project_dir`). The pipeline **auto-detects the source platform** from the directory contents — `AndroidManifest.xml` / `build.gradle` ⇒ Android, `.xcodeproj` / `.xcworkspace` / `Info.plist` ⇒ iOS — and each stage explores Java/Kotlin (Android) or Swift (iOS) source accordingly.
- **Arg 2** (`harmony_project_dir`): Path to the target HarmonyOS Cangjie project directory (required)
- **Arg 3** (`spec_file_path`): Path to the requirement spec document (required). This is the plan/spec that drives Stage 1 logic development and Stage 3 code review — both stages read it directly from this path.
- **Arg 4** (`assets_output_path`): Directory to store all output/report files (optional). When omitted, default to `<harmony_project_dir>/.hometrans` — create the directory if it does not exist.
- **Arg 5** (`test_case_path`): Path to the self-test case file driving the Stage 4 self-testing loop (optional). When omitted, default to `OUTPUT/test_case.md`. If the resolved file does not exist, the Stage 4 loop is skipped (see Loop Setup).
- **Arg 6** (`pre_test_case_path`): Path to the pre-test case file (optional). When omitted, default to `OUTPUT/pre_test_case.md`. Only passed to the self-tester when the resolved file exists.
- **Arg 7** (`max_rounds_review`): Maximum number of Stage 3→3a→3b code-review-fix rounds to run (optional, default `2`). Must be a positive integer `>= 1`.
- **Arg 8** (`max_rounds_test`): Maximum number of Stage 4→4a→4b self-test rounds to run (optional, default `2`). Must be a positive integer `>= 1`.
- **Arg 9** (`skip_test`): `true` or `false` (optional, default `false`). When `true`, skip Stage 4 / 4a / 4b (Self-Testing Loop) entirely. Use this when no real HarmonyOS device is available for on-device testing.
- **Arg 10** (`skip_test_case_gen`): `true` or `false` (optional, default `false`). When `true`, skip Stage 3c (Test Case Generation) entirely. Use this when a `test_case.md` already exists and does not need to be regenerated.

Args are positional: to pass any optional arg, provide explicit values for all optional args before it (e.g., passing `test_case_path` requires an explicit `assets_output_path`; passing `skip_test` requires explicit Args 4–8; passing `skip_test_case_gen` requires explicit Args 4–9).

If any required argument is missing, ask the user before proceeding. If `spec_file_path` does not exist or is not a readable file, ask the user before proceeding. If `max_rounds_review` or `max_rounds_test` is provided but is not a positive integer, ask the user before proceeding. If `skip_test` is provided but is not `true` or `false`, ask the user before proceeding. If `skip_test_case_gen` is provided but is not `true` or `false`, ask the user before proceeding.

Define shorthand variables for the instructions below:

| Variable | Meaning |
|----------|---------|
| `ANDROID` | android_project_dir — set only when the source is an Android/Kotlin/Java project |
| `IOS` | ios_project_dir — set only when the source is an iOS/Swift project |
| `SRC` | 源工程键值行（二选一，自动识别源平台）：Android 源展开为 `android_project_dir: ANDROID`，iOS 源展开为 `ios_project_dir: IOS`。各阶段提示词用 `SRC` 传入源工程，供子代理探查 Java/Kotlin（Android）或 Swift（iOS）代码。 |
| `HMOS` | harmony_project_dir — target HarmonyOS Cangjie project directory |
| `SPEC` | spec_file_path — requirement spec document, consumed directly by Stage 1 (`spec_file`) and Stage 3 (`test_case_path`) |
| `OUTPUT` | assets_output_path; defaults to `HMOS/.hometrans` when not provided (created on demand) |
| `TEST_CASE` | test_case_path; defaults to `OUTPUT/test_case.md` when not provided |
| `PRE_TEST_CASE` | pre_test_case_path; defaults to `OUTPUT/pre_test_case.md` when not provided |
| `MAX_ROUNDS_REVIEW` | max_rounds_review — positive integer (default `2`). Controls Stage 3→3a→3b code-review-fix loop. |
| `MAX_ROUNDS_TEST`   | max_rounds_test — positive integer (default `2`). Controls Stage 4→4a→4b self-test loop. |
| `SKIP_TEST` | skip_test — `true` or `false` (default `false`). When `true`, skip Stage 4 / 4a / 4b entirely (no real device available). |
| `SKIP_TEST_CASE_GEN` | skip_test_case_gen — `true` or `false` (default `false`). When `true`, skip Stage 3c (Test Case Generation) entirely. |
| `SIGNED` | signed — `true` or `false` (default `true`). When `false`, every build stage launches build-fixer with `--unsigned`. |
| `HAP_KIND` | Derived from `SIGNED`: `signed` when `SIGNED=true`, else `unsigned`. Used in all HAP filenames/globs below (`entry-default-{HAP_KIND}.hap`, `*-{HAP_KIND}.hap`). |
| `PLUGIN` | Absolute root directory containing the `agents/` directory used by this pipeline's sub-agents. **Resolve from the `HOMETRANS_PLUGIN_ROOT` environment variable first** (set by the HarmonyAINativeSUITE platform at task launch; it points at the platform's `SubAgents/hometrans-cj/` directory). Only when `HOMETRANS_PLUGIN_ROOT` is unset should you fall back to resolving the current working directory to an absolute path. All `plugin_path:` arguments passed to sub-agents below must use this resolved `PLUGIN` value. |

---

## Environment Variables Check (run before Stage 1)

The pipeline's sub-agents and build script read their settings from OS environment variables, with a few build-script defaults. Verify upfront so the long pipeline fails fast (read each from the OS environment: `echo "$VAR"` on macOS/Linux; `$env:VAR` in PowerShell on Windows), but treat an unset build variable as OK when the fallback path used by `build.py` exists on disk.

| Variable | Needed for | Valid when |
|---|---|---|
| `DEVECO_HOME` | Stage 2 build + Stage 3b/4b rebuilds | set path exists as a DevEco Studio install, or when unset the OS-specific `build.py` fallback exists (`C:/Soft/DevEco Studio`, `/opt/DevEco-Studio`, or `/Applications/DevEco-Studio.app/Contents`) |
| `DEVECO_CANGJIE_PATH` | Stage 2 build + Stage 3b/4b rebuilds | set path exists as a Cangjie SDK, or when unset the `build.py` fallback `~/.cangjie-sdk/6.1/cangjie` exists |
| `CANGJIE_STDX_PATH` | Stage 2 build + Stage 3b/4b rebuilds when `cjpm.toml` references it | if referenced by `cjpm.toml`, the environment variable is set and resolves to an existing stdx dependency directory; if not referenced, do not require it |
| `TEST_API_KEY` | Stage 4 self-test (only when `SKIP_TEST=false`) | non-empty |
| `HOMETRANS_TOOL_PATH` | Stage 4 self-test AutoTest dir; defaults to `~/.hometrans/tools` | path exists on disk |
| `HOMETRANS_PLUGIN_ROOT` | Root containing the `agents/` directory for this pipeline's sub-agents; set by the HarmonyAINativeSUITE platform at launch | path exists on disk |
| `HOMETRANS_CONFIG` | Path to the hometrans config.json consumed by `self_test_runner.py`; set by the platform to the generated `data/hometrans-config.json` | path exists on disk |
| `CONTEXT7_API_KEY` | Stage 1 logic-coder Cangjie rule queries via Context7 HTTP API | non-empty |

If `DEVECO_HOME` is unset and the `build.py` fallback does not exist, **ask the user** for the DevEco Studio install path before starting. If `DEVECO_CANGJIE_PATH` is unset and the fallback Cangjie SDK path does not exist, ask for the Cangjie SDK path. If `cjpm.toml` references `CANGJIE_STDX_PATH` and the variable is unset or its path does not exist, ask for the stdx path. When `SKIP_TEST=false`, also require `TEST_API_KEY` — if missing, **ask the user** for it (or have them pass `skip_test=true`). These are all configured in the HarmonyAINativeSUITE platform's config page (the `cangjie` section of `runtime.yaml`) and injected into the agent subprocess environment by the platform at task launch — there is no need to run `ht init`.

### Context7 Connectivity Check (run before Stage 1)

The Cangjie rule knowledge base is queried by `agents/logic-coder/scripts/cangjie_context_query.py` over the Context7 **HTTP API** (not an MCP server) using `CONTEXT7_API_KEY`. Verify connectivity with a lightweight HTTP probe — read `CONTEXT7_API_KEY` and `CONTEXT7_BASE_URL` (default `https://context7.com`) from the environment, then issue a single `query-docs`-equivalent HTTP request against the primary Cangjie X2CJ library (`/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb`) with a simple topic like `"ArkUI Column"`. On success, echo back to the user:

**HTTP check via curl/Invoke-WebRequest, not the MCP `query-docs` tool (the platform does not register a context7 MCP server)**

```
✅ cangjie context7 http api 已就绪
```

If it fails (timeout, auth error, or `CONTEXT7_API_KEY` is empty/unset), **stop the preflight here** — report the specific error and prompt the user to open the HarmonyAINativeSUITE config page and fill the Cangjie section's `context7_api_key` field (saved into `runtime.yaml` and injected at the next task launch). Do not proceed to Stage 1 until this check passes or the user explicitly overrides.

---

## Progress Tracking

Before any agent runs, create tasks for all pipeline stages listed below so the user sees the full plan immediately. Stages are sequential — each stage depends on the previous one completing first. For the Stage 3 and Stage 4 loops, create one umbrella task per sub-stage (3 / 3a / 3b and 4 / 4a / 4b) covering the full multi-round cycle rather than creating per-round tasks. If `SKIP_TEST == true`, still create Stage 4 / 4a / 4b tasks but mark them as completed immediately with a "Skipped" note. If `SKIP_TEST_CASE_GEN == true`, still create Stage 3c-1 / 3c-2 tasks but mark them as completed immediately with a "Skipped" note.

| # | subject | activeForm |
|---|---------|------------|
| 1 | Logic Development (Context Builder) | Building logic decision contract |
| 1a | Logic Coding | Converting business logic to Cangjie |
| 2 | Compilation and Build | Building HarmonyOS project |
| 3 | Code Review | Reviewing HarmonyOS code quality |
| 3a | Review Fix | Fixing code review issues |
| 3b | Rebuild after Review Fix | Rebuilding after review fixes |
| 3c-1 | Test Case Scenario Generation | Generating high-level test scenarios |
| 3c-2 | Test Case Generation | Generating detailed test case steps |
| 4 | Self-Testing | Running on-device tests |
| 4a | Self-Test Fix | Fixing self-test failures |
| 4b | Rebuild after Self-Test Fix | Rebuilding after self-test fixes |

For each stage: mark `in_progress` before launching the agent, then `completed` after it finishes (update description with actual output files and key stats). If a stage fails, still mark `completed` so the next stage unblocks — include the failure details in the description.

### Stage Duration Tracking

For every stage (including each Stage 3 / 3a / 3b review round and each Stage 4 / 4a / 4b test round), capture wall-clock duration:

1. Just before marking a stage `in_progress`, record `stage_start_iso` using the current local time (e.g., run `date -Iseconds` via Bash, or capture a timestamp in ISO-8601 `YYYY-MM-DDTHH:MM:SS` form).
2. Just after the stage's agent returns, record `stage_end_iso` the same way.
3. Compute `duration_seconds = stage_end_iso - stage_start_iso` and format as `H:MM:SS` (hours, minutes, seconds).
4. Record `start`, `end`, and `duration` in the manifest's **Duration Summary** table (see format below). For Stage 3 review loop rounds, record one row per execution using labels like `3 - Code Review (Round 1)`, etc. For Stage 4 test loop rounds, use labels like `4 - Self-Testing (Round 1)`, etc.

For the Stage 3 review loop:
- Mark Stage 3 `in_progress` when Round 1 starts, and keep it `in_progress` until the full review loop exits.
- Mark Stage 3a `in_progress` when the first Stage 3a round starts, and Stage 3b `in_progress` when the first Stage 3b round starts.
- Append brief per-round summaries into the Stage 3 / 3a / 3b task descriptions.
- Only mark Stage 3 / 3a / 3b `completed` after the review loop finishes (either `all_passed`, `no_confirmed_defects`, or `max_rounds_reached`).

For the Stage 4 test loop:
- Mark Stage 4 `in_progress` when Round 1 starts, and keep it `in_progress` until the full test loop exits.
- Mark Stage 4a `in_progress` when the first Stage 4a round starts, and Stage 4b `in_progress` when the first Stage 4b round starts.
- Append brief per-round summaries into the Stage 4 / 4a / 4b task descriptions.
- Only mark Stage 4 / 4a / 4b `completed` after the test loop finishes (either `all_passed`, `no_confirmed_defects`, or `max_rounds_reached`).

Also maintain a manifest file at **`OUTPUT/pipeline-manifest.md`** — update it after every stage with status, per-stage start/end timestamps, wall-clock duration, and a cumulative inventory of all output files (documents, generated code, build artifacts, reports).

### Manifest duration format

In `OUTPUT/pipeline-manifest.md`, include a **Duration Summary** table:

```markdown
## Duration Summary

| Stage | Start | End | Duration (H:MM:SS) |
|-------|-------|-----|--------------------|
| 1 - Logic Development (Context Builder) | 2026-04-20T10:00:00 | 2026-04-20T10:05:12 | 0:05:12 |
| 1a - Logic Coding | ... | ... | ... |
| ... | ... | ... | ... |
| **TOTAL** | first start | last end | **H:MM:SS** |
```

---

## Defect Tracking

After each **review**, **fix**, or **test** stage completes, read the corresponding report file from `OUTPUT` and extract defect statistics. Record these in the manifest's **Defect Summary** table.

### Extraction rules per stage

| Stage | Report File | What to Extract |
|-------|-------------|-----------------|
| **3 — Code Review** | `review-round-N/code-review-report.md` | From the **Overview** section, extract `Total Scenarios` and the verdict breakdown: `PASS`, `PARTIAL`, `FAIL`, `UNABLE TO VERIFY` counts. **Defects found** = count of `FAIL` + `PARTIAL` verdicts. Also note the **Overall Verdict** (`PASS` / `PASS WITH ISSUES` / `NEEDS REWORK`). Record one row per review round. |
| **3a — Review Fix** | `review-round-N/review-fix-report.md` | From the **Overview** section, extract: `Total Issues in Report`, `Verified (CONFIRMED)`, `False Positives`, `Successfully Fixed`, `Failed to Fix`, `Fix Success Rate`. **Defects fixed** = `Successfully Fixed`. **Defects not fixed** = `Failed to Fix`. Use this to populate the same review round row as Stage 3. |
| **4 — Self-Testing** | `round-N/self-test-report.md` | From the **测试概览** or **测试总结** section, extract: `总用例数` (total cases), `通过` (passed), `失败` (failed), `通过率` (pass rate). **Defects found** = `失败` count. Record one row per round. |
| **4a — Self-Test Fix** | `round-N/self-test-fix-report.md` | From the **概览** section, extract: `报告中失败 scenario 总数` (total failed), `白盒确认问题存在` (confirmed), `白盒判定为误报` (false positives), `修复成功` (fixed), `修复失败` (failed to fix). **Defects fixed** = `修复成功`. **Defects not fixed** = `修复失败`. Use this to populate the same round row as Stage 4. |

### How to extract

After the agent completes and writes the report file, read the report and search for the key fields listed above. The values are typically in the first few sections of each report. If a field is missing or the report format is unexpected, record `N/A` for that field and add a note.

### Manifest defect format

In `OUTPUT/pipeline-manifest.md`, include a **Defect Summary** table after the Duration Summary:

```markdown
## Defect Summary

| Stage | Report File | Defects Found | Defects Fixed | Not Fixed | Details |
|-------|-------------|---------------|---------------|-----------|---------|
| 3 Loop - Round 1 | review-round-1/code-review-report.md + review-round-1/review-fix-report.md | X (Y FAIL + Z PARTIAL) | D fixed | E not fixed | Overall: PASS WITH ISSUES; confirmed=B; false positives=C; rebuild=SUCCESS |
| 3 Loop - Round 2 | review-round-2/code-review-report.md + review-round-2/review-fix-report.md | X (Y FAIL + Z PARTIAL) | D fixed | E not fixed | Overall: PASS; stop=all_passed |
| 3 Loop - Summary | review-round-*/... | Total found across rounds | Total fixed across rounds | Remaining in final round | Rounds executed: N / MAX_ROUNDS_REVIEW; stop reason: all_passed/no_confirmed_defects/max_rounds_reached |
| 4 Loop - Round 1 | round-1/self-test-report.md + round-1/self-test-fix-report.md | X failed / Y total | C | D | Pass rate: ZZ%; confirmed=B; false positives=F; rebuild=SUCCESS |
| 4 Loop - Round 2 | round-2/self-test-report.md + round-2/self-test-fix-report.md | X failed / Y total | C | D | Pass rate: ZZ%; confirmed=B; false positives=F; rebuild=SUCCESS; stop=all_passed |
| 4 Loop - Summary | round-*/... | Total found across rounds | Total fixed across rounds | Remaining in final round | Rounds executed: N / MAX_ROUNDS_TEST; stop reason: all_passed/max_rounds_reached |
```

For stages that are not review/fix/test (Stages 1–2), no row is needed in this table.
For the Stage 3 loop, combine review and fix results into one row per round plus one summary row.
For the Stage 4 loop, combine test and fix results into one row per round plus one summary row.

---

## Pipeline Execution

### Stage 1 — Logic Development (Context Builder)

Flags: `skip-plan-builder: true|false` (default `false`) — when `true`, skip this stage and reuse an existing `OUTPUT/logic/plan.md`.

Prompt format (applies to both Stage 1 and Stage 1a): ONLY the key-value lines below. No natural language, step lists, or Markdown.

1. Launch the logic context builder agent:
   ```
   Agent(
     subagent_type="logic-context-builder",
     prompt="SRC\ncangjie_project_dir: HMOS\nspec_file: SPEC\noutput_path: OUTPUT/logic\nplugin_path: PLUGIN"
   )
   ```
2. Verify `OUTPUT/logic/plan.md` exists.
3. Verify the context packet does not contain `## Edit Plan` or
   `## Completion Evidence` (acceptance assertions are authored by the
   orchestrator, not the context builder). It should contain
   `## Rule Query Targets`, `## Proven API Mapping`,
   `## Owner And Source Facts`, `## Coverage Ledger Skeleton`, `## Forbidden`,
   and `## Advisory Gaps`.

### Stage 1a — Logic Coding

Stage 1a is orchestrator-driven multi-run coding. Shared Stage-1 files live in
`OUTPUT/logic/`. The orchestrator owns:

- `OUTPUT/logic/coverage-ledger.md` — the scheduling/tracking master: one row per
  spec atomic runtime behavior AND per `code heavy-refactor` unit, carrying
  `scenario_id`, `behavior_id`, dependent capability, classification, assigned
  `output_path`, and `run_status`; updated after every coder run. A unit is done
  when its row is `implemented`, `blocked`, or `not-applicable`.
- `OUTPUT/logic/run-manifest.md` — orchestrator-authored acceptance assertions
  (test-driven and exhaustive over ledger behaviors). Each implemented or
  blocked behavior row must have a manifest row. Prefer call-level checks:
  after a behavior is implemented, an existing caller `F` invokes the new symbol
  `G` with input/state `X` and must return/observe `Y`; for branch-only
  behavior, record the branch condition and observable state transition. The
  orchestrator writes these from the spec, the context packet's owner/source
  facts, and the coverage-ledger skeleton. This is the acceptance contract, not
  a scheduling map.
- Per-run output directories:
  - light batch: `OUTPUT/logic/light/`
  - heavy scenarios: `OUTPUT/logic/<unique-id>/`

Scenario, behavior, and heavy-refactor ids only need to be unique and reused
consistently across every prompt, ledger row, output directory, and manifest
row. Prefer the spec's stable scenario numbers; assign deterministic
`behavior-001` ids within each scenario in source order.

1. Launch a read-only triage run of the logic coding agent:
   ```
   Agent(
     subagent_type="logic-coder",
     prompt="SRC\ncangjie_project_dir: HMOS\nspec_file: SPEC\nplan_file: OUTPUT/logic/plan.md\nshared_logic_dir: OUTPUT/logic\ncoverage_ledger: OUTPUT/logic/coverage-ledger.md\noutput_path: OUTPUT/logic/triage\nplugin_path: PLUGIN\nrun_mode: triage_only"
   )
   ```
2. Verify `OUTPUT/logic/coverage-ledger.md` exists and every spec atomic
   runtime behavior is classified as `light`, `heavy`, `blocked`, or
   `not-applicable`. Reject triage output that has one row for a scenario while
   the spec contains multiple runtime APIs, fallback branches, callbacks, or
   error contracts. Record each unit's assigned `output_path` and `run_status`
   in the ledger — scheduling lives here:

   ```markdown
   | scenario_id | behavior_id | dependent_capability | classification | output_path | run_status | commit_id |
   | --- | --- | --- | --- | --- | --- | --- |
   ```

   Then author `OUTPUT/logic/run-manifest.md` acceptance assertions from the spec
   plus the context packet's owner/source facts. There must be at least one row
   for every ledger behavior except rows explicitly marked `not-applicable` with
   a spec reason:

   ```markdown
   | scenario_id | behavior_id | caller/trigger (F) | target symbol/branch (G) | input/state (X) | expected observable (Y) | check |
   | --- | --- | --- | --- | --- | --- | --- |
   ```

3. Launch one light batch run when at least one scenario is classified
   `light`:
   ```
   Agent(
     subagent_type="logic-coder",
     prompt="SRC\ncangjie_project_dir: HMOS\nspec_file: SPEC\nplan_file: OUTPUT/logic/plan.md\nshared_logic_dir: OUTPUT/logic\ncoverage_ledger: OUTPUT/logic/coverage-ledger.md\nrun_manifest: OUTPUT/logic/run-manifest.md\noutput_path: OUTPUT/logic/light\nplugin_path: PLUGIN\nassigned_scenarios: <comma-separated light behavior ids>"
   )
   ```
   After it returns, read `OUTPUT/logic/light/run-status.md`,
   `OUTPUT/logic/light/coverage-ledger.md`, and
   `OUTPUT/logic/light/commit-info.md`. Merge scenario statuses into the shared
   ledger. White-box check each implemented behavior against its run-manifest
   assertion (does caller/trigger `F` reach `G`, does `G` return/observe `Y`
   for `X`); record the `check` result and, on failure, mark the behavior for
   rework.

4. For each `heavy` behavior, cold-spawn a separate logic coder run with its own
   output directory:
   ```
   Agent(
     subagent_type="logic-coder",
     prompt="SRC\ncangjie_project_dir: HMOS\nspec_file: SPEC\nplan_file: OUTPUT/logic/plan.md\nshared_logic_dir: OUTPUT/logic\ncoverage_ledger: OUTPUT/logic/coverage-ledger.md\nrun_manifest: OUTPUT/logic/run-manifest.md\noutput_path: OUTPUT/logic/<unique-id>\nplugin_path: PLUGIN\nassigned_scenarios: <behavior id>"
   )
   ```
   Cold spawn is required for heavy behaviors so one large rewrite does not
   consume or contaminate another behavior's context. Cross-run consistency is
   through disk: owner/source facts, generated `.cj` files, the shared ledger,
   and the run manifest. After the run returns, white-box check the implemented
   behavior against its run-manifest assertion and record the `check` result.

5. If a coder run returns `run_status: awaiting_human_decision`, read that
   run's `issues.md`. Write an approval note into the same output directory
   using the voice of a human decision maker. The decision should affirm that
   the coder may use the existing rule evidence to perform an equivalent
   rewrite, while preserving the spec's observable behavior and ledger
   accounting. Then resume the same coder run with the existing context and the
   approval answer. Do not tell the coder that this approval is automatic or
   always affirmative.

6. Continue light/heavy scheduling until every behavior in
   `OUTPUT/logic/coverage-ledger.md` is `implemented`, `blocked`, or
   `not-applicable`. No assigned behavior may remain `pending`. Every
   `implemented` behavior must have its run-manifest assertion `check` recorded
   as `PASS`; every `blocked` behavior must name the missing proof/API and be
   recorded as a Stage-1 known defect in the manifest. A scenario is complete
   only when all of its behavior rows are complete. The assertions are the
   acceptance contract that the Stage 3 code reviewer and the self-test stage
   verify against (no new test infrastructure is added here).

7. Select the Stage-1 logic commit id for downstream review:
   - Prefer the latest successful heavy run commit if heavy runs modified code.
   - Otherwise use the light run commit.
   - If no run committed code, write `commit_id: none`.
   Copy the selected commit info to `OUTPUT/commit-info.md` and verify it
   contains either a full hex `commit_id` or `commit_id: none`.

8. `OUTPUT/logic/*/coding-summary.md` files are human-readable auxiliary
   outputs. Downstream stages consume only `OUTPUT/commit-info.md`, the project
   files, and the spec.

9. **Generate `OUTPUT/code-mapping.md`** (first pass, post-conversion) — run
   the **Generate Code Mapping** step (defined after Stage 4b). This is the
   function-level source→Cangjie mapping (Java/Kotlin or Swift on the source
   side) that Stage 3c test-case-generation
   and Stage 4 self-test consume. Record its path in the manifest. This first
   pass reflects the logic-coder commit; it will be refreshed after review-fix.

### Stage 2 — Compilation and Build

1. Launch the **build-fixer** agent. When `SIGNED=false`, pass `--unsigned`; otherwise pass no signing flag (signed is build-fixer's default).
2. Input: `harmony_project_dir`: `HMOS`, `output_path`: `OUTPUT`.
3. The agent runs the build-fix loop (up to 20 iterations), writes `build-fix-report.md` into `OUTPUT`, and writes `build-fix-commit-info.md`.
4. Read `OUTPUT/build-fix-report.md` and record `Build Status`, copied HAP path, and any blocker in the manifest. If the report is missing because the agent failed before writing it, create a manifest entry with `Build Status: FAILED`, `blocker: missing build-fix-report.md`, and continue using the general error-handling rules. The pipeline is Cangjie-only, so no `Backend` field is required.
5. If the build succeeds, the built `.hap` is copied to `OUTPUT/entry-default-{HAP_KIND}.hap`. Note its exact location in the manifest.
6. After the agent completes, read `OUTPUT/build-fix-commit-info.md` and note the commit ID (may be a real hash or `none`). If the file is missing, record `commit_id: none` in the manifest with a note that the build-fixer did not emit commit info.

### Stage 3 — Code Review Loop (Review → Fix → Rebuild)

Treat Stage 3 → 3a → 3b as a loop that runs up to `MAX_ROUNDS_REVIEW` times.

#### Review Loop Setup

1. **Resolve the initial commit ID for code review** using the following priority:
   - Read `OUTPUT/commit-info.md` (written by Stage 1). If `commit_id` is a real hash, use it.
   - IMPORTANT: Use `commit-info.md` from Stage 1, NOT `build-fix-commit-info.md` from Stage 2. The first review must target the logic-dev commit, not the build-fix commit.
   - If neither file exists or both have `commit_id: none`, the code-reviewer agent will review the project holistically without commit-scoped extraction.
   - Store this as `REVIEW_COMMIT_ID`.
2. Initialize loop state:
   - `review_round = 1`
   - `review_rounds_executed = 0`
   - `review_stop_reason = none`
3. Mark Stage 3 `in_progress` when Round 1 begins. Keep Stage 3 / 3a / 3b tasks open until the full loop exits.

#### Per-Round Stage 3 / 3a / 3b Execution Order

For each `review_round` from `1..MAX_ROUNDS_REVIEW`, set `REVIEW_ROUND_DIR = OUTPUT/review-round-{review_round}` and execute the following three steps in order:

##### Review Round Step A — Stage 3 Code Review

1. Launch the **code-reviewer** agent.
2. Input:
   - `harmony_project_dir`: `HMOS`
   - `commit_id`: For Round 1, use `REVIEW_COMMIT_ID`. For Round 2+, review the project holistically (omit `commit_id` or pass `none`) since fixes have modified the codebase beyond the original commit scope.
   - `output_path`: `REVIEW_ROUND_DIR`
   - `test_case_path`: `SPEC`
3. If a valid `commit_id` is available, the agent will build commit-scoped code context via **codegraph** (`git diff` seed expanded with the codegraph code-graph tools — `node`/`callers`/`impact` plus `codegraph_explore`) before reviewing. If codegraph is unavailable, the agent falls back to direct git-diff analysis. If no `commit_id` is available, the agent reviews the project holistically without commit-scoped extraction.
4. The agent writes `REVIEW_ROUND_DIR/code-review-report.md` with per-scenario
   and per-atomic-behavior verdicts. If a scenario contains multiple ledger
   behaviors, the reviewer must report behavior-level gaps; a scenario PASS is
   valid only when every required behavior row passes.
5. **Extract defect stats**: Read `REVIEW_ROUND_DIR/code-review-report.md`, extract the verdict breakdown (PASS/PARTIAL/FAIL/UNABLE TO VERIFY counts) and overall verdict.
6. Compute `review_all_passed`:
   - `true` if the overall verdict is `PASS` and there are zero `FAIL` or `PARTIAL` verdicts.
   - `false` otherwise.
   If the report is missing or malformed, do **not** treat the round as passed.
7. If `review_all_passed == true`, set `review_stop_reason = all_passed`, skip Stage 3a and 3b for this round, and exit the loop.
8. Update the Stage 3 task description with a brief round summary (for example: `Round 1: 8 PASS, 2 PARTIAL, 1 FAIL`).

##### Review Round Step B — Stage 3a Review Fix

1. Mark Stage 3a `in_progress` when the first Stage 3a round begins.
2. Launch the **review-fixer** agent.
3. Input:
   - `review_report_path`: `REVIEW_ROUND_DIR/code-review-report.md`
   - `harmony_project_dir`: `HMOS`
   - `SRC` — the source project line, `android_project_dir: ANDROID` (Android) or `ios_project_dir: IOS` (iOS)
   - `output_path`: `REVIEW_ROUND_DIR`
4. The agent verifies each issue from the code review report, fixes confirmed issues, and writes `REVIEW_ROUND_DIR/review-fix-report.md`.
5. **Extract defect stats**: Read `REVIEW_ROUND_DIR/review-fix-report.md`, extract total issues, confirmed, false positives, successfully fixed, failed to fix, and fix success rate.
6. Compute `review_no_confirmed_defects`:
   - `true` if the fix report exists AND confirmed issues == 0 (all reported issues are false positives).
   - `false` otherwise.
7. Update the Stage 3a task description with a brief round summary (for example: `Round 1: confirmed=3, fixed=2, failed=1`).

##### Review Round Step C — Stage 3b Rebuild after Review Fix

1. Mark Stage 3b `in_progress` when the first Stage 3b round begins.
2. Launch the **build-fixer** agent. When `SIGNED=false`, pass `--unsigned`; otherwise pass no signing flag (signed is build-fixer's default).
3. Input: `harmony_project_dir`: `HMOS`, `output_path`: `REVIEW_ROUND_DIR`.
4. The agent writes `REVIEW_ROUND_DIR/build-fix-report.md` and `REVIEW_ROUND_DIR/build-fix-commit-info.md`.
5. If the build succeeds, the built `.hap` is copied to `REVIEW_ROUND_DIR/entry-default-{HAP_KIND}.hap`. Note its exact location in the manifest.
6. Append one Defect Summary row for this round by combining the parsed Stage 3 and Stage 3a results into a single row labeled `3 Loop - Round {review_round}`.
7. Update the Stage 3b task description with a brief round summary (for example: `Round 1: build success`).
8. Increment `review_rounds_executed`.
9. **Loop stop decision** (after 3b completes):
    - If `review_no_confirmed_defects == true`, set `review_stop_reason = no_confirmed_defects` and exit the loop. Rationale: all reported issues were judged as false positives by verification, no real defects remain.
    - Else if confirmed issues remain and `review_round < MAX_ROUNDS_REVIEW`, continue to the next round. Do not downgrade confirmed missing runtime behavior to a known limitation merely because the build succeeds.
    - Else if `review_round == MAX_ROUNDS_REVIEW`, set `review_stop_reason = max_rounds_reached` and exit the loop.
    - Else continue to the next round.

#### Review Loop Finalization

After the review loop exits:

1. Append one Defect Summary row labeled `3 Loop - Summary` with total defects found across rounds, total fixed across rounds, remaining defects in the final round, `review_rounds_executed`, and `review_stop_reason`. If the final round has confirmed issues that are not fixed, the overall pipeline status must be `BUILD SUCCESS, SPEC PARTIAL, REVIEW DEFECTS REMAINING` (or `NEEDS REWORK` when any FAIL remains), not `all green`.
2. Add a short review loop summary in the manifest, including:
   - `Configured max rounds: MAX_ROUNDS_REVIEW`
   - `Rounds executed: review_rounds_executed`
   - `Stop reason: review_stop_reason` — one of: `all_passed` (all scenarios PASS in code review), `no_confirmed_defects` (reported issues all false positives), `max_rounds_reached` (hit the round limit with real defects remaining)
   - `Final round: review-round-{review_rounds_executed}`
3. Mirror the final review round outputs back to the root `OUTPUT` directory using the canonical filenames for backward compatibility:
   - `OUTPUT/code-review-report.md`
   - `OUTPUT/review-fix-report.md` (if 3a ran in the final round)
   - `OUTPUT/build-fix-report.md` (overwrites Stage 2 report, if 3b ran in the final round)
   - `OUTPUT/build-fix-commit-info.md` (overwrites Stage 2 commit info, if 3b ran in the final round)
   - If the final round's build produced a `.hap`, copy it to `OUTPUT/entry-default-{HAP_KIND}.hap` (replaces Stage 2 `.hap` if present).
4. Mark Stage 3 / 3a / 3b `completed` only after the full loop finishes.
5. **Refresh `OUTPUT/code-mapping.md`** (second pass, post-review-fix) —
   re-run the **Generate Code Mapping** step so the Cangjie-side line ranges
   reflect any code changes made by review-fixer. Overwrites the first-pass
   file. Record the refresh in the manifest with a note that line ranges are
   now final.

### Stage 3a — Review Fix

Stage 3a is executed as **Review Round Step B** inside the Stage 3 loop above. Do not run Stage 3a outside that loop.

### Stage 3b — Rebuild after Review Fix

Stage 3b is executed as **Review Round Step C** inside the Stage 3 loop above. Do not run Stage 3b outside that loop.

### Stage 3c — Test Case Generation

**Skip check**: If `SKIP_TEST_CASE_GEN == true`, immediately mark Stage 3c-1 / 3c-2 as `completed` with description "Skipped — skip_test_case_gen=true". Record a single Duration Summary row with `Duration = SKIPPED`. Add a note in the manifest: `Stage 3c skipped by user configuration (skip_test_case_gen=true)`. Then proceed directly to Stage 4.

**Precondition**: Stage 3c requires the source project (`ANDROID`/`android_project_dir` or `IOS`/`ios_project_dir`, whichever was provided) and `SPEC` (spec_file_path). If no source project is available, skip Stage 3c entirely with a note: "Stage 3c skipped — no android_project_dir or ios_project_dir available for code analysis."

Stage 3c has two sub-stages executed in sequence, with a user approval gate between them:

#### Stage 3c-1 — Test Case Scenario Generation

1. Mark Stage 3c-1 `in_progress`.
2. Launch the **test-case-scenario-generator** agent:

   ```
   Agent(
     subagent_type="test-case-scenario-generator",
     description="Generate high-level test scenarios",
     prompt="spec_file_path: SPEC\nSRC\noutput_path: OUTPUT"
   )
   ```

3. After the agent returns, verify that `OUTPUT/scenario_spec.md` exists. If not, report the error and mark Stage 3c-1 as failed with note "scenario_spec.md not generated". Skip Stage 3c-2 and proceed to Stage 4 with `TEST_CASE` unchanged.
4. Mark Stage 3c-1 `completed` with description including the number of scenarios generated (read the first few lines of `OUTPUT/scenario_spec.md` to extract counts).

#### Stage 3c-2 — Test Case Generation (with User Approval)

1. **User approval gate**: Present the generated `scenario_spec.md` to the user for review. Use `AskUserQuestion`:

   ```
   question: "scenario_spec.md 已生成，请审批测试场景是否完整准确。"
   options:
     - { label: "审批通过，继续生成详细测试用例", description: "场景覆盖完整，可以进入下一步" }
     - { label: "需要修改", description: "请在补充消息中说明需要修改的内容" }
     - { label: "跳过测试用例生成", description: "跳过 Stage 3c-2，使用已有的 test_case.md" }
   ```

   - If "审批通过" → proceed to step 2.
   - If "需要修改" → incorporate the user's feedback, ask the user whether to regenerate `scenario_spec.md` (re-run Stage 3c-1) or proceed with the existing version.
   - If "跳过测试用例生成" → mark Stage 3c-2 as `completed` with note "Skipped by user — using existing test_case.md". Proceed to Stage 4 with `TEST_CASE` unchanged.

2. Mark Stage 3c-2 `in_progress`.
3. Launch the **test-case-generator** agent:

   ```
   Agent(
     subagent_type="test-case-generator",
     description="Generate detailed test case steps",
     prompt="scenario_spec_path: OUTPUT/scenario_spec.md\nSRC\noutput_path: OUTPUT"
   )
   ```

4. After the agent returns, verify that `OUTPUT/test_case.md` exists. If generated successfully:
   - Update `TEST_CASE = OUTPUT/test_case.md` (this overrides the default `OUTPUT/test_case.md` — it now points to the freshly generated file).
   - Record the location in the manifest.
5. If the agent fails, mark Stage 3c-2 as failed with note "test_case.md generation failed — using existing test_case.md if available". Proceed to Stage 4 with `TEST_CASE` unchanged.
6. Mark Stage 3c-2 `completed` with description including the number of scenarios and steps generated.

**Duration tracking**: Record one row per sub-stage in the manifest's Duration Summary table:
- `3c-1 - Test Case Scenario Generation`
- `3c-2 - Test Case Generation`

### Stage 4 — Self-Testing Loop (On-Device Verification)

**Skip check**: If `SKIP_TEST == true`, immediately mark Stage 4 / 4a / 4b as `completed` with description "Skipped — skip_test=true (no real device available)". Record a single Duration Summary row with `Duration = SKIPPED`. Add a note in the manifest: `Stage 4 loop skipped by user configuration (skip_test=true)`. Then proceed directly to the **Final Summary**.

Treat Stage 4 → 4a → 4b as a loop that runs up to `MAX_ROUNDS_TEST` times.

#### Loop Setup

1. **Locate the initial HAP file**: Use the `.hap` mirrored to `OUTPUT/` by the Stage 3 review loop finalization (or from Stage 2 if the review loop did not produce one). Prefer `OUTPUT/entry-default-{HAP_KIND}.hap`, then the newest `OUTPUT/*-{HAP_KIND}.hap`. If no `.hap` is found in `OUTPUT/`, fall back to the newest `HMOS/entry/build/default/outputs/default/*-{HAP_KIND}.hap`, then the newest `HMOS/entry/build/**/outputs/**/*-{HAP_KIND}.hap`.
2. Store the resolved path as `CURRENT_HAP`.
3. **`TEST_CASE` existence guard**: If `TEST_CASE` does not exist, mark Stage 4 / 4a / 4b as failed with note "No test case file available" and skip the loop entirely.
4. Initialize loop state:
   - `round = 1`
   - `rounds_executed = 0`
   - `stop_reason = none`
5. Mark Stage 4 `in_progress` when Round 1 begins. Keep Stage 4 / 4a / 4b tasks open until the full loop exits.

#### Per-Round Stage 4 / 4a / 4b Execution Order

For each `round` from `1..MAX_ROUNDS_TEST`, set `ROUND_DIR = OUTPUT/round-{round}` and execute the following three steps in order:

##### Round Step A — Stage 4 Self-Testing

> 🚨 **CRITICAL**: The self-tester sub-agent owns ALL batch polling (T6/T7). The orchestrator (build agent) must NEVER write its own `Start-Sleep` loop or polling bash to wait for the batch — this blocks the agent loop and triggers the platform watchdog kill. If self-tester returns before batch `status=COMPLETED`, do NOT re-invoke self-tester or poll manually. Instead: kill the batch (`self_test_runner.py kill`), mark this round as Stage 4 FAILED (reason: self-tester exited while RUNNING), and enter the next round with `setup=true`.

> ⚠️ **`CURRENT_HAP` must reflect the latest build**: If a previous round's Stage 4b produced a new HAP, `CURRENT_HAP` should already point to that HAP (e.g., `round-{N-1}/entry-default-{HAP_KIND}.hap`). Do NOT reuse the original HAP from Stage 2/3b in subsequent rounds.

1. If `CURRENT_HAP` is missing, do **not** launch the test. Record this round as Stage 4 failure with note "No HAP file available — build may have failed in Stage 2/3b or a previous 4b round".
2. If `CURRENT_HAP` exists, launch the **self-tester**.
3. Input (round 1):
   - `hap_path`: `CURRENT_HAP`
   - `output_path`: `OUTPUT` (the ROOT — the agent always writes here)
   - `test_case_path`: `TEST_CASE`
   - `pre_test_case_path`: `PRE_TEST_CASE` (only include this line when the file exists)
   - `setup`: `true`
4. Input (round 2+):
   - `hap_path`: `CURRENT_HAP`
   - `output_path`: `OUTPUT` (still the ROOT)
   - `setup`: `false`
5. The agent verifies device connectivity, invokes `self_test_runner.py run` to set up the environment (`uv sync`), install the HAP, and run test cases. **Pre-cases are folded into `OUTPUT/testcases.json` by the agent's S4/S5 step during round 1's `setup: true` invocation; they run first in the same batch — no separate pre-case file or parameter is needed downstream.** The agent writes `OUTPUT/self-test-report.md`, `OUTPUT/task/`, and (round 1 only) `OUTPUT/testcases.json` + `OUTPUT/app-metadata.json` + `OUTPUT/_extracted.json`.
6. After round 1's agent returns, read `OUTPUT/app-metadata.json` and extract `project_root` → `PROJECT_ROOT`. For round 2+, re-read `OUTPUT/app-metadata.json` before invoking the agent; if the previous round's `OUTPUT/round-{round-1}/app-metadata.json` exists (build-fixer may have written one for a relocated project root), the round-dir copy overrides the root copy for this round.
7. Snapshot per-round artifacts to `ROUND_DIR` after the agent returns: copy `OUTPUT/self-test-report.md` → `ROUND_DIR/self-test-report.md`, `OUTPUT/task/` → `ROUND_DIR/task/`, and (round 1 only) `OUTPUT/_extracted.json` → `ROUND_DIR/_extracted.json`. Skip any source that is missing.
8. Read `ROUND_DIR/self-test-report.md` and extract total cases, passed, failed, and pass rate when the report exists.
9. Compute `round_all_passed` only when the report can be parsed clearly and:
   - `总用例数` is known
   - `失败 == 0`
   - `通过 == 总用例数`
   If the report is missing or fields are malformed, do **not** treat the round as passed.
10. Update the Stage 4 task description with a brief round summary (for example: `Round 1: 3/12 failed`).

##### Round Step B — Stage 4a Self-Test Fix

1. Mark Stage 4a `in_progress` when the first Stage 4a round begins.
2. If `ROUND_DIR/self-test-report.md` exists, launch the **self-test-fixer** agent.
3. Input:
   - `self_test_report_path`: `ROUND_DIR/self-test-report.md`
   - `harmony_project_dir`: `HMOS`
   - `SRC` — the source project line, `android_project_dir: ANDROID` (Android) or `ios_project_dir: IOS` (iOS)
   - `output_path`: `ROUND_DIR`
4. The agent analyzes failed feature points from the self-test report, references the source project (Android or iOS) for correct behavior, fixes HarmonyOS code, and writes `ROUND_DIR/self-test-fix-report.md`.
5. If `ROUND_DIR/self-test-report.md` is missing, do **not** launch the fixer. Record this round as `Skipped — missing self-test report`.
6. Read `ROUND_DIR/self-test-fix-report.md` when it exists, extract total failed scenarios, confirmed, false positives, successfully fixed, and failed to fix.
7. Compute `round_no_confirmed_defects`:
   - `true` if the fix report exists AND `白盒确认问题存在 == 0` (all failures are false positives, or the report says "No failures to fix — all scenarios passed").
   - `false` otherwise (at least one confirmed defect exists, or the fix report is missing/malformed).
8. Update the Stage 4a task description with a brief round summary (for example: `Round 1: confirmed=3, fixed=2, failed=1`).

##### Round Step C — Stage 4b Rebuild after Self-Test Fix

1. Mark Stage 4b `in_progress` when the first Stage 4b round begins.
2. Launch the **build-fixer** agent. When `SIGNED=false`, pass `--unsigned`; otherwise pass no signing flag (signed is build-fixer's default).
3. Input: `harmony_project_dir`: `HMOS`, `output_path`: `ROUND_DIR`.
4. The agent writes `ROUND_DIR/build-fix-report.md` and `ROUND_DIR/build-fix-commit-info.md`.
5. ⚠️ **CRITICAL — Update `CURRENT_HAP` for the next round**: If the build succeeds, the built `.hap` is copied to `ROUND_DIR/entry-default-{HAP_KIND}.hap`. You **MUST** update `CURRENT_HAP` so that the next round's Stage 4 self-tester uses the newly built HAP (not the original one). Update using this priority:
   - `ROUND_DIR/entry-default-{HAP_KIND}.hap`
   - newest `ROUND_DIR/*-{HAP_KIND}.hap`
   - otherwise keep the previous `CURRENT_HAP` and record that this round did not produce a fresh HAP
6. Append one Defect Summary row for this round by combining the parsed Stage 4 and Stage 4a results into a single row labeled `4 Loop - Round {round}`.
7. Update the Stage 4b task description with a brief round summary (for example: `Round 1: build success, hap=...`).
8. Increment `rounds_executed`.
9. **Loop stop decision** (after 4b completes):
    - If `round_all_passed == true`, set `stop_reason = all_passed` and exit the loop.
    - Else if `round_no_confirmed_defects == true`, set `stop_reason = no_confirmed_defects` and exit the loop. Rationale: all failures were judged as false positives (AutoTest limitations / environment issues) by white-box review, no code was changed, so repeating the test would yield identical results.
    - Else if `round == MAX_ROUNDS_TEST`, set `stop_reason = max_rounds_reached` and exit the loop.
    - Else continue to the next round.

#### Loop Finalization

After the loop exits:

1. Append one Defect Summary row labeled `4 Loop - Summary` with total defects found across rounds, total fixed across rounds, remaining defects in the final round, `rounds_executed`, and `stop_reason`.
2. Add a short Stage 4 loop summary in the manifest, including:
   - `Configured max rounds: MAX_ROUNDS_TEST`
   - `Rounds executed: rounds_executed`
   - `Stop reason: stop_reason` — one of: `all_passed` (all tests green), `no_confirmed_defects` (failures exist but all judged as false positives by white-box review), `max_rounds_reached` (hit the round limit with real defects remaining)
   - `Final round: round-{rounds_executed}`
3. Mirror the final round's `OUTPUT/round-{rounds_executed}/` Fix/Build artifacts back to `OUTPUT/` root using the canonical filenames (the test report and `task/` are already at `OUTPUT/` root as the latest copies — they do NOT need mirroring):
   - `OUTPUT/self-test-fix-report.md` ← `OUTPUT/round-{rounds_executed}/self-test-fix-report.md` (if present)
   - `OUTPUT/build-fix-report.md` ← `OUTPUT/round-{rounds_executed}/build-fix-report.md` (if present)
   - `OUTPUT/self-test-fix-commit-info.md` ← `OUTPUT/round-{rounds_executed}/self-test-fix-commit-info.md` (if present)
   - `OUTPUT/build-fix-commit-info.md` ← `OUTPUT/round-{rounds_executed}/build-fix-commit-info.md` (if present)
   - `OUTPUT/entry-default-{HAP_KIND}.hap` ← `CURRENT_HAP` (the final HAP, which lives under `OUTPUT/round-{rounds_executed}/`); skip when `CURRENT_HAP` is already `OUTPUT/entry-default-{HAP_KIND}.hap`
   - `OUTPUT/screenshots/` when the final report still references `screenshots/...`
4. When mirroring Fix/Build files back to `OUTPUT`, treat the final round directory as the source of truth and ensure the mirrored root-level reports still reference files that actually exist at the root level.
5. Mark Stage 4 / 4a / 4b `completed` only after the full loop finishes.

### Stage 4a — Self-Test Fix

Stage 4a is executed as **Round Step B** inside the Stage 4 loop above. Do not run Stage 4a outside that loop.

### Stage 4b — Rebuild after Self-Test Fix

Stage 4b is executed as **Round Step C** inside the Stage 4 loop above. Do not run Stage 4b outside that loop.

---

## Generate Code Mapping

Produce `OUTPUT/code-mapping.md` — a function-level source→Cangjie mapping (source side is Java/Kotlin for Android, Swift for iOS) that Stage 3c (test-case generation) and Stage 4 (self-test) read to know, per scenario behavior, which source file the expected behavior comes from and which Cangjie symbol/function implements it (so a failing test points at the exact file:line to fix). Run this step twice: once after Stage 1a (first pass, logic-coder commit) and once after the Stage 3 review loop (refresh, post-review-fix line ranges).

**Do NOT re-derive the mapping from scratch.** The mapping already exists, scattered across Stage-1 artifacts. This step **aggregates + line-range-calibrates** it into one self-describing file.

### Inputs (read these)

1. `OUTPUT/logic/plan.md` — extract these sections (authored by logic-context-builder):
   - `## Rule Query Targets` — rows: `capability | java_file | java_range | target_cj_file | target_symbol | context7_query | status | evidence_file`
   - `## Proven API Mapping` — rows: `capability | API family | concrete symbol/API | evidence file | correctness dimensions`
   - `## Owner And Source Facts` — producer/consumer/target-symbol anchors
   - `## Coverage Ledger Skeleton` — rows: `scenario_id | behavior_id | source anchor | target anchor | expected behavior | dependent capability | status`
2. `OUTPUT/logic/coverage-ledger.md` — final per-behavior rows (source/target anchors may have been refined by logic-coder runs).
3. `<spec_output_dir>/.trace/<feature>.md` — source-side (Java/Kotlin or Swift) entry points, `interaction` (per-indicator file:line + resource ids), `data_flow`, `core business entities` (Proto fields). This is the authoritative source-side line-range source.
4. `git diff <baseline>..HEAD -- <HMOS>/entry/src/main/cangjie` — exact Cangjie-side changed files/functions.

### Calibrate Cangjie-side line ranges (do NOT trust plan prose)

For every `target_cj_file` / `target_symbol` from plan/ledger, **grep the current `.cj` source** to get the real line range (plan ranges may predate logic-coder/review-fixer edits):

```
grep -nE "func <symbol>|public func <symbol>|class <symbol>" <HMOS>/entry/src/main/cangjie/<path>.cj
```

Record the actual `func` line and, if determinable, the range to the closing `}`. If a symbol moved or was renamed since plan, use the current name/line and note `drift` in `notes`. If a target symbol does not exist in current code, mark `status: missing` (do not fabricate a range).

### Output format

Write `OUTPUT/code-mapping.md` as Markdown with a fixed column schema so downstream modules can parse it. Structure:

- Header: scenario, source project root (Android or iOS), cangjie root, baseline→HEAD commits, generation pass (first/refresh), evidence sources.
- Field legend table.
- Mapping tables grouped by semantic area (e.g. computation, binding/display, data-layer). One row per mapping. Columns:

  | behavior | java_file | java_range | java_symbol | cj_file | cj_range | cj_symbol | mapping_kind | status | evidence_source |

  The `java_file` / `java_range` / `java_symbol` column names are a fixed schema — keep them unchanged even for an iOS source, where they carry the Swift-side anchors (file, line range, symbol) instead.

- `mapping_kind` ∈ `direct` (1:1 semantic), `split` (one source fn → several Cangjie fns), `merged` (several source fns → one Cangjie fn), `mock-standin` (Cangjie side is a mock/placeholder pending a sibling SPEC; data is fabricated — self-test must NOT assert on real data values, only computation/binding).
- `status` ∈ `proven`, `coder must verify`, `blocked`, `missing`.
- A "Self-test orientation" section: 2-4 example rows restated as "to test behavior X → expected from `java_file:range` → actual at `cj_file:cj_symbol` → on failure fix here".
- A "Not covered / out of scope" section listing non-target behaviors (protected functions, sibling-SPEC scope) so self-test does not generate cases for them.

### Notes

- If `plan.md` lacks `## Rule Query Targets` / `## Coverage Ledger Skeleton` (older plan revision), fall back to `.trace` for source-side anchors and `git diff` + grep for Cangjie anchors; mark `evidence_source: trace+grep (plan section absent)`.
- `mock-standin` rows must explicitly say which sibling SPEC will replace them, so self-test can skip or mark those cases.
- This step is orchestrator work (no subagent) — aggregate, grep, write. Keep it deterministic; do not let an LLM re-invent mappings.

## Error Handling

- If a stage **fails**, log the error in the manifest and task, then **continue to the next stage** unless the loop logic says to continue to the next round. If an expected report or commit-info file is missing after a failed stage, do not assume the file exists; record an explicit missing-artifact note in the manifest and use neutral defaults such as `FAILED`, `N/A`, or `commit_id: none`.
- Stage 3 uses a bounded Stage 3 → 3a → 3b review loop (up to `MAX_ROUNDS_REVIEW` rounds). Stage 3a addresses issues found by Stage 3, followed by Stage 3b (Rebuild) to ensure compilation. The loop exits when all scenarios pass, all issues are false positives, or `MAX_ROUNDS_REVIEW` is reached.
- If Stage 3a determines that all reported issues are false positives (`confirmed == 0`), the review loop exits after 3b with `review_stop_reason = no_confirmed_defects`.
- Stage 3c (Test Case Generation) is skipped when `SKIP_TEST_CASE_GEN == true` or when no source project (`ANDROID`/`IOS`) is available. If Stage 3c-1 fails to produce `scenario_spec.md`, Stage 3c-2 is skipped and the pipeline continues with the existing `TEST_CASE`. If Stage 3c-2 fails to produce `test_case.md`, the pipeline continues with the existing `TEST_CASE` (if any). Stage 3c failures do not block the pipeline.
- Stage 4 uses a bounded Stage 4 → 4a → 4b test loop (up to `MAX_ROUNDS_TEST` rounds). Stage 4a addresses failures found by Stage 4, followed by Stage 4b (Rebuild) to ensure compilation, then the pipeline either continues to the next round or exits the loop based on `all_passed` / `no_confirmed_defects` / `max_rounds_reached`.
- If Stage 4a determines that all failures are false positives (`confirmed == 0`), the test loop exits after 4b with `stop_reason = no_confirmed_defects` — because no code was changed and repeating the test would yield identical results.
- If a Stage 4 round fails before producing `round-N/self-test-report.md`, do not call Stage 4a with a missing report; record the round accordingly and continue to Stage 4b.
- If a Stage 4 report is malformed or required fields are missing, do not treat the round as passed; continue until `MAX_ROUNDS_TEST` is reached or a later round clearly passes.
- If a Stage 4 round passes but the same round's Stage 4b rebuild fails, stop the loop after that round if `round_all_passed == true`, but record clearly that the final rebuild failed and whether the previous `CURRENT_HAP` had to be retained.

---

## Final Summary

After the Stage 4 loop completes (or is skipped), print a concise summary:

1. Overall pipeline status (all green, or which stages had issues)
2. Location of `OUTPUT/pipeline-manifest.md` for full details
3. Stage 3 review loop summary: `MAX_ROUNDS_REVIEW`, `review_rounds_executed`, `review_stop_reason`, final review round directory
4. Stage 3c test case generation summary: If `SKIP_TEST_CASE_GEN == true`, print "Stage 3c skipped (skip_test_case_gen=true)". Otherwise, print the paths to `OUTPUT/scenario_spec.md` and `OUTPUT/test_case.md`.
5. Stage 4 test loop summary: If `SKIP_TEST == true`, print "Stage 4 skipped (skip_test=true, no real device)". Otherwise print `MAX_ROUNDS_TEST`, `rounds_executed`, `stop_reason`, final round directory.
6. Key statistics: total files generated, self-test results (or "N/A — testing skipped" if `SKIP_TEST == true`)
7. Defect summary: total defects found (code review + testing), total fixed, total remaining unfixed
8. Recommended next steps (if testing was skipped, recommend running on-device tests when a real device becomes available)
