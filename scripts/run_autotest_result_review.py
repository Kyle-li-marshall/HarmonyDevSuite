#!/usr/bin/env python3
"""Run the merged AutoTest result reviewer as a workflow command node.

The reviewer owns the per-case analysis and evidence generation.  This file is
only the stable workflow boundary: it validates task-local inputs, invokes the
checked-in ``AutoTest.result_reviewer`` implementation, and writes the node
result using paths relative to the task directory.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Callable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
AUTOTEST_ROOT = PROJECT_ROOT / "SubAgents" / "AutoTestAgent-master"
if str(AUTOTEST_ROOT) not in sys.path:
    sys.path.insert(0, str(AUTOTEST_ROOT))

from AutoTest.result_reviewer import review_batch  # noqa: E402


def _resolve_task_path(task_dir: Path, requested: str | Path) -> Path:
    root = task_dir.expanduser().resolve()
    path = Path(requested).expanduser()
    if not path.is_absolute():
        path = root / path
    path = path.resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"path escapes task directory: {path}") from exc
    return path


def _load_json_object(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} must be a valid JSON object: {path}") from exc
    if not isinstance(value, Mapping):
        raise ValueError(f"{label} must be a JSON object: {path}")
    return dict(value)


def _relative_task_path(path: Path, task_dir: Path) -> str:
    return path.resolve().relative_to(task_dir.resolve()).as_posix()


def _count_cases(summary: Mapping[str, Any]) -> tuple[int, int, int, int]:
    cases = summary.get("cases")
    cases = cases if isinstance(cases, list) else []
    total = len(cases)
    passed = sum(
        1
        for case in cases
        if isinstance(case, Mapping) and case.get("original_status") == "PASS"
    )
    failed = sum(
        1
        for case in cases
        if isinstance(case, Mapping) and case.get("original_status") == "FAIL"
    )
    unknown = sum(
        1
        for case in cases
        if isinstance(case, Mapping) and case.get("original_status") == "UNKNOWN"
    )
    return (
        int(summary.get("total_cases", total) or total),
        int(summary.get("original_pass_count", passed) or passed),
        int(summary.get("original_fail_count", failed) or failed),
        int(summary.get("original_unknown_count", unknown) or unknown),
    )


def _build_node_result(
    summary: Mapping[str, Any],
    *,
    task_dir: Path,
    report_root: Path,
    case_exec_result: Path,
    enabled: bool,
) -> dict[str, Any]:
    total, passed, failed, unknown = _count_cases(summary)
    review_status = str(summary.get("review_status") or "failed")
    if not enabled:
        review_status = "disabled"
    return {
        "status": review_status,
        "summary": (
            "结果审查已关闭"
            if not enabled
            else f"结果审查完成：共审查 {total} 个用例，失败审查 {summary.get('failed_cases', 0)} 个"
        ),
        "review_mode": "full_review" if enabled else "disabled",
        "review_status": review_status,
        "total_cases": total,
        "pass_count": passed,
        "fail_count": failed,
        "unknown_count": unknown,
        "case_exec_result_path": _relative_task_path(case_exec_result, task_dir),
        "report_dir": _relative_task_path(report_root, task_dir),
        "review_summary_path": (
            _relative_task_path(report_root / "review" / "review-summary.json", task_dir)
            if enabled
            else None
        ),
        "review_report_path": (
            _relative_task_path(
                report_root / "review" / "test-result-review-report.md", task_dir
            )
            if enabled
            else None
        ),
        "review_status_path": (
            _relative_task_path(report_root / "review" / "review-status.json", task_dir)
            if enabled
            else None
        ),
        "cases": list(summary.get("cases") or []) if enabled else [],
    }


def _write_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(dict(value), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(path)


def run_result_review(
    *,
    report_root: str | Path,
    output_path: str | Path,
    case_exec_result: str | Path | None = None,
    task_dir: str | Path | None = None,
    enabled: bool = True,
    config: str = "",
    on_started: Callable[[], None] | None = None,
) -> dict[str, Any]:
    """Review the case-execution report and write the attribution node result."""
    output_candidate = Path(output_path).expanduser()
    inferred_task_dir = (
        Path(task_dir).expanduser()
        if task_dir is not None
        else output_candidate.parent.parent.parent.parent
    )
    root = inferred_task_dir.resolve()
    try:
        report_path = _resolve_task_path(root, report_root)
    except ValueError as exc:
        raise ValueError(f"report directory is invalid: {exc}") from exc
    result_path = _resolve_task_path(root, output_candidate)
    if not report_path.is_dir():
        raise ValueError(f"report directory does not exist: {report_path}")
    raw_results_path = report_path / "task_results.jsonl"
    if not raw_results_path.is_file():
        raise ValueError(f"AutoTest raw results not found: {raw_results_path}")

    case_result_path = (
        _resolve_task_path(root, case_exec_result)
        if case_exec_result is not None
        else None
    )
    if case_result_path is not None:
        _load_json_object(case_result_path, "case-exec result")
    else:
        case_result_path = result_path

    if on_started is not None:
        on_started()
    summary = review_batch.review_results(
        report_path,
        enabled=bool(enabled),
        config=config,
    )
    if not isinstance(summary, Mapping):
        raise ValueError("result reviewer returned a non-object summary")
    if enabled:
        missing = [
            path
            for path in (
                report_path / "review" / "review-status.json",
                report_path / "review" / "review-summary.json",
                report_path / "review" / "test-result-review-report.md",
            )
            if not path.is_file()
        ]
        if missing:
            raise ValueError(
                "result reviewer did not produce required artifacts: "
                + ", ".join(str(path) for path in missing)
            )
    result = _build_node_result(
        summary,
        task_dir=root,
        report_root=report_path,
        case_exec_result=case_result_path,
        enabled=bool(enabled),
    )
    _write_json(result_path, result)
    return result


def _parse_bool(value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise argparse.ArgumentTypeError(f"invalid boolean value: {value}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the merged AutoTest result reviewer")
    parser.add_argument("--task-dir", required=True, type=Path)
    parser.add_argument("--report-dir", required=True, type=Path)
    parser.add_argument("--case-exec-result", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--enabled", type=_parse_bool, default=True)
    parser.add_argument("--config", default="")
    args = parser.parse_args()

    def announce_started() -> None:
        print(
            "[INFO] Intelligent attribution: invoking merged "
            "AutoTest.result_reviewer",
            flush=True,
        )
        print(
            "[INFO] Intelligent attribution: reviewing AutoTest raw results",
            flush=True,
        )

    try:
        result = run_result_review(
            report_root=args.report_dir,
            output_path=args.output,
            case_exec_result=args.case_exec_result,
            task_dir=args.task_dir,
            enabled=args.enabled,
            config=args.config,
            on_started=announce_started,
        )
    except (OSError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr, flush=True)
        return 1
    print(
        f"[INFO] Result review {result['review_status']}: "
        f"{result['total_cases']} cases",
        flush=True,
    )
    print(f"[INFO] Result written to {args.output}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
