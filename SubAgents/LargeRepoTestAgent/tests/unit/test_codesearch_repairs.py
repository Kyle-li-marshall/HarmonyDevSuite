import hashlib
import json
import subprocess
from types import SimpleNamespace

import pytest

from large_repo_test_agent.backends import codesearch_patches as patches
from large_repo_test_agent.backends.codesearch import CodeSearchBackend
from large_repo_test_agent.backends.codesearch_verify import verify_index
from large_repo_test_agent.indexing.builder import build_index
from large_repo_test_agent.retrieval.engine import Repository
from large_repo_test_agent.util import AgentError


def mapper(repo):
    backend = object.__new__(CodeSearchBackend)
    backend.repo = repo
    backend.binding = {"source_root": str(repo.config.repo_path), "source_commit": "test"}
    return backend


def test_zero_based_source_mapping_and_relation_uid(indexed):
    with Repository(indexed) as repo:
        backend = mapper(repo)
        definition = repo.db.execute("SELECT * FROM nodes WHERE name='pinMessage'").fetchone()
        candidate = {
            "id": f"Method:{definition['path']}:pinMessage:{definition['start_line'] - 1}",
            "name": "pinMessage",
            "filePath": definition["path"],
            "startLine": definition["start_line"] - 1,
        }
        mapped = backend._map(candidate)
        assert mapped["entity"]["uid"] == definition["uid"]
        assert mapped["match_line"] == definition["start_line"]
        del candidate["startLine"]
        candidate["uid"] = candidate.pop("id")
        assert backend._map(candidate)["entity"]["uid"] == definition["uid"]
        candidate["startLine"] = 0
        assert backend._map(candidate) is None
        mapped_file = backend._map(
            {"id": "File:" + definition["path"], "filePath": definition["path"]}
        )
        assert mapped_file["entity"]["kind"] == "file" and mapped_file["match_line"] == 1


def test_first_line_and_overloaded_symbol_mapping(config):
    source = config.repo_path / "Overloads.java"
    source.write_text("class Overloads {\n void handle() {}\n void handle(int id) {}\n}\n")
    build_index(config)
    with Repository(config) as repo:
        backend = mapper(repo)
        first = backend._map({"name": "Overloads", "filePath": source.name, "startLine": 0})
        assert first["entity"]["kind"] == "class" and first["match_line"] == 1
        for row in (1, 2):
            candidate = {
                "uid": f"Method:Overloads.java:handle:{row}",
                "name": "handle",
                "filePath": source.name,
            }
            mapped = backend._map(candidate)
            assert mapped["entity"]["start_line"] == row + 1
        assert backend._map({"name": "handle", "filePath": source.name}) is None


def hit(name, kind="function", module="app"):
    return {
        "entity": {
            "uid": name,
            "name": name,
            "kind": kind,
            "module": module,
            "qualified_name": "demo." + name,
            "path": name + ".java",
        },
        "match_line": 1,
        "channels": ["codesearch_bm25"],
    }


class SearchClient:
    def __init__(self, tables):
        self.tables, self.calls = tables, []

    def call(self, tool, arguments):
        assert tool == "bm25"
        self.calls.append(arguments)
        return self.tables.get(arguments["tableName"], [])[: arguments["limit"]]


def search_backend(repo, tables):
    backend = mapper(repo)
    backend.client = SearchClient(tables)
    backend._map = lambda candidate: candidate
    return backend


def test_cross_table_ranking_does_not_prefer_method_table(indexed):
    with Repository(indexed) as repo:
        backend = search_backend(
            repo,
            {
                "Method": [hit("noise" + str(i)) for i in range(5)],
                "Class": [hit("Controller", kind="class")],
            },
        )
        result = backend.search("Controller", 1, None, "behavior")
        assert result["hits"][0]["entity"]["name"] == "Controller"


def test_module_filter_widens_provider_top_k(indexed):
    with Repository(indexed) as repo:
        backend = search_backend(
            repo,
            {
                "Method": [
                    *[hit("noise" + str(i), module="other") for i in range(35)],
                    hit("pinMessage"),
                    hit("updatePinnedMessages"),
                ]
            },
        )
        result = backend.search("pin", 2, ["app"], "behavior")
        assert len(result["hits"]) == 2
        assert result["retrieval_rounds"] == 2
        assert result["provider_candidate_limit"] == 60
        assert not result["search_scope_complete"]


def test_module_filter_has_bounded_widening(indexed):
    with Repository(indexed) as repo:
        backend = search_backend(
            repo,
            {
                "Method": [hit("noise" + str(i), module="other") for i in range(150)],
            },
        )
        result = backend.search("pin", 1, ["app"], "behavior")
        assert result["hits"] == []
        assert result["provider_candidate_limit"] == 100
        assert result["retrieval_rounds"] == 3 and result["truncated"]
        assert max(c["limit"] for c in backend.client.calls) == 100


@pytest.fixture
def patch_package(tmp_path, monkeypatch):
    package = tmp_path / "codesearch"
    package.mkdir()
    (package / "package.json").write_text(json.dumps({"name": "codesearch", "version": "0.1.0"}))
    (package / "dist/cli").mkdir(parents=True)
    (package / "dist/cli/index.js").write_text("")
    originals = {"worker.js": "const eager = true;", "parser.js": "const row = false;"}
    spec, expected = {}, {}
    for name, text in originals.items():
        (package / name).write_text(text)
        before, after = ("true", "false") if "eager" in text else ("false", "true")
        spec[name] = (hashlib.sha256(text.encode()).hexdigest(), ((before, after),))
        expected[name] = hashlib.sha256(text.replace(before, after).encode()).hexdigest()
    monkeypatch.setattr(patches, "PATCHES", spec)
    monkeypatch.setattr(patches, "PATCHED_HASHES", expected)
    return package


def test_patch_installer_is_idempotent_and_attested(patch_package):
    first = patches.apply_patches(patch_package)
    assert patches.apply_patches(patch_package) == first
    identity = patches.runtime_identity(["node", str(patch_package / "dist/cli/index.js")])
    assert identity["patch_level"] == patches.PATCH_LEVEL
    assert identity["files"] == first["files"]


def test_patch_conflict_does_not_partially_edit_package(patch_package):
    first = (patch_package / "worker.js").read_text()
    (patch_package / "parser.js").write_text("upstream changed")
    with pytest.raises(AgentError, match="Unreviewed"):
        patches.apply_patches(patch_package)
    assert (patch_package / "worker.js").read_text() == first
    assert not (patch_package / "lrta-patches.json").exists()


def test_patch_identity_detects_modified_runtime(patch_package):
    patches.apply_patches(patch_package)
    (patch_package / "worker.js").write_text("modified")
    with pytest.raises(AgentError, match="patch files changed"):
        patches.runtime_identity(["node", str(patch_package / "dist/cli/index.js")])


def test_unknown_runtime_is_not_mislabeled():
    assert patches.runtime_identity([]) is None
    assert patches.runtime_identity(["custom-code-search"]) is None


def test_patch_upgrade_applies_only_remaining_edits(patch_package, monkeypatch):
    path = patch_package / "worker.js"
    original_hash, edits = patches.PATCHES["worker.js"]
    old_text = path.read_text().replace(*edits[0])
    path.write_text(old_text)
    old_hash = hashlib.sha256(old_text.encode()).hexdigest()
    monkeypatch.setitem(patches.PREVIOUS_HASHES, "worker.js", {old_hash: 1})
    monkeypatch.setitem(patches.PATCHES, "worker.js", (original_hash, (*edits, ("eager", "lazy"))))
    expected = hashlib.sha256(old_text.replace("eager", "lazy").encode()).hexdigest()
    monkeypatch.setitem(patches.PATCHED_HASHES, "worker.js", expected)
    result = patches.apply_patches(patch_package)
    assert result["files"]["worker.js"] == expected
    assert patches.apply_patches(patch_package) == result


@pytest.mark.parametrize("code,output", [(1, ""), (-6, ""), (0, "not json"), (0, "{}")])
def test_index_health_check_rejects_failure(tmp_path, monkeypatch, code, output):
    monkeypatch.setattr(
        "large_repo_test_agent.backends.codesearch_verify.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(returncode=code, stdout=output),
    )
    with pytest.raises(AgentError) as error:
        verify_index(["node", str(tmp_path / "index.js")], tmp_path / "output", {}, 1)
    assert error.value.code == "backend_verification_failed"


def test_index_health_check_timeout_is_reported(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise subprocess.TimeoutExpired("node", 1)

    monkeypatch.setattr("large_repo_test_agent.backends.codesearch_verify.subprocess.run", fail)
    with pytest.raises(AgentError, match="timed out"):
        verify_index(["node", str(tmp_path / "index.js")], tmp_path / "output", {}, 1)
