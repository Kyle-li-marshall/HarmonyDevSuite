"""Shared OpenCode process configuration."""
from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from utils.secret_resolver import SecretResolver


def opencode_environment(
    base: Mapping[str, str] | None = None,
    *,
    resolver: SecretResolver | None = None,
) -> dict[str, str]:
    environment = dict(os.environ if base is None else base)
    if not environment.get("OPENCODE_DB"):
        settings = resolver or SecretResolver(
            Path(__file__).resolve().parents[3] / ".env"
        )
        database = settings.resolve("OPENCODE_DB")
        if database:
            environment["OPENCODE_DB"] = database
    return environment
