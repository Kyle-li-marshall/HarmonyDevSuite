---
name: kmp-migration-orchestrator
description: End-to-end orchestration for migrating a legacy Android project, module, feature, business flow, or named screen such as home/settings into a Kotlin Multiplatform project. Use when the user provides an Android source project path and a target KMP project path and wants complete or scoped migration that preserves UI, navigation, business logic, data flow, resources, API behavior, and runtime behavior, with the final KMP project compiling, running, and passing validation.
---

# KMP Migration Orchestrator

## Purpose

Use this skill as the single user-facing entry point for full or scoped Android-to-KMP migrations. Coordinate source analysis, target planning, migration implementation, build/test validation, remediation, and final reporting.

The user should only need to provide:

- `android_project_path`: legacy Android source project.
- `kmp_project_path`: target Kotlin Multiplatform project.
- Optional `scope`: project, module, feature, business flow, or named screens/pages.
- Optional `reference_kmp_project_path`: an existing KMP/CMP migration or reference implementation for the same Android source. When present, it is a first-class planning input, not just evaluation evidence.

## Reference Loading

Read references only when their condition applies:

| Reference | When to read |
|---|---|
| [references/artifact-contract.md](references/artifact-contract.md) | During pre-flight, artifact setup, report synthesis, and every phase gate that checks required files |
| [references/feature-tree-scope.md](references/feature-tree-scope.md) | During pre-flight when a mocked or generated `feature_tree.json` is available, or when the user selects a feature-tree page/group to migrate |
| [references/ui-tree-handoff.md](references/ui-tree-handoff.md) | When UI is in scope, before Phase 1 dispatch, and before passing artifacts into Phase 2/3 |
| [references/parity-contract.md](references/parity-contract.md) | When UI, navigation, interaction, business logic, state, data flow, persistence, or lifecycle behavior is in scope |
| [references/gate-enforcement.md](references/gate-enforcement.md) | Before every phase transition, in inline fallback mode, and whenever UI/logic fidelity evidence is checked |
| [references/harmonyos-targets.md](references/harmonyos-targets.md) | When the KMP target has HarmonyOS/OpenHarmony markers such as `ohosArm64()`, `ohosX64()`, `ohosMain`, `harmonyApp`, or `publish*BinariesToHarmonyApp` |
| [references/harmonyos-runtime-packaging.md](references/harmonyos-runtime-packaging.md) | When HarmonyOS/OpenHarmony markers exist and Phase 2 generates or Phase 3 validates `harmonyApp` packaging/runtime behavior |
| [references/kmp-networking-engine-compatibility.md](references/kmp-networking-engine-compatibility.md) | When source or target code uses HTTP clients, Ktor, Retrofit/OkHttp migration, generated API clients, WebSockets, downloads/uploads, auth refresh, or any `https://` path |
| [references/phase-gates.md](references/phase-gates.md) | Before pre-flight completion and every phase transition |

Keep `SKILL.md` as the orchestration skeleton. Detailed artifact contracts, UI tree handoff rules, HarmonyOS dependency rules, and gate templates live in references.

## Execution Model

Behave as the migration coordinator, not as the single worker for all analysis, implementation, validation, and remediation.

Primary responsibilities:

- Maintain the top-level orchestration ledger.
- Normalize inputs and decide phase gates.
- Dispatch bounded role/node work to subagents when subagent tooling is available and the user has authorized subagent, delegation, or parallel agent work.
- Review node outputs at the artifact level and perform targeted spot checks when needed.
- Synthesize required phase artifacts and the final report.

Subagents should perform detailed work:

- Source analysis and evidence collection.
- Target project analysis and migration planning.
- Bounded implementation slices with explicit file/module ownership.
- Build/test execution, failure classification, and targeted remediation.

Do not load every role file, workflow file, source evidence block, and build log into the main conversation context. Read only the instructions needed for the active phase/node, and use `.a2c/kmp-migration` artifacts as the durable handoff.

## Subagent And Fallback Policy

When subagent tooling is available and the user has authorized subagent, delegation, or parallel agent work, run the required team roles as real subagent tasks. Each subagent task must receive:

- Active phase and role/node name.
- Android and KMP project paths.
- Scope and target matrix.
- Relevant artifact paths under `.a2c/kmp-migration`.
- Explicit output file path under `.a2c/kmp-migration/nodes/<phase>/`.
- File/module ownership when code changes are allowed.

Each subagent must return only a concise summary plus artifact paths. Large source excerpts, raw logs, and full analysis bodies must be written to `.a2c/kmp-migration`, not pasted into the main conversation.

If subagent tooling is unavailable or not authorized, enter `inline fallback mode`:

- State explicitly that the team is running as inline fallback, not as real parallel subagents.
- Preserve the same role order, gates, and required artifacts.
- Write all node reports and logs to `.a2c/kmp-migration`.
- Do not claim parallel team execution occurred.
- For large projects, consider narrowing scope or pausing at a phase gate when context risk becomes material.

## Required Subskills

Use these subskills in order. Do not replace the specialized workflows with ad hoc single-agent work.

1. `android-project-analyst-team`
   - Analyze the legacy Android project.
   - Required output: SPEC package with PRD, design, verification criteria, migration plan, and `ui_tree.json` when UI tree generation is applicable.
   - Do not start target implementation until Phase 1 has enough evidence to preserve source behavior.

2. `android-to-kmp-migrator-team`
   - Implement the migration into the target KMP project.
   - Inputs: Android project path, KMP project path, SPEC package, scope, target matrix, Phase 1 node reports, and UI tree contract when UI is in scope.
   - Required output: migration report, changed-file summary, source-to-target mapping, and readiness status for validation.

3. `kmp-test-validator-team`
   - Validate after the migration report says `ready_for_validation: true`.
   - Inputs: Android project path, KMP project path, SPEC package, migration report, target matrix, and UI tree contract when UI is in scope.
   - Required output: final validation report with build/test status, fidelity findings, remediation results, and remaining gaps.

If a required subskill is unavailable, state that clearly and continue only if its workflow can be followed from available local instructions. Do not silently skip a phase.

## Migration Scope

Default to `project` when the user does not specify a smaller scope.

Supported scopes:

- `project`: migrate the full Android application or requested app module.
- `module`: migrate one or more Gradle modules, such as `:account`, `:settings`, or `feature-home`.
- `feature`: migrate a business capability or flow, such as login, onboarding, payment, search, profile, home, or settings.
- `screen`: migrate named pages/screens, such as 首页, 设置页, Home, Settings, Detail, or Profile.

For `project` scope:

- Treat `project` as a request for full-application parity, not as permission to perform one unbounded implementation pass.
- During pre-flight and Phase 1, estimate project size and migration complexity from modules, entry points, screen/navigation count, UI technology mix, adapter/item-template count, resource/theme graph size, platform API inventory, persistence/network/player/background capabilities, and declared targets.
- If the project is large or has high-risk cross-cutting capabilities, create `.a2c/kmp-migration/scope-slicing-plan.json` and migrate through business slices instead of a single whole-project implementation pass.
- A project is considered too large for one pass when any of these are true: many independently navigable screens/flows, multiple Gradle modules or feature packages, multiple UI technologies, heavy adapter-driven UI, non-trivial resource/theme inheritance, platform APIs beyond simple UI, player/download/background/notification/file/database capabilities, or expected context/build feedback would make failures hard to isolate.
- Business slices should be user-visible, source-backed units such as app shell/navigation/theme, drawer/sidebar, home/feed, search, detail, settings, playback, downloads/background, and shared infrastructure needed by those flows.
- Each slice must have explicit entry points, in-scope and out-of-scope boundaries, required-supporting elements, artifact paths, dependency relationships, target matrix impact, and validation commands.
- Do not start Phase 2 for a large `project` scope until the slicing plan exists and the first slice has passed the normal Phase 1 evidence gates.
- Mark full `project` migration complete only after every required slice has passed Phase 2 and Phase 3 gates, or remaining slices are recorded as concrete blockers/accepted exclusions with user-visible impact.

For `module`, `feature`, or `screen` scopes:

- Analyze enough of the full Android project to discover dependencies, entry points, navigation, shared resources, state owners, API calls, persistence, and platform APIs used by the requested scope.
- Implement only the requested scope plus the minimum necessary shared code, adapters, resources, and dependencies required for correctness and compilation.
- Preserve all behavior reachable from the requested scope, including upstream parameters, downstream navigation effects, loading/empty/error states, analytics or side effects if present, and edge cases.
- Keep non-requested features unchanged unless a small shared change is required to compile or integrate the migrated scope.
- Do not use temporary mocks to hide missing dependencies. If a dependency is outside the requested scope, either migrate the required boundary contract, adapt to existing KMP code, or report a concrete blocker.
- The target KMP project must remain compilable and runnable even for scoped migrations.

If the user names a business concept or page in natural language, map it to source evidence before implementing. Search routes, screen classes, Compose functions, XML layouts, fragments, activities, ViewModels, navigation graphs, resources, and tests to confirm the scope.

## Required Outcome

Produce a target KMP project that is:

- Behaviorally equivalent to the Android source for UI, navigation, state, logic, data flow, resources, API behavior, persistence, errors, and lifecycle-sensitive behavior.
- Compilable and runnable through the target project's normal Gradle entry points.
- Validated with build commands and focused tests or manual evidence where automated tests are not possible.
- Documented with source-to-target mapping, validation results, known limitations, and remaining manual steps if any.

Do not treat migration as complete while the target project fails to compile, contains unexplained TODOs/mocks, or has unverified behavior differences.

## Workflow

### Pre-Flight: Normalize Inputs

Read [references/artifact-contract.md](references/artifact-contract.md), [references/phase-gates.md](references/phase-gates.md), and [references/gate-enforcement.md](references/gate-enforcement.md).

Confirm:

- Android source root, Gradle wrapper, modules, package names, app entry points.
- KMP target root, Gradle wrapper, modules, source sets, runnable targets.
- Requested migration scope and source entry points.
- If a mocked/generated `feature_tree.json` is available, read [references/feature-tree-scope.md](references/feature-tree-scope.md), store or reference it at `.a2c/kmp-migration/nodes/preflight/feature_tree.json`, present/select the requested tree node, and write `.a2c/kmp-migration/nodes/preflight/feature_scope_selection.json`.
- Treat `feature_tree.json` as the selectable scope tree only. It is not a substitute for source-backed Phase 1 analysis. Any node without children is a feature leaf; selected non-leaf nodes expand to all descendant feature leaves.
- When feature-tree scoping is used, write or consume `.a2c/kmp-migration/nodes/preflight/scope_binding.json` before Phase 1. Treat it as the hard scoped execution boundary for selected leaves, ancestor context, primary source files, direct dependencies, and validation mode.
- For `project` scope, whether the project can be migrated as one bounded pass or must be decomposed into business slices; record the decision and evidence in `.a2c/kmp-migration/scope-slicing-plan.json` when slicing is required.
- Existing git status for both projects before editing.
- Project-level artifact root at `<kmp_project_path>/.a2c/kmp-migration`, or documented fallback artifact root.
- If `reference_kmp_project_path` is provided or the benchmark contract names a `reference.repo`, analyze it before Phase 2 and write `.a2c/kmp-migration/nodes/preflight/reference_kmp_blueprint.json` plus `.a2c/kmp-migration/nodes/preflight/reference_kmp_blueprint.md`.

Build the target matrix:

- All declared non-Harmony targets are `required` by default, including Android and iOS targets.
- If HarmonyOS/OpenHarmony markers exist, read [references/harmonyos-targets.md](references/harmonyos-targets.md) and [references/harmonyos-runtime-packaging.md](references/harmonyos-runtime-packaging.md), then apply their target matrix, dependency, packaging, and runtime consistency rules.

If either path is invalid or not the expected project type, stop and report the blocker.

Apply the pre-flight exit gate from [references/phase-gates.md](references/phase-gates.md).

### Phase 1: Analyze The Android Source

Use `android-project-analyst-team`.

Read [references/ui-tree-handoff.md](references/ui-tree-handoff.md) and [references/gate-enforcement.md](references/gate-enforcement.md) before dispatch when UI is in scope. Read [references/parity-contract.md](references/parity-contract.md) when UI, navigation, interaction, business logic, state, data flow, persistence, or lifecycle behavior is in scope. Read [references/kmp-networking-engine-compatibility.md](references/kmp-networking-engine-compatibility.md) when networking or any `https://` path is in scope.

Require outputs equivalent to:

- Screen and navigation inventory.
- UI technology, themes, resources, images, strings, colors, dimensions, animations.
- Structured `ui_tree.json` and `ui_tree.schema.json` when UI tree generation is applicable.
- `ui_parity_matrix.json` for every UI-bearing scope, covering source-backed screens, visual states, resources, interactions, navigation effects, data bindings, and verification expectations.
- Field-level source-to-renderer chains in `ui_parity_matrix.json.data_bindings` for visible data fields, including source producer/binding method, target model/state field, target presentation boundary, renderer component, and expected render behavior.
- `logic_behavior_contract.json` for every behavior-bearing scope, covering source-backed triggers, preconditions, inputs, decision points, expected outputs, side effects, async/lifecycle behavior, error matrix, and verification expectations.
- `modifierFlow` contracts in `ui_tree.json` for UI composite/wrapper nodes where parent modifiers, scaffold padding, insets, size, scroll, or content padding flow through multiple layers.
- Architecture, modules, Gradle setup, dependencies, DI, persistence.
- Network/API contracts, auth, data sources, serialization.
- Networking engine/TLS requirements for required native targets when HTTP/Ktor/Retrofit/OkHttp/API clients are in scope.
- Data flow, state propagation, reactive streams, lifecycle behavior.
- Business logic, control flow, edge cases, error branches.
- SPEC package containing requirements, design, verification criteria, and implementation plan.

For scoped migrations, the SPEC must explicitly mark in-scope, out-of-scope, and required-supporting elements.

Use the source project as ground truth whenever behavior is ambiguous.

In multi-agent mode, dispatch `ui-analyst`, `architecture-analyst`, `ecosystem-analyst`, and `api-analyst` as parallel subagents when possible. Dispatch `resource-analyst`, `dataflow-analyst`, and `logic-analyst` after their required inputs exist. Each node writes its report under `.a2c/kmp-migration/nodes/phase1/`.

Keep the top-level ledger item exactly as:

```text
[•] Phase 1: Analyze Android source (android-project-analyst-team)
```

Apply the Phase 1 exit gate from [references/phase-gates.md](references/phase-gates.md).

### Reference KMP Blueprint Gate

When a paired KMP/CMP reference project exists, do not start Phase 2 until a reference KMP blueprint has been produced and accepted.

The blueprint must record:

- Which source-backed capabilities the reference places in `commonMain`, including UI, ViewModels/state holders, repositories/use cases, parsers, DTOs, serialization, resource strings, and tests.
- How the reference isolates platform behavior in `androidMain`, `iosMain`, or other source sets: DI modules, HTTP engines, file/storage adapters, permissions, app entry points, resources, and lifecycle hooks.
- The reference dependency strategy by source set, including Ktor/OkHttp/Darwin/SQLDelight/Koin/Compose libraries and any test dependencies.
- The reference test strategy: common tests, platform tests, mock engines/fakes, and behavior IDs covered.
- The target delta for every required target not present in the reference, especially `ohosArm64`: required `expect/actual`, adapter, engine, dependency, runtime package, or blocker decision.
- A mapping from Android source behavior IDs to reference KMP evidence and planned target evidence.

Use the Android source as the behavior ground truth and the reference KMP project as the preferred ground truth for KMP expression. If they disagree, record the conflict with source and reference evidence before implementation.

The blueprint gate fails if:

- A reference project exists but the blueprint is missing.
- A core in-scope reference `commonMain` behavior is not mapped to the target plan.
- A required target such as `ohosArm64` is planned as unavailable without a concrete blocker and user-visible impact.
- Platform adapters, dependency choices, or tests are left to be discovered during implementation rather than planned up front.

### Phase 2: Migrate Into The KMP Target

Use `android-to-kmp-migrator-team`.

Read [references/ui-tree-handoff.md](references/ui-tree-handoff.md) when UI is in scope. Read [references/kmp-networking-engine-compatibility.md](references/kmp-networking-engine-compatibility.md) when networking or any `https://` path is in scope. Read [references/harmonyos-targets.md](references/harmonyos-targets.md) and [references/harmonyos-runtime-packaging.md](references/harmonyos-runtime-packaging.md) when HarmonyOS/OpenHarmony markers exist.
Read [references/gate-enforcement.md](references/gate-enforcement.md) before accepting Phase 1 artifacts or starting implementation.

Dispatch inputs must include:

- Android project path.
- KMP target project path.
- SPEC package paths from `.a2c/kmp-migration/spec/`.
- Migration scope and target matrix.
- `.a2c/kmp-migration/nodes/preflight/feature_scope_selection.json` when feature-tree scoping is used.
- `.a2c/kmp-migration/nodes/preflight/scope_binding.json` when feature-tree scoping is used; Phase 2 must not migrate unrelated sibling pages or full-project behavior outside this binding.
- `.a2c/kmp-migration/nodes/preflight/reference_kmp_blueprint.json` and `.a2c/kmp-migration/nodes/preflight/reference_kmp_blueprint.md` when a reference KMP project exists.
- Phase 1 node report paths from `.a2c/kmp-migration/nodes/phase1/`.
- UI tree contract paths from `.a2c/kmp-migration/nodes/phase1/ui_tree.json` and `.a2c/kmp-migration/nodes/phase1/ui_tree.schema.json` when UI is in scope.
- `harmonyos_kmp_foundation_libraries_path` when required by [references/harmonyos-targets.md](references/harmonyos-targets.md).

Implementation rules:

- Keep common logic in shared/common source sets when platform-neutral.
- Follow the reference KMP blueprint for `commonMain` placement, source-set boundaries, dependency strategy, and tests unless the migration report documents a source-backed reason to diverge.
- For required targets that the reference KMP project does not support, implement equivalent platform actuals/adapters where feasible. If impossible, record a concrete blocker with dependency/runtime evidence and user-visible impact; do not silently replace core behavior with an unavailable stub.
- For UI-bearing incremental scopes, implement in this order: source-backed state/render contract, thin fixture-backed logic sufficient to render the target UI states, early compile gate, screenshot visual alignment when Android reference screenshots exist, full business/data logic fill, then final validation/package gates.
- Thin fixture-backed logic is temporary migration scaffolding only. It must be named in `thin_ui_logic_contract.json`, replaced by source-backed logic before completion, or reported as a concrete blocker/accepted difference with user-visible impact.
- If no Android reference screenshot is provided for a UI-bearing incremental scope, record `visual_alignment_status: SKIPPED_NO_REFERENCE_SCREENSHOT` instead of claiming visual parity.
- Put Android-only or platform-specific behavior behind expect/actual, adapters, or existing target-platform boundaries.
- Preserve UI structure, visual states, interaction behavior, navigation, loading/empty/error states, and resource usage.
- Use the SPEC plus `ui_tree.json` as the structured UI contract for UI-bearing scopes.
- Use `ui_parity_matrix.json` and `logic_behavior_contract.json` as the source-backed parity contracts. Every parity ID must be implemented, reused from existing target behavior, explicitly out of scope, blocked, or accepted as a documented difference.
- When feature-tree scoping is used, use `feature_scope_selection.json` as the selected-feature coverage ledger. Every selected feature leaf must be implemented, reused, blocked, out of scope, or accepted as a documented difference before validation.
- Implement visible data bindings through the full source-to-renderer chain. Parsing, storing, or mapping a field such as a thumbnail URL into target state is not implemented UI parity unless a target renderer consumes it; classify missing renderer consumption as `parsed_but_not_rendered`.
- Do not apply the no-fake-data rule to skip rendering real source-equivalent fields already available in the migrated model. Rendering those fields is required parity work, not fake-data generation.
- Preserve source modifier ownership. Do not pass the same parent modifier, scaffold padding, insets, fill/size, or scroll constraint to both a wrapper and descendant unless the source-backed `modifierFlow` contract explicitly allows it.
- Preserve API contracts, local persistence semantics, data transforms, validation rules, and error handling.
- For Ktor/network migrations, do not hard-code `HttpClient(CIO)` in `commonMain` when iOS, HarmonyOS, or other Kotlin/Native targets are required. Use target-aware engine selection and verify native TLS support.
- Reuse existing target project conventions before adding new architecture.
- Minimize dependency changes and justify each new or modified dependency.
- For HarmonyOS/OpenHarmony targets, generate `harmonyApp` packaging files from KMP target declarations instead of template defaults, and run the HarmonyOS runtime/package consistency gate after `publish*BinariesToHarmonyApp`.
- Review and fix each migration slice before moving to the next slice.
- Prevent scoped migration scope creep while still migrating required supporting contracts and shared resources.

Do not perform unrelated refactors or stylistic rewrites that are not required for parity.

Keep the top-level ledger item exactly as:

```text
[•] Phase 2: Migrate into KMP target (android-to-kmp-migrator-team)
```

Place implementation slices only under `Current Phase 2 Internal Plan`.

Apply the Phase 2 exit gate from [references/phase-gates.md](references/phase-gates.md).

### Phase 3: Validate And Remediate

Use `kmp-test-validator-team` only after the migration report contains `ready_for_validation: true`.

Read [references/ui-tree-handoff.md](references/ui-tree-handoff.md) when UI is in scope. Read [references/kmp-networking-engine-compatibility.md](references/kmp-networking-engine-compatibility.md) when networking or any `https://` path is in scope. Read [references/harmonyos-runtime-packaging.md](references/harmonyos-runtime-packaging.md) when HarmonyOS/OpenHarmony markers exist.
Read [references/gate-enforcement.md](references/gate-enforcement.md) before validation and before the Phase 3 exit gate.

Validation must cover:

- Gradle build for relevant KMP modules and runnable targets.
- Feature-tree selected feature validation when `feature_scope_selection.json` exists, using selected feature leaves plus `ui_parity_matrix.json` and `logic_behavior_contract.json` to generate or map validation cases.
- Scoped fast validation against `scope_binding.json` when feature-tree scoping is used; run full platform validation only when shared platform wiring changed, platform actuals/packaging changed, or final complete migration status is claimed.
- HarmonyOS package/runtime consistency after `publish*BinariesToHarmonyApp` when HarmonyOS/OpenHarmony markers exist.
- HAP packaging when `harmonyApp` exists and `hvigorw` or `hvigor` is available. If packaging cannot run, record the exact blocker such as missing hvigor/DevEco SDK/HarmonyOS SDK/signing config/Node runtime; do not report HarmonyOS package validation as complete without a HAP status.
- Source-set boundary correctness.
- UI fidelity against the Android source and `ui_tree.json` when available.
- UI parity against `ui_parity_matrix.json`, including required visual states, resources, interactions, navigation effects, and data-bound state changes.
- Field-level renderer consumption for visible data bindings, including source producer/binding method -> target repository/API/model field -> state holder -> Compose parameter or presentation boundary -> renderer component. `parsed_but_not_rendered` fields must route to remediation or be recorded as concrete blockers/accepted differences with impact.
- Logic parity against `logic_behavior_contract.json`, including triggers, decision branches, error cases, side effects, lifecycle/async behavior, and expected outputs.
- Visual evidence for UI-bearing scopes, using screenshots, visual diffs, or explicit manual evidence paths per screen/state. Without visual evidence, UI fidelity cannot be reported as `PASS`.
- Layout equivalence for modifier flow, especially duplicate padding/fill/inset/scroll propagation after container substitutions.
- Navigation and interaction flow parity.
- Business logic, data flow, API, persistence, and error behavior parity.
- Native networking engine compatibility for required iOS/HarmonyOS/Kotlin Native targets, including Ktor engine/TLS selection and HTTPS smoke/manual validation plan when feasible.
- Focused tests for migrated logic, adding minimal tests when coverage is missing.

Build/test raw logs must be stored under `.a2c/kmp-migration/logs/build/` and `.a2c/kmp-migration/logs/tests/`. Node summaries must be stored under `.a2c/kmp-migration/nodes/phase3/`.

If validation fails, apply targeted fixes and rerun the affected gate. Limit remediation loops only when the underlying workflow specifies a loop limit; otherwise continue until the project is either passing or blocked by a concrete external issue.

Keep the top-level ledger item exactly as:

```text
[•] Phase 3: Validate, build, and remediate (kmp-test-validator-team)
```

Place build failures, test failures, and remediation tasks only under `Current Phase 3 Internal Plan`.

Apply the Phase 3 exit gate from [references/phase-gates.md](references/phase-gates.md).

### Phase 4: Final Report

Read [references/artifact-contract.md](references/artifact-contract.md) and [references/phase-gates.md](references/phase-gates.md).

Write the final report to:

```text
.a2c/kmp-migration/reports/final-report.md
```

The final report must be synthesized from project-level artifacts, not conversation memory alone.

The final report must reconcile `Remaining Work`, known gaps, and limitations against Phase 3 validation. Any in-scope remaining work that is not a concrete external blocker or accepted difference with source evidence and user-visible impact makes the final migration status `INCOMPLETE`; do not present the migration as complete.

Keep the top-level ledger item exactly as:

```text
[•] Phase 4: Final migration report
```

Apply the Phase 4 exit gate from [references/phase-gates.md](references/phase-gates.md).

## User Prompt Shape

The user can invoke this skill with:

```text
请使用 $kmp-migration-orchestrator 将 Android 工程迁移到 KMP 工程。

Android 工程路径：/path/to/android
KMP 工程路径：/path/to/kmp
Scope: project
迁移范围：整个应用 app
目标平台矩阵：Android、iOS、HarmonyOS 均为 required target

最终目标：
产物必须是 Android + iOS + HarmonyOS 三端都能编译、运行、UI 一致、行为一致的 KMP 代码。

硬性要求：
- 所有用户界面必须用 Compose Multiplatform 在 commonMain 实现，三端共享同一套 UI。
- 原 Android 工程中的 XML/ViewBinding/Android View UI 必须等价重写为 Compose Multiplatform，不得只保留在 androidMain。
- commonMain 只能放跨平台 UI、跨平台状态、跨平台业务逻辑和平台无关模型，不得依赖 android.*、UIKit/AVFoundation、ohos 等平台专有 API。
- 平台专有能力，包括网络、数据库、播放器、文件、通知、权限、系统服务等，必须通过 expect/actual 或目标工程已有平台抽象拆分到各端 actual 实现。
- 网络层不得继续使用 JVM-only 库作为 shared 实现；如原工程使用 OkHttp/Retrofit 等 JVM-only 方案，应迁移为 Ktor 多平台或给出等价多平台替代。
- 其他 JVM-only/Android-only 依赖必须替换为多平台库、expect/actual 封装，或记录为明确 blocker，不得只让 Android 可用。
- 播放器等无统一跨端库的能力：Android 用 ExoPlayer/Media3，iOS 用 AVPlayer，HarmonyOS 用 ohplayer/AVPlayer，通过 expect/actual 暴露统一接口。
- UI、导航、交互、状态、业务逻辑、数据流、资源、API 行为、持久化、错误处理必须与原 Android 工程等价，并在三端保持一致。
- 三端中任意一端编译失败、运行入口不可用、或关键 UI/行为未验证，均视为迁移未完成。
- 不得用临时 mock、TODO、空实现、未解释的占位代码掩盖缺失逻辑；确实无法跨端实现的依赖必须列出源码证据、影响范围和后续方案。
- 按编排流程执行：先完整分析 Android 工程，包括 UI 技术栈、ui_tree.json、modifierFlow、依赖和平台 API；再迁移；最后分别对 Android、iOS、HarmonyOS 构建/验证并修复。

完成后请给出：
- 迁移范围
- commonMain 文件清单
- Android/iOS/HarmonyOS 各端 actual 文件清单
- 三端各自的构建/验证命令与结果
- 已重写的 UI 屏幕映射，包含原 XML/ViewBinding/Compose 到 Compose Multiplatform 的对应关系
- source-to-target 映射
- 已知差异、未解决 blocker 或剩余人工步骤
```

Scoped examples:

```text
请只迁移首页和设置页，并保证目标 KMP 工程仍然可编译可运行：
Android: /path/to/android
KMP: /path/to/kmp
Scope: screen
Screens: 首页, 设置页
```

```text
请迁移 account 模块：
Android: /path/to/android
KMP: /path/to/kmp
Scope: module
Modules: :account
```

If the user provides only two paths without labels, infer the legacy Android project and target KMP project from Gradle/project structure. Ask a concise clarification only if inference is unsafe.
