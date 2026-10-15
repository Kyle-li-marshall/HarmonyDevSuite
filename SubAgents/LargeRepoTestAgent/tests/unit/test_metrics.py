import json
import os
import subprocess
import sys

import pytest

from large_repo_test_agent.backends.progress import run_observed
from large_repo_test_agent.stage_runner import run_stage
from large_repo_test_agent.telemetry import Accumulated, labels, report, span
from large_repo_test_agent.usage import import_usage, usage_summary
from large_repo_test_agent.util import AgentError


@pytest.fixture
def measured(config):
    config.metrics_enabled = True
    config.experiment_id = "fixture"
    return config


def records(config):
    return [
        json.loads(line)
        for line in (config.runtime_dir / "metrics/steps.jsonl").read_text().splitlines()
    ]


def assistant(message="msg-1", **usage):
    return {
        "type": "assistant",
        "session_id": "session-1",
        "timestamp": "2026-10-08T01:00:00Z",
        "message": {
            "id": message,
            "model": "fixture-model",
            "content": "DO_NOT_COPY_TO_METRICS",
            "usage": {
                "input_tokens": 5,
                "output_tokens": 2,
                "cache_read_input_tokens": 100,
                "cache_creation_input_tokens": 0,
                **usage,
            },
        },
    }


def events(path, *rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return path


def test_spans_are_opt_in(config):
    with span(config, "ignored"):
        pass
    assert not config.runtime_dir.exists()


def test_nested_failure_and_accumulated(measured):
    with labels(case_id="case", stage="source_review"), span(measured, "parent"):
        with pytest.raises(AgentError), span(measured, "child"):
            raise AgentError("fixture_failure", "SECRET_ERROR_CONTENT")
        counter = Accumulated(measured)
        for _ in range(3):
            with counter.measure("files"):
                pass
        counter.flush()
    data = records(measured)
    child, files, parent = data
    assert child["parent_span_id"] == parent["span_id"]
    assert child["trace_id"] == parent["trace_id"]
    assert child["status"] == "error"
    assert child["case_id"] == "case"
    assert child["model_usage"]["input_tokens"] == 0
    assert parent["duration_ms"] >= child["duration_ms"] >= 0
    assert "SECRET_ERROR_CONTENT" not in json.dumps(data)
    assert files["attributes"]["calls"] == 3
    result = report(measured)
    assert next(row for row in result["steps"] if row["step"] == "files")["work_items"] == 3
    assert result["model_usage"]["status"] == "unavailable"


def test_usage_deduplicated_and_idempotent(measured, tmp_path):
    path = events(
        tmp_path / "stream.jsonl",
        assistant(),
        assistant(output_tokens=7),
        {"type": "result", "usage": {"input_tokens": 999}},
    )
    first = import_usage(measured, path, "binding", "case")
    assert first["inserted"] == 1
    assert import_usage(measured, path, "binding", "case")["updated"] == 0
    summary = usage_summary(measured)
    assert summary["requests"] == 1
    assert summary["steps"][0]["reported_totals"] == {
        "input_tokens": 5,
        "output_tokens": 7,
        "cache_read_input_tokens": 100,
        "cache_creation_input_tokens": 0,
    }
    assert "DO_NOT_COPY_TO_METRICS" not in json.dumps(summary)
    with pytest.raises(AgentError, match="already belongs"):
        import_usage(measured, path, "repair", "case")
    assert usage_summary(measured) == summary


def test_usage_missing_not_zero_and_time_filter(measured, tmp_path):
    row = assistant(input_tokens=None)
    del row["message"]["usage"]["cache_read_input_tokens"]
    path = events(tmp_path / "stream.jsonl", row)
    assert (
        import_usage(measured, path, "review", "case", start="2026-10-09T00:00:00+00:00")["status"]
        == "unavailable"
    )
    import_usage(measured, path, "review", "case", end="2026-10-09T00:00:00+00:00")
    group = usage_summary(measured)["steps"][0]
    assert group["status"] == "partial"
    assert group["missing_field_requests"]["input_tokens"] == 1
    assert group["missing_field_requests"]["cache_read_input_tokens"] == 1


def test_session_totals_fill_zero_stream_without_double_counting_transcript(measured, tmp_path):
    zero = assistant(input_tokens=0, output_tokens=0, cache_read_input_tokens=0)
    final = {
        "type": "result",
        "session_id": "session-1",
        "usage": {
            "input_tokens": 5,
            "output_tokens": 7,
            "cache_read_input_tokens": 100,
            "cache_creation_input_tokens": 0,
        },
    }
    path = events(tmp_path / "stream.jsonl", zero, final)
    result = import_usage(measured, path, "binding", "case")
    assert result["session_totals_seen"] == 1
    group = usage_summary(measured)["steps"][0]
    assert group["reported_totals"] == final["usage"] and group["requests"] == 1
    assert group["session_total_sources"][0]["source"] == "result.usage"
    transcript = events(tmp_path / "transcript.jsonl", assistant(output_tokens=7))
    import_usage(measured, transcript, "binding", "case")
    import_usage(measured, path, "binding", "case")
    group = usage_summary(measured)["steps"][0]
    assert group["reported_totals"] == final["usage"] and group["requests"] == 1
    with pytest.raises(AgentError, match="already belongs"):
        import_usage(measured, path, "repair", "other-case")


def test_session_totals_are_not_used_for_filtered_import_and_missing_is_unknown(measured, tmp_path):
    path = events(
        tmp_path / "result.jsonl",
        {
            "type": "result",
            "session_id": "session-1",
            "usage": {"input_tokens": 12, "output_tokens": 9},
        },
    )
    assert (
        import_usage(measured, path, "binding", "case", end="2026-10-09T00:00:00Z")["status"]
        == "unavailable"
    )
    import_usage(measured, path, "binding", "case")
    group = usage_summary(measured)["steps"][0]
    assert group["requests"] == 0 and group["status"] == "partial"
    assert not group["session_total_sources"][0]["message_count_known"]
    assert "cache_read_input_tokens" in group["session_total_sources"][0]["missing_fields"]


def test_message_only_imports_can_split_one_session_across_stages(measured, tmp_path):
    first = events(tmp_path / "first.jsonl", assistant(message="one"))
    second = events(tmp_path / "second.jsonl", assistant(message="two"))
    import_usage(measured, first, "source_review", "case")
    import_usage(measured, second, "binding", "case")
    assert usage_summary(measured)["requests"] == 2
    total = events(
        tmp_path / "total.jsonl",
        {
            "type": "result",
            "session_id": "session-1",
            "usage": {"input_tokens": 10, "output_tokens": 4},
        },
    )
    with pytest.raises(AgentError, match="already belongs"):
        import_usage(measured, total, "binding", "case")


def test_usage_keeps_complete_messages_before_truncated_tail(measured, tmp_path):
    path = events(tmp_path / "stream.jsonl", assistant())
    path.write_text(path.read_text() + '{"type":"assistant",')
    imported = import_usage(measured, path, "repair", "case")
    assert imported["status"] == "partial"
    assert imported["incomplete_tail"] is True
    assert usage_summary(measured)["requests"] == 1
    assert usage_summary(measured)["imports"][0]["incomplete_tail"] is True


@pytest.mark.parametrize(
    "mutate",
    [
        lambda row: row.update(session_id="other"),
        lambda row: row["message"]["usage"].update(output_tokens=-1),
        lambda row: row["message"]["usage"].update(output_tokens=True),
        lambda row: row["message"].update(id=None),
    ],
)
def test_usage_rejects_bad_records(measured, tmp_path, mutate):
    row = assistant()
    mutate(row)
    path = events(tmp_path / "stream.jsonl", row)
    with pytest.raises(AgentError):
        import_usage(measured, path, "binding", "case", session_id="session-1")
    assert usage_summary(measured)["requests"] == 0


def test_observed_progress_uses_log_boundaries(measured, tmp_path):
    text = "[0%] Scanning files\n[16%] Parsing code\n[80%] Loading into KuzuDB...\n[95%] Creating search indexes...\n"
    command = [sys.executable, "-c", f"print({text!r})"]
    with (tmp_path / "build.log").open("w") as log:
        assert run_observed(measured, command, os.environ.copy(), log).returncode == 0
    assert (tmp_path / "build.log").read_text().strip() == text.strip()
    steps = records(measured)
    assert [row["step"] for row in steps] == [
        "codesearch.startup",
        "codesearch.scan",
        "codesearch.parse_and_relations",
        "codesearch.graph_import",
        "codesearch.fulltext_index",
    ]
    assert all(row["measurement"] == "codesearch_progress_boundary" for row in steps)


def test_observed_progress_timeout_reaps_process(measured, tmp_path):
    measured.backend_timeout_seconds = 1
    with (tmp_path / "build.log").open("w") as log, pytest.raises(subprocess.TimeoutExpired):
        run_observed(
            measured, [sys.executable, "-c", "import time; time.sleep(30)"], os.environ.copy(), log
        )
    assert records(measured)[-1]["status"] == "error"


@pytest.mark.parametrize("exitcode", [0, 3])
def test_explicit_stage_retains_usage_on_failure(measured, tmp_path, exitcode):
    path = tmp_path / "input.json"
    path.write_text("{}")
    command = [
        sys.executable,
        "-c",
        f"import sys; print({json.dumps(assistant())!r}); sys.exit({exitcode})",
    ]
    if exitcode:
        with pytest.raises(AgentError, match="Stage failed"):
            run_stage(measured, "repair", "case", command, inputs=[path])
    else:
        result = run_stage(measured, "repair", "case", command, inputs=[path])
        assert result["status"] == "completed"
    assert usage_summary(measured)["requests"] == 1
    step = records(measured)[0]
    assert step["step"] == "model.repair"
    assert step["model_usage"]["input_tokens"] is None
    assert step["status"] == ("error" if exitcode else "ok")


def test_stage_detects_modified_input(measured, tmp_path):
    path = tmp_path / "input.json"
    path.write_text("{}")
    command = [
        sys.executable,
        "-c",
        f"from pathlib import Path; Path({str(path)!r}).write_text('changed')",
    ]
    with pytest.raises(AgentError, match="inputs or conditions changed"):
        run_stage(measured, "repair", "case", command, inputs=[path])
