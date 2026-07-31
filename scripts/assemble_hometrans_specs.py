#!/usr/bin/env python3
"""Assemble HomeTrans per-requirement Markdown specs into one stable bundle."""
from __future__ import annotations

import argparse
from pathlib import Path


def _inside_task(task_dir: Path, requested: Path) -> Path:
    resolved = (
        requested.resolve()
        if requested.is_absolute()
        else (task_dir / requested).resolve()
    )
    resolved.relative_to(task_dir)
    return resolved


def assemble(spec_dir: Path, output: Path) -> int:
    sources = [
        path
        for path in sorted(spec_dir.glob("*.md"), key=lambda item: item.name.casefold())
        if path.resolve() != output
    ]
    if not sources:
        raise ValueError(f"no HomeTrans Markdown specs found in {spec_dir}")
    sections = ["# HomeTrans Migration SPEC Bundle\n"]
    for source in sources:
        text = source.read_text(encoding="utf-8").strip()
        if not text:
            raise ValueError(f"HomeTrans spec is empty: {source}")
        sections.extend(
            [
                f"<!-- source: {source.name} -->\n",
                text + "\n",
            ]
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text("\n".join(sections), encoding="utf-8")
    temporary.replace(output)
    return len(sources)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-dir", required=True, type=Path)
    parser.add_argument("--spec-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    task_dir = args.task_dir.expanduser().resolve()
    spec_dir = _inside_task(task_dir, args.spec_dir.expanduser())
    output = _inside_task(task_dir, args.output.expanduser())
    if not spec_dir.is_dir():
        raise ValueError(f"HomeTrans spec directory not found: {spec_dir}")
    count = assemble(spec_dir, output)
    print(f"assembled {count} HomeTrans specs into {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
