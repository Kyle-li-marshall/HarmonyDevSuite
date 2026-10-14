"""Validate source citations, without claiming to prove their semantic relevance."""

from __future__ import annotations

from ..util import AgentError


def validate_checks(checks, evidence, evidence_ids, *, required=False):
    if required and not checks:
        raise AgentError(
            "missing_source_checks", "Supported requirements need claim-level source checks"
        )
    for check in checks:
        source = evidence.get(check["evidence_id"])
        if source is None or check["evidence_id"] not in evidence_ids:
            raise AgentError(
                "invalid_source_check", "Check must cite this requirement's saved source"
            )
        start, end = check["start_line"], check["end_line"]
        if not source["start_line"] <= start <= end <= source["end_line"]:
            raise AgentError("invalid_source_check", "Check lines are outside its source window")
        lines = source["text"].splitlines()
        excerpt = "\n".join(lines[start - source["start_line"] : end - source["start_line"] + 1])
        if not check["quote"].strip() or check["quote"].strip() not in excerpt:
            raise AgentError("invalid_source_check", "Quoted source is absent from the cited lines")
