"""Cross-platform executable lookup.

On Windows, npm-installed CLIs create .cmd wrappers. shutil.which may return
.ps1 files which subprocess.run cannot execute directly. This helper prefers
.cmd / .exe / .bat on Windows and falls back to shutil.which on other platforms.
"""
from __future__ import annotations

import platform
import shutil

_IS_WINDOWS = platform.system().lower() == "windows"


def which(cmd: str) -> str | None:
    """Find an executable, preferring .cmd on Windows (shutil.which may return .ps1)."""
    if _IS_WINDOWS:
        for ext in (".cmd", ".exe", ".bat"):
            found = shutil.which(cmd + ext)
            if found:
                return found
    return shutil.which(cmd)
