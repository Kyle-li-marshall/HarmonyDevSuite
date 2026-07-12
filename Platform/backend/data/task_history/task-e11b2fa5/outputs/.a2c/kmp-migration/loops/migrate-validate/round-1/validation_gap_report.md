# Validation Gap Report — Content Settings (设置 > 内容)

**Node**: validate (kmp-test-validator-team)  
**Loop**: migrate-validate  
**Round**: 1  
**Date**: 2026-07-11  
**Scope**: 4 selected content-settings leaves (设置 > 内容 > 内容 / 应用语言 / 默认内容语言 / 默认内容国家)

---

## 1. Final Verdict

**`NEEDS_MIGRATION_FIX`** — `project_status: partial`

All 4 selected content-settings leaves are implemented in the actual target tree with **real data, real persistence, and real locale-resolution logic** — no stub/placeholder/`emptyList`/default-only data paths were found. The validate node **remediated 3 confirmed code/build defects** during this round; after remediation **every build gate passes** (commonMain, androidMain, ohosMain, iosMain, native test compile, 306 unit tests, clean harmonyApp HAP).

A strict `PASSED` is blocked because the **upstream migration reports contain two inaccuracies** that must be corrected by the migration agent before the reports agree with the actual target tree:

1. **Resource counts overstated** — reports claim 98/81/249 entries; the actual target tree (and actual Android source) contain 97/80/248. Actual source↔target parity still holds; only the stated counts are wrong.
2. **Build status overstated** — reports claimed `ohosCompile verified via HarmonyOS HAP build`, but the HAP build compiles ArkTS only and does **not** compile the Kotlin/Native `ohosMain` source set. The real `compileKotlinOhosArm64` and `compileKotlinIosArm64` tasks **FAILED** on code defects that the validate remediator has now fixed.

---

## 2. Build / Package Status

| Gate | Command | Result |
|---|---|---|
| Common metadata | `:composeApp:compileKotlinMetadata` | ✅ BUILD SUCCESSFUL (exit 0) |
| Android debug | `:composeApp:compileDebugKotlinAndroid` | ✅ BUILD SUCCESSFUL (exit 0) |
| OHOS Kotlin/Native | `:composeApp:compileKotlinOhosArm64` | ✅ BUILD SUCCESSFUL — **after FIX-2** (was FAILED) |
| iOS Kotlin/Native | `:composeApp:compileKotlinIosArm64` | ✅ BUILD SUCCESSFUL — **after FIX-3** (was FAILED) |
| OHOS test compile | `:composeApp:compileTestKotlinOhosArm64` | ✅ BUILD SUCCESSFUL |
| iOS test compile | `:composeApp:compileTestKotlinIosArm64` | ✅ BUILD SUCCESSFUL |
| Unit tests | `:composeApp:testDebugUnitTest` | ✅ BUILD SUCCESSFUL (306 tests, 0 failures) — **after FIX-1** (was 1 failure) |
| HarmonyOS HAP | `hvigorw assembleHap` (entry@default, debug, clean) | ✅ BUILD SUCCESSFUL (exit 0) |

---

## 3. Leaf Status (against actual target tree)

| Leaf | Status | Evidence |
|---|---|---|
| 设置 > 内容 > 内容 | implemented | `ContentSettingsScreen.kt:28-91` — `SettingsTopBar(title="Content", onBack)` + 3 `SettingsListRow` + dividers; `DisposableEffect.onDispose` resolves locale (mirrors Android `onDestroy`→`NewPipe.setupLocalization`) |
| 设置 > 内容 > 应用语言 | implemented | `ContentSettingsScreen.kt:60-68` — `SettingsListRow` with 97 real app-language options; `onSelected`→`store.putString` + `applyAppLocale(if system→null)`; Android actual = AppCompatDelegate (compiles); OHOS actual = no-op (compiles after FIX-2); iOS actual = NSUserDefaults (compiles after FIX-3) |
| 设置 > 内容 > 默认内容语言 | implemented | `ContentSettingsScreen.kt:70-77` — `SettingsListRow` with 80 real content-language options; `onSelected`→`store.putString` + reload; `ContentLocaleResolver.resolveContentLanguage()` resolves system default |
| 设置 > 内容 > 默认内容国家 | implemented | `ContentSettingsScreen.kt:79-86` — `SettingsListRow` with 248 real content-country options; `onSelected`→`store.putString` + reload; `ContentLocaleResolver.resolveContentCountry()` resolves system default |

**No stub / placeholder / default-only data**: `ContentLocales.kt` has 942 real entries (97+80+248 ×2); `ContentLocaleResolver.kt` has real resolution + Accept-Language logic; `SettingsStore` has real persistence on all 3 platforms.

---

## 4. Parity Audit

### 4.1 UI Parity
6 elements: 4 match, 2 partial, 0 mismatch, 0 missing. Partial items are documented accepted differences (Android 13+ Intent; lazy push vs eager pull on dispose). App shell preserves custom landmarks (drawer, NavEntry router, MiniPlayerOverlay, settings hub) — **not** a generic Material3-only shell.

### 4.2 Resource Parity
| Array | Report claim | Actual target | Actual Android source | Parity |
|---|---|---|---|---|
| app_language | 98 | 97 | 97 | match (reports overcount) |
| content_language | 81 | 80 | 80 | match (reports overcount) |
| content_country | 249 | 248 | 248 | match (reports overcount) |

Actual source↔target parity is **correct**. The overcount is caused by a comment line (`<!-- nn is placed next to nb-no -->`) in the Android `settings_keys.xml` being counted as an `<item>`. String resources, preference keys, and the `"system"` sentinel all match exactly.

### 4.3 Logic Behavior
12 rules: 10 implemented, 1 accepted_difference (R4), 1 implemented with lazy semantics (R9), 4 out_of_scope. Verdict: `ready_with_assumptions`.

---

## 5. Blocking Issues

### ISSUE-1 (low) — Resource report count inaccuracy
- **Type**: `resource_report_count_inaccuracy`
- **Contract ref**: `resource_parity_matrix.json` + `resource_fill_status.json` `arrayResources[*].targetEntryCount`
- **Source ref**: `android_source/app/src/main/res/values/settings_keys.xml` (app_language_code 1189-1288; language_codes 520-601; country_codes 937-1186)
- **Target ref**: `composeApp/.../settings/ContentLocales.kt` (APP_LANGUAGE_LIST 11-109; CONTENT_LANGUAGE_LIST 111-193; CONTENT_COUNTRY_LIST 194-443)
- **Evidence**: Direct `<item>` count in Android XML = 97/80/248; direct `ListOption(` count in ContentLocales.kt = 97/80/248; both agree. Reports claim 98/81/249 for both.
- **Expected**: Reports state 97/80/248.
- **Actual**: Reports state 98/81/249.
- **Suggested fix scope**: `["Update resource_parity_matrix.json arrayResources targetEntryCount/androidEntryCount to 97/80/248", "Update resource_fill_status.json arrayResourceParity targetEntryCount/androidEntryCount to 97/80/248 and summary.totalEntries to 850"]`
- **Rerun required**: `["incremental-migrate", "validate"]`

### ISSUE-2 (medium) — Build-status report inaccuracy + Kotlin/Native code defect
- **Type**: `build_status_report_inaccuracy_and_code_defect`
- **Contract ref**: `dependency_resolution.json buildVerification.ohosCompile` + `logic_fill_status.json buildStatus.ohosCompile`
- **Target ref**: `composeApp/.../settings/LocalePlatform.ohos.kt`; `composeApp/.../settings/LocalePlatform.ios.kt`
- **Evidence**: Reports claim `ohosCompile verified via HarmonyOS HAP build (hvigor CompileArkTS BUILD SUCCESSFUL)`. The HAP build compiles ArkTS in `harmonyApp/entry` and does **not** compile the Kotlin/Native `ohosMain`. Running `compileKotlinOhosArm64` FAILED (`Unresolved reference toKString`, `Cannot infer type for type parameter T`, `needs opt-in ExperimentalForeignApi`). Running `compileKotlinIosArm64` FAILED (`Unresolved reference localeIdentifier`). The validate remediator fixed both; after fixes both compile SUCCESSFUL.
- **Expected**: ohosMain/iosMain compile cleanly via `compileKotlinOhosArm64`/`compileKotlinIosArm64`; reports distinguish ArkTS HAP build from Kotlin/Native compile.
- **Actual**: Before remediation, both native compiles FAILED; reports falsely claimed "verified via HAP build".
- **Suggested fix scope**: `["Update dependency_resolution.json buildVerification.ohosCompile to reference compileKotlinOhosArm64 (not HAP build) and mark BUILD SUCCESSFUL after FIX-2", "Update logic_fill_status.json buildStatus.ohosCompile to reference compileKotlinOhosArm64 and add an iosCompile entry for compileKotlinIosArm64 BUILD SUCCESSFUL after FIX-3", "Confirm LocalePlatform.ohos.kt and LocalePlatform.ios.kt edits are retained"]`
- **Rerun required**: `["incremental-migrate", "validate"]`

### ISSUE-3 (medium) — Stale test expectation + test regression
- **Type**: `stale_test_expectation_and_code_defect`
- **Contract ref**: `verification.md §3.1` + `migration-plan.md Task 2`
- **Target ref**: `composeApp/src/commonTest/.../settings/ui/SettingsScreenTest.kt:12`
- **Evidence**: Test asserted `listOf("Video and audio","Appearance","History and cache","reCAPTCHA")` but migration added a `"Content"` `SettingsNavigationItem` (`SettingsScreen.kt:98-102`), so `settingsNavigationItems()` now returns 5 items. Test FAILED (`AssertionError` at line 12, 1 of 306 tests). Remediator updated line 12 to expect `"Content"`; re-run BUILD SUCCESSFUL (306 tests, 0 failures).
- **Expected**: Test expectation includes "Content"; test passes.
- **Actual**: Before remediation, test expected 4 items; actual returned 5; test FAILED.
- **Suggested fix scope**: `["Confirm SettingsScreenTest.kt:12 expected list retains 'Content' between 'Appearance' and 'History and cache'"]`
- **Rerun required**: `["incremental-migrate", "validate"]`

---

## 6. Remediation Applied (within validate node)

| Fix | File | Change | Verified by |
|---|---|---|---|
| FIX-1 | `SettingsScreenTest.kt:12` | Updated `assertEquals` expected list to include `"Content"` between `"Appearance"` and `"History and cache"`, matching the migration-added Content nav row | `:composeApp:testDebugUnitTest` → BUILD SUCCESSFUL (306/0) |
| FIX-2 | `LocalePlatform.ohos.kt` | Added `import kotlinx.cinterop.ExperimentalForeignApi` + `import kotlinx.cinterop.toKString`; annotated `resolveSystemLanguage`/`resolveSystemCountry` with `@OptIn(ExperimentalForeignApi::class)`; restored the project-conventional `getenv("LANG")?.toKString()?.takeIf{…}` chain (matching `SettingsStore.ohos.kt`/`PlaylistPersistence.ohos.kt`). Original file was missing these imports/annotations | `:composeApp:compileKotlinOhosArm64` → BUILD SUCCESSFUL |
| FIX-3 | `LocalePlatform.ios.kt` | Replaced unresolved `NSLocale.currentLocale.localeIdentifier` / `objectForKey("country")` with `NSLocale.preferredLanguages().firstOrNull()` for both resolve functions | `:composeApp:compileKotlinIosArm64` → BUILD SUCCESSFUL |

---

## 7. Accepted Differences

1. Android 13+ per-app locale settings Intent not replicated — `applyAppLocale` provides functional equivalent on Android; no-op on OHOS (design.md §4.1)
2. OHOS `applyAppLocale` is no-op — Compose recomposition handles locale; full per-app locale requires ArkTS bridge (out of scope)
3. OHOS system locale via `getenv("LANG")` POSIX fallback — `@ohos.i18n` bridge recommended for future
4. Localization setup uses lazy pull (`ContentLocaleResolver.shared().resolveOrNull()`) vs eager push (`NewPipe.setupLocalization()`) — functionally equivalent
5. String resources hardcoded in English — Compose resource system can be adopted later
6. `PlayerHelper.resetFormat()` not implemented on dispose — player format settings out of scope

---

## 8. Next Action

Route back to the **incremental-migrate** node to:
1. Correct resource parity report counts to 97/80/248 (resource_parity_matrix.json + resource_fill_status.json).
2. Correct build-status reports to distinguish the ArkTS HAP build from the Kotlin/Native `ohosMain`/`iosMain` compile and record accurate per-target status reflecting the validate-applied fixes (FIX-1/2/3).
3. Confirm the 3 code fixes are retained in the target tree.

Then re-run **validate** to confirm `PASSED`.
