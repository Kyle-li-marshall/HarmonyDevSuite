"""Import Claude transcript/stream events without retaining message content."""

from __future__ import annotations

import datetime as dt
import json
import sqlite3

from .telemetry import TOKEN_FIELDS, metrics_root, utc_now
from .util import AgentError, digest, file_hash, file_lock, json_text

MODEL_STAGES = (
    "planning",
    "source_review",
    "binding",
    "calibration",
    "materialization",
    "diagnosis",
    "repair",
    "review",
    "shared",
)


def timestamp(value):
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("Timezone required")
        return parsed.timestamp()
    except (ValueError, TypeError, AttributeError) as exc:
        raise AgentError("invalid_timestamp", "Use an ISO-8601 timestamp with timezone") from exc


def usage_db(config):
    root = metrics_root(config)
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "model_usage.sqlite")
    db.execute(
        "CREATE TABLE IF NOT EXISTS requests(session TEXT, message TEXT, stage TEXT, "
        "case_id TEXT, content TEXT, PRIMARY KEY(session,message))"
    )
    db.execute("CREATE TABLE IF NOT EXISTS imports(id TEXT PRIMARY KEY,content TEXT NOT NULL)")
    db.execute(
        "CREATE TABLE IF NOT EXISTS session_totals(session TEXT PRIMARY KEY, stage TEXT, "
        "case_id TEXT, content TEXT NOT NULL)"
    )
    return db


def import_usage(config, path, stage, case_id, session_id=None, start=None, end=None):
    from .benchmark import validate_model_scope, verify

    if not config.metrics_enabled:
        raise AgentError("metrics_disabled", "Enable metrics before importing model usage")
    validate_model_scope(config, case_id)
    if config.experiment_lock:
        verify(config, source=False)
    if stage not in MODEL_STAGES or not case_id:
        raise AgentError("invalid_usage_scope", "Specify a model stage and case ID")
    lower, upper = timestamp(start) if start else None, timestamp(end) if end else None
    if lower is not None and upper is not None and lower > upper:
        raise AgentError("invalid_usage_scope", "Start must precede end")
    messages = {}
    totals = {}
    result_models = {}
    incomplete_tail = False
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError as exc:
                if not line.endswith("\n"):
                    incomplete_tail = True
                    break  # A killed process may leave a partial final JSON event.
                raise AgentError("invalid_usage_log", f"Invalid JSON at line {number}") from exc
            if not isinstance(row, dict):
                raise AgentError("invalid_usage_log", "Expected JSON objects in usage log")
            if row.get("type") == "result" and lower is None and upper is None:
                actual_session = row.get("session_id", row.get("sessionId"))
                usage = row.get("usage")
                if (
                    not actual_session
                    or not isinstance(usage, dict)
                    or not all(key in usage for key in ("input_tokens", "output_tokens"))
                ):
                    continue
                if not isinstance(actual_session, str):
                    raise AgentError("invalid_usage_log", "Result needs a session ID string")
                if session_id and actual_session != session_id:
                    raise AgentError("usage_session_mismatch", "Result belongs to another session")
                values = {key: usage.get(key) for key in TOKEN_FIELDS}
                if any(
                    value is not None and (type(value) is not int or value < 0)
                    for value in values.values()
                ):
                    raise AgentError("invalid_usage_log", "Usage must be a nonnegative integer")
                totals[actual_session] = values
                model_usage = row.get("modelUsage", {})
                result_models[actual_session] = (
                    list(model_usage) if isinstance(model_usage, dict) else []
                )
            if row.get("type") != "assistant":
                continue
            stamp = row.get("timestamp")
            if lower is not None or upper is not None:
                if stamp is None:
                    raise AgentError("invalid_usage_log", "Time filtering requires timestamps")
                at = timestamp(stamp)
                if (lower is not None and at < lower) or (upper is not None and at > upper):
                    continue
            actual_session = row.get("sessionId", row.get("session_id"))
            if actual_session and session_id and actual_session != session_id:
                raise AgentError("usage_session_mismatch", "Transcript belongs to another session")
            session = actual_session or session_id
            message = row.get("message", {})
            if not isinstance(message, dict):
                raise AgentError("invalid_usage_log", "Assistant message must be an object")
            message_id = message.get("id")
            if (
                not isinstance(session, str)
                or not session
                or not isinstance(message_id, str)
                or not message_id
            ):
                raise AgentError(
                    "invalid_usage_log", "Assistant events need session and message IDs"
                )
            usage = message.get("usage") or {}
            if not isinstance(usage, dict):
                raise AgentError("invalid_usage_log", "Usage must be an object")
            if config.experiment_lock and not message.get("model"):
                raise AgentError(
                    "experiment_model_unknown", "A model ID is required for the frozen experiment"
                )
            validate_model_scope(config, case_id, message.get("model"))
            values = {}
            for key in TOKEN_FIELDS:
                value = usage.get(key)
                if value is not None and (type(value) is not int or value < 0):
                    raise AgentError("invalid_usage_log", "Usage must be a nonnegative integer")
                values[key] = value
            entry = messages.setdefault(
                (session, message_id),
                {
                    "model": message.get("model"),
                    "first_observed_at": stamp,
                    "last_observed_at": stamp,
                    **dict.fromkeys(TOKEN_FIELDS),
                },
            )
            if entry["model"] != message.get("model"):
                raise AgentError("usage_conflict", "Model changed for the same message ID")
            entry["last_observed_at"] = stamp
            # Repeated stream blocks share a message ID; partial counters may grow.
            for key, value in values.items():
                if value is not None:
                    entry[key] = max(value, entry[key] or 0)
    for session, values in totals.items():
        models = set(result_models.get(session, [])) | {
            entry["model"]
            for (source_session, _), entry in messages.items()
            if source_session == session and entry["model"]
        }
        if config.experiment_lock and not models:
            raise AgentError("experiment_model_unknown", "Session totals need a known model")
        for model in models:
            validate_model_scope(config, case_id, model)
        values["models"] = sorted(models)
    provenance = {
        "experiment_id": config.experiment_id,
        "file": str(path.resolve()),
        "sha256": file_hash(path),
        "stage": stage,
        "case_id": case_id,
        "session_id": session_id,
        "start": start,
        "end": end,
        "messages_seen": len(messages),
        "session_totals_seen": len(totals),
        "incomplete_tail": incomplete_tail,
    }
    # Parse logs outside the lock; only the short shared SQLite write is serialized.
    with file_lock(metrics_root(config) / "usage-writer.lock", wait=True):
        inserted, updated = store_usage(config, messages, provenance, stage, case_id, totals)
    return {
        "messages_seen": len(messages),
        "inserted": inserted,
        "updated": updated,
        "status": ("partial" if incomplete_tail else "imported")
        if messages or totals
        else "unavailable",
        "session_totals_seen": len(totals),
        "incomplete_tail": incomplete_tail,
        "stage": stage,
        "case_id": case_id,
    }


def store_usage(config, messages, provenance, stage, case_id, totals=None):
    db = usage_db(config)
    inserted = updated = 0
    try:
        with db:
            for session in {key[0] for key in messages} | set(totals or {}):
                scopes = db.execute(
                    "SELECT stage,case_id FROM session_totals WHERE session=?",
                    (session,),
                ).fetchall()
                if session in (totals or {}):
                    scopes.extend(
                        db.execute(
                            "SELECT stage,case_id FROM requests WHERE session=?", (session,)
                        ).fetchall()
                    )
                if any(scope != (stage, case_id) for scope in scopes):
                    raise AgentError(
                        "usage_scope_conflict", "Session already belongs to another step/case"
                    )
            for (session, message), entry in messages.items():
                old = db.execute(
                    "SELECT stage,case_id,content FROM requests WHERE session=? AND message=?",
                    (session, message),
                ).fetchone()
                if old and (old[0], old[1]) != (stage, case_id):
                    raise AgentError(
                        "usage_scope_conflict",
                        "A model request already belongs to another step/case",
                    )
                if old:
                    previous = json.loads(old[2])
                    if previous["model"] != entry["model"]:
                        raise AgentError("usage_conflict", "Model changed for an imported request")
                    for key in TOKEN_FIELDS:
                        known = [v for v in (previous[key], entry[key]) if v is not None]
                        entry[key] = max(known) if known else None
                    entry["first_observed_at"] = previous["first_observed_at"]
                payload = json_text(entry)
                if old and old[2] == payload:
                    continue
                db.execute(
                    "INSERT OR REPLACE INTO requests VALUES(?,?,?,?,?)",
                    (session, message, stage, case_id, payload),
                )
                inserted += old is None
                updated += old is not None
            for session, entry in (totals or {}).items():
                old = db.execute(
                    "SELECT content FROM session_totals WHERE session=?", (session,)
                ).fetchone()
                previous = json.loads(old[0]) if old else {}
                merged = {}
                for key in TOKEN_FIELDS:
                    known = [
                        value for value in (entry[key], previous.get(key)) if value is not None
                    ]
                    merged[key] = max(known) if known else None
                merged["models"] = sorted(
                    set(entry.get("models", [])) | set(previous.get("models", []))
                )
                db.execute(
                    "INSERT OR REPLACE INTO session_totals VALUES(?,?,?,?)",
                    (session, stage, case_id, json_text(merged)),
                )
            db.execute(
                "INSERT OR IGNORE INTO imports VALUES(?,?)",
                (digest(provenance), json_text({**provenance, "imported_at": utc_now()})),
            )
    finally:
        db.close()
    return inserted, updated


def usage_summary(config):
    path = metrics_root(config) / "model_usage.sqlite"
    if not path.exists():
        return {"status": "unavailable", "requests": 0, "steps": []}
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    groups = {}
    sessions = {}
    imports = []
    try:
        imports = [json.loads(row[0]) for row in db.execute("SELECT content FROM imports")]
        if any(row["experiment_id"] != config.experiment_id for row in imports):
            raise AgentError("metrics_experiment_mismatch", "Usage belongs to another experiment")
        for session, stage, case_id, content in db.execute(
            "SELECT session,stage,case_id,content FROM requests"
        ):
            entry = json.loads(content)
            session_values = sessions.setdefault(session, dict.fromkeys(TOKEN_FIELDS, 0))
            group = groups.setdefault(
                (stage, case_id),
                {
                    "stage": stage,
                    "case_id": case_id,
                    "requests": 0,
                    "reported_totals": dict.fromkeys(TOKEN_FIELDS, 0),
                    "missing_field_requests": dict.fromkeys(TOKEN_FIELDS, 0),
                    "models": [],
                },
            )
            if entry["model"] not in group["models"]:
                group["models"].append(entry["model"])
            group["requests"] += 1
            for key in TOKEN_FIELDS:
                if entry[key] is None:
                    group["missing_field_requests"][key] += 1
                else:
                    group["reported_totals"][key] += entry[key]
                    session_values[key] += entry[key]
        # Older databases remain readable. Session totals replace missing/zero stream
        # counters per field; they are never added on top of the same session's messages.
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='session_totals'").fetchone():
            for session, stage, case_id, content in db.execute("SELECT * FROM session_totals"):
                entry = json.loads(content)
                group = groups.setdefault(
                    (stage, case_id),
                    {
                        "stage": stage,
                        "case_id": case_id,
                        "requests": 0,
                        "reported_totals": dict.fromkeys(TOKEN_FIELDS, 0),
                        "missing_field_requests": dict.fromkeys(TOKEN_FIELDS, 0),
                        "models": [],
                    },
                )
                observed = sessions.get(session, dict.fromkeys(TOKEN_FIELDS, 0))
                for model in entry.get("models", []):
                    if model not in group["models"]:
                        group["models"].append(model)
                used = []
                for key in TOKEN_FIELDS:
                    if entry[key] is not None and entry[key] >= observed[key]:
                        group["reported_totals"][key] += entry[key] - observed[key]
                        used.append(key)
                group.setdefault("session_total_sources", []).append(
                    {
                        "session_id": session,
                        "fields": used,
                        "source": "result.usage",
                        "message_count_known": session in sessions,
                        "missing_fields": [key for key in TOKEN_FIELDS if entry[key] is None],
                    }
                )
    finally:
        db.close()
    for group in groups.values():
        partial = any(group["missing_field_requests"].values()) or any(
            source["missing_fields"] or not source["message_count_known"]
            for source in group.get("session_total_sources", [])
        )
        group["status"] = "partial" if partial else "reported"
    return {
        "status": "provider_reported" if groups else "unavailable",
        "requests": sum(g["requests"] for g in groups.values()),
        "steps": list(groups.values()),
        "imports": imports,
    }
