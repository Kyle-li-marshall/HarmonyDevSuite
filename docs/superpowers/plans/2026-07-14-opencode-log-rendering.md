# OpenCode Log Rendering Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Render OpenCode tool events with bounded useful content and remove redundant initialization logs.

**Architecture:** Keep formatting at the backend event boundary in `AgentRunner`, where JSON stdout and structured stderr first enter the platform. Add small pure helpers for previewing/redacting tool data and filtering stderr, then reuse them in the merged stream so persisted and live logs remain identical.

**Tech Stack:** Python 3, asyncio, unittest/pytest-compatible backend tests.

## Global Constraints

- Preserve existing tool/text/error rendering and skill detection.
- Do not change the frontend log API or pagination schema.
- Preserve meaningful warnings and errors.
- Bound long output to 30 leading and 10 trailing lines.

---

### Task 1: Tool-use event rendering

**Files:**
- Modify: `Platform/backend/services/agent_runner.py`
- Create: `Platform/backend/tests/test_agent_runner_log_rendering.py`

**Interfaces:**
- Consumes: OpenCode event dictionaries passed to `AgentRunner._format_opencode_event(event, raw)`.
- Produces: readable text lines and pure preview/redaction helper behavior.

- [x] Write tests for completed read output, tool-specific inputs, failure output, long preview truncation, and secret redaction.
- [x] Run `python3 -m unittest Platform/backend/tests/test_agent_runner_log_rendering.py -v` and confirm failures are caused by raw `tool_use` fallback output.
- [x] Implement the smallest formatter and helper methods needed by the tests.
- [x] Re-run the focused test and confirm all tool rendering tests pass.

### Task 2: Redundant stderr filtering

**Files:**
- Modify: `Platform/backend/services/agent_runner.py`
- Modify: `Platform/backend/tests/test_agent_runner_log_rendering.py`

**Interfaces:**
- Consumes: raw OpenCode `--print-logs` stderr lines.
- Produces: `None` for initialization noise or cleaned content for display.

- [x] Add tests for config loading, init, disabled LSP/formatter suppression, duplicate timestamp removal, and warning preservation.
- [x] Run the focused test and confirm the new filtering tests fail.
- [x] Implement a pure stderr normalization helper and use it from `_stream_opencode_merged`.
- [x] Re-run focused tests, then run the relevant backend test suite.
