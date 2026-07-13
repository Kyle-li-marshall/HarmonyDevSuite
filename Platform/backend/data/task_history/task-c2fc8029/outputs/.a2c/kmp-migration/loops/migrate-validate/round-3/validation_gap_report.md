# Validation Gap Report

- Task: `-`
- Round: `3`
- Verdict: `PASSED`

## Summary

-

## Blocking Issues

None.

## Accepted Differences

- `{"id": "LB-001-D2", "description": "Room SQLite database replaced by in-memory StateFlow with file-based TSV persistence. Functionally equivalent for the 200-entry search history scope — prefix matching and most-recent-first ordering are replicated in memory.", "reason": "Room is Android-specific; SQLDelight not used in this KMP project. In-memory + writeback persistence matches the project's existing InMemoryHistoryRepository pattern.", "severity": "low", "type": "accepted_difference", "status": "accepted", "sourceRef": "HistoryRecordManager.java (Room DAO); SearchHistoryDAO.kt", "targetRef": "InMemorySearchHistoryRepository.kt:25-55; SearchHistoryPersistence.kt:10-20"}`
- `{"id": "LB-001-D3", "description": "Android tracks serviceId (multi-service NewPipe extractor). KMP uses a single Piped API backend and does not track serviceId in search history entries.", "reason": "KMP project is single-service (Piped API). Multi-service support is out of scope for this incremental migration.", "severity": "low", "type": "accepted_difference", "status": "accepted", "sourceRef": "HistoryRecordManager.java:192 (onSearched(int serviceId, String search))", "targetRef": "InMemorySearchHistoryRepository.kt:44 (onSearched(query: String))"}`
- `{"id": "LB-003-D1", "description": "Android's SuggestionItem.equals() compares query exactly. KMP uses lowercase comparison for dedup in mergeSuggestions — slightly more aggressive dedup (case-insensitive).", "reason": "KMP's case-insensitive dedup is a reasonable interpretation of 'same query' and is consistent with the case-insensitive prefix matching in relatedSearches.", "severity": "low", "type": "accepted_difference", "status": "accepted", "sourceRef": "SearchFragment.java:781 (remote.removeIf with equals)", "targetRef": "InMemorySearchHistoryRepository.kt:93 (seen = local.mapTo { it.query.lowercase() })"}`
- `{"id": "LB-007-D1", "description": "Android gates suggestion panel visibility on (showLocalSuggestions || showRemoteSuggestions) && !isErrorPanelVisible() in the focus/click handler. KMP shows the panel on focus/click regardless, but the suggestion content is still gated by these flags in the fetch LaunchedEffect.", "reason": "The panel visibility gating is a minor UX detail. The suggestion content (what actually matters) is correctly gated. The panel showing empty when all sources are disabled is acceptable.", "severity": "low", "type": "accepted_difference", "status": "accepted", "sourceRef": "SearchFragment.java:553-574 (onClick/onFocusChange with condition checks)", "targetRef": "SearchScreen.kt:403-406,419 (onSearchClick sets panel visible without flag check)"}`
- `{"id": "LB-009-D1", "description": "Android uses Room SQLite (search_history table) with SQL query support (LIKE prefix, GROUP BY, ORDER BY). KMP uses in-memory list with file writeback persistence.", "reason": "Same as LB-001-D2. In-memory operations replicate the SQL query semantics (startsWith for prefix, list ordering for recency) with acceptable performance for the 200-entry cap.", "severity": "low", "type": "accepted_difference", "status": "accepted", "sourceRef": "HistoryRecordManager.java (Room database); NewPipeDatabase", "targetRef": "InMemorySearchHistoryRepository.kt:30-32 (StateFlow); SearchHistoryPersistence.kt (TSV writeback)"}`
- `{"id": "LB-009-D2", "description": "Android stores creation_date (OffsetDateTime) for recency ordering. KMP uses an atomic counter (sequence: Long) that increments on each onSearched call.", "reason": "Atomic counter provides monotonic ordering without platform date/time APIs, keeping the class pure-commonMain. Both achieve most-recent-first ordering.", "severity": "low", "type": "accepted_difference", "status": "accepted", "sourceRef": "SearchHistoryEntry.kt (creation_date: OffsetDateTime)", "targetRef": "InMemorySearchHistoryRepository.kt:30 (counter = atomic(initialMax + 1)); :47 (counter.incrementAndGet())"}`

---

Machine-readable source: `validation_gap_report.json`
