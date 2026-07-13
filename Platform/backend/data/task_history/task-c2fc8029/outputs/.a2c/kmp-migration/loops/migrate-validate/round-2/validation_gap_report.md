# Validation Gap Report

- Task: `task-c2fc8029`
- Round: `2`
- Verdict: `NEEDS_MIGRATION_FIX`

## Summary

- `round1Verdict`: NEEDS_MIGRATION_FIX
- `round1BlockingIssues`: `5`
- `round2FixesApplied`: `4`
- `round2FixesVerifiedInTargetTree`: `4`
- `round2FixesRemaining`: `0`
- `allBlockingIssuesResolved`: `true`
- `leavesImplemented`: `3`
- `leavesBlocked`: `0`
- `buildGate`: PASS
- `testGate`: PASS
- `fidelityAudit`: PASS — 9/9 contracts verified, 8 full parity (LB-001 promoted to full after gate fix), 1 partial (LB-009, accepted-difference-only)
- `targetTreeVsReportsAgree`: `true`

## Blocking Issues

### missing-artifact-ref-uitree (blocker)

- Type: `missing_contract`
- Contract: uiTree
- Source: -
- Target: -
- Evidence: Artifact reference does not exist: .a2c/kmp-migration/nodes/phase1/ui_tree.json
- Expected: -
- Actual: -
- Rerun Required: `validate`

### missing-artifact-ref-uiparitymatrix (blocker)

- Type: `missing_contract`
- Contract: uiParityMatrix
- Source: -
- Target: -
- Evidence: Artifact reference does not exist: .a2c/kmp-migration/nodes/phase1/ui_parity_matrix.json
- Expected: -
- Actual: -
- Rerun Required: `validate`

### missing-artifact-ref-resourceparitymatrix (blocker)

- Type: `missing_contract`
- Contract: resourceParityMatrix
- Source: -
- Target: -
- Evidence: Artifact reference does not exist: .a2c/kmp-migration/nodes/phase1/resource_parity_matrix.json
- Expected: -
- Actual: -
- Rerun Required: `validate`

### missing-artifact-ref-logicbehaviorcontract (blocker)

- Type: `missing_contract`
- Contract: logicBehaviorContract
- Source: -
- Target: -
- Evidence: Artifact reference does not exist: .a2c/kmp-migration/nodes/phase1/logic_behavior_contract.json
- Expected: -
- Actual: -
- Rerun Required: `validate`

## Accepted Differences

- `{"description": "KMP is single-service (Piped API backend) and does not track serviceId in search history entries. Android supports multiple streaming services with serviceId per SearchHistoryEntry.", "reason": "Architectural difference — KMP uses a single Piped API backend, making serviceId tracking unnecessary for this scope.", "status": "accepted", "sourceRef": "HistoryRecordManager.java:192 (onSearched(serviceId, search)); SearchHistoryEntry.kt:24 (serviceId field)", "targetRef": "InMemorySearchHistoryRepository.kt:44 (onSearched(query: String) — no serviceId)"}`
- `{"description": "Android uses Room SQLite database (search_history table with SearchHistoryEntry entity). KMP uses in-memory StateFlow with file-based persistence (TSV format). Functionally equivalent for search history scope (200-entry cap, prefix matching, most-recent-first ordering).", "reason": "Room is Android-specific. KMP project does not use SQLDelight. In-memory + file persistence is functionally equivalent for the scoped search-history feature.", "status": "accepted", "sourceRef": "HistoryRecordManager.java (Room DAO wrapper); SearchHistoryDAO.kt (Room DAO)", "targetRef": "InMemorySearchHistoryRepository.kt (StateFlow + writeback); SearchHistoryPersistence.kt (TSV encode/decode); platform actuals (android/ios/ohos)"}`
- `{"description": "Android uses creation_date (OffsetDateTime) for recency ordering. KMP uses an atomic counter (sequence: Long) for monotonic ordering. Both achieve most-recent-first ordering.", "reason": "Keeps the repository pure-commonMain with no platform date/time APIs. Matches InMemoryTimedCache pattern.", "status": "accepted", "sourceRef": "SearchHistoryEntry.kt (creation_date: OffsetDateTime)", "targetRef": "InMemorySearchHistoryRepository.kt:30,102 (atomic counter; HistoryEntry(query, sequence: Long))"}`
- `{"description": "KMP uses lowercase dedup in mergeSuggestions — slightly more aggressive than Android's exact equals comparison. Remote suggestions matching a local suggestion by lowercase query are removed.", "reason": "Case-insensitive dedup is a reasonable behavioral choice for search suggestions.", "status": "accepted", "sourceRef": "SearchFragment.java:781 (remote.removeIf with SuggestionItem.equals — query-only)", "targetRef": "InMemorySearchHistoryRepository.kt:93 (seen = local.mapTo(mutableSetOf()) { it.query.lowercase() })"}`
- `{"description": "KMP suggestion panel show on focus/click does not gate on showLocalSuggestions || showRemoteSuggestions or !isErrorPanelVisible. The panel shows regardless; suggestion content is still gated by these flags in the fetch logic.", "reason": "Low severity — the panel may be empty if no suggestion sources are enabled. The actual suggestion content is correctly gated.", "status": "accepted", "sourceRef": "SearchFragment.java:664-680 (showSuggestionsPanel gates on showLocal || showRemote && !isErrorPanelVisible)", "targetRef": "SearchScreen.kt:403-406,419 (onSearchClick sets panel visible without flag check)"}`
- `{"description": "All 9 search-related user-facing strings are hardcoded English literals in SearchScreen.kt / SearchSettingsScreen.kt instead of using string resources. The KMP project does not have a full string resource system for search-specific strings.", "reason": "Adding a string resource system for search-specific strings is out of scope for this incremental migration. Accepted per design.md Section 4.4.", "status": "accepted", "sourceRef": "strings.xml (search, clear, search_no_results, delete_item_search_history, delete, cancel, did_you_mean, search_showing_result_for, search_with_service_name, settings strings)", "targetRef": "SearchScreen.kt + SearchSettingsScreen.kt (hardcoded English literals)"}`
- `{"description": "All icons (ic_close, ic_history, ic_search_add, etc.) are drawn with Compose Canvas instead of using vector drawable XML. Visually equivalent.", "reason": "Canvas drawing is pure-commonMain with no platform-specific code. Avoids cross-platform drawable resource differences.", "status": "accepted", "sourceRef": "item_search_suggestion.xml:32,67; toolbar_search_layout.xml:51", "targetRef": "SearchScreen.kt:1081-1167 (CloseIcon, HistoryIcon, SearchGlyphSmall, SearchAddIcon Canvas composables)"}`

## Artifact References

- `scopeBinding`: `.a2c/kmp-migration/nodes/preflight/scope_binding.json`
- `prd`: `.a2c/kmp-migration/spec/prd.md`
- `design`: `.a2c/kmp-migration/spec/design.md`
- `verification`: `.a2c/kmp-migration/spec/verification.md`
- `migrationPlan`: `.a2c/kmp-migration/spec/migration-plan.md`
- `uiTree`: `.a2c/kmp-migration/nodes/phase1/ui_tree.json`
- `uiParityMatrix`: `.a2c/kmp-migration/nodes/phase1/ui_parity_matrix.json`
- `resourceParityMatrix`: `.a2c/kmp-migration/nodes/phase1/resource_parity_matrix.json`
- `logicBehaviorContract`: `.a2c/kmp-migration/nodes/phase1/logic_behavior_contract.json`
- `logicFillStatus`: `.a2c/kmp-migration/nodes/phase2/logic_fill_status.json`
- `resourceFillStatus`: `.a2c/kmp-migration/nodes/phase2/resource_fill_status.json`
- `migrationFixReport`: `.a2c/kmp-migration/loops/migrate-validate/round-2/migration_fix_report.json`
- `round1ValidationGapReport`: `.a2c/kmp-migration/loops/migrate-validate/round-1/validation_gap_report.json`

---

Machine-readable source: `validation_gap_report.json`
