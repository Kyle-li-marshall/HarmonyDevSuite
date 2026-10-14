#!/usr/bin/env python3
"""Thin Claude Code launcher; business logic lives in the installed package."""

import os
import sys
from importlib.util import find_spec
from pathlib import Path

python = Path(sys.executable)
if find_spec("large_repo_test_agent") is None:
    python = next(
        (
            root / ".venv/bin/python"
            for root in Path(__file__).resolve().parents
            if (root / "uv.lock").is_file() and (root / ".venv/bin/python").is_file()
        ),
        None,
    )
    if python is None:
        raise SystemExit(
            "Install large-repo-test-agent or run uv sync --group lrta at the SUITE root."
        )
os.execv(str(python), [str(python), "-m", "large_repo_test_agent", *sys.argv[1:]])
