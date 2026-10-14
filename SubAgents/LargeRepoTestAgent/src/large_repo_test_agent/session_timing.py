"""Offline timing diagnostics from existing host events; never sends model requests."""

from __future__ import annotations

import json
import math
from collections import Counter

from .usage import timestamp
from .util import AgentError


def seconds(value):
    return value if type(value) in (int, float) and math.isfinite(value) and value >= 0 else None


def summarize(path, host_seconds):
    calls, results, progress = {}, {}, {}
    final = {}
    incomplete_log = False
    with path.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except ValueError:
                incomplete_log = True
                continue
            if not isinstance(row, dict):
                incomplete_log = True
                continue
            at = None
            if row.get("timestamp"):
                try:
                    at = timestamp(row["timestamp"])
                except AgentError:
                    pass
            if row.get("type") == "result":
                final = row
            if row.get("type") == "tool_progress":
                elapsed = seconds(row.get("elapsed_time_seconds"))
                key = row.get("tool_use_id")
                if elapsed is not None and isinstance(key, str):
                    progress[key] = max(progress.get(key, 0), elapsed)
            message = row.get("message")
            content = message.get("content", []) if isinstance(message, dict) else []
            if not isinstance(content, list):
                continue
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use" and isinstance(block.get("id"), str):
                    name = block.get("name")
                    calls.setdefault(
                        block["id"], (name if isinstance(name, str) else "unknown", at)
                    )
                if block.get("type") == "tool_result" and isinstance(block.get("tool_use_id"), str):
                    results[block["tool_use_id"]] = (at, bool(block.get("is_error")))
    counts, errors, lower_bounds = Counter(), Counter(), Counter()
    intervals = []
    for key, (name, start) in calls.items():
        counts[name] += 1
        end, error = results.get(key, (None, False))
        errors[name] += int(error)
        elapsed = progress.get(key, 0)
        if start is not None and end is not None and end >= start:
            intervals.append((start, end))
            elapsed = max(elapsed, end - start)
        lower_bounds[name] += elapsed
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    api = seconds(final.get("duration_api_ms"))
    duration = seconds(final.get("duration_ms"))
    return {
        "host_seconds": round(host_seconds, 6),
        "api_seconds": api / 1000 if api is not None else None,
        "provider_session_seconds": duration / 1000 if duration is not None else None,
        "tool_calls_by_name": dict(counts),
        "tool_errors_by_name": {name: count for name, count in errors.items() if count},
        "tool_wait_lower_bound_seconds_by_name": {
            name: round(value, 6) for name, value in lower_bounds.items() if value > 0
        },
        "tool_interval_union_seconds": round(sum(end - start for start, end in merged), 6)
        if intervals
        else None,
        "tool_intervals_complete": bool(calls) and len(intervals) == len(calls),
        "unresolved_tool_calls": len(calls.keys() - results.keys()),
        "incomplete_log": incomplete_log,
        "scope": "Observed host events only; API and tool durations may overlap. "
        "Missing timestamps are unknown; elapsed progress is a lower bound, not a network diagnosis.",
    }
