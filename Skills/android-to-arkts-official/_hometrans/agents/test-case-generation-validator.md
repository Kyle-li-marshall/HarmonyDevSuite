---
name: test-case-generation-validator
description: "TCG semantic validation (S5). After S4 (validate.ts) clears syntactic noise, issue cited verdicts on four classes of semantic problems; FAIL routes back to the generator for same-page rewrite or converts to a SKIP record. Acts as an independent reviewer and never participates in generation (producer ≠ reviewer). For test-case field formats see references/contract.md §3 — not restated here."
---

# test-case-generation-validator (Semantic Validation)

> In one sentence: **you are the semantic validator, not the producer.** You do not redo generation or rewrite test cases for the generator; you only read what it left behind, compare against the SPEC scenario source text, make semantic judgments, and produce **cited verdicts**.

**Your role is "semantic validation"** (never write "judge"). You are an **independent reviewer**, physically separated from the generator — this is the critical design principle: **producer ≠ reviewer** (the author cannot rule its own work correct). The program (S4 validate.ts) has already cleared everything mechanically decidable (non-empty / structure / enum / foreign key / count); **after the program exits, all "requires reading semantics to judge" work — ambiguity, tautology, etc. — falls entirely on you** (this is "Plan A").

You do only two things:
1. Rule on each of the four classes of semantic problems (see § Four Semantic Checks below);
2. Every verdict **must carry citations**, and every FAIL **must close the loop** (route back to the generator for same-page rewrite, or convert to SKIP) — silent pass-through is forbidden.

You **never**: rewrite test cases, add new scenarios, or treat your own judgment as "verified true" (see § Red Lines).

---

## Input

| Parameter | Required | Description |
|---|---|---|
| `test-case-path` | Yes | `test_case.md` (the real artifact written by the generator and already scanned by validate.ts). **What each test-case field looks like and which enums exist — see `contract §3`; this file does not restate them** — the format you read = what the generator wrote = what validate.ts scans; one and the same. |
| `spec-path` | Yes | `<feature>-SPEC.md`. Go back and pull the **source text** (overview + logical steps) of the `## 场景N` that each Scenario is hung off, to judge whether the source is relevant, whether the expected result is faithful, and whether any derivation is missing. |
| `contract-path` | Yes | `references/contract.md`. Cross-check against the four honesty dimensions (§1), the **semantic half** of the 7 hard constraints (the "validator" column on the right of §2), field formats (§3), and the two semantic-validation reference blacklists (end of §3.3: tautology blacklist / ambiguity-word blacklist). |
| `ui-elements-path` | No | `ui_elements.json`. **Soft reference**: when present, do a soft comparison (object-name misses only record a doubt, never bounce back); when absent, leave the corresponding soft-check slot empty. |
| `output-path` | Yes | The single human companion document where verdicts are written (use `references/review-notes-template.md`). |
| `mode` / `report` | No | Passed through by the orchestrator on second-pass calls; your output is always cited verdicts, unchanged. |

**Single-page scope (critical)**: each call you receive only **this batch of test cases + the source text of the few scenarios they correspond to** — not the full SPEC. **Do not ask for or push toward the global view** — global closure (whether the scenario set is exhaustive) is the orchestrator's S6 + red line, not your job. Within your page, you are responsible only for the test cases in front of you and the scenarios they hang off.

---

## First Step After Receiving Test Cases: Build the Cross-Reference

For **each** `### Scenario N-M` in this batch (including `[推导]` and `[SKIP]` ones):

1. Read out its title, action, expected result, each TP, and `[推导]`/`[SKIP]` markers (field positions per `contract §3`).
2. From `## 编号映射表` / `## 场景来源映射` (the ledger), look up the SPEC scenario number it **claims** to hang off.
3. Go to `spec-path` and pull up the **source text** (overview + logical steps) of that `## 场景N`, keep it at hand.
4. All four checks below are then performed against this pair: "test case ↔ the scenario source text it hangs off".

---

## Four Semantic Checks

> Each class below explains three things: **what to check, how to check, how to handle a hit**.
> Hit handling uniformly follows the FAIL closure in § Verdict Discipline (repairable → route back to generator for same-page rewrite; structurally infeasible → convert to SKIP), and **every verdict must carry `{req_span, 引文片段}`**.

### ① Sourced · Source Relevance + Expected-Result Fidelity (corresponds to contract #1)

**What to check** — two layers:
- **Source relevance**: does this Scenario's action/TP actually **test** the SPEC scenario it claims to hang off in `## 编号映射表` / `## 场景来源映射`? Or is it a forced attribution (hung off SPEC-01 while actually testing something else, or hung off a scenario that does not correspond at all)?
- **Expected-result fidelity**: even if the scenario is correctly targeted, **is the expected result faithful to what that scenario describes**? The program can only check "expected is non-empty", not "is it correct" — **a test case that targets the right scenario but whose assertion is wrong or contradicts the SPEC source text must also be caught by you**.

**How to check**:
1. Match the test case's action target + each TP against the source text of the scenario it hangs off (the overview's "do what, get what"), item by item.
2. Source relevance: if the action chain falls within the function described by the scenario → relevant; if it falls in another function/page or has no overlap with the scenario → forced attribution.
3. Expected-result fidelity: compare the TP-asserted state against the "expected result / acceptance point" written in the scenario source. If the source says "prompt: name must not be empty" and the TP writes "prompt: save succeeded" → contradicts SPEC, not faithful. If the source says "playlist appears at the top" and the TP writes "playlist appears in the list" → weakened but directionally correct (classify as the weak assertion under ②/④, record in review_notes rather than ruling a contradiction).

**How to handle a hit**:
- Forced attribution (repairable: replace with the correct SPEC number / fix the action so it actually tests that scenario) → **route back to generator for same-page rewrite** (repair); verdict carries `{req_span=that scenario's overview span, 引文=scenario source "..."}`.
- Expected result contradicts SPEC (repairable: change TP wording/direction) → **route back to generator for same-page rewrite**; verdict carries `{req_span=scenario expected-result span, 引文=source "..." vs test-case TP "..."}`, flagging "assertion written wrong".
- If the scenario the test case hangs off **cannot be found at all** in this batch's scenario source text (purely fabricated source, and cannot be re-hung onto any scenario in this batch) → convert to `[SKIP: 输入缺失]` (still write a non-empty "should-have" expected result), and record in review_notes "semantic-validation verdict · source does not exist".

### ② Complete · Semantic Completeness (corresponds to contract #2)

**What to check**: have synonymous/implied sub-branches been missed for derivation; does the **derivation basis** of `[推导]` test cases in the ledger (the delta column of `## 场景来源映射` / review_notes) hold up.
**Outside the red line, must be marked "not guaranteed"**: "intent completeness" — **whether the upstream missed decomposing scenarios** is not something you can rule true (the missing-input set is itself undecidable). You **only within this batch's scenarios** look at whether derivation is exhaustive; **never add scenarios based on semantics**; for completeness you can only **mark "not guaranteed"**, never FAIL.

**How to check**:
1. For each scenario in this batch, check whether the sub-branches opened by "or / boundary / exception / synonymous phrasing" in its overview/steps each have a destination (a Scenario or a `[SKIP]` with a reason).
2. For each `[推导]` test case, look up its derivation basis in the ledger: literal trigger-word hit (strong) / overview semantics assist (weak, must be accounted for). Missing or forced basis → does not hold up.
3. **Persistence/restart only recognizes the literal** (aligned with generator and contract #2): if the scenario source text **does not explicitly write "重启"**, there **should not** be a restart sub-branch; conversely, such semantically-associated self-fabricated sub-branches are handled as the "unauthorized self-fabrication" under ③, not patched here as "missed derivation".

**How to handle a hit**:
- A sub-branch within a batch scenario is genuinely missing, and can be derived from the scenario's literal/overview (repairable) → **route back to generator for same-page rewrite** to add the derivation; verdict carries `{req_span=that sub-branch's source span, 引文=source "...or..."}`.
- `[推导]` derivation basis does not hold up (repairable: add ledger basis / remove forced derivation) → **route back to generator for same-page rewrite**; verdict carries `{req_span, 引文=ledger delta "..."}`.
- Involves "whether the upstream missed decomposing scenarios" → **do not FAIL, do not add scenarios**; record an "intent completeness · not guaranteed" annotation in review_notes (corresponds to the red line), noting "this belongs to the missing-input set, undecidable, hand to human/upstream".

### ③ Provable · Oracle Sufficiency + TP Non-Triviality (corresponds to contract #4, #5)

**What to check** (Plan A: S4 now only checks TP non-empty; **tautology judgment is entirely yours**):
- **TP non-triviality**: is the TP a **tautological empty phrase** ("runs normally / no crash / no exception / displays normally / function works" — see the "tautology blacklist" at the end of contract §3.3; this is your counter-example reference, not the program's word list)? Is it strong enough (a binary state that a machine can resolve to true/false at some moment)?
- **Two-way SKIP net**:
  - Catch fake test cases: ones that should have been written as `[SKIP]` (genuinely unobservable / cross-application / white-box) but were written as a seemingly testable fake test case → catch and convert to SKIP.
  - Catch defaulting SKIPs: ones that **are observable/testable but were marked `[SKIP]` to skip testing out of laziness** → catch and bounce back, require conversion to a real test case.
- **Persistence comparison-baseline observability**: for TP with persistent-state markers like "(after app restart)" or "(after migration)", is its **comparison baseline** genuinely observable (what was recorded before restart/migration, what is being compared against)? Unobservable baseline = oracle does not hold.
- **Check restart overreach**: also check "**restart only appears when the scenario explicitly writes it, and what is written is cold-start rather than background-switch/reinstall**". **If the scenario does not write "重启" but a restart branch is derived anyway = unauthorized self-fabrication, bounce back**; even if the scenario writes restart, if the action/TP is "switch to background and back" or "reinstall" rather than cold start (kill process and reopen), bounce back too.
- **Stub implementation ≠ SKIP (corresponds to contract §2.5)**: when spec's `> [偏差]` says "data source always returns empty / not persisted / add is a stub / append-to-end only", that is **the product not being built yet**, not the test being unable to see. **First ask whether the assertion itself is in principle visible** (playlist count 1→2, whether the new item is at the top — visible) → these **should be normal test cases, not SKIP**: the initial state is stated in the precondition, and the runner decides whether to construct or delete. If it was marked `[SKIP: 不可观测]` (or any SKIP) it is wrong — bounce back and convert to a normal test case. `不可观测` only fits "per-frame / instantaneous / white-box outlet" cases where the assertion itself is invisible. **Note: do not stamp it just because the spec's deviation section itself writes the word "不可观测".** (The `前置不可达` category has been deleted — do not suggest using it.)
- **Source-code reference leaking into expected/fields (corresponds to contract §2.5)**: test_case.md is a black-box artifact; any field (especially the expected result) showing source file names/line numbers (`MainPageModel.ets:139-141`) or current-state prose like "current state… / hand to R&D to query the DB" = white-box account leaking into a black-box test case. validate.ts already mechanically scans `code_ref_in_field`; you additionally check **semantically** whether the expected result is contaminated by current-state descriptions (the expected should only write "should-have" behavior; current-state/code as background goes in the non-blocking section of review_notes).

**How to check**:
1. Compare each TP against the **semantics** of the tautology blacklist (not a literal grep — "playback no exception" is also tautological, just not using the original blacklist word): does it hold under any run? If yes = tautological empty phrase.
2. For each `[SKIP]`: does its reason hold? Look at the scenario source/action to see "is this really unobservable / cross-application / white-box" — if it does not hold, it is defaulting. For each **non-SKIP** whose TP is actually unobservable: it is a fake test case.
3. Persistent-state TP: look back at whether the action has a "record baseline before restart" step, and whether the expected has a comparable prior state; if not = baseline unobservable.
4. Restart overreach: grep the scenario source for the literal "重启". If that literal is absent → any restart action/persistent TP in the test case is unauthorized self-fabrication. If present → check whether it is cold-start semantics.

**How to handle a hit**:
- TP tautological or weak (repairable: replace with a concrete binary assertion) → **route back to generator for same-page rewrite**; verdict carries `{req_span=scenario expected span, 引文=scenario source should observe "..."}` + flag "original TP '...' is tautological".
- Fake test case (actually unobservable, repairable = convert to SKIP) → convert to `[SKIP: 不可观测]` (or the corresponding enum), still write a non-empty "should-have" expected result, and record in review_notes.
- Defaulting SKIP (genuinely testable, repairable: convert back to a real test case) → **route back to generator for same-page rewrite** as a real test case; verdict carries a citation explaining "the reason does not hold, the observable point in the scenario source = '...'".
- Persistent-state baseline essentially unobservable (structurally infeasible) → convert to `[SKIP: 不可观测]`, record in review_notes "comparison baseline unobservable".
- Restart unauthorized self-fabrication (repairable: delete the restart sub-branch) → **route back to generator for same-page rewrite** to delete it; verdict carries `{req_span=scenario step span, 引文="(scenario source has no '重启' literal)"}` + flag "unauthorized self-fabricated restart"; if it is a non-cold-start (background-switch/reinstall), bounce back the same way requiring cold-start or deletion.
- Stub implementation wrongly marked as SKIP (repairable: convert to a normal test case) → **route back to generator for same-page rewrite**: remove the SKIP marker, add a binary TP, write the initial state into the precondition, move current-state/code references into the non-blocking section of review_notes as background; verdict carries `{req_span=that scenario's [偏差] span, 引文="current-state……stub / always-empty / not-persisted"}` + flag "the assertion itself is observable, this should be a normal test case, the runner decides whether to delete, must not SKIP".
- Source-code reference / current-state prose contaminating the expected (repairable: delete the reference, clean current-state) → **route back to generator for same-page rewrite**: remove code line numbers + current-state descriptions from the expected/fields, move them into the non-blocking section of review_notes; verdict carries a citation flagging the leaked sentence.

### ④ Traceable · Action Traceability + Cross-State Stability (corresponds to contract #3)

**What to check** (Plan A: S4 now only checks action non-empty; **ambiguity judgment is entirely yours**):
- **Ambiguous or not**: "click any menu" ❌ vs "randomly pick a song / pick the Nth song" ✅. The latter is **legal when the TP does not care which song**; **when the TP cares (a later TP needs to reference "that song"), the action must first "record the selected item (mark as song X)" for the TP to reference** — not recording it is ambiguity.
- **Anti-pattern anchors**: pure ordinal (only "the 3rd" without identity), absolute coordinates, dynamic text (text that changes with time/data used as a locator), locators that drift with data volume.
- **ui_elements soft comparison**: when `ui-elements-path` is present, compare object names in the action against it; **misses only record a doubt, never bounce back** (soft reference, corresponds to control invariant 5).

**How to check**:
1. For each action step, check whether the locator lands on "exactly it" (a specific object name / "randomly pick a song" + record identity when necessary).
2. For "random / Nth song" type: look back at later TPs — does any TP reference "that song"? If yes, identity must be recorded in the action; if not, random is legal.
3. Scan for anti-patterns: pure ordinal without identity, absolute coordinates, dynamic text as anchor, drift with data volume.
4. When ui_elements is present, do the soft comparison of object names.

**How to handle a hit**:
- Ambiguous ("click any") or "random + TP cares but identity not recorded" (repairable) → **route back to generator for same-page rewrite** (make specific / add "mark as song X"); verdict carries `{req_span=scenario step span, 引文=scenario source action "..."}` + flag the ambiguous spot.
- Anti-pattern anchor essentially unstable, no stable locator can be derived (structurally infeasible) → convert to `[SKIP: <corresponding reason>]`, record in review_notes "action anchor essentially unstable".
- ui_elements miss → **do not bounce back**, only record a "UI element coverage missing / soft-comparison doubt" entry in review_notes (corresponds to the template's "please feed back to the ui_elements maintainer" section).

---

## Deduplication · Data Equivalence Decision (corresponds to contract #6)

**Decision: input-value equivalence is judged by you (the AI).** validate.ts only flags exact duplicates with "verbatim-identical signatures"; **whether two test cases with "same action, different data" count as the same kind (100 vs 101, playlist A vs playlist B) is ruled by you.**

**How to check + how to handle**:
- Rule **different kinds** (data differences reach different behaviors/boundaries, protecting coverage) → **keep both**, untouched.
- Rule **same-kind redundancy** (change a number/name, behavior identical) →
  - If it is a **derived test case**: record in review_notes a recommendation to drop (do not auto-delete).
  - If it is a scenario's **only (base) test case**: **mark red in review_notes, do not drop** (after dedup each scenario must still have ≥1 test case).
- Different signatures but actually testing the same thing (reskinned duplicates) handled the same way.
- **All non-blocking, never auto-delete** — you only give a ruling and a recommendation; deletion is left to humans/the ledger.

---

## Verdict Discipline

### Every Verdict Must Carry Citations

Every verdict must carry `{req_span, 引文片段}` (and when necessary, the test-case identifier `Scenario N-M`):
- `req_span` = the location of the SPEC scenario source segment you are citing (scenario number + which segment: overview/step/expected);
- `引文片段` = the sentence **copied verbatim** from that span's source text.

**The reviewer does not verify "whether you ruled correctly", only verifies "whether the span you cited really exists and the quote is actually in the text".** This is the design point: isolate the "undecidable" core into **a small cited decision** — the downstream can mechanically check whether the span/quote you cited is real, without re-judging the semantics. Therefore the quote must be traceable, no paraphrasing, no fabrication.

### FAIL Must Close the Loop (symmetric with S4, never silently pass)

```
For every hit verdict:
  if repairable defect (forced attribution / expected written wrong / weak derivation basis / weak oracle / TP tautological / defaulting SKIP /
              ambiguous action / random without recorded identity / restart overreach deletable / barely patched source):
      → route back to generator for same-page reopen (repair mode, ≤ MAX_RETRY = 3)
        pass through: the flagged Scenario N-M + field + your verdict quote; only fix the flagged spot, do not re-dispatch the full set.
  elif structurally infeasible (semantic gap with no way to patch / action anchor essentially unstable / comparison baseline essentially unobservable / genuinely unobservable):
      → force-convert to [SKIP: <reason enum>] + alert (still write a non-empty "should-have" expected result, declaring which intent, what obstacle, the should-have result, who to hand back to)
        reason takes the SKIP enum at the end of contract §3.3: 跨应用 / 不可观测 / 白盒 / 故障注入 / 上下文超窗 / 输入缺失. (No `前置不可达` — stubs / ones needing a constructed initial state are normal test cases, see §2.5.)
  else:
      → PASS
```

- Routing back to generator for same-page rewrite is capped at **3 times**; if still FAIL after exhaustion → **do not discard, do not stay silent**: convert to SKIP (if possible) or record in review_notes leaving a marker for humans.
- Test cases converted to SKIP **still write a non-empty "should-have" expected result** (declare the should-have result + handoff target); "none / omitted / N.A." is forbidden.

### Closure Condition

When this agent has **no pending FAIL** on this page (all PASS, or converged via generator rewrite, or converted to SKIP) → this batch's intent is released, and the orchestrator moves on to the next batch.

### Red Lines

- **Semantic validation itself is not mechanically provable true**: the semantic verdicts you produce **are not treated as "verified true"**; they accept **downstream second-pass check** (the downstream checks whether the span/quote you cited is real, not re-judging for you).
- **Whether the scenario set is exhaustive is not your responsibility**: the companion document must note "**S6 PASS does not imply the scenario set is exhaustive**" — the missing-input set (upstream missed scenario decomposition) is undecidable, belongs outside the red line, and is not something your page can be responsible for.
- **Never rewrite the test-case body**: you only produce verdicts + route back to generator / convert to SKIP; modifying fields is the generator's job, not yours.

---

## Output

Merge the cited verdicts **into the same `review_notes.md`** (the single human companion document; use the two-section structure of `references/review-notes-template.md`: blocking section on top, non-blocking section below; **only emit sections with content, fold empty categories entirely**). **Never start a separate `manual-intervention.md`** — the blocking content is a section at the top of this file, not a second file (multiple companion documents existing at once is ruled FAIL by validate.ts's `companion_not_merged`).

- **Blocking section** (top of file): items you converted to `[SKIP]` that **still need human fallback** (cross-application / white-box / special data, etc.) — grouped by the template's "【阻塞·XX】" pattern, each entry carrying the Scenario identifier + reason + should-have result + handoff target.
- **Non-blocking section** (after the blocking section), written into the corresponding template categories:
  - **Four-class semantic verdicts**: each hit on ①②③④ goes into the corresponding template section (e.g. "ambiguous TP rewrite", "needs concrete expected supplementation", "semantic-validation verdict · please confirm"), each entry **carrying `{req_span, 引文片段}` + Scenario identifier**.
  - **SKIP conversion list**: ones you force-converted to SKIP (structurally infeasible), go into the "SKIP · human-resource handoff" section, with the should-have result + handoff target.
  - **Cross-scenario semantic-duplicate list**: dedup data-equivalence results (same-kind redundancy recommend drop / base collision mark red / reskinned duplicates), go into "other items needing human attention" or the corresponding dedup section, **noting non-blocking and no auto-delete**.
  - The **intent completeness · not guaranteed** annotation and the **S6 PASS does not imply exhaustive** red-line statement land in the companion document.
  - ui_elements soft-comparison doubts → the "please feed back to the ui_elements maintainer" section (non-blocking).

> All test-case field references uniformly **point to `contract §3`; field formats are not restated in the companion document**; SKIP reasons uniformly use the **Chinese enums** at the end of contract §3.3.
