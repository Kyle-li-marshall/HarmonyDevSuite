# Gate Enforcement And Evidence Rules

Read this reference before every phase transition and whenever running in inline fallback mode.

## Principle

Phase gates are evidence checks, not self-assessments. A gate decision is invalid unless it cites concrete artifacts and evidence pointers that another agent or human can inspect.

Do not write "checked", "compared", "verified", or "matches" without pointing to the exact evidence used.

## Evidence Pointer Contract

Every gate-valid finding must include at least one concrete pointer:

- source file path plus symbol and line range when available.
- target file path plus symbol and line range when available.
- artifact path under `.a2c/kmp-migration`.
- command log path under `.a2c/kmp-migration/logs`.
- screenshot, rendered image, recording, or manual evidence path.
- test case ID and test log path.

File existence is not evidence. A cited artifact must contain the data needed to support the claim.

## Anti-Rubber-Stamp Rules

- The node that created or modified an artifact cannot be the only node to certify the phase gate that consumes it.
- Inline fallback mode is allowed, but it must produce a separate gate-audit artifact under `.a2c/kmp-migration/nodes/<phase>/gate-audit.md` that lists evidence pointers and explicit limitations.
- If a required role is not actually run, the report must say `NOT_RUN` or `BLOCKED`. Do not imply it ran.
- `DRAFT` removal does not make an artifact valid. The artifact must contain required source-backed content and evidence pointers.
- "I compared" is not a valid finding. Use concrete item IDs and evidence paths.

## Hard UI Gate

For UI-bearing scopes, Phase 2 must not begin until Phase 1 has produced:

```text
.a2c/kmp-migration/nodes/phase1/reachable_ui_graph.json
.a2c/kmp-migration/nodes/phase1/ui_tree.json
.a2c/kmp-migration/nodes/phase1/ui_tree.schema.json
.a2c/kmp-migration/nodes/phase1/ui_parity_matrix.json
```

Required checks:

- `reachable_ui_graph.json` starts from the requested scope entry points and resolves all UI-bearing dynamic edges, including navigation helpers, fragment/page factories, `ViewPager`/`ViewPager2` children, `RecyclerView`/`ListView` adapters, ViewHolder item types, and item layout templates. Unresolved edges must be marked `blocked` or `out_of_scope` with impact.
- `ui_tree.json` uses `schemaVersion: 1.2`.
- `ui_tree.json` contains `reachableUiGraph`, `resourceGraph`, per-node `resolvedVisual`, per-screen `stateMatrix`, and per-screen `renderParity`.
- `validate_ui_tree.mjs` has been executed and its command/log/result is recorded.
- `ui_tree.json` contains source-backed visual specs, resources, state conditions, bindings/events, navigation routes, and `modifierFlow` where applicable.
- Every resolved UI-bearing edge in `reachable_ui_graph.json` has a corresponding node or explicit blocked/out-of-scope record in `ui_tree.json`.
- `ui_parity_matrix.json` contains source-backed UI IDs for screens, states, resources, interactions, navigation effects, and data bindings.
- Every resolved adapter item template from `reachable_ui_graph.json` has a corresponding `ui_parity_matrix.json` ID.
- Missing visual details are listed as blocked/unknown with impact, not silently omitted.

Container-only extraction is a gate failure. A UI contract is insufficient when it stops at a `ViewPager`, `FragmentContainerView`, `RecyclerView`, `ListView`, adapter class, or generic content node while downstream pages/item templates are reachable in source.

## Hard Logic Gate

For behavior-bearing scopes, Phase 2 must not begin until Phase 1 has produced:

```text
.a2c/kmp-migration/nodes/phase1/logic_behavior_contract.json
```

Required checks:

- Behavior IDs exist for in-scope triggers, branches, outputs, error cases, side effects, and async/lifecycle behavior.
- Each behavior ID cites source evidence.
- Missing behavior evidence is listed as blocked/unknown with impact.

## UI Evidence Requirement

For UI-bearing scopes, Phase 3 validation must include source-backed UI evidence:

- `ui_tree.json` visual specs, resources, state conditions, bindings/events, navigation, and modifier flow where applicable.
- `ui_parity_matrix.json` IDs for screens, states, resources, interactions, navigation effects, and data bindings.
- target implementation evidence such as Compose modifiers/layout code, resource mappings, route handlers, state owners, and interaction handlers.
- any available runtime/manual evidence paths when they already exist.

Do not require installing the original Android APK and migrated Android/KMP APK on emulators, driving both apps into matching state, or producing screenshot diffs in the default migration validation path. That path is too expensive for the normal gate.

Screenshot diff is an explicit opt-in extended review only. Run it only when the user asks for pixel/screenshot comparison and approves or supplies the required APK/emulator/screenshot setup. When requested, Phase 3 may produce:

```text
.a2c/kmp-migration/nodes/phase3/screenshot-diff-auditor.md
.a2c/kmp-migration/logs/visual/screenshot-diff-results.json
```

Do not claim pixel-level parity unless this extended review actually ran and cites its artifacts. If no source-backed UI contract or reviewable evidence exists, UI fidelity is `PARTIAL` or `BLOCKED`; it cannot be `PASS`.

## Independent Fidelity Requirement

Phase 3 must produce a real `fidelity-auditor` artifact:

```text
.a2c/kmp-migration/nodes/phase3/fidelity-auditor.md
```

If real subagents are unavailable, the inline fallback must still run a distinct fidelity-auditor pass and write the artifact. If this cannot be done, validation is `BLOCKED`.

The fidelity artifact must compare:

- `reachable_ui_graph.json`
- `ui_tree.json`
- `ui_parity_matrix.json`
- `logic_behavior_contract.json`
- source evidence
- target evidence
- screenshots/manual visual evidence when UI is in scope

For UI-bearing scopes, the fidelity artifact must include at least one complete source-to-target rendered path per primary screen/state. For page/list UIs this path must include the dynamic child page or fragment plus adapter/ViewHolder/item-template evidence. If the path cannot be completed, the corresponding UI fidelity verdict is `PARTIAL` or `BLOCKED`.

## Independent Gate Review Requirement

Before Phase 3 can produce the final validation report, a read-only gate reviewer must inspect `.a2c/kmp-migration/nodes/phase3/gate-audit.md` and write:

```text
.a2c/kmp-migration/nodes/phase3/gate-reviewer.md
```

The gate reviewer must sample at least 10 evidence pointers, or all pointers if fewer than 10, and verify that sampled evidence supports the gate claims. It must also verify that required role artifacts exist when they are claimed as run.

Reviewer modes:

- `REAL_REVIEWER`: a distinct subagent or human reviewed the gate evidence.
- `INLINE_FALLBACK`: the same main agent performed a separate read-only review because distinct review tooling was unavailable.

`INLINE_FALLBACK` is an audit trail and limitation disclosure, not true independence. The report must not call it independent. If the gate reviewer verdict is `FAIL` or `BLOCKED`, Phase 3 is blocked.

## Gate Audit Output

Before advancing, write:

```text
.a2c/kmp-migration/nodes/<phase>/gate-audit.md
```

Required sections:

- Gate name.
- Required artifacts.
- Commands executed.
- Evidence pointers checked.
- Missing or weak evidence.
- Independent reviewer: role/node name and mode (`REAL_REVIEWER` or `INLINE_FALLBACK`).
- Decision: `advance`, `continue`, or `blocked`.

If `Evidence pointers checked` is empty, the decision must be `blocked`.
