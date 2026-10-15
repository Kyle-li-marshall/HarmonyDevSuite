import shutil
import subprocess
from pathlib import Path

import pytest

from large_repo_test_agent.cli import dispatch, parser
from large_repo_test_agent.indexing import builder, compatibility
from large_repo_test_agent.integrations import a2h_batch
from large_repo_test_agent.retrieval.engine import Repository
from large_repo_test_agent.util import AgentError, atomic_json, file_hash, read_json


@pytest.fixture(params=("on_demand", "materialized"))
def reuse_index(config, tmp_path, monkeypatch, request):
    config.graph_mode = request.param
    checkout = tmp_path / "lrta"
    source = checkout / "src/large_repo_test_agent"
    original = Path(builder.__file__).resolve().parents[1]
    shutil.copytree(original, source, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(checkout), *args], capture_output=True, text=True, check=True
        ).stdout.strip()

    git("init", "-q")
    git("add", "src")
    git(
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "-qm",
        "baseline",
    )
    monkeypatch.setattr(builder, "__file__", str(source / "indexing/builder.py"))
    monkeypatch.setattr(compatibility, "__file__", str(source / "indexing/compatibility.py"))
    builder.build_index(config)
    (source / "cli.py").write_text((source / "cli.py").read_text() + "\n# Query-only change.\n")
    return config, source, git


def test_cli_attestation_reuses_immutable_index_through_batch(reuse_index, monkeypatch):
    config, source, git = reuse_index
    root = builder.current_snapshot(config)
    manifest = read_json(root / "manifest.json")
    original_hash = file_hash(root / "manifest.json")
    with pytest.raises(AgentError) as exc:
        a2h_batch.build_shared(config, rebuild=False)
    assert exc.value.code == "stale_index"

    args = parser().parse_args(["index", "reuse", "--revision", "HEAD"])
    result = dispatch(args, config)
    assert result["ok"] and result["rebuilt"] is False
    assert result["snapshot"] == manifest["snapshot"]
    assert result["baseline_revision"] == git("rev-parse", "HEAD")
    assert Path(result["compatibility_path"]).is_file()

    def forbidden(*args, **kwargs):
        raise AssertionError("Reusing compatible indexes must not rebuild")

    monkeypatch.setattr(a2h_batch, "build_index", forbidden)
    assert a2h_batch.build_shared(config, rebuild=False) == {
        "mode": "existing_indexes",
        "snapshot": manifest["snapshot"],
    }
    builder.assert_fresh(config, manifest)
    with Repository(config) as repo:
        assert repo.search("pinMessage")["hits"]
    assert file_hash(root / "manifest.json") == original_hash
    assert len(list(config.index_root.glob("snapshots/*"))) == 1

    # Later binding-only changes do not require regenerating the attestation.
    (source / "cli.py").write_text((source / "cli.py").read_text() + "\n# Another query change.\n")
    builder.assert_fresh(config, manifest)


@pytest.mark.parametrize(
    "change", ("revision", "parser", "builder", "config_ast", "packages", "settings", "source")
)
def test_attestation_rejects_unproven_or_incompatible_reuse(reuse_index, monkeypatch, change):
    config, source, git = reuse_index
    root = builder.current_snapshot(config)
    manifest = read_json(root / "manifest.json")
    if change == "revision":
        git("add", "src")
        git(
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "commit",
            "-qm",
            "different implementation",
        )
    elif change == "parser":
        target = source / "indexing/parsers.py"
        target.write_text(target.read_text() + "\n# Changed parser.\n")
    elif change == "builder":
        target = source / "indexing/builder.py"
        target.write_text(target.read_text().replace("INDEX_FORMAT = 2", "INDEX_FORMAT = 3"))
    elif change == "config_ast":
        target = source / "config.py"
        target.write_text(target.read_text().replace('".java": "java"', '".java": "text"'))
    elif change == "packages":
        changed = {**builder.toolchain(), "tree-sitter-java": "changed"}
        monkeypatch.setattr(builder, "toolchain", lambda: changed)
    elif change == "settings":
        config.shard_count += 1
    else:
        (config.repo_path / "app/ChatActivity.java").write_text("changed source")
    with pytest.raises(AgentError) as exc:
        compatibility.attest_reuse(config)
    expected = "index_reuse_revision" if change == "revision" else "index_reuse_mismatch"
    assert exc.value.code == ("stale_index" if change == "source" else expected)
    assert not compatibility.reuse_path(config, manifest).exists()


@pytest.mark.parametrize("change", ("parser", "settings", "packages", "source", "manifest"))
def test_attestation_does_not_disable_subsequent_freshness_checks(reuse_index, monkeypatch, change):
    config, source, _ = reuse_index
    compatibility.attest_reuse(config)
    root = builder.current_snapshot(config)
    manifest = read_json(root / "manifest.json")
    if change == "parser":
        target = source / "indexing/parsers.py"
        target.write_text(target.read_text() + "\n# Changed parser.\n")
    elif change == "settings":
        config.shard_count += 1
    elif change == "packages":
        changed = {**builder.toolchain(), "tree-sitter-java": "changed"}
        monkeypatch.setattr(builder, "toolchain", lambda: changed)
    elif change == "source":
        (config.repo_path / "app/ChatActivity.java").write_text("changed source")
    else:
        atomic_json(root / "manifest.json", {**manifest, "name": "tampered"})
    with pytest.raises(AgentError) as exc:
        builder.assert_fresh(config, manifest)
    expected = "stale_index" if change in ("settings", "source") else "index_reuse_mismatch"
    assert exc.value.code == expected


def test_attestation_allows_only_freshness_function_changes(reuse_index):
    config, source, _ = reuse_index
    target = source / "indexing/builder.py"
    target.write_text(
        target.read_text().replace(
            "def assert_fresh(config: Config, manifest: dict) -> None:\n",
            "def assert_fresh(config: Config, manifest: dict) -> None:\n    probe = True\n",
        )
    )
    assert compatibility.attest_reuse(config)["ok"]
