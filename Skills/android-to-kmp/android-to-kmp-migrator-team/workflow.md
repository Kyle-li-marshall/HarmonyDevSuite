# Workflow: Android to KMP Migration Pipeline

## Overview

```mermaid
graph TD
  subgraph Init["初始化阶段"]
    A[Leader: Pre-flight] --> B[workspace-state-manager]
    B --> C[spec-reviewer]
  end
  
  subgraph Analysis["分析阶段"]
    C --> D[target-analyst]
    D --> E[migration-aligner]
    E --> F[dependency-resolver]
  end
  
  subgraph Preparation["准备阶段 (并行)"]
    F --> G[preparation-coordinator]
  end
  
  subgraph Implementation["实现阶段"]
    G --> H[ui-implementer]
    H --> I{UI Review}
    I -- Pass --> J[logic-implementer]
    I -- Fix --> K[review-fixer]
    K --> I
    J --> L{Logic Review}
    L -- Pass --> M[validation-gate]
    L -- Fix --> N[review-fixer]
    N --> L
  end
  
  subgraph Completion["完成阶段"]
    M --> O{All Validations Pass?}
    O -- No --> P[Route to responsible node]
    P --> Implementation
    O -- Yes --> Q[completion-checker]
    Q --> R{All Requirements Met?}
    R -- No --> S[Rerun responsible nodes]
    S --> Implementation
    R -- Yes --> T[report-generator]
  end
  
  T --> U[Final Migration Report]
```

This workflow implements a **C+B pattern** (Specialization Pipeline + Parallel Decomposition):
- **C-pattern**: Sequential stages with quality gates between each stage
- **B-pattern**: Parallel execution within the preparation stage (theme, resources, navigation, platform API, state model)

## Detailed Steps

### Step 0 — Pre-flight: dependency check

- **Executor**: Leader
- **Input**: [dependencies.yaml](dependencies.yaml)
- **Action**: verify each `skills[]` and `tools[]` entry is available; verify target KMP project exists
- **Output**: pre-flight report to user
- **Quality gate**: user decides go/no-go on missing items (Agent does NOT auto-decide)

### Step 1 — Initialize workspace state

- **Executor**: workspace-state-manager
- **Input**: kmp_target_project_path, legacy_android_project_path, migration_scope
- **Action**: Initialize migration workspace state, track node statuses, changed-file ownership, rerun history
- **Output**: migration_workspace_state.json, migration_workspace_state.md
- **Serial / Parallel**: Serial
- **Quality gate**: Both JSON and Markdown files present; all 10 node slots initialized

### Step 2 — Review SPEC delta

- **Executor**: spec-reviewer
- **Input**: legacy_android_project_path, prd_path, design_path, plan_path, verification_path
- **Action**: Cross-check Legacy Android SPEC against raw source for missing coverage, contradictions, blockers
- **Output**: spec_delta_review.json, spec_delta_review.md
- **Serial / Parallel**: Serial
- **Quality gate**: Verdict in {READY_FOR_MIGRATION, NEEDS_SPEC_UPDATE, BLOCKED}; if BLOCKED, halt and surface to user

### Step 3 — Analyze target project

- **Executor**: target-analyst
- **Input**: kmp_target_project_path, migration_scope, spec_dir
- **Action**: Analyze target KMP project structure, detect existing modules, capture reuse inventory
- **Output**: target_project_understanding.json, target_migration_context.md
- **Serial / Parallel**: Serial
- **Quality gate**: KMP structure validated; reuse inventory documented; Verdict in {READY_FOR_ALIGNMENT, INVALID_TARGET}

### Step 4 — Align migration

- **Executor**: migration-aligner
- **Input**: spec_delta_review, target_project_understanding, prd, design, plan
- **Action**: Map Legacy elements to target, produce ordered implementation tasks
- **Output**: migration_alignment.json, migration_implementation_map.md
- **Serial / Parallel**: Serial
- **Quality gate**: All Legacy screens/state/APIs/resources/navigation mapped; implementation order defined

### Step 5 — Resolve dependencies

- **Executor**: dependency-resolver
- **Input**: migration_alignment, target_project_understanding, [references/harmonyos-kmp-foundation-libraries.md](references/harmonyos-kmp-foundation-libraries.md) and [references/foundation-api-knowledge/index.json](references/foundation-api-knowledge/index.json) when HarmonyOS/OpenHarmony target is present
- **Action**: Inventory source Gradle dependencies and imports, map Android-only libraries to HarmonyOS-capable KMP foundation coordinates or explicit adapters/blockers, match selected coordinates against the fixed API knowledge base, enforce minimal-change gate, justify build changes
- **Output**: dependency_resolution.json, dependency_resolution_report.md
- **Serial / Parallel**: Serial
- **Quality gate**: Minimal-change gate PASSED; every in-scope Android-only dependency has a `reuse_existing`, `replace_with_foundation_library`, `wrap_with_expect_actual`, `out_of_scope`, or `blocked` decision; selected foundation coordinates have fixed API knowledge or an `api_knowledge_missing` blocker; no final stub/fixture is approved when a production-capable foundation library exists without a concrete blocker; all build changes justified; Verdict in {READY_FOR_IMPLEMENTATION, NEEDS_JUSTIFICATION}

### Step 6 — Prepare migration foundation (parallel)

- **Executor**: preparation-coordinator
- **Input**: migration_alignment, dependency_resolution, target_project_understanding
- **Action**: Execute 5 parallel preparation tasks: theme mapping, resource migration, navigation migration, platform API replacement, state model mapping
- **Output**: theme_design_system_mapping.*, resource_migration.*, navigation_migration.*, platform_api_replacement.*, state_model_mapping.*
- **Serial / Parallel**: Parallel (5 sub-tasks)
- **Quality gate**: All 5 preparation tasks complete; no gaps blocking implementation; Verdict in {READY_FOR_IMPLEMENTATION, NEEDS_PREPARATION_FIX}

### Step 7 — Implement Thin Logic + UI

- **Executor**: ui-implementer + logic-implementer
- **Input**: preparation results, migration_alignment, dependency_resolution
- **Action**: Define screen state/events/navigation params/minimal render models; implement UI layouts/components/visual states together with fixture-backed state holder or mock repository so UI renders from state, not hardcoded literals
- **Output**: thin_ui_logic_contract.json, ui_impl_result.json, ui_implementation_notes.md, thin_logic_impl_notes.md, changed UI/state files
- **Serial / Parallel**: Serial
- **Quality gate**: UI renders from state contract; fixture logic is clearly marked; all binding surfaces exposed; Verdict in {READY_FOR_COMPILE_GATE, NEEDS_UI_FIX, BLOCKED}

### Step 8 — Early compile and review thin slice

- **Executor**: validation-gate + review-fixer
- **Input**: thin_ui_logic_contract, ui_impl_result, changed_files, migration_scope
- **Action**: Run narrow source-set/module compile check; review thin UI+logic slice for contract compliance, source parity, target conventions; apply fixes if needed
- **Output**: thin_slice_compile_check.*, module_node_migration_review.*, module_node_migration_fix.* (if needed)
- **Serial / Parallel**: Serial
- **Quality gate**: Compile passes and review verdict in {PASSED, NEEDS_FIX}; if NEEDS_FIX, apply fixes and re-review (max 3 iterations)

### Step 9 — Optional screenshot UI alignment

- **Executor**: ui-implementer + validation-gate
- **Input**: thin_ui_logic_contract, Android reference screenshots when supplied, KMP render path
- **Action**: If reference screenshots exist, generate KMP screenshots, run deterministic score and semantic visual inspection, apply focused UI fixes, and rerun up to 3 loops. If screenshots are absent, record skip status.
- **Output**: visual_alignment_status.json, score reports/heatmaps/side-by-side images when available, visual fix notes
- **Serial / Parallel**: Serial
- **Quality gate**: Verdict in {PASSED, SKIPPED_NO_REFERENCE_SCREENSHOT, NEEDS_UI_FIX, BLOCKED}

### Step 10 — Fill full logic

- **Executor**: logic-implementer + review-fixer
- **Input**: thin_ui_logic_contract, visual_alignment_status, preparation results, migration_alignment
- **Action**: Replace fixture/mock repositories with source-backed state holders, data flow, API/cache/persistence/platform adapters, navigation effects, and business logic while preserving the UI state contract. Follow dependency resolver's foundation-library plan and fixed API knowledge for Ktor, SQLDelight/Room3, DataStore/settings, Koin/Kodein, Coil3, Kermit, paging, protobuf, and tests. Review and fix if needed.
- **Output**: dataflow_logic_impl_result.json, dataflow_logic_implementation_notes.md, module_node_migration_review.*, module_node_migration_fix.* (if needed), changed logic files
- **Serial / Parallel**: Serial
- **Quality gate**: All UI binding surfaces bound; no Android-only APIs in shared; no fixture data remains unless explicitly blocked; Verdict in {READY_FOR_VALIDATION, NEEDS_LOGIC_FIX, BLOCKED}

### Step 11 — Run validation gate

- **Executor**: validation-gate
- **Input**: all implementation outputs, changed_files
- **Action**: Run validations: source-set placement, API contract parity, UI render fidelity, visual regression when screenshots exist, foundation-library compliance, incremental build
- **Output**: source_set_placement_guard.*, api_contract_parity.*, ui_render_fidelity_check.*, foundation_library_compliance.*, incremental_build_check.*
- **Serial / Parallel**: Serial
- **Quality gate**: All validations PASS; if FAIL, route to responsible node and re-run (max 3 iterations per validation)

### Step 12 — Check completion

- **Executor**: completion-checker
- **Input**: all node outputs, prd, design, plan, changed_files
- **Action**: Verify all PRD/DESIGN/PLAN requirements met; check for incomplete markers; verify platform boundaries
- **Output**: prd_completion_check.json, prd_completion_report.md
- **Serial / Parallel**: Serial
- **Quality gate**: No incomplete markers; all requirements verified; Verdict in {READY_FOR_VALIDATION, NEEDS_RERUN}

### Step 13 — Generate migration report

- **Executor**: report-generator
- **Input**: all verified node outputs, changed_files, completion_check
- **Action**: Synthesize final migration report with source-to-target mapping, coverage, limitations, manual steps
- **Output**: migration_report.json, migration_report.md
- **Serial / Parallel**: Serial
- **Quality gate**: Report contains all mandatory sections; ready_for_validation signal present

### Step 14 — Final: emit Migration Report

- **Executor**: Leader
- **Input**: migration_report
- **Action**: Present final migration report to user; invoke kmp-test-validator if ready_for_validation
- **Output**: Migration Report in the format below

#### Final Report Format

```markdown
# Android to KMP Migration Report

## Summary
<1-3 sentence overview of migration scope and outcome>

## Source-to-Target Mapping
- Screens: <count> migrated
- Components: <count> migrated
- State holders: <count> migrated
- APIs: <count> migrated
- Resources: <count> migrated
- Navigation: <count> migrated

## Coverage Summary
- PRD coverage: <percentage>%
- DESIGN coverage: <percentage>%
- PLAN coverage: <percentage>%

## Changed Files
- Total: <count> files changed
- UI: <count>
- Logic: <count>
- Resources: <count>
- Configuration: <count>

## Limitations
- [<limitation_descriptions>]

## Manual Steps Required
- [<step_descriptions>]

## Validation Status
- Source-set placement: <PASS/FAIL>
- API contract parity: <PASS/FAIL>
- UI render fidelity: <PASS/FAIL>
- Build: <PASS/FAIL>

## Next Steps
- If ready_for_validation: Run kmp-test-validator
- If limitations exist: Address manual steps before validation
```

## Acceptance Criteria

- All roles returned outputs matching their `## Output Schema` (no malformed responses).
- Final Report contains all mandatory sections (Summary, Source-to-Target Mapping, Coverage, Changed Files, Limitations, Manual Steps, Validation Status).
- All C-pattern gates passed or explicit kick-back recorded.
- All validation checks passed or failures routed to responsible nodes.
- No incomplete markers remaining in changed files.
- No Android-only APIs in shared source sets.
- Single-project invariant maintained (all migrated code in target KMP project).
