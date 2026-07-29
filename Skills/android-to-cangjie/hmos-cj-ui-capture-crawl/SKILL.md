---
name: hmos-cj-ui-capture-crawl
description: "Atomic capability — full-app source-side page traversal (Android or iOS). Connects to a live source app — an Android device/emulator over ADB, or an iOS device/simulator over WebDriverAgent (WDA) — and BFS-crawls all reachable pages of one app, saving per-page snapshots (screenshot.png + view.xml + meta.json, with scroll supplements) plus an index.json and report.html. Deterministic, zero-model (no GLM, no GLM_API_KEY). Captures the source side ONLY (Android via `package` / iOS via `bundle_id`); it does not touch the HarmonyOS side. Use it as the page-exploration / page-enumeration step of a batch Android/iOS→HarmonyOS UI conversion pipeline, or standalone whenever you need to enumerate every page of an Android or iOS app into page_NNNN_* snapshot directories. Not for HarmonyOS-side capture and not for targeted navigation to specific named pages."
---

# hmos-ui-capture-crawl — Full-App Page BFS Crawl (Android / iOS)

Enumerate **every reachable page** of one app into `page_NNNN_<ScreenName>/` snapshot directories, by BFS-crawling a live device. Deterministic single script, no model involved. Two modes:

- **Android mode** (default) — crawls over ADB via `scripts/android_parse_fast.py`.
- **iOS mode** — crawls over WebDriverAgent (WDA) HTTP API via `scripts/ios_parse_fast.py`. Produces the **same snapshot contract** (only `view.xml` differs — XCUI schema instead of uiautomator).

## Inputs

### Android mode

| Input | Required | Meaning |
|---|---|---|
| `package` | yes | Target app package name (e.g. `com.example.app`). If unknown, extract the `package` attribute from `AndroidManifest.xml` in the Android project; if still unavailable, ask the user. |
| `ui_info_root` | yes | Absolute output directory that will hold all `page_NNNN_*` subdirectories + `index.json` + `report.html`. |
| device | implicit | An Android emulator/device must be online (`adb devices` shows it). |

### iOS mode

| Input | Required | Meaning |
|---|---|---|
| `bundle_id` | yes | Target app bundle identifier (e.g. `com.example.app`) — the iOS counterpart of `package`. If unknown, extract `CFBundleIdentifier` from the iOS project's `Info.plist`; if still unavailable, ask the user. |
| `ui_info_root` | yes | Absolute output directory (same meaning as Android mode). |
| `--udid` | conditional | Target device UDID. Simulators can be auto-selected (falls back to a booted simulator), so `--udid` is optional there; **for a real device you must pass `--udid` explicitly**. |
| `--wda-url` | optional | WebDriverAgent base URL (default `http://127.0.0.1:8100`). |
| device | implicit | **WebDriverAgent (WDA) must be running and ready first** — `GET /status` must return ready (e.g. use Appium's bundled WDA; a real device also needs `iproxy`/usbmux port-forwarding to 8100). The script aborts with a clear error if WDA is unreachable. |

## Procedure

1. **Skip-if-exists**: If `ui_info_root` already contains `page_*` subdirectories, inform the user "N page snapshots already exist, skipping exploration" and skip — do not re-crawl. (The crawler itself also supports checkpoint resume via the existing `index.json`.)
2. **Resolve the target app id** if not provided (Android: `package` from `AndroidManifest.xml`; iOS: `bundle_id` = `CFBundleIdentifier` from `Info.plist`; else ask).
3. **Run the crawler** — pick the branch matching the source app:

   **Android** (over ADB):
   ```bash
   python ./scripts/android_parse_fast.py --package <package> --output <ui_info_root_absolute_path>
   ```

   **iOS** (over WDA — start WebDriverAgent first, confirm `GET /status` ready):
   ```bash
   python ./scripts/ios_parse_fast.py --bundle-id <bundleId> --output <ui_info_root_absolute_path>
   ```
   Add `--udid <udid>` for a real device (optional for simulators), and `--wda-url <url>` if WDA is not on the default `http://127.0.0.1:8100`.

   Either script BFS-traverses all reachable pages and for each page saves `screenshot.png`, `view.xml`, `meta.json` (plus `view_scroll_n.*` for long pages) into `page_NNNN_<ScreenName>/`. It restarts-and-replays for navigation (Android: force-stop → relaunch; iOS: WDA terminate → launch → replay click path), dedups pages by screen+UI signature, and stops at `max_pages` (default 500) or empty queue. It also writes `index.json` and `report.html` under `ui_info_root`.
4. **Verify**: confirm `index.json` exists under `ui_info_root`. If not, report an error and abort.

## Outputs

```
ui_info_root/
├── page_0001_ActivityName/
│   ├── screenshot.png
│   ├── view.xml
│   ├── meta.json            # page_id / label / activity_info / clickable_elements / click_path / came_from / trigger_element
│   └── screenshot_scroll_n.png, view_scroll_n.xml   # for long pages (optional)
├── page_0002_.../
├── ...
├── index.json              # full page index (also used for checkpoint resume)
└── report.html             # visual overview
```

The output contract is **identical** for both modes — same directory naming (`page_%04d_<name>`), same per-page files (`screenshot.png` + `view.xml` + `meta.json` + optional scroll supplements), same `index.json` + `report.html`, and the same `meta.json` field names / `clickable_elements` keys. The **only** difference is that iOS `view.xml` carries the XCUI element tree (XCUI schema) rather than the uiautomator schema.

## Notes / Boundaries

- **Source-side capture only.** This skill does not touch HarmonyOS; it enumerates the Android (ADB) or iOS (WDA) source app.
- **Zero model.** No GLM, no `GLM_API_KEY`. All navigation is deterministic BFS + restart-replay.
- Coverage is bounded by what device-side BFS can click to: login-gated, data-conditional, or gesture-only pages may be unreachable. This is inherent to live-device crawling.
- **iOS "device-form-agnostic" honesty (see `IOS_CAPTURE_DESIGN.md` §4.5):** it holds fully for **simulators** and only **partially** for **real devices**. There is **no command-line pre-authorization on a real device** — the crawler relies on runtime auto-accept of permission dialogs (`autoAcceptAlerts`), and system prompts such as **ATT can still block the crawl**. Simulators use `simctl privacy grant` and are fully aligned with Android.
- **iOS on-device calibration (see `IOS_CAPTURE_DESIGN.md` §8, spike done 2026-07-04 on iPhone 17 sim / WDA 15.1.1):** WDA endpoints are now calibrated — `/source?format=xml` returns a JSON envelope `{"value":"<xml>"}` (not raw XML) and coordinate tap is `POST /wda/tap` (not `/wda/tap/0`, which 404s on WDA 15.x); both are handled. The capture pipeline is verified end-to-end (correct scale/coords/dedup/contract). **Remaining caveat:** `restart_to_root` determinism is not guaranteed — apps that restore their last screen on cold launch (e.g. Settings), or a transient system alert over SpringBoard at launch, can poison the root screen_key and prune deeper pages, capping coverage. This is the documented §4.4/§4.8 limitation, not a regression.
- Tuning constants live at the top of each script (`android_parse_fast.py`: `MAX_PAGES_DEFAULT=500`, `MAX_SCROLLS_DEFAULT=10`, `SCROLL_DURATION_MS_DEFAULT=300`; `ios_parse_fast.py` mirrors these plus WDA/iOS-specific defaults such as `WDA_URL_DEFAULT`).
