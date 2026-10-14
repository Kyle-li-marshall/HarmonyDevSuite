import copy
from pathlib import Path

import pytest

from large_repo_test_agent.context.collector import collect
from large_repo_test_agent.context.navigation import pack_graph
from large_repo_test_agent.context.windows import read_window
from large_repo_test_agent.contracts.cases import normalize_cases
from large_repo_test_agent.evidence import service
from large_repo_test_agent.evidence.contracts import from_case
from large_repo_test_agent.indexing.builder import build_index
from large_repo_test_agent.indexing.compatibility import config_index_ast, verify_reuse
from large_repo_test_agent.retrieval.engine import Repository
from large_repo_test_agent.util import AgentError, atomic_json, file_hash, read_json


def response(job, outcome="partial", updates=None):
    return {
        "schema": "lrta.evidence-feedback/v1",
        "task_id": job["task_id"],
        "delivery_id": job["delivery_id"],
        "outcome": outcome,
        "updates": updates or [],
        "exploration": {},
    }


def test_syntax_window_keeps_condition_and_tail_assignment(config):
    before = "\n".join(f"    int before{i} = {i};" for i in range(170))
    branch = "\n".join(f"      int branch{i} = {i};" for i in range(60))
    after = "\n".join(f"    int after{i} = {i};" for i in range(170))
    text = f"class Wide {{\n  int value;\n  void apply(boolean allowed) {{\n{before}\n    if (allowed) {{\n{branch}\n      value = 99;\n    }}\n{after}\n  }}\n}}\n"
    (config.repo_path / "app/Wide.java").write_text(text)
    build_index(config)
    anchor = next(i for i, line in enumerate(text.splitlines(), 1) if "int branch0 " in line)
    with Repository(config) as repo:
        uid = repo.locate("app/Wide.java", anchor)["candidates"][0]["uid"]
        source = read_window(repo, uid, anchor, max_lines=90)
        assert "if (allowed)" in source["text"] and "value = 99;" in source["text"]
        assert source["window"]["complete"]
        assert source["next"]
        following = read_window(repo, uid, **source["next"], max_lines=10, mode="lines")
        assert following["start_line"] > source["end_line"]


def test_explicit_window_needs_no_graph_or_search(indexed, cases_doc, monkeypatch):
    with Repository(indexed) as repo:
        uid = repo.search("pinMessage")["hits"][0]["entity"]["uid"]

        def forbidden(*args, **kwargs):
            raise AssertionError("Known source location should not rediscover a graph")

        monkeypatch.setattr(repo, "traverse", forbidden)
        monkeypatch.setattr(repo, "search", forbidden)
        result = collect(
            repo, normalize_cases(cases_doc)[0], indexed.context_tokens, {"reads": [{"uid": uid}]}
        )
        assert result["reads"] and not result["search"]["hits"]


def test_graph_pack_retains_requested_four_hop_path():
    nodes = [
        {
            "uid": str(i),
            "kind": "function",
            "name": f"f{i}",
            "path": "a.java",
            "start_line": i + 1,
            "end_line": i + 1,
        }
        for i in range(5)
    ]
    edges = [
        {
            "id": f"e{i}",
            "src": str(i),
            "dst": str(i + 1),
            "kind": "calls",
            "path": "a.java",
            "line": i + 1,
            "confidence": "candidate",
        }
        for i in range(4)
    ]
    graph = {
        "nodes": nodes,
        "edges": edges,
        "frontier": [],
        "truncated": False,
        "depth": 4,
        "direction": "out",
    }
    result = pack_graph(graph, ["0"], 8000, 12)
    assert any(len(path["edges"]) == 4 for path in result["paths"])


def test_supported_feedback_requires_real_claim_citations(indexed, cases_doc):
    indexed.require_source_checks = True
    request = from_case(normalize_cases(cases_doc)[0])
    service.create(indexed, request, "claims")
    job = service.next_packet(indexed, "claims")
    source = read_json(Path(job["context_path"]))["reads"][0]
    update = {
        "requirement_id": request["requirements"][0]["id"],
        "status": "supported",
        "evidence_ids": [source["evidence_id"]],
        "reason": "Inspected source",
    }
    with pytest.raises(AgentError, match="claim-level"):
        service.submit(indexed, "claims", response(job, updates=[update]))
    check = {
        "aspect": "action",
        "claim": "Source action",
        "evidence_id": source["evidence_id"],
        "start_line": source["start_line"],
        "end_line": source["end_line"],
        "quote": "this text was not in the source",
    }
    update["checks"] = [check]
    with pytest.raises(AgentError, match="Quoted source"):
        service.submit(indexed, "claims", response(job, updates=[update]))
    check["quote"] = source["text"].strip()
    assert service.submit(indexed, "claims", response(job, updates=[update]))["accepted"]


def test_completed_task_can_reopen_one_gap_without_losing_sources(indexed, cases_doc):
    request = from_case(normalize_cases(cases_doc)[0])
    service.create(indexed, request, "reopen")
    first = service.next_packet(indexed, "reopen")
    source = read_json(Path(first["context_path"]))["reads"][0]
    service.submit(indexed, "reopen", response(first))
    before = service.status(indexed, "reopen")
    service.expand(
        indexed,
        "reopen",
        {
            "requirement_ids": [request["requirements"][0]["id"]],
            "reason": "Need the missing assignment",
            "exploration": {"reads": [{"uid": source["uid"], "mode": "lines", "max_lines": 1}]},
        },
    )
    second = service.next_packet(indexed, "reopen")
    assert second["delivery_id"] != first["delivery_id"]
    assert service.status(indexed, "reopen")["evidence_count"] >= before["evidence_count"]
    assert read_json(Path(second["context_path"]))["gap_ids"] == [request["requirements"][0]["id"]]


def test_reuse_export_revalidates_source_and_does_not_inherit_conclusions(indexed, cases_doc):
    request = from_case(normalize_cases(cases_doc)[0])
    service.create(indexed, request, "original")
    job = service.next_packet(indexed, "original")
    service.submit(indexed, "original", response(job))
    original = service.status(indexed, "original", True)
    folder = Path(original["export_path"])
    service.create(indexed, request, "followup", folder)
    new = service.status(indexed, "followup")
    assert new["evidence_count"] == original["evidence_count"]
    assert all(row["status"] == "missing_source" for row in new["requirements"])
    assert service.status(indexed, "original")["status"] == "completed"
    bad = copy.deepcopy(read_json(folder / "source_evidence.json"))
    bad[0]["text"] += "modified"
    atomic_json(folder / "source_evidence.json", bad)
    with pytest.raises(AgentError, match="source"):
        service.create(indexed, request, "bad-import", folder)


def test_remaining_generation_budget_can_deliver_smaller_packet(indexed, cases_doc):
    indexed.context_tokens = 6000
    indexed.max_total_context_tokens = 6500
    request = from_case(normalize_cases(cases_doc)[0])
    service.create(indexed, request, "remaining")
    first = service.next_packet(indexed, "remaining")
    source = read_json(Path(first["context_path"]))["reads"][0]
    remaining = 6500 - service.status(indexed, "remaining")["metrics"]["generated_tokens"]
    assert 512 <= remaining < 6000
    service.submit(
        indexed,
        "remaining",
        {
            **response(first, "expand"),
            "exploration": {"reads": [{"uid": source["uid"], "max_lines": 1}]},
        },
    )
    second = service.next_packet(indexed, "remaining")
    assert "context_path" in second
    assert read_json(Path(second["context_path"]))["budget"]["limit"] == remaining


def test_character_continuation_preserves_source(indexed):
    with Repository(indexed) as repo:
        uid = repo.search("pinMessage")["hits"][0]["entity"]["uid"]
        expected = repo.read(uid, max_lines=300, max_chars=32000)
        window = read_window(repo, uid, max_chars=64)
        fragments = [window["text"]]
        while window["next"]:
            previous = window["next"]
            window = read_window(repo, uid, **previous, max_chars=64, mode="lines")
            assert window["next"] != previous
            fragments.append(window["text"])
        assert "".join(fragments) == expected["text"]


def test_index_reuse_attests_index_inputs_and_package_versions(indexed):
    import large_repo_test_agent

    source = Path(large_repo_test_agent.__file__).parent
    protected = (
        "indexing/__init__.py",
        "indexing/builder.py",
        "indexing/inventory.py",
        "indexing/parsers.py",
        "storage/__init__.py",
        "storage/database.py",
        "graph/model.py",
        "util.py",
        "__init__.py",
    )
    with Repository(indexed) as repo:
        record = {
            "schema": "lrta.index-compatibility/v1",
            "snapshot": repo.snapshot,
            "manifest_sha256": file_hash(repo.root / "manifest.json"),
            "toolchain": repo.manifest["toolchain"],
            "config_index_ast": config_index_ast(source),
            "index_inputs": {name: file_hash(source / name) for name in protected},
        }
        indexed.index_compatibility = indexed.runtime_dir / "reuse.json"
        atomic_json(indexed.index_compatibility, record)
        current = {**repo.manifest["toolchain"], "implementation": "query-only-change"}
        verify_reuse(indexed, repo.root, repo.manifest, current)
        with pytest.raises(AgentError, match="interpretation"):
            verify_reuse(indexed, repo.root, repo.manifest, {**current, "new-parser": "2"})
        record["index_inputs"]["indexing/parsers.py"] = "changed"
        atomic_json(indexed.index_compatibility, record)
        with pytest.raises(AgentError, match="interpretation"):
            verify_reuse(indexed, repo.root, repo.manifest, current)
