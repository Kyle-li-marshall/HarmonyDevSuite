# Migration Plan — Search History (搜索历史) Feature

## 1. Migration Status

**Current status**: `ready_for_validation`

The target KMP project already contains a faithful implementation of all 3 selected leaf features. No new code needs to be written for the core functionality. The remaining work is gap remediation (settings UI wiring) and validation.

### 1.1 Leaf Status Summary

| Leaf Path | Status | Evidence |
|-----------|--------|----------|
| 搜索历史 | implemented | SearchScreen.kt renders the full search screen with suggestion panel, delete dialog, swipe-to-delete, back-press handling |
| 搜索历史自动记录 | implemented | InMemorySearchHistoryRepository.onSearched() records queries with dedup; called from SearchScreen.performSearch() L212 |
| 搜索历史建议设置 | implemented | showLocalSuggestions/showRemoteSuggestions parameters control suggestion sources; suggestion fetch logic L320-358 gates on these flags |

---

## 2. What's Already Done

The following are fully implemented in the target KMP project and require no changes:

1. **SearchScreen.kt** — Complete Compose port of SearchFragment.java (1167 lines)
   - Toolbar with BasicTextField + clear button + filter menu
   - Suggestion panel with LazyColumn + swipe-to-delete
   - Correct suggestion banner
   - Meta info text
   - Search results LazyColumn
   - Empty state, error panel, loading indicator
   - 120ms debounce on suggestion fetch
   - Local+remote suggestion merge with dedup
   - Delete suggestion dialog (long-click)
   - Back-press panel hide + restore last search

2. **InMemorySearchHistoryRepository.kt** — Search history repository (109 lines)
   - `onSearched(query)` — dedup + promote to head + cap 200
   - `relatedSearches(prefix, limit)` — prefix match or all
   - `deleteQuery(query)` — remove matching entries
   - `deleteAll()` — clear all
   - `mergeSuggestions(local, remote, limit)` — local first, remote deduped

3. **SearchHistoryPersistence.kt** + platform actuals — Persistence layer
   - TSV encode/decode format
   - Android: SharedPreferences
   - iOS: NSUserDefaults
   - OHOS: File system (posix)

4. **SearchModels.kt** — Data models (SuggestionItem, SearchFilter, SearchMeta, SearchResultItem)

5. **SearchRepository.kt + NetworkSearchRepository.kt** — Network search/suggestion data source (Piped API)

6. **SearchRepositoryTest.kt** — 511 lines of tests covering history repo, suggestion merge, URL detection, search parsing

7. **App.kt** — Navigation wiring (NavEntry.Search → SearchScreen)

---

## 3. Gap Remediation (Future Work)

These gaps are NOT blockers for this incremental scope but should be addressed in future increments:

### 3.1 Medium Priority

#### Gap: Search History Enable/Disable Toggle (DIFF-SEARCH-HISTORY-TOGGLE)

**Android**: `HistoryRecordManager.onSearched()` checks `isSearchHistoryEnabled()` (SharedPreferences `enable_search_history_key`, default=true). If disabled, returns `Maybe.empty()` — no recording.

**KMP**: `InMemorySearchHistoryRepository.onSearched()` always records.

**Remediation**:
1. Add `isSearchHistoryEnabled` to a settings store (e.g., `createSettingsStore().getBoolean("enable_search_history", true)`)
2. Gate `onSearched()` in `SearchScreen.performSearch()`:
   ```kotlin
   if (searchHistoryEnabled) {
       historyRepository.onSearched(query)
   }
   ```
3. Add a settings UI toggle (Switch) matching Android's `history_settings.xml` SwitchPreferenceCompat

**Effort**: Small (settings store + UI toggle + conditional call)

#### Gap: Local/Remote Suggestion Source Toggles (DIFF-LOCAL-SUGG-SETTINGS, DIFF-REMOTE-SUGG-SETTINGS)

**Android**: `NewPipeSettings.showLocalSearchSuggestions()` and `showRemoteSearchSuggestions()` read from MultiSelectListPreference `show_search_suggestions` (default=[local, remote]).

**KMP**: `showLocalSuggestions` and `showRemoteSuggestions` are SearchScreen parameters hardcoded to `true` in App.kt:280.

**Remediation**:
1. Add `showLocalSearchSuggestions` and `showRemoteSearchSuggestions` to settings store
2. Read settings in App.kt and pass to SearchScreen:
   ```kotlin
   is NavEntry.Search -> SearchScreen(
       showLocalSuggestions = settings.showLocalSearchSuggestions,
       showRemoteSuggestions = settings.showRemoteSearchSuggestions,
       ...
   )
   ```
3. Add a MultiSelect settings UI (checkbox list) matching Android's `content_settings.xml`

**Effort**: Small (settings store + UI + wiring)

### 3.2 Low Priority

#### Gap: Clear All Search History Button (DIFF-CLEAR-HISTORY-UI)

**Android**: `history_settings.xml` has a Preference button (`clear_search_history_key`) that calls `HistoryRecordManager.deleteCompleteSearchHistory()`.

**KMP**: `InMemorySearchHistoryRepository.deleteAll()` exists but no UI triggers it.

**Remediation**: Add a "Clear search history" button in settings that calls `SharedSearchHistoryRepository.deleteAll()`.

**Effort**: Trivial (one button + one method call)

---

## 4. Validation Steps

### 4.1 Build Validation

1. Run `build_project` on the target KMP project
2. Verify build succeeds with no errors
3. If build fails, load `arkts-error-fixes` skill and fix errors

### 4.2 Device Validation

1. Run `start_app` on a connected device/simulator
2. Navigate to search screen
3. Verify the following scenarios:

| Scenario | Steps | Expected Result |
|----------|-------|-----------------|
| Search history recording | Type "cats" → submit search → clear search field | "cats" appears in suggestion list (history icon) |
| Dedup | Search "cats" → search "dogs" → search "cats" again → clear field | "cats" appears once at top, "dogs" below |
| Suggestion debounce | Type "cat" quickly | Suggestions appear after ~120ms pause |
| Prefix matching | Search "android" → search "android studio" → clear → type "and" | Suggestions starting with "and" appear |
| Delete via dialog | Long-click a history suggestion | Delete dialog appears → click Delete → item removed |
| Delete via swipe | Swipe a history suggestion left/right | Item removed |
| Back press | With suggestion panel visible + results present → press back | Panel hides, last search text restored |
| Persistence | Search something → restart app → go to search | Previous searches appear in suggestions |

### 4.3 Fidelity Audit

Compare Android SearchFragment behavior against KMP SearchScreen for each of the 9 logic-behavior contracts in `logic_behavior_contract.json`. Verify:
- LB-001: Search query is recorded on search submit
- LB-002: Local suggestions match prefix, most-recent-first
- LB-003: Local+remote merge: local first, remote deduped
- LB-004: 120ms debounce before suggestion fetch
- LB-005: Delete single item (dialog + swipe)
- LB-006: Back press: panel hide + restore
- LB-007: Panel show on focus/click
- LB-008: Source gating (local/remote/both/none)
- LB-009: Persistence across sessions

---

## 5. Risk Assessment

| Risk | Probability | Impact | Mitigation |
|------|------------|--------|------------|
| Build failure due to missing dependencies | Low | Medium | Run build_project; fix with arkts-error-fixes skill |
| OHOS platform storage not working | Low | Medium | SearchHistoryPersistence.ohos.kt uses posix file I/O with multiple path fallbacks |
| Suggestion debounce timing differs | Low | Low | LaunchedEffect delay(120) is equivalent to RxJava debounce(120ms) |
| History not persisted on OHOS | Medium | Medium | Verify file write succeeds in OHOS sandbox paths; check `search_history_v1.tsv` |
| Settings UI gaps confuse users | Low | Low | Feature works with defaults; settings UI is future work |

---

## 6. Out of Scope for This Migration

- Full settings screen implementation (all Android preferences)
- Watch/playback history (separate feature tree)
- Multi-service support (serviceId tracking)
- String localization/i18n
- Search results display and pagination (broader search feature, co-implemented)
- URL detection and navigation (broader search feature, co-implemented)
- Content filter menu (broader search feature, co-implemented)

---

## 7. Conclusion

The search history feature scope is **ready for validation**. All 3 selected leaf features are implemented in the target KMP project with full or partial parity. The implementation is a faithful port of the Android SearchFragment.java + HistoryRecordManager.java search history behavior, adapted to the KMP architecture (Compose Multiplatform + coroutines + in-memory persistence with file writeback).

The 3 medium-severity gaps (settings UI for suggestion toggles, search history enable/disable, clear history button) do not block the core functionality — the feature works with hardcoded defaults. These gaps are documented for future remediation.
