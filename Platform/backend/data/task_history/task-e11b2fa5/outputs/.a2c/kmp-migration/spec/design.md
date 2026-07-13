# Design — Content Settings (设置 > 内容)

**Scope**: Focused incremental migration of 4 content-settings leaves  
**Architecture**: Kotlin Multiplatform + Compose Multiplatform + HarmonyOS (OHOS)  
**Android source pattern**: PreferenceFragmentCompat + XML PreferenceScreen + SharedPreferences

---

## 1. Architecture Overview

### Android Source Architecture

```
SettingsActivity (Activity)
  └── ContentSettingsFragment (PreferenceFragmentCompat)
        ├── content_settings.xml (PreferenceScreen)
        │     ├── ListPreference: app_language_key (app_language arrays)
        │     ├── Preference: app_language_android_13_and_up_key (hidden, 13+ only)
        │     ├── ListPreference: content_language_key (language arrays)
        │     ├── ListPreference: content_country_key (country arrays)
        │     └── [14 out-of-scope preferences]
        ├── SharedPreferences (persistence)
        ├── Localization (utility — locale resolution)
        ├── AppCompatDelegate (per-app locale API)
        └── NewPipe extractor (setupLocalization on destroy)
```

### Target KMP Architecture

```
App.kt (NavEntry router)
  ├── SettingsScreen (Composable — settings hub)
  │     └── SettingsNavRow("Content") → navigateTo(NavEntry.ContentSettings)
  └── ContentSettingsScreen (Composable — content settings page)
        ├── SettingsTopBar(title="Content", onBack)
        ├── SettingsListRow("App language", APP_LANGUAGE_LIST)
        ├── SettingsListRow("Default content language", CONTENT_LANGUAGE_LIST)
        ├── SettingsListRow("Default content country", CONTENT_COUNTRY_LIST)
        ├── SettingsStore (interface — persistence abstraction)
        │     ├── androidMain: SharedPreferences
        │     ├── ohosMain: @ohos.data.preferences
        │     └── iosMain: NSUserDefaults
        ├── ContentLocaleResolver (locale resolution + Accept-Language builder)
        └── LocalePlatform (expect/actual — applyAppLocale + system locale)
              ├── androidMain: AppCompatDelegate + Locale.getDefault()
              ├── ohosMain: getenv("LANG") + no-op applyAppLocale
              └── iosMain: NSLocale + NSUserDefaults
```

## 2. Component Design

### 2.1 ContentSettingsScreen (Composable)

**File**: `composeApp/src/commonMain/kotlin/com/example/kmp/myapplication/settings/ui/ContentSettingsScreen.kt`

**Responsibilities**:
- Render three `SettingsListRow` composables for app language, content language, content country
- Hold mutable Compose state (`ContentSettings` data class) via `mutableStateOf`
- Persist changes to `SettingsStore` on selection
- Call `applyAppLocale()` when app language changes
- Resolve content locale on dispose (mirrors Android `onDestroy()` → `NewPipe.setupLocalization()`)

**State management**:
```kotlin
var settings by remember { mutableStateOf(loadContentSettings(store)) }
val localeResolver = remember { ContentLocaleResolver(store) }

DisposableEffect(Unit) {
    onDispose {
        localeResolver.resolveContentLanguage()
        localeResolver.resolveContentCountry()
    }
}
```

**Selection handler pattern**:
```kotlin
SettingsListRow(
    title = "App language",
    options = ContentSettingsOptions.appLanguageOptions(),
    selectedValue = settings.appLanguage,
    onSelected = { v ->
        updateString(ContentSettingsKeys.APP_LANGUAGE, v)
        applyAppLocale(if (v == ContentSettingsKeys.DEFAULT_LOCALIZATION) null else v)
    },
)
```

### 2.2 ContentSettings (Data Model)

**File**: `composeApp/src/commonMain/kotlin/com/example/kmp/myapplication/settings/ContentSettings.kt`

```kotlin
@Immutable
data class ContentSettings(
    val appLanguage: String,
    val contentLanguage: String,
    val contentCountry: String,
)
```

**Keys**: `ContentSettingsKeys` — constants matching Android preference key string values  
**Defaults**: `ContentSettingsDefaults` — all default to `"system"`  
**Loader**: `loadContentSettings(store: SettingsStore): ContentSettings` — reads from store

### 2.3 ContentLocales (Option Data)

**File**: `composeApp/src/commonMain/kotlin/com/example/kmp/myapplication/settings/ContentLocales.kt`

Three `List<ListOption>` constants migrated from Android XML string-arrays:
- `APP_LANGUAGE_LIST` (98 entries) — from `app_language_code` + `app_language_name`
- `CONTENT_LANGUAGE_LIST` (81 entries) — from `language_codes` + `language_names`
- `CONTENT_COUNTRY_LIST` (249 entries) — from `country_codes` + `country_names`

Each entry is `ListOption(value: String, label: String)` where value is the preference code and label is the display name.

### 2.4 ContentLocaleResolver (Locale Resolution)

**File**: `composeApp/src/commonMain/kotlin/com/example/kmp/myapplication/settings/ContentLocaleResolver.kt`

**Responsibilities**:
- Resolve content language from store (system → platform system locale)
- Resolve content country from store (system → platform system country)
- Resolve app language from store (system → platform system locale)
- Build `Accept-Language` header from resolved content language
- Provide singleton `shared()` for network repository consumption
- Produce `ResolverParams(hl, gl, acceptLanguage)` consumed by network layer

**Resolution logic** (mirrors `Localization.java`):
```
if storedValue == "system":
    return resolveSystemLanguage()  // platform actual
else:
    return storedValue
```

### 2.5 LocalePlatform (expect/actual)

**File**: `composeApp/src/commonMain/kotlin/com/example/kmp/myapplication/settings/LocalePlatform.kt`

Three `expect` functions with platform `actual` implementations:

| Function | Android | OHOS | iOS |
|---|---|---|---|
| `resolveSystemLanguage()` | `Locale.getDefault()` → language-country | `getenv("LANG")` → parse | `NSLocale.currentLocale` |
| `resolveSystemCountry()` | `Locale.getDefault().country` | `getenv("LANG")` → country part | `NSLocale.currentLocale` |
| `applyAppLocale(tag)` | `AppCompatDelegate.setApplicationLocales(...)` | No-op | `NSUserDefaults["AppleLanguages"] = [tag]` |

### 2.6 SettingsStore (Persistence Abstraction)

**File**: `composeApp/src/commonMain/kotlin/com/example/kmp/myapplication/settings/SettingsStore.kt`

```kotlin
interface SettingsStore {
    fun getString(key: String, default: String): String
    fun putString(key: String, value: String)
    // ... boolean variants
}
```

Platform actuals: `SettingsStore.android.kt` (SharedPreferences), `SettingsStore.ohos.kt` (@ohos.data.preferences), `SettingsStore.ios.kt` (NSUserDefaults).

### 2.7 SettingsComponents (UI Building Blocks)

**File**: `composeApp/src/commonMain/kotlin/com/example/kmp/myapplication/settings/ui/SettingsComponents.kt`

- `SettingsListRow` — tappable row with dropdown list (replaces `ListPreference`)
- `SettingsDropdownMenu` — expanded option list with checkmark indicator
- `SettingsNavRow` — tappable navigation row (replaces `PreferenceScreen` header)
- `SettingsDivider` — visual separator
- `SettingsTopBar` — title bar with back button

### 2.8 Navigation Wiring

**File**: `composeApp/src/commonMain/kotlin/com/example/kmp/myapplication/App.kt` (NavEntry router)

```
NavEntry.ContentSettings → ContentSettingsScreen(store, onBack)
```

SettingsScreen passes `onNavigateContent = { navigateTo(NavEntry.ContentSettings) }`.

## 3. Android → KMP Mapping

| Android Concept | KMP Equivalent | Notes |
|---|---|---|
| `PreferenceFragmentCompat` | `@Composable fun ContentSettingsScreen` | Declarative UI replaces XML preferences |
| `ListPreference` + AlertDialog | `SettingsListRow` + `SettingsDropdownMenu` | Custom dropdown replaces system dialog |
| `PreferenceScreen` (nested) | `NavEntry` + `navigateTo()` | Enum-based routing replaces fragment transactions |
| `SharedPreferences` | `SettingsStore` interface + platform actuals | Abstracted persistence |
| `AppCompatDelegate.setApplicationLocales` | `applyAppLocale()` expect/actual | Platform-specific locale application |
| `Locale.getDefault()` | `resolveSystemLanguage/Country()` expect/actual | Platform-specific system locale |
| `Localization.getPreferredLocalization` | `ContentLocaleResolver.resolveContentLanguage` | Same resolution logic |
| `Localization.getPreferredContentCountry` | `ContentLocaleResolver.resolveContentCountry` | Same resolution logic |
| `NewPipe.setupLocalization()` | `ContentLocaleResolver.shared().resolveOrNull()` consumed by repos | Lazy pull vs eager push |
| `@array/*` string-arrays | `List<ListOption>` constants in ContentLocales.kt | Data migrated with exact parity |
| `@string/*` string resources | Hardcoded string literals in Compose | Values match exactly |

## 4. Accepted Differences

### 4.1 Android 13+ Per-App Locale Settings Intent
- **Android**: Opens `Settings.ACTION_APP_LOCALE_SETTINGS` system intent for native per-app locale management
- **KMP**: Uses `applyAppLocale()` which calls `AppCompatDelegate` on Android (functional equivalent). On OHOS, it's a no-op (Compose recomposition). On iOS, sets `AppleLanguages`.
- **Classification**: accepted_difference — no cross-platform equivalent for system locale settings screen

### 4.2 Localization Setup Push vs Pull
- **Android**: `onDestroy()` explicitly pushes resolved locale to extractor via `NewPipe.setupLocalization()`
- **KMP**: `DisposableEffect.onDispose` resolves locale values; network repositories pull via `ContentLocaleResolver.shared().resolveOrNull()` on demand
- **Classification**: implemented — functionally equivalent with lazy semantics

### 4.3 PlayerHelper.resetFormat()
- **Android**: Called on `onDestroy()` to reset player format after content settings changes
- **KMP**: Not implemented — player format settings are out of scope
- **Classification**: out_of_scope

### 4.4 String Resource Localization
- **Android**: Uses `@string/*` resource references with locale-specific `values-*/strings.xml`
- **KMP**: Uses hardcoded English string literals in Compose composables
- **Classification**: accepted_difference — Compose resource system handles UI localization separately; the hardcoded strings match the English source values

## 5. Structural Risks

| Risk | Impact | Mitigation |
|---|---|---|
| OHOS `getenv("LANG")` may not reflect actual system locale | System default resolution may return "en" on OHOS | Use `@ohos.i18n` ArkTS bridge for proper locale access in future iteration |
| `applyAppLocale` no-op on OHOS | App language change has no immediate effect on OHOS | Documented as accepted; Compose recomposition handles locale at next composition |
| Large dropdown lists (249 countries) may have performance issues | UI lag on expand | SettingsDropdownMenu uses simple Column; consider lazy list if needed |
| Hardcoded strings prevent i18n | UI labels are English-only | Compose resource system can be adopted later without architecture change |

## 6. Dependency Graph

```
ContentSettingsScreen
  ├── ContentSettings (data model)
  │     └── ContentSettingsKeys, ContentSettingsDefaults, ContentSettingsOptions
  ├── ContentLocales (option data)
  │     └── ListOption (data class, defined in VideoAudioSettings.kt)
  ├── ContentLocaleResolver (locale resolution)
  │     ├── SettingsStore (persistence interface)
  │     └── LocalePlatform (expect/actual system locale + applyAppLocale)
  ├── SettingsComponents (UI building blocks)
  │     └── NewPipeLiveColors (theme)
  ├── SettingsStore (passed as parameter)
  └── applyAppLocale (LocalePlatform expect fun)
```
