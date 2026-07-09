---
name: android-project-analyst-team
description: |
  7-role parallel+sequential analysis team for Legacy Android projects (UI + Architecture + Ecosystem + API + Resource + DataFlow + Logic analysts).
  Use when analyzing a Legacy Android codebase for understanding, migration planning, or architecture assessment.
  Do NOT use for non-Android projects or single-aspect analysis (use single-agent skills instead).
version: "0.1"
kind: team-skill
roles:
  - id: ui-analyst
    purpose: Inventory screens, map UI technology, document navigation patterns
    skills: []
    tools: ["grep", "find"]
  - id: architecture-analyst
    purpose: Detect architecture patterns, document layering, identify structural risks
    skills: []
    tools: ["grep", "find"]
  - id: ecosystem-analyst
    purpose: Catalog Gradle config, SDK versions, dependencies, DI, persistence
    skills: []
    tools: ["gradle", "grep", "find"]
  - id: api-analyst
    purpose: Catalog network APIs, data sources, service contracts, auth mechanisms
    skills: []
    tools: ["grep", "find"]
  - id: resource-analyst
    purpose: Analyze image/icon/media resources, usage locations, migration implications
    skills: []
    tools: ["grep", "find"]
  - id: dataflow-analyst
    purpose: Trace data sources, repositories, reactive streams, state propagation
    skills: []
    tools: ["grep", "find"]
  - id: logic-analyst
    purpose: Analyze business logic, control flow, state management, lifecycle behavior
    skills: []
    tools: ["grep", "find"]
---

# Android Project Analyst Team

A 7-role analysis team for comprehensive Legacy Android project understanding. Produces a complete SPEC package (prd.md, design.md, verification.md, plan.md) suitable for migration planning.

**Pattern**: Mixed (B+C) — Phase 1 runs 4 foundation analysts in parallel for wall-clock speedup; Phases 2-4 run sequentially with quality gates for enforced discipline.

**Value over single-agent**: Single-agent serial execution cannot utilize parallel speedup and tends to blur phase boundaries, skipping verification steps. This team enforces quality gates at each phase transition and produces comprehensive, cross-verified analysis.

## Incremental Feature Tree Input

If `source_analysis/feature_scope_selection.json` is present, use it as the authoritative analysis scope. The selected subtree may contain multiple levels and multiple feature dimensions; any node without `children` is a leaf feature. Analysts must map selected leaves to concrete source evidence using `raw_identifier`, `source_file`/`source_files`, `source_section`, routes, screens, layouts, ViewModels, repositories, resources, and tests.

The final SPEC must include:

- Selected tree path and selection mode.
- Expanded leaf feature list.
- Source file inventory for selected leaves.
- In-scope, out-of-scope, and required-supporting dependencies.
- UI/page entry points and the data/state/resource contracts needed by the selected scope.

## Workflow

0. **Pre-flight: check dependencies** — read [dependencies.yaml](dependencies.yaml) and verify.
   Report missing items: `required: true` = likely fails without it; `required: false` = degraded but functional. **User decides** whether to proceed.

1. **Phase 1: Parallel Foundation Analysis** — Leader dispatches 4 analysts in parallel:
   - `ui-analyst`: Screen inventory, UI technology mapping, navigation architecture
   - `architecture-analyst`: Pattern detection, module layering, dependency boundaries
   - `ecosystem-analyst`: Gradle config, SDK versions, dependencies, DI, persistence
   - `api-analyst`: Network APIs, data sources, service contracts, auth
   Quality gate: All 4 outputs present with `Verdict: COMPLETE` or `PARTIAL`. See [workflow.md](workflow.md) Step 1.

2. **Phase 2: Resource Analysis** — Leader dispatches `resource-analyst` using Phase 1 outputs.
   Quality gate: Output present with `Verdict: COMPLETE` or `PARTIAL`. See [workflow.md](workflow.md) Step 2.

3. **Phase 3: Data Flow Analysis** — Leader dispatches `dataflow-analyst` using Phase 1 outputs.
   Quality gate: Output present with `Verdict: COMPLETE` or `PARTIAL`. See [workflow.md](workflow.md) Step 3.

4. **Phase 4: Logic Analysis** — Leader dispatches `logic-analyst` using all prior outputs.
   Quality gate: Output present with `Verdict: COMPLETE` or `PARTIAL`. See [workflow.md](workflow.md) Step 4.

5. **Final: Integrate to SPEC** — Leader synthesizes all node outputs into SPEC package (prd.md, design.md, verification.md, plan.md). See [workflow.md](workflow.md) Step 5.

## Roles

| id | Purpose | When dispatched | Input | Key dependencies | Role file |
|---|---|---|---|---|---|
| ui-analyst | Inventory screens, map UI tech, document navigation | Phase 1 (parallel) | project_path, output_dir | grep, find | [roles/ui-analyst.md](roles/ui-analyst.md) |
| architecture-analyst | Detect patterns, document layering, identify risks | Phase 1 (parallel) | project_path, output_dir | grep, find | [roles/architecture-analyst.md](roles/architecture-analyst.md) |
| ecosystem-analyst | Catalog Gradle, SDK, dependencies, DI, persistence | Phase 1 (parallel) | project_path, output_dir | gradle, grep, find | [roles/ecosystem-analyst.md](roles/ecosystem-analyst.md) |
| api-analyst | Catalog APIs, data sources, service contracts, auth | Phase 1 (parallel) | project_path, output_dir | grep, find | [roles/api-analyst.md](roles/api-analyst.md) |
| resource-analyst | Analyze resources, usage locations, migration implications | Phase 2 (sequential) | Phase 1 outputs | grep, find | [roles/resource-analyst.md](roles/resource-analyst.md) |
| dataflow-analyst | Trace data flow, repositories, reactive streams | Phase 3 (sequential) | Phase 1 outputs | grep, find | [roles/dataflow-analyst.md](roles/dataflow-analyst.md) |
| logic-analyst | Analyze business logic, control flow, lifecycle | Phase 4 (sequential) | All prior outputs | grep, find | [roles/logic-analyst.md](roles/logic-analyst.md) |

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
