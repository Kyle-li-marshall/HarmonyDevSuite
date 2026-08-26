"""Read task-scoped conversations from OpenCode-family local session stores."""
from __future__ import annotations

import json
import re
import sqlite3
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
        messages.append(
            {
                "id": str(row["id"]),
                "role": str(raw_message.get("role") or "assistant"),
                "agent": str(raw_message.get("agent") or session["agent"] or ""),
                "created_at": row["time_created"],
                "parts": message_parts,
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
