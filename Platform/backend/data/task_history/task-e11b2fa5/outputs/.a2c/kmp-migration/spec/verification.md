# Verification — Content Settings (设置 > 内容)

**Scope**: Focused incremental migration of 4 content-settings leaves  
**Verification mode**: Fast scoped validation (per scope_binding.json phase3ValidationBoundary)

---

## 1. Readiness Verdict

**ready_with_assumptions**

All 7 analysis dimensions are COMPLETE. The target KMP project contains a functional implementation of all 4 selected leaves with 10 of 12 logic-behavior rules fully implemented, 1 accepted_difference (Android 13+ system locale intent), and 1 implemented with lazy semantics (localization setup on dispose). Resource data parity is verified for all 6 arrays (98+98+81+81+249+249 entries) and all string resources.

---

## 2. Leaf Status Summary

| Leaf Path | Status | Evidence |
|---|---|---|
| 设置 > 内容 > 内容 | implemented | ContentSettingsScreen.kt — page container with top bar + 3 rows |
| 设置 > 内容 > 应用语言 | implemented | ContentSettingsScreen.kt:60-68 — SettingsListRow with 98 options + applyAppLocale |
| 设置 > 内容 > 默认内容语言 | implemented | ContentSettingsScreen.kt:70-77 — SettingsListRow with 81 options |
| 设置 > 内容 > 默认内容国家 | implemented | ContentSettingsScreen.kt:79-86 — SettingsListRow with 249 options |

---

## 3. Verification Checks

### 3.1 Static Diagnostics (required)

| Check | Target | Method |
|---|---|---|
| Kotlin compile | `composeApp/src/commonMain` changed files | `./gradlew :composeApp:compileKotlinMetadata` or platform-specific compile task |
| Android source set compile | `composeApp/src/androidMain` | `./gradlew :composeApp:compileDebugKotlinAndroid` |
| OHOS source set compile | `composeApp/src/ohosMain` | `./gradlew :composeApp:compileKotlinOhos` (if configured) |
| iOS source set compile | `composeApp/src/iosMain` | `./gradlew :composeApp:compileKotlinIosArm64` (if configured) |

### 3.2 Target Module Build (required)

| Check | Command | Expected Result |
|---|---|---|
| composeApp build | `./gradlew :composeApp:build` | BUILD SUCCESSFUL |
| harmonyApp HAP packaging | `hvigorw assembleHap` (if hvigor available) | HAP generated |

### 3.3 UI Parity Audit (required)

Reference: `nodes/phase1/ui_parity_matrix.json`

| Element | Parity | Verification Method |
|---|---|---|
| Content page container | match | Navigate to Content settings; verify title "Content" and back button |
| App language row | partial (accepted) | Tap "App language"; verify 98-option dropdown; select option; verify applyAppLocale called |
| Content language row | match | Tap "Default content language"; verify 81-option dropdown; select option; verify store updated |
| Content country row | match | Tap "Default content country"; verify 249-option dropdown; select option; verify store updated |
| Settings hub → Content nav | match | From Settings, tap "Content" row; verify navigation to ContentSettingsScreen |
| Lifecycle dispose | partial (implemented) | Change language/country; navigate away; verify ContentLocaleResolver resolves latest values |

### 3.4 Resource Parity Audit (required)

Reference: `nodes/phase1/resource_parity_matrix.json`

| Resource | Android Count | Target Count | Parity |
|---|---|---|---|
| app_language_code → APP_LANGUAGE_LIST values | 98 | 98 | match |
| app_language_name → APP_LANGUAGE_LIST labels | 98 | 98 | match |
| language_codes → CONTENT_LANGUAGE_LIST values | 81 | 81 | match |
| language_names → CONTENT_LANGUAGE_LIST labels | 81 | 81 | match |
| country_codes → CONTENT_COUNTRY_LIST values | 249 | 249 | match |
| country_names → CONTENT_COUNTRY_LIST labels | 249 | 249 | match |

### 3.5 Logic Behavior Contract Audit (required)

Reference: `nodes/phase1/logic_behavior_contract.json`

| Rule ID | Rule Name | Status | Verification |
|---|---|---|---|
| R1 | Content settings page initialization | implemented | Navigate to page; verify title + 3 rows visible |
| R2 | App language — value selection | implemented | Tap "App language"; select from 98 options; verify store + applyAppLocale |
| R3 | App language — system default resolution | implemented | Select "System default"; verify applyAppLocale(null) called |
| R4 | App language — Android 13+ dual mode | accepted_difference | On Android 13+, applyAppLocale uses AppCompatDelegate (functional equivalent); OHOS no-op |
| R5 | Content language — value selection | implemented | Tap "Default content language"; select from 81 options; verify store updated |
| R6 | Content country — value selection | implemented | Tap "Default content country"; select from 249 options; verify store updated |
| R7 | System default locale — content language | implemented | Set to "system"; call resolveContentLanguage(); verify system locale returned |
| R8 | System default locale — content country | implemented | Set to "system"; call resolveContentCountry(); verify system country returned |
| R9 | Localization setup on destroy/dispose | implemented | Change language/country; navigate away; verify resolver has latest values |
| R10 | Accept-Language header construction | implemented | Set content language; call resolveOrNull(); verify acceptLanguage format |
| R11 | Navigation to content settings | implemented | From Settings, tap "Content"; verify ContentSettingsScreen displayed |
| R12 | Back navigation | implemented | On ContentSettingsScreen, tap back; verify SettingsScreen displayed |

---

## 4. Test Cases

### TC-1: Navigate to Content Settings
**Preconditions**: App running, on main screen  
**Steps**:
1. Navigate to Settings
2. Tap "Content" navigation row
**Expected**: ContentSettingsScreen displayed with title "Content", back button, and 3 setting rows (App language, Default content language, Default content country)

### TC-2: Select App Language
**Preconditions**: On ContentSettingsScreen  
**Steps**:
1. Tap "App language" row
2. Verify dropdown shows 98 options with "System default" first
3. Select "日本語" (Japanese)
4. Verify row summary shows "日本語"
5. Verify store has `app_language_key = "ja"`
6. Verify `applyAppLocale("ja")` was called
**Expected**: App language preference updated and locale applied

### TC-3: Revert App Language to System Default
**Preconditions**: On ContentSettingsScreen, app language set to non-system value  
**Steps**:
1. Tap "App language" row
2. Select "System default"
3. Verify `applyAppLocale(null)` was called
**Expected**: App locale reverts to system default

### TC-4: Select Content Language
**Preconditions**: On ContentSettingsScreen  
**Steps**:
1. Tap "Default content language" row
2. Verify dropdown shows 81 options with "System default" first
3. Select "日本語" (Japanese)
4. Verify row summary shows "日本語"
5. Verify store has `content_language = "ja"`
**Expected**: Content language preference updated

### TC-5: Select Content Country
**Preconditions**: On ContentSettingsScreen  
**Steps**:
1. Tap "Default content country" row
2. Verify dropdown shows 249 options with "System default" first
3. Select "Japan"
4. Verify row summary shows "Japan"
5. Verify store has `content_country = "JP"`
**Expected**: Content country preference updated

### TC-6: Content Locale Resolution
**Preconditions**: Content language set to "ja", content country set to "JP"  
**Steps**:
1. Call `ContentLocaleResolver.shared().resolveOrNull()`
2. Verify `hl == "ja"`
3. Verify `gl == "JP"`
4. Verify `acceptLanguage == "ja,ja;q=0.9"`
**Expected**: Resolver returns correct locale parameters

### TC-7: System Default Locale Resolution
**Preconditions**: Content language set to "system", content country set to "system"  
**Steps**:
1. Call `ContentLocaleResolver.shared().resolveContentLanguage()`
2. Verify result matches `resolveSystemLanguage()` (platform-dependent)
3. Call `ContentLocaleResolver.shared().resolveContentCountry()`
4. Verify result matches `resolveSystemCountry()` (platform-dependent)
**Expected**: System locale used when preference is "system"

### TC-8: Back Navigation
**Preconditions**: On ContentSettingsScreen  
**Steps**:
1. Tap back button in top bar
2. Verify SettingsScreen is displayed
**Expected**: Navigation returns to settings hub

### TC-9: Data Persistence
**Preconditions**: On ContentSettingsScreen  
**Steps**:
1. Set app language to "de", content language to "de", content country to "DE"
2. Navigate away from Content settings
3. Restart app (or recreate screen)
4. Navigate back to Content settings
5. Verify all three rows show previously selected values
**Expected**: Settings persist across app restarts

---

## 5. Coverage Map

| Analysis Dimension | Verdict |
|---|---|
| UI Analysis | COMPLETE |
| Architecture Analysis | COMPLETE |
| Ecosystem Analysis | COMPLETE |
| API Analysis | COMPLETE |
| Resource Analysis | COMPLETE |
| Data Flow Analysis | COMPLETE |
| Logic Analysis | COMPLETE |

## 6. Traceability Matrix

| Feature Leaf | PRD US | Design Component | Logic Rule | Test Case | Parity |
|---|---|---|---|---|---|
| 内容 (page) | US-1, US-5 | ContentSettingsScreen | R1, R11, R12 | TC-1, TC-8 | match |
| 应用语言 | US-2 | SettingsListRow + applyAppLocale | R2, R3, R4 | TC-2, TC-3 | partial (accepted) |
| 默认内容语言 | US-3 | SettingsListRow + ContentLocaleResolver | R5, R7, R9, R10 | TC-4, TC-6, TC-7, TC-9 | match |
| 默认内容国家 | US-4 | SettingsListRow + ContentLocaleResolver | R6, R8, R9, R10 | TC-5, TC-6, TC-7, TC-9 | match |

## 7. Assumptions and Caveats

1. **OHOS system locale**: `getenv("LANG")` is a POSIX fallback; a proper `@ohos.i18n` ArkTS bridge would be more accurate. This is documented in `LocalePlatform.ohos.kt` and accepted for this increment.
2. **OHOS applyAppLocale**: No-op on OHOS. Compose resource recomposition is expected to handle locale at next composition. Full per-app locale support requires an ArkTS bridge via `@ohos.app.ability.ApplicationContext` (documented as out of scope).
3. **Lazy vs eager localization push**: The target relies on `ContentLocaleResolver.shared().resolveOrNull()` being called by network repositories (lazy pull) rather than explicitly pushing to the extractor (eager push). This is functionally equivalent but relies on network repositories consuming the resolver.
4. **String localization**: UI labels are hardcoded English strings in Compose. Multi-language UI localization requires adopting the Compose resource system, which is out of scope for this increment.
