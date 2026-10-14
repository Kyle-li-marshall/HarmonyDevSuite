import json
import subprocess
import sys

import yaml

from large_repo_test_agent.context.collector import collect
from large_repo_test_agent.contracts.cases import normalize_cases
from large_repo_test_agent.evidence.contracts import from_case
from large_repo_test_agent.evidence.service import create, next_packet
from large_repo_test_agent.indexing.builder import build_index
from large_repo_test_agent.retrieval.engine import Repository
from large_repo_test_agent.telemetry import report


def test_small_fixture_records_real_pipeline_steps(config, cases_doc):
    config.metrics_enabled = True
    config.experiment_id = "fixture"
    config.graph_mode = "on_demand"
    manifest = build_index(config=config)
    with Repository(config) as repo:
        packet = collect(repo, normalize_cases(cases_doc)[0], config.context_tokens)
        assert packet["reads"]
    create(config, from_case(normalize_cases(cases_doc)[0]), "fixture-task")
    next_packet(config, "fixture-task")
    steps = report(config)["steps"]
    names = {row["step"] for row in steps}
    assert {
        "index.build",
        "index.source_read_hash",
        "index.syntax_extract",
        "index.chunks_and_fts",
        "index.references",
        "retrieval.route",
        "retrieval.search",
        "graph.traverse",
        "graph.local_reference_resolution",
        "source.read",
        "context.collect",
        "context.graph_pack",
    } <= names
    assert any(row["case_id"] == "PIN-001" for row in steps if row["step"] == "context.collect")
    assert manifest["graph_mode"] == "on_demand"
    raw = [
        json.loads(line)
        for line in (config.runtime_dir / "metrics/steps.jsonl").read_text().splitlines()
    ]
    collected = [row for row in raw if row["step"] == "context.collect"]
    assert all(row["attributes"]["packet_estimated_tokens"] > 0 for row in collected)
    assert all(row["model_usage"]["input_tokens"] == 0 for row in raw)


def test_cli_records_failure_and_reports_without_starting_model(config, tmp_path):
    settings = tmp_path / "config.yaml"
    settings.write_text(
        yaml.safe_dump(
            {
                "repo_path": str(config.repo_path),
                "runtime_dir": str(config.runtime_dir),
                "metrics_enabled": True,
                "experiment_id": "fixture",
            }
        )
    )

    def invoke(*args):
        return subprocess.run(
            [sys.executable, "-m", "large_repo_test_agent", "--config", str(settings), *args],
            capture_output=True,
            text=True,
            timeout=30,
        )

    assert invoke("index", "build").returncode == 0
    assert invoke("read", "missing").returncode == 2
    output = tmp_path / "report.json"
    result = invoke("metrics", "report", "--output", str(output))
    assert result.returncode == 0, result.stderr
    summary = json.loads(result.stdout)
    assert json.loads(output.read_text()) == summary
    assert summary["model_runs"] == []
    assert summary["model_usage"]["status"] == "unavailable"
    assert next(row for row in summary["steps"] if row["step"] == "cli.read.call")["errors"] == 1
