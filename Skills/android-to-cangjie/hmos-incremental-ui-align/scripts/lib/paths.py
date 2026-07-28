"""Paths adapter for the Cangjie build scripts.

`build_cangjie.sh` and `parse_build_log.py` resolve the target project by
importing the interface below from this module. Everything is sourced from a
single env var set by `build_wrapper.sh`:

    HOMETRANS_HARMONY_PROJECT_DIR   absolute path to the HarmonyOS project root

Public interface consumed downstream:
    CONFIG                     dict — only CONFIG.get("build",{}).get("env",{}) is read
    TARGET_PROJECT_ROOT        pathlib.Path — HarmonyOS project root
    TARGET_ENTRY_MODULE        str — entry module name (default "entry")
    read_target_bundle_name()  -> str — app.bundleName from AppScope/app.json5
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

_ENV_PROJECT_DIR = "HOMETRANS_HARMONY_PROJECT_DIR"
_ENV_ENTRY_MODULE = "HOMETRANS_ENTRY_MODULE"


def _require_project_dir() -> Path:
    value = os.environ.get(_ENV_PROJECT_DIR, "").strip()
    if not value:
        raise RuntimeError(
            f"{_ENV_PROJECT_DIR} is not set. Invoke the build through "
            "build_wrapper.sh <harmony_project_dir>, which exports it."
        )
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = path.absolute()
    if not (path / "AppScope" / "app.json5").is_file():
        raise RuntimeError(
            f"{path} does not look like a HarmonyOS project "
            "(missing AppScope/app.json5)."
        )
    return path


TARGET_PROJECT_ROOT: Path = _require_project_dir()
TARGET_ENTRY_MODULE: str = os.environ.get(_ENV_ENTRY_MODULE, "entry").strip() or "entry"

# Only build.env overrides are read from CONFIG downstream. HomeTrans relies on
# build_cangjie.sh's own auto-detection (newest ~/.cangjie-sdk/*), so leave empty
# unless the user exports overrides via the env directly.
CONFIG: dict = {"version": 1, "build": {"env": {}}}


def _strip_json5_noise(text: str) -> str:
    """Best-effort strip of JSON5 noise (comments, trailing commas) for app.json5."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r",(\s*[}\]])", r"\1", text)
    return text


def read_target_bundle_name() -> str:
    """Read app.bundleName from <project>/AppScope/app.json5."""
    app_json5 = TARGET_PROJECT_ROOT / "AppScope" / "app.json5"
    raw = app_json5.read_text(encoding="utf-8")
    data = json.loads(_strip_json5_noise(raw))
    bundle = data.get("app", {}).get("bundleName", "")
    if not bundle:
        raise RuntimeError(f"bundleName not found in {app_json5}")
    return str(bundle)
