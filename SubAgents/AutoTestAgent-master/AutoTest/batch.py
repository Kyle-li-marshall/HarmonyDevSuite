"""Stable batch execution entry for the AutoTest backend."""

from __future__ import annotations

import argparse
from collections.abc import Callable
import csv
from datetime import datetime
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

UTF_8 = "utf-8"
CASE_TIMEOUT_SECONDS = 20 * 60
INVALID_FILENAME_CHARS = '/\\:*?"<>|'
RESULT_FIELDS = [
    "exec_index",
    "uuid",
    "spec",
    "case_name",
    "category",
    "test_steps",
    "app_package",
    "report_dir",
    "case_dir",
    "html_path",
    "report_status",
    "start_time",
    "end_time",
    "duration_seconds",
    "status",
    "return_code",
    "reason",
]

CaseRunner = Callable[[str, str, str], Any]


def sanitize_filename(name: str) -> str:
    """Keep case names readable while making them valid directory names."""
    normalized = "_".join(name.strip().split())
    cleaned = "".join("_" if char in INVALID_FILENAME_CHARS else char for char in normalized)
    return cleaned[:80].rstrip(" .") or "_case"


def _strip_bom(content: str) -> str:
    return content[1:] if content.startswith("\ufeff") else content


def read_testcases(path: str | Path) -> list[dict[str, Any]]:
    """Read a UTF-8 JSONL testcase file."""
    with Path(path).open(encoding=UTF_8) as file:
        return [json.loads(line) for line in _strip_bom(file.read()).splitlines() if line.strip()]


def determine_status(content: str) -> tuple[str, str]:
    """Interpret task-end content consistently with the HTML renderer."""
    if content.startswith("Error:"):
        return "FAIL", content[:200]
    if "不通过" in content:
        return "FAIL", content[:200]
    if "通过" in content:
        return "PASS", "任务结果: 通过"
    return "UNKNOWN", content[:200]


def _report_files(report_dir: Path) -> list[Path]:
    if not report_dir.is_dir():
        return []
    return [path for path in report_dir.rglob("*.json") if not path.name.startswith(("step_", "layout"))]


def read_report_metadata(report_dir: Path) -> dict[str, Any]:
    """Read status and timing metadata from the generated JSON report."""
    metadata: dict[str, Any] = {
        "total_tokens": 0,
        "start_time": "",
        "end_time": "",
        "status": "",
        "reason": "",
    }
    for report_file in _report_files(report_dir):
        try:
            data = json.loads(report_file.read_text(encoding=UTF_8))
        except (OSError, ValueError):
            continue

        total_tokens = data.get("total_tokens", {})
        if isinstance(total_tokens, dict):
            metadata["total_tokens"] = total_tokens.get("total", 0)
        elif isinstance(total_tokens, (int, float)):
            metadata["total_tokens"] = int(total_tokens)

        for field in ("start_time", "end_time"):
            value = str(data.get(field, "") or "")
            if value:
                metadata[field] = value.replace("T", " ").split(".", 1)[0]

        for event in reversed(data.get("events", [])):
            if event.get("event_type") == "task_end":
                status, reason = determine_status(str(event.get("content", "")))
                metadata["status"] = status
                metadata["reason"] = reason
                break
        if metadata["status"]:
            return metadata
    return metadata


def _status_from_html(report_dir: Path) -> tuple[str, str]:
    for html_file in sorted(report_dir.rglob("*.html")):
        if html_file.name.endswith("_optimize.html"):
            continue
        content = html_file.read_text(encoding=UTF_8, errors="replace")
        if 'status-pass">PASS' in content or ">PASS<" in content:
            return "PASS", "HTML报告显示通过"
        if 'status-fail">FAIL' in content or ">FAIL<" in content:
            return "FAIL", "HTML报告显示失败"
    return "", ""


def _status_from_log(report_dir: Path) -> tuple[str, str]:
    for log_file in sorted(report_dir.rglob("agent.log"), key=lambda path: path.stat().st_size, reverse=True):
        try:
            content = log_file.read_text(encoding=UTF_8, errors="replace")
        except OSError:
            continue
        final_match = re.search(r"Final Result:\s*(.*)", content, re.DOTALL)
        if final_match:
            status, reason = determine_status(final_match.group(1))
            if status != "UNKNOWN":
                return status, reason
        error_match = re.search(r"Error:\s*(.{1,500})", content, re.DOTALL)
        if error_match:
            return "FAIL", error_match.group(1).strip()
    return "", ""


def check_result(report_dir: Path, return_code: int) -> tuple[str, str]:
    """Determine the case result from report artifacts."""
    metadata = read_report_metadata(report_dir)
    if metadata["status"]:
        return metadata["status"], metadata["reason"]
    for checker in (_status_from_html, _status_from_log):
        status, reason = checker(report_dir)
        if status:
            return status, reason
    if return_code != 0:
        return "FAIL", f"AutoTest进程异常退出（return_code={return_code}），请查看agent.log"
    return "UNKNOWN", "无法确定执行状态"


def find_html_report(report_dir: Path) -> Path | None:
    """Return the first generated HTML report in execution order."""
    html_files = [path for path in sorted(report_dir.rglob("*.html")) if not path.name.endswith("_optimize.html")]
    return html_files[0] if html_files else None


def _default_case_runner(
    test_steps: str,
    report_dir: str,
    app_package: str,
    *,
    work_dir: Path,
    config: str,
    device: str,
    ip: str,
    port: int,
    playback: bool,
    memory_dir: str,
) -> int:
    command = [
        sys.executable,
        str(work_dir / "main.py"),
        "--task",
        test_steps,
        "--report-dir",
        report_dir,
        "--ip",
        ip,
        "--port",
        str(port),
    ]
    if device:
        command.extend(["--device", device])
    if memory_dir:
        command.extend(["--memory-dir", memory_dir])
    if playback:
        command.append("--playback")
    if config:
        command.extend(["--config", config])
    if app_package:
        command.extend(["--app-package", app_package])
    result = subprocess.run(
        command,
        cwd=str(work_dir),
        timeout=CASE_TIMEOUT_SECONDS,
        check=False,
    )
    return result.returncode


def _write_result(jsonl_file: Path, csv_file: Path, result: dict[str, Any]) -> None:
    with jsonl_file.open("a", encoding=UTF_8, newline="\n") as file:
        file.write(json.dumps(result, ensure_ascii=False) + "\n")

    with csv_file.open("a", encoding=UTF_8, newline="") as file:
        writer = csv.DictWriter(file, fieldnames=RESULT_FIELDS)
        if not csv_file.exists() or csv_file.stat().st_size == 0:
            writer.writeheader()
        writer.writerow({field: result.get(field, "") for field in RESULT_FIELDS})


def _build_case_dir(task_dir: Path, index_width: int, exec_index: int, testcase: dict[str, Any]) -> Path:
    uuid = str(testcase.get("uuid", "") or "")
    prefix = uuid or str(exec_index).zfill(index_width)
    return task_dir / sanitize_filename(prefix)


def _run_case(
    testcase: dict[str, Any],
    report_dir: Path,
    *,
    work_dir: Path,
    config: str,
    device: str,
    ip: str,
    port: int,
    playback: bool,
    memory_dir: str,
    case_runner: CaseRunner | None,
) -> tuple[int, str, str]:
    if case_runner is not None:
        returned = case_runner(
            str(testcase.get("test_steps", "")),
            str(report_dir),
            str(testcase.get("app_package", "") or ""),
        )
        return int(getattr(returned, "returncode", returned)), "", ""

    try:
        return (
            _default_case_runner(
                str(testcase.get("test_steps", "")),
                str(report_dir),
                str(testcase.get("app_package", "") or ""),
                work_dir=work_dir,
                config=config,
                device=device,
                ip=ip,
                port=port,
                playback=playback,
                memory_dir=memory_dir,
            ),
            "",
            "",
        )
    except subprocess.TimeoutExpired:
        return -1, "FAIL", f"执行超时（超过{CASE_TIMEOUT_SECONDS}秒）"


def _execute_one(
    testcase: dict[str, Any],
    exec_index: int,
    total_cases: int,
    index_width: int,
    task_dir: Path,
    category: str,
    *,
    work_dir: Path,
    config: str,
    device: str,
    ip: str,
    port: int,
    playback: bool,
    memory_dir: str,
    case_runner: CaseRunner | None,
) -> dict[str, Any]:
    report_dir = _build_case_dir(task_dir, index_width, exec_index, testcase)
    if report_dir.exists():
        shutil.rmtree(report_dir)
    report_dir.mkdir(parents=True)

    case_name = str(testcase.get("case_name", "") or "")
    print(f"\n[{category}][{str(exec_index).zfill(index_width)}/{total_cases}] 执行: {case_name}", flush=True)
    start = datetime.now()
    return_code, forced_status, forced_reason = _run_case(
        testcase,
        report_dir,
        work_dir=work_dir,
        config=config,
        device=device,
        ip=ip,
        port=port,
        playback=playback,
        memory_dir=memory_dir,
        case_runner=case_runner,
    )
    if forced_status:
        status, reason = forced_status, forced_reason
    else:
        status, reason = check_result(report_dir, return_code)

    html_file = find_html_report(report_dir)
    report_status = "generated" if html_file else "report_missing"
    if not html_file and status == "PASS":
        status, reason = "FAIL", "报告缺失：AutoTest未生成HTML报告"
    elif not html_file and "报告" not in reason:
        reason = f"{reason}；报告缺失（report_missing）" if reason else "报告缺失（report_missing）"

    end = datetime.now()
    return {
        "exec_index": exec_index,
        "uuid": str(testcase.get("uuid", "") or ""),
        "spec": str(testcase.get("spec", "") or ""),
        "case_name": case_name,
        "category": category,
        "test_steps": str(testcase.get("test_steps", "") or ""),
        "app_package": str(testcase.get("app_package", "") or ""),
        "report_dir": report_dir.as_posix(),
        "case_dir": report_dir.relative_to(task_dir).as_posix(),
        "html_path": html_file.relative_to(task_dir).as_posix() if html_file else "",
        "report_status": report_status,
        "start_time": start.strftime("%Y-%m-%d %H:%M:%S"),
        "end_time": end.strftime("%Y-%m-%d %H:%M:%S"),
        "duration_seconds": round((end - start).total_seconds(), 2),
        "status": status,
        "return_code": return_code,
        "reason": reason,
    }


def _write_summary(task_dir: Path, category: str, results: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(results)
    if not total:
        return {}
    passed = sum(result["status"] == "PASS" for result in results)
    failed = sum(result["status"] == "FAIL" for result in results)
    unknown = total - passed - failed
    durations = [float(result["duration_seconds"]) for result in results]
    summary = {
        "total_cases": total,
        "pass_count": passed,
        "fail_count": failed,
        "unknown_count": unknown,
        "pass_rate": f"{passed / total * 100:.2f}%",
        "avg_duration": round(sum(durations) / total, 2),
        "max_duration": round(max(durations), 2),
        "min_duration": round(min(durations), 2),
        "category": category,
        "start_time": results[0]["start_time"],
        "end_time": results[-1]["end_time"],
        "task_dir": task_dir.as_posix(),
    }
    (task_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=4) + "\n",
        encoding=UTF_8,
    )
    return summary


def execute_batch(
    task_dir: str,
    testcases: str,
    category: str,
    work_dir: str = "",
    *,
    config: str = "",
    device: str = "",
    ip: str = "127.0.0.1",
    port: int = 8710,
    playback: bool = False,
    memory_dir: str = "",
    on_result: Callable[[dict[str, Any]], None] | None = None,
    case_runner: CaseRunner | None = None,
) -> dict[str, Any]:
    """Execute JSONL cases and persist stable result contracts."""
    resolved_task_dir = Path(task_dir).resolve()
    resolved_task_dir.mkdir(parents=True, exist_ok=True)
    resolved_work_dir = Path(work_dir).resolve() if work_dir else Path(__file__).resolve().parent.parent

    test_case_list = read_testcases(testcases)
    if not test_case_list:
        print("测试集无用例，退出执行", flush=True)
        return {}

    jsonl_file = resolved_task_dir / "task_results.jsonl"
    csv_file = resolved_task_dir / "task_results.csv"
    jsonl_file.write_text("", encoding=UTF_8)
    csv_file.write_text("", encoding=UTF_8)

    results: list[dict[str, Any]] = []
    index_width = len(str(len(test_case_list)))
    print(f"总共需要执行 {len(test_case_list)} 个测试用例", flush=True)
    for exec_index, testcase in enumerate(test_case_list, 1):
        result = _execute_one(
            testcase,
            exec_index,
            len(test_case_list),
            index_width,
            resolved_task_dir,
            category,
            work_dir=resolved_work_dir,
            config=config,
            device=device,
            ip=ip,
            port=port,
            playback=playback,
            memory_dir=memory_dir,
            case_runner=case_runner,
        )
        _write_result(jsonl_file, csv_file, result)
        results.append(result)
        if on_result:
            on_result(result)
        icon = "✓" if result["status"] == "PASS" else "✗" if result["status"] == "FAIL" else "?"
        print(f"结果: {icon} {result['status']} | 耗时: {result['duration_seconds']:.2f}秒", flush=True)
        print(f"报告: {result['report_dir']}", flush=True)

    summary = _write_summary(resolved_task_dir, category, results)
    print(f"执行完成：PASS {summary['pass_count']} / FAIL {summary['fail_count']} / UNKNOWN {summary['unknown_count']}")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="批量执行测试用例")
    parser.add_argument("--task-dir", required=True)
    parser.add_argument("--testcases", required=True)
    parser.add_argument("--category", required=True)
    parser.add_argument("--work-dir", default="")
    parser.add_argument("--config", default="")
    parser.add_argument("--device", default="")
    parser.add_argument("--ip", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8710)
    parser.add_argument("--playback", action="store_true")
    parser.add_argument("--memory-dir", default="")
    args = parser.parse_args()

    execute_batch(
        args.task_dir,
        args.testcases,
        args.category,
        args.work_dir,
        config=args.config,
        device=args.device,
        ip=args.ip,
        port=args.port,
        playback=args.playback,
        memory_dir=args.memory_dir,
    )
    if ".temp_" in args.testcases:
        Path(args.testcases).unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
