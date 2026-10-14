import json
import subprocess
import sys
from pathlib import Path

import yaml


def test_skill_launcher_finds_workspace_environment_from_outside_checkout(config, tmp_path):
    root = Path(__file__).resolve().parents[2]
    settings = tmp_path / "lrta.yaml"
    settings.write_text(
        yaml.safe_dump({"repo_path": str(config.repo_path), "runtime_dir": str(config.runtime_dir)})
    )
    result = subprocess.run(
        [
            sys._base_executable,
            "-I",
            str(root / ".claude/skills/large-repo-test/scripts/main.py"),
            "--config",
            str(settings),
            "doctor",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["repo_path"] == str(config.repo_path)
    assert not config.runtime_dir.exists()


def test_doctor_with_metrics_does_not_create_runtime(config, tmp_path):
    settings = tmp_path / "lrta.yaml"
    settings.write_text(
        yaml.safe_dump(
            {
                "repo_path": str(config.repo_path),
                "runtime_dir": str(config.runtime_dir),
                "metrics_enabled": True,
                "experiment_id": "doctor-check",
            }
        )
    )
    result = subprocess.run(
        [sys.executable, "-m", "large_repo_test_agent", "doctor"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["ok"] and report["read_only"]
    assert "model_authentication" in report["checks_not_run"]
    assert not config.runtime_dir.exists()


def test_cli_evidence_file_protocol(config, cases_path, tmp_path):
    settings = tmp_path / "config.yaml"
    settings.write_text(
        yaml.safe_dump({"repo_path": str(config.repo_path), "runtime_dir": str(config.runtime_dir)})
    )

    def invoke(*args):
        return subprocess.run(
            [sys.executable, "-m", "large_repo_test_agent", "--config", str(settings), *args],
            capture_output=True,
            text=True,
            timeout=30,
        )

    def command(*args):
        result = invoke(*args)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    assert command("doctor")["ok"]
    assert command("index", "build")["graph_mode"] == "on_demand"
    assert command("index", "verify")["verification"] == "full_inventory"
    assert command("backend", "status")["backend"] == "native"
    assert command("route", "pinMessage")["modules"]
    uid = command("search", "pinMessage")["hits"][0]["entity"]["uid"]
    assert command("graph", uid)["edges"]
    assert command("read", uid)["evidence_id"]
    failure = invoke("read", "symbol:not-in-snapshot")
    assert failure.returncode == 2
    assert json.loads(failure.stderr)["error"]["code"] == "entity_missing"

    command("evidence", "create", "--cases", str(cases_path), "--case", "PIN-001", "--id", "access")
    first = command("evidence", "next", "access")
    assert command("evidence", "read", "access")["evidence"]
    command("evidence", "checkpoint", "access")
    command("evidence", "pause", "access")
    command("evidence", "resume", "access")
    restored = command("evidence", "restore", "access")
    assert restored["delivery_id"] != first["delivery_id"]
    Path(restored["response_path"]).write_text(
        json.dumps(
            {
                "schema": "lrta.evidence-feedback/v1",
                "task_id": "access",
                "delivery_id": restored["delivery_id"],
                "outcome": "partial",
                "updates": [],
                "exploration": {},
            }
        )
    )
    command("evidence", "submit", "access", "--file", restored["response_path"])
    assert command("evidence", "status", "access")["coverage_status"] == "partial"
    exported = Path(command("evidence", "export", "access")["export_path"])
    assert (exported / "source_evidence.json").is_file()
    assert (exported / "local_graph.json").is_file()
    assert not (exported / "binding").exists()
    assert not (exported / "repair").exists()
