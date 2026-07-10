# BiFrostEco-KMP Shell Template

This is the default target shell for benchmark migrations that need Android, iOS, and HarmonyOS targets, with ohosArm64 as the required benchmark target.

Default zip template:

```text
Platform/backend/benchmarks/kmp-migration-bench/templates/BiFrostEco-KMP-template-0.2.0-OH.zip
```

Original user-provided zip is preserved as:

```text
Platform/backend/benchmarks/kmp-migration-bench/templates/kmp-shell.original.zip
```

The clean zip was derived from a local user-provided archive:

```text
kmp-shell.zip
```

The older generated project directory was used only during local template preparation and is not required for benchmark execution.

The template was generated from the locally installed `BifrostEco-KMP 0.2.0-OH` Android Studio plugin via the local `bifrosteco-kmp-shell-mcp` generator.

## Why Use This Instead Of A Plain KMP Wizard Template

The benchmark suite needs to evaluate the real target shape used by our migration skills, including HarmonyOS/OpenHarmony source sets and packaging tasks. A plain Kotlin Multiplatform wizard project does not provide that.

This shell includes:

- `composeApp/src/commonMain`
- `composeApp/src/androidMain`
- `composeApp/src/iosMain`
- `composeApp/src/ohosMain`
- `iosApp`
- `harmonyApp`
- `ohosArm64()` and `ohosX64()` targets
- `publishDebugBinariesToHarmonyApp`
- `publishReleaseBinariesToHarmonyApp`

## Validation Performed

```text
npm run smoke
unzip BiFrostEco-KMP-template-0.2.0-OH.zip
./gradlew projects
```

Both passed. `./gradlew projects` reports non-blocking Kotlin hierarchy and cinterop commonization warnings.

The clean zip excludes machine-local and cache files from the supplied archive:

- `__MACOSX`
- `.gradle`
- `.idea`
- `local.properties`
- `.DS_Store`
- `._*`
- `harmonyApp/.hvigor`
- `harmonyApp/oh_modules`
- `harmonyApp/entry/oh_modules`

## Generation Command

The remote repository does not require the generator to be installed. Benchmark runs consume the checked-in clean zip directly. Regenerate the zip only when intentionally updating the BiFrostEco shell template.

## Benchmark Integration

For each benchmark run:

1. Unzip `Platform/backend/benchmarks/kmp-migration-bench/templates/BiFrostEco-KMP-template-0.2.0-OH.zip` into the run target directory.
2. Rename root project and package if needed.
3. Run `./gradlew projects` before migration.
4. Apply migrated code only after the shell validates.
5. Run the ohosArm64 gate as the hard benchmark target; run Android/iOS/ohosX64 gates only when useful as reference signals.
