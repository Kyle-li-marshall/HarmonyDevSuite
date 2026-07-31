---
name: hmos-cj-ui-capture-targeted
description: "Atomic capability — targeted dual-device UI capture. Given a STRUCTURED list of base pages (each with a navigation prompt for the source device and HarmonyOS), it navigates to each named page on both a source device (Android via ADB, or iOS via WDA) and a HarmonyOS (HDC) device, captures the view tree + screenshot (with auto-scroll for long pages), and then discovers and captures the page's interactive sub-states (tabs, popups, dropdowns, expand/collapse). Navigation is model-driven via the GLM phone-agent on all three platforms (needs GLM_API_KEY; iOS uses phone_agent's IOSPhoneAgent over WDA); capture is deterministic on all platforms (page_capture.py --device adb|hdc|wda). This is a building block invoked by hmos-incremental-ui-align during its capture phase. It does NOT parse free-form user requests — the caller must supply the structured page list (the host owns request parsing). For full-app source-only BFS enumeration use hmos-ui-capture-crawl instead."
---

# hmos-ui-capture-targeted — Targeted Dual-Device Page Capture

Capture a **caller-specified set of pages** on both the source device (**Android or iOS**) and HarmonyOS, plus their interactive sub-states. Covers Step 1.2 (navigate + capture) and Step 1.3 (interactive-state discovery) of the alignment pipeline. **Step 1.1 (free-form request → page list) is NOT part of this skill** — the caller supplies the structured page list, including which **source platform** (`{source}` = `android` or `ios`) applies.

Read `scripts/navigation-capure.md` first to learn the usage of `scripts/app_feature_verify.py` (navigation — `--device adb|hdc|ios`) and `scripts/page_capture.py` (capture — `--device adb|hdc|wda`), including the directory conventions. **When the source platform is iOS**, additionally read `scripts/ios-navigation-capture.md` for the iOS-specific prerequisites (WDA readiness), command variants (`--package` carries the bundleId, `--ios-scale` for 2x devices), and the documented fallback (main agent driving WDA directly) when phone-agent navigation fails; the HarmonyOS side is unchanged.

## Inputs (caller-supplied)

| Input | Required | Meaning |
|---|---|---|
| `source_platform` | yes | `android` or `ios`. Determines the source-side navigation/capture path and the `{source}_page_*` directory prefix. |
| `pages` | yes | Structured base-page list. Each item: `page_name` (short id, e.g. `enterprise_detail`), `{source}_nav_path` (navigation prompt for the source device), `hmos_nav_path` (navigation prompt for HarmonyOS). |
| `android.app_name` / `android.package` | Android source | Passed to `app_feature_verify.py` as `--app` / `--package` for the Android device. |
| `ios.bundle_id` | iOS source | Bundle id of the app as installed on the iOS device/simulator (WDA launches by bundleId; no launcher-label tapping). Optional: `ios.udid` for real devices, `WDA_URL` if not `http://127.0.0.1:8100`. |
| `harmony.app_name` / `harmony.package` | yes | Same as Android, for the HarmonyOS device. |
| devices | yes | The source device (Android via ADB, or iOS simulator/device with WDA ready — `GET $WDA_URL/status` returns `"ready": true`) and a HarmonyOS device (HDC) online. |
| `GLM_API_KEY` | yes | Required by the GLM phone-agent that drives navigation on all three platforms (Android/HarmonyOS via `PhoneAgent` + ADB/HDC; iOS via `IOSPhoneAgent` + WDA). |
| `GLM_BASE_URL` / `GLM_MODEL_NAME` | optional | Model endpoint & model id for navigation. Defaults: Zhipu official (`https://open.bigmodel.cn/api/paas/v4`) + `autoglm-phone`. Set for self-hosted/proxied endpoints (OpenAI-compatible, e.g. `http://host:8080/v1`); also available as `--base-url` / `--model` on `app_feature_verify.py`. |
| `task_dir` | yes | Output root (timestamped, created by the caller or here per `navigation-capure.md` conventions). |
| `skip_interactive_states` | optional | If the caller says to ignore interactive states for a page, skip Step 1.3 for it. |

## Procedure

### Step A — Capture Base Pages (was Step 1.2)
For each base page in `pages`, on **both** the source device and the HarmonyOS device:
1. Navigate with `scripts/app_feature_verify.py` on all platforms (GLM phone-agent; pass the device's `--app`/`--package`, the page's nav path as `--prompt`, and `--api-key`):
   - **Android / HarmonyOS**: `--device adb` / `--device hdc`, per `scripts/navigation-capure.md`.
   - **iOS**: `--device ios` with `--package` = `ios.bundle_id`, per `scripts/ios-navigation-capture.md` (WDA must be ready; `--ios-scale 2` on 2x devices). If it fails repeatedly for a page, use that doc's fallback (main agent drives WDA directly).
2. On navigation success, capture the view tree + screenshot with `scripts/page_capture.py` — the same script for all platforms (`--device adb` / `--device hdc` / `--device wda` for iOS), deterministic: dump view.xml → screenshot → auto-scroll multi-screen → restore.
3. For HarmonyOS pages that don't exist yet, navigation will fail — leave the directory empty (this is expected and handed downstream to the diff step).

### Step B — Discover & Capture Interactive States (was Step 1.3)
After capturing each base page, scan its view tree for **interactive elements that change the visible UI**:
- Tabs / segmented controls (each tab shows different content)
- Filter / sort / dropdown trigger buttons (opens popup, bottom sheet, or dropdown)
- Expandable / collapsible sections ("展开"/"收起", accordion)
- Any other clickable element that reveals content not visible in the current capture (toggle, switch-mode, etc.)

For each interactive element found:
1. Create a separate capture directory: `{platform}_page_{i}_{base_name}_{state_type}_{state_name}` (e.g. `android_page_1_detail_tab_city`, `ios_page_1_detail_popup_filter_identity`).
2. Navigate to the base page (reuse the same nav path), then append the click action to trigger the state change. Capture with `scripts/page_capture.py` (matching `--device`; on iOS the trigger click is a WDA tap on the element's point-coordinates center from `view.xml`/`meta.json`).
3. Repeat for **both** the source device and the HarmonyOS device.
4. Each captured state is treated as a separate page pair downstream.

**Skip condition**: Only skip Step B for a page if the caller passed `skip_interactive_states` for it (e.g. user said "只对齐主页面，不管弹窗和tab").

### Navigation Rules (apply to all capture operations)
- **Click path extraction**: do not replace or translate key hdc/adb/WDA operations (drag, swipe).
- **When navigation fails**, first confirm whether the page exists, then:
  1. Page does not exist → record the result and skip the capture.
  2. Page exists but click path is wrong → force-stop and restart the app, retry with the corrected path.
  3. Page exists, path correct, but the tool reports failure → review the screenshot yourself and decide whether the target was actually reached.
- **iOS specifics**: restart-to-root is unreliable for apps that restore their last screen — after a restart, verify which page you are actually on from `/source` before continuing; when restart does not land on the root, navigate back manually (nav-bar back button, else left-edge swipe). See the "Known limitation" note in `scripts/ios-navigation-capture.md`.
- **Must remember**: do not skip any page on the source/HarmonyOS device unless navigation fails more than twice.

## Outputs

```
task_dir/
├── {source}_page_{i}_{name}/     view.xml, screenshot.png, meta.json, screenshot_scroll_n.png (optional)
│                                 ({source} = android or ios; iOS view.xml is XCUI schema, coords in points,
│                                  scale recorded in meta.json)
├── hmos_page_{i}_{name}/         view.xml, screenshot.png, meta.json, ...  (empty if HarmonyOS page missing)
└── ..._{state_type}_{state_name}/   one dir per interactive state, both platforms
```

## Notes / Boundaries

- **Dual-side**: captures the source platform (Android **or** iOS) **and** HarmonyOS. Empty HarmonyOS dirs are intentional (missing pages handled by the diff/fix steps).
- On all three platforms the only model call is navigation (GLM `autoglm-phone` via `app_feature_verify.py`; iOS uses the phone_agent library's parallel `IOSPhoneAgent` class — background and the iOS-branch adaptations are recorded in `scripts/ios-navigation-capture.md` "Background"); everything else is deterministic. iOS navigation quality is not yet field-calibrated — a documented fallback (main agent driving WDA directly) exists in the same doc.
- The `--device wda` mode of `page_capture.py` reuses the WDA client from `../hmos-ui-capture-crawl/scripts/ios_parse_fast.py` (single source of truth for WDA endpoint handling; imported only inside the wda branch, so adb/hdc runs are unaffected) — the crawl skill must be present alongside this one.
- Interactive-state discovery sees only rendered + clickable elements in the static view tree; gesture-gated or data-conditional states may be missed.
