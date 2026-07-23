---
name: android-project-analyst-team
description: |
  Four-role Android-to-KMP analysis swarm that compiles one source-backed migration_contract.json.
  Use before full-project or selected-feature UI-to-CMP and logic-to-KMP implementation.
  Do NOT use for implementation, validation, or non-Android projects.
version: "2.0"
kind: swarm-skill
roles:
  - id: source-closure-analyzer
    kind: ai_agent
    purpose: Close the requested Android source scope into path- and symbol-backed evidence.
    skills: []
    tools: [rg]
  - id: target-capability-analyzer
    kind: ai_agent
    purpose: Discover real KMP targets, build commands, production seams, and Harmony capability routes.
    skills: []
    tools: [rg, gradle]
  - id: behavior-contract-analyzer
    kind: ai_agent
    purpose: Derive observable UI, behavior, navigation, and data-flow contracts from source evidence.
    skills: []
    tools: [rg]
  - id: migration-slice-planner
    kind: ai_agent
    purpose: Compile evidence into dependency-ordered vertical slices and acceptance items.
    skills: []
    tools: [python3]
---

# Android to KMP Contract Compiler

Analyze only. Do not edit either the Android source or the target KMP workspace. The authoritative contract index is:

`<output>/.a2c/kmp-migration/migration_contract.json`

For a medium or large project, store detailed behavior contracts under
`<output>/.a2c/kmp-migration/contract-shards/*.json` and reference them from
`migration_contract.json.contractShards`. Shards are physical parts of the same
contract, not additional reports or fact sources.

The contract describes what the requested Android scope actually does, what the existing KMP project can support, and which vertical slices must be implemented. It is not a speculative redesign and does not assume a reference KMP app.

## Required inputs

- `scope_mode`, exactly one of `full_project` or `selected_feature`.
- Android source root.
- Existing target KMP root.
- For `selected_feature`, a selected feature scope, preferably `source_analysis/feature_scope_selection.json` or the task-local `scope_binding.json`.
- Optional device screenshots or runnable source application for visual baselines.

Treat a missing or unsupported `scope_mode` as BLOCKED. Do not infer the mode from project size, existing Compose/KMP code, a discovered entry point, or the absence of a selection file.

### `scope_mode=full_project`

- Analyze the complete reachable Android application across every included Gradle application/library module, Android manifest entry, navigation root, UI technology, background component, data/domain path, resource family and platform integration.
- Use legacy View/XML features as migration source evidence even when no Compose counterpart exists. The absence of an existing Compose implementation is migration work, not an out-of-scope reason.
- Do not select the narrowest feature and do not use `feature_scope_selection.json` or `scope_binding.json` to narrow the closure.
- Set `migration_contract.json.scope.mode` to `full_project`.
- Before completion, reconcile discovered modules and user-visible entry points against contract entries, slices, shards and explicit boundaries. Uncovered reachable functionality blocks completion.

### `scope_mode=selected_feature`

- Analyze only the selected leaves plus their required navigation, UI, state, data, resource and platform dependency closure.
- If no selection artifact exists, infer the narrowest user-visible feature only when the caller explicitly named that feature, and record the assumption. Otherwise report the missing selection as BLOCKED instead of choosing an arbitrary entry point.
- Set `migration_contract.json.scope.mode` to `selected_feature`.
- Do not silently expand to a whole-app rewrite.

## Roles

1. `source-closure-analyzer` follows the selected entry through Activity/Fragment, XML/includes, adapter/ViewHolder, presenter or ViewModel, repository/API/DAO, navigation, resources, lifecycle and platform APIs. It emits evidence facts, never prose claims without paths and symbols.
2. `target-capability-analyzer` inspects the target before planning: modules, source sets, Gradle tasks, Android/OHOS targets, dependency injection seams, production data implementations, navigation and Compose Multiplatform Resources.
3. `behavior-contract-analyzer` derives the UI render tree, runtime states, events, navigation effects and business behavior contracts from source evidence.
4. `migration-slice-planner` compiles those facts into dependency-ordered vertical slices and acceptance items. Every acceptance item must cite source evidence and belong to exactly one slice.

Read each matching role file before performing that role. Intermediate notes may be held in memory or temporary files, but they are not independent facts and must not be presented as deliverables.

## Workflow

Follow [workflow.md](workflow.md). For XML-driven UI, also follow [references/android-xml-analysis.md](references/android-xml-analysis.md).

When the task prompt provides `KMP shared contracts` and `KMP foundation knowledge`, those task-local directories are authoritative. Read the foundation catalog and `foundation-api-knowledge/index.json` before making dependency decisions. If a required Harmony capability is not a KMP foundation library, consult the migrator knowledge's `external-capabilities/index.json` and only the matching record before declaring it unavailable; re-check that evidence against the actual target API level and ABI.

The final document must conform to `migration_contract.schema.json` under `KMP shared contracts`, and must be validated with `validate_migration_artifacts.py` from that same directory:

```text
python3 <KMP shared contracts>/validate_migration_artifacts.py \
  --kind contract <output>/.a2c/kmp-migration/migration_contract.json
```

For local development without prompt-provided paths, fall back to `../kmp-migration-orchestrator/assets`, `../kmp-migration-orchestrator/scripts`, and the migrator skill's `references` directory. Reading shared assets does not activate the orchestrator workflow.

## Hard gates

- Every source-derived claim cites a `sourceEvidence.id` backed by a real path and, where possible, a symbol or resource id.
- Build a dependency DAG from Gradle modules plus Kotlin symbol/import/call dependencies, collapse strongly connected components, and emit `migrationTopology`. `slices` and `migrationTopology.orderedSliceIds` must be dependency-first and acyclic.
- Keep the index compact. For medium/large scopes, assign every slice to exactly one `contractShards` entry. Each detailed behavior requires source symbols, trigger/inputs, `callEdges`, critical `dataFlows`, expected result and executable validation. Do not replace symbol closure with directory-level prose.
- `targetCapabilities.buildCommands` contains a discovered command for every required target; never invent Gradle task names.
- UI coverage includes loading, content, empty, error, disabled and transient states when observable in source.
- High-risk XML/View layout behavior is captured in `uiContract.criticalLayoutContracts`, including runtime layout mutations and data/orientation variants; simple screens use an empty array.
- Behavior coverage includes trigger, inputs, branches, state mutation, side effects, lifecycle/async behavior and expected result.
- Navigation includes route/action, arguments and the boundary decision for destinations outside the selected scope.
- When Harmony/OHOS is required and the target exposes MPCore `ArkUIViewController`/Compose back APIs, compile the selected scope's back semantics as capability `system.navigation.back`: Android dispatch sources, enabled/consumed conditions, overlay-to-root priority, installed MPCore surface, ArkTS entry, KMP owner, host/system fallback and runtime checks. Use `reuse_existing` only when those installed APIs are evidenced; never infer the route from a project name or another machine's sample.
- Resources distinguish source assets, target reusable assets and assets that require conversion.
- `platformContracts` closes host behavior for every required platform. For Harmony this includes capability-derived permissions, `module.json5`, explicit `windowPolicy`, system/navigation bars, inset ownership, IME behavior and runtime acceptance checks. Derive dynamic full-screen `transitions` from Android window/player callbacks and orientation evidence; never replace them with `fullscreenSupport: true`.
- Every capability named by a required Harmony `platformContracts` item has exactly one `platformCapabilityDecisions` entry. Inspect the installed target SDK and choose `reuse_existing`, verified `kmp_library`, `ohos_capi`, `arkts_bridge`, `hybrid_capi_arkts`, `blocked`, or `out_of_scope`. `expect/actual` alone and prose such as “call ArkTS later” are not implementation routes.
- A production platform decision records exact SDK/library surface and symbols, generated Kotlin/native/ArkTS/manifest surfaces, production binding, error/lifecycle semantics, runtime checks and whether device verification is required. A blocker is valid only after existing implementation, KMP library, C API, ArkTS Bridge and hybrid alternatives have evidence-backed outcomes.
- Every external dependency has a structured `dependencyDecisions` entry. Before declaring a JVM/Android-only dependency unavailable, inspect the target, foundation catalog, matching external Harmony capability records, verified KMP replacements, `expect/actual` feasibility and a bounded port; record each candidate in `alternativesChecked` with evidence. A registry match is a candidate, not completion: record its API/ABI boundary and the compile/package/runtime probes still required.
- Use `decision: accepted_fixture` only when `allowedBy` cites an explicit scenario contract or user instruction and no checked production alternative is available. Explicit deterministic-fixture language in scenario scope, acceptance criteria or known risks maps to `allowedBy: scenario_contract`; explicit caller approval maps to `allowedBy: user_instruction`.
- Define an authorized fallback as a behavior-preserving fixture: record source-derived models and the loading/content/empty/error/retry/refresh/pagination/navigation capabilities it must preserve, plus `missingCapabilities`, `userImpact`, `replacementBoundary` and affected acceptance ids. Otherwise choose a production decision or `blocked`; never write an informal “mock for now” decision.
- For the incremental migration scenario, when a required production dependency is proven `blocked` but source evidence is sufficient to complete the selected UI, state, interaction and navigation contracts, keep `decision: blocked` and add `migrationFallback.kind: source_derived`. List only the renderable acceptance ids, source evidence, preserved and missing capabilities, user impact, the repository/use-case `replacementBoundary`, and `replacementRequired: true`.
- Never put the blocked data/platform acceptance item itself in `migrationFallback.acceptanceIds`. Never authorize a migration fallback while a checked production alternative is available. The fallback exists to keep the migrated product UI and real state/event path renderable until the production adapter is replaced; it is not production parity or a static sample screen.
- A slice crosses the necessary foundation, data/domain, state, CMP UI/resources and integration layers. Do not create layer-only slices.
- A pure foundation slice is allowed only when it has low dependencies and is reused by downstream user-capability slices. User-capability slices remain vertical and must close an observable source behavior.
- Unknown or dynamic behavior is marked unknown with evidence and a validation need; it is never reported as complete.
- Schema or semantic validator failure means the analysis is not complete.

## Compatibility projections

Legacy SPEC Markdown, `ui_tree.json`, resource matrices or human summaries may be generated only by deterministic compatibility tooling when a downstream consumer still requires them. Do not spend analysis-agent time writing or polishing them.

## Files

| File | Purpose | When to read |
|---|---|---|
| [workflow.md](workflow.md) | Swarm topology, detailed stages, gates, and completion criteria | Before dispatching roles |
| [bind.md](bind.md) | Budgets, visibility rules, failure handling, and scale behavior | Before dispatch and on failures |
| [roles/](roles/) | The four source, target, behavior, and slice-planning personas | Inline the matching persona before each dispatch |
| [dependencies.yaml](dependencies.yaml) | Required and optional startup capabilities | At pre-flight |
| [references/android-xml-analysis.md](references/android-xml-analysis.md) | XML/View and runtime-layout analysis rules | For XML-driven UI |
