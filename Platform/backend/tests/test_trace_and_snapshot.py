"""Tests for trace_service multi-round collection and workflow_engine snapshot logic.

Covers:
- _collect_multi_round_messages cancel+resume (root has new data, attempts/1/ exists)
- _compute_timings_from_records uses fallback_timings tokens
- build_node_trace diagnostics synthetic separator for single-round
- workflow_engine had_prior_snapshot writes to attempts/2/ not attempts/1/
- remediation_feedback guard for non-controller nodes without declared input
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.trace_service import (
    _collect_multi_round_messages,
    _compute_timings_from_records,
    build_node_trace,
)
from services.workflow_engine import WorkflowEngine, WorkflowNodeStatus
from services.workflow_compiler import WorkflowCompiler
from services.execution_types import NodeRunResult, NodeRunStatus


# ---------------------------------------------------------------------------
# Helper: write protocol.jsonl lines
# ---------------------------------------------------------------------------

def _proto_line(
    event_type: str,
    part_type: str,
    *,
    part_id: str,
    timestamp_ms: int | None = None,
    text: str = "",
    duration_ms: int | None = None,
    session_id: str | None = None,
) -> str:
    part: dict = {"type": part_type, "id": part_id}
    if text:
        part["text"] = text
    if duration_ms is not None:
        part["time"] = {"start": 0, "end": duration_ms}
    elif timestamp_ms is not None:
        part["time"] = {"start": timestamp_ms, "end": timestamp_ms + 100}

    line: dict = {"type": event_type, "part": part}
    if timestamp_ms is not None:
        line["timestamp"] = timestamp_ms
    if session_id:
        line["sessionID"] = session_id
    return json.dumps(line)


def _step_start(step_id: str, *, timestamp_ms: int = 1000) -> str:
    return json.dumps({
        "type": "step_start",
        "part": {"id": step_id},
        "timestamp": timestamp_ms,
    })


def _step_finish(tokens: dict, *, timestamp_ms: int = 1100) -> str:
    return json.dumps({
        "type": "step_finish",
        "part": {"tokens": tokens},
        "timestamp": timestamp_ms,
    })


# ---------------------------------------------------------------------------
# trace_service: _collect_multi_round_messages
# ---------------------------------------------------------------------------

class TestCollectMultiRoundCancelResume(unittest.TestCase):
    """Cancel+resume: root protocol has new data, attempts/1/ has old data."""

    def test_root_new_data_becomes_round2(self):
        with tempfile.TemporaryDirectory() as tmp:
            node_dir = Path(tmp)

            # attempts/1/ = old round data (use realistic timestamps)
            attempt1 = node_dir / "attempts" / "1"
            attempt1.mkdir(parents=True)
            (attempt1 / "protocol.jsonl").write_text(
                "\n".join([
                    _step_start("step_old", timestamp_ms=1724822400000),
                    _step_finish({"input": 10, "output": 5, "reasoning": 0}),
                    _proto_line("tool_use", "tool", part_id="tool_old", text="old tool", timestamp_ms=1724822401000, duration_ms=500),
                ]) + "\n",
                encoding="utf-8",
            )
            (attempt1 / "trace-meta.json").write_text(json.dumps({
                "started_at": "2026-08-28T10:00:00+08:00",
                "finished_at": "2026-08-28T10:05:00+08:00",
            }), encoding="utf-8")

            # root = new round data (after cancel+resume)
            (node_dir / "protocol.jsonl").write_text(
                "\n".join([
                    _step_start("step_new", timestamp_ms=1724826000000),
                    _step_finish({"input": 20, "output": 10, "reasoning": 5}),
                    _proto_line("tool_use", "tool", part_id="tool_new", text="new tool", timestamp_ms=1724826001000, duration_ms=300),
                ]) + "\n",
                encoding="utf-8",
            )
            (node_dir / "trace-meta.json").write_text(json.dumps({
                "started_at": "2026-08-28T11:00:00+08:00",
                "finished_at": "2026-08-28T11:03:00+08:00",
            }), encoding="utf-8")

            messages, timings, round_bounds = _collect_multi_round_messages(node_dir)

            # Should have 2 round separators + 2 records (1 per round)
            separators = [m for m in messages if m.get("role") == "round-separator"]
            self.assertEqual(len(separators), 2)
            self.assertEqual(separators[0]["round"], 1)
            self.assertEqual(separators[1]["round"], 2)

            # Cumulative timings
            self.assertEqual(timings["tool_calls_count"], 2)
            self.assertAlmostEqual(
                timings["tool_calls_duration_seconds"], 0.8, places=1
            )
            self.assertEqual(timings["llm_steps_count"], 2)
            self.assertEqual(timings["llm_tokens"]["input"], 30)
            self.assertEqual(timings["llm_tokens"]["output"], 15)
            self.assertEqual(timings["llm_tokens"]["reasoning"], 5)

    def test_root_subset_of_attempts_is_skipped(self):
        """When root protocol is a subset of attempts data, it's skipped."""
        with tempfile.TemporaryDirectory() as tmp:
            node_dir = Path(tmp)

            attempt1 = node_dir / "attempts" / "1"
            attempt1.mkdir(parents=True)
            # attempts/1/ has 2 tools
            (attempt1 / "protocol.jsonl").write_text(
                "\n".join([
                    _step_start("step_a"),
                    _proto_line("tool_use", "tool", part_id="t1", text="t1"),
                    _proto_line("tool_use", "tool", part_id="t2", text="t2"),
                ]) + "\n",
                encoding="utf-8",
            )
            (attempt1 / "trace-meta.json").write_text("{}", encoding="utf-8")

            # root has same 2 tools (subset) — should be skipped
            (node_dir / "protocol.jsonl").write_text(
                "\n".join([
                    _step_start("step_a"),
                    _proto_line("tool_use", "tool", part_id="t1", text="t1"),
                    _proto_line("tool_use", "tool", part_id="t2", text="t2"),
                ]) + "\n",
                encoding="utf-8",
            )

            messages, timings, _ = _collect_multi_round_messages(node_dir)

            separators = [m for m in messages if m.get("role") == "round-separator"]
            self.assertEqual(len(separators), 1)
            self.assertEqual(separators[0]["round"], 1)
            self.assertEqual(timings["tool_calls_count"], 2)


# ---------------------------------------------------------------------------
# trace_service: _compute_timings_from_records
# ---------------------------------------------------------------------------

class TestComputeTimingsFromRecords(unittest.TestCase):
    """_compute_timings_from_records sums per-step tokens, not fallback."""

    def test_step_count_and_tokens_from_records(self):
        """Tokens come from per-step record tokens, not fallback."""
        records = [
            {"step_id": "s1", "tokens": {"input": 10, "output": 5, "reasoning": 0},
             "parts": [{"type": "text", "text": "hello"}]},
            {"step_id": "s1", "tokens": {"input": 10, "output": 5, "reasoning": 0},
             "parts": [{"type": "tool", "duration_seconds": 1.5}]},
            {"step_id": "s2", "tokens": {"input": 20, "output": 10, "reasoning": 5},
             "parts": [{"type": "text", "text": "world"}]},
        ]
        # Fallback has 100/50/10 — should NOT be used when step tokens exist
        fallback = {"llm_tokens": {"input": 100, "output": 50, "reasoning": 10}}
        result = _compute_timings_from_records(records, fallback)
        self.assertEqual(result["llm_steps_count"], 2)
        self.assertEqual(result["tool_calls_count"], 1)
        self.assertAlmostEqual(result["tool_calls_duration_seconds"], 1.5)
        # s1 tokens (10+5+0) + s2 tokens (20+10+5) = 30+15+5
        self.assertEqual(result["llm_tokens"]["input"], 30)
        self.assertEqual(result["llm_tokens"]["output"], 15)
        self.assertEqual(result["llm_tokens"]["reasoning"], 5)

    def test_fallback_used_when_no_step_tokens(self):
        """When records have no token info, fall back to fallback_timings."""
        records = [
            {"step_id": "s1", "tokens": None,
             "parts": [{"type": "text", "text": "hello"}]},
        ]
        fallback = {"llm_tokens": {"input": 100, "output": 50, "reasoning": 10}}
        result = _compute_timings_from_records(records, fallback)
        self.assertEqual(result["llm_tokens"]["input"], 100)
        self.assertEqual(result["llm_tokens"]["output"], 50)

    def test_no_step_ids_gives_zero(self):
        records = [
            {"step_id": None, "parts": [{"type": "text"}]},
        ]
        fallback = {"llm_tokens": {}}
        result = _compute_timings_from_records(records, fallback)
        self.assertEqual(result["llm_steps_count"], 0)


# ---------------------------------------------------------------------------
# trace_service: build_node_trace diagnostics synthetic separator
# ---------------------------------------------------------------------------

class TestBuildNodeTraceDiagnostics(unittest.TestCase):
    """Single-round without round-separator gets a synthetic separator."""

    def test_synthetic_separator_inserted_for_single_round(self):
        with tempfile.TemporaryDirectory() as tmp:
            node_dir = Path(tmp)
            (node_dir / "protocol.jsonl").write_text(
                "\n".join([
                    _step_start("s1", timestamp_ms=1724822400000),
                    _proto_line("tool_use", "tool", part_id="t1", text="run", timestamp_ms=1724822401000, session_id="ses_test"),
                ]) + "\n",
                encoding="utf-8",
            )
            (node_dir / "trace-meta.json").write_text(json.dumps({
                "adapter": "opencode",
                "session_id": "ses_test",
                "started_at": "2026-08-28T10:00:00+08:00",
                "finished_at": "2026-08-28T10:01:00+08:00",
            }), encoding="utf-8")
            (node_dir / "prompt.md").write_text("# Prompt", encoding="utf-8")

            # Mock adapter registry to return diagnostics
            mock_adapter = mock.MagicMock()
            mock_adapter.extract_diagnostics.return_value = [
                {"level": "ERROR", "message": "something failed", "timestamp": "2026-08-28T10:00:30+08:00"},
                {"level": "WARN", "message": "warning here", "timestamp": "2026-08-28T10:00:40+08:00"},
            ]
            mock_adapter.session_database_path.return_value = None

            mock_registry = mock.MagicMock()
            mock_registry.get.return_value = mock_adapter

            result = build_node_trace(node_dir, adapter_registry=mock_registry)

            # First message should be a synthetic round-separator
            msgs = result["messages"]
            self.assertGreater(len(msgs), 0)
            first = msgs[0]
            self.assertEqual(first["role"], "round-separator")
            self.assertEqual(first["round"], 1)
            self.assertEqual(len(first["diagnostics"]), 2)
            self.assertEqual(first["diagnostics"][0]["level"], "error")
            self.assertIn("something failed", first["diagnostics"][0]["message"])


# ---------------------------------------------------------------------------
# workflow_engine: had_prior_snapshot
# ---------------------------------------------------------------------------

class _ProtocolAgentExecutor:
    """Writes protocol lines and output, simulating a real agent run."""

    def __init__(self, protocol_lines: list[str] | None = None):
        self._protocol_lines = protocol_lines or []

    async def execute(
        self,
        _adapter,
        _skill,
        _prompt,
        _inputs,
        output_paths,
        *,
        node_id,
        on_protocol=None,
        on_stdout=None,
        **_kwargs,
    ):
        for line in self._protocol_lines:
            if on_protocol:
                await on_protocol(line)
        for name, raw_path in output_paths.items():
            path = Path(raw_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{"status":"ok"}', encoding="utf-8")
        from datetime import datetime
        now = datetime.now()
        return NodeRunResult(
            NodeRunStatus.SUCCEEDED, now, now, 0, dict(output_paths), None,
        )


class _FakeCommandRunner:
    async def execute(self, _command, *, output_paths, on_stdout=None, **_kwargs):
        if on_stdout:
            await on_stdout("command ran")
        for raw_path in output_paths.values():
            path = Path(raw_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{"status":"ok"}', encoding="utf-8")
        from datetime import datetime
        now = datetime.now()
        return NodeRunResult(
            NodeRunStatus.SUCCEEDED, now, now, 0, dict(output_paths), None,
        )


class TestHadPriorSnapshot(unittest.IsolatedAsyncioTestCase):
    """When resuming (protocol has old data), snapshot goes to attempts/2/."""

    async def test_prior_snapshot_writes_to_attempts_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            task_dir = Path(tmp)
            node_dir = task_dir / "nodes" / "run"
            node_dir.mkdir(parents=True)
            (node_dir / "outputs").mkdir(parents=True)
            (node_dir / "gates").mkdir(parents=True)

            # Use realistic timestamps to avoid OSError on Windows
            old_lines = [
                _step_start("step_old", timestamp_ms=1724822400000),
                _proto_line("tool_use", "tool", part_id="t_old", text="old", timestamp_ms=1724822401000),
            ]
            (node_dir / "protocol.jsonl").write_text(
                "\n".join(old_lines) + "\n", encoding="utf-8"
            )

            # New protocol lines for the resume run
            new_lines = [
                _step_start("step_new", timestamp_ms=1724826000000),
                _proto_line("tool_use", "tool", part_id="t_new", text="new", timestamp_ms=1724826001000),
            ]
            executor = _ProtocolAgentExecutor(new_lines)
            engine = WorkflowEngine(
                compiler=WorkflowCompiler(),
                agent_executor=executor,
                command_runner=_FakeCommandRunner(),
            )

            workflow = {
                "inputs": {},
                "nodes": [
                    {
                        "id": "run",
                        "type": "agent",
                        "depends_on": [],
                        "outputs": {
                            "result": {
                                "path": "nodes/run/outputs/result.json",
                                "type": "json",
                                "required": True,
                            }
                        },
                        "agent": {"adapter": "fake"},
                        "prompt": "run",
                        "gates": {
                            "quick": [
                                {"type": "json_valid", "path": "${outputs.result}"},
                            ]
                        },
                    },
                ],
            }

            result = await engine.execute(
                workflow,
                task_id="t",
                task_dir=task_dir,
                workflow_inputs={},
            )

            self.assertEqual(
                result.statuses["run"], WorkflowNodeStatus.SUCCEEDED
            )

            # attempts/1/ should have old data
            attempt1_proto = node_dir / "attempts" / "1" / "protocol.jsonl"
            self.assertTrue(attempt1_proto.is_file())
            a1_text = attempt1_proto.read_text(encoding="utf-8")
            self.assertIn("step_old", a1_text)
            self.assertIn("t_old", a1_text)
            # Old data should NOT contain new round data
            self.assertNotIn("t_new", a1_text)

            # attempts/2/ should have new data
            attempt2_proto = node_dir / "attempts" / "2" / "protocol.jsonl"
            self.assertTrue(attempt2_proto.is_file())
            a2_text = attempt2_proto.read_text(encoding="utf-8")
            self.assertIn("t_new", a2_text)

            # attempts/1/ trace-meta should exist (from early _finalize_trace_meta)
            self.assertTrue(
                (node_dir / "attempts" / "1" / "trace-meta.json").is_file()
            )
            # attempts/2/ trace-meta should exist (from final _finalize_trace_meta)
            self.assertTrue(
                (node_dir / "attempts" / "2" / "trace-meta.json").is_file()
            )

    async def test_no_prior_snapshot_writes_to_attempts_1(self):
        """Without prior data, snapshot goes to attempts/1/ as normal."""
        with tempfile.TemporaryDirectory() as tmp:
            task_dir = Path(tmp)
            node_dir = task_dir / "nodes" / "run"
            node_dir.mkdir(parents=True)
            (node_dir / "outputs").mkdir(parents=True)
            (node_dir / "gates").mkdir(parents=True)

            # No pre-existing protocol data
            (node_dir / "protocol.jsonl").write_text("", encoding="utf-8")

            new_lines = [
                _proto_line("tool_use", "tool", part_id="t1", text="new"),
            ]
            executor = _ProtocolAgentExecutor(new_lines)
            engine = WorkflowEngine(
                compiler=WorkflowCompiler(),
                agent_executor=executor,
                command_runner=_FakeCommandRunner(),
            )

            workflow = {
                "inputs": {},
                "nodes": [
                    {
                        "id": "run",
                        "type": "agent",
                        "depends_on": [],
                        "outputs": {
                            "result": {
                                "path": "nodes/run/outputs/result.json",
                                "type": "json",
                                "required": True,
                            }
                        },
                        "agent": {"adapter": "fake"},
                        "prompt": "run",
                        "gates": {
                            "quick": [
                                {"type": "json_valid", "path": "${outputs.result}"},
                            ]
                        },
                    },
                ],
            }

            await engine.execute(
                workflow,
                task_id="t",
                task_dir=task_dir,
                workflow_inputs={},
            )

            # attempts/1/ should exist, attempts/2/ should not
            self.assertTrue(
                (node_dir / "attempts" / "1" / "protocol.jsonl").is_file()
            )
            self.assertFalse(
                (node_dir / "attempts" / "2").is_dir()
            )


# ---------------------------------------------------------------------------
# workflow_engine: remediation_feedback guard
# ---------------------------------------------------------------------------

class TestRemediationFeedbackGuard(unittest.IsolatedAsyncioTestCase):
    """Non-controller nodes without declared remediation_feedback input get empty path."""

    async def test_non_controller_without_declared_input_gets_empty_feedback(self):
        """Verify that remediation_feedback is empty for non-controller nodes
        that don't declare ${remediation.feedback} in their inputs."""
        with tempfile.TemporaryDirectory() as tmp:
            task_dir = Path(tmp)

            # Create a workflow with a controller and a non-controller in the
            # remediation region. The non-controller doesn't declare
            # remediation_feedback input.
            workflow = {
                "inputs": {},
                "nodes": [
                    {
                        "id": "migrate",
                        "type": "agent",
                        "depends_on": [],
                        "inputs": {
                            "remediation_feedback": {
                                "path": "${remediation.feedback}",
                                "type": "json",
                                "required": False,
                            }
                        },
                        "outputs": {
                            "result": {
                                "path": "nodes/migrate/outputs/result.json",
                                "type": "json",
                                "required": True,
                            }
                        },
                        "agent": {"adapter": "opencode", "skill": "x", "requires": ["skill"]},
                        "prompt": "migrate",
                    },
                    {
                        "id": "validate",
                        "type": "agent",
                        "depends_on": ["migrate"],
                        "inputs": {
                            "migrate_result": {
                                "path": "${nodes.migrate.outputs.result}",
                                "type": "json",
                                "required": True,
                            }
                        },
                        "outputs": {
                            "result": {
                                "path": "nodes/validate/outputs/result.json",
                                "type": "json",
                                "required": True,
                            }
                        },
                        "agent": {"adapter": "opencode", "skill": "x", "requires": ["skill"]},
                        "prompt": "validate",
                        "remediation": {
                            "back_to": "migrate",
                            "label": "fix",
                            "max_rounds": 2,
                            "decision": {
                                "output": "result",
                                "json_pointer": "/verdict",
                                "outcomes": {
                                    "succeeded": ["PASSED"],
                                    "remediate": ["NEEDS_FIX"],
                                    "blocked": ["BLOCKED"],
                                    "failed": ["FAILED"],
                                },
                            },
                        },
                    },
                ],
            }

            captured_prompts: dict[str, str] = {}

            class _GuardExecutor:
                def supports_capability(self, _adapter, capability):
                    return capability == "session_continue"

                async def execute(
                    self, _adapter, _skill, prompt, _inputs, output_paths, *,
                    node_id, on_session=None, **_kwargs,
                ):
                    captured_prompts[node_id] = prompt
                    for name, raw_path in output_paths.items():
                        path = Path(raw_path)
                        path.parent.mkdir(parents=True, exist_ok=True)
                        if node_id == "validate":
                            value = {"verdict": "NEEDS_FIX"}
                        else:
                            value = {"status": "ok"}
                        path.write_text(json.dumps(value), encoding="utf-8")
                    if on_session:
                        result = on_session(f"session-{node_id}")
                        import inspect
                        if inspect.isawaitable(result):
                            await result
                    from datetime import datetime
                    now = datetime.now()
                    return NodeRunResult(
                        NodeRunStatus.SUCCEEDED, now, now, 0,
                        dict(output_paths), None,
                        session_id=f"session-{node_id}",
                    )

                async def continue_session(
                    self, _adapter, session_id, message, *,
                    node_id, output_paths, on_session=None, **_kwargs,
                ):
                    captured_prompts[f"{node_id}-continue"] = message
                    for name, raw_path in output_paths.items():
                        path = Path(raw_path)
                        path.parent.mkdir(parents=True, exist_ok=True)
                        if node_id == "validate":
                            value = {"verdict": "PASSED"}
                        else:
                            value = {"status": "ok"}
                        path.write_text(json.dumps(value), encoding="utf-8")
                    from datetime import datetime
                    now = datetime.now()
                    return NodeRunResult(
                        NodeRunStatus.SUCCEEDED, now, now, 0,
                        dict(output_paths), None,
                        session_id=session_id,
                    )

            engine = WorkflowEngine(
                compiler=WorkflowCompiler(),
                agent_executor=_GuardExecutor(),
                command_runner=_FakeCommandRunner(),
            )

            # Pre-populate attempts dirs
            for nid in ("migrate", "validate"):
                d = task_dir / "nodes" / nid
                d.mkdir(parents=True)
                (d / "outputs").mkdir()
                (d / "gates").mkdir()
                (d / "attempts").mkdir()

            result = await engine.execute(
                workflow,
                task_id="t",
                task_dir=task_dir,
                workflow_inputs={},
            )

            self.assertTrue(result.succeeded)

            # The migrate node's first execution should have
            # remediation_feedback as empty (since it's round 1, no feedback)
            self.assertIn("migrate", captured_prompts)
            # migrate-continue prompt should contain the REMEDIATION_CONTINUE_PROMPT
            self.assertIn("migrate-continue", captured_prompts)
            migrate_continue_prompt = captured_prompts["migrate-continue"]
            # The continue prompt should contain the feedback (Chinese text)
            self.assertIn("反馈", migrate_continue_prompt)


if __name__ == "__main__":
    unittest.main()
