import copy
from pathlib import Path

import pytest
from a2h_helpers import decision_payload, full_updates

from large_repo_test_agent.cli import execute, parser
from large_repo_test_agent.evidence import service
from large_repo_test_agent.integrations import a2h, a2h_decisions
from large_repo_test_agent.util import AgentError, atomic_json, atomic_text, file_hash, read_json


@pytest.fixture
def ready(indexed, cases_path, tmp_path):
    indexed.metrics_enabled = True
    indexed.experiment_id = "decisions"
    indexed.require_source_checks = True
    indexed.max_context_rounds = 0
    indexed.max_total_context_tokens = 0
    config_path = tmp_path / "config.yaml"
    atomic_text(config_path, "# Synthetic identity\n")
    result = a2h.prepare(indexed, config_path, cases_path, "PIN-001", "decisions")
    root = Path(result["path"])
    a2h_decisions.bootstrap(indexed, "decisions")
    return indexed, root


def payload(ready, *, updates=None, finish=False, request_id="one"):
    _, root = ready
    return decision_payload(
        a2h_decisions.load_state(root), updates, finish=finish, request_id=request_id
    )


def test_bootstrap_accounts_for_every_original_requirement(ready):
    config, root = ready
    state = a2h_decisions.load_state(root)
    assert {item["source_ref"] for item in state["requirements"]} == {
        "/test_points/0",
        "/test_points/1",
        "/steps/0",
        "/steps/1",
        "/expected_results/0",
        "/preconditions/0",
    }
    with service.Task(config, "decisions") as task:
        assert task.state["rounds"] == 1
        assert all(item["required"] for item in task.requirements())
    a2h_decisions.bootstrap(config, "decisions")
    with service.Task(config, "decisions") as task:
        assert task.state["rounds"] == 1


def test_finish_materializes_quotes_and_retains_original_points(ready):
    config, root = ready
    support = payload(ready, updates=full_updates(config, root, "decisions"))
    a2h_decisions.submit(config, "decisions", support)
    update = payload(ready, finish=True, request_id="finish")
    result = a2h_decisions.submit(config, "decisions", update, finish=True)
    binding = read_json(Path(result["bindings_path"]))
    assert a2h.validate_bindings(config, "decisions", binding)["complete"] == 2
    assert result["status"] == "finished" and result["semantic_correctness_verified"] is False
    assert binding["bindings"][0]["parts"][0]["checks"][0]["quote"]
    assert "quote" not in support["updates"][0]["parts"][0]["citations"][0]
    assert len(a2h_decisions.load_state(root)["requirements"]) == 6
    assert (service.task_path(config, "decisions") / "export/evidence_package.json").is_file()
    assert a2h_decisions.submit(config, "decisions", update, finish=True)["idempotent"] is True


def test_incremental_parts_cannot_disappear_or_change_description(ready):
    config, root = ready
    updates = full_updates(config, root, "decisions")
    a2h_decisions.submit(config, "decisions", payload(ready, updates=updates))
    original = updates[0]
    additional = {
        "requirement_id": original["requirement_id"],
        "parts": [
            {
                "part_id": "additional",
                "description": "An additional original assertion",
                "status": "missing_source",
                "reason": "Callback not read",
                "citations": [],
            }
        ],
    }
    a2h_decisions.submit(
        config, "decisions", payload(ready, updates=[additional], request_id="two")
    )
    parts = a2h_decisions.load_state(root)["requirements"][0]["parts"]
    assert [part["part_id"] for part in parts] == ["whole", "additional"]
    assert parts[0]["status"] == "supported"
    changed = copy.deepcopy(original)
    changed["parts"][0]["description"] = "A weaker requirement"
    with pytest.raises(AgentError) as exc:
        a2h_decisions.submit(
            config, "decisions", payload(ready, updates=[changed], request_id="three")
        )
    assert exc.value.code == "a2h_part_changed"
    with pytest.raises(AgentError) as exc:
        a2h_decisions.submit(
            config, "decisions", payload(ready, finish=True, request_id="finish"), finish=True
        )
    assert exc.value.code == "a2h_incomplete_binding"


def test_shared_prerequisite_invalidates_only_existing_dependents(ready):
    config, root = ready
    updates = full_updates(config, root, "decisions")
    updates[0]["parts"][0]["depends_on"] = ["precondition-0"]
    a2h_decisions.submit(config, "decisions", payload(ready, updates=updates))
    precondition = copy.deepcopy(updates[-1])
    precondition["parts"][0].update(
        status="missing_precondition", reason="New conflict discovered", citations=[]
    )
    result = a2h_decisions.submit(
        config, "decisions", payload(ready, updates=[precondition], request_id="two")
    )
    assert len(result["invalidated_parts"]) == 1
    state = a2h_decisions.load_state(root)
    assert state["requirements"][0]["parts"][0]["status"] == "needs_recheck"
    assert state["requirements"][0]["parts"][0]["citations"]
    assert state["requirements"][0]["anchor"] is not None
    assert state["requirements"][1]["parts"][0]["status"] == "supported"
    assert state["requirements"][2]["parts"][0]["status"] == "supported"


def test_filling_unchanged_prerequisite_does_not_invalidate_supported_consumers(ready):
    config, root = ready
    updates = full_updates(config, root, "decisions")
    updates[0]["parts"][0]["depends_on"] = ["precondition-0"]
    support = copy.deepcopy(updates[-1])
    updates[-1]["parts"][0].update(status="missing_source", citations=[], reason="Not inspected")
    initial = a2h_decisions.submit(config, "decisions", payload(ready, updates=updates))
    assert not initial["completion"]["ready"]
    result = a2h_decisions.submit(
        config, "decisions", payload(ready, updates=[support], request_id="fill")
    )
    assert not result["invalidated_parts"] and result["completion"]["ready"]
    assert a2h_decisions.load_state(root)["requirements"][0]["parts"][0]["status"] == "supported"


def test_strengthening_with_new_assertion_still_invalidates_consumers(ready):
    config, root = ready
    updates = full_updates(config, root, "decisions")
    updates[0]["parts"][0]["depends_on"] = ["precondition-0"]
    a2h_decisions.submit(config, "decisions", payload(ready, updates=updates))
    changed = copy.deepcopy(updates[-1])
    changed["parts"].append(
        {
            **copy.deepcopy(changed["parts"][0]),
            "part_id": "new",
            "description": "Additional condition",
        }
    )
    result = a2h_decisions.submit(
        config, "decisions", payload(ready, updates=[changed], request_id="added")
    )
    assert len(result["invalidated_parts"]) == 1


@pytest.mark.parametrize("incremental", [False, True])
def test_completion_cycle_is_rejected_atomically_with_its_path(ready, incremental):
    config, root = ready
    updates = full_updates(config, root, "decisions")
    point = updates[0]["requirement_id"]
    updates[0]["parts"][0]["depends_on"] = ["step-0"]
    step = next(u for u in updates if u["requirement_id"] == "step-0")
    if incremental:
        a2h_decisions.submit(config, "decisions", payload(ready, updates=updates))
    step["parts"][0]["depends_on"] = [point]
    before = file_hash(root / "decisions.json")
    operations = list((root / "operations").glob("*.json"))
    with pytest.raises(AgentError) as exc:
        a2h_decisions.submit(
            config,
            "decisions",
            payload(ready, updates=[step] if incremental else updates, request_id="cycle"),
        )
    assert exc.value.code == "a2h_dependency_cycle"
    cycle = exc.value.details["cycle_path"]
    assert cycle[0] == cycle[-1] and set(cycle) == {point, "step-0"}
    assert file_hash(root / "decisions.json") == before
    assert list((root / "operations").glob("*.json")) == operations


def test_dependency_correction_keeps_assertions_and_records_reason(ready):
    config, root = ready
    updates = full_updates(config, root, "decisions")
    updates[0]["parts"][0]["depends_on"] = ["step-0"]
    a2h_decisions.submit(config, "decisions", payload(ready, updates=updates))
    corrected = copy.deepcopy(updates[0])
    corrected["parts"][0].update(
        depends_on=[],
        dependency_correction_reason="Same implementation is shared evidence, not a prerequisite",
    )
    a2h_decisions.submit(
        config, "decisions", payload(ready, updates=[corrected], request_id="correct")
    )
    state = a2h_decisions.load_state(root)
    assert len(state["requirements"]) == 6
    assert (
        state["requirements"][0]["parts"][0]["description"] == updates[0]["parts"][0]["description"]
    )
    assert state["dependency_corrections"][-1]["before"] == ["step-0"]
    assert state["dependency_corrections"][-1]["after"] == []
    assert state["dependency_corrections"][-1]["reason"]


def test_explanation_and_citation_changes_do_not_invalidate_support(ready):
    config, root = ready
    updates = full_updates(config, root, "decisions")
    updates[0]["parts"][0]["depends_on"] = ["precondition-0"]
    a2h_decisions.submit(config, "decisions", payload(ready, updates=updates))
    precondition = copy.deepcopy(updates[-1])
    precondition["parts"][0]["reason"] = "Additional explanation of the same source claim"
    precondition["parts"][0]["citations"] *= 2
    result = a2h_decisions.submit(
        config, "decisions", payload(ready, updates=[precondition], request_id="explain")
    )
    assert result["invalidated_parts"] == []
    assert result["completion"]["ready"] is True


def test_finish_cannot_apply_late_changes_or_bypass_strict_policy(ready):
    config, root = ready
    updates = full_updates(config, root, "decisions")
    updates[0]["parts"][0]["depends_on"] = ["precondition-0"]
    a2h_decisions.submit(config, "decisions", payload(ready, updates=updates))
    precondition = copy.deepcopy(updates[-1])
    precondition["parts"][0].update(
        status="missing_source", reason="Conflicting guard", citations=[]
    )
    before = file_hash(root / "decisions.json")
    with pytest.raises(AgentError) as exc:
        a2h_decisions.submit(
            config,
            "decisions",
            payload(ready, updates=[precondition], finish=True, request_id="late"),
            finish=True,
        )
    assert exc.value.code == "a2h_finish_updates"
    assert file_hash(root / "decisions.json") == before
    a2h_decisions.submit(
        config, "decisions", payload(ready, updates=[precondition], request_id="change")
    )
    state = a2h_decisions.load_state(root)
    assert state["requirements"][0]["parts"][0]["citations"]
    with pytest.raises(AgentError) as exc:
        a2h_decisions.submit(
            config,
            "decisions",
            {**payload(ready, finish=True, request_id="partial"), "allow_partial": True},
            finish=True,
        )
    assert exc.value.code == "a2h_incomplete_binding"
    assert {g["kind"] for g in exc.value.details["completion"]["gaps"]} >= {
        "needs_recheck",
        "missing_source",
    }
    assert a2h_decisions.load_state(root)["status"] == "active"


def test_environment_assumptions_are_conditional_and_remain_unverified(ready):
    config, root = ready
    updates = full_updates(config, root, "decisions")
    updates[-1]["parts"][0].update(
        scope="environment",
        status="external_boundary",
        citations=[],
        environment={
            "owner": "test setup",
            "verification": "Check prepared account and fixture messages",
            "source_relation": "Search consumes prepared dialog data; fixture existence is external",
        },
    )
    updates[0]["parts"][0]["depends_on"] = ["precondition-0"]
    result = a2h_decisions.submit(config, "decisions", payload(ready, updates=updates))
    assert result["completion"]["ready"] is True
    result = a2h_decisions.submit(
        config, "decisions", payload(ready, finish=True, request_id="finish"), finish=True
    )
    binding = read_json(Path(result["bindings_path"]))
    report = a2h.validate_bindings(config, "decisions", binding)
    assert report["complete"] == 2
    assert report["binding_scope"] == "conditional_source_binding"
    assert report["environment_verification"] == "not_run"
    assert report["environment_assumptions"][0]["runtime_status"] == "not_verified"
    with service.Task(config, "decisions") as task:
        assert task.requirements()[-1]["status"] == "external_boundary"


@pytest.mark.parametrize("field", ["owner", "verification", "source_relation"])
def test_environment_contract_cannot_be_blank(ready, field):
    config, root = ready
    updates = full_updates(config, root, "decisions")
    environment = {
        "owner": "setup",
        "verification": "Check prepared data",
        "source_relation": "Code consumes fixture",
    }
    environment[field] = "  "
    updates[-1]["parts"][0].update(
        scope="environment", status="external_boundary", citations=[], environment=environment
    )
    with pytest.raises(AgentError) as exc:
        a2h_decisions.submit(config, "decisions", payload(ready, updates=updates))
    assert exc.value.code == "a2h_invalid_environment"
    assert a2h_decisions.load_state(root)["revision"] == 0


@pytest.mark.parametrize("index", [0, 2, 4])
def test_environment_scope_cannot_waive_functional_requirements(ready, index):
    config, root = ready
    updates = full_updates(config, root, "decisions")
    point = updates[index]
    point["parts"][0].update(
        scope="environment",
        status="external_boundary",
        citations=[],
        environment={"owner": "setup", "verification": "Prepare", "source_relation": "Assumed"},
    )
    with pytest.raises(AgentError) as exc:
        a2h_decisions.submit(config, "decisions", payload(ready, updates=updates))
    assert exc.value.code == "a2h_invalid_environment"
    assert a2h_decisions.load_state(root)["revision"] == 0


def test_coverage_plan_cannot_lock_with_omitted_original_requirements(ready):
    config, root = ready
    request = payload(ready, updates=full_updates(config, root, "decisions")[:1])
    request["lock_plan"] = True
    with pytest.raises(AgentError) as exc:
        a2h_decisions.submit(config, "decisions", request)
    assert exc.value.code == "a2h_incomplete_plan"
    assert len(exc.value.details["requirement_ids"]) == 5


def test_source_boundary_is_not_promoted_to_complete(ready):
    config, root = ready
    updates = full_updates(config, root, "decisions")
    updates[0]["parts"][0].update(
        status="external_boundary", reason="Unknown server implementation"
    )
    result = a2h_decisions.submit(config, "decisions", payload(ready, updates=updates))
    assert result["completion"]["ready"] is False
    assert any(g["kind"] == "external_boundary" for g in result["completion"]["gaps"])


def test_locked_source_prerequisite_cannot_be_waived_as_environment(ready):
    config, root = ready
    updates = full_updates(config, root, "decisions")
    a2h_decisions.submit(config, "decisions", payload(ready, updates=updates))
    changed = copy.deepcopy(updates[-1])
    changed["parts"][0].update(
        scope="environment",
        status="external_boundary",
        citations=[],
        environment={"owner": "setup", "verification": "Assume", "source_relation": "Assumed"},
    )
    before = file_hash(root / "decisions.json")
    with pytest.raises(AgentError) as exc:
        a2h_decisions.submit(
            config, "decisions", payload(ready, updates=[changed], request_id="waive")
        )
    assert exc.value.code == "a2h_scope_changed"
    assert file_hash(root / "decisions.json") == before


def test_new_task_revalidates_old_sources_without_inheriting_completion(ready, cases_path):
    config, root = ready
    a2h_decisions.submit(
        config, "decisions", payload(ready, updates=full_updates(config, root, "decisions"))
    )
    before = file_hash(root / "decisions.json")
    with service.Task(config, "decisions") as task:
        sources = set(task.evidence())
    manifest = read_json(root / "manifest.json")
    prepared = a2h.prepare(
        config,
        Path(manifest["config_path"]),
        cases_path,
        "PIN-001",
        "continued",
        reuse_task="decisions",
    )
    target = Path(prepared["path"])
    a2h_decisions.bootstrap(config, "continued")
    state = a2h_decisions.load_state(target)
    assert state["coverage_plan_locked"] is False
    assert all(not r["parts"] and r["anchor"] is None for r in state["requirements"])
    assert read_json(target / "prior-decisions.json")["reference_only"] is True
    assert read_json(target / "manifest.json")["source_material_mode"] == "revalidated_prior_task"
    with service.Task(config, "continued") as task:
        assert sources <= set(task.evidence())
        assert task.meta["reused_export"]
    assert file_hash(root / "decisions.json") == before


def test_legacy_task_keeps_its_finish_protocol_and_output_shape(ready, cases_path):
    config, root = ready
    manifest = read_json(root / "manifest.json")
    prepared = a2h.prepare(config, Path(manifest["config_path"]), cases_path, "PIN-001", "legacy")
    target = Path(prepared["path"])
    legacy = read_json(target / "manifest.json")
    legacy["binding_protocol"] = "incremental_decisions_v1"
    legacy.pop("completion_policy")
    atomic_json(target / "manifest.json", legacy)
    a2h_decisions.bootstrap(config, "legacy")
    updates = full_updates(config, target, "legacy")
    for update in updates:
        update["parts"][0].pop("scope")
    result = a2h_decisions.submit(
        config,
        "legacy",
        decision_payload(a2h_decisions.load_state(target), updates, finish=True),
        finish=True,
    )
    binding = read_json(Path(result["bindings_path"]))
    assert all(b["status"] == "complete" for b in binding["bindings"])
    assert all("scope" not in p for b in binding["bindings"] for p in b["parts"])
    assert a2h_decisions.load_state(target)["coverage_plan_locked"] is False


def test_retries_are_idempotent_and_stale_versions_rejected(ready):
    config, root = ready
    request = payload(ready)
    first = a2h_decisions.submit(config, "decisions", request)
    assert first["revision"] == 1
    assert a2h_decisions.submit(config, "decisions", request)["idempotent"] is True
    changed = {**request, "expected_revision": 1}
    with pytest.raises(AgentError) as exc:
        a2h_decisions.submit(config, "decisions", changed)
    assert exc.value.code == "submission_conflict"
    with pytest.raises(AgentError) as exc:
        a2h_decisions.submit(config, "decisions", {**request, "request_id": "stale"})
    assert exc.value.code == "a2h_stale_revision"
    assert a2h_decisions.load_state(root)["revision"] == 1


def test_batch_exploration_preserves_excess_requests_and_recovers_after_commit(ready, monkeypatch):
    config, root = ready
    with service.Task(config, "decisions") as task:
        before = task.state["rounds"]
    request = payload(ready)
    request["explorations"] = [
        {
            "requirement_id": item["id"],
            "reason": "Find source",
            "exploration": {"queries": [{"purpose": "behavior", "query": "pinMessage"}]},
        }
        for item in a2h_decisions.load_state(root)["requirements"]
    ]
    original = a2h_decisions.register_candidates

    def fail_once(*args):
        monkeypatch.setattr(a2h_decisions, "register_candidates", original)
        raise OSError("Synthetic interruption after evidence commit")

    monkeypatch.setattr(a2h_decisions, "register_candidates", fail_once)
    with pytest.raises(OSError):
        a2h_decisions.submit(config, "decisions", request)
    recovery = a2h_decisions.bootstrap(config, "decisions")
    assert recovery["pending_operations"][0]["request_id"] == request["request_id"]
    assert read_json(Path(recovery["pending_operations"][0]["request_path"])) == request
    with pytest.raises(AgentError) as exc:
        a2h_decisions.submit(config, "decisions", {**request, "request_id": "other"})
    assert exc.value.code == "a2h_pending_operation"
    result = a2h_decisions.submit(config, "decisions", request)
    assert result["pending_explorations"] == 2
    assert result["pending_operations"] == []
    with service.Task(config, "decisions") as task:
        assert task.state["rounds"] == before + 1
    result = a2h_decisions.submit(config, "decisions", payload(ready, request_id="drain"))
    assert result["pending_explorations"] == 0
    with service.Task(config, "decisions") as task:
        assert task.state["rounds"] == before + 2


def test_rejected_exploration_does_not_trap_the_task(ready):
    config, root = ready
    request = payload(ready)
    request["explorations"] = [
        {
            "requirement_id": "precondition-0",
            "reason": "Invalid synthetic UID",
            "exploration": {"reads": [{"uid": "not-in-index"}]},
        }
    ]
    with pytest.raises(AgentError):
        a2h_decisions.submit(config, "decisions", request)
    assert a2h_decisions.load_state(root)["revision"] == 0
    result = a2h_decisions.submit(config, "decisions", payload(ready, request_id="fixed"))
    assert result["revision"] == 1


def test_requests_beyond_first_packet_are_validated_before_queueing(ready):
    config, root = ready
    request = payload(ready)
    requirements = a2h_decisions.load_state(root)["requirements"]
    request["explorations"] = [
        {
            "requirement_id": item["id"],
            "reason": "Find source",
            "exploration": {"queries": [{"purpose": "behavior", "query": "pinMessage"}]},
        }
        for item in requirements
    ]
    request["explorations"][-1]["exploration"]["queries"][0]["query"] = "   "
    with pytest.raises(AgentError) as exc:
        a2h_decisions.submit(config, "decisions", request)
    assert exc.value.code == "invalid_evidence_contract"
    state = a2h_decisions.load_state(root)
    assert state["revision"] == 0 and state["pending_explorations"] == []


def test_explicit_dependencies_only_invalidate_affected_parts(ready):
    config, root = ready
    updates = full_updates(config, root, "decisions")
    updates[0]["parts"][0]["depends_on"] = ["step-0"]
    independent = copy.deepcopy(updates[0]["parts"][0])
    independent.update(part_id="independent", description="An independent assertion", depends_on=[])
    updates[0]["parts"].append(independent)
    a2h_decisions.submit(config, "decisions", payload(ready, updates=updates))
    step = next(copy.deepcopy(item) for item in updates if item["requirement_id"] == "step-0")
    step["parts"][0].update(status="missing_source", reason="New source conflict", citations=[])
    result = a2h_decisions.submit(
        config, "decisions", payload(ready, updates=[step], request_id="two")
    )
    assert result["invalidated_parts"] == [
        {"requirement_id": updates[0]["requirement_id"], "part_id": "whole"}
    ]
    state = a2h_decisions.load_state(root)
    assert state["requirements"][0]["parts"][1]["status"] == "supported"
    assert state["requirements"][1]["parts"][0]["status"] == "supported"
    weakening = copy.deepcopy(updates[0])
    weakening["parts"][0]["depends_on"] = []
    with pytest.raises(AgentError) as exc:
        a2h_decisions.submit(
            config, "decisions", payload(ready, updates=[weakening], request_id="weakening")
        )
    assert exc.value.code == "a2h_dependency_changed"


def test_partial_finish_keeps_unassessed_requirements(ready, cases_path):
    config, root = ready
    manifest = read_json(root / "manifest.json")
    diagnostic = Path(
        a2h.prepare(
            config,
            Path(manifest["config_path"]),
            cases_path,
            "PIN-001",
            "diagnostic",
            allow_partial=True,
        )["path"]
    )
    a2h_decisions.bootstrap(config, "diagnostic")
    request = {
        **decision_payload(a2h_decisions.load_state(diagnostic), finish=True),
        "allow_partial": True,
    }
    result = a2h_decisions.submit(config, "diagnostic", request, finish=True)
    binding = read_json(Path(result["bindings_path"]))
    assert [item["status"] for item in binding["bindings"]] == ["blocked", "blocked"]
    assert len(a2h_decisions.load_state(diagnostic)["requirements"]) == 6
    assert a2h.validate_bindings(config, "diagnostic", binding)["complete"] == 0


def test_budget_blocked_expansion_remains_a_gap_and_can_finish_partial(ready, cases_path):
    config, root = ready
    limited = copy.copy(config)
    limited.max_context_rounds = 1
    prepared = a2h.prepare(
        limited,
        Path(read_json(root / "manifest.json")["config_path"]),
        cases_path,
        "PIN-001",
        "limited",
        allow_partial=True,
    )
    target = Path(prepared["path"])
    a2h_decisions.bootstrap(limited, "limited")
    request = decision_payload(a2h_decisions.load_state(target))
    request["explorations"] = [
        {
            "requirement_id": "precondition-0",
            "reason": "Missing source",
            "exploration": {"queries": [{"purpose": "behavior", "query": "pinMessage"}]},
        }
    ]
    result = a2h_decisions.submit(limited, "limited", request)
    assert result["retrieval_status"] == "blocked"
    state = a2h_decisions.load_state(target)
    assert state["blocked_exploration"]["gap_ids"] == ["precondition-0"]
    a2h_decisions.submit(
        limited,
        "limited",
        decision_payload(state, full_updates(limited, target, "limited"), request_id="support"),
    )
    finish = decision_payload(a2h_decisions.load_state(target), finish=True, request_id="finish")
    with pytest.raises(AgentError) as exc:
        a2h_decisions.submit(limited, "limited", finish, finish=True)
    assert exc.value.code == "a2h_incomplete_binding"
    finish["allow_partial"] = True
    result = a2h_decisions.submit(limited, "limited", finish, finish=True)
    binding = read_json(Path(result["bindings_path"]))
    assert all(item["status"] == "partial" for item in binding["bindings"])


def test_raw_evidence_mutations_cannot_bypass_canonical_revision(ready):
    config, _ = ready
    delivery = service.next_packet(config, "decisions")
    service.submit(
        config,
        "decisions",
        {
            "schema": "lrta.evidence-feedback/v1",
            "task_id": "decisions",
            "delivery_id": delivery["delivery_id"],
            "outcome": "partial",
            "updates": [],
            "exploration": {},
        },
    )
    with pytest.raises(AgentError) as exc:
        a2h_decisions.submit(config, "decisions", payload(ready))
    assert exc.value.code == "a2h_evidence_changed"


def test_other_tasks_source_cannot_be_cited_before_registration(ready, cases_path):
    config, root = ready
    manifest = read_json(root / "manifest.json")
    other = a2h.prepare(config, Path(manifest["config_path"]), cases_path, "PIN-001", "other")
    other_root = Path(other["path"])
    a2h_decisions.bootstrap(config, "other")
    with service.Task(config, "other") as task:
        source = next(iter(task.evidence().values()))
        initial = set(task.evidence())
    request = decision_payload(a2h_decisions.load_state(other_root))
    request["explorations"] = [
        {
            "requirement_id": "precondition-0",
            "reason": "Read a distinct window",
            "exploration": {
                "reads": [
                    {
                        "uid": source["uid"],
                        "start_line": source["start_line"] + 1,
                        "max_lines": 1,
                        "mode": "lines",
                    }
                ]
            },
        }
    ]
    a2h_decisions.submit(config, "other", request)
    with service.Task(config, "other") as task:
        new_source = next(item for key, item in task.evidence().items() if key not in initial)
    updates = full_updates(config, root, "decisions")[:1]
    updates[0]["parts"][0]["citations"][0].update(
        evidence_id=new_source["evidence_id"],
        start_line=new_source["start_line"],
        end_line=new_source["end_line"],
    )
    with pytest.raises(AgentError) as exc:
        a2h_decisions.submit(config, "decisions", payload(ready, updates=updates))
    assert exc.value.code == "unknown_evidence"


@pytest.mark.parametrize("kind", ["a2h-advance", "a2h-finish"])
def test_incremental_schemas_are_available_without_config(kind):
    schema = execute(parser().parse_args(["schema", kind]))
    assert schema["properties"]["schema"]["const"] == "lrta." + kind + "/v1"
