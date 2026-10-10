from __future__ import annotations
import json
from pathlib import Path

from src.evidence.event_stream_parser import find_event_stream
from src.core.schemas import CaseInput


def read_case_input(report_dir: str | Path) -> CaseInput:
    report_path = Path(report_dir).resolve()
    json_path = find_event_stream(report_path)
    with json_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    uuid = data.get("test_case", "") or report_path.name
    spec = data.get("task", "")
    status = _extract_status(data)
    reason = _extract_reason(data)
    events = data.get("events", [])
    duration = _compute_duration_seconds(
        data.get("start_time", ""), data.get("end_time", "")
    )

    return CaseInput(
        uuid=uuid,
        spec=spec,
        case_name=report_path.name,
        local_case_dir=str(report_path),
        status=status,
        duration_seconds=duration,
        reason=reason,
        events=events,
    )


_STATUS_ALIASES = {
    "pass": "PASS", "passed": "PASS",
    "fail": "FAIL", "failed": "FAIL",
    "unknown": "UNKNOWN", "skip": "UNKNOWN", "skipped": "UNKNOWN",
}


def _normalize_status(raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    return _STATUS_ALIASES.get(raw.strip().lower())


def _extract_status(data: dict) -> str:
    top = _normalize_status(data.get("status"))
    if top:
        return top
    return _extract_status_and_result(data.get("events", []))


def _extract_reason(data: dict) -> str:
    for key in ("task_result", "result_text"):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            return val
    return ""


def _extract_status_and_result(events: list[dict]) -> str:
    for ev in events:
        if ev.get("event_type") != "task_end":
            continue
        status = str(ev.get("status", "")).lower()
        if status in ("pass", "passed"):
            return "PASS"
        if status in ("fail", "failed"):
            return "FAIL"
        content = str(ev.get("content", ""))
        if "通过" in content and "不通过" not in content:
            return "PASS"
        if "不通过" in content or "失败" in content or "fail" in content.lower():
            return "FAIL"
        if "skip" in content.lower() or "unknown" in content.lower():
            return "UNKNOWN"
        return "UNKNOWN"
    return "UNKNOWN"


def _compute_duration_seconds(start: str, end: str) -> float:
    if not start or not end:
        return 0.0
    try:
        from datetime import datetime
        s = datetime.fromisoformat(start)
        e = datetime.fromisoformat(end)
        delta = (e - s).total_seconds()
        return delta if delta > 0 else 0.0
    except ValueError:
        return 0.0


def run_triage(status: str) -> str:
    if status == "UNKNOWN":
        return "unknown"
    return "review"
