"""Manual-case adapter contract; not an upstream A2H binding schema."""

from ..evidence.contracts import CHECK, EXPLORATION, TEXT, obj

ANCHOR = obj(
    {
        "source_file": TEXT,
        "source_section": TEXT,
        "raw_identifier": TEXT,
        "confidence": {"enum": ["high", "medium", "low"]},
        "calibration_notes": TEXT,
        "call_chain": {
            "type": "array",
            "items": obj({"method": TEXT, "file": TEXT, "line": {"type": "integer", "minimum": 1}}),
        },
    }
)

# Models submit a source location once; the adapter extracts its verbatim quote.
CITATION = obj({key: value for key, value in CHECK["properties"].items() if key != "quote"})
IDENTIFIER = {"type": "string", "pattern": r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"}
PART_STATUS = {
    "enum": [
        "supported",
        "missing_source",
        "missing_precondition",
        "external_boundary",
        "needs_recheck",
    ]
}
ENVIRONMENT = obj({"owner": TEXT, "verification": TEXT, "source_relation": TEXT})
DECISION_UPDATE = obj(
    {
        "requirement_id": TEXT,
        "parts": {
            "type": "array",
            "minItems": 1,
            "items": obj(
                {
                    "part_id": IDENTIFIER,
                    "description": TEXT,
                    "status": PART_STATUS,
                    "reason": TEXT,
                    "citations": {"type": "array", "items": CITATION},
                    "depends_on": {"type": "array", "uniqueItems": True, "items": TEXT},
                    "scope": {"enum": ["source", "environment"]},
                    "environment": ENVIRONMENT,
                    "dependency_correction_reason": TEXT,
                },
                ["part_id", "description", "status", "reason", "citations"],
            ),
        },
        "anchor": {"anyOf": [ANCHOR, {"type": "null"}]},
    },
    ["requirement_id", "parts"],
)
ADVANCE = obj(
    {
        "schema": {"const": "lrta.a2h-advance/v1"},
        "request_id": IDENTIFIER,
        "expected_revision": {"type": "integer", "minimum": 0},
        "updates": {"type": "array", "maxItems": 100, "items": DECISION_UPDATE},
        "explorations": {
            "type": "array",
            "items": obj({"requirement_id": TEXT, "reason": TEXT, "exploration": EXPLORATION}),
        },
        "lock_plan": {"type": "boolean"},
    },
    ["schema", "request_id", "expected_revision", "updates", "explorations"],
)
FINISH = obj(
    {
        "schema": {"const": "lrta.a2h-finish/v1"},
        "request_id": IDENTIFIER,
        "expected_revision": {"type": "integer", "minimum": 0},
        "updates": {"type": "array", "maxItems": 100, "items": DECISION_UPDATE},
        "allow_partial": {"type": "boolean"},
    },
    ["schema", "request_id", "expected_revision", "updates"],
)

BINDINGS = obj(
    {
        "schema": {"const": "lrta.a2h-case-bindings/v1"},
        "task_id": TEXT,
        "case_id": TEXT,
        "snapshot": TEXT,
        "bindings": {
            "type": "array",
            "minItems": 1,
            "items": obj(
                {
                    "test_point_id": TEXT,
                    "description": TEXT,
                    "status": {"enum": ["complete", "partial", "blocked"]},
                    "parts": {
                        "type": "array",
                        "minItems": 1,
                        "items": obj(
                            {
                                "description": TEXT,
                                "status": PART_STATUS,
                                "reason": TEXT,
                                "checks": {"type": "array", "items": CHECK},
                                "scope": {"enum": ["source", "environment"]},
                                "environment": ENVIRONMENT,
                            },
                            ["description", "status", "reason", "checks"],
                        ),
                    },
                    "anchor": {"anyOf": [ANCHOR, {"type": "null"}]},
                    "unresolved_parts": {"type": "array", "items": TEXT},
                }
            ),
        },
    }
)
