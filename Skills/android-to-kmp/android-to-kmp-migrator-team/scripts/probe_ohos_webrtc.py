#!/usr/bin/env python3
"""Static target probe for the external @ohos/webrtc Harmony host route."""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def check(check_id: str, passed: bool, evidence: str, required: bool = True) -> dict:
    return {
        "id": check_id,
        "status": "pass" if passed else ("fail" if required else "warning"),
        "required": required,
        "evidence": evidence,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True, type=Path)
    parser.add_argument("--hap", type=Path)
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()

    target = args.target.resolve()
    entry = target / "harmonyApp" / "entry"
    package_file = entry / "oh-package.json5"
    lock_file = entry / "oh-package-lock.json5"
    manifest = entry / "src" / "main" / "module.json5"
    realtime_host = entry / "src" / "main" / "ets" / "realtime" / "RealtimeMediaHost.ets"
    napi_source = entry / "src" / "main" / "cpp" / "napi_init.cpp"

    package_text = read(package_file)
    lock_text = read(lock_file)
    manifest_text = read(manifest)
    host_text = read(realtime_host)
    napi_text = read(napi_source)
    kotlin_text = "\n".join(
        read(path) for path in (target / "composeApp" / "src" / "ohosMain").rglob("*.kt")
    )

    declared = re.search(r'["\']@ohos/webrtc["\']\s*:\s*["\']([^"\']+)', package_text)
    version = declared.group(1) if declared else None
    checks = [
        check("dependency_declared", declared is not None, str(package_file)),
        check(
            "version_pinned",
            version == "1.0.2" and "@ohos/webrtc" in lock_text and "1.0.2" in lock_text,
            f"declared={version!r}; lock={lock_file}",
        ),
        check("camera_permission", "ohos.permission.CAMERA" in manifest_text, str(manifest)),
        check(
            "arkts_webrtc_owner",
            "from '@ohos/webrtc'" in host_text
            and "PeerConnectionFactory" in host_text
            and "createPeerConnection" in host_text,
            str(realtime_host),
        ),
        check(
            "typed_native_bridge",
            "lk_host_webrtc_initialize" in napi_text and "lk_host_camera_start" in napi_text,
            str(napi_source),
        ),
        check(
            "explicit_entry_dlopen",
            'dlopen("libentry.so"' in kotlin_text,
            "composeApp/src/ohosMain/**/*.kt",
        ),
    ]

    if args.hap:
        hap = args.hap.resolve()
        packaged = False
        if hap.is_file():
            with zipfile.ZipFile(hap) as archive:
                packaged = any(
                    name.endswith("libs/arm64-v8a/libohos_webrtc.so")
                    for name in archive.namelist()
                )
        checks.append(check("arm64_native_packaged", packaged, str(hap)))

    failed = [item["id"] for item in checks if item["status"] == "fail"]
    result = {
        "schema_version": 1,
        "capability": "ohos-webrtc",
        "target": str(target),
        "verified_version": version,
        "static_integration_ready": not failed,
        "runtime_verification_required": True,
        "checks": checks,
        "failed_checks": failed,
        "scope_warning": "Static readiness does not prove SDP/ICE, SFU publication, rendering, audio or screen share.",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2 if args.pretty else None))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
