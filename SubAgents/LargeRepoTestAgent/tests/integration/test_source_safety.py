import pytest

from large_repo_test_agent.indexing import builder
from large_repo_test_agent.retrieval.engine import Repository
from large_repo_test_agent.util import AgentError, file_hash


def test_failed_incremental_build_does_not_replace_snapshot(indexed, monkeypatch):
    previous = builder.current_snapshot(indexed)
    original = file_hash(previous / "catalog.sqlite")
    source = indexed.repo_path / "core/MessagesController.java"
    source.write_text(source.read_text() + "\n// changed\n")

    def fail(*args):
        raise RuntimeError("Simulated extractor crash")

    monkeypatch.setattr(builder, "extract", fail)
    with pytest.raises(RuntimeError, match="Simulated"):
        builder.build_index(indexed)
    assert builder.current_snapshot(indexed) == previous
    assert file_hash(previous / "catalog.sqlite") == original
    assert not list(indexed.index_root.glob(".build-*"))


def test_edits_during_index_are_not_published(config, monkeypatch):
    real = builder.extract
    modified = False

    def mutate(db, row, source, *args):
        nonlocal modified
        result = real(db, row, source, *args)
        if not modified:
            path = config.repo_path / row["path"]
            path.write_text(path.read_text() + "\n// simultaneous edit\n")
            modified = True
        return result

    monkeypatch.setattr(builder, "extract", mutate)
    with pytest.raises(AgentError) as exc:
        builder.build_index(config)
    assert exc.value.code == "source_changed"
    assert not (config.index_root / "current.json").exists()


def test_route_uses_module_catalog_without_declaring_complete_coverage(indexed):
    with Repository(indexed) as repo:
        result = repo.route("pinMessage")
        assert result["modules"][0]["name"] == "core"
        assert result["hard_boundary"] is False
