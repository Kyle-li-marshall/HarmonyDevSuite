from __future__ import annotations

from jsonschema import Draft202012Validator

from ..retrieval.ranking import PURPOSES
from ..util import AgentError, json_text


def obj(properties: dict, required: list[str] | None = None) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": required if required is not None else list(properties),
        "additionalProperties": False,
    }


TEXT = {"type": "string", "minLength": 1, "maxLength": 8000}
STRINGS = {"type": "array", "items": TEXT, "maxItems": 100}
READ = obj(
    {
        "uid": {"type": "string", "minLength": 1},
        "start_line": {"type": "integer", "minimum": 1},
        "start_column": {"type": "integer", "minimum": 0},
        "max_lines": {"type": "integer", "minimum": 1, "maximum": 300},
        "mode": {"enum": ["block", "lines"]},
        "requirement_ids": STRINGS,
    },
    ["uid"],
)
QUERY = obj(
    {
        "purpose": {"enum": list(PURPOSES)},
        "query": {"type": "string", "minLength": 1, "maxLength": 4096},
    }
)
REQUEST = obj(
    {
        "schema": {"const": "lrta.evidence-request/v1"},
        "id": TEXT,
        "title": TEXT,
        "domain": TEXT,
        "preconditions": STRINGS,
        "query_hints": STRINGS,
        "requirements": {
            "type": "array",
            "minItems": 1,
            "maxItems": 100,
            "items": obj(
                {
                    "id": TEXT,
                    "description": TEXT,
                    "source_ref": TEXT,
                    "purpose": {"enum": list(PURPOSES)},
                    "required": {"type": "boolean"},
                }
            ),
        },
    }
)
GRAPH = obj(
    {
        "depth": {"type": "integer", "minimum": 0, "maximum": 6},
        "max_nodes": {"type": "integer", "minimum": 1, "maximum": 500},
        "max_edges": {"type": "integer", "minimum": 1, "maximum": 1000},
        "fanout": {"type": "integer", "minimum": 1, "maximum": 100},
        "direction": {"enum": ["in", "out", "both"]},
        "kinds": {
            "type": "array",
            "minItems": 1,
            "maxItems": 12,
            "uniqueItems": True,
            "items": {
                "enum": [
                    "calls",
                    "inherits",
                    "implements",
                    "uses_resource",
                    "binds_handler",
                    "publishes",
                    "subscribes",
                    "handles",
                    "navigates",
                    "registers",
                    "imports",
                    "contains",
                ]
            },
        },
    },
    [],
)
EXPLORATION = obj(
    {
        "queries": {"type": "array", "maxItems": 4, "items": QUERY},
        "reads": {"type": "array", "maxItems": 20, "items": READ},
        "seeds": {"type": "array", "maxItems": 8, "items": TEXT},
        "rejected_candidates": STRINGS,
        "gap_ids": STRINGS,
        "graph": GRAPH,
    },
    [],
)
CHECK = obj(
    {
        "aspect": {"enum": ["condition", "object", "action", "state", "result", "link"]},
        "claim": TEXT,
        "evidence_id": TEXT,
        "start_line": {"type": "integer", "minimum": 1},
        "end_line": {"type": "integer", "minimum": 1},
        "quote": TEXT,
    }
)
EXPANSION = obj(
    {
        "requirement_ids": {
            "type": "array",
            "minItems": 1,
            "maxItems": 100,
            "uniqueItems": True,
            "items": TEXT,
        },
        "reason": TEXT,
        "exploration": EXPLORATION,
    }
)
FEEDBACK = obj(
    {
        "schema": {"const": "lrta.evidence-feedback/v1"},
        "task_id": TEXT,
        "delivery_id": TEXT,
        "outcome": {"enum": ["expand", "sufficient", "partial"]},
        "updates": {
            "type": "array",
            "maxItems": 100,
            "items": obj(
                {
                    "requirement_id": TEXT,
                    "status": {
                        "enum": [
                            "supported",
                            "missing_source",
                            "missing_precondition",
                            "external_boundary",
                            "not_applicable",
                        ]
                    },
                    "evidence_ids": STRINGS,
                    "reason": TEXT,
                    "checks": {"type": "array", "maxItems": 50, "items": CHECK},
                },
                ["requirement_id", "status", "evidence_ids", "reason"],
            ),
        },
        "exploration": EXPLORATION,
    }
)


def validate(schema: dict, value: dict) -> None:
    errors = sorted(Draft202012Validator(schema).iter_errors(value), key=lambda e: str(e.path))
    if errors:
        raise AgentError("invalid_evidence_contract", errors[0].message, path=list(errors[0].path))
    if schema is REQUEST:
        ids = [item["id"] for item in value["requirements"]]
        if len(ids) != len(set(ids)):
            raise AgentError("invalid_evidence_contract", "Requirement IDs must be unique")
    if schema is FEEDBACK:
        if any(not q["query"].strip() for q in value["exploration"].get("queries", [])):
            raise AgentError("invalid_evidence_contract", "Queries cannot be blank")
        ids = [item["requirement_id"] for item in value["updates"]]
        if len(ids) != len(set(ids)):
            raise AgentError("invalid_evidence_contract", "Update each requirement at most once")


def from_case(case: dict) -> dict:
    def text(value):
        return value if isinstance(value, str) else json_text(value)

    requirements = [
        {
            "id": point["id"],
            "description": point["description"] + ": " + text(point["expected"]),
            "source_ref": "/test_points/" + str(i),
            "purpose": "behavior",
            "required": True,
        }
        for i, point in enumerate(case["test_points"])
    ]
    for i, step in enumerate(case["steps"]):
        requirements.append(
            {
                "id": f"step-{i}",
                "description": step if isinstance(step, str) else step["action"],
                "source_ref": f"/{case['steps_key']}/{i}"
                + ("/action" if isinstance(step, dict) else ""),
                "purpose": "entry",
                "required": False,
            }
        )
    expected = case["source"].get("expected_results", [])
    if isinstance(expected, list):
        for i, value in enumerate(expected):
            requirements.append(
                {
                    "id": f"expected-{i}",
                    "description": text(value),
                    "source_ref": f"/expected_results/{i}",
                    "purpose": "observation",
                    "required": True,
                }
            )
    elif expected:
        requirements.append(
            {
                "id": "expected",
                "description": text(expected),
                "source_ref": "/expected_results",
                "purpose": "observation",
                "required": True,
            }
        )
    return {
        "schema": "lrta.evidence-request/v1",
        "id": case["id"],
        "title": case["title"],
        "domain": case["domain"],
        "preconditions": [text(value) for value in case["preconditions"]],
        "query_hints": case["query_hints"],
        "requirements": requirements,
    }
