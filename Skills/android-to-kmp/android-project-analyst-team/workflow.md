# Workflow: Legacy Android Project Analysis Pipeline

## Overview

```mermaid
graph TD
  A[Leader: Pre-flight + Context] --> B{Input scale OK?}
  B -- No --> C[Degraded Mode<br/>see bind.md]
  B -- Yes --> D[Phase 1: Parallel Foundation]
  
  D --> D1[ui-analyst]
  D --> D2[architecture-analyst]
  D --> D3[ecosystem-analyst]
  D --> D4[api-analyst]
  
  D1 --> E[Gate: Foundation Complete]
  D2 --> E
  D3 --> E
  D4 --> E
  
  E -- Pass --> F[Phase 2: Resource Analysis]
  F --> F1[resource-analyst]
  F1 --> G[Gate: Resources Complete]
  
  G -- Pass --> H[Phase 3: Data Flow Analysis]
  H --> H1[dataflow-analyst]
  H1 --> I[Gate: Data Flow Complete]
  
  I -- Pass --> J[Phase 4: Logic Analysis]
  J --> J1[logic-analyst]
  J1 --> K[Gate: Logic Complete]
  
  K -- Pass --> L[Leader: Integrate to SPEC]
  L --> M[Final Report: SPEC Package]
```

This workflow implements a **Mixed (B+C) pattern**: Phase 1 runs 4 foundation analysts in parallel (B-pattern), followed by sequential phases with quality gates (C-pattern). The value is both wall-clock speedup from parallel foundation analysis AND enforced discipline at phase boundaries.

## Detailed Steps

### Step 0 — Pre-flight: dependency check

- **Executor**: Leader
- **Input**: [dependencies.yaml](dependencies.yaml)
- **Action**: verify each `skills[]` and `tools[]` entry is available
- **Output**: pre-flight report to user
- **Quality gate**: user decides go/no-go on missing items (Agent does NOT auto-decide)

### Step 1 — Phase 1: Parallel Foundation Analysis

- **Executor**: Leader dispatches 4 teammates in parallel
- **Input**: project_path, output_dir, android_studio_context (if available)
- **Action**: 
  - Dispatch `ui-analyst` to inventory screens and UI technology
  - Dispatch `architecture-analyst` to detect patterns and layering
  - Dispatch `ecosystem-analyst` to catalog Gradle/SDK/dependencies
  - Dispatch `api-analyst` to catalog network APIs and data sources
- **Output**: 4 node artifacts under `<output_dir>/node-results/`
- **Serial / Parallel**: Parallel (4 roles)
- **Quality gate**: All 4 outputs present and non-empty; each has `Verdict: COMPLETE` or `PARTIAL`. If any is `BLOCKED`, surface to user and halt.

### Step 2 — Phase 2: Resource Analysis

- **Executor**: Leader dispatches `resource-analyst`
- **Input**: project_path, output_dir, Phase 1 outputs (ui-analyst, api-analyst, ecosystem-analyst)
- **Action**: Analyze image/icon/media resources, usage locations, online resources, migration implications
- **Output**: resource-analyst artifact under `<output_dir>/node-results/`
- **Serial / Parallel**: Serial (depends on Phase 1)
- **Quality gate**: Output present and non-empty; `Verdict: COMPLETE` or `PARTIAL`. If `BLOCKED`, surface to user and halt.

### Step 3 — Phase 3: Data Flow Analysis

- **Executor**: Leader dispatches `dataflow-analyst`
- **Input**: project_path, output_dir, Phase 1 outputs (api-analyst, architecture-analyst)
- **Action**: Trace data sources, repositories, reactive streams, cache strategies, state propagation
- **Output**: dataflow-analyst artifact under `<output_dir>/node-results/`
- **Serial / Parallel**: Serial (depends on Phase 1)
- **Quality gate**: Output present and non-empty; `Verdict: COMPLETE` or `PARTIAL`. If `BLOCKED`, surface to user and halt.

### Step 4 — Phase 4: Logic Analysis

- **Executor**: Leader dispatches `logic-analyst`
- **Input**: project_path, output_dir, all prior phase outputs
- **Action**: Analyze business logic, control flow, state management, lifecycle, user actions, side effects
- **Output**: logic-analyst artifact under `<output_dir>/node-results/`
- **Serial / Parallel**: Serial (depends on all prior phases)
- **Quality gate**: Output present and non-empty; `Verdict: COMPLETE` or `PARTIAL`. If `BLOCKED`, surface to user and halt.

### Step 5 — Final: Integrate to SPEC Package

- **Executor**: Leader
- **Input**: All node outputs from Phases 1-4
- **Action**: 
  - Synthesize node outputs into coherent SPEC package
  - Generate `prd.md` (what the app does)
  - Generate `design.md` (how the app is built)
  - Generate `verification.md` (coverage and traceability)
  - If migration mode: generate `plan.md` (how to migrate)
- **Output**: SPEC package under `<output_dir>/SPEC/`

#### Final Report Format

```markdown
# Android Project Analysis Report

## Summary
<1-3 sentence overview of the legacy Android project>

## SPEC Artifacts
- prd.md: <Path> — <Brief description>
- design.md: <Path> — <Brief description>
- verification.md: <Path> — <Brief description>
- plan.md: <Path> — <Brief description> (if migration mode)

## Key Findings

### Architecture
- Pattern: <MVC/MVP/MVVM/MVI/Clean/Mixed>
- Migration Complexity: <Low/Medium/High>

### UI & Navigation
- Screen Count: <N>
- Navigation Pattern: <Activity-based/Fragment-based/Navigation Component>
- UI Technology: <XML/Compose/Hybrid>

### Ecosystem
- SDK Versions: minSdk=<X>, targetSdk=<Y>
- Key Dependencies: <Top 5 with versions>
- DI Framework: <Dagger/Hilt/Koin/None>

### APIs & Data
- API Count: <N>
- Data Sources: <Network/DB/Prefs counts>
- Reactive Streams: <LiveData/Flow/RxJava>

### Resources
- Image Resources: <N>
- Online Images: <N> (Glide/Picasso/Coil)
- Migration Risks: <Count>

### Business Logic
- Key Business Rules: <N>
- State Management: <Pattern>
- Lifecycle Handling: <Pattern>

## Coverage Map
- UI Analysis: <COMPLETE/PARTIAL/BLOCKED>
- Architecture Analysis: <COMPLETE/PARTIAL/BLOCKED>
- Ecosystem Analysis: <COMPLETE/PARTIAL/BLOCKED>
- API Analysis: <COMPLETE/PARTIAL/BLOCKED>
- Resource Analysis: <COMPLETE/PARTIAL/BLOCKED>
- Data Flow Analysis: <COMPLETE/PARTIAL/BLOCKED>
- Logic Analysis: <COMPLETE/PARTIAL/BLOCKED>

## Readiness Verdict
- <ready / ready_with_assumptions / blocked>
- <Reasoning>
```

## Acceptance Criteria

- All 7 roles returned outputs matching their `## Output Schema` (no malformed responses).
- All required SPEC artifacts exist and are non-empty (prd.md, design.md, verification.md).
- verification.md includes a readiness verdict: `ready`, `ready_with_assumptions`, or `blocked`.
- Screens from UI analysis are represented in design.md or explicitly out of scope.
- Architecture patterns and legacy hybrid risks are represented in design.md.
- Android ecosystem constraints are represented in design.md.
- APIs used by data or logic flows appear in api-analyst output or are marked unknown.
- Resources used by UI/data/logic appear in resource-analyst output or are marked unknown.
- Data-flow and logic-flow names align across design.md and verification.md.
- Unknown dynamic code paths are not presented as verified facts.
