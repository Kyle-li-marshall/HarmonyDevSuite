from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, List, Mapping, Optional

from services.environment_config_service import get_platform_config


class HdcError(RuntimeError):
    pass


@dataclass(frozen=True)
class HdcResolution:
    path: Optional[Path]
    source: str
    detail: str = ""


@dataclass(frozen=True)
class HdcInstallResult:
    stdout: str
    stderr: str


def _existing_file(value: Any) -> Optional[Path]:
    if not isinstance(value, str) or not value.strip():
        return None
    path = Path(value).expanduser()
    return path if path.is_file() else None


def _deveco_hdc_candidates(value: Any) -> List[Path]:
    if not isinstance(value, str) or not value.strip():
        return []
    root = Path(value).expanduser()
    contents = root if root.name == "Contents" else root / "Contents"
    return [contents / "sdk" / "default" / "openharmony" / "toolchains" / "hdc"]


def resolve_hdc(tools_config: Optional[Mapping[str, Any]] = None) -> HdcResolution:
    tools = tools_config if tools_config is not None else get_platform_config().get("tools", {})
    configured = _existing_file(tools.get("hdc_path"))
    if configured:
        return HdcResolution(configured, "configured_hdc")

    for candidate in _deveco_hdc_candidates(tools.get("deveco_path")):
        if candidate.is_file():
            return HdcResolution(candidate, "deveco")

    env_candidate = _existing_file(os.environ.get("HDC_PATH"))
    if env_candidate:
        return HdcResolution(env_candidate, "environment")

    path_value = shutil.which("hdc")
    path_candidate = _existing_file(path_value)
    if path_candidate:
        return HdcResolution(path_candidate, "path")
    return HdcResolution(None, "missing", "HDC was not found in configuration, DevEco, HDC_PATH, or PATH")


def parse_hdc_targets(output: str) -> List[str]:
    targets: List[str] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or line == "[Empty]":
            continue
        parts = line.split()
        if len(parts) > 1 and parts[1].lower() in {"offline", "unauthorized", "unknown"}:
            continue
        targets.append(parts[0])
    return targets


def list_targets(hdc_path: Path, timeout: int = 5) -> List[str]:
    try:
        result = subprocess.run(
            [str(hdc_path), "list", "targets"],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise HdcError("HDC device query timed out") from exc
    except OSError as exc:
        raise HdcError(f"HDC device query could not start: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "unknown error").strip()
        raise HdcError(f"HDC device query failed: {detail}")
    return parse_hdc_targets(result.stdout)


def select_device(targets: List[str], requested_device: str = "") -> str:
    if requested_device:
        if requested_device not in targets:
            raise HdcError(f"requested device {requested_device} is not online")
        return requested_device
    if not targets:
        raise HdcError("no online HarmonyOS device is connected")
    if len(targets) > 1:
        raise HdcError(f"multiple online devices found ({', '.join(targets)}); select a device explicitly")
    return targets[0]


def get_device_udid(hdc_path: Path, device_sn: str, timeout: int = 10) -> str:
    """Return the profile UDID; the HDC target serial is a different identifier."""
    command = [str(hdc_path), "-t", device_sn, "shell", "bm", "get", "--udid"]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise HdcError(f"HDC UDID query timed out for device {device_sn}") from exc
    except OSError as exc:
        raise HdcError(f"HDC UDID query could not start for device {device_sn}: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "unknown error").strip()
        raise HdcError(f"HDC UDID query failed for device {device_sn}: {detail}")
    output = "\n".join(part for part in (result.stdout, result.stderr) if part)
    match = re.search(r"udid of current device is\s*:\s*([A-Za-z0-9]+)", output, re.IGNORECASE)
    if not match:
        raise HdcError(f"HDC UDID query did not return a UDID for device {device_sn}")
    return match.group(1)


def install_hap(hdc_path: Path, device_sn: str, hap_path: Path, timeout: int = 120) -> HdcInstallResult:
    command = [str(hdc_path), "-t", device_sn, "install", "-r", str(hap_path)]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise HdcError(f"HAP installation timed out for device {device_sn}: {hap_path}") from exc
    except OSError as exc:
        raise HdcError(f"HAP installation could not start for device {device_sn}: {hap_path}: {exc}") from exc
    combined_output = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part and part.strip())
    normalized_output = combined_output.lower()
    output_reports_failure = (
        "failed to install" in normalized_output
        or "install failed" in normalized_output
        or "error: failed" in normalized_output
    )
    if result.returncode != 0 or output_reports_failure:
        detail = combined_output or "unknown error"
        if "9568423" in detail and "unauthorized" in normalized_output:
            raise HdcError(
                f"HAP installation failed (9568423) for device {device_sn}: "
                "the device UDID is not authorized by the signing profile. "
                f"Reconfigure the debug signing profile and rebuild the package. HDC output: {detail}"
            )
        raise HdcError(f"HAP installation failed for device {device_sn}, package {hap_path}: {detail}")
    return HdcInstallResult(result.stdout.strip(), result.stderr.strip())
