#!/usr/bin/env python3
"""Run AutoTestAgent batch execution with a stable task-node contract."""
from __future__ import annotations

import argparse
import html
import json
import os
import shlex
import subprocess
import sys
from datetime import datetime
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = PROJECT_ROOT / "Platform" / "backend"
DEFAULT_AUTOTEST_DIR = PROJECT_ROOT / "SubAgents" / "AutoTestAgent-master"
RUNTIME_CONFIG_PATH = BACKEND_ROOT / "config" / "runtime.yaml"
MODEL_SECTIONS = (
    "execute_model",
    "decision_model",
    "dom_model",
    "xmind_convert_model",
    "verify_model",
    "unified_model",
)
PROMPT_TAIL_MARKERS = (
    "Memory playback:",
    "Progress file:",
    "Write a truthful JSON result to:",
)

if BACKEND_ROOT not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from tools.testcase_input import extract_case_name, parse_batch_test_cases  # noqa: E402


def _resolve_autotest_python(autotest_dir: Path) -> Path:
    candidates = []
    if sys.platform == "win32":
        candidates.extend([
            autotest_dir / ".venv" / "Scripts" / "python.exe",
            autotest_dir / "venv" / "Scripts" / "python.exe",
        ])
    candidates.extend([
        autotest_dir / ".venv" / "bin" / "python",
        autotest_dir / ".venv" / "bin" / "python3",
        autotest_dir / "venv" / "bin" / "python",
        autotest_dir / "venv" / "bin" / "python3",
    ])
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return Path(sys.executable)


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as file:
        data = yaml.safe_load(file) or {}
    return data if isinstance(data, dict) else {}

def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _load_autotest_config(config_path: str, autotest_dir: Path) -> dict[str, Any]:
    if config_path:
        return _read_yaml(Path(config_path))
    base_path = autotest_dir / "AutoTest" / "config" / "config.yaml"
    local_path = autotest_dir / "AutoTest" / "config" / "config.local.yaml"
    return _deep_merge(_read_yaml(base_path), _read_yaml(local_path))


def _model_entries(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return [entry for entry in value if isinstance(entry, dict)]
    return [value] if isinstance(value, dict) else []


def _inject_api_keys(
    config: Mapping[str, Any],
    env: dict[str, str],
    *,
    env_path: Path | None = None,
) -> list[str]:
    """Resolve declared api_key_env references into the child process only."""
    if BACKEND_ROOT not in sys.path:
        sys.path.insert(0, str(BACKEND_ROOT))
    from utils.secret_resolver import SecretResolver

    resolver = SecretResolver(env_path or PROJECT_ROOT / ".env")
    missing: list[str] = []

    for section in MODEL_SECTIONS:
        entries = _model_entries(config.get(section))
        for index, entry in enumerate(entries):
            env_name = str(entry.get("api_key_env") or "").strip()
            if not env_name:
                continue
            value = resolver.resolve(env_name)
            if value:
                env[env_name] = value
            elif section in {"execute_model", "decision_model", "verify_model"} and index == 0:
                missing.append(env_name)
    return missing


def _extract_user_context(prompt: str) -> str:
    context_lines: list[str] = []
    in_context = False
    for line in prompt.splitlines():
        if not in_context:
            if not line.startswith("User context:"):
                continue
            in_context = True
            inline_value = line.split(":", 1)[1].strip()
            if inline_value:
                context_lines.append(inline_value)
            continue
        if any(line.startswith(marker) for marker in PROMPT_TAIL_MARKERS):
            break
        context_lines.append(line)
    if not in_context:
        raise ValueError("prompt is missing User context")
    return "\n".join(context_lines).strip()


def _case_name(steps: str) -> str:
    markdown_name = extract_case_name(steps)
    if markdown_name:
        return markdown_name[:80]
    lines = [line.strip() for line in steps.splitlines() if line.strip()]
    for line in lines:
        if "用例描述：" in line:
            return line.split("用例描述：", 1)[1].strip()[:80]
    return lines[0][:80] if lines else "user-case"


def _make_testcase(steps: str, index: int) -> dict[str, Any]:
    return {
        "uuid": f"user-case-{index}",
        "case_name": _case_name(steps),
        "app_package": "",
        "ability_name": "EntryAbility",
        "setup": "",
        "test_steps": steps.strip(),
    }


def _parse_prompt(prompt: str) -> dict[str, Any]:
    context = _extract_user_context(prompt)
    lines = context.splitlines()
    device_match = next(
        (
            line.split(":", 1)[1].strip()
            for line in lines
            if line.startswith("device_sn:")
        ),
        "",
    )

    single_match = next(
        (
            index
            for index, line in enumerate(lines)
            if line.startswith("single_test_case:")
        ),
        None,
    )
    batch_start = next(
        (
            index
            for index, line in enumerate(lines)
            if line.startswith("batch_test_cases:")
        ),
        None,
    )

    cases: list[dict[str, Any]] = []
    if single_match is not None:
        end = batch_start if batch_start is not None and batch_start > single_match else len(lines)
        value = "\n".join(lines[single_match + 1 : end])
        prefix = lines[single_match].split(":", 1)[1].strip()
        steps = "\n".join(part for part in (prefix, value.strip()) if part)
        if steps.strip():
            cases.append(_make_testcase(steps, len(cases) + 1))
    if batch_start is not None:
        prefix = lines[batch_start].split(":", 1)[1].strip()
        value = "\n".join(lines[batch_start + 1 :])
        batch_content = "\n".join(part for part in (prefix, value) if part)
        for steps in parse_batch_test_cases(batch_content):
            cases.append(_make_testcase(steps, len(cases) + 1))
    if not cases:
        raise ValueError("User context does not contain single_test_case or batch_test_cases")

    playback = next(
        (
            line.split(":", 1)[1].strip().lower()
            for line in prompt.splitlines()
            if line.startswith("Memory playback:")
        ),
        "false",
    )
    return {
        "device": device_match,
        "cases": cases,
        "memory_playback": playback == "true",
    }


def _load_testcases(path: Path) -> list[dict[str, Any]]:
    content = path.read_text(encoding="utf-8-sig")
    raw_lines = [line for line in content.splitlines() if line.strip()]
    parsed: list[Any] | None = None
    if raw_lines:
        try:
            parsed = [json.loads(line) for line in raw_lines]
        except ValueError:
            parsed = None
    if parsed is not None and all(isinstance(entry, dict) for entry in parsed):
        for case in parsed:
            if not str(case.get("test_steps") or "").strip():
                raise ValueError("testcases JSONL contains a case without test_steps")
        return parsed
    if not content.strip():
        return []
    case_blocks = parse_batch_test_cases(content)
    if any(extract_case_name(block) for block in case_blocks):
        return [
            _make_testcase(block, index)
            for index, block in enumerate(case_blocks, 1)
            if extract_case_name(block)
        ]
    return [_make_testcase(content, 1)]


def _write_testcases(cases: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as file:
        for case in cases:
            file.write(json.dumps(case, ensure_ascii=False) + "\n")


def _read_summary(report_dir: Path) -> dict[str, Any]:
    summary_path = report_dir / "summary.json"
    if not summary_path.exists():
        return {}
    try:
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return summary if isinstance(summary, dict) else {}


def _has_report_missing(report_dir: Path) -> bool:
    results_path = report_dir / "task_results.jsonl"
    if not results_path.exists():
        return False
    try:
        rows = [json.loads(line) for line in results_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, ValueError):
        return False
    return any(
        row.get("report_status") == "report_missing"
        for row in rows
        if isinstance(row, dict)
    )


def _read_task_results(report_dir: Path) -> list[dict[str, Any]]:
    results_path = report_dir / "task_results.jsonl"
    if not results_path.exists():
        return []
    try:
        rows = [
            json.loads(line)
            for line in results_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    except (OSError, ValueError):
        return []
    return [row for row in rows if isinstance(row, dict)]


def _relative_report_path(row: Mapping[str, Any], report_dir: Path) -> str:
    html_path = str(row.get("html_path") or "").strip()
    if not html_path:
        return ""
    candidate = Path(html_path)
    resolved = candidate if candidate.is_absolute() else report_dir / candidate
    try:
        resolved = resolved.resolve()
        return resolved.relative_to(report_dir.resolve()).as_posix()
    except (OSError, ValueError):
        return ""


def _generate_summary_html(report_dir: Path, summary: Mapping[str, Any]) -> Path:
    """Write the batch index from AutoTest's stable JSONL result contract."""
    rows = _read_task_results(report_dir)
    if not rows:
        raise RuntimeError("AutoTest did not write readable task_results.jsonl")

    case_rows: list[str] = []
    total_duration = 0.0
    for index, row in enumerate(rows, 1):
        duration = float(row.get("duration_seconds") or 0)
        total_duration += duration
        status = str(row.get("status") or "UNKNOWN").upper()
        result_class = {
            "PASS": "status-pass",
            "FAIL": "status-fail",
        }.get(status, "status-unknown")
        result_text = {"PASS": "通过", "FAIL": "不通过"}.get(status, "未知")
        report_path = _relative_report_path(row, report_dir)
        report_link = (
            f'<a href="{html.escape(report_path)}" target="_blank" class="report-link">查看报告</a>'
            if report_path
            else '<span class="no-report">无报告</span>'
        )
        case_rows.append(
            "<tr>"
            f"<td>{index}</td>"
            f"<td>{html.escape(str(row.get('case_name') or row.get('uuid') or index))}</td>"
            f'<td><span class="status-badge {result_class}">{result_text}</span></td>'
            f"<td>{duration:.2f}s</td>"
            f"<td>{report_link}</td>"
            "</tr>"
        )

    total_cases = int(summary.get("total_cases", len(rows)))
    pass_count = int(summary.get("pass_count", sum(row.get("status") == "PASS" for row in rows)))
    fail_count = int(summary.get("fail_count", sum(row.get("status") == "FAIL" for row in rows)))
    unknown_count = int(summary.get("unknown_count", len(rows) - pass_count - fail_count))
    pass_rate = (pass_count / total_cases * 100) if total_cases else 0
    content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>批量测试执行汇总报告</title>
  <style>
    body {{ margin:0; padding:24px; background:#f5f6f8; color:#1f2937; font-family:system-ui,sans-serif; }}
    .container {{ max-width:1100px; margin:0 auto; background:#fff; padding:28px; border-radius:8px; box-shadow:0 2px 10px #00000012; }}
    h1 {{ margin:0 0 18px; padding-bottom:12px; border-bottom:2px solid #4caf50; font-size:24px; }}
    .overview {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:14px; margin:24px 0; }}
    .card {{ padding:18px; border-left:4px solid #2196f3; border-radius:6px; background:#f7f8fa; text-align:center; }}
    .card.pass {{ border-color:#4caf50; }}
    .card.fail {{ border-color:#f44336; }}
    .card.rate {{ border-color:#ff9800; }}
    .label {{ color:#6b7280; font-size:12px; }}
    .value {{ margin-top:6px; font-size:28px; font-weight:700; }}
    table {{ width:100%; border-collapse:collapse; }}
    th,td {{ padding:12px 14px; border-bottom:1px solid #e5e7eb; text-align:left; font-size:13px; }}
    th {{ background:#f7f8fa; color:#374151; }}
    .status-badge {{ display:inline-block; border-radius:999px; padding:3px 10px; color:#fff; font-size:12px; font-weight:700; }}
    .status-pass {{ background:#4caf50; }}
    .status-fail {{ background:#f44336; }}
    .status-unknown {{ background:#ff9800; }}
    .report-link {{ display:inline-block; border-radius:4px; padding:5px 10px; background:#2196f3; color:#fff; font-size:12px; text-decoration:none; }}
    .no-report {{ color:#9ca3af; font-size:12px; }}
    .meta {{ padding:12px 14px; border-radius:6px; background:#f7f8fa; color:#6b7280; font-size:13px; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>批量测试执行汇总报告</h1>
    <div class="meta">生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} · 总耗时：{total_duration:.2f}s</div>
    <div class="overview">
      <div class="card"><div class="label">总用例数</div><div class="value">{total_cases}</div></div>
      <div class="card pass"><div class="label">通过</div><div class="value">{pass_count}</div></div>
      <div class="card fail"><div class="label">不通过</div><div class="value">{fail_count}</div></div>
      <div class="card"><div class="label">未知</div><div class="value">{unknown_count}</div></div>
      <div class="card rate"><div class="label">通过率</div><div class="value">{pass_rate:.1f}%</div></div>
    </div>
    <table>
      <thead><tr><th>序号</th><th>用例名称</th><th>结果</th><th>耗时</th><th>操作</th></tr></thead>
      <tbody>{''.join(case_rows)}</tbody>
    </table>
  </div>
</body>
</html>
"""
    output = report_dir / "index.html"
    temporary = report_dir / "index.html.tmp"
    temporary.write_text(content, encoding="utf-8", newline="\n")
    temporary.replace(output)
    return output


def _finalize_batch_result(
    result: dict[str, Any],
    exit_code: int,
    summary: Mapping[str, Any],
    *,
    report_missing: bool,
    total_cases: int,
) -> int:
    result["exit_code"] = exit_code
    fail_count = int(summary.get("fail_count", 0))
    unknown_count = int(summary.get("unknown_count", 0))
    result.update(
        {
            "total_cases": int(summary.get("total_cases", total_cases)),
            "pass_count": int(summary.get("pass_count", 0)),
            "fail_count": fail_count,
            "unknown_count": unknown_count,
        }
    )
    if exit_code != 0:
        result["status"] = "failed"
        result["test_status"] = "failed"
        result["blocking_reason"] = f"AutoTest exited with code {exit_code}"
    elif not summary:
        result["exit_code"] = 1
        result["status"] = "failed"
        result["test_status"] = "failed"
        result["blocking_reason"] = "AutoTest exited successfully but did not write summary.json"
    elif report_missing:
        result["exit_code"] = 1
        result["status"] = "failed"
        result["test_status"] = "failed"
        result["blocking_reason"] = "AutoTest did not generate HTML reports for all cases"
    else:
        result["status"] = "succeeded"
        if fail_count == 0 and unknown_count == 0:
            result["test_status"] = "passed"
        elif fail_count:
            result["test_status"] = "failed"
        else:
            result["test_status"] = "unknown"
        result["blocking_reason"] = None
    return int(result["exit_code"])


def _format_command(command: list[str]) -> str:
    return shlex.join(command) if os.name != "nt" else subprocess.list2cmdline(command)


def _emit(progress_file: Any, phase: str, message: str, **fields: Any) -> None:
    event = {"type": "autotest-progress", "phase": phase, "message": message, **fields}
    progress_file.write(json.dumps(event, ensure_ascii=False) + "\n")
    progress_file.flush()


def _write_result(path: Path, result: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2)
        file.write("\n")


def _execute(args: argparse.Namespace, result: dict[str, Any], progress_file: Any) -> int:
    autotest_dir = Path(args.work_dir).resolve()
    task_dir = Path(args.task_dir).resolve()
    batch_module = autotest_dir / "AutoTest" / "batch.py"
    if not batch_module.is_file():
        raise RuntimeError(f"AutoTest.batch not found: {batch_module}")

    python = _resolve_autotest_python(autotest_dir)
    if args.testcases:
        testcase_path = Path(args.testcases).resolve()
        cases = _load_testcases(testcase_path)
        memory_playback = args.memory_playback
        requested_device = args.device
    else:
        source_path = Path(args.prompt_file or args.test_case_file).resolve()
        if not source_path.is_file():
            raise RuntimeError(f"test case source file not found: {source_path}")
        if args.prompt_file:
            parsed = _parse_prompt(source_path.read_text(encoding="utf-8-sig"))
            cases = parsed["cases"]
            memory_playback = args.memory_playback or bool(parsed["memory_playback"])
            requested_device = args.device or str(parsed["device"])
        else:
            cases = _load_testcases(source_path)
            memory_playback = args.memory_playback
            requested_device = args.device
        testcase_path = task_dir / "testcases.jsonl"
        _write_testcases(cases, testcase_path)

    result["total_cases"] = len(cases)
    result["testcases"] = str(testcase_path)
    if not cases:
        raise RuntimeError("no test cases were provided")

    runtime_config = _read_yaml(RUNTIME_CONFIG_PATH)
    tools_config = runtime_config.get("tools")
    if not isinstance(tools_config, dict):
        tools_config = {}

    if BACKEND_ROOT not in sys.path:
        sys.path.insert(0, str(BACKEND_ROOT))
    from tools.hdc import list_targets, resolve_hdc, select_device

    hdc_resolution = resolve_hdc(tools_config)
    if not hdc_resolution.path:
        raise RuntimeError(hdc_resolution.detail or "HDC executable was not found")
    hdc_path = hdc_resolution.path
    targets = list_targets(hdc_path)
    device = select_device(targets, requested_device)
    result["device"] = device
    _emit(progress_file, "device", f"Using HDC device {device}", device=device)

    env = os.environ.copy()
    env["PYTHONPATH"] = str(autotest_dir) + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env["HDC_PATH"] = str(hdc_path)
    env["PATH"] = (
        str(hdc_path.parent) + os.pathsep + str(python.parent) + os.pathsep + env.get("PATH", "")
    )

    autotest_config = _load_autotest_config(args.config, autotest_dir)
    missing_api_keys = _inject_api_keys(autotest_config, env)
    if missing_api_keys:
        raise RuntimeError(
            f"missing required API key environment values: {', '.join(missing_api_keys)}"
        )

    autotest_runtime = runtime_config.get("autotest")
    timeout_seconds = (
        autotest_runtime.get("hypium_mcp_startup_timeout_seconds", 60)
        if isinstance(autotest_runtime, dict)
        else 60
    )
    if isinstance(timeout_seconds, int) and timeout_seconds > 0:
        env["HYPIUM_MCP_STARTUP_TIMEOUT_SECONDS"] = str(timeout_seconds)

    task_dir.mkdir(parents=True, exist_ok=True)
    command = [
        str(python),
        "-m",
        "AutoTest.batch",
        "--task-dir",
        str(task_dir),
        "--testcases",
        str(testcase_path),
        "--category",
        args.category,
        "--work-dir",
        str(autotest_dir),
        "--device",
        device,
    ]
    if args.config:
        command.extend(["--config", args.config])
    if memory_playback:
        command.append("--playback")

    result["command"] = _format_command(command)
    result["report_dir"] = str(task_dir)
    _emit(
        progress_file,
        "execution",
        "Starting AutoTest batch execution",
        total_cases=len(cases),
        command=result["command"],
    )

    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        cwd=str(autotest_dir),
        env=env,
    )
    assert process.stdout is not None
    for raw_line in iter(process.stdout.readline, b""):
        progress_file.write(raw_line.decode("utf-8", errors="replace"))
        progress_file.flush()
    exit_code = process.wait()

    summary = _read_summary(task_dir)
    summary_html = _generate_summary_html(task_dir, summary)
    result["summary_html"] = str(summary_html)
    _emit(
        progress_file,
        "report",
        f"Batch summary HTML generated: {summary_html}",
        summary_html=result["summary_html"],
    )
    exit_code = _finalize_batch_result(
        result,
        exit_code,
        summary,
        report_missing=_has_report_missing(task_dir),
        total_cases=len(cases),
    )
    _emit(
        progress_file,
        "complete",
        f"AutoTest batch finished with status {result['status']}",
        exit_code=result["exit_code"],
        status=result["status"],
    )
    return int(result["exit_code"])


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run AutoTest batch execution with progress and result contracts."
    )
    parser.add_argument("--task-dir", required=True, help="Directory for AutoTest reports")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--prompt-file", help="Workflow node prompt.md to parse")
    source.add_argument("--test-case-file", help="Raw test case or testcases JSONL file")
    source.add_argument("--testcases", help="Existing testcases JSONL file")
    parser.add_argument("--work-dir", default=str(DEFAULT_AUTOTEST_DIR))
    parser.add_argument("--category", default="intent-test")
    parser.add_argument("--device", default="", help="HDC device serial number")
    parser.add_argument("--config", default="", help="AutoTest config override file")
    parser.add_argument("--memory-playback", action="store_true")
    review_group = parser.add_mutually_exclusive_group()
    review_group.add_argument(
        "--disable-result-review",
        dest="result_review",
        action="store_false",
        help="Disable AutoTest result review (owned by a separate node)",
    )
    review_group.add_argument(
        "--enable-result-review",
        dest="result_review",
        action="store_true",
        help="Enable AutoTest result review (default)",
    )
    parser.set_defaults(result_review=True)
    parser.add_argument("--progress-file", required=True)
    parser.add_argument("--result", required=True)
    args = parser.parse_args()

    progress_path = Path(args.progress_file).resolve()
    result_path = Path(args.result).resolve()
    progress_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {
        "exit_code": 2,
        "status": "blocked",
        "test_status": "unknown",
        "device": "",
        "command": "",
        "total_cases": 0,
        "pass_count": 0,
        "fail_count": 0,
        "unknown_count": 0,
        "report_dir": "",
        "progress_file": str(progress_path),
        "blocking_reason": "wrapper did not run",
    }

    try:
        with progress_path.open("w", encoding="utf-8") as progress_file:
            _emit(progress_file, "setup", "Preparing AutoTest batch execution")
            exit_code = _execute(args, result, progress_file)
    except Exception as exc:  # noqa: BLE001 - the wrapper must report all setup failures
        result["exit_code"] = 2
        result["status"] = "blocked"
        result["blocking_reason"] = str(exc)
        try:
            with progress_path.open("a", encoding="utf-8") as progress_file:
                _emit(progress_file, "error", str(exc), status="blocked")
        except OSError:
            pass
        exit_code = 2
    finally:
        _write_result(result_path, result)

    return exit_code


def _read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


if __name__ == "__main__":
    sys.exit(main())
