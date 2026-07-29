# iOS Navigation & Capture (WDA-driven)

iOS counterpart of `navigation-capure.md`, used when the **source platform is iOS**. Both
navigation and capture use the **same entry scripts as Android/HarmonyOS**, with an
iOS-specific `--device` value:

- Navigation: `app_feature_verify.py --device ios` (phone_agent's `IOSPhoneAgent`, GLM-driven)
- Capture: `page_capture.py --device wda`

The HarmonyOS side is unchanged (`--device hdc` for both scripts, per `navigation-capure.md`).

Directory pattern (same `task_dir`; paired pages share the same `i`):

```
task_dir = capture_output_dir / "task_{timestamp}"
ios_capture_dir  = task_dir / "ios_page_{i}_{name}"
hmos_capture_dir = task_dir / "hmos_page_{i}_{name}"
```

## Prerequisites

1. A booted iOS simulator (or a real device — pass `--udid`, real devices also need
   iproxy/usbmux port-forward to 8100).
2. WDA running and ready: `curl -s $WDA/status` returns `"ready": true`.
   If not running, start it (full Xcode required, CommandLineTools alone is not enough):
   ```bash
   xcodebuild -project ~/.appium/node_modules/appium-xcuitest-driver/node_modules/appium-webdriveragent/WebDriverAgent.xcodeproj \
     -scheme WebDriverAgentRunner -destination "platform=iOS Simulator,id=<sim-udid>" \
     CODE_SIGNING_ALLOWED=NO test
   ```
3. The target app installed on the device/simulator (caller supplies `ios.bundle_id`).
4. `GLM_API_KEY` set (same requirement as Android/HarmonyOS navigation).

Set `WDA=http://127.0.0.1:8100` (or the caller-provided `WDA_URL`) where referenced below.

## Navigate to iOS page (primary path — hard Bash trigger)

Same command shape as Android/HarmonyOS in `navigation-capure.md`; `--package` carries the
**bundleId** (the script injects `{app_name: bundle_id}` into phone_agent's iOS app table at
runtime, so any app works, not just the built-in list):

```bash
PYTHONIOENCODING=utf-8 python3 ./app_feature_verify.py \
  --device ios \
  --app "{ios.app_name}" \
  --package "{ios.bundle_id}" \
  --prompt "{pages[i].ios_nav_path}" \
  --api-key "{glm_api_key}" \
  --max-steps 15 \
  [--wda-url $WDA] [--udid <udid>] [--ios-scale 2] \
  [--base-url $GLM_BASE_URL] [--model <model_id>]   # self-hosted/proxied GLM endpoints
```

- `--prompt` rules are identical to Android (auto-prepends "打开{app_name}，" — do not include it).
- `--ios-scale`: phone_agent's iOS device layer hardcodes a 3x pixel→points factor; on a **2x
  device/simulator taps land off-target** — pass `--ios-scale 2` to correct (the capture side
  auto-detects scale and records it in `meta.json`; if a capture ran first, read it from there).
- **Navigation quality is not yet field-calibrated** (phone_agent's iOS support is new). If a
  navigation fails more than twice with the path confirmed correct, fall back to the manual
  WDA procedure below for that page and note it in the run log.

## Capture iOS page (after navigation succeeds — hard Bash trigger)

Same unified script as Android/HarmonyOS, third `--device` value:

```bash
PYTHONIOENCODING=utf-8 python3 ./page_capture.py --device wda \
  -o "{ios_capture_dir}" \
  [--serial <udid>] [--wda-url $WDA] [--bundle-id <bundle_id>]
```

(`--serial` carries the udid, matching the adb usage; omit on a single booted simulator.)

Produces the same artifact contract as the `adb`/`hdc` modes:
`view.xml` (raw XCUI source, points) + `screenshot.png` (+ `screenshot_scroll_N.png` for long
pages, auto-restored to top afterwards) + `meta.json` (`scale`, `activity_info`,
`clickable_elements` with pixel bounds `[x1,y1][x2,y2]`).

## Background: how the iOS path differs inside `app_feature_verify.py` (recorded 2026-07-07)

The `phone_agent` pip package (Zhipu's open-source **Open-AutoGLM**, v0.1.1) ships all three
platforms in one package, but asymmetrically: Android and HarmonyOS share the `PhoneAgent`
class and switch devices via `DeviceFactory(ADB/HDC)`, while iOS is a **parallel class chain**
(`IOSPhoneAgent` → `IOSActionHandler` → `xctest/`, WDA HTTP). `DeviceFactory` itself has no
iOS implementation — an earlier version of this doc concluded "the library has no iOS backend"
from that; the correct picture is that the iOS entry lives outside the factory.

Consequences, all contained in the `--device ios` branch of `app_feature_verify.py` (the
adb/hdc code path is untouched — the iOS branch imports modules that path never loads):

- App launch is the `Launch` action looking up `config/apps_ios.APP_PACKAGES_IOS` by app name;
  the script injects `--app/--package` into that table at runtime (mirrors `register_app` for
  adb/hdc).
- WDA readiness is checked upfront (`GET /status`), with a clear error if WDA is down.
- `xctest/device.py` hardcodes `SCALE_FACTOR = 3`; `--ios-scale` overrides it at runtime.
- `phone_agent/__init__` imports `agent_ios` at package load, which binds `parse_action` by
  name before our runtime patches run — the script rebinds `agent_ios.parse_action` after
  patching (iOS-only; the analogous stale binding in `phone_agent.agent` is deliberately left
  as-is to avoid changing adb/hdc behavior).

## Fallback: main-agent direct WDA driving

Use only when the phone-agent navigation fails repeatedly for a page (or no GLM key is
available). The main agent drives WDA endpoint by endpoint — functional but the mechanics live
in the model loop, so prefer the primary path.

**Every WDA response is a JSON envelope `{"value": ...}` — always unwrap `value`.**
**Coordinates in `/wda/*` requests and in the XCUI source are POINTS, not pixels**
(screenshot pixels = points × scale; scale is recorded in the capture's `meta.json`).

| Action | Request |
|---|---|
| Readiness + session id | `curl -s $WDA/status` → `value.ready`, top-level/`value.sessionId` |
| New session (if none) | `curl -s -X POST $WDA/session -H 'Content-Type: application/json' -d '{"capabilities":{"alwaysMatch":{"shouldWaitForQuiescence":false,"autoAcceptAlerts":true}}}'` |
| Launch app | `curl -s -X POST $WDA/session/$SID/wda/apps/launch -d '{"bundleId":"<bundle_id>"}'` |
| Restart app (back to root) | `POST .../wda/apps/terminate` then `.../wda/apps/launch` (same body) |
| Dump view tree | `curl -s "$WDA/source?format=xml"` → unwrap: `python3 -c 'import sys,json;print(json.load(sys.stdin)["value"])'` |
| Tap (points!) | `curl -s -X POST $WDA/session/$SID/wda/tap -d '{"x":<pt>,"y":<pt>}'` — endpoint is exactly `/wda/tap`; `/wda/tap/0` returns 404 |
| Swipe / scroll | `curl -s -X POST $WDA/session/$SID/wda/dragfromtoforduration -d '{"fromX":..,"fromY":..,"toX":..,"toY":..,"duration":0.3}'` (points; duration in seconds) |
| Foreground app | `curl -s $WDA/session/$SID/wda/activeAppInfo` → `value.bundleId` |
| Screenshot (verify only) | `curl -s $WDA/screenshot` → `value` is base64 PNG |

Per-page loop (max ~15 steps): launch by `bundle_id` → dump `/source` → locate the target
element (`name`/`label`/`value` text; tags are `XCUIElementType*`) → tap its center in points
(`x + width/2, y + height/2`) → re-dump and verify → repeat until the nav-bar title /
distinctive elements match the target page (fetch `/screenshot` and inspect if unsure).

**Known limitation (applies to primary path too)**: restart-to-root is unreliable for apps
that restore their last screen; `activeAppInfo` may report the target app while a system
alert/SpringBoard is actually frontmost. When restart does not land on the root page, navigate
back manually (tap the nav-bar back button: a `XCUIElementTypeButton` whose name/label contains
"back"/"返回"; fallback: left-edge swipe via `dragfromtoforduration` from x≈2pt to x≈200pt at
mid-height).
