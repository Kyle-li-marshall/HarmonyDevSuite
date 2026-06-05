# Migration: android-project-analyst → android-project-analyst-team

## Source Skill

**Name**: `android-project-analyst`
**Type**: Single-agent controller support skill
**Location**: `skills/android-project-analyst/`

## Conversion Rationale

The original `android-project-analyst` skill defined 7 node skill specs that were intended to be executed by a controller agent routing to node subagents. However, in single-agent form:

1. **No parallel speedup** — A single agent executing 7 analysis nodes serially cannot utilize the natural parallelism of the foundation nodes (UI, Architecture, Ecosystem, API).
2. **Phase boundary blur** — Without explicit quality gates between phases, a single agent may skip verification steps or mix analysis from different phases.
3. **No isolation** — Node outputs may influence each other inappropriately when processed by a single agent context.

The Teamskill form addresses these by:
- **Phase 1 parallel execution** — 4 foundation analysts run concurrently, reducing wall-clock time.
- **Explicit quality gates** — Each phase transition requires a gate pass, enforcing discipline.
- **Role isolation** — Each analyst operates in an independent context, preventing cross-contamination.

## Pattern Selection

**Pattern**: Mixed (B+C)

- **B (Parallel decomposition)** — Phase 1 runs 4 foundation analysts in parallel, each covering a disjoint analysis domain.
- **C (Specialization pipeline)** — Phases 2-4 run sequentially with quality gates, ensuring proper dependency handling.

## Role Mapping

| Original Node Skill | Teamskill Role | Phase |
|---|---|---|
| UI understand | `ui-analyst` | Phase 1 (parallel) |
| Architecture pattern | `architecture-analyst` | Phase 1 (parallel) |
| Android ecosystem | `ecosystem-analyst` | Phase 1 (parallel) |
| API list | `api-analyst` | Phase 1 (parallel) |
| Resource understand | `resource-analyst` | Phase 2 (sequential) |
| Data flow | `dataflow-analyst` | Phase 3 (sequential) |
| Logic understand | `logic-analyst` | Phase 4 (sequential) |

## What Was Added

1. **Parallel execution** — Phase 1 now runs 4 analysts concurrently instead of serially.
2. **Quality gates** — Each phase transition has explicit pass/fail criteria.
3. **Role boundaries** — Each role has explicit `Forbidden` and `Mandatory` clauses preventing overlap.
4. **Inline Personas** — Each role has a complete dispatch prompt for teammate execution.
5. **Resource constraints** — `bind.md` codifies token budgets, wall-clock limits, and failure handling.
6. **Dependency declaration** — `dependencies.yaml` makes tool requirements explicit.

## What Was Preserved

1. **All 7 analysis domains** — No analysis capability was lost.
2. **SPEC output contract** — The team still produces prd.md, design.md, verification.md, plan.md.
3. **Verification expectations** — All original verification rules are enforced.
4. **Node output format** — Each role's output schema matches the original node skill's expected output.

## Delta Summary

| Aspect | Single-agent | Teamskill |
|---|---|---|
| Execution model | Serial (7 nodes) | Parallel Phase 1 + Sequential Phases 2-4 |
| Wall-clock | ~7× node time | ~4× node time (Phase 1 parallel) + 3× node time (Phases 2-4) |
| Quality gates | Implicit | Explicit at each phase transition |
| Role isolation | None (single context) | Full isolation per role |
| Failure handling | Controller discretion | Codified in bind.md |
| Resource accounting | None | Explicit in bind.md |

## Migration Date

2026-05-27
