from pathlib import Path

import pytest

from large_repo_test_agent.context.collector import collect, estimated_tokens
from large_repo_test_agent.context.navigation import pack_graph
from large_repo_test_agent.contracts.cases import normalize_cases
from large_repo_test_agent.evidence import service
from large_repo_test_agent.evidence.contracts import from_case
from large_repo_test_agent.indexing.builder import build_index
from large_repo_test_agent.retrieval.engine import Repository
from large_repo_test_agent.retrieval.ranking import locale
from large_repo_test_agent.util import AgentError, read_json


def create(config, cases_doc, task_id):
    service.create(config, from_case(normalize_cases(cases_doc)[0]), task_id)
    return service.next_packet(config, task_id)


def request(job, uid, lines=1):
    return {
        "schema": "lrta.evidence-feedback/v1",
        **{key: job[key] for key in ("task_id", "delivery_id")},
        "outcome": "expand",
        "updates": [],
        "exploration": {"reads": [{"uid": uid, "max_lines": lines}]},
    }


def test_graph_paths_survive_context_budget_and_full_graph_is_retained(indexed, cases_doc):
    job = create(indexed, cases_doc, "graph-paths")
    packet = read_json(Path(job["context_path"]))
    graph = packet["graph"]
    assert graph["edges"] and graph["paths"]
    assert estimated_tokens(graph) <= indexed.context_graph_tokens
    assert (
        estimated_tokens(packet) == packet["budget"]["estimated_tokens"] <= indexed.context_tokens
    )
    edges = {edge["id"]: edge for edge in graph["edges"]}
    for path in graph["paths"]:
        assert len(path["nodes"]) == len(path["edges"]) + 1
        for i, uid in enumerate(path["edges"]):
            assert {edges[uid]["src"], edges[uid]["dst"]} == set(path["nodes"][i : i + 2])
    with service.Task(indexed, "graph-paths") as run:
        assert run.db.execute("SELECT count(*) FROM edges").fetchone()[0] >= len(edges)
        trace = read_json(run.root / "navigation" / (packet["context_id"] + ".json"))
        assert trace["graph"]["edges"]
        assert all("file_sha256" in edge for edge in trace["graph"]["edges"])


def test_graph_frontier_is_deduplicated_and_never_replaces_all_paths(indexed):
    with Repository(indexed) as repo:
        uid = repo.search("pinMessage")["hits"][0]["entity"]["uid"]
        raw = repo.traverse([uid], depth=3)
        raw["frontier"] = [{"uid": uid, "reason": "context_budget"}] * 100
        for budget in (1000, 1600, 2400):
            packed = pack_graph(raw, [uid], budget, 12)
            assert packed["edges"]
            assert len(packed["frontier"]) <= 1
            assert estimated_tokens(packed) <= budget


def test_explicit_gap_read_does_not_repeat_full_case_search(indexed, cases_doc):
    job = create(indexed, cases_doc, "delta")
    with Repository(indexed) as repo:
        uid = repo.search("updatePinnedMessages")["hits"][0]["entity"]["uid"]
    service.submit(indexed, "delta", request(job, uid))
    next_job = service.next_packet(indexed, "delta")
    packet = read_json(Path(next_job["context_path"]))
    assert packet["queries"] == [] and packet["search"]["hits"] == []
    assert len(packet["reads"]) == 1 and packet["reads"][0]["uid"] == uid
    assert packet["previous_context"]["evidence_catalog"]


def test_repeated_no_progress_stops_expansion_but_keeps_job_for_partial_result(indexed, cases_doc):
    job = create(indexed, cases_doc, "no-progress")
    uid = read_json(Path(job["context_path"]))["reads"][0]["uid"]
    stopped = False
    for _ in range(5):
        try:
            service.submit(indexed, "no-progress", request(job, uid))
        except AgentError as exc:
            assert exc.code == "no_context_progress"
            stopped = True
            break
        job = service.next_packet(indexed, "no-progress")
    assert stopped
    assert service.status(indexed, "no-progress")["status"] == "active"
    assert service.next_packet(indexed, "no-progress")["delivery_id"] == job["delivery_id"]


def test_resume_accounts_for_repeated_delivery_without_regenerating(indexed, cases_doc):
    first = create(indexed, cases_doc, "deliveries")
    service.set_state(indexed, "deliveries", "pause")
    service.set_state(indexed, "deliveries", "resume")
    second = service.next_packet(indexed, "deliveries")
    assert first["context_id"] == second["context_id"]
    with pytest.raises(AgentError) as exc:
        service.submit(indexed, "deliveries", request(first, "unused"))
    assert exc.value.code == "stale_delivery"
    metrics = service.status(indexed, "deliveries")["metrics"]
    assert metrics["rounds"] == 1 and metrics["deliveries"] == 2
    assert metrics["delivered_tokens"] == 2 * metrics["generated_tokens"]
    assert metrics["actual_model_usage"]["tokens"] is None


def test_resource_variants_do_not_dominate_behavior_routing(config):
    config.resource_locales = ["default", "zh-rCN"]
    for language in [
        "default",
        "zh-rCN",
        *[chr(97 + i // 26) + chr(97 + i % 26) for i in range(40)],
    ]:
        folder = (
            config.repo_path
            / "labels"
            / "res"
            / ("values" if language == "default" else "values-" + language)
        )
        folder.mkdir(parents=True)
        (folder / "strings.xml").write_text(
            '<resources>\n<string name="submitSearch">Search query</string>\n</resources>'
        )
    (config.repo_path / "app" / "SearchPage.java").write_text(
        "class SearchPage {\n void submitSearch() { gateway.search(); }\n}\n"
    )
    (config.repo_path / "core" / "MediaBrowser.java").write_text(
        "class MediaBrowser {\n void submitSearch() { player.search(); }\n}\n"
    )
    build_index(config)
    with Repository(config) as repo:
        assert repo.route("SearchPage submitSearch")["modules"][0]["name"] == "app"
        hits = repo.search("SearchPage submitSearch")["hits"]
        assert hits[0]["entity"]["path"] == "app/SearchPage.java"
        resources = repo.search("string.submitSearch", limit=20, purpose="resource")["hits"]
        variants = [hit for hit in resources if hit["entity"]["kind"] == "resource_definition"]
        assert {locale(hit["entity"]) for hit in variants} == {"default", "zh-rCN"}
        all_hits = repo.search(
            "string.submitSearch", limit=100, purpose="resource", all_locales=True
        )["hits"]
        assert (
            len(
                [
                    hit
                    for hit in all_hits
                    if hit["entity"]["kind"] == "resource_definition"
                    and hit["entity"]["name"] == "string.submitSearch"
                ]
            )
            == 42
        )


def test_unknown_purpose_rejected(indexed):
    with Repository(indexed) as repo:
        with pytest.raises(AgentError):
            repo.search("pinMessage", purpose="made-up")


def test_policy_change_requires_new_task(indexed, cases_doc):
    create(indexed, cases_doc, "policy-pinned")
    indexed.resource_locales.append("zh-rCN")
    with pytest.raises(AgentError) as exc:
        service.next_packet(indexed, "policy-pinned")
    assert exc.value.code == "task_policy_changed"


def test_known_source_can_be_referenced_without_repeating_body(indexed, cases_doc):
    case = normalize_cases(cases_doc)[0]
    with Repository(indexed) as repo:
        first = collect(repo, case, indexed.context_tokens)
        known = {item["evidence_id"]: item for item in first["reads"]}
        second = collect(repo, case, indexed.context_tokens, known_evidence=known)
    assert second["reused_evidence"]
    assert estimated_tokens(second) < estimated_tokens(first)


def test_blank_structured_query_keeps_active_delivery(indexed, cases_doc):
    job = create(indexed, cases_doc, "blank-query")
    response = request(job, "unused")
    response["exploration"] = {"queries": [{"purpose": "behavior", "query": "   "}]}
    with pytest.raises(AgentError) as exc:
        service.submit(indexed, "blank-query", response)
    assert exc.value.code == "invalid_evidence_contract"
    assert service.next_packet(indexed, "blank-query")["delivery_id"] == job["delivery_id"]


def test_resource_grouping_preserves_nonlanguage_variants():
    from large_repo_test_agent.retrieval.ranking import resource_group, select_variants

    def hit(folder):
        return {
            "entity": {
                "uid": folder,
                "kind": "resource_definition",
                "name": "string.label",
                "path": f"app/res/{folder}/strings.xml",
                "module": "app",
            }
        }

    hits = [
        hit(folder)
        for folder in ("values", "values-fr", "values-night", "values-fr-night", "values-car")
    ]
    selected = select_variants(hits, ["default"], False)
    assert {item["entity"]["uid"] for item in selected} == {"values", "values-night", "values-car"}
    assert resource_group(hit("values-night")["entity"]) != resource_group(hit("values")["entity"])


def test_complete_entity_read_has_no_invalid_continuation(indexed):
    with Repository(indexed) as repo:
        uid = repo.search("pinMessage")["hits"][0]["entity"]["uid"]
        read = repo.read(uid)
        assert read["end_line"] == repo.entity(uid)["end_line"]
        assert read["next"] is None and not read["truncated"]
