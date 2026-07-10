# Phase Gates

Read this reference before every phase transition.

## Top-Level Ledger

Maintain exactly one top-level orchestration ledger:

```text
[ ] Phase 1: Analyze Android source (android-project-analyst-team)
[ ] Phase 2: Migrate into KMP target (android-to-kmp-migrator-team)
[ ] Phase 3: Validate, build, and remediate (kmp-test-validator-team)
[ ] Phase 4: Final migration report
```

The top-level ledger is immutable. Do not rename, expand, flatten, duplicate, or replace these phases. Only update the status marker:

- `[ ]` pending
- `[•]` in progress
- `[✓]` completed
- `[!]` blocked

When a phase needs decomposition, create a separate `Current Phase Internal Plan` under the active phase. Do not promote internal plan items into the top-level ledger.

## Phase Completion Rules

- Phase 1 completes only when `android-project-analyst-team` produces the SPEC package.
- Phase 2 completes only when `android-to-kmp-migrator-team` produces a migration report with changed-file summary and readiness status.
- Phase 3 completes only when `kmp-test-validator-team` produces the final validation report.
- Phase 4 completes only after synthesizing the final user-facing migration report.

Phase completion requires dependency order, not just file existence. Evidence artifacts must be written before integrated artifacts:

- Phase 1 node reports, `reachable_ui_graph.json`, and `ui_tree.json` must exist before final SPEC files are accepted when UI is in scope.
- Phase 2 node reports must exist before `migration-report.md` is accepted.
- Phase 3 node reports and logs must exist before `validation-report.md` is accepted.
- Validation and migration reports must exist before `final-report.md` is accepted.
- Each phase must have `.a2c/kmp-migration/nodes/<phase>/gate-audit.md` with evidence pointers before it can advance.

Inline fallback mode must preserve this order manually. Do not use conversation memory as a substitute for upstream artifacts.

## Mandatory Stop Rules

- Do not edit the KMP target before Phase 1 has produced a SPEC package.
- Do not invoke or simulate validation before Phase 2 has produced a migration report with `ready_for_validation: true`.
- Do not write the final report before Phase 3 has produced a validation report.
- Do not mark the migration complete if any required compile gate fails, if a required artifact is missing, or if behavior differences are not either fixed or recorded as concrete blockers.
- Do not collapse multiple required subskills into one undocumented single-agent pass. If tooling prevents spawning a required subskill, explicitly say so and follow that subskill's local instructions as a named phase with the same required outputs.
- Do not treat draft placeholders as gate artifacts. A SPEC/report file is only gate-valid when it cites the upstream node reports/logs/tree artifacts it was synthesized from.
- Do not accept self-certified gate claims without evidence pointers. If the actor that produced an artifact also audits the gate in inline fallback mode, it must write a separate `gate-audit.md` and state the limitation.
- Do not report UI fidelity as `PASS` for UI-bearing scopes without source-backed UI contract evidence from `reachable_ui_graph.json`/`ui_tree.json`/`ui_parity_matrix.json` and target implementation evidence. Runtime/manual evidence is useful when available but not a default hard requirement.
- Do not require emulator screenshot diff in the default validation path. Do not report screenshot diff as run unless the user explicitly requested extended screenshot review and `.a2c/kmp-migration/nodes/phase3/screenshot-diff-auditor.md` plus referenced visual log artifacts exist.
- Do not treat `INLINE_FALLBACK` gate review as true independence. It is allowed only as a degraded audit trail and must state the limitation.
- Do not imply a required role ran. If `fidelity-auditor` or another required node was not actually executed, mark it `NOT_RUN` or `BLOCKED`.

## Gate Check Template

Before each phase transition, write a short gate check:

```text
Current phase:
Required artifacts present:
Evidence checked:
Evidence pointers:
Independent reviewer:
Decision: advance | continue | blocked
```

If the decision is not `advance`, continue the current phase or report the blocker. Do not proceed by assumption.

## Pre-Flight Exit Gate

- Input Inventory exists.
- Orchestration ledger exists at `.a2c/kmp-migration/orchestration-ledger.md`.
- Both projects are confirmed to be the expected project types.
- Scope is resolved to `project`, `module`, `feature`, or `screen`.
- When feature-tree scoping is used, `.a2c/kmp-migration/nodes/preflight/feature_tree.json` exists or is recorded as externally supplied, and `.a2c/kmp-migration/nodes/preflight/feature_scope_selection.json` exists after the user selects a tree node.
- `feature_scope_selection.json` expands the selected tree node to all descendant leaf features, records selected path, source files, raw identifiers, feature count, and stable per-run feature keys. Do not assume fixed tree depth; any node without children is a feature leaf.
- When feature-tree scoping is used, `.a2c/kmp-migration/nodes/preflight/scope_binding.json` exists before Phase 1 starts. It records selected leaf paths, ancestor context, primary source files, direct UI/adapter/ViewModel/repository/resource dependencies, out-of-scope sibling boundaries, and fast/full validation rules.
- If `scope_binding.json.scopeMode` is `too_broad_review_recommended`, Phase 1 may proceed only as a broad scoped run and must not present the task as a small page migration unless the user narrows the selection.
- For `project` scope, complexity signals have been evaluated and the decision is recorded as either `single_pass` or `business_slices`.
- For large or high-risk `project` scope, `.a2c/kmp-migration/scope-slicing-plan.json` exists before Phase 1 proceeds beyond discovery; the first slice has explicit entry points, dependencies, expected artifacts, and validation gates.
- Target matrix is explicit, including required versus optional/ignored targets.
- Initial git status is captured.

## Phase 1 Exit Gate

- Required Phase 1 node reports exist under `.a2c/kmp-migration/nodes/phase1/`, or missing reports are documented as blocked/not applicable.
- Required Phase 1 analyst reports exist as separate files: `ui-analyst.md`, `architecture-analyst.md`, `ecosystem-analyst.md`, `api-analyst.md`, `resource-analyst.md`, `dataflow-analyst.md`, and `logic-analyst.md`.
- A single aggregate report such as `source-analysis.md` does not satisfy the separate analyst report gate. If an aggregate report exists, it may only be treated as supplemental evidence.
- Each required analyst report contains the Node Report Contract fields, a verdict, and source evidence pointers. Empty summaries or role names without evidence do not pass.
- `reachable_ui_graph.json` exists when UI tree generation is applicable and records dynamic UI edges from requested entry points through child fragments/pages, navigation helpers, adapters, ViewHolders, and item layout templates; otherwise missing dynamic coverage is documented as blocked/not applicable with source evidence.
- `ui_tree.json` and `ui_tree.schema.json` exist and validate when UI tree generation is applicable; otherwise the UI analyst report explains why it is not applicable or blocked.
- The `validate_ui_tree.mjs` command result is recorded with command/log evidence. Schema validation must prove `schemaVersion: 1.2`.
- `.a2c/kmp-migration/nodes/phase1/contract-validation.md` exists for UI-bearing scopes and records exact contract validation commands, exit codes, and evidence paths. Any non-zero validator result blocks Phase 1.
- For UI-bearing scopes, `ui_tree.json` contains `reachableUiGraph`, `resourceGraph`, per-node `resolvedVisual`, per-screen `stateMatrix`, and per-screen `renderParity`; missing render-contract fields block Phase 1 unless explicitly marked blocked with impact.
- For UI-bearing scopes, `ui_tree.json` contains source-backed visual specs, resources, state conditions, bindings/events, navigation routes, and `modifierFlow` where applicable; missing visual details are listed as blocked/unknown with impact.
- For UI-bearing scopes, every resolved UI edge in `reachable_ui_graph.json` is represented in `ui_tree.json`, especially `ViewPager`/`ViewPager2` pages, fragment factory children, `RecyclerView`/`ListView` adapters, ViewHolder item types, and item layout templates. Container-only coverage blocks Phase 1.
- `ui_parity_matrix.json` exists when UI is in scope and contains source-backed IDs for screens, states, resources, interactions, navigation effects, and data bindings; otherwise missing coverage is documented as blocked/not applicable with source evidence.
- `ui_parity_matrix.json` contains IDs for each in-scope adapter item template and dynamic child page discovered in `reachable_ui_graph.json`, or marks them blocked/out of scope with impact.
- `logic_behavior_contract.json` exists when behavior/state/data/navigation/persistence/lifecycle logic is in scope and contains source-backed behavior IDs; otherwise missing coverage is documented as blocked/not applicable with source evidence.
- SPEC Package exists, is not marked `DRAFT`, cites Phase 1 node reports, and contains source evidence rather than only inferred behavior.
- When `feature_scope_selection.json` exists, every selected feature leaf is mapped to source-backed UI, behavior, data, resource, API, or platform evidence, or is marked `unresolved_feature_mapping` with source evidence, impact, and next action.
- When `scope_binding.json` exists, Phase 1 reports and gate audit cite it and limit analysis to its primary files plus direct dependencies. Any additional file read must be listed with source evidence and expansion reason.
- For large `project` scope using business slices, the SPEC identifies the active slice, cites `scope-slicing-plan.json`, and does not claim full-project coverage from a single slice.
- Every in-scope screen/module/feature has entry points, dynamic child UI edges, and dependencies mapped.
- For scoped migrations, out-of-scope and required-supporting elements are clearly separated.
- For business-sliced project migrations, out-of-scope means out of the active slice, not excluded from the full project unless the slicing plan records it as an accepted exclusion or blocker.
- Verification criteria are specific enough to validate migrated behavior.
- Runtime data/content fidelity criteria are specific enough to distinguish real source-equivalent data flow from sample/static/demo data, placeholder-only media, or screenshot-driven approximations.
- `.a2c/kmp-migration/nodes/phase1/gate-audit.md` exists and cites concrete evidence pointers for UI tree, UI parity matrix, logic behavior contract, and SPEC synthesis.
- No target implementation has started before this gate passes.

## Phase 2 Exit Gate

- Required Phase 2 node reports exist under `.a2c/kmp-migration/nodes/phase2/`, or missing reports are documented as blocked/not applicable.
- Migration Report exists at `.a2c/kmp-migration/reports/migration-report.md`, is not marked `DRAFT`, and cites Phase 2 node reports.
- Changed files are summarized with source-to-target mapping.
- New or changed dependencies are justified and checked against the target matrix.
- No required UI contract from the SPEC or `ui_tree.json`, logic contract, resource, API/data, persistence, or platform-specific element is silently omitted.
- For business-sliced project migrations, Phase 2 implementation is limited to the active slice plus required supporting contracts; shared changes must cite the slice dependency that needs them.
- No required dynamic UI edge from `reachable_ui_graph.json`, including child pages/fragments and adapter/ViewHolder/item templates, is silently omitted.
- Every ID from `ui_parity_matrix.json` and `logic_behavior_contract.json` is mapped to implemented, reused_existing, out_of_scope, blocked, or accepted_difference with target evidence.
- When `feature_scope_selection.json` exists, every selected feature leaf has an implementation status: implemented, reused_existing, blocked, out_of_scope, or accepted_difference. Silent omission of selected features blocks `ready_for_validation: true`.
- When `scope_binding.json` exists, Phase 2 implementation is limited to selected leaf paths, required ancestor context, and direct dependencies recorded in the binding. Unselected sibling features must not be implemented unless recorded as required dependencies.
- Every resolved `ViewPager`, `FragmentContainerView`, `RecyclerView`, `ListView`, and adapter-driven content area is implemented with its source-backed child/page/item surfaces. Generic placeholder/prose UI does not satisfy a resolved dynamic UI edge.
- User-visible runtime data surfaces such as list rows, thumbnails/images, titles, counts, dates, badges, loading/empty/error content, and pagination are implemented from the source-backed data contract or marked blocked/out_of_scope/accepted_difference with impact. Sample repositories, fake lists, hard-coded demo rows, screenshot-derived content, and placeholder-only image renderers do not satisfy implemented parity for required source data.
- Every user-visible field in `ui_parity_matrix.json.data_bindings` has a target source-to-renderer chain: source producer/binding method -> target repository/API/model field -> state holder -> Compose parameter or presentation boundary -> renderer component. Fields that are parsed or stored but not consumed by a renderer are `parsed_but_not_rendered` mismatches and block `ready_for_validation: true` unless explicitly blocked/out_of_scope/accepted_difference with impact.
- The no-fake-data rule must not be used to skip rendering real source-equivalent fields already present in the migrated data model. Rendering a real field such as a parsed thumbnail URL is required parity work, not fake-data generation.
- `.a2c/kmp-migration/nodes/phase2/gate-audit.md` exists and cites target evidence pointers for changed files, implementation mappings, parity IDs, build/package checks, and known gaps.
- Any TODO, stub, mock, or blocker is explained and does not hide required behavior.
- Any file containing sample/demo/fake/mock/stub/placeholder-only fallback code is inventoried in the migration report with status and impact. If it covers a required in-scope behavior, `ready_for_validation: true` is not allowed.
- `ready_for_validation: true` is present before validation starts.

## Phase 3 Exit Gate

- Required Phase 3 node reports and relevant build/test logs exist under `.a2c/kmp-migration/`, or missing evidence is documented as blocked/not applicable.
- Validation Report exists at `.a2c/kmp-migration/reports/validation-report.md`, is not marked `DRAFT`, and cites Phase 3 node reports/logs.
- `.a2c/kmp-migration/nodes/phase3/fidelity-auditor.md` exists and records whether the fidelity auditor ran as a real node or inline fallback. If absent, Phase 3 is blocked.
- Required compile gates have passed, or failures are concrete external blockers.
- Affected package/runtime/test/manual gates have been executed or marked not applicable with justification.
- When networking or any `https://` path is in scope, native networking engine compatibility has been checked against required iOS/HarmonyOS/Kotlin Native targets. Ktor `CIO` is not accepted as a native HTTPS default without target-specific TLS evidence.
- When `harmonyApp` exists, HAP packaging status is recorded. If `hvigorw` or `hvigor` is available, a HAP packaging command has been attempted and produced `.hap` artifact paths are cited; otherwise the exact tooling/signing/SDK blocker is recorded.
- Failed parity checks have either been fixed and rerun or recorded as known behavior differences/blockers.
- UI parity matrix and logic behavior contract validation have passed or remaining IDs are recorded as concrete blockers/accepted differences with impact.
- When `feature_scope_selection.json` exists, Phase 3 test decomposition or manual validation mapping covers selected feature leaves. Implemented selected features without validation cases or explicit manual evidence are unvalidated and block a complete validation verdict.
- When `scope_binding.json` exists, Phase 3 defaults to scoped fast validation and cites the binding's validation boundary. Full platform validation is required only when the binding's full-validation triggers apply or when final complete migration status is claimed.
- For UI-bearing scopes, `reachable_ui_graph.json`/`ui_tree.json`/`ui_parity_matrix.json` findings are checked against target implementation evidence. Runtime/manual evidence paths are cited when available. Pixel-level parity is `not_evaluated_default_flow` unless the user explicitly requested extended screenshot review.
- For UI-bearing scopes, the fidelity auditor samples complete rendered paths from root entry point to leaf rendered UI. For list/page screens, each sampled path must include dynamic child page/fragment plus adapter/ViewHolder/item-template evidence. Missing complete paths are blockers or accepted differences, not PASS.
- For UI-bearing scopes, the fidelity auditor checks visible content provenance. If list contents, thumbnails/images, titles, counts, dates, badges, or state messages come from sample/static/demo/placeholder-only implementations instead of source-equivalent data flow, UI fidelity is `PARTIAL` or `BLOCKED`, not `PASS`, unless the difference is explicitly accepted with impact.
- For UI-bearing scopes, the fidelity auditor checks field-level renderer consumption for visible bindings. If a source-rendered field reaches the target model/state but is not read by a target renderer, classify it as `FAILED_PARITY` and route to remediation, or record it as a concrete blocker/accepted difference with source evidence and user-visible impact.
- `.a2c/kmp-migration/nodes/phase3/gate-audit.md` exists and cites concrete evidence pointers for fidelity, visual evidence, tests, logs, remediation, and remaining blockers.
- `.a2c/kmp-migration/nodes/phase3/gate-reviewer.md` exists before final validation report synthesis. Its verdict is `PASS`; `FAIL` or `BLOCKED` blocks Phase 3 completion.
- Gate reviewer mode is `REAL_REVIEWER` when a distinct subagent/human reviewed the evidence. If mode is `INLINE_FALLBACK`, the validation report states the independence limitation and sampled evidence count.
- The target project is not reported complete while any required gate remains unverified.
- For `project` scope split into business slices, full migration is not complete until every required slice in `scope-slicing-plan.json` has Phase 2 and Phase 3 evidence, or is recorded as a concrete blocker/accepted exclusion with impact.

## Phase 4 Exit Gate

- Final report exists at `.a2c/kmp-migration/reports/final-report.md`.
- Final report is synthesized from project-level artifacts.
- When feature-tree scoping was used, final report summarizes selected path, expanded feature count, implemented/reused/validated/blocked/out-of-scope/accepted-difference counts, and unvalidated selected features.
- Final report `Remaining Work`, known gaps, and limitations are reconciled against Phase 3 validation. Any in-scope remaining work that is not a concrete external blocker or accepted difference with source evidence and user-visible impact makes the final migration status `INCOMPLETE`; Phase 4 must not present the migration as complete.
- User-facing response summarizes scope, changed files, validation results, and remaining blockers/manual steps.
