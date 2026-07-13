# KMP Node Agent Isolation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Keep one agent process per pipeline node, restrict it to that node's skill, and pass Android analysis context through explicit task artifacts.

**Architecture:** `AgentRunner.build_e2e_prompt` will distinguish a single KMP node from a legacy multi-node orchestration request. Single-node prompts will omit the governing orchestrator, declare one allowed skill and phase, and list the exact upstream artifact contracts to consume. The pipeline boundary remains a safety net for analysis-only nodes.

**Tech Stack:** Python, `unittest`, FastAPI backend services.

---

### Task 1: Lock single-node prompt behavior

**Files:**
- Modify: `Platform/backend/tests/test_pipeline_node_boundary.py`
- Modify: `Platform/backend/services/agent_runner.py`

- [x] Add tests proving a `diff-analyze` prompt includes only `android-project-analyst-team`, excludes `kmp-migration-orchestrator` and later phases, and points to `scope_binding.json`.
- [x] Run `.venv/bin/python -m unittest Platform.backend.tests.test_pipeline_node_boundary -v` and confirm the new assertions fail.
- [x] Add a single-node KMP prompt contract in `build_e2e_prompt` and disable orchestrator injection for single-node execution.
- [x] Run the focused tests and confirm they pass.

### Task 2: Lock downstream contract handoff

**Files:**
- Modify: `Platform/backend/tests/test_pipeline_node_boundary.py`
- Modify: `Platform/backend/services/agent_runner.py`

- [x] Add tests proving `incremental-migrate` reads preflight and Phase 1 contracts, while `validate` reads preflight, Phase 1, and Phase 2 contracts.
- [x] Run the focused test and confirm it fails before implementation.
- [x] Generate exact upstream artifact paths per node without embedding prior agent logs.
- [x] Run the focused tests and confirm they pass.

### Task 3: Verify the pipeline

**Files:**
- Test: `Platform/backend/tests/test_*.py`

- [x] Run `.venv/bin/python -m unittest discover -s Platform/backend/tests -p 'test_*.py'` and require zero failures.
- [x] Run `git diff --check`.
- [ ] Restart the backend and verify the service health endpoint responds.
- [ ] Commit only the isolation implementation, tests, and this plan.
