#!/usr/bin/env python3
"""Run one validation command and emit normalized, hash-backed check evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import subprocess
import sys
from pathlib import Path


CHECK_KINDS = {
    "static-code",
    "unit-test",
    "integration-test",
    "build",
    "package",
    "install",
    "runtime",
    "ui-structure",
    "ui-runtime",
    "network-smoke",
    "window-insets",
    "window-fullscreen-transition",
}
EXECUTION_PHASES = {"compile", "package", "install", "runtime"}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True)
    parser.add_argument("--acceptance-id", action="append", required=True)
    parser.add_argument("--acceptance-check-id", action="append", default=[])
    parser.add_argument("--behavior-contract-id", action="append", default=[])
    parser.add_argument("--layout-contract-id", action="append", default=[])
    parser.add_argument("--kind", choices=sorted(CHECK_KINDS), required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--phase", choices=sorted(EXECUTION_PHASES), required=True)
    parser.add_argument("--cwd", type=Path, required=True)
    parser.add_argument("--artifact-root", type=Path, required=True)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if args.command and args.command[0] == "--":
        args.command = args.command[1:]
    if not args.command:
        parser.error("a command is required after --")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    cwd = args.cwd.expanduser().resolve()
    if not cwd.is_dir():
        print(f"validation cwd does not exist: {cwd}", file=sys.stderr)
        return 2
    artifact_root = args.artifact_root.expanduser().resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)

    def artifact_path(path: Path) -> Path:
        resolved = (
            path.expanduser().resolve()
            if path.is_absolute()
            else (artifact_root / path).resolve()
        )
        try:
            resolved.relative_to(artifact_root)
        except ValueError as exc:
            raise ValueError(f"path escapes artifact root: {path}") from exc
        return resolved

    try:
        log_path = artifact_path(args.log)
        output_path = artifact_path(args.output)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    command_text = shlex.join(args.command)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        completed = subprocess.run(
            args.command,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        exit_code = completed.returncode
        command_output = completed.stdout
    except OSError as exc:
        exit_code = 127
        command_output = f"{type(exc).__name__}: {exc}\n".encode()

    header = (
        f"$ {command_text}\n"
        f"cwd={cwd}\n"
        f"target={args.target}\n"
        f"phase={args.phase}\n"
        f"exitCode={exit_code}\n"
        "--- output ---\n"
    ).encode()
    log_path.write_bytes(header + command_output)
    log_sha256 = hashlib.sha256(log_path.read_bytes()).hexdigest()

    check = {
        "id": args.id,
        "acceptanceIds": list(dict.fromkeys(args.acceptance_id)),
        "acceptanceCheckIds": list(dict.fromkeys(args.acceptance_check_id)),
        "kind": args.kind,
        "command": command_text,
        "cwd": str(cwd),
        "target": args.target,
        "executionPhase": args.phase,
        "executed": True,
        "exitCode": exit_code,
        "logPath": log_path.relative_to(artifact_root).as_posix(),
        "logSha256": log_sha256,
    }
    if args.behavior_contract_id:
        check["behaviorContractIds"] = list(
            dict.fromkeys(args.behavior_contract_id)
        )
    if args.layout_contract_id:
        check["layoutContractIds"] = list(dict.fromkeys(args.layout_contract_id))
    output_path.write_text(
        json.dumps(check, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
