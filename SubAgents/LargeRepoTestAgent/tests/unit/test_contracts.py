import copy
import json

import pytest

from large_repo_test_agent.contracts.cases import normalize_cases
from large_repo_test_agent.evidence.contracts import FEEDBACK, REQUEST, from_case, validate
from large_repo_test_agent.util import AgentError


def test_normalization_preserves_original(cases_doc):
    before = copy.deepcopy(cases_doc)
    result = normalize_cases(cases_doc)
    request = from_case(result[0])
    validate(REQUEST, request)
    assert result[0]["source"] == before["cases"][0]
    assert cases_doc == before
    assert all(
        point["id"] in {r["id"] for r in request["requirements"]}
        for point in result[0]["test_points"]
    )


def test_a2h_manual_case_conversion_preserves_intent():
    original = {
        "schema": "normalized_manual_cases/v1",
        "cases": [
            {
                "manual_case_id": "Scenario 1",
                "title": "Pin",
                "actions": [{"step": 1, "action": "Stick"}],
                "expected_results": [{"description": "Pinned"}],
                "test_points": [
                    {"test_point_id": "Scenario 1/TP1", "description": "Pinned", "after_step": 1}
                ],
                "preconditions": [{"ref": "EXT001"}],
            }
        ],
    }
    before = copy.deepcopy(original)
    case = normalize_cases(original)[0]
    request = from_case(case)
    validate(REQUEST, request)
    assert original == before
    assert case["source"] == before["cases"][0]
    refs = {r["source_ref"]: r for r in request["requirements"]}
    assert refs["/actions/0/action"]["description"] == "Stick"
    assert refs["/test_points/0"]["id"] == "Scenario 1/TP1"
    assert refs["/expected_results/0"]["required"]
    assert json.loads(request["preconditions"][0]) == {"ref": "EXT001"}
    assert json.loads(refs["/expected_results/0"]["description"]) == {"description": "Pinned"}


def test_duplicate_case_and_point_ids_rejected(cases_doc):
    cases_doc["cases"].append(copy.deepcopy(cases_doc["cases"][0]))
    with pytest.raises(AgentError, match="unique"):
        normalize_cases(cases_doc)
    cases_doc["cases"].pop()
    cases_doc["cases"][0]["test_points"].append(
        copy.deepcopy(cases_doc["cases"][0]["test_points"][0])
    )
    with pytest.raises(AgentError, match="duplicate"):
        normalize_cases(cases_doc)


def test_unsupported_intents_not_silently_imported():
    with pytest.raises(AgentError, match="Supported schemas"):
        normalize_cases({"schema": "test_intents/v1", "cases": []})


@pytest.mark.parametrize("value", [None, "single prerequisite", 42, [False]])
def test_invalid_preconditions_are_not_silently_changed(cases_doc, value):
    cases_doc["cases"][0]["preconditions"] = value
    with pytest.raises(AgentError, match="preconditions"):
        normalize_cases(cases_doc)


@pytest.mark.parametrize(
    "spec",
    [
        {"uid": "symbol:x", "start_line": 0},
        {"uid": "symbol:x", "start_column": -1},
        {"uid": "symbol:x", "max_lines": 301},
        {"uid": "symbol:x", "unknown": True},
    ],
)
def test_source_window_contract_rejects_invalid_reads(spec):
    with pytest.raises(AgentError):
        validate(
            FEEDBACK,
            {
                "schema": "lrta.evidence-feedback/v1",
                "task_id": "task",
                "delivery_id": "delivery",
                "outcome": "expand",
                "updates": [],
                "exploration": {"reads": [spec]},
            },
        )
