import os
import shutil
import sys
from pathlib import Path

import pytest
import yaml

from large_repo_test_agent.config import load_config
from large_repo_test_agent.integrations import a2h, a2h_batch
from large_repo_test_agent.util import atomic_text, file_hash


@pytest.mark.parametrize("backend", ["native", "codesearch"])
def test_shipped_example_builds_and_binds_with_synthetic_host(tmp_path, monkeypatch, backend):
    if backend == "codesearch" and not os.environ.get("LRTA_CODESEARCH_BIN"):
        pytest.skip("Explicit installed CodeSearch integration test")
    root = Path(__file__).resolve().parents[2]
    sample = root / "examples/task-board"
    shutil.copytree(sample / "repository", tmp_path / "repository")
    config_path = tmp_path / "config.yaml"
    settings = yaml.safe_load((sample / "config.yaml").read_text())
    settings.update(repo_path="./repository", runtime_dir="./runtime", retrieval_backend=backend)
    settings["codesearch_command"] = (
        ["node", str(Path(os.environ["LRTA_CODESEARCH_BIN"]).resolve())]
        if backend == "codesearch"
        else []
    )
    atomic_text(config_path, yaml.safe_dump(settings))
    config = load_config(config_path)
    originals = {str(p): file_hash(p) for p in config.repo_path.rglob("*") if p.is_file()}

    def host(task, claude, model, settings=None, *, permission_mode="default"):
        return [
            sys.executable,
            str(Path(__file__).with_name("a2h_helpers.py")),
            "--plugin-dir",
            str(task / "plugin"),
            "--permission-mode",
            permission_mode,
        ]

    monkeypatch.setattr(a2h, "host_command", host)
    result = a2h_batch.run(
        config, config_path, sample / "manual_cases.json", "quickstart", rebuild=True, concurrency=2
    )
    assert result["status"] == "completed" and result["all_points_complete"]
    assert result["case_count"] == 2 and result["test_points"] == 4
    assert result["point_counts"] == {"complete": 4, "partial": 0, "blocked": 0, "unbound": 0}
    assert result["shared_build"]["mode"] == "cold_rebuild"
    assert originals == {str(p): file_hash(p) for p in config.repo_path.rglob("*") if p.is_file()}
