"""Unified output helpers for JSON and text modes."""
from __future__ import annotations

import json
import sys
from typing import Any, Dict, List, Optional, Sequence

__all__ = [
    "log",
    "print_json",
    "print_json_ok",
    "print_json_error",
    "print_table",
    "print_kv",
    "print_section",
]


def log(msg: str, *, quiet: bool = False) -> None:
    """Write to stderr — does not interfere with JSON stdout parsing."""
    if quiet:
        return
    print(msg, file=sys.stderr, flush=True)


def print_json(data: Any) -> None:
    """Pretty-print JSON to stdout."""
    print(json.dumps(data, ensure_ascii=False, indent=2, default=str), flush=True)


def print_json_ok(data: Any) -> None:
    """Print a success JSON envelope."""
    print_json({"status": "ok", "data": data})


def print_json_error(code: str, message: str) -> None:
    """Print an error JSON envelope to stdout."""
    print_json({"error": {"code": code, "message": message}})


def print_table(
    rows: Sequence[Dict[str, Any]],
    columns: Sequence[tuple[str, str]],
) -> None:
    """Print a human-readable table.

    *columns* is a list of (key, header) tuples.
    """
    if not rows:
        print("(empty)")
        return

    # Calculate column widths
    widths = {}
    for key, header in columns:
        widths[key] = max(
            len(header),
            max((len(str(row.get(key, ""))) for row in rows), default=0),
        )

    # Header
    header_line = "  ".join(
        header.ljust(widths[key]) for key, header in columns
    )
    sep_line = "  ".join("-" * widths[key] for key, _ in columns)

    print(header_line)
    print(sep_line)
    for row in rows:
        print("  ".join(
            str(row.get(key, "")).ljust(widths[key])
            for key, _ in columns
        ))


def print_kv(key: str, value: Any) -> None:
    """Print a key-value pair."""
    print(f"  {key}: {value}")


def print_section(title: str) -> None:
    """Print a section header."""
    print(f"\n{'=' * 60}")
    print(f"  {title}")
    print(f"{'=' * 60}")
