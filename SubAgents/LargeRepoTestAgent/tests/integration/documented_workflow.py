"""Run the documented Bash blocks through the CLI with a synthetic model host."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

from large_repo_test_agent.config import load_config
from large_repo_test_agent.util import file_hash, read_json


def documented_blocks(checkout):
    blocks = {}
    for name in ("quickstart.md", "operations.md"):
        text = (checkout / "docs" / name).read_text()
        for key, language, body in re.findall(
            r"<!-- lrta:([\w-]+) -->\s*```(bash|yaml)\n(.*?)\n```", text, re.S
        ):
            assert key not in blocks, f"Duplicate documentation block: {key}"
            blocks[key] = (language, body)
    return blocks


def run_documented_workflow(checkout, root, codesearch=None):
    blocks = documented_blocks(checkout)
    commands = {key: body for key, (language, body) in blocks.items() if language == "bash"}
    binaries = Path(sys.executable).parent
    assert (binaries / "lrta").is_file(), "Install LRTA before testing its documented CLI"
    root.mkdir(parents=True, exist_ok=True)
    fixture_bin = root / "fixture bin"
    fixture_bin.mkdir()
    launcher = fixture_bin / "claude"
    launcher.write_text(
        "#!/bin/sh\nexec "
        + shlex.join([sys.executable, str(checkout / "tests/integration/a2h_helpers.py")])
        + ' "$@"\n'
    )
    launcher.chmod(0o755)
    env = {
        **os.environ,
        "PATH": os.pathsep.join([str(fixture_bin), str(binaries), os.environ["PATH"]]),
    }
    env.pop("LRTA_FIXTURE_FAIL_CASE", None)
    executed = []

    def invoke(workspace, key, *, expected=0, fail_case=None):
        process = subprocess.run(
            ["bash", "-e", "-o", "pipefail", "-c", commands[key]],
            cwd=workspace,
            env={**env, **({"LRTA_FIXTURE_FAIL_CASE": fail_case} if fail_case else {})},
            capture_output=True,
            text=True,
            timeout=180,
        )
        assert process.returncode == expected, (key, process.stdout, process.stderr)
        executed.append({"block": key, "exit_code": process.returncode})
        return process

    def prepare(name):
        workspace = root / name
        workspace.mkdir()
        shutil.copyfile(checkout / "lrta.example.yaml", workspace / "lrta.example.yaml")
        shutil.copytree(checkout / "examples/task-board", workspace / "examples/task-board")
        invoke(workspace, "inputs")
        settings_path = workspace / "lrta.yaml"
        settings = yaml.safe_load(settings_path.read_text())
        settings.update(yaml.safe_load(blocks["host-settings"][1]))
        if codesearch:
            prefix = Path(codesearch).resolve().parents[4]
            assert (prefix / "node_modules/codesearch/dist/cli/index.js").is_file()
            (workspace / ".tools").mkdir()
            (workspace / ".tools/codesearch").symlink_to(prefix, target_is_directory=True)
        else:
            settings.update(retrieval_backend="native", codesearch_command=[])
        settings_path.write_text(yaml.safe_dump(settings))
        return workspace, load_config(settings_path)

    workspace, config = prepare("partner workspace")
    originals = {str(p): file_hash(p) for p in config.repo_path.rglob("*") if p.is_file()}
    local_files = {p: file_hash(workspace / p) for p in ("lrta.yaml", "cases.local.json")}
    doctor = json.loads(invoke(workspace, "doctor").stdout)
    assert doctor["ok"] and doctor["read_only"] and not config.runtime_dir.exists()
    cold = json.loads(invoke(workspace, "cold").stdout)
    assert cold["status"] == "completed" and cold["all_points_complete"]
    assert cold["case_count"] == 2 and cold["test_points"] == 4
    assert cold["point_counts"] == {"complete": 4, "partial": 0, "blocked": 0, "unbound": 0}
    assert cold["shared_build"]["mode"] == "cold_rebuild"
    summary = json.loads(invoke(workspace, "summary").stdout)
    assert summary["point_counts"] == cold["point_counts"]
    report_path = config.runtime_dir / "a2h-batches/run-001/report.json"
    report_hash = file_hash(report_path)
    index_hash = file_hash(config.index_root / "current.json")
    invoke(workspace, "inputs")
    assert local_files == {p: file_hash(workspace / p) for p in local_files}
    reuse = json.loads(invoke(workspace, "reuse").stdout)
    assert reuse["status"] == "completed" and reuse["all_points_complete"]
    assert reuse["shared_build"]["mode"] == "existing_indexes"
    assert reuse["shared_build"]["snapshot"] == cold["shared_build"]["snapshot"]
    assert len(list(config.index_root.glob("snapshots/*/manifest.json"))) == 1
    assert file_hash(config.index_root / "current.json") == index_hash
    assert file_hash(report_path) == report_hash

    failed = json.loads(invoke(workspace, "retry-batch", expected=2, fail_case="TASK-002").stdout)
    assert failed["status"] == "partial" and not failed["all_points_complete"]
    assert failed["point_counts"]["complete"] == failed["point_counts"]["unbound"] == 2
    failed_report = config.runtime_dir / "a2h-batches/run-003/report.json"
    failed_hash = file_hash(failed_report)
    invoke(workspace, "failed-status")
    resumed = json.loads(invoke(workspace, "resume").stdout)
    assert resumed["complete"] == 2 and resumed["resumed"]
    assert len(list((config.runtime_dir / "a2h/run-003-c0002/attempts").glob("*.json"))) == 2
    assert file_hash(failed_report) == failed_hash
    processes = config.runtime_dir / "fixture-processes.json"
    starts = len(read_json(processes)["started"])
    invoke(workspace, "retrieve-only")
    assert len(read_json(processes)["started"]) == starts
    assert not (config.runtime_dir / "a2h/inspect-001/report.json").exists()
    for case in cold["cases"]:
        calls = read_json(
            config.runtime_dir / "a2h" / case["task_id"] / "source_locator/native_calls.json"
        )
        assert calls and all(call["returncode"] == 0 for call in calls)
    assert originals == {str(p): file_hash(p) for p in config.repo_path.rglob("*") if p.is_file()}
    assert local_files == {p: file_hash(workspace / p) for p in local_files}

    if codesearch:
        manual, manual_config = prepare("staged workspace")
        invoke(manual, "manual-build")
        invoke(manual, "retrieve-only")
        assert not (manual_config.runtime_dir / "fixture-processes.json").exists()
        assert (manual_config.runtime_dir / "a2h/inspect-001/retrieval.json").is_file()
    return {
        "status": "passed",
        "backend": config.retrieval_backend,
        "cases": cold["case_count"],
        "test_points": cold["test_points"],
        "doctor_read_only": True,
        "index_reused": True,
        "failed_case_resumed": True,
        "old_reports_preserved": True,
        "source_and_inputs_unchanged": True,
        "retrieve_only_no_model": True,
        "manual_codesearch_build_verified": bool(codesearch),
        "synthetic_host_only": True,
        "model_api_called": False,
        "documented_commands": executed,
        "config_path": str(workspace / "lrta.yaml"),
        "task_id": cold["cases"][0]["task_id"],
    }
