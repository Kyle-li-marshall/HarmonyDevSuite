---
name: android-project-analyst-team
description: Four-role Android-to-KMP analysis workflow that compiles one source-backed migration_contract.json with a dependency DAG, vertical slices, acceptance ownership and executable gates. Use before full-project or selected-feature UI-to-CMP and logic-to-KMP implementation. Do not use for implementation, validation, or non-Android projects.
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

Treat a missing or unsupported `scope_mode` as BLOCKED. Do not infer the mode from project size, existing Compose/KMP code, a discovered entry point, or the absence of a selection file.

### `scope_mode=full_project`

- Analyze the complete reachable Android application across every included Gradle application/library module, Android manifest entry, navigation root, UI technology, background component, data/domain path, resource family and platform integration.
- Use legacy View/XML features as migration source evidence even when no Compose counterpart exists. The absence of an existing Compose implementation is migration work, not an out-of-scope reason.
- Do not select the narrowest feature and do not use `feature_scope_selection.json` or `scope_binding.json` to narrow the closure.
- Set `migration_contract.json.scope.mode` to `full_project`.
- Before completion, reconcile discovered modules and user-visible entry points against contract entries, slices, shards and explicit boundaries. Uncovered reachable functionality blocks completion.

### `scope_mode=selected_feature`

- Analyze only the selected leaves plus their required navigation, UI, state, data, resource and platform dependency closure.
- Treat `scope_binding.json.sourceFiles` as verified analysis seeds, not as a read boundary. Follow required dependency edges until an explicit scope boundary or external dependency is reached, and record every newly included path and reason.
- Treat the selected feature leaves as the delivery boundary. Supporting dependencies inform the contract but do not authorize migrating unrelated sibling features.
- If no selection artifact exists, infer the narrowest user-visible feature only when the caller explicitly named that feature, and record the assumption. Otherwise report the missing selection as BLOCKED instead of choosing an arbitrary entry point.
- Set `migration_contract.json.scope.mode` to `selected_feature`.
- Do not silently expand to a whole-app rewrite.

## Roles

1. `source-closure-analyzer` follows the selected entry through Activity/Fragment, XML/includes, adapter/ViewHolder, presenter or ViewModel, repository/API/DAO, navigation, resources, lifecycle and platform APIs. For an indexed Android repository it uses HomeGraph first for code relationships, then verifies XML/resources with repository reads. It emits evidence facts, never prose claims without paths and symbols.
2. `target-capability-analyzer` inspects the target before planning: modules, source sets, Gradle tasks, Android/OHOS targets, dependency injection seams, production data implementations, navigation and Compose Multiplatform Resources.
3. `behavior-contract-analyzer` derives the UI render tree, runtime states, events, navigation effects and business behavior contracts from source evidence.
4. `migration-slice-planner` compiles those facts into dependency-ordered vertical slices and acceptance items. Every acceptance item must cite source evidence, belong to exactly one slice, and be independently closeable by the runtime-neutral migration loop.

Read each matching role file before performing that role. Intermediate notes may be held in memory or temporary files, but they are not independent facts and must not be presented as deliverables.

## Workflow

Follow [workflow.md](workflow.md). For every UI-bearing scope, follow the canonical [UI tree handoff](../kmp-migration-orchestrator/references/ui-tree-handoff.md). For XML-driven UI, also follow [references/android-xml-analysis.md](references/android-xml-analysis.md).

When the task prompt provides `KMP shared contracts` and `KMP foundation knowledge`, those task-local directories are authoritative. Read the foundation catalog and `foundation-api-knowledge/index.json` before making dependency decisions. If a required Harmony capability is not a KMP foundation library, consult the migrator knowledge's `external-capabilities/index.json` and only the matching record before declaring it unavailable; re-check that evidence against the actual target API level and ABI.

Use `migration/index.json` only as an advisory routing catalog. Add a supported
`behaviorContracts[].knowledgeTags` value only when source evidence triggers that topic, and add a
slice-level tag only when the slice itself needs the boundary or validation guidance. Knowledge
tags do not create scope, acceptance items or target architecture. For Flow/coroutine/Rx behavior,
record the observable delivery, inactive-subscriber, replay, owner, cancellation, retry,
backpressure and callback-cleanup facts in `execution`; use `unknown` plus an executable validation
need when source evidence cannot resolve them.

The final document must conform to `migration_contract.schema.json` under `KMP shared contracts`, and must be validated with `validate_migration_artifacts.py` from that same directory:

```text
python3 <KMP shared contracts>/validate_migration_artifacts.py \
  --kind contract --source-root <Android source root> \
  <output>/.a2c/kmp-migration/migration_contract.json
```

For local development without prompt-provided paths, fall back to `../kmp-migration-orchestrator/assets`, `../kmp-migration-orchestrator/scripts`, and the migrator skill's `references` directory. Reading shared assets does not activate the orchestrator workflow.

## Hard gates

- Emit contract schema `3.0`. Every source-derived claim cites a hashed `sourceEvidence.id`; `sourceManifest` records revision, entry evidence, all reachable evidence, typed closure edges and unresolved references.
- When `uiContract.resources` declares an Android layout, `sourceEvidence` contains at least one `kind: layout|resource|xml` item backed by a concrete `res/layout/*.xml` path. ViewBinding/DataBinding field names or Java/Kotlin listeners alone are not layout evidence.
- UI parent/child grouping and initial visibility must come from XML, Compose/code-created view construction, or explicit runtime layout mutations. Listener registration proves an event binding, not UI topology.
- Every `uiContract.screens` item owns one recursive `root` plus typed `attachments` for drawers, dialogs, menus, overlays, headers, list rows and pager pages. Do not mix semantic actions or detached surfaces into the visual child hierarchy.
- Every node records structured source location, analysis status, view class, visibility, `layout.rawAttrs`/`resolvedAttrs`, presentation summaries, bindings, behavior-backed events, state-effect references, typed capabilities and recursive object children. XML-backed raw attrs exactly match source XML.
- `uiContract.layoutClosure` covers every in-scope `res/layout` evidence item and maps it to exact node ids across screen roots and attachments. The validator independently re-discovers `R.layout`, ViewBinding and XML layout references from `--source-root`.
- XML UI closure follows root layouts into includes, NavigationView headers, menu XML, dialog layouts, RecyclerView/ListView row XML, ViewHolder templates, styles, dimensions, colors, selectors and drawables. A selected-feature scope may set unrelated destinations out of scope, but it must not drop source layouts that define the selected feature's visible shell or list rows.
- A mapped layout cannot defer a transitive `<include>` as out of scope. Declare layout XML with `targetPolicy: compose_structure`; declare every in-scope non-layout resource with non-empty `usageNodeIds`, and link it back from each owning node's `presentation.resourceRefs`.
- Runtime-populated lists, grids, pagers and tab containers must expose their item/content provider through source-backed `bindings` or typed capabilities. An empty container node is not a complete UI contract.
- State machines express state-to-node property effects; typed navigation expresses destinations and arguments. Every node event/transition/navigation trigger references an existing typed behavior contract.
- Build a dependency DAG from Gradle modules plus Kotlin symbol/import/call dependencies, collapse strongly connected components, and emit `migrationTopology`. `slices` and `migrationTopology.orderedSliceIds` must be dependency-first and acyclic.
- Treat `slices[].dependsOn` as a blocking execution edge, not merely a reporting relationship. Split independent user-observable work so one external dependency cannot block unrelated slices. Do not create horizontal foundation/UI/data batches that cannot close through one observable production path.
- Make every slice gate executable by an independent checker: acceptance checks name their required targets, evidence and oracle; command-backed checks contain the exact discovered command. Do not depend on a runtime-specific Goal, hook, chat state or scheduler.
- Ensure every slice can reach exactly one loop terminal: all owned acceptance items independently PASS, or every unresolved item has a contract-backed external dependency decision. Agent difficulty, missing implementation and analysis budget are not external dependency decisions.
- Keep the index compact. For medium/large scopes, assign every slice to exactly one `contractShards` entry. Each detailed behavior uses typed triggers and inputs, an observed execution mode plus only source-backed optional execution details, stable-id evidence-to-evidence `callEdges`, stable-id source-backed `dataFlows`, observable outcomes, and stable-id effects with operation/value/source evidence. These ids are downstream coverage anchors and must remain stable.
- `targetCapabilities.executionMatrix` separately classifies compile, package, install and runtime for every required target. Executable gates have real commands; blocked gates have explicit blockers.
- UI coverage includes loading, content, empty, error, disabled and transient states when observable in source.
- High-risk XML/View layout behavior is captured in `uiContract.criticalLayoutContracts`, including runtime layout mutations and data/orientation variants; simple screens use an empty array.
- Behavior coverage includes trigger, inputs, branches, state mutation, side effects, observed execution/lifecycle semantics and expected result. Do not invent cancellation, ordering or retry requirements when the source and acceptance oracle do not contain them.
- Acceptance items contain typed subject references and typed checks with oracle, required targets and required evidence. Free-text validation clauses cannot satisfy the contract.
- When Harmony/OHOS is required and the target exposes MPCore `ArkUIViewController`/Compose back APIs, compile the selected scope's back semantics as capability `system.navigation.back`: Android dispatch sources, enabled/consumed conditions, overlay-to-root priority, installed MPCore surface, ArkTS entry, KMP owner, host/system fallback and runtime checks. Use `reuse_existing` only when those installed APIs are evidenced; never infer the route from a project name or another machine's sample.
- Resources distinguish source assets, target reusable assets and assets that require conversion.
  Preserve the source resource kind, name, evidence and usage nodes in the existing resource
  contract. For `targetPolicy: compose_resource`, make the owning UI acceptance oracle require a
  real Compose Resource file/accessor and kind-appropriate consumer; do not add a parallel visual
  contract or reduce the requirement to a runtime `resource:<id>` marker. Inspect drawable XML
  roots and close their transitive `@...`/`?...` attribute references; classify non-vector XML as
  conversion work rather than assuming every Android drawable XML is a portable CMP vector.
- Screenshot capture and pixel-level comparison are not part of this contract compiler. When requested, the standalone `kmp-ui-visual-aligner-node` consumes Android reference screenshots independently; this contract must not claim pixel parity.
- `platformContracts` closes host behavior for every required platform. For Harmony this includes capability-derived permissions, `module.json5`, explicit `windowPolicy`, system/navigation bars, inset ownership, IME behavior and runtime acceptance checks. Freeze the target's effective bundle name for the entire migration and never plan an Android-id rewrite; signing configuration stays outside the migration contract. Derive dynamic full-screen `transitions` from Android window/player callbacks and orientation evidence; never replace them with `fullscreenSupport: true`.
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
| [../kmp-migration-orchestrator/references/ui-tree-handoff.md](../kmp-migration-orchestrator/references/ui-tree-handoff.md) | Canonical UI-tree, layout-closure, implementation-mapping, and validation handoff | For every UI-bearing scope |
| [references/android-xml-analysis.md](references/android-xml-analysis.md) | XML/View and runtime-layout analysis rules | For XML-driven UI |
