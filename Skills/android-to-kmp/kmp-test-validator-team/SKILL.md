---
name: kmp-test-validator-team
description: |
  9-role specialization pipeline for post-migration KMP validation (workspace state → input contract → fidelity audit → validation plan → build gate → test decomposition → test execution → remediation → report synthesis).
  Use when validating Android-to-KMP migration output after migration report indicates ready_for_validation.
  Do NOT use for generic KMP project testing, KMP-only feature development, or non-migration refactors.
version: "0.1"
kind: team-skill
roles:
  - id: workspace-state-keeper
    purpose: Maintain validation workflow state, track node status, detect stale inputs, identify next safe operation
    skills: []
    tools: []
  - id: input-contract-validator
    purpose: Verify migration scenario, normalize paths, confirm KMP/Android evidence, generate validation brief
    skills: []
    tools: [git]
  - id: fidelity-auditor
    purpose: Compare Android vs KMP across UI/logic/data flow/control flow, assess test trustworthiness
    skills: [android-project-analyst]
    tools: [git]
  - id: validation-planner
    purpose: Discover KMP structure, resolve build/test entry points, map validation scope to modules
    skills: []
    tools: [gradle]
  - id: build-gate-keeper
    purpose: Execute build command, capture logs, classify failures, determine build/preview gate status
    skills: []
    tools: [gradle, java]
  - id: test-decomposer
    purpose: Decompose validation requirements into atomic test cases with preconditions and expected results
    skills: []
    tools: []
  - id: test-executor
    purpose: Execute atomic test cases, capture evidence, classify pass/fail/skip, create minimal tests if needed
    skills: []
    tools: [gradle, kotlin]
  - id: remediator
    purpose: Apply targeted fixes for confirmed failures, preserve architecture/API contracts, identify rerun needs
    skills: []
    tools: [git]
  - id: report-synthesizer
    purpose: Synthesize final validation report from all node outputs, determine final pass/fail/blocked status
    skills: []
    tools: []
---

# KMP Test Validator Team

A 9-role specialization pipeline that validates Android-to-KMP migration output with enforced quality gates. The team solves the single-agent failure mode where stages are skipped, boundaries blurred, or workspace state refresh omitted — each stage has a strict handoff contract and explicit pass/fail criteria.

## Incremental Feature Tree Validation Scope

If `source_analysis/feature_scope_selection.json` exists, validation must use it as the scope boundary. The validator must confirm that every selected leaf feature is either implemented and validated, or explicitly blocked with source-backed evidence.

Validation must cover selected-scope completeness:

- UI rendering and data-binding completeness for every selected leaf that has source-backed UI/data evidence.
- Navigation, state, resource, API/data, and error behavior reachable from the selected subtree.
- No unrelated sibling feature is required to pass, except shared dependencies needed by the selected scope.
- Final reports must fail/block when an earlier migration report lists a selected-scope gap as remaining work but no remediation or accepted blocker exists.

## Workflow

0. **Pre-flight: check dependencies** — read [dependencies.yaml](dependencies.yaml) and verify.
   Report missing items: `required: true` = likely fails without it; `required: false` = degraded but functional. **User decides** whether to proceed.
   The team can run on inline-persona-only mode if all skills are missing.

1. **Initialize workspace state** — workspace-state-keeper creates initial state file with all nodes in `pending` status. See [workflow.md](workflow.md) Step 1.

2. **Validate input contract** — input-contract-validator verifies migration scenario, normalizes paths, generates validation brief. If `BLOCKED`, halt and report. See [workflow.md](workflow.md) Step 2.

3. **Audit fidelity** — fidelity-auditor compares Android vs KMP across 4 dimensions (UI, logic, data flow, control flow). See [workflow.md](workflow.md) Step 3.

4. **Plan validation** — validation-planner discovers KMP structure, resolves entry points, maps scope. See [workflow.md](workflow.md) Step 4.

5. **Run build gate** — build-gate-keeper executes build, classifies failures. If `FAIL`, route to remediator. Do NOT proceed to tests until gate passes. See [workflow.md](workflow.md) Step 5.

6. **Decompose test cases** — test-decomposer breaks requirements into atomic cases. See [workflow.md](workflow.md) Step 6.

7. **Execute tests** — test-executor runs cases, captures evidence. If failures, route to remediator. See [workflow.md](workflow.md) Step 7.

8. **Remediate (conditional)** — remediator applies fixes, identifies rerun needs. Loop back to affected gate. Max 3 loops. See [workflow.md](workflow.md) Step 8 and [bind.md](bind.md) § Remediation loop limits.

9. **Refresh workspace state** — workspace-state-keeper updates state with all completions, detects stale inputs. See [workflow.md](workflow.md) Step 9.

10. **Synthesize final report** — report-synthesizer produces final validation report with all evidence. See [workflow.md](workflow.md) Step 10.

## Roles

| id | Purpose | When dispatched | Input | Key dependencies | Role file |
|---|---|---|---|---|---|
| workspace-state-keeper | Maintain workflow state | Every run (init + refresh) | Validation request, node reports | — | [roles/workspace-state-keeper.md](roles/workspace-state-keeper.md) |
| input-contract-validator | Verify migration scenario | After workspace init | User request, paths | git | [roles/input-contract-validator.md](roles/input-contract-validator.md) |
| fidelity-auditor | Compare Android vs KMP | After input contract | Android source, KMP target, SPEC | android-project-analyst, git | [roles/fidelity-auditor.md](roles/fidelity-auditor.md) |
| validation-planner | Discover KMP structure | After fidelity audit | KMP target, validation brief | gradle | [roles/validation-planner.md](roles/validation-planner.md) |
| build-gate-keeper | Execute build gate | After validation plan | KMP target, build command | gradle, java | [roles/build-gate-keeper.md](roles/build-gate-keeper.md) |
| test-decomposer | Decompose test cases | After build gate passes | Validation brief, migration report | — | [roles/test-decomposer.md](roles/test-decomposer.md) |
| test-executor | Execute tests | After test decomposition | Test cases, test command | gradle, kotlin | [roles/test-executor.md](roles/test-executor.md) |
| remediator | Apply fixes | On build/test failure | Test results, fidelity audit | git | [roles/remediator.md](roles/remediator.md) |
| report-synthesizer | Synthesize final report | After workspace refresh | All node outputs | — | [roles/report-synthesizer.md](roles/report-synthesizer.md) |

> Before dispatching each teammate, read the corresponding role file and extract the
> `## Inline Persona for Teammate` section — paste it directly into the dispatch prompt.
> Most adopting agents do NOT auto-load role files for teammates.

## Files

| File | What it contains | When to read |
|---|---|---|
| [workflow.md](workflow.md) | Mermaid diagram, step-by-step protocol, integration rules, Final Report format | Before first dispatch — the complete playbook |
| [bind.md](bind.md) | Resource limits, behavioral constraints, failure handling and degraded modes | When hitting limits, handling failures, or needing degraded-mode rules |
| [roles/*.md](roles/) | Per-role identity, success criteria, output schema, Inline Persona for Teammate | Before dispatching each teammate — extract Inline Persona |
| [dependencies.yaml](dependencies.yaml) | External skills and tools required to run | **Startup** — verify deps, report missing items, user decides go/no-go |
