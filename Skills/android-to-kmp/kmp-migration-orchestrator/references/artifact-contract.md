# Artifact Contract

Read this reference during pre-flight and whenever a phase gate checks project-level artifacts.

## Artifact Root

Store durable orchestration artifacts under:

```text
<kmp_project_path>/.a2c/kmp-migration
```

If the KMP target cannot store project metadata, create the same `.a2c/kmp-migration` tree in the current orchestration workspace and record the reason in `input-inventory.md`.

Use `~/.a2c_agents` only for agent runtime state, scratch space, temporary execution details, and private working context. Do not use it as the source of truth for phase gates or final migration status.

## Required Layout

This layout is a storage map, not an execution order. Do not fill files top-to-bottom by directory order.

```text
.a2c/kmp-migration/
  orchestration-ledger.md
  input-inventory.md
  scope-slicing-plan.json
  spec/
    prd.md
    design.md
    verification.md
    plan.md
  nodes/
    preflight/
      feature_tree.json
      feature_scope_selection.json
    phase1/
      ui-analyst.md
      architecture-analyst.md
      ecosystem-analyst.md
      api-analyst.md
      resource-analyst.md
      dataflow-analyst.md
      logic-analyst.md
      reachable_ui_graph.json
      ui_tree.json
      ui_tree.schema.json
      ui_parity_matrix.json
      logic_behavior_contract.json
      contract-validation.md
      gate-audit.md
    phase2/
      gate-audit.md
    phase3/
      fidelity-auditor.md
      screenshot-diff-auditor.md  # optional; only for user-requested extended screenshot review
      gate-audit.md
      gate-reviewer.md
  reports/
    migration-report.md
    validation-report.md
    final-report.md
  logs/
    build/
    tests/
    visual/
```

Every phase gate must read the relevant files from `.a2c/kmp-migration`. Conversation memory alone is not sufficient to advance a phase.

Every phase gate must also write `.a2c/kmp-migration/nodes/<phase>/gate-audit.md` with concrete evidence pointers. A gate audit without evidence pointers is not valid.

For Phase 1, the seven analyst reports are required as separate node reports. A single aggregate file such as `source-analysis.md` may be useful as an extra summary, but it does not replace `ui-analyst.md`, `architecture-analyst.md`, `ecosystem-analyst.md`, `api-analyst.md`, `resource-analyst.md`, `dataflow-analyst.md`, or `logic-analyst.md`.

For UI-bearing Phase 1 scopes, `contract-validation.md` must record the exact validation commands, exit codes, and log/artifact paths for `ui_tree.json`, `ui_parity_matrix.json`, and `logic_behavior_contract.json` when applicable. A file that declares `schemaVersion: 1.2` but fails the validator is not a valid contract.

## Artifact Dependency Order

Respect the data dependency order even in inline fallback mode:

```text
input-inventory.md
  -> nodes/preflight/feature_tree.json and feature_scope_selection.json when feature-tree scoping is used
  -> nodes/phase1/* evidence reports and ui_tree.json
  -> spec/prd.md, design.md, verification.md, plan.md
  -> nodes/phase2/* implementation evidence
  -> reports/migration-report.md
  -> nodes/phase3/* validation evidence and logs
  -> reports/validation-report.md
  -> reports/final-report.md
```

Integrated artifacts must be synthesized from upstream evidence artifacts, not directly from conversation memory.

You may create empty or draft files early to reserve paths, but they must be clearly marked:

```text
Status: DRAFT
Blocking: awaiting upstream node evidence
```

A draft file is not a valid phase-gate artifact. Before a file is accepted as a gate artifact, remove draft status and include the upstream evidence paths it was synthesized from.

## Node Report Contract

Every role/node report under `.a2c/kmp-migration/nodes/` must use this contract:

- `Role`
- `Verdict`: `COMPLETE`, `PARTIAL`, `BLOCKED`, `FAILED`, or `NOT_APPLICABLE`
- `Inputs`
- `Evidence inspected`
- `Evidence pointers`: concrete source/target file lines, artifact paths, command logs, screenshots, recordings, manual evidence, or test log paths that support the findings.
- `Commands executed` when applicable
- `Findings`
- `Risks or blockers`
- `Files changed` when applicable
- `Artifact paths`
- `Next actions`

Do not use generic phrases such as "compared", "verified", or "matches" without evidence pointers. File existence is not sufficient evidence.

## Phase 1 Analyst Reports

Phase 1 must write these separate reports under `.a2c/kmp-migration/nodes/phase1/`:

- `ui-analyst.md`: screen inventory, UI technology stack, navigation, reachable UI edges, adapter/item-template discovery, and UI tree validation evidence.
- `architecture-analyst.md`: architecture pattern, module layering, dependency boundaries, ownership risks, and migration structure implications.
- `ecosystem-analyst.md`: Gradle setup, SDK/AGP/Kotlin versions, dependencies, DI, persistence, background work, and platform ecosystem constraints.
- `api-analyst.md`: network clients, endpoints, service contracts, auth/session handling, serialization, WebSocket/download/upload behavior, and API migration risks.
- `resource-analyst.md`: strings, colors, dimensions, styles, themes, drawables, selectors, menus, fonts, animations, and resource resolution evidence.
- `dataflow-analyst.md`: repositories, ViewModels/presenters, Flow/Rx/callback chains, lifecycle propagation, caching, and state/data ownership.
- `logic-analyst.md`: business rules, user actions, decision points, errors, side effects, lifecycle behavior, and `logic_behavior_contract.json` evidence.

Each report must satisfy the Node Report Contract above. If a role is not applicable, still write the report with `Verdict: NOT_APPLICABLE` and concrete evidence. If a role is blocked, write `Verdict: BLOCKED` with the missing evidence and downstream impact.

## Input Inventory

Create `input-inventory.md` before Android analysis. Include:

- Android project path, root type, Gradle wrapper, modules, package names, app entry points.
- KMP project path, root type, Gradle wrapper, modules, source sets, runnable targets.
- Target matrix with each target classified as `required`, `optional`, or `ignored_unless_requested`.
- Requested scope, inferred source entry points, and git status for both projects.
- Feature-tree scoping status when used: source of `feature_tree.json`, selected path, expanded feature count, selected source files, and `feature_scope_selection.json` path.
- For `project` scope, project size and complexity signals used to decide whether migration can run as one bounded pass or must be decomposed into business slices.
- Artifact root location and any fallback reason.

## Scope Slicing Plan

Create `.a2c/kmp-migration/scope-slicing-plan.json` when the requested scope is `project` and the project is too large or risky for one bounded implementation pass.

The plan must include:

- `requestedScope`: original user-requested scope.
- `decision`: `single_pass` or `business_slices`.
- `decisionReason`: source-backed explanation, not a generic size claim.
- `complexitySignals`: modules, entry points, screen/navigation count, UI technology mix, adapter/item-template count, resource/theme graph size, platform API families, network/persistence/player/background capabilities, and target matrix risk.
- `slices`: ordered business slices with stable IDs, names, entry points, in-scope elements, out-of-scope elements, required-supporting elements, dependency slice IDs, expected artifacts, validation commands, and completion gates.
- `currentSlice`: first slice to migrate, or `null` if blocked.
- `fullProjectCompletionRule`: how every required slice must reach Phase 2 and Phase 3 completion before full `project` migration can be reported complete.

For a large `project` scope, each slice must then produce its own Phase 1 evidence artifacts or namespaced equivalents under `.a2c/kmp-migration/scopes/<slice-id>/` while still contributing to the project-level final report.

## SPEC Package

Create these files before migration implementation:

- `.a2c/kmp-migration/spec/prd.md`
- `.a2c/kmp-migration/spec/design.md`
- `.a2c/kmp-migration/spec/verification.md`
- `.a2c/kmp-migration/spec/plan.md`

These files are final SPEC artifacts only after Phase 1 node reports have been written. If created earlier, they are placeholders or drafts and must not satisfy the Phase 1 gate.

The SPEC must include:

- In-scope, out-of-scope, and required-supporting elements.
- Feature scope coverage when `feature_scope_selection.json` exists: selected tree path, expanded feature leaves, source files, raw identifiers, and mapping status for each selected feature.
- Source evidence for screens/routes/classes/layouts/resources/ViewModels/data sources/API calls/persistence/platform APIs.
- UI contract: visual states, interaction events, navigation triggers, loading/empty/error states, resources, list/adapter item surfaces, and `ui_tree.json` references when UI is in scope.
- Reachable UI graph: `reachable_ui_graph.json` references for dynamic UI edges such as Activity/Fragment entry points, navigation factories, ViewPager/page adapters, tab factories, RecyclerView/ListView adapters, ViewHolder classes, and item layout XML files when UI is in scope.
- UI parity contract: `ui_parity_matrix.json` references and coverage for screens, visual states, resources, interactions, navigation effects, and data bindings when UI is in scope.
- Logic/data contract: state owners, transforms, validation, side effects, lifecycle-sensitive behavior, error handling, and edge cases.
- Logic behavior contract: `logic_behavior_contract.json` references and coverage for triggers, branches, outputs, errors, side effects, and async/lifecycle behavior when behavior is in scope.
- Migration design, target source-set placement, dependency plan, and verification criteria.
- Data/content fidelity plan: for every user-visible list, media, image, text, badge, count, date, and state that comes from runtime data, the SPEC must identify the source data owner and target data owner. Temporary sample/static data, hard-coded demo rows, generated fake thumbnails, or generic placeholder images are not acceptable as implementations of required source behavior unless the item is explicitly marked `blocked`, `out_of_scope`, or `accepted_difference` with user-visible impact.
- Synthesis evidence: paths to the Phase 1 node reports and UI tree artifacts used to produce each SPEC file.

## Migration Report

Create `.a2c/kmp-migration/reports/migration-report.md` before validation. Include:

- SPEC version or summary used as input.
- Feature scope status when `feature_scope_selection.json` exists: selected path, expanded feature count, and per-feature implementation status or blocker/difference.
- Files changed and why.
- Source-to-target mapping for UI, logic, resources, API/data, persistence, and platform-specific code.
- UI tree coverage mapping when UI is in scope: each in-scope screen/node/state/event/resource implemented, blocked, or explicitly out of scope.
- Reachable UI graph coverage mapping when UI is in scope: each dynamic child screen, adapter, ViewHolder, and item template discovered in Phase 1 implemented, blocked, or explicitly out of scope.
- UI parity and logic behavior coverage mapping when contract artifacts exist: each ID implemented, reused, blocked, out of scope, or accepted as a documented difference with target evidence.
- Data/content fidelity mapping: each source-backed runtime data surface implemented through real source-equivalent data flow, platform actual, existing target integration, or explicitly recorded as blocked/out_of_scope/accepted_difference. Do not report sample repositories, fake lists, static screenshots, generated demo content, or placeholder-only image loaders as implemented parity for required source data.
- Dependency changes with justification and target compatibility.
- Open TODOs or blockers, with no unexplained mocks/stubs. Any sample, demo, fake, placeholder-only, or hard-coded fallback code must be listed with file paths and must not hide required behavior.
- `ready_for_validation: true` only when the target is believed compilable and no known required implementation is missing.

## Validation Report

Create `.a2c/kmp-migration/reports/validation-report.md` before final response. Include:

- Build/test commands executed and exact pass/fail results.
- Feature validation coverage when `feature_scope_selection.json` exists: validation case mapping for selected features, pass/fail/blocked status, and unvalidated selected features.
- Required compile/package/runtime/test gates covered or explicitly not applicable.
- UI, navigation, interaction, business logic, data flow, API, persistence, and error behavior parity findings.
- UI fidelity findings checked against `ui_tree.json` where available.
- UI fidelity findings checked against `ui_parity_matrix.json` and visual evidence paths when UI is in scope.
- Pixel-level parity status: `not_evaluated_default_flow` unless the user explicitly requested extended screenshot review. Include screenshot diff summary and artifact paths only for that opt-in review.
- Logic fidelity findings checked against `logic_behavior_contract.json` and test/manual evidence paths when behavior is in scope.
- Explicit `fidelity-auditor` artifact path and whether the role actually ran, ran inline fallback, or was blocked.
- Explicit `gate-reviewer` artifact path, verdict, sampled evidence count, and reviewer mode (`REAL_REVIEWER` or `INLINE_FALLBACK`).
- Fixes applied during remediation and gates rerun.
- Remaining gaps or external blockers.

## Final Report

Create `.a2c/kmp-migration/reports/final-report.md` in Phase 4. Synthesize it from project-level artifacts, not conversation memory alone.

Include:

- Android source path and KMP target path.
- Migration scope and resolved source entry points.
- Selected feature-tree scope when used, including selected path, expanded feature count, validated feature count, blocked feature count, and evidence paths.
- Build/test commands executed and their results.
- Android-to-KMP mapping for UI, logic, resources, API/data, and platform-specific code, including UI tree coverage when available.
- Files changed in the KMP target.
- Validation coverage and evidence.
- UI evidence paths for UI-bearing scopes, including `ui_tree.json`, `ui_parity_matrix.json`, target implementation evidence, and any available runtime/manual evidence. Screenshot diff is included only when explicitly requested.
- Reachable UI graph evidence paths for UI-bearing scopes, including dynamic child screen and adapter/ViewHolder/item-template coverage.
- Known behavior differences, limitations, or external blockers.
- Remaining manual steps, or an explicit statement that none remain.
