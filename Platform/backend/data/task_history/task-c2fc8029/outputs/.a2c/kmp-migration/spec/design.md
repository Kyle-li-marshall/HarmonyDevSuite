# Design Document — Search History (搜索历史) Feature

## 1. Architecture Overview

### 1.1 Android Architecture (Legacy)

```
┌─────────────────────────────────────────────────────────┐
│                    SearchFragment                       │
│              (Fragment + ViewBinding + Icepick)         │
│                                                         │
│  ┌─────────────┐  ┌──────────────┐  ┌────────────────┐ │
│  │  UI Views   │  │  Controllers │  │  State (@State)│ │
│  │  (XML)      │  │  (search,    │  │  (Icepick)     │ │
│  │             │  │   suggest)   │  │                │ │
│  └──────┬──────┘  └──────┬───────┘  └────────────────┘ │
│         │                │                               │
│         │    ┌───────────┴───────────┐                   │
│         │    │  RxJava3 Streams      │                   │
│         │    │  (PublishSubject,     │                   │
│         │    │   debounce, switchMap)│                   │
│         │    └───────┬───────────────┘                   │
│         │            │                                   │
└─────────┼────────────┼───────────────────────────────────┘
          │            │
          ▼            ▼
┌──────────────┐  ┌──────────────────┐
│ HistoryRecord │  │  ExtractorHelper │
│   Manager     │  │  (network)       │
│  (Room DAO)   │  │                  │
└──────┬───────┘  └──────────────────┘
       │
       ▼
┌──────────────┐
│  Room DB     │
│ search_history│
│  (SQLite)    │
└──────────────┘
```

**Pattern**: MVP/MVVM hybrid. Fragment acts as both View and Controller. HistoryRecordManager wraps Room DAO. RxJava3 for reactive suggestion streams. SharedPreferences for settings (read via NewPipeSettings).

### 1.2 KMP Architecture (Target)

```
┌─────────────────────────────────────────────────────────┐
│                    SearchScreen                         │
│              (@Composable + rememberSaveable)           │
│                                                         │
│  ┌─────────────┐  ┌──────────────┐  ┌────────────────┐ │
│  │  Compose UI │  │  Event Hdrs   │  │  State        │ │
│  │  (Canvas,   │  │  (onSearch,   │  │  (remember    │ │
│  │   LazyCol)  │  │   onSuggest)  │  │   Saveable)   │ │
│  └──────┬──────┘  └──────┬───────┘  └────────────────┘ │
│         │                │                               │
│         │    ┌───────────┴───────────┐                   │
│         │    │  Kotlin Coroutines    │                   │
│         │    │  (LaunchedEffect,      │                   │
│         │    │   delay, Flow)         │                   │
│         │    └───────┬───────────────┘                   │
│         │            │                                   │
└─────────┼────────────┼───────────────────────────────────┘
          │            │
          ▼            ▼
┌──────────────────┐  ┌──────────────────────┐
│ InMemorySearch   │  │  NetworkSearch       │
│ HistoryRepository│  │  Repository          │
│ (StateFlow +     │  │  (Piped API)         │
│  writeback)      │  │                      │
└──────┬───────────┘  └──────────────────────┘
       │
       ▼
┌──────────────────┐
│ SearchHistory    │  expect/actual pattern
│ Storage         │  ├── androidMain: SharedPreferences
│ (platform)      │  ├── iosMain: NSUserDefaults
│                 │  └── ohosMain: File system (posix)
└─────────────────┘
```

**Pattern**: MVVM with Compose. SearchScreen is a stateful Composable. InMemorySearchHistoryRepository uses StateFlow + writeback persistence. Coroutines for async suggestion fetch with debounce. Platform-specific storage via expect/actual.

---

## 2. Component Design

### 2.1 SearchScreen (KMP)

**File**: `composeApp/src/commonMain/kotlin/com/example/kmp/myapplication/search/ui/SearchScreen.kt`

**Responsibilities**:
- Render search toolbar (BasicTextField + clear button + filter menu)
- Render suggestion panel (LazyColumn with suggestion items)
- Render search results (LazyColumn with mixed stream/channel/playlist items)
- Render correct suggestion banner, meta info, empty state, error panel, loading
- Manage search state (searchText, lastSearchedString, contentFilter, results, loading, error)
- Fetch suggestions with 120ms debounce
- Record search history via `historyRepository.onSearched(query)`
- Handle suggestion interactions (click, insert, long-click delete, swipe delete)
- Handle back press (hide panel + restore last search)

**Key parameters**:
- `initialQuery: String` — initial search query
- `repository: SearchRepository` — network search data source (default: NetworkSearchRepository)
- `historyRepository: InMemorySearchHistoryRepository` — search history (default: SharedSearchHistoryRepository)
- `showLocalSuggestions: Boolean` (default: true) — enable local (history) suggestions
- `showRemoteSuggestions: Boolean` (default: true) — enable remote suggestions
- `onBack`, `onStreamClick`, `onChannelClick`, `onPlaylistClick`, `onUrlDetected` — navigation callbacks

### 2.2 InMemorySearchHistoryRepository (KMP)

**File**: `composeApp/src/commonMain/kotlin/com/example/kmp/myapplication/search/data/InMemorySearchHistoryRepository.kt`

**Responsibilities**:
- `onSearched(query)`: Record search query with dedup (case-insensitive) and cap at 200 entries
- `relatedSearches(prefix, limit)`: Return suggestions matching prefix (or all if blank), most-recent-first
- `deleteQuery(query)`: Remove all entries matching query (case-insensitive)
- `deleteAll()`: Clear all entries
- `mergeSuggestions(local, remote, limit)`: Merge local+remote with dedup (local first, remote deduped by lowercase)
- Writeback persistence via `onChanged` callback → platform storage

**Data model**: `HistoryEntry(query: String, sequence: Long)` — atomic counter for recency ordering instead of wall clock.

### 2.3 SearchHistoryPersistence (KMP)

**File**: `composeApp/src/commonMain/kotlin/com/example/kmp/myapplication/search/data/SearchHistoryPersistence.kt`

**Responsibilities**:
- `SearchHistoryStorage` interface: `read(): String?`, `write(value: String)`
- `createSearchHistoryStorage()` expect function with platform actuals
- `createPersistedSearchHistoryRepository()`: Factory that wires storage to InMemorySearchHistoryRepository
- `encodeSearchHistory(entries)`: Serialize to TSV format (`H\t<seq>\t<query>\n`)
- `decodeSearchHistory(text)`: Deserialize from TSV format with field escaping

**Platform implementations**:
- `androidMain`: SharedPreferences (key: `search_history_v1`)
- `iosMain`: NSUserDefaults (key: `search_history_v1`)
- `ohosMain`: File system (posix fopen/fputs/fgets, file: `search_history_v1.tsv`, multiple path fallbacks)

### 2.4 SearchModels (KMP)

**File**: `composeApp/src/commonMain/kotlin/com/example/kmp/myapplication/search/model/SearchModels.kt`

**Types**:
- `SuggestionItem(query: String, fromHistory: Boolean)` — equals/hashCode by query only (mirrors Android SuggestionItem)
- `SearchFilter` enum: All, Videos, Channels, Playlists (maps to Piped API filter values)
- `SearchMeta(correctedQuery, isCorrected, metaInfoText)` — mirrors SearchInfo metadata
- `SearchResultItem` sealed interface: Stream, Channel, Playlist (mirrors InfoItem hierarchy)

---

## 3. Mapping: Android → KMP

### 3.1 UI Component Mapping

| Android (XML/Fragment) | KMP (Compose) | Parity |
|------------------------|---------------|--------|
| fragment_search.xml (RelativeLayout) | SearchScreen Column | full |
| toolbar_search_layout.xml (FrameLayout) | SearchToolbar Column | full |
| toolbar_search_edit_text (NewPipeEditText) | BasicTextField | full |
| toolbar_search_clear (FrameLayout + ImageView) | Box.clickable + CloseIcon Canvas | full |
| suggestions_panel (LinearLayout) | SuggestionPanel (shown when visible) | full |
| suggestions_list (RecyclerView + SuggestionListAdapter) | LazyColumn + SuggestionItemRow | full |
| item_suggestion_icon (ImageView) | HistoryIcon / SearchGlyphSmall Canvas | full |
| item_suggestion_query (TextView) | Text Composable | full |
| suggestion_insert (LinearLayout + ImageView) | Box.clickable + SearchAddIcon Canvas | full |
| correct_suggestion (TextView) | CorrectSuggestionBanner Row | full |
| search_meta_info_text_view (TextView) | Text + HorizontalDivider | full |
| items_list (RecyclerView) | LazyColumn (results) | full |
| empty_state_view (LinearLayout) | EmptyState Column | full |
| loading_progress_bar (ProgressBar) | CircularProgressIndicator | full |
| error_panel (include) | ErrorPanel Column | full |
| ItemTouchHelper (swipe-to-delete) | detectHorizontalDragGestures | full |

### 3.2 Data Layer Mapping

| Android | KMP | Parity |
|---------|-----|--------|
| HistoryRecordManager | InMemorySearchHistoryRepository | partial |
| SearchHistoryEntry (Room entity) | HistoryEntry (data class) | accepted_difference |
| SearchHistoryDAO (Room DAO) | InMemorySearchHistoryRepository methods | accepted_difference |
| NewPipeDatabase (Room) | InMemorySearchHistoryRepository StateFlow + writeback | accepted_difference |
| SharedPreferences (enable_search_history) | Not present (always records) | gap |
| NewPipeSettings.showLocalSearchSuggestions | showLocalSuggestions parameter (hardcoded true) | gap |
| NewPipeSettings.showRemoteSearchSuggestions | showRemoteSuggestions parameter (hardcoded true) | gap |

### 3.3 Reactive Stream Mapping

| Android (RxJava3) | KMP (Coroutines/Compose) |
|-------------------|--------------------------|
| PublishSubject<String> suggestionPublisher | LaunchedEffect(searchText.text, ...) |
| debounce(120ms) | delay(120) in LaunchedEffect |
| switchMap (cancel previous) | LaunchedEffect cancellation (new key cancels old) |
| Observable.zip(local, remote, merge) | Sequential local + remote fetch + mergeSuggestions |
| Schedulers.io() | LaunchedEffect default dispatcher |
| AndroidSchedulers.mainThread() | Compose main thread (automatic) |
| CompositeDisposable | LaunchedEffect lifecycle |
| Maybe.fromCallable (Room) | Synchronous in-memory operations |

---

## 4. Key Design Decisions

### 4.1 In-Memory + File Persistence vs Room SQLite

**Decision**: KMP uses in-memory StateFlow with writeback to platform file storage instead of Room SQLite.

**Rationale**: Room is Android-specific. SQLDelight is the KMP equivalent but is not used in this project. The search history scope is simple enough (query + sequence, prefix matching, most-recent-first ordering) that in-memory + file persistence is functionally equivalent. The project's history module already uses this pattern (`InMemoryHistoryRepository`).

**Trade-off**: No SQL query support (LIKE prefix, GROUP BY). These are replicated in-memory with `startsWith` and list filtering. Performance is acceptable for the 200-entry cap.

### 4.2 Canvas-Drawn Icons vs Vector Drawables

**Decision**: All icons (ic_close, ic_history, ic_search_add, etc.) are drawn with Compose Canvas instead of using vector drawable XML.

**Rationale**: Avoids cross-platform drawable resource differences. Canvas drawing is pure-commonMain with no platform-specific code. Visually equivalent.

### 4.3 Atomic Counter vs OffsetDateTime for Recency

**Decision**: KMP uses an atomic counter (`atomic(initialMax + 1)`) for recency ordering instead of `OffsetDateTime.now()`.

**Rationale**: Keeps the class pure-commonMain with no platform date/time APIs. Matches the pattern used by `InMemoryTimedCache` with `TimeSource.Monotonic`. The counter increments on each `onSearched` call, providing monotonic ordering.

### 4.4 Hardcoded English Strings

**Decision**: All user-facing strings are hardcoded English literals in SearchScreen.kt.

**Rationale**: The KMP project does not have a full string resource system for search-specific strings. Adding one is out of scope for this incremental migration. Accepted difference.

---

## 5. Legacy Hybrid Risks

### 5.1 Missing Settings UI Integration

The Android source reads `showLocalSuggestions` and `showRemoteSuggestions` from SharedPreferences in `onAttach()`. The KMP project has these as Composable parameters but they are hardcoded to `true` in `App.kt:280`. There is no settings screen to toggle them.

**Risk**: Users cannot control which suggestion sources are shown. The feature works with defaults but lacks the Android configurability.

**Mitigation**: Wire `showLocalSuggestions`/`showRemoteSuggestions` to a settings preference store (e.g., `createSettingsStore()`) in a future increment.

### 5.2 Missing Search History Enable/Disable

Android's `HistoryRecordManager.onSearched()` checks `isSearchHistoryEnabled()` before recording. KMP's `InMemorySearchHistoryRepository.onSearched()` always records.

**Risk**: Users cannot disable search history recording.

**Mitigation**: Add an `isEnabled` check in `onSearched()` gated by a settings preference, or add the check in `SearchScreen.performSearch()` before calling `onSearched()`.

### 5.3 Single-Service Architecture

Android's NewPipe supports multiple streaming services (YouTube, PeerTube, etc.) with `serviceId`. KMP uses a single Piped API backend. Search history does not track `serviceId`.

**Risk**: Low — if multi-service support is added later, history entries won't distinguish services.

**Mitigation**: Accepted difference for this migration scope.

---

## 6. File Inventory

### 6.1 Android Source Files (In-Scope)

| File | Lines | Role |
|------|-------|------|
| SearchFragment.java | 1168 | UI owner, search controller, suggestion manager |
| HistoryRecordManager.java | 318 | Search history data layer (Room) |
| NewPipeSettings.java | 188 (L120-143 relevant) | Settings readers |
| SearchHistoryEntry.kt | 47 | Room entity |
| SearchHistoryDAO.kt | 43 | Room DAO |
| fragment_search.xml | 120 | Layout |
| toolbar_search_layout.xml | 56 | Toolbar layout |
| item_search_suggestion.xml | 71 | Suggestion item layout |
| history_settings.xml | 84 | Settings preferences |
| content_settings.xml | 171 (L85-93 relevant) | Settings preferences |

### 6.2 KMP Target Files (In-Scope)

| File | Lines | Role |
|------|-------|------|
| SearchScreen.kt | 1167 | UI owner (Compose) |
| InMemorySearchHistoryRepository.kt | 109 | Search history repository |
| SearchHistoryPersistence.kt | 75 | Persistence interface + encode/decode |
| SearchRepository.kt | 76 | Search repository interface |
| SearchModels.kt | 85 | Models (SuggestionItem, SearchFilter, etc.) |
| SearchHistoryPersistence.android.kt | 15 | Android platform storage |
| SearchHistoryPersistence.ios.kt | 15 | iOS platform storage |
| SearchHistoryPersistence.ohos.kt | 73 | OHOS platform storage |
| SearchRepositoryTest.kt | 511 | Tests |
| App.kt | 489 (L280-299 relevant) | Navigation wiring |

### 6.3 Missing Android Source Files

| File | Impact |
|------|--------|
| SuggestionItem.kt | Not in android_source copy; class signature known |
| SuggestionListAdapter.kt | Not in android_source copy; adapter behavior inferred from SearchFragment.java usage |
