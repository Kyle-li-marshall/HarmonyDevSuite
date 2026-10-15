import copy
import json
from pathlib import Path

import pytest
from a2h_helpers import decision_payload, full_updates

from large_repo_test_agent.cli import execute, parser
from large_repo_test_agent.evidence import service
from large_repo_test_agent.integrations import a2h, a2h_context, a2h_decisions
from large_repo_test_agent.util import AgentError, atomic_text, read_json


@pytest.fixture
def material(indexed, cases_path, tmp_path):
    indexed.metrics_enabled = True
    indexed.experiment_id = "focused-context"
    indexed.require_source_checks = True
    indexed.max_context_rounds = 0
    indexed.max_total_context_tokens = 0
    config_path = tmp_path / "config.yaml"
    atomic_text(config_path, "# Synthetic configuration identity\n")
    root = Path(a2h.prepare(indexed, config_path, cases_path, "PIN-001", "focused")["path"])
    result = a2h.retrieve(indexed, "focused")
    return indexed, root, result


def complete_section(config, section, **kwargs):
    response = a2h_context.read(config, "focused", section, **kwargs)
    parts = []
    while True:
        assert (
            len((json.dumps(response, ensure_ascii=False, indent=2) + "\n").encode())
            <= a2h_context.MAX_RESPONSE_BYTES
        )
        parts.append(response["content"])
        if response["next"] is None:
            return "".join(parts)
        response = a2h_context.read(config, **response["next"])


def test_retrieve_is_idempotent_leaves_task_open_and_allows_gap_expansion(material):
    config, root, first = material
    again = a2h.retrieve(config, "focused")
    assert first["model_started"] is False and not first["already_prepared"]
    assert (
        again["already_prepared"]
        and again["initial_retrieval_seconds"] == first["initial_retrieval_seconds"]
    )
    assert not (root / "report.json").exists()
    with service.Task(config, "focused") as task:
        assert task.state["rounds"] == 1 and task.state["status"] == "active"
        source = next(iter(task.evidence().values()))
    state = a2h_decisions.load_state(root)
    updates = full_updates(config, root, "focused")
    original = copy.deepcopy(updates[0])
    updates[0]["parts"][0].update(
        status="missing_source", citations=[], reason="Need implementation"
    )
    updates[0].pop("anchor")
    document = decision_payload(state, updates)
    document["explorations"] = [
        {
            "requirement_id": updates[0]["requirement_id"],
            "reason": "Need implementation",
            "exploration": {
                "reads": [
                    {"uid": source["uid"], "start_line": source["start_line"], "max_lines": 20}
                ]
            },
        }
    ]
    a2h_decisions.submit(config, "focused", document)
    state = a2h_decisions.load_state(root)
    assert state["revision"] == 1 and state["status"] == "active"
    assert state["requirements"][1]["parts"][0]["status"] == "supported"
    a2h_decisions.submit(
        config, "focused", decision_payload(state, [original], request_id="resolved")
    )
    state = a2h_decisions.load_state(root)
    result = a2h_decisions.submit(
        config, "focused", decision_payload(state, finish=True, request_id="finish"), finish=True
    )
    assert result["completion"]["ready"] and result["status"] == "finished"


def test_focused_sources_and_original_requirements_remain_readable(material):
    config, root, _ = material
    required = json.loads(complete_section(config, "requirements"))
    assert len(required) == len(read_json(root / "request.json")["requirements"])
    sources = json.loads(complete_section(config, "sources"))
    source = sources[0]
    text = complete_section(config, "source", evidence=source["evidence_id"], max_lines=1)
    with service.Task(config, "focused") as task:
        saved = task.evidence()[source["evidence_id"]]
    assert f"{saved['start_line']}: {saved['text'].splitlines()[0]}" in text
    assert '"selected_end_line": ' + str(saved["start_line"]) in text
    absent = complete_section(
        config, "source", evidence=source["evidence_id"], find="ABSENT_LITERAL_123"
    )
    assert not any(line.startswith(f"{saved['start_line']}:") for line in absent.splitlines())
    assert json.loads(complete_section(config, "advance-schema"))["properties"]["schema"]
    with pytest.raises(AgentError, match="not available"):
        complete_section(config, "source", evidence="another-task-evidence")
    with pytest.raises(AgentError, match="outside"):
        complete_section(
            config, "source", evidence=source["evidence_id"], start_line=saved["end_line"] + 1
        )


def test_initial_candidate_associations_follow_retrieval_requirements(material):
    config, root, _ = material
    trace = json.loads(complete_section(config, "navigation"))
    associations = trace["evidence_requirements"]
    assert any(associations.values())
    state = a2h_decisions.load_state(root)
    for evidence_id, requirement_ids in associations.items():
        if requirement_ids:
            for item in state["requirements"]:
                assert (evidence_id in item["candidate_evidence_ids"]) == (
                    item["id"] in requirement_ids
                )


def test_old_revision_can_be_continued_after_decisions_advance(material):
    config, root, _ = material
    before = complete_section(config, "requirements", revision=0)
    a2h_decisions.submit(
        config,
        "focused",
        decision_payload(a2h_decisions.load_state(root), full_updates(config, root, "focused")),
    )
    assert complete_section(config, "requirements", revision=0) == before
    assert complete_section(config, "requirements") != before
    with pytest.raises(AgentError, match="original revision"):
        a2h_context.read(config, "focused", offset=1, content_digest="wrong")


def test_cli_returns_small_receipts_and_full_gaps_via_context(material, monkeypatch, tmp_path):
    from large_repo_test_agent.util import atomic_json

    config, root, _ = material
    monkeypatch.setattr("large_repo_test_agent.cli.load_config", lambda _: config)
    document = tmp_path / "advance.json"
    atomic_json(
        document,
        decision_payload(a2h_decisions.load_state(root), full_updates(config, root, "focused")),
    )
    result = execute(parser().parse_args(["a2h", "advance", "focused", "--file", str(document)]))
    assert result["ready"] and "context_path" not in result
    status = execute(parser().parse_args(["a2h", "status", "focused"]))
    assert json.loads(status["content"])["completion"]["ready"]
    context = execute(parser().parse_args(["a2h", "context", "focused", "--section", "changes"]))
    assert json.loads(context["content"])["requirements"]


def test_preparation_interruption_can_resume_without_new_task(
    indexed, cases_path, tmp_path, monkeypatch
):
    config_path = tmp_path / "config.yaml"
    atomic_text(config_path, "# Test\n")
    root = Path(a2h.prepare(indexed, config_path, cases_path, "PIN-001", "interrupted")["path"])
    original = a2h_decisions.bootstrap

    def interrupted(*args):
        original(*args)
        raise KeyboardInterrupt

    monkeypatch.setattr(a2h_decisions, "bootstrap", interrupted)
    with pytest.raises(KeyboardInterrupt):
        a2h.retrieve(indexed, "interrupted")
    assert read_json(root / "retrieval.json")["status"] == "failed"
    monkeypatch.setattr(a2h_decisions, "bootstrap", original)
    result = a2h.retrieve(indexed, "interrupted")
    assert result["status"] == "ready" and result["timing_complete"]
    with service.Task(indexed, "interrupted") as task:
        assert task.state["rounds"] == 1
