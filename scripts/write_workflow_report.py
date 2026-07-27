#!/usr/bin/env python3
"""Write a deterministic, workflow-agnostic summary of declared node outputs."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


def build_report(task_dir: Path, current_node_id: str) -> dict:
    node_root = task_dir / "nodes"
    artifacts = []
    for path in sorted(node_root.glob("*/outputs/*")):
        if not path.is_file() or path.parent.parent.name == current_node_id:
            continue
        try:
            relative = path.relative_to(task_dir)
        except ValueError:
            continue
        entry = {
            "nodeId": path.parent.parent.name,
            "name": path.name,
            "path": relative.as_posix(),
            "size": path.stat().st_size,
        }
        if path.suffix.lower() == ".json":
            try:
                value = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                entry["jsonValid"] = False
            else:
                entry["jsonValid"] = True
                if isinstance(value, dict):
                    entry["keys"] = sorted(map(str, value.keys()))
        artifacts.append(entry)
    return {
        "schemaVersion": 1,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "taskId": task_dir.name,
        "nodeId": current_node_id,
        "artifacts": artifacts,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-dir", required=True, type=Path)
    parser.add_argument("--node-id", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    task_dir = args.task_dir.expanduser().resolve()
    requested_output = args.output.expanduser()
    output = (
        requested_output.resolve()
        if requested_output.is_absolute()
        else (task_dir / requested_output).resolve()
    )
    output.relative_to(task_dir)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(
        json.dumps(
            build_report(task_dir, args.node_id),
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    temporary.replace(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
