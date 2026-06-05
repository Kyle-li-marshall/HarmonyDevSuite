---
name: kmp-migration-orchestrator
description: End-to-end orchestration for migrating a legacy Android project, module, feature, business flow, or named screen such as home/settings into a Kotlin Multiplatform project. Use when the user provides an Android source project path and a target KMP project path and wants complete or scoped migration that preserves UI, navigation, business logic, data flow, resources, API behavior, and runtime behavior, with the final KMP project compiling, running, and passing validation.
---

# KMP Migration Orchestrator

## Purpose

Use this skill as the single user-facing entry point for full Android-to-KMP migrations. It coordinates source analysis, target planning, migration implementation, build/test validation, remediation, and final reporting.

The user should only need to provide:

- `android_project_path`: legacy Android source project
- `kmp_project_path`: target Kotlin Multiplatform project
- Optional `scope`: project, module, feature, business flow, or named screens/pages

## Required Subskills

This is an orchestrator skill. Do not replace the specialized migration workflows with ad hoc single-agent work. Use these subskills in order:

1. `android-project-analyst-team`
   - Use first to analyze the legacy Android project.
   - Required output: SPEC package with PRD, design, verification criteria, and migration plan.
   - Do not start implementation until this phase has produced enough evidence to preserve source behavior.

2. `android-to-kmp-migrator-team`
   - Use second to implement the migration into the target KMP project.
   - Inputs: Android project path, KMP project path, and SPEC package from the analysis phase.
   - Required output: migration report, changed-file summary, and readiness status for validation.

3. `kmp-test-validator-team`
   - Use third after the migration phase reports ready for validation.
   - Inputs: Android project path, KMP project path, SPEC package, and migration report.
   - Required output: final validation report with build/test status, fidelity findings, remediation results, and remaining gaps.

If a required subskill is unavailable, state that clearly and continue only if its workflow can be followed from available local instructions. Do not silently skip a phase.

## Migration Scope

Default to `project` when the user does not specify a smaller scope.

Supported scopes:

- `project`: migrate the full Android application or requested app module.
- `module`: migrate one or more Gradle modules, such as `:account`, `:settings`, or `feature-home`.
- `feature`: migrate a business capability or flow, such as login, onboarding, payment, search, profile, home, or settings.
- `screen`: migrate named pages/screens, such as 首页, 设置页, Home, Settings, Detail, or Profile.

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

### 1. Normalize Inputs

Confirm both paths exist and identify:

- Android source root, Gradle wrapper, modules, package names, app entry points.
- KMP target root, Gradle wrapper, modules, source sets, runnable targets.
- Requested migration scope and its source entry points when scope is smaller than the full project.
- Existing git status for both projects before editing.

If either path is invalid or not the expected project type, stop and report the blocker.

### 2. Analyze The Android Source

Use `android-project-analyst-team` to run the Android project analysis workflow first. Require outputs equivalent to:

- Screen and navigation inventory.
- UI technology, themes, resources, images, strings, colors, dimensions, animations.
- Architecture, modules, Gradle setup, dependencies, DI, persistence.
- Network/API contracts, auth, data sources, serialization.
- Data flow, state propagation, reactive streams, lifecycle behavior.
- Business logic, control flow, edge cases, error branches.
- Migration SPEC package containing requirements, design, verification criteria, and implementation plan.

For scoped migrations, the SPEC must explicitly mark in-scope, out-of-scope, and required-supporting elements.

Use the source project as the ground truth whenever behavior is ambiguous.

### 3. Migrate Into The KMP Target

Use `android-to-kmp-migrator-team` to run the Android-to-KMP migration workflow using the Android analysis outputs and the KMP target path.

Enforce these implementation rules:

- Keep common logic in shared/common source sets when platform-neutral.
- Put Android-only or platform-specific behavior behind expect/actual, adapters, or existing target-platform boundaries.
- For HarmonyOS/OpenHarmony targets, dependency resolution must check the HarmonyOS KMP foundation library knowledge base before selecting versions or declaring required KMP libraries unsupported.
- Preserve UI structure, visual states, interaction behavior, navigation, loading/empty/error states, and resource usage.
- Preserve API contracts, local persistence semantics, data transforms, validation rules, and error handling.
- Reuse existing target project conventions before adding new architecture.
- Minimize dependency changes and justify each new or modified dependency.
- Review and fix each migration slice before moving to the next slice.
- For scoped migrations, prevent scope creep while still migrating required supporting contracts and shared resources.

Do not perform unrelated refactors or stylistic rewrites that are not required for parity.

### 4. Validate And Remediate

Use `kmp-test-validator-team` to run the post-migration validation workflow after the migration report indicates the project is ready for validation.

Validation must cover:

- Gradle build for relevant KMP modules and runnable targets.
- Source-set boundary correctness.
- UI fidelity against the Android source.
- Navigation and interaction flow parity.
- Business logic, data flow, API, persistence, and error behavior parity.
- Focused tests for migrated logic, adding minimal tests when coverage is missing.

If validation fails, apply targeted fixes and rerun the affected gate. Limit remediation loops only when the underlying workflow specifies a loop limit; otherwise continue until the project is either passing or blocked by a concrete external issue.

### 5. Final Report

Finish with a concise migration report containing:

- Android source path and KMP target path.
- Migration scope and resolved source entry points.
- Build/test commands executed and their results.
- Android-to-KMP mapping for UI, logic, resources, API/data, and platform-specific code.
- Files changed in the KMP target.
- Validation coverage and evidence.
- Known behavior differences, limitations, or external blockers.
- Remaining manual steps, or an explicit statement that none remain.

## User Prompt Shape

The user can invoke this skill with a short request such as:

```text
请把这个 Android 工程迁移到这个 KMP 工程，并保证迁移后可编译可运行，UI 和逻辑行为与原工程一致：
Android: /path/to/android
KMP: /path/to/kmp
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
