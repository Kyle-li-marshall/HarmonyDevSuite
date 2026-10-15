import json
import subprocess

import pytest

from large_repo_test_agent.benchmark import freeze, validate_model_scope, verify
from large_repo_test_agent.util import AgentError


@pytest.fixture
def experiment(config, cases_path, tmp_path, monkeypatch):
    def git(*args):
        subprocess.run(["git", "-C", str(config.repo_path), *args], check=True, capture_output=True)

    git("init", "-q")
    git("add", ".")
    git(
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "-qm",
        "fixture",
    )
    config.metrics_enabled = True
    config.experiment_id = "fixture"
    config.experiment_lock = tmp_path / "baseline.json"
    monkeypatch.setattr(
        "large_repo_test_agent.benchmark.runtime_versions", lambda: {"python": "fixture"}
    )
    spec = tmp_path / "spec.json"
    spec.write_text(
        json.dumps(
            {
                "experiment_id": "fixture",
                "model": "fixture-model",
                "provider": "fixture",
                "cases_file": str(cases_path),
            }
        )
    )
    return config, spec


def test_freeze_is_read_only_for_source_and_does_not_build(experiment):
    config, spec = experiment
    result = freeze(config, spec)
    assert result["experiment_started"] is False
    assert not config.runtime_dir.exists()
    assert verify(config)["ok"]
    with pytest.raises(AgentError, match="overwrite"):
        freeze(config, spec)
    validate_model_scope(config, "PIN-001", "fixture-model")
    with pytest.raises(AgentError, match="model differs"):
        validate_model_scope(config, "PIN-001", "other")
    with pytest.raises(AgentError, match="outside"):
        validate_model_scope(config, "unregistered")


def test_frozen_config_and_inputs_detect_drift(experiment):
    config, spec = experiment
    freeze(config, spec)
    config.context_tokens += 1
    with pytest.raises(AgentError) as exc:
        verify(config, source=False)
    assert exc.value.code == "experiment_drift"
    config.context_tokens -= 1
    spec.write_text(spec.read_text() + "\n")
    with pytest.raises(AgentError) as exc:
        verify(config)
    assert str(spec) in exc.value.details["changed"]


def test_source_changes_cannot_silently_enter_experiment(experiment):
    config, spec = experiment
    freeze(config, spec)
    (config.repo_path / "unexpected.java").write_text("class Unexpected {}")
    with pytest.raises(AgentError) as exc:
        verify(config)
    assert exc.value.code == "experiment_source_dirty"


def test_old_runtime_is_never_adopted(experiment):
    config, spec = experiment
    config.runtime_dir.mkdir()
    (config.runtime_dir / "old.json").write_text("{}")
    with pytest.raises(AgentError) as exc:
        freeze(config, spec)
    assert exc.value.code == "experiment_runtime_not_empty"


@pytest.mark.parametrize("changed_file", ["uv.lock", "pyproject.toml"])
def test_freeze_tracks_workspace_dependency_drift(experiment, tmp_path, monkeypatch, changed_file):
    workspace = tmp_path / "workspace"
    project = workspace / "SubAgents/tool"
    project.mkdir(parents=True)
    (workspace / "uv.lock").write_text("version = 1\n")
    (workspace / "pyproject.toml").write_text('[tool.uv.workspace]\nmembers = ["SubAgents/tool"]\n')
    (project / "pyproject.toml").write_text('[project]\nname = "tool"\nversion = "0.1.0"\n')
    monkeypatch.setattr("large_repo_test_agent.benchmark.PROJECT_ROOT", project)
    config, spec = experiment
    freeze(config, spec)
    files = json.loads(config.experiment_lock.read_text())["files"]
    assert str(workspace / "uv.lock") in files
    assert str(workspace / "pyproject.toml") in files
    assert str(project / "pyproject.toml") in files
    assert verify(config)["ok"]
    changed = workspace / changed_file
    changed.write_text(changed.read_text() + "\n")
    with pytest.raises(AgentError) as error:
        verify(config, source=False)
    assert error.value.code == "experiment_drift"
    assert str(changed) in error.value.details["changed"]
