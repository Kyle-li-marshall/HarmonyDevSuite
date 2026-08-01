"""Scenario-agnostic DevEco command and configuration helpers."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence


def resolve_emulator(
    configured_deveco_path: str = "",
    *,
    environment: Mapping[str, str] | None = None,
    executable_resolver: Callable[[str], str | None] = shutil.which,
    platform: str = sys.platform,
) -> Path | None:
    """Resolve the DevEco Emulator CLI without reading application config."""
    env = environment if environment is not None else os.environ
    names = (
        ("Emulator.exe", "emulator.exe", "Emulator", "emulator")
        if platform == "win32"
        else ("Emulator", "emulator")
    )

    def probe(directory: Path) -> Path | None:
        for name in names:
            candidate = directory / name
            if candidate.is_file():
                return candidate.resolve()
        return None

    if configured_deveco_path:
        root = Path(configured_deveco_path).expanduser()
        contents = root if root.name == "Contents" else root / "Contents"
        for directory in (
            contents / "tools" / "emulator",
            root / "tools" / "emulator",
            root / "Contents" / "tools" / "emulator",
        ):
            resolved = probe(directory)
            if resolved:
                return resolved

    explicit = str(env.get("EMULATOR_PATH") or "").strip()
    if explicit and Path(explicit).is_file():
        return Path(explicit).expanduser().resolve()

    for name in names:
        found = executable_resolver(name)
        if found:
            return Path(found).expanduser().resolve()
    return None


def deveco_mcp_entry(
    project_path: str,
    *,
    environment: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Build a DevEco Toolbox MCP entry for an agent configuration."""
    host_env = environment if environment is not None else os.environ
    server_env = {
        "PROJECT_PATH": project_path or ".",
        "NODE_MAX_OLD_SPACE_SIZE": "8192",
    }
    deveco_path = str(host_env.get("DEVECO_PATH") or "").strip()
    if not deveco_path:
        if sys.platform == "win32":
            for candidate in (
                r"C:\Program Files\Huawei\DevEco Studio",
                r"D:\Program Files\Huawei\DevEco Studio",
            ):
                if Path(candidate).is_dir():
                    deveco_path = candidate
                    break
        elif sys.platform == "darwin":
            for candidate in (
                "/Applications/DevEco-Studio.app",
                str(Path.home() / "Applications" / "DevEco-Studio.app"),
            ):
                if Path(candidate).exists():
                    deveco_path = candidate
                    break
    if deveco_path:
        server_env["DEVECO_PATH"] = deveco_path
    return {
        "type": "local",
        "command": ["npx", "-y", "@deveco-codegenie/mcp"],
        "environment": server_env,
        "enabled": True,
    }


def resolve_mcp_config(
    mcp_configs: Sequence[Mapping[str, Any]],
    project_path: Path,
) -> dict[str, Any]:
    """Select a DevEco MCP binding and inject the current project root."""
    match = next(
        (
            config
            for config in mcp_configs
            if "deveco-mcp" in str(config.get("key") or "")
        ),
        None,
    )
    if match is None:
        raise RuntimeError(
            "deveco-mcp not found in mcp_configs — configure it in the "
            "MCP Library and bind it to the scenario."
        )
    resolved = dict(match)
    merged_env = dict(resolved.get("env") or {})
    merged_env["PROJECT_PATH"] = str(Path(project_path))
    resolved["env"] = merged_env
    return resolved


def clean_process_output(value: str) -> str:
    without_ansi = re.sub(r"\x1b\[[0-9;]*m", "", value or "")
    return " ".join(without_ansi.split())


def probe_cli_compatibility(
    project_path: str = "",
    *,
    executable_resolver: Callable[[str], str | None] = shutil.which,
    timeout: float = 30,
) -> tuple[bool, str]:
    """Check that devecocli can communicate with the installed DevEco."""
    executable = executable_resolver("devecocli")
    if not executable:
        return False, "devecocli is not installed"
    process_kwargs: dict[str, Any] = {
        "cwd": project_path or None,
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout,
    }
    if os.name == "nt":
        process_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        probe = subprocess.run(
            [executable, "device", "list"],
            **process_kwargs,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"DevEco CLI compatibility check failed: {exc}"
    detail = clean_process_output(probe.stderr or probe.stdout)
    if probe.returncode != 0:
        return False, detail or "DevEco CLI compatibility check failed"
    return True, "DevEco CLI and DevEco Studio compatibility check passed"
