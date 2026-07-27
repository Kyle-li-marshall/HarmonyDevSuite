"""Application version loaded from the repository's single source of truth."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import tomllib


PYPROJECT_FILE = Path(__file__).resolve().parents[2] / "pyproject.toml"


@lru_cache(maxsize=1)
def get_version() -> str:
    metadata = tomllib.loads(PYPROJECT_FILE.read_text(encoding="utf-8"))
    version = metadata.get("project", {}).get("version")
    if not isinstance(version, str) or not version:
        raise RuntimeError(f"missing project.version: {PYPROJECT_FILE}")
    return version
