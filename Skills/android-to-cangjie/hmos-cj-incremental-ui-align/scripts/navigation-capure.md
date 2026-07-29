Create a timestamped output directory under `capture_output_dir`:
```
task_dir = capture_output_dir / "task_{timestamp}"
android_capture_dir = task_dir / "android_page_{i}_{name}"
hmos_capture_dir = task_dir / "hmos_page_{i}_{name}"
```
Each paired hmos-android page-pair should have the same `i`

## Navigation prompt rules

Each page's `android_nav_path` / `hmos_nav_path` is used as the `--prompt` for `app_feature_verify.py`.
The `--prompt` mode auto-prepends "打开{app_name}，" so do not include "打开{app_name}" in the prompt.

## Navigate to Android page and Capture (If navigated Success)
```bash
PYTHONIOENCODING=utf-8 python ./app_feature_verify.py \
  --device adb \
  --app "{android.app_name}" \
  --package "{android.package}" \
  --prompt "{pages[i].android_nav_path}" \
  --api-key "{glm_api_key}" \
  --max-steps 15
```

**Capture Android page** (if navigation succeeded)
```bash
PYTHONIOENCODING=utf-8 python ./page_capture.py --device adb -o "{android_capture_dir}"
```

## Navigate & Capture HarmonyOS Pages

Same as Andorid but with `--device hdc` and HarmonyOS config values. Directory pattern:
```
hmos_capture_dir = task_dir / "hmos_page_{i}_{name}"
```
For pages missed in harmony OS app, navigation will certainly fail — `hmos_capture_dir` will be empty, which is expected. Skip navigation for these pages and leave the directory empty.

