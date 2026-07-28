#!/usr/bin/env python3
"""Prepare a logic-coder eval fixture in a writable workdir."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path


RANGE_START = "// LOGIC_CODER_RANGE_START"
RANGE_END = "// LOGIC_CODER_RANGE_END"


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def find_marked_range(path: Path) -> tuple[int, int]:
    start = None
    end = None
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if RANGE_START in line:
            start = lineno + 1
        if RANGE_END in line:
            end = lineno - 1
            break
    if start is None or end is None or end < start:
        raise SystemExit(f"cannot find valid range markers in {path}")
    return start, end


def copy_case(case_dir: Path, workdir: Path) -> None:
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True)
    for child in case_dir.iterdir():
        if child.name in {"plan.template.md", "expected.md"}:
            continue
        target = workdir / child.name
        if child.is_dir():
            shutil.copytree(child, target)
        else:
            shutil.copy2(child, target)


def render_plan(template: Path, output: Path, values: dict[str, str]) -> None:
    text = template.read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    output.write_text(text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare a logic-coder eval case.")
    parser.add_argument("--case", default="simple-method", help="Eval case name.")
    parser.add_argument("--workdir", required=True, help="Writable output directory.")
    parser.add_argument(
        "--x2cj-path",
        default="/home/yatoyiki/x2cj-skills",
        help="Path to x2cj-skills main branch checkout.",
    )
    parser.add_argument(
        "--provider",
        default="context7",
        choices=["context7", "x2cj_local"],
        help="Rule evidence provider to place in the generated request.",
    )
    parser.add_argument(
        "--context7-library-id",
        default="",
        help="Context7 library ID, for example /org/project or /docs/name.",
    )
    args = parser.parse_args()

    root = repo_root()
    case_dir = root / "agents" / "logic-coder" / "evals" / args.case
    if not case_dir.is_dir():
        raise SystemExit(f"unknown eval case: {args.case}")

    workdir = Path(args.workdir).expanduser().resolve()
    copy_case(case_dir, workdir)

    output_dir = workdir / "output"
    output_dir.mkdir(parents=True, exist_ok=True)

    java_file = workdir / "source-java" / "src" / "main" / "java" / "com" / "example" / "ScoreFormatter.java"
    cj_file = workdir / "cangjie-project" / "src" / "main.cj"
    start, end = find_marked_range(java_file)

    values = {
        "JAVA_FILE": str(java_file),
        "JAVA_RANGE_START": str(start),
        "JAVA_RANGE_END": str(end),
        "CJ_FILE": str(cj_file),
        "CANGJIE_PROJECT_DIR": str(workdir / "cangjie-project"),
        "OUTPUT_PATH": str(output_dir),
        "X2CJ_PATH": str(Path(args.x2cj_path).expanduser().resolve()),
        "PROVIDER": args.provider,
        "CONTEXT7_LIBRARY_ID": args.context7_library_id,
    }
    render_plan(case_dir / "plan.template.md", output_dir / "plan.md", values)

    request = {
        "stage": "coder",
        "focus_point": "translate ScoreFormatter.labelsAtLeast",
        "task_excerpt": "Implement the Cangjie stub using the Java method behavior from the marked source range.",
        "java_file": values["JAVA_FILE"],
        "java_range": [start, end],
        "target_cj_file": values["CJ_FILE"],
        "target_symbol": "ScoreFormatter.labelsAtLeast(scores: ArrayList<?Int64>, minScore: Int64): ArrayList<String>",
        "provider": args.provider,
        # Hosted Context7 requires one narrow capability query; never embed the
        # Java excerpt. Harmless for the x2cj_local provider (it uses java_range).
        "context7_query": "ohos kit Cangjie ArrayList iterate filter and string format",
        "project_evidence": "Target function is a stub in src/main.cj; Java source range is marked in ScoreFormatter.java.",
        "extra_constraints": [
            "Do not edit files outside the target Cangjie file.",
            "Do not add mocks or helper declarations.",
            "Preserve null filtering and input order.",
        ],
    }
    if args.provider == "context7" and args.context7_library_id:
        request["context7_library_id"] = args.context7_library_id
    if args.provider == "x2cj_local":
        request["x2cj_path"] = values["X2CJ_PATH"]
    (output_dir / "cangjie-context-request.json").write_text(
        json.dumps(request, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(output_dir / "plan.md")
    print(output_dir / "cangjie-context-request.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
