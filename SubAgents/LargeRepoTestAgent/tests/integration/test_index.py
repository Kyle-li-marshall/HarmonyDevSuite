import subprocess

import pytest

from large_repo_test_agent.indexing.builder import build_index, current_snapshot
from large_repo_test_agent.retrieval.engine import Repository
from large_repo_test_agent.util import AgentError, file_hash


def test_search_graph_event_chain_and_resources(indexed):
    with Repository(indexed) as repo:
        hits = repo.search("pinMessage")["hits"]
        assert hits[0]["entity"]["name"] == "pinMessage"
        graph = repo.traverse([hits[0]["entity"]["uid"]], depth=5, max_nodes=80, fanout=40)
        names = {node["name"] for node in graph["nodes"]}
        assert {
            "pinMessage",
            "updatePinnedMessages",
            "didReceivedNotification",
            "updatePinnedMessageView",
        } <= names
        assert {"calls", "publishes", "handles"} <= {edge["kind"] for edge in graph["edges"]}
        assert all(
            edge["confidence"] == "candidate" for edge in graph["edges"] if edge["kind"] == "calls"
        )
        event = next(node for node in graph["nodes"] if node["kind"] == "event")
        with pytest.raises(AgentError) as exc:
            repo.read(event["uid"])
        assert exc.value.code == "no_source"
        resource = repo.db.execute(
            "SELECT uid FROM nodes WHERE kind='resource' AND name='string.PinMessage'"
        ).fetchone()[0]
        graph = repo.traverse([resource])
        assert any(node["kind"] == "resource_definition" for node in graph["nodes"])
        assert any(node["name"] == "createView" for node in graph["nodes"])


def test_module_filters_before_result_limit_and_alias_search(indexed):
    with Repository(indexed) as repo:
        hits = repo.search("pinMessage", limit=1, modules=["core"])
        assert hits["hits"][0]["entity"]["module"] == "core"
        assert hits["global_fallback_available"]
        assert repo.search("置顶")["hits"]


def test_snapshot_reuse_and_incremental_caller_invalidation(indexed):
    old_root = current_snapshot(indexed)
    original_hashes = {p.name: file_hash(p) for p in (old_root / "shards").glob("*.sqlite")}
    reuse = build_index(indexed)
    assert reuse["reused_snapshot"]
    target = indexed.repo_path / "storage/MessagesStorage.java"
    target.write_text(target.read_text().replace("updatePinnedMessages", "storePinnedMessages"))
    with pytest.raises(AgentError) as exc:
        Repository(indexed)
    assert exc.value.code == "stale_index"
    new = build_index(indexed)
    assert new["metrics"]["changed_files"] == 1
    assert new["metrics"]["reused_files"] == 3
    assert new["snapshot"] != old_root.name
    assert original_hashes == {p.name: file_hash(p) for p in (old_root / "shards").glob("*.sqlite")}
    with Repository(indexed) as repo:
        assert not repo.db.execute(
            "SELECT uid FROM nodes WHERE name='updatePinnedMessages'"
        ).fetchone()
        assert not repo.db.execute(
            "SELECT e.id FROM edges e LEFT JOIN nodes n ON e.dst=n.uid WHERE n.uid IS NULL"
        ).fetchone()
        assert repo.db.execute("SELECT count(*) FROM unresolved").fetchone()[0] > 0


def test_deletion_removes_nodes_references_and_chunks(indexed):
    (indexed.repo_path / "core/MessagesController.java").unlink()
    report = build_index(indexed)
    assert report["metrics"]["deleted_files"] == 1
    with Repository(indexed) as repo:
        assert (
            repo.db.execute(
                "SELECT count(*) FROM nodes WHERE path='core/MessagesController.java'"
            ).fetchone()[0]
            == 0
        )
        assert not any(
            hit["entity"]["path"] == "core/MessagesController.java"
            for hit in repo.search("pinMessage")["hits"]
        )


def test_source_hash_read_cache_and_continuation(indexed):
    with Repository(indexed) as repo:
        file_node = repo.db.execute(
            "SELECT uid FROM nodes WHERE kind='file' AND path='app/ChatActivity.java'"
        ).fetchone()[0]
        first = repo.read(file_node, max_lines=3)
        assert first["truncated"] and first["next"]["start_line"] == 4
        assert repo.read(file_node, max_lines=3)["cache_hit"]
        next_read = repo.read(file_node, **first["next"], max_lines=3)
        assert next_read["start_line"] == 4
        (indexed.repo_path / "app/ChatActivity.java").write_text("changed")
        with pytest.raises(AgentError) as exc:
            repo.read(file_node)
        assert exc.value.code == "stale_index"


def test_long_line_search_reads_the_matched_segment(config):
    config.chunk_chars = 256
    (config.repo_path / "long.txt").write_text("x " * 2000 + "uniqueTarget\n")
    build_index(config)
    with Repository(config) as repo:
        hit = repo.search("uniqueTarget")["hits"][0]
        assert hit["match_column"] > 0
        assert "uniqueTarget" in repo.read(hit["entity"]["uid"])["text"]


@pytest.mark.parametrize(
    "extension,source,symbol",
    [
        (
            "kt",
            "package demo\nclass Store {\nfun finish(id: Int) {\n other.update(id)\n}\n}\n",
            "finish",
        ),
        ("ts", "export function finish() { other.update(); }", "finish"),
        ("js", "function finish() { other.update(); }", "finish"),
        ("py", "def finish():\n    other.update()\n", "finish"),
        ("c", "void finish(void) { update(); }", "finish"),
        ("cpp", "class Store { public: void finish() { update(); } };", "finish"),
    ],
)
def test_supported_ast_languages(config, extension, source, symbol):
    path = config.repo_path / ("example." + extension)
    path.write_text(source)
    build_index(config)
    with Repository(config) as repo:
        row = repo.db.execute(
            "SELECT kind FROM nodes WHERE path=? AND name=?", (path.name, symbol)
        ).fetchone()
        assert row is not None and row[0] == "function"
        assert (
            repo.db.execute("SELECT count(*) FROM refs WHERE path=?", (path.name,)).fetchone()[0]
            > 0
        )


def test_coverage_for_arkts_syntax_failures_limits_and_symlinks(config, tmp_path):
    (config.repo_path / "Page.ets").write_text(
        "@Entry\n@Component\nstruct Page { build() { Text('x') } }"
    )
    (config.repo_path / "Broken.java").write_text("class Broken { void bad( {")
    (config.repo_path / "Huge.java").write_text("x" * (config.max_file_bytes + 1))
    (config.repo_path / "unknown.xyz").write_text("ignored")
    (config.repo_path / "secret.java").symlink_to(tmp_path / "outside")
    build_index(config)
    with Repository(config) as repo:
        statuses = {row["path"]: row["status"] for row in repo.db.execute("SELECT * FROM files")}
        assert statuses["Page.ets"] == "partial_ast"
        assert statuses["Broken.java"] == "partial_ast"
        assert statuses["Huge.java"] == "oversized"
        assert statuses["unknown.xyz"] == "unsupported"
        assert statuses["secret.java"] == "nonregular"
        page = repo.coverage(limit=2)
        assert len(page["files"]) == 2 and page["next_offset"] == 2


def test_missing_git_submodule_is_visible_without_network(config):
    def git(*args):
        return subprocess.run(
            ["git", "-C", str(config.repo_path), *args], check=True, capture_output=True, text=True
        ).stdout.strip()

    git("init", "-q")
    git(
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "--allow-empty",
        "-qm",
        "fixture",
    )
    commit = git("rev-parse", "HEAD")
    git("add", ".")
    git("update-index", "--add", "--cacheinfo", "160000," + commit + ",vendor/missing")
    report = build_index(config)
    assert report["coverage"]["missing_submodule"] == 1


def test_graph_budget_is_explicit(indexed):
    with Repository(indexed) as repo:
        seed = repo.db.execute("SELECT uid FROM nodes WHERE kind='event'").fetchone()[0]
        graph = repo.traverse([seed], depth=3, max_nodes=2, fanout=1, max_edges=1)
        assert len(graph["nodes"]) <= 2 and len(graph["edges"]) <= 1
        assert graph["truncated"]


def test_new_build_marker_reclassifies_unchanged_source(config):
    nested = config.repo_path / "app" / "nested"
    nested.mkdir()
    (nested / "Nested.java").write_text("class Nested { void specialAction() {} }")
    build_index(config)
    with Repository(config) as repo:
        assert (
            repo.db.execute(
                "SELECT module FROM files WHERE path='app/nested/Nested.java'"
            ).fetchone()[0]
            == "app"
        )
    (nested / "build.gradle").write_text("// New logical build module")
    build_index(config)
    with Repository(config) as repo:
        assert (
            repo.db.execute(
                "SELECT module FROM files WHERE path='app/nested/Nested.java'"
            ).fetchone()[0]
            == "app/nested"
        )
