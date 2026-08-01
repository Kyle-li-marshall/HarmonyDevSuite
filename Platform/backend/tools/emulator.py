"""Scenario-agnostic HarmonyOS emulator control helpers.

This module provides low-level, scenario-independent operations for
discovering, starting, selecting and stopping DevEco emulators. It does not
understand scenario IDs, node IDs or business semantics — it only expresses
device control primitives and structured results.

`resolve_emulator` is already provided by :mod:`tools.deveco`; this module
re-exports it for convenience and adds start/stop/select capabilities.
"""
from __future__ import annotations

import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, List, Mapping, Optional, Sequence

from tools.deveco import resolve_emulator
from tools.hdc import HdcError, list_targets, resolve_hdc

__all__ = [
    "EmulatorError",
    "EmulatorConfig",
    "EmulatorHandle",
    "resolve_emulator",
    "accept_license",
    "list_available_configs",
    "select_phone_config",
    "start_emulator",
    "wait_for_device",
    "stop_emulator",
]


class EmulatorError(RuntimeError):
    pass


@dataclass(frozen=True)
class EmulatorConfig:
    """A discovered emulator configuration."""

    name: str
    device_type: str
    config_path: Optional[Path] = None

    @property
    def is_phone(self) -> bool:
        return self.device_type.lower() == "phone"


@dataclass(frozen=True)
class EmulatorHandle:
    """A handle to a started emulator process."""

    name: str
    process: subprocess.Popen
    started_by_self: bool = True


def _emulator_configs_root(
    configured_deveco_path: str = "",
    *,
    environment: Optional[Mapping[str, str]] = None,
) -> Optional[Path]:
    """Locate the emulator configs root without reading application config."""
    env = environment if environment is not None else os.environ
    deveco_path = str(env.get("DEVECO_PATH") or "").strip() or configured_deveco_path
    if not deveco_path:
        default_windows_path = Path(r"C:\Program Files\Huawei\DevEco Studio")
        if default_windows_path.is_dir():
            deveco_path = str(default_windows_path)
    if not deveco_path:
        return None
    root = Path(deveco_path).expanduser()
    contents = root if root.name == "Contents" else root / "Contents"
    candidates = (
        contents / "tools" / "emulator" / "bin",
        root / "tools" / "emulator" / "bin",
        contents / "tools" / "emulator",
        root / "tools" / "emulator",
    )
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


def list_available_configs(
    configured_deveco_path: str = "",
    *,
    environment: Optional[Mapping[str, str]] = None,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> List[EmulatorConfig]:
    """List available emulator configurations by invoking the emulator list.

    DevEco Emulator CLI (v4+) on Windows uses ``-list -details`` to print
    config information. Each entry may include a name and device type. When a
    config file path can be resolved, its ``deviceType`` is parsed; otherwise
    the type defaults to ``phone`` to avoid blocking common flows.
    """
    emulator_path = resolve_emulator(
        configured_deveco_path,
        environment=environment if environment is not None else os.environ,
    )
    if emulator_path is None:
        raise EmulatorError("DevEco emulator CLI was not found")
    try:
        result = runner(
            [str(emulator_path), "-list", "-details"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise EmulatorError(f"emulator config list failed: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise EmulatorError(f"emulator config list failed: {detail}")
    configs: List[EmulatorConfig] = []
    configs_root = _emulator_configs_root(
        configured_deveco_path,
        environment=environment if environment is not None else os.environ,
    )
    for raw in result.stdout.splitlines():
        name = raw.strip()
        if not name:
            continue
        device_type = _parse_device_type(name, configs_root)
        configs.append(EmulatorConfig(name=name, device_type=device_type))
    return configs


def _parse_device_type(
    config_name: str, configs_root: Optional[Path]
) -> str:
    """Best-effort parse of deviceType from the emulator config JSON.

    DevEco stores emulator configs as JSON (``*.json``) under the emulator
    configs root. We only read the small config file, never the whole tree.
    """
    if configs_root is None:
        return "phone"
    # Config files commonly share the avd name, e.g. ``<name>.json`` or live
    # in a subdirectory ``<name>/config.json``.
    candidates = [
        configs_root / f"{config_name}.json",
        configs_root / config_name / "config.json",
        configs_root / f"{config_name}",
    ]
    import json

    for candidate in candidates:
        if candidate.is_file():
            try:
                with candidate.open("r", encoding="utf-8") as fh:
                    data = json.load(fh)
            except (OSError, ValueError):
                continue
            for key in ("deviceType", "device-type", "platform"):
                value = data.get(key) if isinstance(data, dict) else None
                if isinstance(value, str) and value:
                    return value.lower()
            # Some configs nest properties under "config" or "device"
            for section in ("config", "device", "properties"):
                section_value = data.get(section) if isinstance(data, dict) else None
                if isinstance(section_value, dict):
                    for key in ("deviceType", "device-type", "platform"):
                        value = section_value.get(key)
                        if isinstance(value, str) and value:
                            return value.lower()
    return "phone"


def select_phone_config(configs: Sequence[EmulatorConfig]) -> Optional[EmulatorConfig]:
    """Select a phone-type config; falls back to the first config if none."""
    for config in configs:
        if config.is_phone:
            return config
    return configs[0] if configs else None


def accept_license(
    configured_deveco_path: str = "",
    *,
    environment: Optional[Mapping[str, str]] = None,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> bool:
    """Accept the DevEco Emulator license agreement.

    DevEco Emulator CLI requires ``-license accept`` before first launch.
    Returns ``True`` on success. This is safe to call multiple times.
    """
    emulator_path = resolve_emulator(
        configured_deveco_path,
        environment=environment if environment is not None else os.environ,
    )
    if emulator_path is None:
        raise EmulatorError("DevEco emulator CLI was not found")
    try:
        result = runner(
            [str(emulator_path), "-license", "accept"],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise EmulatorError(f"emulator license accept failed: {exc}") from exc
    return result.returncode == 0


def start_emulator(
    config_name: str,
    *,
    configured_deveco_path: str = "",
    environment: Optional[Mapping[str, str]] = None,
    creationflags: int = 0,
) -> EmulatorHandle:
    """Start an emulator config as a detached process group.

    The caller (TaskSupervisor) is responsible for registering and reaping the
    returned process. ``creationflags`` on Windows should include
    :data:`subprocess.CREATE_NEW_PROCESS_GROUP` so the supervisor can later
    terminate the whole tree.

    On Windows, ``CREATE_NO_WINDOW`` is intentionally **not** added: the
    DevEco Emulator is a Qt-based application that requires a visible window
    to initialise properly. Suppressing the window causes silent process
    exit with no diagnostic output.
    """
    emulator_path = resolve_emulator(
        configured_deveco_path,
        environment=environment if environment is not None else os.environ,
    )
    if emulator_path is None:
        raise EmulatorError("DevEco emulator CLI was not found")
    popen_kwargs: dict[str, Any] = {
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "env": dict(environment if environment is not None else os.environ),
    }
    if os.name == "nt":
        # Use CREATE_NEW_PROCESS_GROUP for clean tree termination, but do NOT
        # add CREATE_NO_WINDOW — Qt-based DevEco emulator silently fails to
        # initialise without a visible window.
        popen_kwargs["creationflags"] = (
            creationflags or subprocess.CREATE_NEW_PROCESS_GROUP
        )
    try:
        process = subprocess.Popen(
            [str(emulator_path), "-start", config_name],
            **popen_kwargs,
        )
    except OSError as exc:
        raise EmulatorError(f"emulator start failed for {config_name}: {exc}") from exc
    return EmulatorHandle(name=config_name, process=process)


def wait_for_device(
    hdc_path: Optional[Path] = None,
    *,
    timeout: float = 120.0,
    interval: float = 2.0,
    tools_config: Optional[Mapping[str, Any]] = None,
    now: Callable[[], float] = time.monotonic,
) -> str:
    """Poll HDC until a device is online; returns the device serial."""
    resolved = hdc_path or resolve_hdc(tools_config).path
    if resolved is None:
        raise HdcError("HDC was not found; cannot wait for device")
    deadline = now() + timeout
    last_targets: List[str] = []
    while now() < deadline:
        try:
            last_targets = list_targets(resolved, timeout=5)
        except HdcError:
            last_targets = []
        if last_targets:
            return last_targets[0]
        time.sleep(interval)
    raise EmulatorError(
        f"emulator did not come online within {timeout}s; last targets: {last_targets}"
    )


def stop_emulator(
    handle: EmulatorHandle,
    *,
    configured_deveco_path: str = "",
    grace_seconds: float = 15.0,
    hdc_path: Optional[Path] = None,
    environment: Optional[Mapping[str, str]] = None,
    tools_config: Optional[Mapping[str, Any]] = None,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> bool:
    """Stop an emulator started by :func:`start_emulator`.

    First attempts a CLI graceful stop (``-stop <name>``); if the process is
    still alive after ``grace_seconds``, escalates to killing the whole process
    tree. Returns ``True`` if the process was terminated.
    """
    process = handle.process
    if process.poll() is not None:
        return True
    # CLI graceful stop: Emulator.exe -stop <name>
    emulator_path = resolve_emulator(
        configured_deveco_path,
        environment=environment if environment is not None else os.environ,
    )
    if emulator_path is not None:
        try:
            runner(
                [str(emulator_path), "-stop", handle.name],
                capture_output=True,
                text=True,
                timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
    # Wait briefly for graceful exit
    try:
        process.wait(timeout=grace_seconds)
        return True
    except subprocess.TimeoutExpired:
        pass
    # Escalate: kill the whole tree
    _kill_process_tree(process)
    try:
        process.wait(timeout=5)
        return True
    except subprocess.TimeoutExpired:
        return False


def _kill_process_tree(process: subprocess.Popen) -> None:
    pid = process.pid
    if os.name == "nt":
        # taskkill /T /F kills the process and its children
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True,
                timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
    else:
        try:
            os.killpg(os.getpgid(pid), 9)
        except (OSError, ProcessLookupError):
            try:
                process.kill()
            except OSError:
                pass
