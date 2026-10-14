import copy
import json
from pathlib import Path

import pytest

from large_repo_test_agent.context.planning import plan_queries
from large_repo_test_agent.contracts.cases import normalize_cases
from large_repo_test_agent.evidence import service
from large_repo_test_agent.evidence.contracts import from_case
from large_repo_test_agent.indexing.builder import build_index
from large_repo_test_agent.retrieval.engine import Repository
from large_repo_test_agent.util import AgentError, read_json


@pytest.fixture
def light(config):
    config.graph_mode = "on_demand"
    build_index(config)
    return config


@pytest.fixture
def request_doc(cases_doc):
    return from_case(normalize_cases(cases_doc)[0])


def packet(config, delivery):
    return read_json(Path(delivery["context_path"]))


def feedback(delivery, outcome="partial", updates=None, exploration=None):
    return {
        "schema": "lrta.evidence-feedback/v1",
        "task_id": delivery["task_id"],
        "delivery_id": delivery["delivery_id"],
        "outcome": outcome,
        "updates": updates or [],
        "exploration": exploration or {},
    }


def test_query_does_not_inventory_source(light, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("query attempted full inventory")

    monkeypatch.setattr("large_repo_test_agent.retrieval.engine.assert_fresh", forbidden)
    with Repository(light) as repo:
        assert repo.search("pinMessage")["hits"]
        assert repo.db.execute("SELECT count(*) FROM edges WHERE kind='calls'").fetchone()[0] == 0
        source = repo.db.execute(
            "SELECT uid FROM nodes WHERE name='pinMessage' AND kind='function' LIMIT 1"
        ).fetchone()[0]
        graph = repo.traverse([source], kinds=["calls"], depth=1)
        assert graph["edges"]
        assert all(e["extractor"] == "on-demand-resolver" for e in graph["edges"])


def test_read_checks_only_requested_source(light):
    with Repository(light) as repo:
        hit = repo.search("pinMessage")["hits"][0]["entity"]
        path = light.repo_path / hit["path"]
        path.write_text(path.read_text() + "\n// edit\n")
        assert repo.search("pinMessage")["hits"]
        with pytest.raises(AgentError, match="Source hash changed"):
            repo.read(hit["uid"])


def test_incremental_lazy_relations_and_deletions(light):
    with Repository(light) as repo:
        before = repo.snapshot
    target = light.repo_path / "storage/MessagesStorage.java"
    target.write_text(target.read_text().replace("updatePinnedMessages", "replacePinnedMessage"))
    build_index(light)
    with Repository(light) as repo:
        assert repo.snapshot != before
        assert not repo.db.execute(
            "SELECT uid FROM nodes WHERE name='updatePinnedMessages'"
        ).fetchall()
        assert repo.db.execute("SELECT uid FROM nodes WHERE name='replacePinnedMessage'").fetchall()
        assert repo.db.execute("SELECT count(*) FROM edges WHERE kind='calls'").fetchone()[0] == 0
        assert (
            repo.db.execute(
                "SELECT count(*) FROM ref_targets WHERE ref_id NOT IN (SELECT id FROM refs)"
            ).fetchone()[0]
            == 0
        )


def test_plan_keeps_business_context_and_removes_placeholders(cases_doc):
    case = normalize_cases(cases_doc)[0]
    case["test_points"][0]["description"] = "长按消息 A，并选择 B"
    query = plan_queries(case)[0]["query"]
    assert "pinMessage" in query and "chat" in query
    assert "消息 A" not in query and "选择 B" not in query


def test_evidence_round_trip_and_export(light, request_doc):
    original = copy.deepcopy(request_doc)
    service.create(light, request_doc, "sample")
    delivery = service.next_packet(light, "sample")
    context = packet(light, delivery)
    assert context["reads"]
    assert context["budget"]["estimated_tokens"] <= light.context_tokens
    reused = service.next_packet(light, "sample")
    assert reused["delivery_id"] == delivery["delivery_id"]
    ids = [item["evidence_id"] for item in context["reads"]]
    updates = [
        {
            "requirement_id": item["id"],
            "status": "supported",
            "evidence_ids": ids[:1],
            "reason": "Fixture source inspected",
        }
        for item in request_doc["requirements"]
    ]
    response = feedback(delivery, "sufficient", updates)
    assert service.submit(light, "sample", response)["accepted"]
    assert service.submit(light, "sample", response)["idempotent"]
    result = service.status(light, "sample", export=True)
    assert result["coverage_status"] == "sufficient"
    assert result["semantic_correctness_verified"] is False
    assert result["metrics"]["actual_model_usage"]["status"] == "unavailable"
    assert read_json(service.task_path(light, "sample") / "input.json") == original
    graph = read_json(service.task_path(light, "sample") / "export/local_graph.json")
    assert graph["nodes"] and graph["edges"]
    assert service.restore(light, "sample")["checkpoint_verified"]


def test_incomplete_and_unknown_evidence_cannot_pass(light, request_doc):
    service.create(light, request_doc, "gaps")
    delivery = service.next_packet(light, "gaps")
    with pytest.raises(AgentError, match="Required gaps remain"):
        service.submit(light, "gaps", feedback(delivery, "sufficient"))
    update = {
        "requirement_id": request_doc["requirements"][0]["id"],
        "status": "supported",
        "evidence_ids": ["fake"],
        "reason": "check",
    }
    with pytest.raises(AgentError, match="Evidence must belong"):
        service.submit(light, "gaps", feedback(delivery, updates=[update]))
    service.submit(light, "gaps", feedback(delivery))
    assert service.status(light, "gaps")["coverage_status"] == "partial"


def test_restore_persisted_evidence_invalidates_old_delivery(light, request_doc):
    service.create(light, request_doc, "recover")
    delivery = service.next_packet(light, "recover")
    context = packet(light, delivery)
    item = context["reads"][0]
    source = light.repo_path / item["path"]
    source.write_text(source.read_text() + "\n// moved on\n")
    restored = service.restore(light, "recover", [item["evidence_id"]])
    recovered = packet(light, restored)
    assert restored["delivery_id"] != delivery["delivery_id"]
    assert recovered["reads"] == [item]
    assert recovered["recovery"]["live_source_revalidated"] is False
    with pytest.raises(AgentError, match="active task delivery"):
        service.submit(light, "recover", feedback(delivery))
    assert service.submit(light, "recover", feedback(restored))["accepted"]


def test_pending_expansion_is_preserved_on_restore(light, request_doc):
    service.create(light, request_doc, "pending")
    delivery = service.next_packet(light, "pending")
    service.submit(
        light,
        "pending",
        feedback(
            delivery,
            "expand",
            exploration={"queries": [{"purpose": "behavior", "query": "MessagesStorage"}]},
        ),
    )
    restored = service.restore(light, "pending")
    assert restored["next"] == "evidence next"
    second = service.next_packet(light, "pending")
    assert packet(light, second)["queries"][0]["query"] == "MessagesStorage"


@pytest.mark.parametrize("artifact", ["input.json", "context", "checkpoint"])
def test_tampered_artifacts_rejected(light, request_doc, artifact):
    service.create(light, request_doc, "tamper")
    delivery = service.next_packet(light, "tamper")
    root = service.task_path(light, "tamper")
    path = (
        root / artifact
        if artifact == "input.json"
        else (
            root / "contexts" / (delivery["context_id"] + ".json")
            if artifact == "context"
            else Path(read_json(root / "checkpoint.json")["path"])
        )
    )
    value = read_json(path)
    value["unexpected"] = "changed"
    path.write_text(json.dumps(value))
    with pytest.raises(AgentError):
        service.restore(light, "tamper")


def test_pause_and_no_progress(light, request_doc):
    light.max_no_progress_rounds = 1
    service.create(light, request_doc, "stop")
    service.next_packet(light, "stop")
    service.set_state(light, "stop", "pause")
    assert service.restore(light, "stop")["status"] == "paused"
    with pytest.raises(AgentError, match="Resume"):
        service.next_packet(light, "stop")
    service.set_state(light, "stop", "resume")
    delivery = service.next_packet(light, "stop")
    no_match = {"queries": [{"purpose": "behavior", "query": "zzzznoresultzzzz"}]}
    service.submit(light, "stop", feedback(delivery, "expand", exploration=no_match))
    delivery = service.next_packet(light, "stop")
    with pytest.raises(AgentError, match="Submit partial evidence"):
        service.submit(light, "stop", feedback(delivery, "expand", exploration=no_match))
    assert service.submit(light, "stop", feedback(delivery))["accepted"]


def test_declared_receiver_disambiguates_and_reverse_graph(config):
    config.graph_mode = "on_demand"
    (config.repo_path / "Scope.java").write_text("""
package demo;
class Store { void save() {} }
class Other { void save() {} }
class Caller {
    private Store storage;
    void execute() { storage.save(); }
    void executeParameter(Store storage) { storage.save(); }
}
""")
    build_index(config)
    with Repository(config) as repo:
        for name in ("execute", "executeParameter"):
            source = repo.db.execute("SELECT uid FROM nodes WHERE name=?", (name,)).fetchone()[0]
            graph = repo.traverse([source], depth=1, kinds=["calls"], direction="out")
            assert len(graph["edges"]) == 1
            target = graph["edges"][0]["dst"]
            assert repo.entity(target)["qualified_name"] == "demo.Store.save"
            reverse = repo.traverse([target], depth=1, kinds=["calls"], direction="in")
            assert source in {edge["src"] for edge in reverse["edges"]}


def test_shard_budget_reports_omissions(config):
    config.graph_mode = "on_demand"
    config.search_shard_limit = 1
    config.shard_count = 8
    for i in range(24):
        folder = config.repo_path / f"part{i}"
        folder.mkdir()
        (folder / "entry.py").write_text("def method():\n    # rarePayloadNeedle\n    return 0\n")
    build_index(config)
    with Repository(config) as repo:
        limited = repo.search("rarePayloadNeedle")
        assert limited["hits"]
        assert limited["unsearched_matching_shards"]
        assert limited["search_scope_complete"] is False
        expanded = repo.search("rarePayloadNeedle", all_shards=True)
        assert not expanded["unsearched_matching_shards"]


def test_unknown_expansion_keeps_active_delivery(light, request_doc):
    service.create(light, request_doc, "bad-seed")
    delivery = service.next_packet(light, "bad-seed")
    with pytest.raises(AgentError, match="does not belong"):
        service.submit(
            light, "bad-seed", feedback(delivery, "expand", exploration={"seeds": ["fake-symbol"]})
        )
    assert service.next_packet(light, "bad-seed")["delivery_id"] == delivery["delivery_id"]


@pytest.mark.parametrize("window", [{"start_line": 999999}, {"start_column": 999999}])
def test_invalid_source_window_keeps_active_delivery(light, request_doc, window):
    service.create(light, request_doc, "bad-window")
    delivery = service.next_packet(light, "bad-window")
    context = packet(light, delivery)
    uid = context["reads"][0]["uid"]
    with pytest.raises(AgentError) as exc:
        service.submit(
            light,
            "bad-window",
            feedback(
                delivery,
                "expand",
                exploration={"reads": [{"uid": uid, **window}]},
            ),
        )
    assert exc.value.code == "invalid_read"
    assert service.next_packet(light, "bad-window")["delivery_id"] == delivery["delivery_id"]
    assert service.submit(light, "bad-window", feedback(delivery))["accepted"]


def test_round_budget_exports_partial(light, request_doc):
    light.max_context_rounds = 1
    service.create(light, request_doc, "budget")
    delivery = service.next_packet(light, "budget")
    service.submit(
        light,
        "budget",
        feedback(
            delivery,
            "expand",
            exploration={"queries": [{"purpose": "state", "query": "savePinnedMessage"}]},
        ),
    )
    assert service.next_packet(light, "budget")["status"] == "blocked"
    assert service.status(light, "budget", export=True)["coverage_status"] == "partial"


def test_evidence_and_graph_tampering(light, request_doc):
    service.create(light, request_doc, "tamper-state")
    service.next_packet(light, "tamper-state")
    with service.Task(light, "tamper-state") as task:
        row = task.db.execute("SELECT id,content FROM evidence LIMIT 1").fetchone()
        value = json.loads(row["content"])
        value["text"] += "forged"
        task.db.execute("UPDATE evidence SET content=? WHERE id=?", (json.dumps(value), row["id"]))
        task.db.commit()
    with pytest.raises(AgentError, match="digest differs"):
        service.restore(light, "tamper-state")


def test_changed_policy_requires_new_task(light, request_doc):
    service.create(light, request_doc, "policy")
    light.search_shard_limit += 1
    with pytest.raises(AgentError, match="changing retrieval policy"):
        service.next_packet(light, "policy")
