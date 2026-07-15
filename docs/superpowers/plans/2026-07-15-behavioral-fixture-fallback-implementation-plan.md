# Behavioral Fixture Fallback Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make contract-authorized behavioral fixtures preserve migrated CMP UI and logic-chain usability when a required KMP/OHOS production dependency is unavailable.

**Architecture:** Reuse the existing `accepted_fixture` schema and validator. Align the platform prompts and Android-to-KMP skills so analysis recognizes scenario/user authorization, implementation injects a deterministic repository behind `replacementBoundary`, and validation reports the accepted difference without claiming real network/extractor parity.

**Tech Stack:** Python prompt construction and unittest/pytest; Markdown-based Android-to-KMP team skills; existing JSON schemas and migration artifact validator.

## Global Constraints

- Keep exactly three canonical fact sources: `migration_contract.json`, `implementation_ledger.json`, and `validation_result.json`.
- Do not create a NewPipe-specific branch or new artifact schema.
- Fixtures require explicit `scenario_contract` or `user_instruction` authorization and evidence that no production alternative is available.
- Fixture values must flow through repository/state/UI bindings; Composables must not hardcode a sample screen.
- Real network, extraction or playback checks remain unverified and must appear in `notEvaluatedChecks`.
- Do not change the unrelated failing testcase output-directory test.

---

### Task 1: Lock the prompt decision and UI-continuity contract

**Files:**
- Modify: `Platform/backend/tests/test_pipeline_node_boundary.py`
- Modify: `Platform/backend/services/pipeline_service.py`
- Modify: `Platform/backend/services/agent_runner.py`

**Interfaces:**
- Consumes: existing benchmark guard and E2E node prompts.
- Produces: prompt text that includes `accepted_fixture` as a dependency decision and defines authorized behavioral fixture wiring/reporting.

- [ ] **Step 1: Write failing prompt tests**

Add assertions that benchmark and incremental migration prompts contain:

```python
self.assertIn("accepted_fixture", prompt)
self.assertIn("behavior-preserving", prompt)
self.assertIn("replacementBoundary", prompt)
self.assertIn("notEvaluatedChecks", prompt)
self.assertIn("must not replace the migrated UI with a primary technical unavailable/error screen", prompt)
```

Also assert the dependency decision list contains `accepted_fixture` between production options and `blocked`.

- [ ] **Step 2: Run the tests and verify RED**

Run:

```bash
cd Platform/backend
uv run --with pytest --with jsonschema --with-requirements requirements.txt \
  python -m pytest tests/test_pipeline_node_boundary.py -q
```

Expected: the new behavioral-fixture wording assertions fail while the known testcase output-directory failure remains unrelated.

- [ ] **Step 3: Implement the minimal prompt contract**

Update both prompt builders with one consistent recipe:

```text
For each in-scope dependency choose exactly one decision: reuse_existing,
replace_with_foundation_library, wrap_with_expect_actual, accepted_fixture,
out_of_scope, or blocked.
```

State that explicit deterministic-fixture requirements in scenario scope count as `scenario_contract` authorization; user instructions count as `user_instruction`. Require source-derived models, repository/state injection, preserved behaviors, `replacementBoundary`, `dependencyDecisionId`, and `notEvaluatedChecks`. When authorized, forbid replacing the migrated UI with a primary technical dependency error.

- [ ] **Step 4: Run focused prompt tests and verify GREEN**

Run only the KMP prompt boundary test methods or use `-k 'kmp or migration_agent or diff_agent or validation_agent'` to exclude the known unrelated testcase directory assertion.

- [ ] **Step 5: Commit**

```bash
git add Platform/backend/services/pipeline_service.py \
  Platform/backend/services/agent_runner.py \
  Platform/backend/tests/test_pipeline_node_boundary.py
git commit -m "fix(kmp): authorize behavioral fixture fallback"
```

### Task 2: Align analyzer, implementer and validator skills

**Files:**
- Modify: `Skills/android-to-kmp/android-project-analyst-team/SKILL.md`
- Modify: `Skills/android-to-kmp/android-project-analyst-team/workflow.md`
- Modify: `Skills/android-to-kmp/android-to-kmp-migrator-team/SKILL.md`
- Modify: `Skills/android-to-kmp/android-to-kmp-migrator-team/workflow.md`
- Modify: `Skills/android-to-kmp/android-to-kmp-migrator-team/references/production-wiring-policy.md`
- Modify: `Skills/android-to-kmp/kmp-test-validator-team/SKILL.md`
- Modify: `Skills/android-to-kmp/kmp-test-validator-team/workflow.md`
- Modify: `Platform/backend/tests/test_android_to_kmp_skill_contracts.py`

**Interfaces:**
- Consumes: existing `accepted_fixture` schema and semantic validator.
- Produces: a single cross-role behavioral fixture protocol using existing canonical fields.

- [ ] **Step 1: Write failing skill-contract tests**

Require the combined skills to contain the observable protocol phrases:

```python
for phrase in (
    "behavior-preserving fixture",
    "scenario_contract",
    "user_instruction",
    "replacementBoundary",
    "primary technical unavailable/error screen",
    "notEvaluatedChecks",
):
    self.assertIn(phrase, combined)
```

Require production policy to describe the real binding path `CMP UI -> state holder -> repository interface -> accepted fixture` and debug/assessment-only injection.

- [ ] **Step 2: Run the new test and verify RED**

Run:

```bash
cd Platform/backend
uv run --with pytest --with jsonschema --with-requirements requirements.txt \
  python -m pytest tests/test_android_to_kmp_skill_contracts.py \
  -k 'accepted_fixture or behavioral_fixture' -q
```

Expected: new behavioral fixture assertions fail.

- [ ] **Step 3: Update analyzer authorization guidance**

Define an observable authorization rule: explicit deterministic fixture language in scenario scope/acceptance/known risks maps to `allowedBy: scenario_contract`; explicit user approval maps to `allowedBy: user_instruction`. Retain the alternatives evidence gate.

- [ ] **Step 4: Update implementer wiring guidance**

Require source-derived models and real state/navigation/event flow. Place fixture selection in an explicitly debug/assessment-only factory or DI binding behind `replacementBoundary`. Preserve all declared states and prohibit Composable hardcoding or technical dependency errors as the primary authorized-fixture experience.

- [ ] **Step 5: Update validator/reporting guidance**

Verify the fixture binding, preserved behaviors and affected acceptance ids. Require accepted differences and `notEvaluatedChecks`; reject real network/extraction PASS evidence. Keep production readiness partial/accepted-difference rather than full parity.

- [ ] **Step 6: Run skill and validator regression tests**

Run:

```bash
cd Platform/backend
uv run --with pytest --with jsonschema --with-requirements requirements.txt \
  python -m pytest tests/test_android_to_kmp_skill_contracts.py -q
```

Expected: all tests pass.

- [ ] **Step 7: Commit**

```bash
git add Skills/android-to-kmp Platform/backend/tests/test_android_to_kmp_skill_contracts.py
git commit -m "docs(kmp): define behavioral fixture runtime policy"
```

### Task 3: Verify the integrated migration contract

**Files:**
- Verify only; no new production files expected.

**Interfaces:**
- Consumes: prompt and skill changes from Tasks 1-2.
- Produces: evidence that existing authorization and false-success gates still pass.

- [ ] **Step 1: Run focused regression suites**

```bash
cd Platform/backend
uv run --with pytest --with jsonschema --with-requirements requirements.txt \
  python -m pytest tests/test_android_to_kmp_skill_contracts.py \
  tests/test_pipeline_node_boundary.py \
  -k 'not testcase_agent_generates_chinese_and_english_artifacts_in_one_run' -q
```

Expected: all selected tests pass.

- [ ] **Step 2: Confirm no extra fact source or schema was added**

```bash
git diff --check
git diff --name-only
```

Expected: only the planned prompt, skill, test and documentation files are changed; no fourth migration artifact/schema exists.

- [ ] **Step 3: Commit design and plan documents**

```bash
git add docs/superpowers/specs/2026-07-15-behavioral-fixture-fallback-design.md \
  docs/superpowers/plans/2026-07-15-behavioral-fixture-fallback-implementation-plan.md
git commit -m "docs(kmp): design behavioral fixture fallback"
```
