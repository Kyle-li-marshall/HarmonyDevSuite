"""Focused, resumable CLI reads of canonical binding material; no model calls."""

from __future__ import annotations

import json
from collections import Counter

from ..evidence import service
from ..util import AgentError, digest, file_lock, read_json
from . import a2h_decisions

INTERFACE = "focused_cli_v1"
MAX_RESPONSE_BYTES = 12 * 1024
SECTIONS = (
    "overview",
    "case",
    "requirements",
    "requirement",
    "sources",
    "source",
    "changes",
    "navigation",
    "pending",
    "advance-schema",
    "finish-schema",
    "bindings-schema",
)


def receipt(result):
    """Keep full mutation results on disk; the model receives only a small receipt."""
    complete = result["completion"]
    return {
        **{key: result[key] for key in ("task_id", "revision", "status")},
        "coverage_plan_locked": result["coverage_plan_locked"],
        "ready": complete["ready"],
        "gap_count": len(complete["gaps"]),
        "invalidated_count": len(result.get("invalidated_parts", [])),
        "pending_explorations": result["pending_explorations"],
        "deferred_reads": result["deferred_reads"],
        "pending_operation_count": len(result["pending_operations"]),
        "idempotent": result.get("idempotent", False),
        "next": {"action": "context", "task_id": result["task_id"], "section": "changes"},
    }


def page(text, metadata, offset=0, content_digest=None):
    """Bound the actual pretty-printed UTF-8 response, including continuation metadata."""
    checksum = digest(text)
    if content_digest is not None and content_digest != checksum:
        raise AgentError(
            "a2h_context_changed", "Material changed; restart this section at offset 0"
        )
    if not 0 <= offset <= len(text) or (offset and not content_digest):
        raise AgentError("a2h_context_cursor", "Continuation requires a valid offset and digest")

    def render(end):
        return {
            **metadata,
            "digest": checksum,
            "offset": offset,
            "total_characters": len(text),
            "content": text[offset:end],
            "next": {
                **metadata,
                "offset": end,
                "content_digest": checksum,
            }
            if end < len(text)
            else None,
        }

    low, high = offset, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if (
            len((json.dumps(render(middle), ensure_ascii=False, indent=2) + "\n").encode())
            <= MAX_RESPONSE_BYTES
        ):
            low = middle
        else:
            high = middle - 1
    result = render(low)
    if (low == offset and offset < len(text)) or len(
        (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode()
    ) > MAX_RESPONSE_BYTES:
        raise AgentError("a2h_context_cursor", "Selectors exceed the response budget")
    return result


def read(
    config,
    task_id,
    section="overview",
    *,
    requirement=None,
    evidence=None,
    revision=None,
    offset=0,
    content_digest=None,
    start_line=None,
    max_lines=None,
    find=None,
):
    from .a2h import load_run

    root, _ = load_run(config, task_id)
    if section not in SECTIONS:
        raise AgentError("a2h_context_section", "Unknown context section")
    if offset and revision is None:
        raise AgentError("a2h_context_cursor", "Continuation requires the original revision")
    if revision is None:
        with file_lock(root / "decisions.lock"):
            state = a2h_decisions.load_state(root)
            a2h_decisions.view(config, root, state)
            revision = state["revision"]
    if revision < 0:
        raise AgentError("a2h_context_cursor", "Revision must be nonnegative")
    context = read_json(root / "views" / f"revision-{revision:04d}.json")
    requirements = {item["id"]: item for item in context["requirements"]}
    if requirement is not None and requirement not in requirements:
        raise AgentError("unknown_requirement", "Requirement does not belong to this task")
    if section == "requirement" and requirement is None:
        raise AgentError("unknown_requirement", "Select a requirement with --requirement")
    if section == "source" and evidence is None:
        raise AgentError("unknown_evidence", "Select a source with --evidence")
    if (start_line is not None and start_line < 1) or (max_lines is not None and max_lines < 1):
        raise AgentError("invalid_source_read", "Line selectors must be positive")
    if any(value is not None for value in (start_line, max_lines, find)) and section != "source":
        raise AgentError("invalid_source_read", "Line and find selectors apply only to source")
    metadata = {"task_id": task_id, "section": section, "revision": revision}
    metadata.update(
        {
            key: value
            for key, value in {
                "requirement": requirement,
                "evidence": evidence,
                "start_line": start_line,
                "max_lines": max_lines,
                "find": find,
            }.items()
            if value is not None
        }
    )
    value = select(
        config,
        root,
        context,
        requirements,
        section,
        requirement,
        evidence,
        start_line,
        max_lines,
        find,
    )
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)
    return page(text, metadata, offset, content_digest)


def select(
    config, root, context, requirements, section, requirement, evidence, start_line, max_lines, find
):
    if section == "case":
        return read_json(root / "case.json")
    if section.endswith("-schema"):
        return read_json(root / (section.replace("-", ".") + ".json"))
    if section == "overview":
        return {
            **{
                key: context[key]
                for key in (
                    "status",
                    "coverage_plan_locked",
                    "retrieval_status",
                    "completion_policy",
                )
            },
            "ready": context["completion"]["ready"],
            "requirement_count": len(requirements),
            "gap_counts": dict(Counter(gap["kind"] for gap in context["completion"]["gaps"])),
            "pending_explorations": len(context["pending_explorations"]),
            "deferred_reads": len(context["deferred_reads"]),
            "sections": SECTIONS,
        }
    if section == "requirements":
        return [
            {
                **{key: item[key] for key in ("id", "description", "source_ref", "required")},
                "part_statuses": dict(Counter(part["status"] for part in item["parts"])),
                "candidate_count": len(item["candidate_evidence_ids"]),
            }
            for item in requirements.values()
        ]
    if section == "requirement":
        return {
            "requirement": requirements[requirement],
            "gaps": [
                gap
                for gap in context["completion"]["gaps"]
                if gap.get("requirement_id") == requirement
            ],
            "candidate_associations_are_not_source_support": True,
        }
    if section == "pending":
        return {
            key: context[key]
            for key in (
                "completion",
                "pending_explorations",
                "deferred_reads",
                "continuations",
                "pending_operations",
                "blocked_exploration",
            )
        }
    if section == "navigation":
        context_id = context.get("context_id")
        trace = service.task_path(config, context["task_id"]) / "navigation" / f"{context_id}.json"
        return read_json(trace) if context_id and trace.exists() else {"graph": context["graph"]}
    if section == "changes":
        previous_path = root / "views" / f"revision-{context['revision'] - 1:04d}.json"
        previous = read_json(previous_path) if previous_path.exists() else {"requirements": []}
        old = {item["id"]: item for item in previous["requirements"]}
        changes = []
        for key, item in requirements.items():
            before = old.get(key, {})
            old_parts = {part["part_id"]: part for part in before.get("parts", [])}
            change = {
                "requirement_id": key,
                "parts": [part for part in item["parts"] if part != old_parts.get(part["part_id"])],
                "new_candidate_evidence_ids": [
                    uid
                    for uid in item["candidate_evidence_ids"]
                    if uid not in before.get("candidate_evidence_ids", [])
                ],
            }
            if item["anchor"] != before.get("anchor"):
                change["anchor"] = item["anchor"]
            if change["parts"] or change["new_candidate_evidence_ids"] or "anchor" in change:
                changes.append(change)
        return {
            "requirements": changes,
            "latest_source_ids": [item["evidence_id"] for item in context["sources"]],
            "completion": context["completion"],
            "pending_operations": context["pending_operations"],
        }
    candidate_ids = {
        key
        for item in requirements.values()
        if requirement is None or item["id"] == requirement
        for key in item["candidate_evidence_ids"]
    }
    with service.Task(config, context["task_id"]) as task:
        task.assert_policy()
        sources = task.evidence()
    if section == "sources":
        return [
            {key: value for key, value in source.items() if key != "text"}
            for uid, source in sources.items()
            if uid in candidate_ids
        ]
    if evidence not in candidate_ids or evidence not in sources:
        raise AgentError("unknown_evidence", "Source is not available for this selection/revision")
    source = sources[evidence]
    start = start_line if start_line is not None else source["start_line"]
    if not source["start_line"] <= start <= source["end_line"]:
        raise AgentError("invalid_source_read", "Start line is outside the persisted source window")
    end = min(source["end_line"], start + max_lines - 1) if max_lines else source["end_line"]
    lines = source["text"].splitlines()
    header = {
        **{key: value for key, value in source.items() if key != "text"},
        "selected_start_line": start,
        "selected_end_line": end,
        "next_start_line": end + 1 if end < source["end_line"] else None,
        "find": find,
    }
    body = "\n".join(
        f"{line}: {lines[line - source['start_line']]}"
        for line in range(start, end + 1)
        if find is None or find in lines[line - source["start_line"]]
    )
    return json.dumps(header, ensure_ascii=False, indent=2) + "\n" + body
