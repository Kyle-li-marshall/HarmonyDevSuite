# KMP Shared Agent Assets Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ensure every isolated Android-to-KMP node receives the shared schemas, validator, HarmonyOS KMP library catalog, and API cookbooks on clean machines with either OpenCode or DevEco Code.

**Architecture:** Keep the existing source-of-truth files in their current skill directories. During node preparation, copy them into a tool-neutral, task-local `kmp-shared` directory under both the target and execution workspace, verify required files, and inject the execution-local absolute paths into every isolated KMP node prompt.

**Tech Stack:** Python, `unittest`, existing `AgentRunner` skill materialization.

---

### Task 1: Specify shared-asset materialization

**Files:**
- Modify: `Platform/backend/tests/test_hometrans_agent_install.py`
- Modify: `Platform/backend/tests/test_pipeline_node_boundary.py`

- [ ] Add a test that installs only `android-project-analyst-team` into clean target and execution directories and expects `kmp-shared/contracts` plus `kmp-shared/foundation-knowledge` in both roots.
- [ ] Add a test that verifies all isolated KMP node prompts contain the execution-local shared contract and foundation paths.
- [ ] Run the two tests and confirm they fail because no shared assets are currently materialized or injected.

### Task 2: Materialize and verify shared assets

**Files:**
- Modify: `Platform/backend/services/agent_runner.py`

- [ ] Add a small KMP-node skill set and a `_setup_kmp_shared_assets` helper.
- [ ] Copy the three schemas and validator into `kmp-shared/contracts`.
- [ ] Copy the HarmonyOS catalog and `foundation-api-knowledge` directory into `kmp-shared/foundation-knowledge`.
- [ ] Verify required files after copying and raise a concrete error rather than swallowing installation failure.
- [ ] Invoke the helper whenever any isolated KMP node skill is requested.
- [ ] Inject tool-neutral absolute shared paths into the isolated-node prompt.
- [ ] Run the focused tests and confirm they pass.

### Task 3: Align skill instructions

**Files:**
- Modify: `Skills/android-to-kmp/android-project-analyst-team/SKILL.md`
- Modify: `Skills/android-to-kmp/android-to-kmp-migrator-team/SKILL.md`
- Modify: `Skills/android-to-kmp/kmp-test-validator-team/SKILL.md`

- [ ] Tell each node to prefer the prompt-provided task-local shared paths.
- [ ] Keep repository-relative paths only as a local-development fallback.
- [ ] Run skill-contract tests to ensure the three canonical artifact rules remain valid.

### Task 4: Verify and commit

**Files:**
- Test: `Platform/backend/tests/test_hometrans_agent_install.py`
- Test: `Platform/backend/tests/test_pipeline_node_boundary.py`
- Test: `Platform/backend/tests/test_android_to_kmp_skill_contracts.py`

- [ ] Run the focused installer and prompt tests.
- [ ] Run KMP skill contract tests.
- [ ] Review `git diff` and confirm unrelated dirty files are untouched.
- [ ] Commit only the implementation, tests, skill updates, and this plan.
