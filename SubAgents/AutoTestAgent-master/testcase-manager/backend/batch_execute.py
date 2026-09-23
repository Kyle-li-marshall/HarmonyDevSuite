#!/usr/bin/env python3
"""Run AutoTest batch cases and update testcase-manager records."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from AutoTest.batch import execute_batch

UTF_8 = "utf-8"


def _read_json(path: Path) -> Any:
    content = path.read_text(encoding=UTF_8)
    if content.startswith("\ufeff"):
        content = content[1:]
    return json.loads(content)


def _read_testcases(testset_root: str, category: str) -> list[dict[str, Any]]:
    path = Path(testset_root) / f"{category}.json"
    if not path.exists():
        print(f"未找到原始用例文件: {path}")
        return []
    data = _read_json(path)
    return data if isinstance(data, list) else []


def update_original_testcase(testset_root: str, category: str, uuid: str, status: str) -> bool:
    """Update the managed testcase's auto_result field."""
    path = Path(testset_root) / f"{category}.json"
    testcases = _read_testcases(testset_root, category)
    updated = False
    for testcase in testcases:
        if testcase.get("uuid") == uuid:
            testcase["auto_result"] = status
            for field in ("report_dir", "start_time", "end_time", "duration_seconds", "total_tokens"):
                testcase.pop(field, None)
            updated = True
            break
    if not updated:
        return False
    path.write_text(json.dumps(testcases, ensure_ascii=False, indent=2) + "\n", encoding=UTF_8)
    print(f"已更新用例: {uuid} -> {status}")
    return True


def _load_reports(testset_root: Path, category: str) -> dict[str, dict[str, Any]]:
    reports_file = testset_root / f"{category}_reports.json"
    if not reports_file.exists():
        return {}
    data = _read_json(reports_file)
    if isinstance(data, dict):
        return data
    return {item["uuid"]: item for item in data if isinstance(item, dict) and item.get("uuid")}


def update_reports_file(
    testset_root: str,
    category: str,
    result: dict[str, Any],
    project_root: Path,
) -> bool:
    """Persist testcase-manager's report metadata."""
    uuid = str(result.get("uuid", ""))
    if not uuid:
        return False

    report_path = Path(str(result.get("report_dir", "")))
    try:
        relative_report_dir = report_path.resolve().relative_to(project_root).as_posix()
    except ValueError:
        relative_report_dir = report_path.as_posix()

    root = Path(testset_root)
    reports = _load_reports(root, category)
    reports[uuid] = {
        "uuid": uuid,
        "report_dir": relative_report_dir,
        "case_dir": result.get("case_dir", ""),
        "html_path": result.get("html_path", ""),
        "report_status": result.get("report_status", ""),
        "status": result.get("status", "UNKNOWN"),
        "start_time": result.get("start_time", ""),
        "end_time": result.get("end_time", ""),
        "duration_seconds": result.get("duration_seconds", 0),
        "total_tokens": result.get("total_tokens", 0),
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    reports_file = root / f"{category}_reports.json"
    reports_file.write_text(
        json.dumps(list(reports.values()), ensure_ascii=False, indent=2) + "\n",
        encoding=UTF_8,
    )
    print(f"已更新报告记录: {uuid}")
    return True


def _update_manager(
    testset_root: str,
    category: str,
    result: dict[str, Any],
    project_root: Path,
) -> None:
    uuid = str(result.get("uuid", ""))
    if not testset_root or not uuid:
        return
    if not update_original_testcase(testset_root, category, uuid, str(result.get("status", "UNKNOWN"))):
        print(f"[ERROR] 用例更新失败: {uuid}")
    if not update_reports_file(testset_root, category, result, project_root):
        print(f"[ERROR] reports 更新失败: {uuid}")


def run(
    task_dir: str,
    testcases: str,
    category: str,
    work_dir: str,
    testset_root: str,
) -> dict[str, Any]:
    """Execute cases with the backend entry, then perform front-office updates."""
    project_root = Path(work_dir).resolve().parent
    execute_batch(
        task_dir=task_dir,
        testcases=testcases,
        category=category,
        work_dir=work_dir,
        on_result=lambda result: _update_manager(testset_root, category, result, project_root),
    )
    result_file = Path(task_dir) / "task_results.jsonl"
    if not result_file.exists():
        return {}
    return {"result_file": str(result_file)}


def main() -> int:
    parser = argparse.ArgumentParser(description="批量执行测试用例并同步管理器状态")
    parser.add_argument("--task-dir", required=True)
    parser.add_argument("--testcases", required=True)
    parser.add_argument("--category", required=True)
    parser.add_argument("--work-dir", required=True)
    parser.add_argument("--testset-root", default="")
    args = parser.parse_args()

    run(args.task_dir, args.testcases, args.category, args.work_dir, args.testset_root)
    if ".temp_" in args.testcases:
        Path(args.testcases).unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
