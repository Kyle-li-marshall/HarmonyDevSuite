from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from large_repo_test_agent.cli import execute, parser
from large_repo_test_agent.config import host_options, load_config
from large_repo_test_agent.integrations import a2h
from large_repo_test_agent.util import AgentError


def test_relative_config_paths_do_not_depend_on_invocation_directory(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    config_dir = tmp_path / "settings"
    config_dir.mkdir()
    (config_dir / "host.local.json").write_text("{}")
    path = config_dir / "repo.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "repo_path": "../source",
                "runtime_dir": "../runs",
                "retrieval_backend": "codesearch",
                "codesearch_command": ["node", "../tools/codesearch/index.js"],
                "claude_command": "./launcher",
                "claude_settings": "host.local.json",
                "model": "configured-model",
                "permission_mode": "dontAsk",
            }
        )
    )
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    config = load_config(path)
    assert config.repo_path == source
    assert config.runtime_dir == tmp_path / "runs"
    assert config.codesearch_command == ["node", str(tmp_path / "tools/codesearch/index.js")]
    assert config.claude_command == str(config_dir / "launcher")
    assert config.claude_settings == config_dir / "host.local.json"
    assert host_options(config) == {
        "claude": str(config_dir / "launcher"),
        "model": "configured-model",
        "permission_mode": "dontAsk",
    }
    assert host_options(
        config, claude="another-launcher", model="cli-model", permission_mode="default"
    ) == {"claude": "another-launcher", "model": "cli-model", "permission_mode": "default"}


def test_host_options_do_not_change_source_index_fingerprint(config):
    adjusted = replace(
        config,
        claude_command="custom-host",
        model="other-model",
        permission_mode="bypassPermissions",
    )
    assert adjusted.fingerprint == config.fingerprint
    assert host_options(config) == {"claude": "claude", "model": None, "permission_mode": "default"}


@pytest.mark.parametrize(
    "options",
    [
        {"claude": ""},
        {"model": ""},
        {"model": 1},
        {"permission_mode": "plan"},
        {"claude": "host\0invalid"},
        {"permission_mode": True},
    ],
)
def test_invalid_host_override_is_rejected_before_execution(config, options):
    with pytest.raises(AgentError):
        host_options(config, **options)


def test_default_runtime_is_next_to_config(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    path = tmp_path / "lrta.yaml"
    path.write_text("repo_path: ./source\n")
    assert load_config(path).runtime_dir == tmp_path / "runtime"


def test_relative_cli_launcher_is_resolved_before_task_directory_switch(
    config, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    assert host_options(config, claude="./model-launcher")["claude"] == str(
        tmp_path / "model-launcher"
    )


def test_run_cli_forwards_user_host_overrides(config, tmp_path, monkeypatch):
    path = tmp_path / "lrta.yaml"
    path.write_text(yaml.safe_dump({"repo_path": str(config.repo_path)}))
    captured = {}

    def run(config, task_id, claude, model, settings, timeout, **options):
        captured.update(task_id=task_id, claude=claude, model=model, settings=settings, **options)
        return {"ok": True}

    monkeypatch.setattr(a2h, "run", run)
    args = parser().parse_args(
        [
            "--config",
            str(path),
            "a2h",
            "run",
            "case-1",
            "--claude",
            "custom-host",
            "--model",
            "custom-model",
            "--permission-mode",
            "acceptEdits",
            "--settings",
            "host.json",
        ]
    )
    assert execute(args)["ok"] is True
    assert captured == {
        "task_id": "case-1",
        "claude": "custom-host",
        "model": "custom-model",
        "settings": Path("host.json"),
        "permission_mode": "acceptEdits",
        "resume": False,
    }
