# Workflow: KMP Post-Migration Validation Pipeline

## Overview

```mermaid
graph TD
  A[Leader: Pre-flight] --> B[workspace-state-keeper: Init]
  B --> C[input-contract-validator]
  C --> D{Valid Migration?}
  D -- No --> E[BLOCKED: Report Missing Evidence]
  D -- Yes --> F[fidelity-auditor]
  F --> G[validation-planner]
  G --> H[build-gate-keeper]
  H --> I{Build Gate Pass?}
  I -- No --> J[remediator: Fix Build]
  J --> H
  I -- Yes --> K[test-decomposer]
  K --> L[test-executor]
  L --> M{Tests Pass?}
  M -- No --> N[remediator: Fix Tests]
  N --> L
  M -- Yes --> O[workspace-state-keeper: Refresh]
  O --> P[report-synthesizer]
  P --> Q[Final Validation Report]
```

This is a **C-pattern (Specialization Pipeline)** team. Each stage has a strict handoff contract with quality gates. The value of the team is enforced discipline — a single agent tends to skip gates, blur stage boundaries, or skip workspace state refresh.

## Detailed Steps

### Step 0 — Pre-flight: dependency check

- **Executor**: Leader
- **Input**: [dependencies.yaml](dependencies.yaml)
- **Action**: verify each `skills[]` and `tools[]` entry is available
- **Output**: pre-flight report to user
- **Quality gate**: user decides go/no-go on missing items (Agent does NOT auto-decide)

### Step 1 — Initialize workspace state

- **Executor**: workspace-state-keeper
- **Input**: validation request, output directory
- **Action**: Initialize validation workspace state file with all nodes in `pending` status
- **Output**: `validation_workspace_state.json` with initial state
- **Serial**: first node in pipeline
- **Quality gate**: state file exists and contains all 9 nodes with valid status enum

### Step 2 — Validate input contract

- **Executor**: input-contract-validator
- **Input**: user request, android_source_path, kmp_target_path, migration_report_path
- **Action**: Verify this is a valid Android-to-KMP migration scenario; normalize paths; generate validation brief
- **Output**: `validation_input_contract.json` + `validation_brief.md`
- **Serial**: after workspace-state-keeper
- **Quality gate**: Verdict in {VALID_MIGRATION, BLOCKED_MISSING_EVIDENCE, BLOCKED_NOT_MIGRATION}. If BLOCKED, halt pipeline and report to user.

### Step 3 — Audit Android/KMP fidelity

- **Executor**: fidelity-auditor
- **Input**: android_source, kmp_target, migration_spec, changed_files
- **Action**: Compare Android source/SPEC against migrated KMP across UI, logic, data flow, control flow
- **Output**: `android_kmp_fidelity_audit.json` + `android_kmp_fidelity_audit.md`
- **Serial**: after input-contract-validator
- **Quality gate**: All 4 dimensions classified (match/partial/missing/different). Blockers explicitly listed. Test trustworthiness assessed.

### Step 4 — Plan validation

- **Executor**: validation-planner
- **Input**: kmp_target, validation_brief, user_commands
- **Action**: Discover KMP structure, resolve build/test entry points, map validation scope
- **Output**: `kmp_validation_plan.json` + `kmp_validation_plan.md`
- **Serial**: after fidelity-auditor
- **Quality gate**: Verdict in {PLAN_READY, BLOCKED_NO_ENTRY_POINTS, BLOCKED_INVALID_STRUCTURE}. If BLOCKED, halt and report.

### Step 5 — Run build/preview gate

- **Executor**: build-gate-keeper
- **Input**: kmp_target, build_command, validation_plan
- **Action**: Execute build command; capture logs; classify failures; determine gate status
- **Output**: `build_preview_gate.json` + `build_preview_gate.md` + log files
- **Serial**: after validation-planner
- **Quality gate**: Verdict in {GATE_PASS, GATE_FAIL, GATE_BLOCKED}. If FAIL, route to remediator. Do NOT proceed to test execution until gate passes.

### Step 6 — Decompose test cases

- **Executor**: test-decomposer
- **Input**: validation_brief, migration_report, fidelity_audit, validation_plan
- **Action**: Parse validation requirements; decompose into atomic test cases; determine execution channels
- **Output**: `test_case_inventory.json` + `test_case_inventory.md`
- **Serial**: after build-gate-keeper passes
- **Quality gate**: Verdict in {DECOMPOSITION_COMPLETE, BLOCKED_CONFLICTS, BLOCKED_NO_REQUIREMENTS}. Each case has exactly one behavior.

### Step 7 — Execute tests

- **Executor**: test-executor
- **Input**: test_cases, test_command, kmp_target, build_gate_status
- **Action**: Execute atomic test cases; capture evidence; classify pass/fail/skip
- **Output**: `test_execution_results.json` + `test_execution_report.md` + log files + new test files
- **Serial**: after test-decomposer
- **Quality gate**: Verdict in {EXECUTION_COMPLETE, EXECUTION_PARTIAL, EXECUTION_BLOCKED}. All cases have status in {PASS, FAIL, SKIP}.

### Step 8 — Remediate failures (conditional loop)

- **Executor**: remediator
- **Input**: test_execution_results, fidelity_audit, kmp_target, allowed_files
- **Action**: Apply targeted fixes for confirmed failures; identify rerun requirements
- **Output**: `validation_remediation.json` + `validation_remediation.md` + changed files
- **Serial**: triggered by build-gate FAIL or test-execution FAIL
- **Quality gate**: Verdict in {FIXES_APPLIED, NO_FIX_NEEDED, FIX_BLOCKED}. If FIXES_APPLIED, route back to affected gate (Step 5 or Step 7). Max 3 remediation loops; on 4th failure, escalate to user.

### Step 9 — Refresh workspace state

- **Executor**: workspace-state-keeper
- **Input**: all node completion reports, artifact timestamps
- **Action**: Update workspace state with all node completions; detect stale inputs; identify next safe operation
- **Output**: updated `validation_workspace_state.json` + `validation_workspace_state.md`
- **Serial**: after all validation nodes complete
- **Quality gate**: All nodes have status in {completed, failed, blocked}. Stale inputs detected. Next safe operation identified.

### Step 10 — Synthesize final report

- **Executor**: report-synthesizer
- **Input**: fidelity_audit, build_gate, test_execution, remediation, workspace_state
- **Action**: Synthesize final validation report with all evidence; determine final status
- **Output**: `kmp_validation_report.json` + `kmp_validation_report.md`
- **Serial**: final node
- **Quality gate**: Final status in {PASSED, FAILED, BLOCKED}. All sections present. Evidence references valid.

#### Final Report Format

```markdown
# KMP Validation Report

## Summary
[1-3 sentence overview of validation outcome]

## Validation Scope
- Android Source: [path]
- KMP Target: [path]
- Changed Files: [count] files
- Validation Date: [timestamp]

## Fidelity Audit Results
- UI: [status] — [findings summary]
- Logic: [status] — [findings summary]
- Data Flow: [status] — [findings summary]
- Control Flow: [status] — [findings summary]

## Build/Preview Gate Results
- Build: [PASS/FAIL] — [details]
- Preview: [PASS/FAIL/SKIPPED] — [details]

## Test Execution Results
- Total: [count] | Passed: [count] | Failed: [count] | Skipped: [count]
- Pass Rate: [percentage]

## Remediation Applied
- Fixes: [count] fixes applied
- Reruns: [count] reruns required, [count] passed

## Blockers
- [blocker description] — source: [node-id]

## Final Status
- **VERDICT**: [PASSED / FAILED / BLOCKED]
- **Justification**: [why this verdict]

## Evidence References
- Fidelity Audit: [path]
- Build Gate: [path]
- Test Execution: [path]
- Remediation: [path]
- Workspace State: [path]
```

## Acceptance Criteria

- All 9 roles returned outputs matching their `## Output Schema` (no malformed responses).
- All quality gates passed or explicit kick-back recorded.
- Workspace state refreshed after every node group.
- Final Report contains all mandatory sections.
- All blockers reported with their source nodes.
- Remediation loop did not exceed 3 iterations.
- Evidence references in Final Report point to valid artifact files.
