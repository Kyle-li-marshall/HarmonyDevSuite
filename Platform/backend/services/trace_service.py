"""Node session trace service.

Reads protocol.jsonl, prompt.md, trace-meta.json and Agent SQLite
to assemble a complete session trace for the Trace Tab.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Optional, List

from tools.agent_session_store import (
    _normalize_part,
    _bounded_text,
    load_agent_session_conversation,
)
from services.agent_adapters import AgentAdapterRegistry


_MAX_PROMPT_PREVIEW = 2000
_LINE_RE = re.compile(r"\[([0-9:]+)\]\s?(.*)")
_SKILL_RE = re.compile(r"Loaded Skill:\s*(.+)", re.IGNORECASE)
_SKILL_DIR_RE = re.compile(r"Loaded Skill Directory:\s*(.+)", re.IGNORECASE)
_COMPANION_RE = re.compile(
    r"Companion Agents Available:\s*(.+)", re.IGNORECASE
)


def _parse_prompt(prompt_text: str) -> dict[str, Any]:
    """Extract skill/companion info from prompt.md text."""
    skill_name: Optional[str] = None
    skill_path: Optional[str] = None
    companions: list[str] = []

    for line in prompt_text.splitlines():
        m = _SKILL_RE.search(line)
        if m and not skill_name:
            skill_name = m.group(1).strip()
        m = _SKILL_DIR_RE.search(line)
        if m and not skill_path:
            skill_path = m.group(1).strip()
        m = _COMPANION_RE.search(line)
        if m:
            companions = [
                c.strip()
                for c in m.group(1).split(",")
                if c.strip()
            ]

    preview = prompt_text[:_MAX_PROMPT_PREVIEW]
    if len(prompt_text) > _MAX_PROMPT_PREVIEW:
        preview += "\n... (truncated)"

    return {
        "raw": preview,
        "loaded_skill": skill_name,
        "loaded_skill_path": skill_path,
        "companion_agents_available": companions,
    }


def _parse_protocol_line(
    raw: Mapping[str, Any],
) -> Optional[dict[str, Any]]:
    """Normalize a single protocol.jsonl line into a part dict.

    Protocol lines use underscore separators (step_start, step_finish,
    tool_use) while SQLite parts use hyphens (step-start, step-finish).
    We handle both by normalizing the type before checking.
    """
    event_type = str(raw.get("type") or "").strip().lower()

    # step frames are handled separately in _parse_protocol_jsonl
    if event_type in {"step_start", "step_finish", "step-start", "step-finish", "snapshot"}:
        return None

    # Build a part-like dict for _normalize_part.
    # Protocol puts "type" on the outer line, but _normalize_part expects
    # it inside the part dict. Inject it if missing.
    part = raw.get("part")
    if isinstance(part, Mapping):
        part_data = dict(part)
    else:
        part_data = dict(raw)
    if "type" not in part_data:
        part_data["type"] = event_type

    # Protocol uses "tool_use" but _normalize_part expects "tool"
    if str(part_data.get("type") or "").lower() == "tool_use":
        part_data["type"] = "tool"

    normalized = _normalize_part(part_data, redact_text=lambda x: x)

    if normalized is None:
        return None

    # Enrich tool parts with timing from state
    if normalized.get("type") == "tool":
        state = part_data.get("state") or {}
        if not isinstance(state, Mapping):
            state = {}
        timing = state.get("time") or {}
        if isinstance(timing, Mapping):
            start_ms = timing.get("start")
            end_ms = timing.get("end")
            if isinstance(start_ms, (int, float)) and isinstance(
                end_ms, (int, float)
            ):
                normalized["duration_seconds"] = round(
                    max(float(end_ms) - float(start_ms), 0.0) / 1000,
                    3,
                )

    return normalized


def _parse_protocol_jsonl(
    protocol_path: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Parse protocol.jsonl into flat records (one per part).

    Each record is a standalone entry for the left-side list.
    Returns (records, timings_aggregate).
    """
    if not protocol_path.is_file():
        return [], {}

    records: list[dict[str, Any]] = []
    current_step_id: Optional[str] = None
    step_tokens: dict[str, int] = {}
    total_tokens: dict[str, int] = {"input": 0, "output": 0, "reasoning": 0}
    tool_count = 0
    tool_duration = 0.0
    step_count = 0
    session_id: Optional[str] = None
    record_idx = 0

    lines = protocol_path.read_text(encoding="utf-8").splitlines()
    for line_no, line in enumerate(lines, start=1):
        line = line.strip()
        if not line:
            continue
        try:
            value = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(value, dict):
            continue

        event_type = str(value.get("type") or "").strip().lower()

        # Extract session ID
        sid = value.get("sessionID") or value.get("session_id")
        if isinstance(sid, str) and sid.strip() and not session_id:
            session_id = sid.strip()

        if event_type == "step_start":
            step_count += 1
            part_data = value.get("part") or {}
            current_step_id = str(
                part_data.get("id") or f"step_{step_count}"
            )
            continue

        if event_type in ("step_finish", "step-finish"):
            part_data = value.get("part") or {}
            if isinstance(part_data, Mapping):
                tokens = part_data.get("tokens") or {}
                if isinstance(tokens, Mapping):
                    step_tokens = {
                        "input": int(tokens.get("input", 0)),
                        "output": int(tokens.get("output", 0)),
                        "reasoning": int(tokens.get("reasoning", 0)),
                    }
                    for k in total_tokens:
                        total_tokens[k] += step_tokens.get(k, 0)
            continue

        normalized = _parse_protocol_line(value)
        if normalized is None:
            continue

        record_idx += 1

        # Get the raw part object for timestamp/duration extraction
        raw_part = value.get("part")
        if not isinstance(raw_part, Mapping):
            raw_part = {}

        # Use the part's native ID as dedup key (stable across refreshes).
        # Fallback to line number which is also stable since protocol.jsonl
        # is append-only.
        part_dedup_key = str(raw_part.get("id") or f"proto_line_{line_no}")

        # Extract timestamp: prefer top-level timestamp, then part.time.start
        timestamp: Optional[str] = None
        top_ts = value.get("timestamp")
        if isinstance(top_ts, (int, float)):
            timestamp = datetime.fromtimestamp(
                top_ts / 1000
            ).astimezone().isoformat()
        else:
            part_time = raw_part.get("time") or {}
            if isinstance(part_time, Mapping):
                start_ms = part_time.get("start")
                if isinstance(start_ms, (int, float)):
                    timestamp = datetime.fromtimestamp(
                        start_ms / 1000
                    ).astimezone().isoformat()

        # Also extract duration from part.time for text/reasoning
        if normalized.get("type") != "tool":
            part_time = raw_part.get("time") or {}
            if isinstance(part_time, Mapping):
                start_ms = part_time.get("start")
                end_ms = part_time.get("end")
                if isinstance(start_ms, (int, float)) and isinstance(
                    end_ms, (int, float)
                ):
                    normalized["duration_seconds"] = round(
                        max(float(end_ms) - float(start_ms), 0.0) / 1000,
                        3,
                    )

        if normalized.get("type") == "tool":
            tool_count += 1
            dur = normalized.get("duration_seconds")
            if isinstance(dur, (int, float)):
                tool_duration += dur

        records.append(
            {
                "id": part_dedup_key,
                "dedup_key": part_dedup_key,
                "role": "tool" if normalized.get("type") == "tool" else "assistant",
                "agent": "",
                "step_id": current_step_id,
                "timestamp": timestamp,
                "duration_seconds": normalized.get("duration_seconds"),
                "tokens": dict(step_tokens) if step_tokens else None,
                "parts": [normalized],
            }
        )

    timings = {
        "tool_calls_count": tool_count,
        "tool_calls_duration_seconds": round(tool_duration, 3),
        "llm_steps_count": step_count,
        "llm_tokens": total_tokens,
    }
    if session_id:
        timings["session_id"] = session_id

    return records, timings


def _compute_timings_from_records(
    records: list[dict[str, Any]],
    fallback_timings: dict[str, Any],
) -> dict[str, Any]:
    """Recompute timings dict for a subset of records.

    - tool_count / tool_duration: computed from parts (accurate)
    - llm_steps_count: number of unique step_ids in the records
      (matches _parse_protocol_jsonl's step_start counting)
    - llm_tokens: sum of per-step tokens from records (deduplicated by
      step_id).  Falls back to fallback_timings only when no per-step
      tokens are available (e.g. in-progress rounds where step_finish
      hasn't arrived yet).
    """
    tool_count = 0
    tool_duration = 0.0
    step_ids: set[str] = set()
    # Collect tokens per step_id to avoid double-counting tokens from
    # multiple records sharing the same step.
    step_tokens: dict[str, dict[str, int]] = {}
    session_id = fallback_timings.get("session_id")

    for r in records:
        parts = r.get("parts") or []
        for p in parts:
            if not isinstance(p, Mapping):
                continue
            ptype = str(p.get("type") or "")
            if ptype == "tool":
                tool_count += 1
                dur = p.get("duration_seconds")
                if isinstance(dur, (int, float)):
                    tool_duration += dur
        # Count unique step_ids as LLM steps (each step_start creates
        # a unique step_id shared by all records in that step)
        sid = r.get("step_id")
        if sid:
            step_ids.add(sid)
            # Capture the step's tokens (set from step_finish events)
            r_tokens = r.get("tokens")
            if isinstance(r_tokens, Mapping) and any(
                r_tokens.get(k) for k in ("input", "output", "reasoning")
            ):
                step_tokens[sid] = {
                    "input": int(r_tokens.get("input", 0)),
                    "output": int(r_tokens.get("output", 0)),
                    "reasoning": int(r_tokens.get("reasoning", 0)),
                }

    if step_tokens:
        total_tokens: dict[str, int] = {"input": 0, "output": 0, "reasoning": 0}
        for tokens in step_tokens.values():
            for k in total_tokens:
                total_tokens[k] += tokens.get(k, 0)
    else:
        # Fall back to fallback_timings for in-progress rounds where
        # step_finish hasn't arrived yet.
        raw_tokens = fallback_timings.get("llm_tokens") or {}
        total_tokens = {
            "input": int(raw_tokens.get("input", 0)),
            "output": int(raw_tokens.get("output", 0)),
            "reasoning": int(raw_tokens.get("reasoning", 0)),
        }

    result: dict[str, Any] = {
        "tool_calls_count": tool_count,
        "tool_calls_duration_seconds": round(tool_duration, 3),
        "llm_steps_count": len(step_ids),
        "llm_tokens": total_tokens,
    }
    if session_id:
        result["session_id"] = session_id
    return result


def _collect_multi_round_messages(
    node_dir: Path,
    sqlite_messages: Optional[list[dict[str, Any]]] = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[int, tuple[Optional[datetime], Optional[datetime]]]]:
    """Collect records across all attempts + node root, with round separators.

    Scans attempts/<N>/ directories in order. For each round, if
    sqlite_messages is provided, uses SQLite messages that fall within
    that round's time range (by created_at). Otherwise falls back to
    protocol.jsonl records. Inserts a round-separator between rounds.

    Returns (merged_records, merged_timings, round_bounds).
    """
    attempts_dir = node_dir / "attempts"
    round_dirs: list[tuple[int, Path]] = []
    if attempts_dir.is_dir():
        for child in attempts_dir.iterdir():
            if not child.is_dir():
                continue
            try:
                round_num = int(child.name)
            except ValueError:
                continue
            # A round is valid if it has a protocol.jsonl (completed rounds)
            # or at least a trace-meta.json (in-progress rounds where the
            # protocol.jsonl mirror is still empty).
            if (child / "protocol.jsonl").is_file() or (
                child / "trace-meta.json"
            ).is_file():
                round_dirs.append((round_num, child))
    round_dirs.sort(key=lambda x: x[0])

    # Also include the node root as the final round
    root_protocol = node_dir / "protocol.jsonl"
    has_root = root_protocol.is_file()

    if not round_dirs and not has_root:
        return [], {}, {}

    # Build a list of (round_num, proto_path, proto_records, proto_timings)
    # Each attempt's protocol.jsonl contains ALL accumulated data up to that
    # round (due to session continuation), so we need to compute per-round
    # deltas: records that exist in round N but not in round N-1.
    rounds_data: list[tuple[int, Path, list[dict[str, Any]], dict[str, Any], Optional[dict[str, Any]]]] = []
    prev_dedup_keys: set[str] = set()
    for round_num, round_dir in round_dirs:
        proto_path = round_dir / "protocol.jsonl"
        records, timings = _parse_protocol_jsonl(proto_path)
        if not records:
            # For in-progress rounds, the attempt's protocol.jsonl mirror
            # may be empty. Fall back to the root protocol.jsonl which
            # always reflects the current round's accumulated data.
            if round_num == round_dirs[-1][0] and has_root:
                records, timings = _parse_protocol_jsonl(root_protocol)
            if not records:
                continue
        # Delta: records whose part IDs are new since the previous round.
        # Each attempt's protocol.jsonl accumulates all prior rounds' data
        # (session continuation), so we only keep the new parts.
        delta_records = [
            r for r in records
            if r.get("dedup_key", r["id"]) not in prev_dedup_keys
        ]
        prev_dedup_keys = prev_dedup_keys | {
            r.get("dedup_key", r["id"]) for r in records
        }
        # Recompute timings for delta only
        delta_timings = _compute_timings_from_records(delta_records, timings)
        # Load per-round prompt: prefer attempt-local prompt.md, fall back
        # to node-root prompt.md (available while the round is still running,
        # before _snapshot_attempt copies it into attempts/<N>/).
        round_prompt = _load_prompt(round_dir) or _load_prompt(node_dir)
        rounds_data.append((round_num, round_dir, delta_records, delta_timings, round_prompt))

    # Root protocol.jsonl contains the current/active round's data.
    # When there are attempt dirs (previous rounds), root is a new round
    # (e.g. after cancel + resume). When there are no attempt dirs, root
    # is the only round.
    if has_root:
        root_records, root_timings = _parse_protocol_jsonl(root_protocol)
        if root_records:
            # Dedup against the last attempt's records to avoid
            # duplication when root is a mirror of the final attempt.
            root_dedup_keys = {
                r.get("dedup_key", r["id"]) for r in root_records
            }
            if prev_dedup_keys and root_dedup_keys <= prev_dedup_keys:
                pass  # root is a subset of attempt data — skip
            else:
                # Root has new data — add as a new round
                next_round = (round_dirs[-1][0] + 1) if round_dirs else 1
                delta_records = [
                    r for r in root_records
                    if r.get("dedup_key", r["id"]) not in prev_dedup_keys
                ]
                if delta_records:
                    delta_timings = _compute_timings_from_records(
                        delta_records, root_timings
                    )
                    root_prompt = _load_prompt(node_dir)
                    rounds_data.append(
                        (next_round, node_dir, delta_records,
                         delta_timings, root_prompt)
                    )
        elif not rounds_data:
            # No attempt data and no root data — nothing to show
            pass
    elif not rounds_data:
        # No attempt dirs and no root protocol — nothing to show
        pass

    # Collect time boundaries per round from protocol timestamps
    # to assign SQLite messages to the correct round.
    round_time_ranges: list[tuple[int, float, float]] = []
    for round_num, _, records, _, _ in rounds_data:
        timestamps: list[float] = []
        for r in records:
            ts = r.get("timestamp")
            if isinstance(ts, (int, float)):
                timestamps.append(float(ts))
            elif isinstance(ts, str):
                try:
                    timestamps.append(
                        datetime.fromisoformat(ts).timestamp()
                    )
                except ValueError:
                    pass
        if timestamps:
            round_time_ranges.append(
                (round_num, min(timestamps), max(timestamps))
            )

    # Assign SQLite messages to rounds by created_at timestamp.
    # SQLite stores time_created as epoch milliseconds, while
    # round_time_ranges are in epoch seconds (from datetime.timestamp()).
    sqlite_by_round: dict[int, list[dict[str, Any]]] = {}
    if sqlite_messages and round_time_ranges:
        for msg in sqlite_messages:
            msg_ts = msg.get("created_at")
            if msg_ts is None:
                continue
            try:
                ts_val = float(msg_ts) / 1000.0  # ms → seconds
            except (TypeError, ValueError):
                continue
            # Find which round this message belongs to
            assigned = False
            for round_num, start, end in round_time_ranges:
                # Allow some margin (messages may arrive slightly before
                # the first protocol event or after the last)
                if start - 30 <= ts_val <= end + 30:
                    sqlite_by_round.setdefault(round_num, []).append(msg)
                    assigned = True
                    break
            if not assigned:
                # If before all rounds, assign to first round
                if round_time_ranges and ts_val < round_time_ranges[0][1]:
                    sqlite_by_round.setdefault(
                        round_time_ranges[0][0], []
                    ).append(msg)
                # If after all rounds, assign to last round
                elif round_time_ranges and ts_val > round_time_ranges[-1][2]:
                    sqlite_by_round.setdefault(
                        round_time_ranges[-1][0], []
                    ).append(msg)

    merged_records: list[dict[str, Any]] = []
    merged_timings: dict[str, Any] = {
        "tool_calls_count": 0,
        "tool_calls_duration_seconds": 0.0,
        "llm_steps_count": 0,
        "llm_tokens": {"input": 0, "output": 0, "reasoning": 0},
    }
    all_session_ids: list[str] = []

    # Build a lookup for round total duration.
    # Prefer trace-meta.json started_at/finished_at (includes platform prep
    # time before first protocol event), fall back to protocol timestamps.
    round_total_dur: dict[int, float] = {}
    round_bounds: dict[int, tuple[Optional[datetime], Optional[datetime]]] = {}
    for round_num, round_dir in round_dirs:
        round_meta_path = node_dir / "attempts" / str(round_num) / "trace-meta.json"
        round_meta = _load_trace_meta(round_meta_path.parent)
        if round_meta:
            started = round_meta.get("started_at")
            finished = round_meta.get("finished_at")
            if started and finished:
                try:
                    start_dt = datetime.fromisoformat(started)
                    end_dt = datetime.fromisoformat(finished)
                    round_total_dur[round_num] = round(
                        (end_dt - start_dt).total_seconds(), 1
                    )
                    round_bounds[round_num] = (start_dt, end_dt)
                except (ValueError, TypeError):
                    pass
    # For single-round executions (no attempt dirs), or when root is
    # an additional round (cancel + resume), use the root trace-meta.json.
    root_meta = _load_trace_meta(node_dir)
    if root_meta:
        started = root_meta.get("started_at")
        finished = root_meta.get("finished_at")
        if started:
            try:
                start_dt = datetime.fromisoformat(started)
                end_dt = None
                if finished:
                    end_dt = datetime.fromisoformat(finished)
                # Find the round number that corresponds to root
                root_round_num = None
                for rd in rounds_data:
                    if rd[1] == node_dir:
                        root_round_num = rd[0]
                        break
                if root_round_num is not None:
                    if end_dt:
                        round_total_dur[root_round_num] = round(
                            (end_dt - start_dt).total_seconds(), 1
                        )
                    round_bounds[root_round_num] = (start_dt, end_dt)
            except (ValueError, TypeError):
                pass
    # Fallback: use protocol timestamp ranges for rounds without trace-meta
    for round_num, start, end in round_time_ranges:
        if round_num not in round_total_dur:
            round_total_dur[round_num] = round(end - start, 1)
        if round_num not in round_bounds:
            round_bounds[round_num] = (
                datetime.fromtimestamp(start, tz=timezone.utc) if start else None,
                datetime.fromtimestamp(end, tz=timezone.utc) if end else None,
            )

    for round_num, _, proto_records, proto_timings, round_prompt in rounds_data:
        # Build per-round timings summary for the separator row
        round_tool_count = int(proto_timings.get("tool_calls_count", 0))
        round_tool_dur = round(
            float(proto_timings.get("tool_calls_duration_seconds", 0)), 1
        )
        round_llm_steps = int(proto_timings.get("llm_steps_count", 0))
        round_tokens = proto_timings.get("llm_tokens") or {}
        round_tokens_summary = None
        if isinstance(round_tokens, Mapping) and any(round_tokens.values()):
            round_tokens_summary = {
                "input": int(round_tokens.get("input", 0)),
                "output": int(round_tokens.get("output", 0)),
                "reasoning": int(round_tokens.get("reasoning", 0)),
            }
        # Build prompt preview for this round
        prompt_raw = (round_prompt or {}).get("raw", "") if round_prompt else ""
        prompt_skill = (round_prompt or {}).get("loaded_skill") if round_prompt else None
        # Insert round separator with per-round timings and prompt
        merged_records.append({
            "id": f"round_sep_{round_num}",
            "role": "round-separator",
            "round": round_num,
            "duration_seconds": round_total_dur.get(round_num),
            "tool_calls_count": round_tool_count,
            "tool_calls_duration_seconds": round_tool_dur,
            "llm_steps_count": round_llm_steps,
            "llm_tokens": round_tokens_summary,
            "prompt": prompt_raw or None,
            "prompt_skill": prompt_skill,
            "parts": [],
        })
        # Use SQLite messages for this round if available, else protocol
        round_sqlite = sqlite_by_round.get(round_num)
        if round_sqlite:
            merged_records.extend(round_sqlite)
        else:
            merged_records.extend(proto_records)
        # Merge timings (always from protocol, SQLite doesn't have step tokens)
        for key in ("tool_calls_count", "tool_calls_duration_seconds", "llm_steps_count"):
            merged_timings[key] += proto_timings.get(key, 0)
        tokens = proto_timings.get("llm_tokens") or {}
        if isinstance(tokens, Mapping):
            for k in merged_timings["llm_tokens"]:
                merged_timings["llm_tokens"][k] += tokens.get(k, 0)
        sid = proto_timings.get("session_id")
        if isinstance(sid, str) and sid.strip():
            all_session_ids.append(sid.strip())

    # Round durations
    merged_timings["tool_calls_duration_seconds"] = round(
        merged_timings["tool_calls_duration_seconds"], 3
    )
    if all_session_ids:
        merged_timings["session_id"] = all_session_ids[-1]
        merged_timings["all_session_ids"] = all_session_ids

    # Compute total wall-clock duration: sum of all per-round durations
    # (from trace-meta.json started_at/finished_at)
    if round_total_dur:
        merged_timings["total_duration_seconds"] = round(
            sum(round_total_dur.values()), 1
        )

    return merged_records, merged_timings, round_bounds


def _load_trace_meta(node_dir: Path) -> Optional[dict[str, Any]]:
    """Load trace-meta.json if it exists."""
    meta_path = node_dir / "trace-meta.json"
    if not meta_path.is_file():
        return None
    try:
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _load_prompt(node_dir: Path) -> Optional[dict[str, Any]]:
    """Load and parse prompt.md."""
    prompt_path = node_dir / "prompt.md"
    if not prompt_path.is_file():
        return None
    try:
        text = prompt_path.read_text(encoding="utf-8")
    except OSError:
        return None
    return _parse_prompt(text)


def _try_load_sqlite_conversation(
    adapter_name: Optional[str],
    session_id: Optional[str],
    registry: AgentAdapterRegistry,
) -> Optional[dict[str, Any]]:
    """Attempt to load full conversation from Agent SQLite.

    Returns None if adapter or session is unavailable.
    """
    if not adapter_name or not session_id:
        return None
    try:
        adapter = registry.get(adapter_name)
    except Exception:
        return None
    database_path = adapter.session_database_path()
    if database_path is None or not database_path.is_file():
        return None
    try:
        return load_agent_session_conversation(
            database_path,
            session_id,
            redact_text=adapter.redact_sensitive_text,
        )
    except Exception:
        return None


def build_node_trace(
    node_dir: Path,
    *,
    adapter_registry: AgentAdapterRegistry,
) -> dict[str, Any]:
    """Assemble the complete trace data for a node.

    Strategy:
    1. Load trace-meta.json for basic info (adapter, skill, timings)
    2. Load prompt.md for prompt info
    3. Collect protocol.jsonl across all attempts (multi-round) with separators
    4. Try Agent SQLite for full conversation (system/user/assistant/tool)
    5. Fallback to multi-round protocol.jsonl for partial conversation
    6. Merge timings from both sources
    """
    node_id = node_dir.name

    # 1. trace-meta.json
    meta = _load_trace_meta(node_dir) or {}

    # 2. prompt.md
    prompt = _load_prompt(node_dir)

    # 3. Try SQLite conversation (from final round session)
    adapter_name = meta.get("adapter")
    # Quick scan to get session_id for SQLite
    _quick_proto_path = node_dir / "protocol.jsonl"
    _quick_msgs, _quick_timings = _parse_protocol_jsonl(_quick_proto_path)
    session_id = meta.get("session_id") or _quick_timings.get("session_id")
    sqlite_conversation = _try_load_sqlite_conversation(
        adapter_name, session_id, adapter_registry
    )
    sqlite_messages = None
    if sqlite_conversation and sqlite_conversation.get("messages"):
        sqlite_messages = sqlite_conversation["messages"]

    # 4. Collect multi-round records, passing SQLite messages for full roles
    multi_round_messages, multi_round_timings, round_bounds = _collect_multi_round_messages(
        node_dir, sqlite_messages=sqlite_messages
    )

    # Determine messages and trace source
    has_multi_rounds = any(
        m.get("role") == "round-separator" for m in multi_round_messages
    )
    if has_multi_rounds:
        messages = multi_round_messages
        trace_source = "agent_sqlite" if sqlite_messages else "protocol_jsonl"
        trace_completeness = "full" if sqlite_messages else "partial"
    elif sqlite_messages:
        messages = sqlite_messages
        trace_source = "agent_sqlite"
        trace_completeness = "full"
    else:
        messages = multi_round_messages
        trace_source = "protocol_jsonl"
        trace_completeness = "partial"

    # Merge timings
    timings: dict[str, Any] = {}
    timings.update(multi_round_timings)
    if sqlite_conversation:
        # SQLite doesn't have step-level tokens, keep protocol's
        timings.setdefault("llm_tokens", {})
    timings["session_id"] = session_id

    # Build skills/mcp/companion from meta + prompt
    skills: list[dict[str, Any]] = []
    skill_name = meta.get("skill") or (prompt or {}).get("loaded_skill")
    skill_path = (prompt or {}).get("loaded_skill_path")
    if skill_name:
        skills.append({"name": skill_name, "path": skill_path or ""})

    # MCP servers: prefer trace-meta.json (available early during execution),
    # fall back to empty list.
    meta_mcp = meta.get("mcp_servers")
    mcp_servers: list[dict[str, Any]] = []
    if isinstance(meta_mcp, list):
        for m in meta_mcp:
            if isinstance(m, Mapping):
                entry: dict[str, Any] = {"name": str(m.get("name", ""))}
                if "enabled" in m:
                    entry["enabled"] = bool(m.get("enabled", True))
                mcp_servers.append(entry)

    # Companion agents: merge trace-meta.json (from skill LoadedSkill) and
    # prompt.md parsed names, deduplicating by name.
    companion_agents: list[dict[str, Any]] = []
    seen_companion: set[str] = set()
    meta_companions = meta.get("companion_agents")
    if isinstance(meta_companions, list):
        for c in meta_companions:
            if isinstance(c, Mapping):
                name = str(c.get("name", "")).strip()
                if name and name not in seen_companion:
                    seen_companion.add(name)
                    companion_agents.append({"name": name, "source": "trace-meta.json"})
    companion_available = (prompt or {}).get(
        "companion_agents_available", []
    )
    for name in companion_available:
        if name not in seen_companion:
            seen_companion.add(name)
            companion_agents.append({"name": name, "source": "prompt.md"})

    result: dict[str, Any] = {
        "node_id": node_id,
        "node_type": meta.get("node_type", ""),
        "adapter": adapter_name,
        "session_id": session_id,
        "started_at": meta.get("started_at"),
        "finished_at": meta.get("finished_at"),
        "duration_seconds": None,
        "exit_code": meta.get("exit_code"),
        "trace_source": trace_source,
        "trace_completeness": trace_completeness,
        "skills": skills,
        "mcp_servers": mcp_servers,
        "companion_agents": companion_agents,
        "timings": timings,
    }

    # Calculate duration: prefer multi-round total (first round start →
    # last round end), fall back to trace-meta.json started_at/finished_at
    # (which only covers the final round due to _finalize_trace_meta overwrite)
    total_dur = multi_round_timings.get("total_duration_seconds")
    if total_dur is not None:
        result["duration_seconds"] = total_dur
    else:
        started = meta.get("started_at")
        finished = meta.get("finished_at")
        if started and finished:
            try:
                start_dt = datetime.fromisoformat(started)
                end_dt = datetime.fromisoformat(finished)
                result["duration_seconds"] = round(
                    (end_dt - start_dt).total_seconds(), 1
                )
            except (ValueError, TypeError):
                pass

    # 5. Extract adapter diagnostics (WARN/ERROR from internal logs)
    #    Distribute to the matching round-separator's diagnostics field.
    if adapter_name and session_id:
        try:
            adapter = adapter_registry.get(adapter_name)
            # Extract all diagnostics — don't filter by root trace-meta
            # time bounds (that only covers the final round). Per-round
            # filtering happens below using round_bounds.
            diagnostics = adapter.extract_diagnostics(session_id)
        except (KeyError, ValueError, OSError, AttributeError):
            logging.debug(
                "diagnostics extraction failed for %s/%s",
                adapter_name,
                session_id,
                exc_info=True,
            )
            diagnostics = []
        if diagnostics and round_bounds:
            # Check if messages have round-separators to attach to
            has_separators = any(
                m.get("role") == "round-separator" for m in messages
            )
            if has_separators:
                # Assign each diagnostic to its round by timestamp
                for diag in diagnostics:
                    diag_ts = _parse_iso_ts(diag.get("timestamp"))
                    assigned_round = None
                    # First try precise timestamp-based assignment
                    if diag_ts:
                        for rn, (rb_start, rb_end) in round_bounds.items():
                            if rb_start and rb_end:
                                # Normalize both to naive UTC for comparison
                                rb_s = rb_start.astimezone(timezone.utc).replace(tzinfo=None) if rb_start.tzinfo else rb_start
                                rb_e = rb_end.astimezone(timezone.utc).replace(tzinfo=None) if rb_end.tzinfo else rb_end
                                dt_s = diag_ts.astimezone(timezone.utc).replace(tzinfo=None) if diag_ts.tzinfo else diag_ts
                                if rb_s <= dt_s <= rb_e:
                                    assigned_round = rn
                                    break
                        if assigned_round is None:
                            # Fallback: assign to last round if after all
                            # bounds, or first round if before all bounds.
                            all_ends = [
                                (rn, rb[1])
                                for rn, rb in round_bounds.items()
                                if rb[1]
                            ]
                            if all_ends:
                                max_rn, max_end_val = max(
                                    all_ends,
                                    key=lambda x: x[1].astimezone(timezone.utc).replace(tzinfo=None) if x[1].tzinfo else x[1],
                                )
                                dt_s = diag_ts.astimezone(timezone.utc).replace(tzinfo=None) if diag_ts.tzinfo else diag_ts
                                max_end_utc = max_end_val.astimezone(timezone.utc).replace(tzinfo=None) if max_end_val.tzinfo else max_end_val
                                if dt_s > max_end_utc:
                                    assigned_round = max_rn
                    # If no timestamp or didn't match any bounds,
                    # assign to the last round (most likely the
                    # active round where diagnostics are generated).
                    if assigned_round is None:
                        assigned_round = max(round_bounds.keys()) if round_bounds else 1
                    for msg in messages:
                        if (
                            msg.get("role") == "round-separator"
                            and msg.get("round") == assigned_round
                        ):
                            msg.setdefault("diagnostics", []).append({
                                "level": str(diag.get("level", "WARN")).lower(),
                                "message": diag.get("message", ""),
                                "timestamp": diag.get("timestamp"),
                            })
                            break
            else:
                # No round-separators (e.g. single-round SQLite) —
                # insert a synthetic round-1 separator at the front so
                # the frontend can render the diagnostics badge.
                if messages:
                    sep: dict[str, Any] = {
                        "id": "round_sep_1",
                        "role": "round-separator",
                        "round": 1,
                        "parts": [],
                    }
                    for diag in diagnostics:
                        sep.setdefault("diagnostics", []).append({
                            "level": str(diag.get("level", "WARN")).lower(),
                            "message": diag.get("message", ""),
                            "timestamp": diag.get("timestamp"),
                        })
                    messages.insert(0, sep)

    if prompt:
        result["prompt"] = prompt

    result["messages"] = messages

    return result


def _parse_iso_ts(ts: Any) -> Optional[datetime]:
    """Parse an ISO timestamp string into a datetime, or None."""
    if not isinstance(ts, str) or not ts:
        return None
    try:
        return datetime.fromisoformat(ts)
    except (ValueError, TypeError):
        return None
