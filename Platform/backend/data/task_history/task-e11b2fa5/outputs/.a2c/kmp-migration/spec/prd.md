# PRD — Content Settings (设置 > 内容)

**Scope**: Focused incremental migration of 4 content-settings leaves  
**Source project**: NewPipe Android (`org.schabi.newpipe`)  
**Target project**: KMP + Compose Multiplatform + HarmonyOS  
**Selected paths**: 设置 > 内容 > 内容, 设置 > 内容 > 应用语言, 设置 > 内容 > 默认内容语言, 设置 > 内容 > 默认内容国家

---

## 1. Purpose

Provide users with a Content Settings page where they can configure:
1. **App language** — the UI language of the application itself
2. **Default content language** — the language preference for content discovery (YouTube `hl` parameter)
3. **Default content country** — the country preference for content discovery (YouTube `gl` parameter)

These settings influence both the application's display locale and the locale parameters sent to content APIs (YouTube, PeerTube).

## 2. Selected Feature Leaves

| # | Path | Feature | Android Source |
|---|---|---|---|
| 1 | 设置 > 内容 > 内容 | Content settings page container | `ContentSettingsFragment.java` + `content_settings.xml` |
| 2 | 设置 > 内容 > 应用语言 | App language selection | `ContentSettingsFragment.java:41-70`, `content_settings.xml:6-21` |
| 3 | 设置 > 内容 > 默认内容语言 | Default content language selection | `content_settings.xml:23-31` |
| 4 | 设置 > 内容 > 默认内容国家 | Default content country selection | `content_settings.xml:33-41` |

## 3. Ancestor Context (required navigation/container)

- **设置 (Settings)**: The settings hub page from which Content settings is reached
- **设置 > 内容 (Content)**: The Content settings page container itself

## 4. User Stories

### US-1: View Content Settings Page
**As a** user,  
**I want to** navigate to the Content Settings page from the Settings hub,  
**So that** I can configure my language and country preferences.

**Acceptance criteria**:
- Settings hub displays a "Content" navigation row with summary "Language, content language, content country"
- Tapping the row navigates to the Content Settings page
- The page displays a top bar with title "Content" and a back button
- The page displays three setting rows: App language, Default content language, Default content country

### US-2: Select App Language
**As a** user,  
**I want to** select the application's UI language from a list of supported languages,  
**So that** the app interface is displayed in my preferred language.

**Acceptance criteria**:
- Tapping "App language" shows a dropdown with 98 language options
- The first option is "System default"
- Selecting an option immediately applies the locale via `applyAppLocale()`
- Selecting "System default" reverts to the system locale
- The current selection is shown as the row summary

### US-3: Select Default Content Language
**As a** user,  
**I want to** select the default content language for content discovery,  
**So that** search results and recommendations are in my preferred language.

**Acceptance criteria**:
- Tapping "Default content language" shows a dropdown with 81 language options
- The first option is "System default"
- Selecting an option persists the value to the settings store
- The current selection is shown as the row summary
- When "System default" is selected, the system locale is used for API `hl` parameter

### US-4: Select Default Content Country
**As a** user,  
**I want to** select the default content country for content discovery,  
**So that** search results and recommendations are localized to my country.

**Acceptance criteria**:
- Tapping "Default content country" shows a dropdown with 249 country options
- The first option is "System default"
- Selecting an option persists the value to the settings store
- The current selection is shown as the row summary
- When "System default" is selected, the system country is used for API `gl` parameter

### US-5: Back Navigation
**As a** user,  
**I want to** navigate back from Content Settings to the Settings hub,  
**So that** I can access other settings.

**Acceptance criteria**:
- Tapping the back button in the top bar returns to the Settings hub

## 5. Out of Scope

The following preferences present in the Android `content_settings.xml` are **NOT** in the selected scope and must not be implemented in this migration increment:

- Main page content (ChooseTabsFragment)
- Show channel tabs (MultiSelectListPreference)
- Peertube instance setup
- Show age restricted content
- YouTube restricted mode
- Show search suggestions
- Image quality
- Show comments / next video / description / meta info
- Feed settings (update threshold, dedicated fetch, channel tabs)

## 6. Data Requirements

| Data | Source | Target |
|---|---|---|
| App language codes (98) | `@array/app_language_code` in settings_keys.xml | `APP_LANGUAGE_LIST` in ContentLocales.kt |
| App language names (98) | `@array/app_language_name` in settings_keys.xml | `APP_LANGUAGE_LIST` labels in ContentLocales.kt |
| Content language codes (81) | `@array/language_codes` in settings_keys.xml | `CONTENT_LANGUAGE_LIST` values in ContentLocales.kt |
| Content language names (81) | `@array/language_names` in settings_keys.xml | `CONTENT_LANGUAGE_LIST` labels in ContentLocales.kt |
| Country codes (249) | `@array/country_codes` in settings_keys.xml | `CONTENT_COUNTRY_LIST` values in ContentLocales.kt |
| Country names (249) | `@array/country_names` in settings_keys.xml | `CONTENT_COUNTRY_LIST` labels in ContentLocales.kt |
| Default sentinel value | `"system"` (@string/default_localization_key) | `ContentSettingsKeys.DEFAULT_LOCALIZATION = "system"` |

## 7. Platform Considerations

| Platform | App Locale Application | System Locale Resolution |
|---|---|---|
| Android | `AppCompatDelegate.setApplicationLocales(LocaleListCompat.forLanguageTags(tag))` | `Locale.getDefault()` |
| HarmonyOS (OHOS) | No-op (Compose recomposition handles locale) | `getenv("LANG")` POSIX fallback |
| iOS | `NSUserDefaults.standardUserDefaults["AppleLanguages"] = [tag]` | `NSLocale.currentLocale` |

## 8. Non-Functional Requirements

- **Performance**: Language/country dropdowns must render smoothly with 98/81/249 entries
- **Persistence**: Settings must persist across app restarts via platform-specific SettingsStore
- **Data integrity**: Option arrays must match Android source exactly (entry count, codes, names, order)
- **No regressions**: Existing network repository locale resolution must continue to work via ContentLocaleResolver.shared()
