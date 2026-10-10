#!/usr/bin/env python3
"""Materialize declarative E2E task inputs for AutoTestAgent.

The workflow owns the output locations, while this small command only converts
the task's existing test-case fields (or an optional input file) to the JSONL
contract consumed by ``SubAgents/AutoTestAgent-master/batch.py``.
"""
from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any


def _case_name(steps: str) -> str:
    compact = " ".join(steps.strip().split())
    return compact[:30] + ("..." if len(compact) > 30 else "")


def _steps(value: Any) -> str:
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return "，".join(str(item) for item in value)
    return str(value or "").strip()


def _items_from_data(data: Any) -> list[Any]:
    if isinstance(data, list):
        return data
    if not isinstance(data, Mapping):
        return [data] if data not in (None, "") else []
    items: list[Any] = []
    found_list = False
    for key in (
        "test_cases",
        "testCases",
        "cases",
        "independent_intents",
        "independentIntents",
        "dependent_intents",
        "dependentIntents",
        "intents",
        "test_intents",
        "testIntents",
    ):
        value = data.get(key)
        if isinstance(value, list):
            items.extend(value)
            found_list = True
    if found_list:
        return items
    return [data]


def _normalize_case(raw: Any, index: int) -> dict[str, Any] | None:
    if isinstance(raw, Mapping):
        case = dict(raw)
        steps = _steps(
            case.get("test_steps")
            or case.get("testSteps")
            or case.get("steps")
            or case.get("description")
            or case.get("task")
        )
        if not steps:
            return None
        uuid = str(
            case.get("uuid")
            or case.get("id")
            or case.get("intent_id")
            or case.get("test_id")
            or f"user-case-{index}"
        )
        case_name = str(
            case.get("case_name")
            or case.get("caseName")
            or case.get("title")
            or case.get("name")
            or _case_name(steps)
        )
        case["uuid"] = uuid
        case["case_name"] = case_name
        case["test_steps"] = steps
        return case

    steps = _steps(raw)
    if not steps:
        return None
    return {
        "uuid": f"user-case-{index}",
        "case_name": _case_name(steps),
        "setup": "",
        "test_steps": steps,
    }


def _load_case_source(value: Any, task_dir: Path) -> Any:
    if not isinstance(value, str) or not value.strip():
        return value
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = task_dir / candidate
    if candidate.is_file():
        text = candidate.read_text(encoding="utf-8-sig")
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return [json.loads(line) for line in text.splitlines() if line.strip()]
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


def build_test_cases(task_data: Mapping[str, Any], task_dir: str | Path | None = None) -> list[dict[str, Any]]:
    """Build the JSONL case objects without changing raw task fields."""
    root = Path(task_dir or ".").expanduser().resolve()
    workflow_inputs = task_data.get("workflow_inputs")
    workflow_inputs = workflow_inputs if isinstance(workflow_inputs, Mapping) else {}
    explicit = workflow_inputs.get("test_cases")
    if explicit in (None, ""):
        explicit = workflow_inputs.get("test_cases_path")

    if explicit not in (None, ""):
        items = _items_from_data(_load_case_source(explicit, root))
    else:
        items = []
        single = task_data.get("single_test_case")
        if isinstance(single, str) and single.strip():
            items.append(single.strip())
        batch = task_data.get("batch_test_cases")
        if isinstance(batch, str):
            items.extend(line.strip() for line in batch.splitlines() if line.strip())

    result: list[dict[str, Any]] = []
    for index, raw in enumerate(items, 1):
        case = _normalize_case(raw, index)
        if case is not None:
            result.append(case)
    return result


def _safe_task_path(task_dir: Path, requested: str | Path) -> Path:
    root = task_dir.expanduser().resolve()
    path = Path(requested).expanduser()
    if not path.is_absolute():
        path = root / path
    path = path.resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"output path escapes task directory: {path}") from exc
    return path


def prepare_task_inputs(
    task_dir: str | Path,
    output_path: str | Path,
    reports_dir: str | Path,
    task_data: Mapping[str, Any] | None = None,
) -> dict[str, int]:
    root = Path(task_dir).expanduser().resolve()
    payload = task_data
    if payload is None:
        task_file = root / "task.json"
        payload = json.loads(task_file.read_text(encoding="utf-8"))
    cases = build_test_cases(payload, root)
    if not cases:
        raise ValueError("No test cases provided")

    output = _safe_task_path(root, output_path)
    reports = _safe_task_path(root, reports_dir)
    output.parent.mkdir(parents=True, exist_ok=True)
    reports.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(
        "".join(json.dumps(case, ensure_ascii=False) + "\n" for case in cases),
        encoding="utf-8",
    )
    temporary.replace(output)
    return {"total": len(cases)}


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare AutoTestAgent JSONL inputs")
    parser.add_argument("--task-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--reports-dir", required=True, type=Path)
    args = parser.parse_args()
    try:
        stats = prepare_task_inputs(args.task_dir, args.output, args.reports_dir)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"[ERROR] {exc}", flush=True)
        return 1
    print(f"[INFO] Prepared {stats['total']} test cases", flush=True)
    print(f"[INFO] Testcases: {args.output}", flush=True)
    print(f"[INFO] Reports: {args.reports_dir}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
