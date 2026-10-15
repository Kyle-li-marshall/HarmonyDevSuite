import copy
import json
import sys
from dataclasses import asdict
from pathlib import Path

import pytest
import yaml

from large_repo_test_agent.cli import execute, main, parser
from large_repo_test_agent.integrations import a2h, a2h_batch
from large_repo_test_agent.usage import import_usage, usage_summary
from large_repo_test_agent.util import AgentError, atomic_json, atomic_text, file_hash, read_json


@pytest.fixture
def batch_inputs(config, cases_doc, tmp_path):
    config.metrics_enabled = True
    config.experiment_id = "batch-fixture"
    config.require_source_checks = True
    config.max_context_rounds = 0
    config.max_total_context_tokens = 0
    config_path = tmp_path / "config.yaml"
    atomic_text(config_path, yaml.safe_dump(json.loads(json.dumps(asdict(config), default=str))))
    original = cases_doc["cases"][0]
    cases = []
    for i in range(10):
        case = copy.deepcopy(original)
        case["id"] = f"CASE-{i + 1:03d}"
        case["test_points"].append(copy.deepcopy(case["test_points"][0]))
        for j, point in enumerate(case["test_points"]):
            point["id"] = case["id"] + f"/TP-{j + 1}"
        cases.append(case)
    cases_path = tmp_path / "batch-cases.json"
    atomic_json(cases_path, {"schema": "lrta.cases/v1", "cases": cases})
    return config, config_path, cases_path


@pytest.mark.parametrize("permission_mode", ["default", "bypassPermissions"])
def test_cold_batch_runs_four_independent_processes_rolls_and_isolates_failure(
    batch_inputs, monkeypatch, permission_mode
):
    config, config_path, cases_path = batch_inputs
    monkeypatch.setenv("LRTA_FIXTURE_FAIL_CASE", "CASE-006")

    def host(root, claude, model, settings=None, *, permission_mode="default"):
        assert claude == "claude" and model is None
        return [
            sys.executable,
            str(Path(__file__).with_name("a2h_helpers.py")),
            *(
                ["--dangerously-skip-permissions"]
                if permission_mode == "bypassPermissions"
                else ["--permission-mode", permission_mode]
            ),
            "--plugin-dir",
            str(root / "plugin"),
            "--fixture-barrier",
        ]

    monkeypatch.setattr(a2h, "host_command", host)
    result = a2h_batch.run(
        config, config_path, cases_path, "cold", rebuild=True, permission_mode=permission_mode
    )
    root = config.runtime_dir / "a2h-batches/cold"
    saved = file_hash(root / "report.json")
    assert result["concurrency"] == result["peak_case_workers"] == 4
    assert result["case_count"] == 10 and result["test_points"] == 30
    assert result["point_counts"] == {"complete": 27, "partial": 0, "blocked": 0, "unbound": 3}
    assert result["status"] == "partial" and result["all_points_complete"] is False
    assert result["semantic_correctness_verified"] is False
    assert result["model_review"] == "not_run"
    assert result["build_seconds"] > 0 and result["e2e_seconds"] > result["build_seconds"]
    assert len(list(config.index_root.glob("snapshots/*/manifest.json"))) == 1
    processes = read_json(config.runtime_dir / "fixture-processes.json")
    assert processes["peak"] == 4 and processes["active"] == 0
    starts = {row["case_id"]: row for row in processes["events"] if row["kind"] == "start"}
    stops = {row["case_id"]: row for row in processes["events"] if row["kind"] == "stop"}
    assert len({row["pid"] for row in starts.values()}) == 10
    assert stops["CASE-001"]["at"] < starts["CASE-005"]["at"] < stops["CASE-002"]["at"]
    assert result["cases"][4]["queue_seconds"] > 0
    for entry in result["cases"]:
        assert set(entry["stages"]) == {"binding"}
        assert entry["retrieval_binding_seconds"] >= 0
        task_root = a2h.binding_path(config, entry["task_id"])
        if entry["case_id"] != "CASE-006":
            binding = read_json(task_root / "bindings.json")
            assert binding["case_id"] == entry["case_id"]
            assert len(binding["bindings"]) == 3
            assert (task_root / "source_locator/code_anchor_index.json").is_file()
            assert entry["stages"]["binding"]["result"]["permission_mode"] == permission_mode
            stage_path = Path(entry["stages"]["binding"]["result"]["model_stage_path"])
            assert read_json(stage_path / "stage.json")["cwd"] == str(task_root)
            assert (
                entry["retrieval_binding_seconds"]
                >= entry["stages"]["binding"]["result"]["retrieval_binding_seconds"]
            )
    summary = usage_summary(config)
    assert summary["requests"] == 10
    assert sum(group["reported_totals"]["input_tokens"] for group in summary["steps"]) == 110
    first_log = next((config.runtime_dir / "metrics/stages").glob("*/stdout.jsonl"))
    stage = read_json(first_log.parent / "stage.json")
    import_usage(config, first_log, "binding", stage["case_id"])
    assert usage_summary(config)["requests"] == 10
    monkeypatch.delenv("LRTA_FIXTURE_FAIL_CASE")
    failed = result["cases"][5]
    source_catalog = config.runtime_dir / "tasks" / failed["task_id"] / "evidence_catalog.json"
    source_hash = file_hash(source_catalog)
    resumed = a2h.run(config, failed["task_id"], resume=True, permission_mode=permission_mode)
    assert resumed["complete"] == 3 and resumed["resumed"] is True
    assert file_hash(source_catalog) == source_hash
    assert len(list(a2h.binding_path(config, failed["task_id"]).glob("attempts/*.json"))) == 2
    assert usage_summary(config)["requests"] == 11
    assert file_hash(root / "report.json") == saved


def test_cold_batch_refuses_old_runtime_without_deleting_it(batch_inputs):
    config, config_path, cases_path = batch_inputs
    previous = config.runtime_dir / "previous.json"
    atomic_json(previous, {"retain": True})
    with pytest.raises(AgentError) as exc:
        a2h_batch.run(config, config_path, cases_path, "cold", rebuild=True)
    assert exc.value.code == "experiment_runtime_not_empty"
    assert read_json(previous) == {"retain": True}
    assert not (config.runtime_dir / "a2h-batches/cold").exists()


def test_batch_cli_defaults_and_dispatch(batch_inputs, monkeypatch):
    config, config_path, cases_path = batch_inputs
    captured = {}

    def run(*args, **options):
        captured.update(options)
        return {"ok": True}

    monkeypatch.setattr(a2h_batch, "run", run)
    args = parser().parse_args(
        [
            "--config",
            str(config_path),
            "a2h",
            "batch",
            "--cases",
            str(cases_path),
            "--id",
            "example",
            "--rebuild",
        ]
    )
    assert execute(args)["ok"]
    assert captured["concurrency"] == 4 and captured["rebuild"] is True
    assert captured["claude"] is captured["model"] is captured["permission_mode"] is None
    assert captured["allow_partial"] is False


@pytest.mark.parametrize(
    "required,status,exit_code",
    [
        (True, "partial", 2),
        (True, "completed", None),
        (False, "partial", None),
    ],
)
def test_cli_retains_report_and_fails_unmet_strict_batch(
    monkeypatch, capsys, required, status, exit_code
):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "lrta",
            "a2h",
            "batch",
            "--cases",
            "unused.json",
            "--id",
            "strict",
        ],
    )
    monkeypatch.setattr(
        "large_repo_test_agent.cli.execute",
        lambda args: {
            "completion_required": required,
            "status": status,
        },
    )
    if exit_code:
        with pytest.raises(SystemExit) as exc:
            main()
        assert exc.value.code == exit_code
    else:
        main()
    assert json.loads(capsys.readouterr().out)["status"] == status


@pytest.mark.parametrize("concurrency", [0, 5, True])
def test_batch_rejects_invalid_concurrency(batch_inputs, concurrency):
    config, config_path, cases_path = batch_inputs
    with pytest.raises(AgentError) as exc:
        a2h_batch.run(config, config_path, cases_path, "invalid", concurrency=concurrency)
    assert exc.value.code == "invalid_argument"
    assert not config.runtime_dir.exists()
