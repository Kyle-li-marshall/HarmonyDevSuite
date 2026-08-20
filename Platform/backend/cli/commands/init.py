"""Init command — install 'suite' as a global command on PATH.

Mac/Linux:  writes a wrapper script to ~/.local/bin/suite
Windows:   writes suite.bat to %USERPROFILE%\\.local\\bin and adds to PATH
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]


def register(subparsers) -> None:
    parser = subparsers.add_parser(
        "init",
        help="Install 'suite' as a global command on PATH (run once)",
    )
    parser.set_defaults(_func=cmd_init, _needs_container=False)


def cmd_init(args, container) -> int:
    from cli.output import log, print_json_ok

    bin_dir = _get_bin_dir()
    bin_dir.mkdir(parents=True, exist_ok=True)

    if sys.platform == "win32":
        target = bin_dir / "suite.bat"
        content = _windows_wrapper(REPO_ROOT)
    else:
        target = bin_dir / "suite"
        content = _unix_wrapper(REPO_ROOT)

    target.write_text(content, encoding="utf-8")
    if sys.platform != "win32":
        target.chmod(0o755)

    # Check if bin_dir is on PATH (case-insensitive on Windows)
    path_dirs = os.environ.get("PATH", "").split(os.pathsep)
    if sys.platform == "win32":
        on_path = str(bin_dir).lower() in [p.lower() for p in path_dirs]
    else:
        on_path = str(bin_dir) in path_dirs

    if args.json:
        print_json_ok({
            "installed": str(target),
            "bin_dir": str(bin_dir),
            "on_path": on_path,
            "needs_path_update": not on_path,
        })
    else:
        log(f"Installed: {target}")
        if on_path:
            log("PATH already configured. Run 'suite version' to verify.")
        else:
            log(f"\nAdd {bin_dir} to your PATH:")
            if sys.platform == "win32":
                log(f"  setx PATH \"%PATH%;{bin_dir}\"")
                log("  Then restart your terminal.")
            else:
                shell_rc = _detect_shell_rc()
                if shell_rc:
                    log(f"  echo 'export PATH=\"{bin_dir}:$PATH\"' >> {shell_rc}")
                    log(f"  source {shell_rc}")
                else:
                    log(f"  export PATH=\"{bin_dir}:$PATH\"")
            log("\nThen run 'suite version' to verify.")
    return 0


def _get_bin_dir() -> Path:
    """Return the user-level bin directory for this platform."""
    home = Path.home()
    if sys.platform == "win32":
        return home / ".local" / "bin"
    return home / ".local" / "bin"


def _detect_shell_rc() -> str | None:
    """Detect the current shell's rc file."""
    shell = os.environ.get("SHELL", "")
    if "zsh" in shell:
        return str(Path.home() / ".zshrc")
    if "bash" in shell:
        rc = Path.home() / ".bashrc"
        # On macOS, .bash_profile is used for login shells
        if sys.platform == "darwin":
            profile = Path.home() / ".bash_profile"
            if profile.exists():
                return str(profile)
        return str(rc)
    return None


def _unix_wrapper(repo_root: Path) -> str:
    """Generate a POSIX shell wrapper script."""
    return f"""#!/usr/bin/env bash
# suite — HarmonyAINativeSUITE CLI wrapper (auto-generated)
# Installed by: suite init
set -euo pipefail
exec uv run --directory "{repo_root}/Platform/backend" python -m cli "$@"
"""


def _windows_wrapper(repo_root: Path) -> str:
    """Generate a Windows batch wrapper script."""
    # Use forward slashes in the repo root path — uv accepts them on Windows
    # and it avoids backslash escaping issues in batch files
    root_str = str(repo_root).replace("\\", "/")
    return f"""@echo off
REM suite — HarmonyAINativeSUITE CLI wrapper (auto-generated)
REM Installed by: suite init
uv run --directory "{root_str}/Platform/backend" python -m cli %*
"""
