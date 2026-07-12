# PRD — Search History (搜索历史) Feature

## 1. Overview

This document defines the product requirements for the **Search History** feature scope within the NewPipe Android-to-KMP migration. The scope covers search query auto-recording, search history-based suggestions, and the settings that control suggestion sources.

**Scope source**: `scope_binding.json` (focused_incremental mode)

**Selected feature paths**:
- `首页 > 搜索 > 搜索历史 > 搜索历史` — Search history (display/interaction)
- `首页 > 搜索 > 搜索历史 > 搜索历史自动记录` — Search history auto-recording
- `首页 > 搜索 > 搜索历史 > 搜索历史建议设置` — Search history suggestion settings

---

## 2. User Stories

### 2.1 Search History Auto-Recording (搜索历史自动记录)

**As a user**, when I submit a search query, I want the query to be automatically saved to search history so that it can be used for future suggestions.

**Acceptance criteria**:
- AC-1: When a search is performed (not a URL), the query is recorded in search history.
- AC-2: If the query matches the most recent search, it is not duplicated — only its recency is updated (dedup).
- AC-3: Search history entries are persisted across app sessions.
- AC-4: Search history is capped at a maximum number of entries (200 in KMP; unlimited in Android Room DB but effectively bounded by usage).
- AC-5: (Android-only) Search history recording can be enabled/disabled via a settings toggle (`enable_search_history_key`, default=true). **KMP gap**: this toggle is not yet implemented — recording is always on.

### 2.2 Search History Suggestions (搜索历史建议设置)

**As a user**, when I type in the search box, I want to see suggestions from my search history (local) and/or from the remote search service, so I can quickly repeat previous searches.

**Acceptance criteria**:
- AC-6: Suggestions appear in a panel below the search toolbar when the search field is focused or text is entered.
- AC-7: Suggestions are fetched after a 120ms debounce (user stops typing).
- AC-8: Local suggestions come from search history, matching the current query prefix (case-insensitive). When the query is blank, the most recent unique searches are shown.
- AC-9: When both local and remote suggestions are enabled, local suggestions appear first, and remote suggestions that duplicate local ones (by query) are removed.
- AC-10: The local suggestion limit is 3 when remote suggestions are also shown (to leave room for remote), and 25 when only local suggestions are shown.
- AC-11: Remote suggestions require query length >= 1 character.
- AC-12: Suggestion items from history show a clock/history icon; remote suggestions show a search icon.
- AC-13: (Android-only) The user can toggle local and remote suggestion sources independently via a MultiSelectListPreference (`show_search_suggestions`, default=[local,remote]). **KMP gap**: this settings UI is not yet implemented — both sources default to enabled.

### 2.3 Search History Display & Interaction (搜索历史)

**As a user**, I want to interact with search history suggestions — click to search, insert to edit, long-click or swipe to delete.

**Acceptance criteria**:
- AC-14: Clicking a suggestion item performs a search with that query and closes the suggestion panel.
- AC-15: Clicking the insert button (arrow icon on the right) inserts the suggestion query into the search text field without searching.
- AC-16: Long-clicking a history suggestion (fromHistory=true) shows a delete confirmation dialog.
- AC-17: Swiping a history suggestion left or right deletes it (with a swipe distance threshold).
- AC-18: The delete dialog shows the query as title and a confirmation message with Delete/Cancel buttons.
- AC-19: After deletion, the suggestion list refreshes automatically.
- AC-20: Pressing back when the suggestion panel is visible (and results exist and not loading) hides the panel, hides the keyboard, and restores the last searched query to the search field.
- AC-21: Pressing the clear (X) button when the search field is empty navigates back; when non-empty, clears the text and suggestions and shows the keyboard.

---

## 3. Out of Scope

- **Full search results display and pagination**: The search results list and infinite scroll are part of the broader search feature, not the search history scope. However, since SearchScreen.kt is a single composable, these are co-implemented.
- **Watch/playback history**: Separate from search history.
- **Settings UI**: The settings screen for enabling/disabling search history and choosing suggestion sources is not yet implemented in KMP. The `showLocalSuggestions`/`showRemoteSuggestions` parameters exist in SearchScreen but are hardcoded to `true`.
- **Clear all search history**: The `deleteAll()` method exists in the repository but no UI button triggers it.
- **URL detection and navigation**: Part of the broader search feature, co-implemented but not the focus of search history scope.
- **Content filter menu**: Part of the broader search feature, co-implemented.
- **Correct suggestion banner / meta info**: Part of the broader search feature, co-implemented.

---

## 4. Non-Functional Requirements

- **NFR-1 Performance**: Suggestion fetch must debounce at 120ms to avoid excessive computation/network calls.
- **NFR-2 Persistence**: Search history must survive app restarts. Platform-specific persistence: Android (SharedPreferences), iOS (NSUserDefaults), HarmonyOS (file system).
- **NFR-3 Concurrency**: Suggestion fetch must cancel previous in-flight requests when the query changes (switchMap/coroutine cancellation).
- **NFR-4 Dedup**: Identical queries (case-insensitive) must not appear multiple times in history.
- **NFR-5 Ordering**: Search history suggestions must be ordered most-recent-first.

---

## 5. Data Model

### 5.1 Android (Room)

```
SearchHistoryEntry:
  id: Long (auto-increment PK)
  creation_date: OffsetDateTime
  service_id: Int
  search: String

Table: search_history (indexed on search column)
```

### 5.2 KMP (In-Memory + File)

```
HistoryEntry:
  query: String
  sequence: Long (atomic counter for recency ordering)

Persistence: TSV format (H\t<sequence>\t<query>\n) per line
Platform storage: Android=SharedPreferences, iOS=NSUserDefaults, OHOS=file
Max entries: 200
```

---

## 6. Settings Model

### 6.1 Android Preferences

| Key | Type | Default | Description |
|-----|------|---------|-------------|
| `enable_search_history_key` | Boolean (Switch) | true | Enable/disable search history recording |
| `show_search_suggestions_key` | String Set (MultiSelect) | [local, remote] | Which suggestion sources to show |
| `clear_search_history_key` | Action | — | Clear all search history button |

### 6.2 KMP Current State

| Parameter | Default | Wired to Settings? |
|-----------|---------|-------------------|
| `showLocalSuggestions` | true | No (hardcoded) |
| `showRemoteSuggestions` | true | No (hardcoded) |
| (enable search history) | N/A | No (always records) |
| (clear search history) | N/A | No (deleteAll() exists, no UI button) |

---

## 7. Traceability

| Feature Path | User Story | Acceptance Criteria | Android Source | KMP Source | Status |
|-------------|-----------|---------------------|----------------|------------|--------|
| 搜索历史自动记录 | 2.1 | AC-1 to AC-5 | SearchFragment.java:868; HistoryRecordManager.java:192 | SearchScreen.kt:212; InMemorySearchHistoryRepository.kt:38 | implemented (AC-5 gap) |
| 搜索历史建议设置 | 2.2 | AC-6 to AC-13 | SearchFragment.java:759-816; NewPipeSettings.java:133-143 | SearchScreen.kt:320-358 | implemented (AC-13 gap) |
| 搜索历史 | 2.3 | AC-14 to AC-21 | SearchFragment.java:531-732,697-719,1156-1167 | SearchScreen.kt:531-597,370-392,882-943,362-368 | implemented |
