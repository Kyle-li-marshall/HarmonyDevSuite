"""event_stream_parser.py — T2: JSON event stream parser.

Reads <case_dir>/<date>/<time>/<time>.json event stream, extracts 9 event types
per the event type table, pairs mcp_tool_end via LIFO stack, smart-truncates
planner_thinking with judgment-block protection, maps screenshot paths
from executor machine to local, deduplicates planner_end vs task_end.

Two input dialects are recognised on the same output contract:

* **event_type** dialect (executor-native): events carry an ``event_type``
  field (task_start / planner_* / mcp_tool_* / task_end). Parsed by
  ``_extract_segments``.
* **raw step_type** dialect (raw cloud ``report.json``): events carry a
  ``step_type`` field instead. Parsed by ``_extract_segments_raw``. The branch
  is taken only when at least one event has ``step_type`` and NO event has
  ``event_type``.

Both dialects produce the identical ``JsonEventStreamSegments`` structure; the
LLM prompt and attribution logic downstream are unchanged.

RAW step_type → segment mapping (see RAW_* notes below ``_extract_segments_raw``):
no real ``report.json`` sample was available when this branch was written, so
field names are read permissively across a small set of candidate keys and are
documented as the parser's assumed contract, pinned by
tests/test_event_stream_parser_raw_step_type.py.

Usage:
    from event_stream_parser import find_event_stream, parse_event_stream
    json_path = find_event_stream(case_dir)
    segments = parse_event_stream(json_path)
"""

from __future__ import annotations
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import TypedDict

# === truncation constants ===

THINKING_MAX = 1500
HEAD_DEFAULT = 500
TAIL_DEFAULT = 200
KEY_MARKERS = ['<judgment>', '预期', '观察', '判定', '步骤', '验证', 'Bug', '**']


# === screenshot path mapping ===

SCREENSHOT_PATH_RE = re.compile(r'[\\/](screenPath[\\/].*?\.jpeg)$')


# === event stream file glob ===

EVENT_STREAM_FILE_RE = re.compile(r'^\d{2}-\d{2}-\d{2}\.json$')
AUTOTEST_TIMESTAMP_DIR_RE = re.compile(r'^\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2}$')
AUTOTEST_TIMESTAMP_FILE_RE = re.compile(
    r'^\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2}\.json$'
)


# === mcp_tool_end match methods ===

MATCH_METHOD_LIFO = "lifo"
MATCH_METHOD_ORPHAN = "mcp_orphan"
MATCH_METHOD_DANGLING = "mcp_dangling_start"
MATCH_METHOD_STEP = "step"  # raw step_type: tool call paired to result by step


# === raw step_type dialect ===

RAW_STEP_TYPES = frozenset({
    "task", "planner", "execute_agent_start", "execute_agent_end",
    "tool_start", "tool_end", "mcp_tool_start", "mcp_tool_end", "task_result",
})

# step_types that begin a (non-mcp) tool call
_RAW_TOOL_START_TYPES = frozenset({"execute_agent_start", "tool_start"})

# candidate keys read permissively; dotted keys dig into nested dicts (e.g.
# "payload.tool_name"). Order is priority — real cloud fields first.
_RAW_STEP_KEYS = ("case_step_index", "step", "step_number", "step_index", "index")
_RAW_TS_KEYS = ("timestamp", "time", "ts")
_RAW_TOOL_KEYS = ("payload.tool_name", "tool_name", "tool")
_RAW_ARGS_KEYS = ("payload.tool_args", "payload.arguments", "arguments", "args", "params")
_RAW_RESULT_KEYS = ("payload.output", "payload.result", "payload.raw_result",
                    "result", "raw_result", "output")
_RAW_SS_KEYS = ("screenshot_path", "payload.screenshot_path", "screenshot", "screen_path")
_RAW_TEXT_KEYS = ("desc", "title", "content", "text", "message")
_RAW_THINKING_KEYS = ("desc", "title", "content", "thinking", "reasoning", "text", "message")
_RAW_JUDGMENT_KEYS = ("payload.output", "output", "judgment", "final_judgment",
                      "desc", "title")
_RAW_SUMMARY_KEYS = ("summary", "content", "message", "desc", "title")

# === output types ===

class AgentToolCall(TypedDict):
    step: int
    tool: str
    arguments: dict
    result: str | None
    result_step: int | None
    match_method: str
    is_recovery: bool
    note: str | None


class AgentThinking(TypedDict):
    step: int
    content: str
    truncated: bool
    original_len: int


class AgentObservation(TypedDict):
    step: int
    screenshot_mapped: str | None


class McpPairingStats(TypedDict):
    pairs_count: int
    orphans_count: int
    dangling_starts_count: int
    algorithm: str


class JsonEventStreamSegments(TypedDict):
    task_start: str
    planner_start_timestamp: str
    agent_thinking_summary: list[AgentThinking]
    agent_tool_calls: list[AgentToolCall]
    agent_observations: list[AgentObservation]
    final_judgment: str
    task_end_summary: str
    mcp_pairing_stats: McpPairingStats


class HeaderFields(TypedDict):
    test_case: str
    task: str
    start_time: str
    end_time: str
    exec_tokens_used: int
    usage_estimated: bool


# === locate event stream file ===

def find_event_stream(case_dir: str | Path) -> Path:
    """Locate event stream .json under case_dir.

    Primary: glob `case_dir/<date>/<time>/<HH-MM-SS>.json` (depth-3, executor's
    native layout). If multiple time-dirs exist, take the latest by HH-MM-SS sort.
    AutoTest's batch output also uses `case_dir/<start-timestamp>/<end-timestamp>.json`,
    which is accepted as a second native layout.

    Fallback: if depth-3 finds nothing, look for a case-root `*.json` containing
    an `events` array (curated-collection layout where the event stream sits at
    the case root named after the case, not nested under date/time). If multiple
    such files exist, take the latest by mtime.
    """
    case_path = Path(case_dir)
    if not case_path.exists():
        raise FileNotFoundError(f"case_dir not found: {case_path}")

    candidates: list[Path] = []
    for date_dir in case_path.iterdir():
        if not date_dir.is_dir():
            continue
        # skip non-date dirs (e.g., logs)
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_dir.name):
            continue
        for time_dir in date_dir.iterdir():
            if not time_dir.is_dir():
                continue
            if not re.match(r"^\d{2}-\d{2}-\d{2}$", time_dir.name):
                continue
            for f in time_dir.iterdir():
                if f.is_file() and EVENT_STREAM_FILE_RE.match(f.name):
                    candidates.append(f)
    if candidates:
        candidates.sort(key=lambda p: p.name, reverse=True)
        return candidates[0]

    autotest_candidates: list[Path] = []
    for timestamp_dir in case_path.iterdir():
        if not timestamp_dir.is_dir() or not AUTOTEST_TIMESTAMP_DIR_RE.match(timestamp_dir.name):
            continue
        for f in timestamp_dir.iterdir():
            if not f.is_file() or not AUTOTEST_TIMESTAMP_FILE_RE.match(f.name):
                continue
            try:
                with f.open("r", encoding="utf-8") as fh:
                    data = json.load(fh)
            except (json.JSONDecodeError, OSError):
                continue
            if isinstance(data, dict) and "events" in data:
                autotest_candidates.append(f)
    if autotest_candidates:
        autotest_candidates.sort(key=lambda p: p.name, reverse=True)
        return autotest_candidates[0]

    root_candidates: list[Path] = []
    for f in case_path.iterdir():
        if not f.is_file() or f.suffix != ".json":
            continue
        try:
            with f.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (json.JSONDecodeError, OSError):
            continue
        if isinstance(data, dict) and "events" in data:
            root_candidates.append(f)
    if root_candidates:
        root_candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return root_candidates[0]

    raise FileNotFoundError(
        f"no event stream .json found under {case_path} "
        f"(tried <date>/<time>/<HH-MM-SS>.json and case-root *.json with events)"
    )


# === main parser ===

def parse_event_stream(json_path: str | Path) -> tuple[JsonEventStreamSegments, HeaderFields]:
    """Parse event stream JSON.

    Returns (segments, header) where segments matches
    extracted_evidence.json_event_stream_key_segments.
    """
    path = Path(json_path)
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    header = _extract_header(data, path)
    events = data.get("events", [])
    if _is_raw_step_stream(events):
        segments = _extract_segments_raw(events, path)
    else:
        segments = _extract_segments(events, path)
    return segments, header


def _extract_header(data: dict, json_path: Path) -> HeaderFields:
    """Extract header fields (outside events array)."""
    total_tokens = data.get("total_tokens", {})
    if isinstance(total_tokens, dict):
        exec_tokens_used = int(total_tokens.get("total", 0))
        usage_estimated = False
    elif isinstance(total_tokens, (int, float)):
        exec_tokens_used = int(total_tokens)
        usage_estimated = False
    else:
        # fallback: estimate from input+output chars / 4
        raw_text = json_path.read_text(encoding="utf-8")
        exec_tokens_used = len(raw_text) // 4
        usage_estimated = True

    return HeaderFields(
        test_case=data.get("test_case", ""),
        task=data.get("task", ""),
        start_time=data.get("start_time", ""),
        end_time=data.get("end_time", ""),
        exec_tokens_used=exec_tokens_used,
        usage_estimated=usage_estimated,
    )


def _extract_segments(events: list[dict], json_path: Path) -> JsonEventStreamSegments:
    """Extract 9 event types per the event type table."""
    task_start_content = ""
    planner_start_ts = ""
    thinkings: list[AgentThinking] = []
    tool_calls_raw: list[dict] = []  # planner_tool_call with step_number
    mcp_starts: list[dict] = []
    mcp_ends: list[dict] = []
    observations: list[AgentObservation] = []
    final_judgment = ""
    task_end_full = ""

    for ev in events:
        et = ev.get("event_type")
        if et == "task_start":
            task_start_content = ev.get("content", "")
        elif et == "planner_start":
            planner_start_ts = ev.get("timestamp", "")
        elif et == "planner_observation":
            step = ev.get("step_number")
            raw_ss = ev.get("screenshot_path")
            observations.append(AgentObservation(
                step=step if step is not None else -1,
                screenshot_mapped=_map_screenshot(raw_ss, json_path),
            ))
        elif et == "planner_thinking":
            step = ev.get("step_number", -1)
            content = ev.get("content", "")
            truncated_content, meta = truncate_thinking(content)
            thinkings.append(AgentThinking(
                step=step,
                content=truncated_content,
                truncated=meta["truncated"],
                original_len=meta["original_len"],
            ))
        elif et == "planner_tool_call":
            data_field = ev.get("data", {})
            tool_calls_raw.append({
                "step": ev.get("step_number"),
                "tool": data_field.get("tool_name", ""),
                "arguments": data_field.get("arguments", {}),
                "log": data_field.get("arguments", {}).get("log", ""),
                "timestamp": ev.get("timestamp", ""),
            })
        elif et == "mcp_tool_start":
            data_field = ev.get("data", {})
            mcp_starts.append({
                "step": ev.get("step_number"),
                "tool": data_field.get("tool_name", ""),
                "arguments": data_field.get("arguments", {}),
                "screenshot_path": ev.get("screenshot_path"),
                "idx": len(mcp_starts),  # position for debugging
            })
        elif et == "mcp_tool_end":
            data_field = ev.get("data", {})
            mcp_ends.append({
                "tool": data_field.get("tool_name", ""),
                "result": data_field.get("result"),
                "raw_result": data_field.get("raw_result"),
                "screenshot_path": ev.get("screenshot_path"),
                "idx": len(mcp_ends),
                "step_number": ev.get("step_number"),  # always null
            })
        elif et == "planner_end":
            data_field = ev.get("data", {})
            final_judgment = data_field.get("output", "")
        elif et == "task_end":
            task_end_full = ev.get("content", "")

    # pair mcp_tool_start/end via LIFO stack
    pairs, orphans, dangling = _pair_mcp_lifo(mcp_starts, mcp_ends)

    # build agent_tool_calls: pair mcp info with planner_tool_call by step
    tool_calls: list[AgentToolCall] = []
    for pair in pairs:
        step = pair["start"]["step"]
        tool = pair["start"]["tool"]
        args = pair["start"]["arguments"]
        tc_entry = AgentToolCall(
            step=step if step is not None else -1,
            tool=tool,
            arguments=args,
            result=pair["end"]["result"] if pair.get("end") else None,
            result_step=step,
            match_method=MATCH_METHOD_LIFO,
            is_recovery=False,
            note=None,
        )
        tool_calls.append(tc_entry)

    for orphan in orphans:
        tool_calls.append(AgentToolCall(
            step=-1,
            tool=orphan["tool"],
            arguments={},
            result=orphan.get("result"),
            result_step=None,
            match_method=MATCH_METHOD_ORPHAN,
            is_recovery=False,
            note="orphan end without matching start",
        ))

    for d in dangling:
        tool_calls.append(AgentToolCall(
            step=d["step"] if d["step"] is not None else -1,
            tool=d["tool"],
            arguments=d.get("arguments", {}),
            result=None,
            result_step=None,
            match_method=MATCH_METHOD_DANGLING,
            is_recovery=False,
            note="dangling start without matching end",
        ))

    task_end_summary = task_end_full[:200] if task_end_full else ""

    return JsonEventStreamSegments(
        task_start=task_start_content,
        planner_start_timestamp=planner_start_ts,
        agent_thinking_summary=thinkings,
        agent_tool_calls=tool_calls,
        agent_observations=observations,
        final_judgment=final_judgment,
        task_end_summary=task_end_summary,
        mcp_pairing_stats=McpPairingStats(
            pairs_count=len(pairs),
            orphans_count=len(orphans),
            dangling_starts_count=len(dangling),
            algorithm="lifo_stack",
        ),
    )


# === raw step_type dialect parsing ===

def _is_raw_step_stream(events: list) -> bool:
    """Detect the raw cloud ``report.json`` dialect.

    True only when at least one event carries ``step_type`` AND no event carries
    ``event_type`` — so a mixed/legacy stream always falls through to the
    event_type branch.
    """
    has_step_type = False
    for e in events:
        if not isinstance(e, dict):
            continue
        if e.get("event_type"):
            return False
        if e.get("step_type"):
            has_step_type = True
    return has_step_type


def _dig(ev: dict, dotted_key: str):
    """Resolve a dotted key path (e.g. "payload.tool_name") into nested dicts."""
    cur = ev
    for part in dotted_key.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _first(ev: dict, keys: tuple[str, ...], default=None):
    """First present, non-empty value among ``keys`` (0/False/{} kept).

    Keys may be dotted to reach nested fields (``payload.tool_name``).
    """
    for k in keys:
        v = _dig(ev, k)
        if v is not None and v != "":
            return v
    return default


def _extract_segments_raw(events: list[dict], json_path: Path) -> JsonEventStreamSegments:
    """Parse the raw ``step_type`` dialect into JsonEventStreamSegments.

    Field names are read permissively (see the ``_RAW_*`` key tuples; dotted keys
    dig into ``payload``). Mapping:

    * ``task``                    -> task_start content.
    * ``planner``                 -> agent_thinking (reasoning text, truncated);
                                     the earliest planner timestamp seeds
                                     planner_start_timestamp.
    * ``execute_agent_start`` /
      ``tool_start``              -> a (non-mcp) agent_tool_call start.
    * ``tool_end``                -> result for a non-mcp tool call at that step.
    * ``mcp_tool_start`` /
      ``mcp_tool_end``            -> LIFO-paired (issue §6) for mcp_pairing_stats
                                     and as a result source.
    * ``execute_agent_end`` (+ any screenshot-bearing event as fallback)
                                  -> agent_observation (POST-frame screenshot).
    * ``task_result``             -> final_judgment (untruncated) +
                                     task_end_summary (truncated to 200).

    Result binding is order-preserving per ``(step, tool)`` with a step-level
    FIFO fallback, so multiple tools at the same step do not cross results. MCP
    orphan ends and dangling starts are always surfaced in agent_tool_calls so
    mcp_pairing_stats anomalies are visible downstream.
    """
    task_start_content = ""
    planner_start_ts = ""
    thinkings: list[AgentThinking] = []
    tool_starts: list[dict] = []          # execute_agent_start + tool_start
    exec_start_keys: set = set()          # (step, tool) seen from execute_agent_start
    tool_ends: list[dict] = []            # non-mcp results
    ss_events: list[dict] = []            # any event carrying a screenshot_path
    mcp_starts: list[dict] = []
    mcp_ends: list[dict] = []
    final_judgment = ""
    task_end_full = ""
    seq = 0  # global chronological index (LIFO ordering + result FIFO)

    for ev in events:
        if not isinstance(ev, dict):
            continue
        st = ev.get("step_type")
        step = _first(ev, _RAW_STEP_KEYS, None)
        raw_ss = _first(ev, _RAW_SS_KEYS, None)
        if raw_ss:
            ss_events.append({"step": step if step is not None else -1,
                              "kind": st, "raw": raw_ss, "seq": seq})

        if st == "task":
            task_start_content = _first(ev, _RAW_TEXT_KEYS, "")
        elif st == "planner":
            if not planner_start_ts:
                planner_start_ts = _first(ev, _RAW_TS_KEYS, "")
            content = _first(ev, _RAW_THINKING_KEYS, "")
            if content:
                truncated_content, meta = truncate_thinking(content)
                thinkings.append(AgentThinking(
                    step=step if step is not None else -1,
                    content=truncated_content,
                    truncated=meta["truncated"],
                    original_len=meta["original_len"],
                ))
        elif st in _RAW_TOOL_START_TYPES:
            args = _first(ev, _RAW_ARGS_KEYS, {}) or {}
            tool = _first(ev, _RAW_TOOL_KEYS, "")
            key = (step, tool)
            # collapse a tool_start that duplicates an execute_agent_start for the
            # same (step, tool) — one bracketed action, not two calls
            if st == "tool_start" and key in exec_start_keys:
                pass
            else:
                if st == "execute_agent_start":
                    exec_start_keys.add(key)
                tool_starts.append({
                    "step": step,
                    "tool": tool,
                    "arguments": args,
                    "seq": seq,
                })
        elif st == "tool_end":
            tool_ends.append({
                "step": step,
                "tool": _first(ev, _RAW_TOOL_KEYS, ""),
                "result": _first(ev, _RAW_RESULT_KEYS),
                "seq": seq,
            })
        elif st == "mcp_tool_start":
            args = _first(ev, _RAW_ARGS_KEYS, {}) or {}
            mcp_starts.append({
                "step": step,
                "tool": _first(ev, _RAW_TOOL_KEYS, ""),
                "arguments": args,
                "screenshot_path": raw_ss,
                "idx": seq,
            })
        elif st == "mcp_tool_end":
            mcp_ends.append({
                "tool": _first(ev, _RAW_TOOL_KEYS, ""),
                "result": _first(ev, _RAW_RESULT_KEYS),
                "raw_result": ev.get("raw_result"),
                "screenshot_path": raw_ss,
                "idx": seq,
                "step_number": step,
            })
        elif st == "task_result":
            final_judgment = _first(ev, _RAW_JUDGMENT_KEYS, "") or final_judgment
            task_end_full = _first(ev, _RAW_SUMMARY_KEYS, "") or task_end_full
        seq += 1

    pairs, orphans, dangling = _pair_mcp_lifo(mcp_starts, mcp_ends)

    # result pool per step, chronological, with mcp-pair provenance so a pair
    # consumed as a call's result is not also emitted as a standalone call
    result_pool: dict = defaultdict(list)
    for p in pairs:
        p["consumed"] = False
        s = p["start"]["step"]
        end = p.get("end")
        result_pool[s].append({
            "tool": p["start"]["tool"],
            "result": end.get("result") if end else None,
            "kind": "mcp", "pair": p,
            "seq": end["idx"] if end else p["start"]["idx"],
        })
    for te in tool_ends:
        result_pool[te["step"]].append({
            "tool": te["tool"], "result": te["result"],
            "kind": "tool_end", "pair": None, "seq": te["seq"],
        })
    for s in result_pool:
        result_pool[s].sort(key=lambda x: x["seq"])

    def _take_result(step, tool):
        cands = result_pool.get(step, [])
        # prefer an unconsumed result for the same tool, else FIFO any-tool
        for prefer_tool in (True, False):
            for c in cands:
                if c.get("_used"):
                    continue
                if prefer_tool and c["tool"] != tool:
                    continue
                c["_used"] = True
                if c["kind"] == "mcp":
                    c["pair"]["consumed"] = True
                return c["result"]
        return None

    tool_calls: list[AgentToolCall] = []
    for ts in sorted(tool_starts, key=lambda x: x["seq"]):
        tool = ts["tool"]
        tool_calls.append(AgentToolCall(
            step=ts["step"] if ts["step"] is not None else -1,
            tool=tool,
            arguments=ts["arguments"],
            result=_take_result(ts["step"], tool),
            result_step=ts["step"],
            match_method=MATCH_METHOD_STEP,
            is_recovery=False,
            note=None,
        ))

    # mcp pairs not consumed as a call's result become their own lifo calls
    # (covers pure-mcp streams and mcp actions with no wrapping tool start)
    for p in pairs:
        if p.get("consumed"):
            continue
        tool = p["start"]["tool"]
        args = p["start"]["arguments"]
        tool_calls.append(AgentToolCall(
            step=p["start"]["step"] if p["start"]["step"] is not None else -1,
            tool=tool,
            arguments=args,
            result=p["end"].get("result") if p.get("end") else None,
            result_step=p["start"]["step"],
            match_method=MATCH_METHOD_LIFO,
            is_recovery=False,
            note=None,
        ))

    # always surface anomalies (issue §4 review): orphan ends, dangling starts
    for orphan in orphans:
        tool_calls.append(AgentToolCall(
            step=-1, tool=orphan["tool"], arguments={},
            result=orphan.get("result"), result_step=None,
            match_method=MATCH_METHOD_ORPHAN, is_recovery=False,
            note="orphan end without matching start",
        ))
    for d in dangling:
        tool_calls.append(AgentToolCall(
            step=d["step"] if d["step"] is not None else -1,
            tool=d["tool"], arguments=d.get("arguments", {}),
            result=None, result_step=None,
            match_method=MATCH_METHOD_DANGLING, is_recovery=False,
            note="dangling start without matching end",
        ))

    observations = _build_raw_observations(ss_events, json_path)

    task_end_summary = task_end_full[:200] if task_end_full else ""

    return JsonEventStreamSegments(
        task_start=task_start_content,
        planner_start_timestamp=planner_start_ts,
        agent_thinking_summary=thinkings,
        agent_tool_calls=tool_calls,
        agent_observations=observations,
        final_judgment=final_judgment,
        task_end_summary=task_end_summary,
        mcp_pairing_stats=McpPairingStats(
            pairs_count=len(pairs),
            orphans_count=len(orphans),
            dangling_starts_count=len(dangling),
            algorithm="lifo_stack",
        ),
    )


def _build_raw_observations(ss_events: list[dict], json_path: Path) -> list[AgentObservation]:
    """Build observations from screenshot-bearing events.

    Priority: ``execute_agent_end`` (POST frame). For a step with no
    execute_agent_end screenshot, fall back to any other screenshot-bearing
    event at that step. Deduplicate by (step, mapped path), preserve order.
    """
    primary = [e for e in ss_events if e["kind"] == "execute_agent_end"]
    steps_with_primary = {e["step"] for e in primary}
    fallback = [e for e in ss_events
                if e["kind"] != "execute_agent_end" and e["step"] not in steps_with_primary]

    observations: list[AgentObservation] = []
    seen: set = set()
    for e in sorted(primary + fallback, key=lambda x: x["seq"]):
        mapped = _map_screenshot_raw(e["raw"], json_path)
        key = (e["step"], mapped)
        if key in seen:
            continue
        seen.add(key)
        observations.append(AgentObservation(step=e["step"], screenshot_mapped=mapped))
    return observations


def _map_screenshot_raw(raw_path: str | None, json_path: Path) -> str | None:
    """Screenshot mapping for the raw dialect.

    Tries the shared screenPath regex first (unchanged legacy contract). If that
    fails but a path is present, keep it usable instead of dropping to None:
    absolute paths are returned as-is; relative paths are resolved against the
    report's directory.
    """
    mapped = _map_screenshot(raw_path, json_path)
    if mapped is not None:
        return mapped
    if not raw_path:
        return None
    is_absolute = (
        Path(raw_path).is_absolute()
        or bool(re.match(r"^[a-zA-Z]:[\\/]", raw_path))
        or raw_path.startswith(("/", "\\"))
    )
    if is_absolute:
        return raw_path
    return str(Path(json_path).parent / raw_path)


# === LIFO stack pairing ===

def _pair_mcp_lifo(
    mcp_starts: list[dict],
    mcp_ends: list[dict],
) -> tuple[list[dict], list[dict], list[dict]]:
    """Pair mcp_tool_start/end via LIFO stack.

    Maintains pending_starts[tool_name] = list of unmatched starts.
    On mcp_tool_end, pops most recently pushed start of same tool_name (LIFO).
    Backfills end.step_number from matched start.
    """
    pending_starts: dict[str, list[dict]] = defaultdict(list)
    pairs: list[dict] = []
    orphans: list[dict] = []

    # iterate events in order; interleave starts/ends chronologically
    # since mcp_starts and mcp_ends were collected in order, we can merge by idx
    all_events = []
    for s in mcp_starts:
        all_events.append(("start", s["idx"], s))
    for e in mcp_ends:
        all_events.append(("end", e["idx"], e))
    all_events.sort(key=lambda x: x[1])

    for kind, _idx, ev in all_events:
        tool = ev["tool"]
        if kind == "start":
            pending_starts[tool].append(ev)
        else:  # end
            if pending_starts[tool]:
                matched = pending_starts[tool].pop()  # LIFO
                # backfill end step_number from start
                ev["step_number"] = matched["step"]
                pairs.append({"start": matched, "end": ev})
            else:
                # orphan end: no matching start
                orphans.append(ev)

    # dangling starts: still in pending_starts after all events processed
    dangling: list[dict] = []
    for tool, starts in pending_starts.items():
        for s in starts:
            dangling.append(s)

    return pairs, orphans, dangling


# === planner_thinking smart truncation ===

def truncate_thinking(content: str) -> tuple[str, dict]:
    """Truncate planner_thinking (4-priority algorithm).

    P0: len <= 1500 → return full
    P1: preserve all <judgment>...</judgment> blocks
    P2: head + tail budget 50/50
    P3: scan missing key markers, insert context (max top 3)
    P4: fallback pure head 500 + tail 200
    """
    meta = {
        "original_len": len(content),
        "truncated": False,
        "judgment_blocks_preserved": 0,
        "method": "full",
    }
    if len(content) <= THINKING_MAX:
        return content, meta

    meta["truncated"] = True
    sep = f"\n...[truncated {len(content)}→{THINKING_MAX}]...\n"

    # P1: extract all <judgment> blocks
    judgments = re.findall(r'<judgment>.*?</judgment>', content, re.DOTALL)
    meta["judgment_blocks_preserved"] = len(judgments)
    judgments_text = ("\n" + sep + "[judgment preserved]\n").join(judgments)

    # P2: head + tail budget
    remaining = THINKING_MAX - len(judgments_text) - 2 * len(sep) - 50
    if remaining < 200:
        head_budget = max(50, min(HEAD_DEFAULT, THINKING_MAX - len(judgments_text) - 2 * len(sep) - 30))
        tail_budget = 0
    else:
        head_budget = min(HEAD_DEFAULT, remaining // 2)
        tail_budget = min(TAIL_DEFAULT, remaining - head_budget)

    head = content[:head_budget]
    tail = content[-tail_budget:] if tail_budget > 0 else ""

    # P3: scan missing key markers
    head_tail_blob = head + tail + judgments_text
    marker_lines = ""
    preserved_markers: list[str] = []
    for m in KEY_MARKERS:
        if m in content and m not in head_tail_blob:
            idx = content.find(m)
            snip = content[max(0, idx - 30): min(len(content), idx + 70)]
            marker_lines += f"\n[marker preserved] ...{snip}...\n"
            preserved_markers.append(m)
            if len(preserved_markers) >= 3:
                break
    meta["missing_markers_preserved"] = preserved_markers
    meta["method"] = "head_tail_with_markers" if preserved_markers else "head_tail"

    result = head + sep + marker_lines + judgments_text + sep + tail
    meta["final_len"] = len(result)
    return result, meta


# === screenshot path mapping ===

def _map_screenshot(raw_path: str | None, json_path: Path) -> str | None:
    """Map executor-machine screenshot_path to local."""
    if not raw_path:
        return None
    m = SCREENSHOT_PATH_RE.search(raw_path)
    if not m:
        return None
    relative = m.group(1).replace("\\", "/")
    return str(Path(json_path).parent / relative)
