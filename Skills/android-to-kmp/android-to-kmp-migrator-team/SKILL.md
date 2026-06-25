---
name: android-to-kmp-migrator-team
description: |
  10-role pipeline for Android-to-KMP migration with quality gates and review/fix loops.
  Use when migrating a Legacy Android codebase to Kotlin Multiplatform.
  Do NOT use for single-module migrations or non-Android projects.
version: "0.1"
kind: team-skill
roles:
  - id: workspace-state-manager
    purpose: Maintain migration workspace state, track node statuses, changed-file ownership, and next actions
    skills: []
    tools: [git, jq]
  - id: spec-reviewer
    purpose: Cross-check Legacy Android SPEC against source for missing coverage, contradictions, and blockers
    skills: [android-project-analyst]
    tools: [rg]
  - id: target-analyst
    purpose: Analyze target KMP project structure, detect existing modules, capture reuse inventory
    skills: []
    tools: [gradle]
  - id: migration-aligner
    purpose: Map Legacy elements to target, produce ordered implementation tasks with dependencies
    skills: [android-project-analyst]
    tools: []
  - id: dependency-resolver
    purpose: Map capabilities to dependencies, enforce minimal-change gate, justify build changes
    skills: []
    tools: [gradle]
  - id: preparation-coordinator
    purpose: Coordinate parallel execution of theme, resource, navigation, platform API, and state model migration
    skills: []
    tools: []
  - id: ui-implementer
    purpose: Implement UI layouts, components, visual states, and expose binding surfaces for logic
    skills: []
    tools: []
  - id: logic-implementer
    purpose: Implement state holders, data flow, API integration, navigation effects, and business logic
    skills: []
    tools: []
  - id: review-fixer
    purpose: Review migration slices for compliance, apply fixes, and require re-review until passing
    skills: []
    tools: []
  - id: validation-gate
    purpose: Run source-set, API parity, UI fidelity, and build validations; route failures to responsible nodes
    skills: []
    tools: [gradle]
  - id: completion-checker
    purpose: Verify all PRD/DESIGN/PLAN requirements met, check for incomplete markers and platform boundaries
    skills: []
    tools: [rg]
  - id: report-generator
    purpose: Synthesize final migration report with source-to-target mapping, coverage, limitations, and manual steps
    skills: []
    tools: []
---

# Android to KMP Migration Team

This Teamskill implements a **C+B pattern** (Specialization Pipeline + Parallel Decomposition) for migrating Legacy Android codebases to Kotlin Multiplatform. The pipeline solves the failure mode where a single agent skips review/fix loops, blurs stage boundaries, and cannot enforce quality gates across a complex multi-stage migration.

## Incremental Feature Tree Scope

If `source_analysis/feature_scope_selection.json` is present, treat it as the scope boundary for the migration. The migrator must consume the selected path, expanded leaf features, source files, raw identifiers, and source sections from that file before changing code.

Rules:

- Implement only the selected leaves and the minimum shared contracts required for build/runtime correctness.
- Do not broaden scope to sibling pages or unrelated feature dimensions unless a selected leaf depends on a shared contract.
- Do not treat source-backed parsed fields as fake data. If a field exists in source evidence, it must be wired through analysis, state, UI binding, and validation when it is part of the selected feature.
- Report unresolved feature-tree leaves as blockers with exact missing source evidence instead of silently skipping them.
- Include the selected feature tree path and covered leaf count in the migration report.

## Reference KMP Blueprint

If `.a2c/kmp-migration/nodes/preflight/reference_kmp_blueprint.json` or `.a2c/kmp-migration/nodes/preflight/reference_kmp_blueprint.md` exists, it is a required Phase 2 input. Treat the Android source as the behavior ground truth and the paired KMP/CMP reference project as the preferred ground truth for KMP expression.

The migrator must use the blueprint to decide:

- `commonMain` placement for shared UI, state holders, repositories/use cases, parsers, DTOs, serialization, resources, and common tests.
- Platform source-set boundaries for `androidMain`, `iosMain`, and required additional targets such as `ohosMain`.
- Dependency strategy by source set, including HTTP engines, DI, persistence, Compose resources, and test libraries.
- Which reference tests or equivalent tests should be ported or recreated.
- Which target-specific actuals/adapters are required for targets absent from the reference, especially `ohosArm64`.

Rules:

- `target-analyst` must cite the blueprint when describing reusable target structure and source-set gaps.
- `migration-aligner` must map every in-scope reference behavior to `implemented`, `reused_existing`, `platform_adapter`, `blocked`, `out_of_scope`, or `accepted_difference` before implementation.
- `dependency-resolver` must compare the reference dependency strategy with the required target matrix. For targets not supported by the reference, it must produce an adapter/dependency/blocker decision before implementation.
- `ui-implementer` and `logic-implementer` must follow the blueprint for shared/platform placement unless they record a source-backed divergence.
- `review-fixer`, `validation-gate`, and `completion-checker` must fail core behavior that is replaced by an unavailable stub without a concrete blocker and user-visible impact.
- The migration report must include a `Reference KMP Alignment` section with blueprint path, matched reference decisions, divergences, and target-specific gaps.

## Workflow

0. **Pre-flight: check dependencies** — read [dependencies.yaml](dependencies.yaml) and verify.
   Report missing items: `required: true` = likely fails without it; `required: false` = degraded but functional. **User decides** whether to proceed.
   The team can run on inline-persona-only mode if all skills are missing.

1. **Initialize workspace state** — workspace-state-manager initializes migration workspace, tracks node statuses and changed-file ownership. See [workflow.md](workflow.md) Step 1.

2. **Review SPEC delta** — spec-reviewer cross-checks Legacy Android SPEC against source for gaps, contradictions, blockers. Gate: BLOCKED verdict halts migration. See [workflow.md](workflow.md) Step 2.

3. **Analyze target project** — target-analyst analyzes KMP target, detects existing modules, captures reuse inventory. Gate: INVALID_TARGET halts migration. See [workflow.md](workflow.md) Step 3.

4. **Align migration** — migration-aligner maps Legacy elements and reference KMP blueprint entries to target, produces ordered implementation tasks. See [workflow.md](workflow.md) Step 4.

5. **Resolve dependencies** — dependency-resolver maps capabilities to dependencies, compares the reference KMP dependency/source-set strategy, enforces minimal-change gate, and decides required target adapters/blockers. Gate: NEEDS_JUSTIFICATION requires user input. See [workflow.md](workflow.md) Step 5.

6. **Prepare migration foundation (parallel)** — preparation-coordinator runs 5 parallel tasks: theme mapping, resource migration, navigation migration, platform API replacement, state model mapping. See [workflow.md](workflow.md) Step 6.

7. **Implement UI** — ui-implementer implements UI layouts, components, binding surfaces. Followed by review-fixer loop (max 3 iterations). See [workflow.md](workflow.md) Steps 7-8.

8. **Implement logic** — logic-implementer implements state holders, data flow, API integration, business logic. Followed by review-fixer loop (max 3 iterations). See [workflow.md](workflow.md) Steps 9-10.

9. **Run validation gate** — validation-gate runs 4 validations: source-set placement, API contract parity, UI render fidelity, incremental build. Failures routed to responsible nodes. See [workflow.md](workflow.md) Step 11.

10. **Check completion** — completion-checker verifies all PRD/DESIGN/PLAN requirements met. Gaps trigger rerun of responsible nodes. See [workflow.md](workflow.md) Step 12.

11. **Generate migration report** — report-generator synthesizes final report with source-to-target mapping, coverage, limitations, manual steps. See [workflow.md](workflow.md) Steps 13-14.

## Roles

| id | Purpose | When dispatched | Input | Key dependencies | Role file |
|---|---|---|---|---|---|
| workspace-state-manager | Maintain workspace state | Every run (Step 1) | Project paths, scope | git, jq | [roles/workspace-state-manager.md](roles/workspace-state-manager.md) |
| spec-reviewer | Review SPEC delta | Every run (Step 2) | Legacy project, SPEC paths | android-project-analyst, rg | [roles/spec-reviewer.md](roles/spec-reviewer.md) |
| target-analyst | Analyze target KMP | Every run (Step 3) | KMP target path, scope | gradle | [roles/target-analyst.md](roles/target-analyst.md) |
| migration-aligner | Align migration | Every run (Step 4) | SPEC review, target understanding | android-project-analyst | [roles/migration-aligner.md](roles/migration-aligner.md) |
| dependency-resolver | Resolve dependencies | Every run (Step 5) | Alignment, target understanding, HarmonyOS KMP foundation library knowledge base when relevant | gradle | [roles/dependency-resolver.md](roles/dependency-resolver.md) |
| preparation-coordinator | Coordinate preparation | Every run (Step 6) | Alignment, dependency resolution | - | [roles/preparation-coordinator.md](roles/preparation-coordinator.md) |
| ui-implementer | Implement UI | Every run (Step 7) | Preparation results, alignment | - | [roles/ui-implementer.md](roles/ui-implementer.md) |
| logic-implementer | Implement logic | After UI passes (Step 9) | UI result, preparation results | - | [roles/logic-implementer.md](roles/logic-implementer.md) |
| review-fixer | Review and fix | After each implementation | Implementation output, scope | - | [roles/review-fixer.md](roles/review-fixer.md) |
| validation-gate | Run validations | After logic passes (Step 11) | All implementation outputs | gradle | [roles/validation-gate.md](roles/validation-gate.md) |
| completion-checker | Check completion | After validations pass (Step 12) | All node outputs, PRD/DESIGN/PLAN | rg | [roles/completion-checker.md](roles/completion-checker.md) |
| report-generator | Generate report | After completion passes (Step 13) | All verified outputs | - | [roles/report-generator.md](roles/report-generator.md) |

> Before dispatching each teammate, read the corresponding role file and extract the
> `## Inline Persona for Teammate` section — paste it directly into the dispatch prompt.
> Most adopting agents do NOT auto-load role files for teammates.

## Files

| File | What it contains | When to read |
|---|---|---|
| [workflow.md](workflow.md) | Mermaid diagram, step-by-step protocol, integration rules, Final Report format | Before first dispatch — the complete playbook |
| [bind.md](bind.md) | Resource limits, behavioral constraints, failure handling and degraded modes | When hitting limits, handling failures, or needing degraded-mode rules |
| [roles/*.md](roles/) | Per-role identity, success criteria, output schema, Inline Persona for Teammate | Before dispatching each teammate — extract Inline Persona |
| [references/harmonyos-kmp-foundation-libraries.md](references/harmonyos-kmp-foundation-libraries.md) | HarmonyOS/OpenHarmony-capable KMP foundation library version knowledge base: capabilities, Gradle coordinates, versions, and Maven repositories | Step 5 dependency resolution when target includes HarmonyOS/OpenHarmony |
| [dependencies.yaml](dependencies.yaml) | External skills and tools required to run | **Startup** — verify deps, report missing items, user decides go/no-go |
