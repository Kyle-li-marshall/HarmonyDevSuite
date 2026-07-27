#!/usr/bin/env python3
"""Fail on high-confidence secrets in Git-visible text files."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SELF = Path(__file__).resolve()
PATTERNS = {
    "private key": re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "AWS access key": re.compile(rb"\bAKIA[0-9A-Z]{16}\b"),
    "GitHub token": re.compile(
        rb"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})\b"
    ),
    "OpenAI-style key": re.compile(rb"\bsk-[A-Za-z0-9_-]{32,}\b"),
    "Figma token": re.compile(rb"\bfigd_[A-Za-z0-9_-]{32,}\b"),
}
DOCUMENTATION_EXAMPLE_PREFIXES = (
    "Skills/android-to-arkts-ks/",
    "Skills/knowledge/harmonyos-references/",
)


def visible_files() -> list[Path]:
    result = subprocess.run(
        [
            "git",
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    return [
        ROOT / raw.decode("utf-8")
        for raw in result.stdout.split(b"\0")
        if raw
    ]


def main() -> int:
    findings: list[str] = []
    for path in visible_files():
        if path.resolve() == SELF or not path.is_file():
            continue
        relative = path.relative_to(ROOT)
        if relative.as_posix().startswith(DOCUMENTATION_EXAMPLE_PREFIXES):
            continue
        if path.stat().st_size > 5 * 1024 * 1024:
            continue
        data = path.read_bytes()
        if b"\0" in data:
            continue
        for name, pattern in PATTERNS.items():
            if pattern.search(data):
                findings.append(f"{relative}: {name}")
    if findings:
        print("high-confidence secrets found:")
        print("\n".join(f"  - {item}" for item in findings))
        return 1
    print("secret scan passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
