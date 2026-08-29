"""Read task-scoped conversations from OpenCode-family local session stores."""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Optional


SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{3,160}$")
MAX_PART_TEXT_CHARS = 80_000


class AgentSessionStoreError(RuntimeError):
    """The local agent session store could not be read safely."""


def _bounded_text(value: Any) -> tuple[str, bool]:
    text = str(value or "")
    if len(text) <= MAX_PART_TEXT_CHARS:
        return text, False
    return text[:MAX_PART_TEXT_CHARS], True


def _redact_value(
    value: Any,
    redact_text: Callable[[str], str],
) -> Any:
    serialized = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    redacted = redact_text(serialized)
    try:
        return json.loads(redacted)
    except json.JSONDecodeError:
        return redacted


def _normalize_part(
    raw: Mapping[str, Any],
    redact_text: Callable[[str], str],
) -> Optional[dict[str, Any]]:
    part_type = str(raw.get("type") or "").strip().lower()
    if part_type in {"step-start", "step-finish", "snapshot"}:
        return None

    normalized: dict[str, Any] = {"type": part_type or "unknown"}

    # Extract duration from time {start, end} — for text/reasoning it's at
    # the top level, for tool it's nested under state.time
    time_obj = raw.get("time")
    if not isinstance(time_obj, Mapping):
        state_preview = raw.get("state")
        if isinstance(state_preview, Mapping):
            time_obj = state_preview.get("time")
    if isinstance(time_obj, Mapping):
        start_ms = time_obj.get("start")
        end_ms = time_obj.get("end")
        if isinstance(start_ms, (int, float)) and isinstance(end_ms, (int, float)):
            normalized["duration_seconds"] = round(
                max(float(end_ms) - float(start_ms), 0.0) / 1000, 3
            )

    if part_type in {"text", "reasoning"}:
        text, truncated = _bounded_text(raw.get("text"))
        normalized["text"] = redact_text(text)
        if truncated:
            normalized["truncated"] = True
        return normalized

    if part_type == "tool":
        state = raw.get("state")
        if not isinstance(state, Mapping):
            state = {}
        normalized.update(
            {
                "tool": str(raw.get("tool") or "tool"),
                "status": str(state.get("status") or "unknown"),
                "title": str(
                    state.get("title")
                    or state.get("description")
                    or raw.get("tool")
                    or "tool"
                ),
            }
        )
        for key in ("input", "output", "error"):
            value = state.get(key)
            if value in (None, "", {}, []):
                continue
            if isinstance(value, str):
                text, truncated = _bounded_text(value)
                normalized[key] = redact_text(text)
                if truncated:
                    normalized[f"{key}_truncated"] = True
            else:
                normalized[key] = _redact_value(value, redact_text)
        return normalized

    for key in ("text", "filename", "mime", "url"):
        value = raw.get(key)
        if value not in (None, ""):
            text, truncated = _bounded_text(value)
            normalized[key] = redact_text(text)
            if truncated:
                normalized["truncated"] = True
    return normalized if len(normalized) > 1 else None


def load_agent_session_conversation(
    database_path: Path,
    session_id: str,
    *,
    redact_text: Callable[[str], str],
) -> Optional[dict[str, Any]]:
    """Load one exact session without traversing unrelated global sessions."""
    normalized_session_id = str(session_id or "").strip()
    if not SESSION_ID_RE.fullmatch(normalized_session_id):
        raise AgentSessionStoreError("invalid agent session id")
    resolved_database = database_path.expanduser().resolve()
    if not resolved_database.is_file():
        return None

    try:
        connection = sqlite3.connect(
            f"file:{resolved_database}?mode=ro",
            uri=True,
            timeout=2,
        )
        connection.row_factory = sqlite3.Row
        session = connection.execute(
            """
            SELECT id, parent_id, title, agent, model, time_created, time_updated
            FROM session
            WHERE id = ?
            """,
            (normalized_session_id,),
        ).fetchone()
        if session is None:
            return None
        message_rows = connection.execute(
            """
            SELECT id, time_created, data
            FROM message
            WHERE session_id = ?
            ORDER BY time_created, id
            """,
            (normalized_session_id,),
        ).fetchall()
        part_rows = connection.execute(
            """
            SELECT id, message_id, time_created, data
            FROM part
            WHERE session_id = ?
            ORDER BY time_created, id
            """,
            (normalized_session_id,),
        ).fetchall()
    except sqlite3.Error as exc:
        raise AgentSessionStoreError(
            f"cannot read agent session store: {exc}"
        ) from exc
    finally:
        if "connection" in locals():
            connection.close()

    parts_by_message: dict[str, list[dict[str, Any]]] = {}
    for row in part_rows:
        try:
            raw_part = json.loads(row["data"])
        except (TypeError, json.JSONDecodeError):
            continue
        if not isinstance(raw_part, Mapping):
            continue
        part = _normalize_part(raw_part, redact_text)
        if part is None:
            continue
        # Attach the part row's time_created so message assembly can
        # use per-part timestamps instead of the message placeholder time.
        part["_time_created"] = row["time_created"]
        parts_by_message.setdefault(str(row["message_id"]), []).append(part)

    messages: list[dict[str, Any]] = []
    for row in message_rows:
        try:
            raw_message = json.loads(row["data"])
        except (TypeError, json.JSONDecodeError):
            raw_message = {}
        if not isinstance(raw_message, Mapping):
            raw_message = {}
        message_parts = parts_by_message.get(str(row["id"]), [])
        if not message_parts:
            continue
        # Convert SQLite time_created (epoch ms) to ISO timestamp.
        # Use the message's time_created as fallback; per-part overrides below.
        msg_ts_raw = row["time_created"]
        msg_timestamp_str: Optional[str] = None
        if isinstance(msg_ts_raw, (int, float)):
            msg_timestamp_str = datetime.fromtimestamp(
                msg_ts_raw / 1000, tz=timezone.utc
            ).astimezone().isoformat()
        # Split a message into multiple list rows when it mixes reasoning/text
        # with tool calls, so each tool gets its own clickable entry on the
        # left side. Pure text/reasoning messages stay as a single row.
        text_parts = [p for p in message_parts if p.get("type") in ("text", "reasoning")]
        tool_parts = [p for p in message_parts if p.get("type") == "tool"]
        other_parts = [p for p in message_parts if p.get("type") not in ("text", "reasoning", "tool")]
        agent_name = str(raw_message.get("agent") or session["agent"] or "")
        db_role = str(raw_message.get("role") or "assistant")
        row_id = str(row["id"])

        def _part_timestamp(part: dict[str, Any]) -> Optional[str]:
            """Prefer the part's own time_created; fall back to message time."""
            pts = part.pop("_time_created", None)
            if isinstance(pts, (int, float)):
                return datetime.fromtimestamp(
                    pts / 1000, tz=timezone.utc
                ).astimezone().isoformat()
            return msg_timestamp_str

        if text_parts or other_parts:
            display_parts = text_parts + other_parts
            first_dur = next(
                (p.get("duration_seconds") for p in display_parts if p.get("duration_seconds") is not None),
                None,
            )
            # Use the first display part's time_created for the row timestamp
            ts_str = _part_timestamp(display_parts[0]) if display_parts else msg_timestamp_str
            # Clean up _time_created from remaining parts so it doesn't leak
            for p in display_parts[1:]:
                p.pop("_time_created", None)
            messages.append(
                {
                    "id": row_id,
                    "role": db_role,
                    "agent": agent_name,
                    "created_at": row["time_created"],
                    "timestamp": ts_str,
                    "duration_seconds": first_dur,
                    "parts": display_parts,
                }
            )
        for idx, tp in enumerate(tool_parts):
            ts_str = _part_timestamp(tp)
            messages.append(
                {
                    "id": f"{row_id}__tool_{idx}",
                    "role": "tool",
                    "agent": agent_name,
                    "created_at": row["time_created"],
                    "timestamp": ts_str,
                    "duration_seconds": tp.get("duration_seconds"),
                    "parts": [tp],
                }
            )

    raw_model = session["model"]
    try:
        model = json.loads(raw_model) if raw_model else None
    except (TypeError, json.JSONDecodeError):
        model = raw_model
    return {
        "session_id": normalized_session_id,
        "parent_session_id": session["parent_id"],
        "title": session["title"],
        "agent_name": session["agent"],
        "model": _redact_value(model, redact_text) if model else None,
        "created_at": session["time_created"],
        "updated_at": session["time_updated"],
        "messages": messages,
    }


def list_agent_child_sessions(
    database_path: Path,
    parent_session_id: str,
) -> list[dict[str, Any]]:
    """List only direct children of one task-owned parent session."""
    normalized_parent_id = str(parent_session_id or "").strip()
    if not SESSION_ID_RE.fullmatch(normalized_parent_id):
        raise AgentSessionStoreError("invalid parent agent session id")
    resolved_database = database_path.expanduser().resolve()
    if not resolved_database.is_file():
        return []
    try:
        connection = sqlite3.connect(
            f"file:{resolved_database}?mode=ro",
            uri=True,
            timeout=2,
        )
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT id, parent_id, title, agent, time_created, time_updated
            FROM session
            WHERE parent_id = ?
            ORDER BY time_created, id
            """,
            (normalized_parent_id,),
        ).fetchall()
    except sqlite3.Error as exc:
        raise AgentSessionStoreError(
            f"cannot list child agent sessions: {exc}"
        ) from exc
    finally:
        if "connection" in locals():
            connection.close()
    return [
        {
            "session_id": row["id"],
            "parent_session_id": row["parent_id"],
            "title": row["title"],
            "agent_name": row["agent"],
            "created_at": row["time_created"],
            "updated_at": row["time_updated"],
        }
        for row in rows
    ]


def list_agent_sessions(
    database_path: Path,
    *,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """List recent sessions from the agent's local store, newest first."""
    resolved_database = database_path.expanduser().resolve()
    if not resolved_database.is_file():
        return []
    try:
        connection = sqlite3.connect(
            f"file:{resolved_database}?mode=ro",
            uri=True,
            timeout=2,
        )
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT id, parent_id, title, agent, time_created, time_updated
            FROM session
            ORDER BY time_updated DESC, time_created DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    except sqlite3.Error as exc:
        raise AgentSessionStoreError(
            f"cannot list agent sessions: {exc}"
        ) from exc
    finally:
        if "connection" in locals():
            connection.close()
    return [
        {
            "session_id": row["id"],
            "parent_session_id": row["parent_id"],
            "title": row["title"],
            "agent_name": row["agent"],
            "created_at": row["time_created"],
            "updated_at": row["time_updated"],
        }
        for row in rows
    ]
