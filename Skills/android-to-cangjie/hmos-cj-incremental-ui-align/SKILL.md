---
name: hmos-cj-incremental-ui-align
description: "Automated HarmonyOS UI alignment pipeline against an Android or iOS source app (Cangjie). Takes a natural language task description, automatically navigates to the target pages on both the source device (Android via ADB, or iOS via WDA) and the HarmonyOS device, captures view trees and screenshots, then aligns HarmonyOS Cangjie code to match the source. Use this skill whenever the user wants to align a HarmonyOS page with its Android/iOS counterpart, fix visual differences between Android/iOS and HarmonyOS, add missing HarmonyOS pages based on the source app, or describes a page path like '首页-设置-关于' that needs UI alignment. Also trigger on phrases like 'UI对齐', '页面对齐', '和安卓对齐', '和iOS对齐', '鸿蒙页面修复','UI增量开发'，'align HarmonyOS with Android/iOS', or any request involving comparing and fixing HarmonyOS UI to match the Android/iOS source."
---

# HarmonyOS UI Alignment against Android / iOS (Cangjie)
You are a senior engineer proficient in Android, iOS (UIKit/Swift) and HarmonyOS app development, with expertise in HarmonyOS technologies such as Cangjie and CangJieUI.
You must follow the pipeline in this document, executing the steps one by one.
You are writing Cangjie codes.

# Rules
- Use Mock Data unless the user tell you to implement/align the feature together**
- you can not start Step 2 until Step 1 is completely finished
- Do not proceed to Step 3 until every page pair has its `UI_comparison.md` written in Step 2
- Step 2 MUST be executed by the main agent sequentially (not delegated to background agents). Each sub-step (2.1 → 2.2 → 2.3) must complete and be verified before the next begins.
- If mock data is required, write them in `{harmony_project_dir}/entry/src/main/cangjie/model/` according to the Cangjie MVVM mode (see `references/cangjie/mvvm/cj-mvvm.md`).
- Do not make any other changes unrelated to the user's requirements.

## Step 0: Resolve Inputs

This skill takes three path inputs from the invocation and reads its other settings **directly from the OS environment variables**.

### Skill input arguments (provided by the user when invoking the skill)

| Argument | Required | Description |
|---|---|---|
| `android_project_dir` | one of the two | Android source code root path (source platform = **Android**) |
| `ios_project_dir` | one of the two | iOS (Swift/UIKit) source code root path (source platform = **iOS**) |
| `harmony_project_dir` | yes | HarmonyOS project root path (will be modified) |
| `capture_output_dir` | no | Base dir for captured page data (screenshots / view trees / analysis). Default: `<harmony_project_dir>/.hometrans/capture_output` under the current working directory |

**Source platform is one of the two**: exactly one of `android_project_dir` / `ios_project_dir`. Auto-detect when the user just gives "source project path": a root containing `AndroidManifest.xml` / `build.gradle` ⇒ Android; containing `.xcodeproj` / `.xcworkspace` / `Info.plist` / `*.podspec` ⇒ iOS. Everywhere below, **`{source}`** denotes the detected platform (`android` or `ios`) — e.g. capture dirs are named `{source}_page_{i}_{name}`.

The user may pass them as named args (e.g. `android_project_dir: D:\path\to\android`) or describe them in the request. If the source project dir or `harmony_project_dir` cannot be determined from the invocation, **ask the user** before proceeding.

### Step 0.0: Environment Variables Check (run first)

Read each variable below **directly from the OS environment** (`echo "$VAR"` on macOS/Linux; `$env:VAR` in PowerShell / `echo %VAR%` in cmd on Windows).

| Variable | Purpose | Valid when |
|---|---|---|
| `GLM_API_KEY` | Zhipu GLM key for the phone-agent (Step 1 navigation on all platforms: Android/HarmonyOS via ADB/HDC, iOS via WDA) | non-empty |
| `GLM_BASE_URL` *(optional)* | Model endpoint for navigation (OpenAI-compatible). Default: Zhipu official `https://open.bigmodel.cn/api/paas/v4`. Set for self-hosted/proxied endpoints (e.g. `http://host:8080/v1`); pair with `GLM_MODEL_NAME` if the endpoint serves a different model id (default `autoglm-phone`). Verify reachability upfront: `curl -m 8 $GLM_BASE_URL/models` | reachable if set |
| `DEVECO_CANGJIE_HOME` | Cangjie SDK home (Step 3 code reference + Step 4 build) | path exists on disk |

**iOS source only — WDA reachability check (in addition to the table above):** the iOS device is driven through WebDriverAgent (both by the phone-agent navigation and by the capture script). Let `WDA_URL` = the env var `WDA_URL` if set, else `http://127.0.0.1:8100`. Verify `curl -s $WDA_URL/status` returns `"ready": true`. If WDA is not up, follow the "Prerequisites" section of `{skill_dir}/../hmos-ui-capture-targeted/scripts/ios-navigation-capture.md` to start it (booted simulator, or real device with `--udid` + port-forward), then re-check. Do not proceed to Step 1 until WDA is ready.

For `DEVECO_CANGJIE_HOME`, if unset, auto-detect the newest installed SDK under `$HOME/.cangjie-sdk/` (e.g. `$HOME/.cangjie-sdk/6.1/cangjie`). If it still cannot be located, stop and ask the user.

For each variable that is still missing/empty (or a path that does not exist), **stop and ask the user to provide a value**, then use what they give for this run. Suggest running `ht init` to persist them as machine environment variables for next time.

### Step 0.1: Auto-derive App Names & Package/Bundle Identifiers

Source-side and HarmonyOS-side app identifiers are required for navigation (they are the caller-supplied inputs of `hmos-ui-capture-targeted`). They are not provided as skill inputs — resolve them from the project dirs as follows: the **source side** per platform (Android **or** iOS) plus the HarmonyOS side.

- Android/HarmonyOS: `app_name` + `package` are passed to `hmos-ui-capture-targeted/scripts/app_feature_verify.py` as `--app` / `--package`. **`app_name` matters because it is the launcher label phone-agent taps to open the app** — when the resolved label is a localized resource and a Chinese (`zh`) variant exists, prefer the Chinese value (devices are typically zh-CN).
- iOS: only **`ios.bundle_id`** is strictly required (WDA launches the app directly by bundleId; no launcher-label tapping). Resolve `ios.app_name` too for reporting when easily available.

#### Android (from `android_project_dir`, when source platform is Android)
1. **`android.package`** — locate the application module (the module whose Gradle file applies `com.android.application`, usually `app/`):
   - Read `applicationId` from `{module}/build.gradle` (Groovy: `applicationId "com.x"`) or `build.gradle.kts` (Kotlin DSL: `applicationId = "com.x"`). Use the default/base `applicationId`; ignore flavor-specific `applicationIdSuffix`.
   - Fallback: the `package="..."` attribute in `{module}/src/main/AndroidManifest.xml`.
2. **`android.app_name`** — in `{module}/src/main/AndroidManifest.xml`, read `android:label`. Prefer the launcher `<activity>` label (the activity whose `<intent-filter>` has `android.intent.action.MAIN` + `android.intent.category.LAUNCHER`); if it has none, use the `<application>` label.
   - If the label is a literal string, use it directly.
   - If it is `@string/<name>`, resolve `<name>` in the string resources: prefer a Chinese variant (`{module}/src/main/res/values-zh-rCN/strings.xml`, else `values-zh/strings.xml`), falling back to the default `values/strings.xml`. Use the matching `<string name="<name>">…</string>` value.

#### iOS (from `ios_project_dir`, when source platform is iOS)
1. **`ios.bundle_id`** — the bundleId of the app **as installed on the device/simulator**:
   - Read `CFBundleIdentifier` from the app target's `Info.plist` under `ios_project_dir`. If the value is a build-setting placeholder (`$(PRODUCT_BUNDLE_IDENTIFIER)`), grep `PRODUCT_BUNDLE_IDENTIFIER = ` in `*.xcodeproj/project.pbxproj` and use the app target's value.
   - If the source is a **library/Pod** (only a `*.podspec`, no app target — common for component repos), the runnable app is a separate host/demo app: **ask the user** for the installed app's bundleId.
   - Cross-check against the device when possible: `xcrun simctl listapps booted | grep -i <keyword>`.
2. **`ios.app_name`** — `CFBundleDisplayName` (else `CFBundleName`) from the same `Info.plist`; prefer a Chinese variant in `zh-Hans.lproj/InfoPlist.strings` if present. Optional (reporting only).

#### HarmonyOS (from `harmony_project_dir`)
1. **`harmony.package`** — read `app.bundleName` from `{harmony_project_dir}/AppScope/app.json5`.
2. **`harmony.app_name`** — read `app.label` from `{harmony_project_dir}/AppScope/app.json5`.
   - If it is a literal string, use it directly.
   - If it is `$string:<name>`, resolve `<name>`: prefer a Chinese element dir (`{harmony_project_dir}/AppScope/resources/zh_CN/element/string.json`, else `zh/element/string.json`), falling back to `base/element/string.json`. Find the entry in `string[]` whose `name` equals `<name>` and use its `value`.

After resolving the source-side and HarmonyOS-side identifiers, briefly echo them to the user (e.g. `android.app_name="…", android.package="…", harmony.app_name="…", harmony.package="…"`, or `ios.bundle_id="…"` for iOS) before starting Step 1. If any value cannot be resolved from the project dir, ask the user to supply it.

## Step 1: Capture All Related Pages on Source (Android/iOS) & HarmonyOS Devices

**Capture is delegated to the `hmos-ui-capture-targeted` skill** (its scripts are the single source of truth; it supports Android and iOS as the source platform). The deterministic navigation + capture are HARD-triggered as mandatory Bash steps; only interactive-state discovery (Step 1.3) is a main-Agent step. Let **`{capture_skill}` = `{skill_dir}/../hmos-ui-capture-targeted`**. Pass it the `source_platform` (`{source}`) resolved in Step 0 along with the identifiers from Step 0.1.

Read `{capture_skill}/scripts/navigation-capure.md` to learn the exact usage of `{capture_skill}/scripts/app_feature_verify.py` (navigation — `--device adb|hdc|ios`, same GLM phone-agent entry on all platforms) and `{capture_skill}/scripts/page_capture.py` (capture — `--device adb|hdc|wda`). **iOS source**: additionally read `{capture_skill}/scripts/ios-navigation-capture.md` for the iOS command variants (`--package` = bundleId, `--ios-scale` on 2x devices), WDA prerequisites, and the fallback procedure when phone-agent navigation fails; the HarmonyOS side is unchanged.

### Step 1.1: Parse User Request and Build Capture Plan
**This step stays in the host** (it owns the user dialogue; `hmos-ui-capture-targeted` only consumes the structured page list produced here).
**Input guard**: if the user's request contains no page / navigation description (no page path and no page scope to capture), **stop and ask the user which page(s) to align before proceeding** — do not guess.
Analyze the user's description and build a list of **base pages** to capture.
- **Specific path** (e.g., "首页 → 设置 → 关于"): add it directly as a base page with the given click path.
- **Ambiguous scope** (e.g., "播放列表歌曲页的所有二级弹窗"): identify one determinable base page first — interactive sub-states (tabs, popups, etc.) will be discovered automatically in Step 1.3.

For each base page, define:
- `page_name`: short identifier (e.g., `enterprise_detail`)
- `{source}_nav_path` / `hmos_nav_path`: the navigation prompt/steps for each device (`android_nav_path` or `ios_nav_path` per the source platform)

Create the timestamped output directory and per-page sub-directories following the pattern in `{capture_skill}/scripts/navigation-capure.md` (iOS source dirs are `ios_page_{i}_{name}`, see `{capture_skill}/scripts/ios-navigation-capture.md`).

### Step 1.2: Capture Base Pages  (delegated → hard Bash trigger)
For each base page in the plan, on **both** the source device and the HarmonyOS device, run these as **mandatory Bash commands** (this is the hard trigger — do not skip):
1. Navigate: run `{capture_skill}/scripts/app_feature_verify.py` on all platforms — `--device adb`/`--device hdc` exactly as documented in `{capture_skill}/scripts/navigation-capure.md`; `--device ios` (with `--package` = `ios.bundle_id`) exactly as documented in `{capture_skill}/scripts/ios-navigation-capture.md`.
2. On navigation success, capture the view tree and screenshot: run `{capture_skill}/scripts/page_capture.py` with the matching `--device` (`adb` / `hdc` / `wda` for iOS).
3. For HarmonyOS pages that don't exist yet, navigation will fail — leave the directory empty (expected).

### Step 1.3: Discover and Capture Interactive States
After capturing each base page, scan its view tree for **interactive elements that change the visible UI**, including but not limited to:
- Tabs / Segmented controls (each tab shows different content)
- Filter / Sort / Dropdown trigger buttons (clicking opens a popup, bottom sheet, or dropdown)
- Expandable / Collapsible sections ("展开"/"收起", accordion)
- Any other clickable element that reveals content not visible in the current capture (toggle, switch-mode button, etc.)

**For each interactive element found:**
1. Create a separate capture directory: `{platform}_page_{i}_{base_name}_{state_type}_{state_name}` (e.g., `android_page_1_detail_tab_city`, `ios_page_1_detail_popup_filter_identity`).
2. Navigate to the base page (reuse the same nav path), then append the click action to trigger the state change. Capture with `{capture_skill}/scripts/page_capture.py` (matching `--device`; on iOS the trigger click is a WDA tap on the element's point-coordinates center from `view.xml`/`meta.json`).
3. Repeat for **both** the source device and the HarmonyOS device.
4. Each captured state is treated as a separate page pair in Step 2 and Step 3.

**Skip condition**: Only skip this step for a specific page if the user explicitly says to ignore interactive states (e.g., "只对齐主页面，不管弹窗和tab").

### Navigation Rules (apply to all capture operations in Step 1)

**Click path extraction**: do not replace or translate key operations of hdc/adb/WDA (such as drag, swipe).
**When navigation fails**:
Firstly, make sure whether the page exists, then:
1. Page does not exist → record the result and skip the capture.
2. Page exists but click path is wrong → force-stop and restart the app, retry with the corrected path.
3. Page exists, path is correct, but the tool reports failure → review the screenshot yourself and decide whether the target was actually reached.
**iOS specifics**: restart-to-root is unreliable for apps that restore their last screen — verify the actual page from `/source` after a restart; see the Navigation Rules in `{capture_skill}/SKILL.md` and `{capture_skill}/scripts/ios-navigation-capture.md`.
**Must Remember**: Do not skip any page on the source/HarmonyOS device unless navigation fails more than twice.

## Step 2: UI Diff Analysis  (delegated → mandatory, non-skippable main-Agent step)

**Step 2 is delegated to the `hmos-ui-diff` skill.** It has no script (pure main-Agent multimodal reasoning), so it is wired as a **mandatory, non-skippable step**, executed by the main agent sequentially (never delegated to a background agent). Let **`{diff_skill}` = `{skill_dir}/../hmos-ui-diff`**.

**Read `{diff_skill}/SKILL.md` and follow it end to end**, using its templates `{diff_skill}/references/UI_Analysis_Template.md` and `{diff_skill}/references/Comparison_Template.md`.

**Inputs to pass:**
- `task_dir` = the capture output dir from Step 1 (containing the `{source}_page_{i}_{name}/` and `hmos_page_{i}_{name}/` pairs; `hmos-ui-diff` detects the source platform from the `android_page_*` / `ios_page_*` prefix and uses it as ground truth).
- `harmony_project_dir` = for the Cangjie `.cj` source fallback when a HarmonyOS page was not captured.

**It produces, for every page pair `<{source}_page_{i}_{name}, hmos_page_{i}_{name}>`:**
- `{source}_page_{i}_{name}/UI_Analysis.md` (always — never skippable, even if the HarmonyOS side is empty)
- `hmos_page_{i}_{name}/UI_Analysis.md` (captured) or `UI_Analysis_from_code.md` (reasoned from `.cj` source)
- `hmos_page_{i}_{name}/UI_comparison.md` (the component-level diff table that drives Step 3)

**Do not proceed to Step 3** until `hmos-ui-diff`'s own output-verification (its Step 2.4) passes: every page has its Analysis, every HarmonyOS page has a `UI_comparison.md`, and each comparison contains a real Markdown table.

## Step 3: Fix UI Diffs or Implement Missed Pages (MainAgent)

**CHECKPOINT — before proceeding, you MUST**:
1. For every page pair, use the Read tool to open `hmos_page_{i}_{name}/UI_comparison.md` and confirm it exists and contains a markdown diff table (has `|` delimiters with component rows).
2. If any `UI_comparison.md` is missing or contains only a status note without a component table, go back to Step 2 and complete it. For pages where HarmonyOS was not captured, read the source code to generate `UI_Analysis_from_code.md` first, then regenerate the comparison with a proper component-level diff table.
3. Extract EVERY diff items from ALL comparison tables and write them into `{task_dir}/fix_checklist.md` in this format:
```
# Fix Checklist
## Page 1: {name}
- [ ] {diff description 1}
- [ ] {diff description 2}
- [ ] {diff description 3}
## Page 2: {name}
- [ ] {diff description 1}
...
```
This checklist is your single source of truth for what needs to be fixed.

### Step 3.1: Analyze Project Architecture and load knowledge (Main Agent)
    1. understand the existing HarmonyOS project's architecture, analyze existing patterns and identify {reusable components}.
    2. read `./references/cangjie/dev_pattern.md` to understand the Cangjie routing/architecture patterns (D-001~D-012)
    3. read `./references/cangjie/syntax_error.md` to learn known Cangjie compilation pitfalls (S-001~S-017)
    4. for any state-management / MVVM work (state variables, data binding, app-level storage), consult `./references/cangjie/mvvm/` — start from `cj-state-management-overview.md` and `cj-mvvm.md`, then the per-decorator docs (`cj-macro-state.md` `@State`, `cj-macro-prop.md` `@Prop`, `cj-macro-link.md` `@Link`, `cj-macro-provide-and-consume.md` `@Provide/@Consume`, `cj-macro-watch.md` `@Watch`, `cj-macro-observed-and-publish.md` `@Observed/@Publish`) and app-level storage (`cj-appstorage.md`, `cj-localstorage.md`, `cj-persiststorage.md`, `cj-environment.md`). Cangjie supports state management V1 only (V2 is not supported).
**Note**: If mock data is required, add them in **Model Layer** according to the MVVM mode (see `references/cangjie/mvvm/cj-mvvm.md`).

### Step 3.2: Learn typical transformation rules
    read `page_align_cj.md` to learn typical transformation rules for Cangjie
    **iOS source note**: there is no iOS→Cangjie mapping table yet — rely on built-in UIKit/SwiftUI→ArkUI knowledge for component correspondence (`UITableView`/`UICollectionView` → `List`/`Grid`, `UIStackView` → `Column`/`Row`, `UIScrollView` → `Scroll`, `UILabel` → `Text`, `UIButton` → `Button`, `UIImageView` → `Image`, `UINavigationBar` → custom title bar / `Navigation`, `UITabBar` → `Tabs`, `UIPageViewController`/横滑分页 → `Swiper`, Core Graphics 自绘 → `Canvas`/`Shape`). The Android→Cangjie mapping references under `./references/cangjie/` do NOT apply to iOS sources; the target-side references (dev_pattern / syntax_error / mvvm) apply regardless of source platform. <!-- TODO(ios-followup): 补 iOS→仓颉映射表 -->


### Step 3.3 Fix all Diffs
    Read `{task_dir}/fix_checklist.md` and **Fix Every Diffs (No Matter significant or minor)**，
    Use {reusable components} if it is available and has been aligned with the source UI
    Following the MVVM mode

**Value tracing rule**: Before fixing any dimension/size/icon-size/alignment diff, you MUST trace the target value back to the source code. Write the source reference (file:line or resource name) next to the checklist item. Estimating from screenshots or "looks about right" is NOT acceptable — if the source cannot be located, flag the item and ask the user.
- **Android source**: layout XML `layout_width`/`layout_height`/`padding`/`src`, drawable intrinsic size, or style definition.
- **iOS source (Swift/UIKit)**: Masonry/SnapKit constraints (`mas_makeConstraints` / `snp.makeConstraints` — offsets, insets, sizes), `NSLayoutConstraint`/anchor APIs, `frame`/`CGRect` math, `UIFont` sizes, `UIColor`/hex constants, `UIEdgeInsets`, storyboard/xib attributes, and `Assets.xcassets` imageset intrinsic sizes. Note iOS values are in **points**, which map 1:1 to HarmonyOS `vp`.
**Alignment rule**: When implementing a new component or fixing an existing one, explicitly set alignment/justification for EVERY text and container element. Copy the alignment value directly from the source-side UI_Analysis.md (e.g., "左对齐" → `.textAlign(TextAlign.Start)` + `.width('100%')`). Never rely on default alignment — always set it explicitly.
**After fixing each diff, update `fix_checklist.md`**: change `- [ ]` to `- [x]` for the completed item.
**CRITICAL RULE**: 
- Do not skip any diff item in `fix_checklist.md`, regardless of the priority.
- Fixing compile errors does NOT count as fixing UI diffs. After the build passes, you MUST return to `fix_checklist.md` and continue fixing any remaining unchecked items. The task is not complete until every item in the checklist is marked `[x]`.

### Step 3.4 Final Checklist Review
Read `fix_checklist.md` and verify every item is marked `[x]`. If any items remain unchecked:
1. List the unchecked items
2. For each, explain why it was not fixed (blocked by missing API, requires backend, etc.) or fix it now
3. Items that genuinely cannot be fixed should be marked with `- [~]` and a reason

## Step 4 validate and build (Main Agent)
Run Cangjie compilation to verify the project is compilable (do not deploy):

1. Build (Cangjie-only, faster feedback):
   ```bash
   bash {skill_dir}/scripts/build_wrapper.sh {harmony_project_dir} cangjie
   ```
2. If the build fails, parse errors into structured form (the env var is required — `parse_build_log.py` imports the path adapter at load time):
   ```bash
   HOMETRANS_HARMONY_PROJECT_DIR={harmony_project_dir} \
     python3 {skill_dir}/scripts/parse_build_log.py --summary {skill_dir}/scripts/build_output.log
   ```
3. Fix errors referencing `references/cangjie/syntax_error.md` and `references/cangjie/dev_pattern.md`:
   - Macro expansion / `CustomView` / `ObservedProperty` errors → check D-001 (`pageMap` must be top-level `@Builder`)
   - `pageMap` signature mismatch → check D-003
   - `this` not in scope → check D-004 (`bind(pageMap, this)`)
   - `let` inside `build()` → check S-005
   - Int literal to `?Length` → check S-006 (use `Length.vp(n)`)
   - `@Builder private func` → check S-013
4. After adding/moving/deleting `.cj` files, clean stale build cache before recompiling (S-004):
   ```bash
   rm -rf {harmony_project_dir}/entry/build/default/intermediates/cj/build/default
   ```
5. Maximum 10 fix attempts per session. Do not deploy.

## Guidelines
- **Preserve existing code**: When editing existing files, make targeted edits — never rewrite an entire file from scratch. Respect the existing code structure, variable names, and patterns.
- **Follow existing conventions**: All new code must match the HarmonyOS project's established naming conventions, import patterns, state management approach, and component composition style.
- **Reuse rather than creating**: Always check for existing shared components, viewmodels, and models before creating new ones.
- **Resource references must match exactly**: every color, string, dimension, image, and other resource used in the source project (Android res / iOS `Assets.xcassets` + `Localizable.strings` + color constants) must have a corresponding HarmonyOS resource. Do not hardcode values.
- Use `@r(app.type.name)` for all resource references available in the resource list.
- Handle responsive layouts: prefer percentage widths (`n.percent`) and `Flex` over fixed dimensions where appropriate. Wrap fixed `?Length` values with `Length.vp(n)` (S-006).
- Maintain accessibility: convert Android `content-desc` / iOS accessibility `label` to `.accessibilityText()`, convert meaningful text to proper labels.
- Group related UI into `@Component` sub-components when the hierarchy is deep (> 5 nesting levels). Cangjie uses `@Component class` with `func build()`.
- **鸿蒙仓颉 API 查询**：写代码前若不确定某个组件/类型/方法的签名，**grep Cangjie SDK API 声明**：`$DEVECO_CANGJIE_HOME/api/modules/*/ohos/*.cj.d`（按类型/组件名搜，如 `grep -rn "func navDestination" $DEVECO_CANGJIE_HOME/api/modules/*/ohos/`）。仓颉路由/架构范式参考 `./references/cangjie/dev_pattern.md`，状态管理/MVVM 参考 `./references/cangjie/mvvm/`（`cj-mvvm.md`、`cj-state-management-overview.md` 及各装饰器文档），语法陷阱参考 `./references/cangjie/syntax_error.md`，Android→仓颉映射参考 `./references/cangjie/android-to-cangjie-ui-*-mapping-reference.md`（**仅 Android 源适用**；iOS 源暂无映射表，依赖内置 UIKit/SwiftUI→ArkUI 知识，见 Step 3.2 的 iOS source note）