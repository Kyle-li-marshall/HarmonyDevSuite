#!/usr/bin/env python3
"""One-time migration: move API Key/Token values out of Git-tracked YAML.

Replaces literal secret values in:
  Platform/backend/config/runtime.yaml
  SubAgents/AutoTestAgent-master/AutoTest/config/config.local.yaml

with non-secret `*_env` references, and writes the secret values to the
root `.env` (gitignored). Re-running the script is idempotent: if a field
already uses `*_env`, the literal value is not re-migrated.

The script NEVER prints a secret value. It only reports counts and the
env-var names it wrote.

Closes SEC-03 for the historical secret leak. Note: secrets already in
Git history remain compromised and must be rotated separately — this
script only stops new commits from re-introducing them.

Usage:
  python3 scripts/migrate_secrets_to_env.py            # migrate
  python3 scripts/migrate_secrets_to_env.py --dry-run  # preview only
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "Platform" / "backend"))

import yaml  # noqa: E402
from utils.secret_resolver import SecretResolver  # noqa: E402

RUNTIME_YAML = ROOT / "Platform" / "backend" / "config" / "runtime.yaml"
AUTOTEST_YAML = ROOT / "SubAgents" / "AutoTestAgent-master" / "AutoTest" / "config" / "config.local.yaml"
ENV_PATH = ROOT / ".env"

# Mapping of (yaml_path_components, literal_field, env_reference_field, env_var_name).
RUNTIME_SECRET_FIELDS = [
    (
        ("ui_visual_alignment", "multimodal_model"),
        "api_key",
        "api_key_env",
        "UI_VISUAL_MODEL_API_KEY",
    ),
    (
        ("figma",),
        "token",
        "token_env",
        "FIGMA_ACCESS_TOKEN",
    ),
]

AUTOTEST_SECRET_FIELDS = [
    (
        ("execute_model",),
        "api_key",
        "api_key_env",
        "AUTOTEST_EXECUTE_MODEL_API_KEY",
    ),
    (
        ("decision_model",),
        "api_key",
        "api_key_env",
        "AUTOTEST_DECISION_MODEL_API_KEY",
    ),
    (
        ("unified_model",),
        "api_key",
        "api_key_env",
        "AUTOTEST_UNIFIED_MODEL_API_KEY",
    ),
]


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _write_yaml(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)


def _dig(container: dict[str, Any], components: tuple[str, ...]) -> dict[str, Any] | None:
    current: Any = container
    for part in components:
        if not isinstance(current, dict):
            return None
        current = current.get(part)
        if current is None:
            return None
    if not isinstance(current, dict):
        return None
    return current


def _migrate_one(
    container: dict[str, Any],
    secret_fields,
    env_writes: dict[str, str],
) -> int:
    migrated = 0
    for components, literal_field, ref_field, env_var in secret_fields:
        target = _dig(container, components)
        if target is None:
            continue
        literal_value = target.get(literal_field)
        if isinstance(literal_value, str) and literal_value:
            env_writes[env_var] = literal_value
            target[ref_field] = env_var
            target.pop(literal_field, None)
            migrated += 1
        elif literal_value is None and ref_field not in target:
            # No literal value present; leave the env reference for forward compat.
            target[ref_field] = env_var
    return migrated


def migrate(dry_run: bool = False) -> int:
    runtime = _read_yaml(RUNTIME_YAML)
    autotest = _read_yaml(AUTOTEST_YAML)

    env_writes: dict[str, str] = {}
    runtime_migrated = _migrate_one(runtime, RUNTIME_SECRET_FIELDS, env_writes)
    autotest_migrated = _migrate_one(autotest, AUTOTEST_SECRET_FIELDS, env_writes)

    total = runtime_migrated + autotest_migrated
    print(f"runtime.yaml: migrated {runtime_migrated} secret field(s)")
    print(f"config.local.yaml: migrated {autotest_migrated} secret field(s)")
    print(f"env vars to write: {sorted(env_writes.keys())}")

    if dry_run:
        print("[dry-run] no files written")
        return 0

    if env_writes:
        resolver = SecretResolver(ENV_PATH)
        for var, value in env_writes.items():
            resolver.set(var, value)
        print(f"wrote {len(env_writes)} secret(s) to {ENV_PATH} (gitignored)")

    if runtime_migrated:
        _write_yaml(RUNTIME_YAML, runtime)
        print(f"updated {RUNTIME_YAML}")
    if autotest_migrated:
        _write_yaml(AUTOTEST_YAML, autotest)
        print(f"updated {AUTOTEST_YAML}")

    if total == 0:
        print("nothing to migrate — all secrets already use *_env references")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="preview without writing files")
    args = parser.parse_args()
    return migrate(dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
