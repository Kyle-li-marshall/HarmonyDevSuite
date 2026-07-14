# Bench KMP Template 0.3.0 Upgrade Design

## Goal

Upgrade only the reusable KMP benchmark template ZIP from the BiFrostEco 0.2.0 dependency line to the 0.3.0 line. Existing benchmark run workspaces, including `task-559754c9`, remain unchanged.

## Template responsibility

The new ZIP must:

- retain the current clean `kmp-shell/` archive layout and Harmony application host;
- align Kotlin, Compose Multiplatform, coroutines, atomicfu, and other BiFrost-patched baseline dependencies to verified 0.3.0 coordinates;
- retain the EazyTec Maven repository and the existing Android, iOS, `ohosArm64`, and `ohosX64` targets;
- preserve current packaging, signing, fullscreen, and Harmony host behavior;
- fix the ArkTS host page lifecycle by forwarding both `onPageShow()` and `onPageHide()` from `Index.ets` to the initialized `ArkUIViewController`;
- pass clean extraction, Gradle project discovery, Android compilation, OHOS link, and HAP packaging checks.

The suite and template metadata must reference the new ZIP. The old ZIP may remain as an explicit rollback artifact but must no longer be selected by new benchmark runs.

## Generated networking responsibility

The template must not add Ktor networking to every generated project. During migration code generation, a network-bearing scope must:

1. classify HTTP transport separately from an Android/JVM-only business SDK;
2. define a narrow platform-neutral transport or repository boundary in shared code;
3. add `io.ktor:ktor-client-cio:3.3.3-0.3.0` only to the supported OHOS ARM64 source set when selected;
4. generate the OHOS implementation and required `ohos.permission.INTERNET` declaration;
5. run compile/link checks followed by a device HTTP smoke test before claiming production networking;
6. report an unavailable JVM SDK separately from HTTP transport availability.

Ktor must not be placed in shared `ohosMain` while its patched artifacts do not provide the required `ohosX64` variants, because that would break the template's simulator target.

## Validation

Automated contract tests must verify that new benchmark preparation selects the 0.3.0 ZIP, that the archive contains aligned version coordinates, and that `Index.ets` contains guarded `controller.onPageShow()` and `controller.onPageHide()` forwarding. Migration skill tests must verify that network capability analysis selects the catalogued Ktor CIO coordinate without treating it as a template-wide dependency.

The upgraded archive is accepted only after a freshly extracted copy passes the same build and packaging gates used by benchmark targets.
