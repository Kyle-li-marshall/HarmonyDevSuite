# Task Report Language Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Lock report language at task creation and use it for human-facing Markdown output.

**Architecture:** Persist a normalized `report_language` on each task, pass it from all frontend creation entry points, and configure `AgentRunner` with that value so one central prompt contract governs model-generated Markdown. Keep filenames and machine contracts language-neutral and leave logs unchanged.

**Tech Stack:** Vue 3/TypeScript, FastAPI/Pydantic, Python asyncio, unittest, Node frontend contract tests.

## Global Constraints

- Supported values are exactly `zh` and `en`.
- Missing or invalid values fall back to `zh`.
- Existing tasks remain loadable.
- Logs do not vary by report language.
- Filenames, code, paths, commands, JSON keys, identifiers, and enum values are not translated.

---

### Task 1: Persist task report language

**Files:**
- Modify: `Platform/backend/models/models.py`
- Modify: `Platform/backend/services/pipeline_service.py`
- Test: `Platform/backend/tests/test_task_report_language.py`

- [x] Write failing tests for defaults, normalization, standard task creation, and custom task creation.
- [x] Run the focused tests and confirm the language field is missing.
- [x] Add the normalized model field and copy it into created tasks.
- [x] Re-run focused tests.

### Task 2: Apply language to Agent Markdown prompts

**Files:**
- Modify: `Platform/backend/services/agent_runner.py`
- Modify: `Platform/backend/services/pipeline_service.py`
- Test: `Platform/backend/tests/test_task_report_language.py`

- [x] Write failing tests for Chinese and English report-language contracts and pipeline propagation.
- [x] Run tests and confirm prompts have no task-language contract.
- [x] Configure `AgentRunner` from `TaskExecution.report_language` and inject the prompt contract centrally.
- [x] Re-run focused and AgentRunner compatibility tests.

### Task 3: Send locale from frontend task creation

**Files:**
- Modify: `Platform/frontend/src/api/index.ts`
- Modify: task creation views/components found during implementation.
- Test: add or update a focused frontend source-contract test.

- [x] Write a failing source-contract test for every task creation entry point.
- [x] Run it and confirm payloads omit `report_language`.
- [x] Add the typed API field and pass `locale.value` from each entry point.
- [x] Run frontend contract tests and build/type verification available in the workspace.

### Task 4: Final verification

- [x] Run focused backend and frontend tests.
- [x] Run related pipeline and task persistence tests.
- [x] Run syntax/type checks and `git diff --check`.
- [x] Review the diff to ensure logs were not localized.
