import json

from large_repo_test_agent.session_timing import summarize


def test_timing_deduplicates_calls_and_unions_overlapping_intervals(tmp_path):
    rows = [
        {
            "type": "assistant",
            "timestamp": "2026-10-14T01:00:00Z",
            "message": {
                "content": [
                    {"type": "tool_use", "id": "r", "name": "Read"},
                    {"type": "tool_use", "id": "b", "name": "Bash"},
                ]
            },
        },
        {"type": "tool_progress", "tool_use_id": "r", "elapsed_time_seconds": 10},
        {"type": "tool_progress", "tool_use_id": "r", "elapsed_time_seconds": 20},
        {
            "type": "user",
            "timestamp": "2026-10-14T01:00:25Z",
            "message": {
                "content": [
                    {"type": "tool_result", "tool_use_id": "r", "is_error": True},
                ]
            },
        },
        {
            "type": "user",
            "timestamp": "2026-10-14T01:00:30Z",
            "message": {
                "content": [
                    {"type": "tool_result", "tool_use_id": "b"},
                ]
            },
        },
        {"type": "result", "duration_api_ms": 40000, "duration_ms": 65000},
    ]
    rows.insert(1, rows[0])
    path = tmp_path / "stream.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    result = summarize(path, 66)
    assert result["tool_calls_by_name"] == {"Read": 1, "Bash": 1}
    assert result["tool_interval_union_seconds"] == 30
    assert result["tool_wait_lower_bound_seconds_by_name"] == {"Read": 25, "Bash": 30}
    assert result["api_seconds"] == 40 and result["host_seconds"] == 66
    assert result["tool_errors_by_name"] == {"Read": 1}
    assert result["tool_intervals_complete"]


def test_no_timestamps_and_truncated_tail_remain_unknown(tmp_path):
    path = tmp_path / "stream.jsonl"
    rows = [
        {
            "type": "assistant",
            "message": {"content": [{"type": "tool_use", "id": "r", "name": "Read"}]},
        },
        {"type": "tool_progress", "tool_use_id": "r", "elapsed_time_seconds": 660},
    ]
    path.write_text("".join(json.dumps(row) + "\n" for row in rows) + '{"type":')
    result = summarize(path, 690)
    assert result["api_seconds"] is None and result["tool_interval_union_seconds"] is None
    assert result["tool_wait_lower_bound_seconds_by_name"] == {"Read": 660}
    assert result["unresolved_tool_calls"] == 1 and result["incomplete_log"]
    assert not result["tool_intervals_complete"]
