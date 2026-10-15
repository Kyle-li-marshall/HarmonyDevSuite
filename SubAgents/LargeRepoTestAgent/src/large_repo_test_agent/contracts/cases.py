from __future__ import annotations

import copy

from ..util import AgentError


def normalize_cases(document: dict) -> list[dict]:
    if not isinstance(document, dict) or document.get("schema") not in (
        "lrta.cases/v1",
        "normalized_manual_cases/v1",
    ):
        raise AgentError(
            "unsupported_cases", "Supported schemas: lrta.cases/v1, normalized_manual_cases/v1"
        )
    if not isinstance(document.get("cases"), list) or not document["cases"]:
        raise AgentError("invalid_cases", "cases must be a nonempty array")
    cases = []
    seen = set()
    manual = document["schema"] == "normalized_manual_cases/v1"
    for order, source in enumerate(document["cases"]):
        if not isinstance(source, dict):
            raise AgentError("invalid_cases", "Every case must be an object")
        case_id = source.get("manual_case_id" if manual else "id")
        if not isinstance(case_id, str) or not case_id or len(case_id) > 200 or case_id in seen:
            raise AgentError(
                "invalid_cases",
                "Case IDs must be unique nonempty strings of at most 200 characters",
            )
        seen.add(case_id)
        title = source.get("title", "")
        if not isinstance(title, str) or not title:
            raise AgentError("invalid_cases", f"Missing title: {case_id}")
        requirement = source.get("requirement_source", {})
        if not isinstance(requirement, dict):
            raise AgentError("invalid_cases", "requirement_source must be an object")
        domain = source.get("domain") or requirement.get("feature_name", "default")
        if not isinstance(domain, str) or not isinstance(source.get("test_points"), list):
            raise AgentError(
                "invalid_cases", "domain must be a string and test_points must be an array"
            )
        points = []
        point_ids = set()
        for point in source.get("test_points", []):
            if not isinstance(point, dict):
                raise AgentError("invalid_cases", f"Invalid test point: {case_id}")
            point_id = point.get("test_point_id" if manual else "id")
            if not isinstance(point_id, str) or not point_id or point_id in point_ids:
                raise AgentError("invalid_cases", f"Invalid/duplicate test point ID: {case_id}")
            if not isinstance(point.get("description"), str) or not point["description"]:
                raise AgentError("invalid_cases", f"Missing test point description: {point_id}")
            point_ids.add(point_id)
            points.append(
                {
                    "id": point_id,
                    "description": point["description"],
                    "expected": point.get("expected", point["description"]),
                    "after_step": point.get("after_step"),
                }
            )
        if not points:
            raise AgentError("invalid_cases", f"No test points: {case_id}")
        steps_key = "actions" if manual else "steps"
        steps = source.get(steps_key)
        if not isinstance(steps, list):
            raise AgentError("invalid_cases", f"{steps_key} must be an array: {case_id}")
        for step in steps:
            if not isinstance(step, str | dict) or (
                isinstance(step, dict) and not isinstance(step.get("action"), str)
            ):
                raise AgentError(
                    "invalid_cases", "Steps must be strings or objects with an action string"
                )
        hints = source.get("query_hints", [])
        if not isinstance(hints, list) or not all(isinstance(hint, str) for hint in hints):
            raise AgentError("invalid_cases", "query_hints must be an array of strings")
        preconditions = source.get("preconditions", [])
        if not isinstance(preconditions, list) or not all(
            isinstance(value, str | dict) for value in preconditions
        ):
            raise AgentError(
                "invalid_cases", "preconditions must be an array of strings or objects"
            )
        cases.append(
            {
                "id": case_id,
                "title": title,
                "domain": domain,
                "test_points": points,
                "steps": steps,
                "preconditions": preconditions,
                "query_hints": hints,
                "source": copy.deepcopy(source),
                "steps_key": steps_key,
                "ordinal": order,
            }
        )
    return cases
