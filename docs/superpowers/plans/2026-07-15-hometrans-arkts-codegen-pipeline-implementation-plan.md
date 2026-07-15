# HomeTrans Android-to-ArkTS Codegen Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the current duplicated ArkTS conversion nodes with serial full and incremental HomeTrans code-generation pipelines that install and execute the upstream non-test HomeTrans skills and agents.

**Architecture:** Keep scenario orchestration in `scenarios.yaml`, add HomeTrans-specific prompt contracts and agent installation to `AgentRunner`, and retain one agent invocation per visible node. Sync the selected HomeTrans 0.1.17 skills and agent assets verbatim, while forcing `hmos-convert-pipeline` to skip self-test and excluding all device/test skills.

**Tech Stack:** Python 3.11, FastAPI/Pydantic backend, YAML scenario configuration, unittest, OpenCode/DevEco agent workspace conventions, HomeTrans 0.1.17 skills.

## Global Constraints

- Full and incremental HomeTrans pipelines are serial; no `loop_back_to`, `is_loop`, AutoTestAgent, integration-test skill, or device UI alignment node.
- Only `android-to-arkts-official` HomeTrans skills may be used by these scenarios; no KS or KMP migration skill.
- `hmos-convert-pipeline` must always receive `skip_test=true`.
- Analysis nodes must be read-only against the HarmonyOS target.
- Existing unrelated worktree changes must not be staged or overwritten.

---

### Task 1: Lock the HomeTrans scenario contracts

**Files:**
- Modify: `Platform/backend/config/scenarios.yaml`
- Create: `Platform/backend/tests/test_hometrans_pipeline_contract.py`

**Interfaces:**
- Consumes: YAML `scenarios[].pipeline.nodes` parsed into `Scenario`.
- Produces: full node IDs `analyze`, `ui-migrate`, `migrate`, `validate`, `report`; incremental node IDs `scope-bind`, `diff-analyze`, `ui-migrate`, `incremental-migrate`, `validate`, `report`.

- [ ] **Step 1: Write failing scenario contract tests**

Add tests that load `scenarios.yaml` with `yaml.safe_load`, select both ArkTS scenarios, and assert exact serial node IDs and skill bindings. Assert every node has empty `depends_on`, no `loop_back_to`, no `is_loop`, no `subagent_type`, and that skill names are a subset of:

```python
{
    "hmos-spec-generate",
    "hmos-batch-ui-align",
    "hmos-convert-pipeline",
    "hmos-fix-build-errors",
}
```

- [ ] **Step 2: Verify the tests fail**

Run: `python -m unittest Platform/backend/tests/test_hometrans_pipeline_contract.py -v`

Expected: failures show the current duplicated `logic-dev`/`logic-coding`, review loop, test loop, and AutoTestAgent nodes.

- [ ] **Step 3: Replace both scenario node lists**

Use the exact serial nodes defined by the design. Set report nodes to `skill: null`; descriptions must say that report generation is deterministic and that runtime/device testing is excluded.

- [ ] **Step 4: Verify the tests pass**

Run: `python -m unittest Platform/backend/tests/test_hometrans_pipeline_contract.py -v`

Expected: all HomeTrans scenario contract tests pass.

- [ ] **Step 5: Commit**

```bash
git add Platform/backend/config/scenarios.yaml Platform/backend/tests/test_hometrans_pipeline_contract.py
git commit -m "feat(arkts): define serial HomeTrans pipelines"
```

### Task 2: Sync HomeTrans 0.1.17 non-test capabilities

**Files:**
- Modify: `Skills/android-to-arkts-official/hmos-spec-generate/**`
- Modify: `Skills/android-to-arkts-official/hmos-resources-convert/**`
- Modify: `Skills/android-to-arkts-official/hmos-batch-ui-align/**`
- Modify: `Skills/android-to-arkts-official/hmos-convert-pipeline/**`
- Modify: `Skills/android-to-arkts-official/hmos-fix-build-errors/**`
- Create: `Skills/android-to-arkts-official/_hometrans/agents/*.md`
- Create: `Skills/android-to-arkts-official/_hometrans/agents/scripts/**`
- Create: `Platform/backend/tests/test_hometrans_skill_sync.py`

**Interfaces:**
- Consumes: HomeTrans `0.1.17`, commit `7327a5c` source tree.
- Produces: `Skills/android-to-arkts-official/_hometrans/manifest.json` containing `version`, `commit`, `skills`, and `agents`.

- [ ] **Step 1: Write failing sync manifest tests**

Assert the manifest has version `0.1.17`, commit `7327a5c`, the five selected skills, and agents `logic-context-builder`, `logic-coder`, `build-fixer`, `code-reviewer`, `review-fixer`. Assert no manifest entry includes `integration-test`, `self-tester`, or `self-test-fixer`.

- [ ] **Step 2: Verify the tests fail**

Run: `python -m unittest Platform/backend/tests/test_hometrans_skill_sync.py -v`

Expected: failure because `_hometrans/manifest.json` and agent definitions do not exist.

- [ ] **Step 3: Mechanically sync upstream files**

Copy the five selected upstream skill directories and the five selected agent markdown files plus their shared scripts. Do not copy `tools/test-tools`, `agents/self-tester.md`, `agents/self-test-fixer.md`, or `skills/hmos-integration-test`.

- [ ] **Step 4: Add and validate the manifest**

Create `_hometrans/manifest.json` with deterministic sorted arrays. Run the sync test and verify it passes.

- [ ] **Step 5: Commit**

```bash
git add Skills/android-to-arkts-official Platform/backend/tests/test_hometrans_skill_sync.py
git commit -m "chore(arkts): sync HomeTrans 0.1.17 skills"
```

### Task 3: Install HomeTrans agents with selected skills

**Files:**
- Modify: `Platform/backend/services/agent_runner.py`
- Create: `Platform/backend/tests/test_hometrans_agent_install.py`

**Interfaces:**
- Consumes: `required_skills: list[str]`, target/execution roots, `_hometrans/manifest.json`.
- Produces: OpenCode agent files under `<root>/.opencode/agents/<agent-name>.md` and shared scripts under `<root>/.opencode/agents/scripts/` whenever `hmos-convert-pipeline` is selected.

- [ ] **Step 1: Write failing installation tests**

Create a temporary target and invoke `_setup_target_skills(..., required_skills=["hmos-convert-pipeline"])`. Assert the skill link exists, all five agent files exist, scripts exist, and self-test agent files do not exist. Add a control assertion that selecting `hmos-spec-generate` alone does not install conversion agents.

- [ ] **Step 2: Verify the tests fail**

Run: `python -m unittest Platform/backend/tests/test_hometrans_agent_install.py -v`

Expected: skill link exists but `.opencode/agents/logic-coder.md` is missing.

- [ ] **Step 3: Implement focused agent installation helpers**

Add helpers with these signatures:

```python
def _hometrans_bundle_path(self) -> Path: ...
def _install_hometrans_agents(self, roots: list[Path]) -> int: ...
```

Call `_install_hometrans_agents` only when `hmos-convert-pipeline` is present in `required_skills`. Use symlinks with copy fallback, mirroring existing skill installation behavior.

- [ ] **Step 4: Verify installation tests pass**

Run: `python -m unittest Platform/backend/tests/test_hometrans_agent_install.py -v`

Expected: all tests pass.

- [ ] **Step 5: Commit**

```bash
git add Platform/backend/services/agent_runner.py Platform/backend/tests/test_hometrans_agent_install.py
git commit -m "feat(arkts): install HomeTrans conversion agents"
```

### Task 4: Enforce HomeTrans node-scoped execution

**Files:**
- Modify: `Platform/backend/services/agent_runner.py`
- Modify: `Platform/backend/services/pipeline_service.py`
- Create: `Platform/backend/tests/test_hometrans_node_prompts.py`

**Interfaces:**
- Consumes: one HomeTrans `PipelineNode`, Android/target/output paths.
- Produces: a node prompt containing `HOMETRANS NODE EXECUTION CONTRACT`, artifact root `<output>/.a2c/hometrans`, allowed skill, read/write boundary, required inputs/outputs, and `skip_test=true` for migration nodes.

- [ ] **Step 1: Write failing prompt and boundary tests**

Assert:

- `analyze` prompts prohibit target writes and require spec/trace output.
- `ui-migrate` prompts prohibit device capture and visual alignment.
- `migrate` and `incremental-migrate` prompts contain `skip_test=true` and prohibit self-test agents.
- `validate` prompts only build/fix and do not return to migration.
- the full custom multi-stage prompt is not copied verbatim into an analysis node prompt.

- [ ] **Step 2: Verify the tests fail**

Run: `python -m unittest Platform/backend/tests/test_hometrans_node_prompts.py -v`

Expected: missing HomeTrans execution contract assertions fail.

- [ ] **Step 3: Implement HomeTrans prompt contracts**

Detect HomeTrans nodes by skill or scenario ID. Build the contract in `AgentRunner.build_e2e_prompt`; preserve the platform's existing `CURRENT NODE EXECUTION BOUNDARY` wrapper in `PipelineService`. Reuse `NodeBoundaryService` to snapshot target source around `analyze` and `diff-analyze` for ArkTS scenarios.

- [ ] **Step 4: Verify focused and regression tests**

Run:

```bash
python -m unittest Platform/backend/tests/test_hometrans_node_prompts.py -v
python -m unittest Platform/backend/tests/test_pipeline_node_boundary.py -v
python -m unittest Platform/backend/tests/test_agent_runner_task_a2c.py -v
```

Expected: all tests pass.

- [ ] **Step 5: Commit**

```bash
git add Platform/backend/services/agent_runner.py Platform/backend/services/pipeline_service.py Platform/backend/tests/test_hometrans_node_prompts.py
git commit -m "feat(arkts): enforce HomeTrans node contracts"
```

### Task 5: End-to-end configuration verification

**Files:**
- Modify only if verification exposes a defect in files already listed above.

**Interfaces:**
- Consumes: completed scenario, sync, installation, and prompt changes.
- Produces: verified serial HomeTrans pipeline configuration.

- [ ] **Step 1: Run the complete focused test set**

```bash
python -m unittest \
  Platform/backend/tests/test_hometrans_pipeline_contract.py \
  Platform/backend/tests/test_hometrans_skill_sync.py \
  Platform/backend/tests/test_hometrans_agent_install.py \
  Platform/backend/tests/test_hometrans_node_prompts.py -v
```

Expected: all focused tests pass.

- [ ] **Step 2: Run backend regression tests for scenarios and pipelines**

```bash
python -m unittest discover -s Platform/backend/tests -p 'test_*pipeline*.py' -v
```

Expected: all discovered pipeline tests pass.

- [ ] **Step 3: Validate YAML and excluded capabilities**

```bash
python - <<'PY'
from pathlib import Path
import yaml
data = yaml.safe_load(Path('Platform/backend/config/scenarios.yaml').read_text())
for sid in ('full-migration-android-to-arkts', 'incremental-android-to-arkts'):
    scenario = next(s for s in data['scenarios'] if s['id'] == sid)
    text = repr(scenario)
    assert 'AutoTestAgent' not in text
    assert 'hmos-integration-test' not in text
    assert 'loop_back_to' not in text
print('HomeTrans scenarios validated')
PY
```

Expected: `HomeTrans scenarios validated`.

- [ ] **Step 4: Record final status**

Report changed files, synced HomeTrans baseline, exact passing commands, and any environmental requirement not exercised without a real Android/HarmonyOS project.
