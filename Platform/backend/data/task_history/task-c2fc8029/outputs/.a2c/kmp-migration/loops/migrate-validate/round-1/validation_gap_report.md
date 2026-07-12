# Validation Gap Report

- Task: `-`
- Round: `1`
- Verdict: `NEEDS_MIGRATION_FIX`

## Summary

-

## Blocking Issues

### DIFF-SEARCH-HISTORY-TOGGLE (medium)

- Type: `missing_feature_gate`
- Contract: LB-001-D1 / PRD AC-5
- Source: HistoryRecordManager.java:192-195 (isSearchHistoryEnabled check); history_settings.xml:33-39 (SwitchPreferenceCompat enable_search_history_key)
- Target: InMemorySearchHistoryRepository.kt:38-48 (onSearched always records, no enable/disable gate); SearchScreen.kt:212 (unconditional onSearched call)
- Evidence: Verified in actual target tree: InMemorySearchHistoryRepository.onSearched() at line 38 has no isSearchHistoryEnabled check — always records. SearchScreen.kt:212 calls historyRepository.onSearched(query) unconditionally in performSearch(). Android source checks isSearchHistoryEnabled() (SharedPreferences enable_search_history_key, default=true) before recording.
- Expected: Search history recording should be gated by an isSearchHistoryEnabled setting matching Android's enable_search_history_key (default=true). When disabled, onSearched should not record.
- Actual: KMP always records search history unconditionally — no enable/disable gate exists.
- Rerun Required: `incremental-migrate`, `validate`

### DIFF-LOCAL-SUGG-SETTINGS (medium)

- Type: `missing_settings_ui`
- Contract: PRD AC-13 / ui_parity_matrix.json partial
- Source: content_settings.xml:85-93 (MultiSelectListPreference show_search_suggestions_key); NewPipeSettings.java:133-137
- Target: SearchScreen.kt:152 (showLocalSuggestions: Boolean = true); App.kt:280 (does not pass showLocalSuggestions, uses default true)
- Evidence: Verified in actual target tree: App.kt:280 'is NavEntry.Search -> SearchScreen(...)' call does not pass showLocalSuggestions or showRemoteSuggestions parameters. SearchScreen.kt:152 defaults showLocalSuggestions=true. The suggestion fetch logic at lines 333-358 correctly gates on showLocalSuggestions, but the parameter is always true. No settings UI exists to toggle it.
- Expected: User should be able to toggle local search suggestions on/off via a settings preference matching Android's MultiSelectListPreference (show_search_suggestions, default=[local,remote]).
- Actual: showLocalSuggestions is hardcoded to true via default parameter. No settings UI or preference store controls it.
- Rerun Required: `incremental-migrate`, `validate`

### DIFF-REMOTE-SUGG-SETTINGS (medium)

- Type: `missing_settings_ui`
- Contract: PRD AC-13 / ui_parity_matrix.json partial
- Source: content_settings.xml:85-93 (MultiSelectListPreference); NewPipeSettings.java:139-143
- Target: SearchScreen.kt:153 (showRemoteSuggestions: Boolean = true); App.kt:280 (does not pass showRemoteSuggestions)
- Evidence: Verified in actual target tree: App.kt:280 SearchScreen(...) call does not pass showRemoteSuggestions. SearchScreen.kt:153 defaults showRemoteSuggestions=true. The suggestion fetch logic at line 331 'val shallShowRemote = showRemoteSuggestions && query.length >= 1' correctly gates on the parameter, but it is always true. No settings UI exists to toggle it.
- Expected: User should be able to toggle remote search suggestions on/off via a settings preference matching Android's MultiSelectListPreference.
- Actual: showRemoteSuggestions is hardcoded to true via default parameter. No settings UI or preference store controls it.
- Rerun Required: `incremental-migrate`, `validate`

### DIFF-CLEAR-HISTORY-UI (low)

- Type: `missing_settings_ui`
- Contract: resource_parity_matrix.json missing / ui_parity_matrix.json partial
- Source: history_settings.xml:68-73 (Preference clear_search_history_key); HistoryRecordManager.java:216-219 (deleteCompleteSearchHistory)
- Target: InMemorySearchHistoryRepository.kt:67-69 (deleteAll() exists but no UI triggers it)
- Evidence: Verified in actual target tree: InMemorySearchHistoryRepository.kt:67-69 deleteAll() method exists and clears all entries. However, no settings screen or UI button calls this method. Android has a 'Clear search history' preference button that calls deleteCompleteSearchHistory().
- Expected: A settings UI button should call historyRepository.deleteAll() to clear all search history, matching Android's clear_search_history_key preference.
- Actual: deleteAll() method exists but is not wired to any UI. No clear-history button is accessible to the user.
- Rerun Required: `incremental-migrate`, `validate`

### missing-target-ref-diff-search-history-toggle (blocker)

- Type: `report_target_mismatch`
- Contract: -
- Source: -
- Target: InMemorySearchHistoryRepository.kt:38-48 (onSearched always records, no enable/disable gate); SearchScreen.kt:212 (unconditional onSearched call)
- Evidence: Validation issue references missing target path: InMemorySearchHistoryRepository.kt:38-48 (onSearched always records, no enable/disable gate); SearchScreen.kt:212 (unconditional onSearched call)
- Expected: -
- Actual: -
- Rerun Required: `validate`

## Accepted Differences

- `{"description": "KMP is single-service (Piped API backend) and does not track serviceId in search history entries. Android supports multiple streaming services with serviceId per SearchHistoryEntry.", "reason": "Architectural difference — KMP uses a single Piped API backend, making serviceId tracking unnecessary for this scope.", "status": "accepted", "sourceRef": "HistoryRecordManager.java:192 (onSearched(serviceId, search)); SearchHistoryEntry.kt:24 (serviceId field)", "targetRef": "InMemorySearchHistoryRepository.kt:38 (onSearched(query: String) — no serviceId)"}`
- `{"description": "Android uses Room SQLite database (search_history table with SearchHistoryEntry entity). KMP uses in-memory StateFlow with file-based persistence (TSV format). Functionally equivalent for search history scope.", "reason": "Room is Android-specific. KMP project does not use SQLDelight. In-memory + file persistence is functionally equivalent for the 200-entry cap, prefix matching, and most-recent-first ordering.", "status": "accepted", "sourceRef": "HistoryRecordManager.java (Room DAO wrapper); SearchHistoryDAO.kt (Room DAO)", "targetRef": "InMemorySearchHistoryRepository.kt (StateFlow + writeback); SearchHistoryPersistence.kt (TSV encode/decode)"}`
- `{"description": "Android uses creation_date (OffsetDateTime) for recency ordering. KMP uses an atomic counter (sequence: Long) for monotonic ordering.", "reason": "Keeps the repository pure-commonMain with no platform date/time APIs. Matches InMemoryTimedCache pattern using TimeSource.Monotonic. Both achieve most-recent-first ordering.", "status": "accepted", "sourceRef": "SearchHistoryEntry.kt (creation_date: OffsetDateTime)", "targetRef": "InMemorySearchHistoryRepository.kt:95 (HistoryEntry(query, sequence: Long))"}`
- `{"description": "KMP uses lowercase dedup in mergeSuggestions — slightly more aggressive than Android's exact equals comparison. Remote suggestions matching a local suggestion by lowercase query are removed.", "reason": "Case-insensitive dedup is a reasonable behavioral choice for search suggestions. User searches for 'Cats' and 'cats' are effectively the same query.", "status": "accepted", "sourceRef": "SearchFragment.java:781 (remote.removeIf with SuggestionItem.equals — query-only)", "targetRef": "InMemorySearchHistoryRepository.kt:86 (seen = local.mapTo(mutableSetOf()) { it.query.lowercase() })"}`
- `{"description": "KMP suggestion panel show on focus/click does not gate on showLocalSuggestions || showRemoteSuggestions or !isErrorPanelVisible. The panel shows regardless of these conditions. The suggestion content is still gated by these flags in the fetch logic.", "reason": "Low severity — the panel shows but may be empty if no suggestion sources are enabled. The actual suggestion content is correctly gated.", "status": "accepted", "sourceRef": "SearchFragment.java:664-680 (showSuggestionsPanel gates on showLocal || showRemote && !isErrorPanelVisible)", "targetRef": "SearchScreen.kt:403-406, 419 (onSearchClick sets panel visible without flag check)"}`
- `{"description": "All 9 search-related user-facing strings are hardcoded English literals in SearchScreen.kt instead of using string resources. The KMP project does not have a full string resource system for search-specific strings.", "reason": "Adding a string resource system for search-specific strings is out of scope for this incremental migration. Accepted per design.md Section 4.4.", "status": "accepted", "sourceRef": "strings.xml (search, clear, search_no_results, delete_item_search_history, delete, cancel, did_you_mean, search_showing_result_for, search_with_service_name)", "targetRef": "SearchScreen.kt (hardcoded English literals at lines 376, 384, 389, 658, 761, 805)"}`
- `{"description": "All icons (ic_close, ic_history, ic_search_add, etc.) are drawn with Compose Canvas instead of using vector drawable XML. Visually equivalent.", "reason": "Canvas drawing is pure-commonMain with no platform-specific code. Avoids cross-platform drawable resource differences.", "status": "accepted", "sourceRef": "item_search_suggestion.xml:32,67 (ic_history, ic_search_add drawables); toolbar_search_layout.xml:51 (ic_close)", "targetRef": "SearchScreen.kt:1081-1088 (CloseIcon), 1109-1120 (HistoryIcon), 1123-1140 (SearchGlyphSmall), 1143-1167 (SearchAddIcon)"}`

---

Machine-readable source: `validation_gap_report.json`
