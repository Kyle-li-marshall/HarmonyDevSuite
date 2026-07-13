# Validation Gap Report — Round 4

## Scope

**Feature**: 首页 > 搜索 > 搜索历史 (Search History)

**Selected leaf paths**:
- 首页 > 搜索 > 搜索历史 > 搜索历史
- 首页 > 搜索 > 搜索历史 > 搜索历史自动记录
- 首页 > 搜索 > 搜索历史 > 搜索历史建议设置

**Source**: `scope_binding.json` (focused_incremental mode)

---

## 1. Final Verdict

### **PASSED**

All 3 selected leaf features are implemented with **full parity** in the target KMP project. All upstream artifacts (prd.md, design.md, verification.md, migration-plan.md, ui_tree.json, ui_parity_matrix.json, resource_parity_matrix.json, logic_behavior_contract.json, logic_fill_status.json, resource_fill_status.json) and the actual target tree agree.

The harmonyApp build succeeds (BUILD SUCCESSFUL, exit code 0). The target tree was verified directly against contract claims via source file inspection of 8 key files.

---

## 2. Round-3 Issues Resolved

Round-3 reported 4 `missing_contract` blockers claiming phase1 artifacts did not exist. All were **false positives** caused by relative path resolution. This round verified all 4 artifacts exist and are valid via canonical absolute paths:

| Issue | Resolution | Verified |
|-------|------------|----------|
| missing-artifact-ref-uitree | false_positive_path_resolution | YES (173 lines, 14 nodes) |
| missing-artifact-ref-uiparitymatrix | false_positive_path_resolution | YES (244 lines, 11 features) |
| missing-artifact-ref-resourceparitymatrix | false_positive_path_resolution | YES (260 lines, 22 resources) |
| missing-artifact-ref-logicbehaviorcontract | false_positive_path_resolution | YES (451 lines, 9 contracts) |

---

## 3. Contract Coverage

| Contract | Feature | Parity | Verified |
|----------|---------|--------|----------|
| LB-001 | 搜索历史自动记录 (auto-recording) | full | YES |
| LB-002 | 搜索历史建议设置 (local suggestions) | full | YES |
| LB-003 | 搜索历史建议设置 (merge local+remote) | full | YES |
| LB-004 | 搜索历史建议设置 (120ms debounce) | full | YES |
| LB-005 | 搜索历史 (delete single item) | full | YES |
| LB-006 | 搜索历史 (back press) | full | YES |
| LB-007 | 搜索历史 (panel show/hide) | full | YES |
| LB-008 | 搜索历史建议设置 (source gating) | full | YES |
| LB-009 | 搜索历史 (persistence) | full | YES |

**Totals**: 9 contracts — 9 full parity, 0 partial, 0 blocked

---

## 4. UI Coverage

| Metric | Value |
|--------|-------|
| Total UI nodes | 14 |
| Implemented | 14 |
| Blocked | 0 |

---

## 5. Resource Coverage

| Status | Count |
|--------|-------|
| Implemented | 15 |
| Accepted difference | 7 |
| Missing | 0 |

All 6 previously-missing settings resources (3 strings + 3 preference layouts) were remediated in round-2 and verified present in the target tree.

---

## 6. Remediation History

### Round 2 Fixes (all verified present)

| Issue | Fix | Evidence |
|-------|-----|----------|
| DIFF-SEARCH-HISTORY-TOGGLE | `isEnabled` gate in `onSearched()` + `searchHistoryEnabled` param in `SearchScreen` + `SettingsStore` wiring in `App.kt` | InMemorySearchHistoryRepository.kt:28,46; SearchScreen.kt:154,213-215; App.kt:137-139 |
| DIFF-LOCAL-SUGG-SETTINGS | `showLocalSuggestions` wired to `SettingsStore` via `getBooleanFlow` + `SearchSettingsScreen` Switch UI | App.kt:140-142,298; SearchSettingsScreen.kt:87-93 |
| DIFF-REMOTE-SUGG-SETTINGS | `showRemoteSuggestions` wired to `SettingsStore` via `getBooleanFlow` + `SearchSettingsScreen` Switch UI | App.kt:143-145,299; SearchSettingsScreen.kt:96-103 |
| DIFF-CLEAR-HISTORY-UI | Clear search history button + confirmation `AlertDialog` in `SearchSettingsScreen` + `deleteAll()` wiring | SearchSettingsScreen.kt:107-150; App.kt:459-461 |

### Round 3 Fixes

No code changes — all 4 issues were false-positive path resolution errors.

---

## 7. Accepted Differences (Low Severity)

| ID | Description | Severity | Status |
|----|-------------|----------|--------|
| LB-001-D2 | Room SQLite → in-memory+file persistence | low | accepted |
| LB-001-D3 | No serviceId tracking (single-service) | low | accepted |
| LB-003-D1 | Lowercase dedup (slightly more aggressive) | low | accepted |
| LB-007-D1 | Panel show doesn't gate on suggestion flags | low | accepted |
| LB-009-D1 | Room SQLite vs in-memory+file persistence | low | accepted |
| LB-009-D2 | creation_date vs atomic counter for ordering | low | accepted |

All remaining differences are low-severity accepted architectural choices, not blockers.

---

## 8. Build & Package Status

| Check | Result |
|-------|-------|
| harmonyApp build (entry@default, debug) | BUILD SUCCESSFUL (exit code 0, 544ms) |
| Build errors | 0 |
| HAP packaged | YES |
| Signed | YES |
| Warnings | Non-blocking (deprecated getContext, resource string conflicts) |

---

## 9. Target Tree Verification Evidence

The following source files were read directly from the target project to verify implementation matches contract claims:

### 9.1 InMemorySearchHistoryRepository.kt
- `isEnabled: () -> Boolean = { true }` constructor param (L28)
- `if (!isEnabled()) return` gate in `onSearched()` (L46)
- Dedup via `filterNot { it.query.equals(query, ignoreCase = true) }` (L51)
- Cap at `MAX_ENTRIES = 200` (L53, L110)
- `relatedSearches` with prefix match (L64-72)
- `deleteQuery` (L78-80), `deleteAll` (L74-76)
- `mergeSuggestions` with lowercase dedup (L88-100)
- `SharedSearchHistoryRepository` singleton (L115)

### 9.2 SearchScreen.kt
- `searchHistoryEnabled: Boolean = true` parameter (L154)
- `if (searchHistoryEnabled) { historyRepository.onSearched(query) }` gate (L213-215)
- `delay(120)` debounce (L331)
- Local/remote suggestion gating (L336-361)
- `mergeSuggestions` call (L355)
- `PlatformBackHandler` for back-press (L365-371)
- Delete suggestion `AlertDialog` (L376-395)

### 9.3 SearchSettings.kt
- 3 settings keys: `ENABLE_SEARCH_HISTORY`, `SHOW_LOCAL_SUGGESTIONS`, `SHOW_REMOTE_SUGGESTIONS` (L20-23)
- 3 defaults all `true` (L25-29)
- `loadSearchSettings` loader (L37-50)

### 9.4 SearchSettingsScreen.kt
- Search history Switch (L76-83)
- Local suggestions Switch (L87-93)
- Remote suggestions Switch (L96-103)
- Clear search history row (L107-128)
- Clear confirmation AlertDialog (L134-150)

### 9.5 App.kt
- `settingsStore = remember { createSettingsStore() }` (L136)
- `enableSearchHistory` reactive read via `getBooleanFlow` + `collectAsState` (L137-139)
- `showLocalSearchSuggestions` reactive read (L140-142)
- `showRemoteSearchSuggestions` reactive read (L143-145)
- `SearchScreen(showLocalSuggestions = ..., showRemoteSuggestions = ..., searchHistoryEnabled = ...)` (L296-300)
- `SearchSettingsScreen(onClearSearchHistory = { SharedSearchHistoryRepository.deleteAll() })` (L459-463)

### 9.6 SearchHistoryPersistence.kt
- `SearchHistoryStorage` interface (L3-6)
- `createPersistedSearchHistoryRepository` factory (L10-20)
- TSV encode with field escaping (L22-31)
- TSV decode with unescaping (L33-44)

### 9.7 SearchHistoryPersistence.ohos.kt
- posix `fopen`/`fputs`/`fgets`/`fclose` (L10-16)
- Multiple OHOS path fallbacks: `$HOME`, `/data/storage/el2/base/haps/entry/files`, `/data/storage/el2/base/files`, `.` (L51-63)
- `mkdir` for path creation (L60)
- `fgets` buffer read loop (L65-72)

### 9.8 SearchRepositoryTest.kt
- `onSearchedPromotesQueryToHead` (L196)
- `onSearchedDeduplicatesSameQuery` (L209)
- `onSearchedSkippedWhenIsEnabledReturnsFalse` (L222) — validates the isEnabled gate fix
- `relatedSearchesPrefixMatch` (L238)
- `relatedSearchesEmptyPrefixReturnsAll` (L251)
- `deleteQueryRemovesEntry` (L261)
- `mergeSuggestionsLocalFirstRemoteDeduped` (L274)
- `mergeSuggestionsRespectsLimit` (L295)

---

## 10. Conclusion

The search history feature scope is **fully validated and PASSED**. All 3 selected leaf features are implemented with full parity. All 9 logic-behavior contracts, all 14 UI tree nodes, and all 22 resources are accounted for. The 4 round-3 false-positive issues are resolved. The harmonyApp builds successfully. The target tree was verified directly against all contract claims.

No blocking issues remain. No further migration fixes are required.
