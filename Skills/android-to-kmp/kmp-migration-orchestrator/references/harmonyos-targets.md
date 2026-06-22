# HarmonyOS / OpenHarmony Targets

Read this reference during pre-flight target matrix detection and Phase 2 dependency resolution when HarmonyOS/OpenHarmony markers are present.

Also read [harmonyos-runtime-packaging.md](harmonyos-runtime-packaging.md) when `harmonyApp` or `publish*BinariesToHarmonyApp` is present. Dependency compatibility alone is not enough to declare HarmonyOS migration readiness.

## Detection Markers

Treat the target as HarmonyOS/OpenHarmony-aware if project files contain any of:

- `ohosArm64()`
- `ohosX64()`
- `ohosMain`
- `harmonyApp`
- `publish*BinariesToHarmonyApp`

## Target Matrix Defaults

- All declared non-Harmony targets are `required` by default, including Android and iOS targets.
- `ohosArm64` is `required` by default for physical-device deployment.
- `ohosX64` is `ignored_unless_requested` unless the user explicitly requests simulator/x64 support.
- Required compile gates do not imply running every platform's native test binary by default.
- Validation gates must separate compile, package/runtime, and test gates.

Dependency compatibility gates must evaluate only required targets. Unsupported optional targets must not cause behavior downgrades, replacement of real implementations, or stubbed APIs.

## Required Knowledge Base

When HarmonyOS/OpenHarmony markers are present, Phase 2 must pass:

```text
harmonyos_kmp_foundation_libraries_path
```

Its value must be the absolute path to:

```text
android-to-kmp-migrator-team/references/harmonyos-kmp-foundation-libraries.md
```

If the path cannot be resolved to an existing file, Phase 2 dependency resolution is `BLOCKED`. Do not dispatch `dependency-resolver` without this path for HarmonyOS/OpenHarmony targets.

## Dependency Resolution Rules

For HarmonyOS/OpenHarmony targets:

- Classify `ohosArm64()`, `ohosX64()`, and `harmonyApp` targets as HarmonyOS KMP.
- Check the HarmonyOS KMP foundation library knowledge base before selecting versions or declaring required KMP libraries unsupported.
- For target-sensitive libraries used by `commonMain`, `ohosMain`, or HarmonyOS-reachable code, use the knowledge-base coordinate/version when available.
- Dependency resolution must fail if target-sensitive versions are generated without `references/harmonyos-kmp-foundation-libraries.md` as `Version source` when a matching knowledge-base coordinate exists.

Target-sensitive libraries include Ktor, Coil, kotlinx serialization, kotlinx coroutines, Compose Multiplatform, Okio, SQLDelight, Koin, and image/network/storage libraries.

## Packaging And Runtime Trap Index

Known HarmonyOS runtime/package consistency failures that must be checked by the runtime packaging gate. The last three are examples of broader runtime compatibility contracts, not one-off checks:

- `build-profile.json5` template ABI defaults include `x86_64` while the required KMP HarmonyOS target only publishes `ohosArm64`.
- `publish*BinariesToHarmonyApp` copies source `.xml` resources into `rawfile` instead of converted `.cvr` resources.
- `publish*BinariesToHarmonyApp` succeeds but no HAP packaging command is attempted, so HarmonyOS app assembly/signing/toolchain errors are hidden.
- `NativeSqliteDriver` receives a database name containing a path separator.
- HarmonyOS database base path uses the current working directory instead of app-context writable storage.
- WorkManager is kept reachable on HarmonyOS without a verified Room-compatible dependency path.
- Ktor `CIO` is kept reachable for HarmonyOS native `https://` traffic without exact TLS provider evidence, causing runtime failures such as `tls sessions are not supported on native platform`.
- HarmonyOS native link relies on an unavailable sysroot `libsqlite3` instead of a bundled SQLite library.

Abstract contracts behind those examples:

- Platform writable storage contract: all HarmonyOS-reachable file writes use platform-owned writable roots and correct filename/basePath/URI parameter split.
- Transitive runtime dependency contract: Android/high-level APIs are not kept reachable unless direct and implicit runtime dependencies are verified for required HarmonyOS targets.
- Native networking engine contract: HTTP/Ktor engines reachable on HarmonyOS native targets must have verified HTTPS/TLS support; `HttpClient(CIO)` is not accepted as the default native HTTPS path without target-specific evidence.
- Native system library contract: native/cinterop dependencies verify required sysroot libraries and symbols at link/package time, or use bundled/replaced implementations or blockers.
