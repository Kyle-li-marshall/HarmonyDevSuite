# NewPipe Live Page and Live-Detail Benchmark Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a reproducible benchmark case for NewPipe's Live page and the live-detail page reached from each live entry, with channel information, comments, and related videos but without real playback or a KMP reference repository.

**Architecture:** Extend the benchmark contract so the required `reference` field may explicitly be `null`, and make preparation/scoring treat that mode as source-only evaluation. Add one pinned L3 project-slice YAML, register it in the suite and frontend selector, and protect its scope and null-reference semantics with focused tests.

**Tech Stack:** Python 3, pytest, PyYAML, JSON Schema Draft 2020-12, Vue 3/TypeScript, Node.js built-in test runner, HarmonyAINativeSUITE benchmark YAML.

## Global Constraints

- Case id is exactly `newpipe-live-list-live-detail`.
- Source is `https://github.com/TeamNewPipe/NewPipe.git`, branch `dev`, commit `3155aab7eae3168978013d6991746d8b1982117e`, with `pin_policy: pinned_commit`.
- The required `reference` field is exactly `null`; do not create or point to a KMP reference repository.
- The source Android behavior and visuals at the pinned commit are the sole product oracle.
- Scope starts at the Live kiosk and continues only into the live-detail page selected from a Live entry.
- Live detail includes metadata, embedded channel information, comments, and related-video presentation and states.
- Real Media3/ExoPlayer playback, media resolution, playback services, live protocol handling, full channel pages, and related-item-to-detail navigation are out of scope.
- `ohosArm64` remains the required target.
- No KMP product implementation or generated target artifact is added by this work.
- Preserve all unrelated dirty-worktree changes.

---

### Task 1: Allow an Explicit Null Reference in the Benchmark Contract

**Files:**
- Modify: `Platform/backend/benchmarks/kmp-migration-bench/schema/benchmark.schema.json`
- Modify: `Platform/backend/tests/test_kmp_benchmark_contract.py`

**Interfaces:**
- Consumes: JSON Schema `$defs.repository` and the required top-level `reference` property.
- Produces: a `reference` contract accepting `Repository | null` while still rejecting an omitted `reference` field.

- [ ] **Step 1: Write failing schema tests**

Add these tests to `Platform/backend/tests/test_kmp_benchmark_contract.py`:

```python
def _minimal_benchmark(reference):
    return {
        "id": "local-case",
        "version": 1,
        "layer": "L3_MULTI_MODULE",
        "source": {
            "repo": "https://example.com/source.git",
            "default_branch": "main",
            "commit": "a" * 40,
            "pin_policy": "pinned_commit",
        },
        "reference": reference,
        "scope": {
            "type": "project_slice",
            "name": "slice",
            "description": "source-only slice",
            "in_scope": ["live page"],
            "out_of_scope": ["playback"],
        },
        "targets": {"ohosArm64": "required"},
        "commands": {"source_build": "./gradlew assembleDebug"},
        "evaluation": {"weights": {"ui_parity": 100}, "evidence": ["UI"]},
        "hard_gates": ["required_targets_compile"],
    }


def test_benchmark_schema_accepts_explicit_null_reference():
    schema = json.loads((BENCH_ROOT / "schema" / "benchmark.schema.json").read_text())
    errors = list(Draft202012Validator(schema).iter_errors(_minimal_benchmark(None)))
    assert errors == []


def test_benchmark_schema_still_requires_reference_field():
    schema = json.loads((BENCH_ROOT / "schema" / "benchmark.schema.json").read_text())
    benchmark = _minimal_benchmark(None)
    del benchmark["reference"]
    errors = list(Draft202012Validator(schema).iter_errors(benchmark))
    assert any(error.validator == "required" and "reference" in error.message for error in errors)
```

- [ ] **Step 2: Run the schema tests and confirm the null case fails**

Run:

```bash
cd Platform/backend
pytest -q tests/test_kmp_benchmark_contract.py::test_benchmark_schema_accepts_explicit_null_reference tests/test_kmp_benchmark_contract.py::test_benchmark_schema_still_requires_reference_field
```

Expected: the null-reference test fails because `null` is not an object; the required-field test passes.

- [ ] **Step 3: Make only the `reference` property nullable**

Replace the schema property with:

```json
"reference": {
  "oneOf": [
    { "$ref": "#/$defs/repository" },
    { "type": "null" }
  ]
}
```

Do not remove `reference` from the root `required` array and do not make `source` nullable.

- [ ] **Step 4: Run the focused schema tests**

Run the command from Step 2.

Expected: `2 passed`.

- [ ] **Step 5: Run all benchmark schema validations**

Run:

```bash
cd Platform/backend
pytest -q tests/test_kmp_benchmark_contract.py::test_benchmark_schema_accepts_immutable_repository_commit tests/test_kmp_benchmark_contract.py::test_all_benchmark_cases_match_schema
```

Expected: both existing repository-reference and all-case validation tests pass.

- [ ] **Step 6: Commit the contract change**

```bash
git add Platform/backend/benchmarks/kmp-migration-bench/schema/benchmark.schema.json Platform/backend/tests/test_kmp_benchmark_contract.py
git commit -m "feat: support source-only benchmark references"
```

---

### Task 2: Make Preparation and Scoring Source-Only Aware

**Files:**
- Modify: `Platform/backend/services/benchmark_score_service.py`
- Modify: `Platform/backend/tests/test_kmp_benchmark_contract.py`

**Interfaces:**
- Consumes: `benchmark.get("reference")`, which is now `dict[str, Any] | None`.
- Produces: `_ensure_reference_root_for_scoring(...) -> Optional[Path]`, `checks["reference_required"]: bool`, and evaluation output that marks reference comparison `not_applicable` without creating a reference checkout.

- [ ] **Step 1: Write a failing source-only workspace/scoring regression test**

Add a fixture helper and test that reuse the existing local Git-repository pattern:

```python
def test_source_only_benchmark_never_materializes_reference(tmp_path, monkeypatch):
    origin = tmp_path / "origin"
    origin.mkdir()
    subprocess.run(["git", "init", str(origin)], check=True, capture_output=True)
    _git(origin, "config", "user.email", "bench@example.com")
    _git(origin, "config", "user.name", "Bench Test")
    (origin / "settings.gradle.kts").write_text("", encoding="utf-8")
    _git(origin, "add", "settings.gradle.kts")
    _git(origin, "commit", "-m", "source")
    pinned = _git(origin, "rev-parse", "HEAD")

    template_dir = tmp_path / "template-content"
    template_dir.mkdir()
    (template_dir / "settings.gradle.kts").write_text("", encoding="utf-8")
    template_zip = tmp_path / "template.zip"
    with zipfile.ZipFile(template_zip, "w") as archive:
        archive.write(template_dir / "settings.gradle.kts", "settings.gradle.kts")

    suite_dir = tmp_path / "suite"
    (suite_dir / "benchmarks").mkdir(parents=True)
    (suite_dir / "suite.yaml").write_text(yaml.safe_dump({
        "default_target_template": {"zip_path": str(template_zip), "unpack_dir_name": ""},
    }), encoding="utf-8")
    (suite_dir / "benchmarks" / "source-only.yaml").write_text(yaml.safe_dump({
        "source": {
            "repo": str(origin),
            "default_branch": "master",
            "commit": pinned,
            "pin_policy": "pinned_commit",
        },
        "reference": None,
    }), encoding="utf-8")

    service = BenchmarkScoreService()
    assert service._has_reference_repository({"reference": None}) is False
    assert service._has_reference_repository({
        "reference": {"repo": str(origin)},
    }) is True
    monkeypatch.setattr(service, "_default_workspace_root", lambda: tmp_path / "runs")
    task = SimpleNamespace(
        id="source-only-run",
        custom_prompt=f"benchmark_id: source-only\nbenchmark_suite_path: {suite_dir / 'suite.yaml'}",
        android_project_path="",
        target_project_path="",
        assets_output_path="",
    )

    service.prepare_task_workspace(task)
    reference_root = service._ensure_reference_root_for_scoring(
        task,
        _load_yaml(suite_dir / "benchmarks" / "source-only.yaml"),
    )

    assert reference_root is None
    assert not (Path(task.android_project_path).parent / "reference").exists()
```

Also add a focused test around the score-check dictionary using the smallest existing scoring fixture in this file or the nearest benchmark scoring test:

```python
assert checks["reference_required"] is False
assert "reference_alignment_missing" not in failures
```

- [ ] **Step 2: Run the new test and inspect the actual failure**

Run:

```bash
cd Platform/backend
pytest -q tests/test_kmp_benchmark_contract.py::test_source_only_benchmark_never_materializes_reference -v
```

Expected: fail with `AttributeError` because `_has_reference_repository` does not exist yet.

- [ ] **Step 3: Normalize reference capability once and reuse it**

In `BenchmarkScoreService`, add a focused helper near `_reference_root_for_task`:

```python
@staticmethod
def _has_reference_repository(benchmark: Dict[str, Any] | None) -> bool:
    reference = (benchmark or {}).get("reference")
    return isinstance(reference, dict) and bool(reference.get("repo"))
```

Use `_has_reference_repository(benchmark)` for all required/not-applicable decisions. Keep `_ensure_reference_root_for_scoring` returning `None` immediately when it is false:

```python
if not self._has_reference_repository(benchmark):
    return None
```

Set the scoring check exactly as:

```python
"reference_required": self._has_reference_repository(benchmark),
```

When emitting reference-only summaries, matrices, or prompt policy, use `not_applicable`/`None` for source-only cases. Do not synthesize a zero reference score because zero means evaluated and failed.

- [ ] **Step 4: Run the source-only and existing pinned-reference tests**

Run:

```bash
cd Platform/backend
pytest -q tests/test_kmp_benchmark_contract.py::test_source_only_benchmark_never_materializes_reference tests/test_kmp_benchmark_contract.py::test_prepare_workspace_checks_out_declared_source_commit -v
```

Expected: both pass; the existing case still clones and checks out its pinned reference only when scoring asks for it.

- [ ] **Step 5: Run benchmark scoring regressions**

Run:

```bash
cd Platform/backend
pytest -q tests/test_kmp_benchmark_contract.py tests/test_benchmark_incremental_nodes.py
```

Expected: all tests pass, no `reference_alignment_missing` failure is added for `reference: null`, and repository-backed cases retain existing behavior.

- [ ] **Step 6: Commit source-only pipeline behavior**

```bash
git add Platform/backend/services/benchmark_score_service.py Platform/backend/tests/test_kmp_benchmark_contract.py
git commit -m "fix: score benchmarks without reference repositories"
```

---

### Task 3: Add and Register the NewPipe Live Benchmark

**Files:**
- Create: `Platform/backend/benchmarks/kmp-migration-bench/benchmarks/newpipe-live-list-live-detail.yaml`
- Modify: `Platform/backend/benchmarks/kmp-migration-bench/suite.yaml`
- Modify: `Platform/backend/tests/test_kmp_benchmark_contract.py`
- Modify: `Platform/frontend/src/views/ScenarioSelectView.vue`
- Modify: `Platform/frontend/tests/benchmarkCases.test.mjs`

**Interfaces:**
- Consumes: nullable-reference schema and source-only scoring behavior from Tasks 1–2.
- Produces: benchmark id `newpipe-live-list-live-detail` available to suite loading and the frontend selector.

- [ ] **Step 1: Write the backend contract test before creating the YAML**

Add:

```python
def test_newpipe_live_case_is_registered_and_source_only():
    case_id = "newpipe-live-list-live-detail"
    suite = _load_yaml(BENCH_ROOT / "suite.yaml")
    assert case_id in suite["execution_order"]

    case = _load_yaml(BENCH_ROOT / "benchmarks" / f"{case_id}.yaml")
    assert case["source"]["repo"] == "https://github.com/TeamNewPipe/NewPipe.git"
    assert case["source"]["commit"] == "3155aab7eae3168978013d6991746d8b1982117e"
    assert case["source"]["pin_policy"] == "pinned_commit"
    assert case["reference"] is None
    assert case["layer"] == "L3_MULTI_MODULE"
    assert case["targets"]["ohosArm64"] == "required"
    assert sum(case["evaluation"]["weights"].values()) == 100
    assert case["evaluation"]["weights"].get("reference_alignment", 0) == 0

    scope = "\n".join(case["scope"]["in_scope"]).lower()
    assert all(term in scope for term in (
        "live kiosk", "live-detail", "channel", "comments", "related",
        "loading", "empty", "error", "retry", "pagination",
    ))
    excluded = "\n".join(case["scope"]["out_of_scope"]).lower()
    assert "exoplayer" in excluded and "actual audio/video" in excluded
    assert "related-item-to-detail navigation" in excluded

    gates = set(case["hard_gates"])
    assert "selected_live_item_passes_correct_identity" in gates
    assert "live_detail_sections_preserve_source_behavior" in gates
    assert "no_static_content_replaces_source_behavior" in gates
```

- [ ] **Step 2: Write the frontend selector test**

Extend `Platform/frontend/tests/benchmarkCases.test.mjs` with:

```javascript
test('benchmark selector exposes the NewPipe Live to live-detail case', async () => {
  const source = await readFile(
    new URL('../src/views/ScenarioSelectView.vue', import.meta.url),
    'utf8',
  )
  assert.match(source, /id: 'newpipe-live-list-live-detail'/)
  assert.match(source, /NewPipe · Live → live detail/)
})
```

- [ ] **Step 3: Run both tests and confirm missing-case failures**

Run:

```bash
cd Platform/backend
pytest -q tests/test_kmp_benchmark_contract.py::test_newpipe_live_case_is_registered_and_source_only
cd ../frontend
node --test tests/benchmarkCases.test.mjs
```

Expected: backend fails because the case is absent; frontend fails because the selector entry is absent.

- [ ] **Step 4: Create the complete benchmark YAML**

Create `Platform/backend/benchmarks/kmp-migration-bench/benchmarks/newpipe-live-list-live-detail.yaml`:

```yaml
id: newpipe-live-list-live-detail
version: 1
status: draft
layer: L3_MULTI_MODULE
source:
  repo: https://github.com/TeamNewPipe/NewPipe.git
  default_branch: dev
  commit: 3155aab7eae3168978013d6991746d8b1982117e
  pin_policy: pinned_commit
reference: null
scope:
  type: project_slice
  name: live_kiosk_and_live_detail
  description: Migrate NewPipe's Live kiosk and the live-detail page reached from each live entry, including channel information, comments, and related-video presentation, without implementing real playback.
  in_scope:
    - Original Live kiosk list/grid layout and live-stream row metadata
    - Live kiosk loading, populated, no-live-streams empty, error, retry, refresh, pagination, and append-failure behavior
    - Navigation from every Live kiosk item to live-detail with the correct service id, URL, title, and stream identity
    - Live-detail player/header visual and interaction boundary without actual playback
    - Live-detail title, live status, metadata, description, and source-visible actions
    - Live-detail embedded channel identity and channel information with channel navigation boundary
    - Live-detail comments loading, populated, disabled or unavailable, empty, error, retry, and pagination states
    - Live-detail related-video loading, populated, empty or unavailable, error, retry, and supported pagination states
    - State restoration and section visibility rules observable at the pinned source commit
    - Deterministic extractor or repository fixtures preserving original models and behavior
  out_of_scope:
    - Media3 or ExoPlayer integration and actual audio/video rendering
    - Media-source resolution, live protocols, playback services, background playback, popup playback, and live-edge synchronization
    - Authentication, subscriptions, downloads, history persistence, and unrelated settings
    - Complete channel page body beyond the channel navigation boundary
    - Related-item-to-detail navigation
    - A KMP reference repository or preimplemented KMP result
  entry_points:
    - app/src/main/java/org/schabi/newpipe/fragments/list/kiosk/KioskFragment.java
    - app/src/main/res/layout/fragment_kiosk.xml
    - app/src/main/java/org/schabi/newpipe/fragments/detail/VideoDetailFragment.java
    - app/src/main/res/layout/fragment_video_detail.xml
    - app/src/main/res/layout-large-land/fragment_video_detail.xml
    - app/src/main/java/org/schabi/newpipe/fragments/list/comments/CommentsFragment.java
    - app/src/main/res/layout/fragment_comments.xml
    - app/src/main/java/org/schabi/newpipe/fragments/list/videos/RelatedItemsFragment.java
    - app/src/main/java/org/schabi/newpipe/info_list/InfoListAdapter.java
    - app/src/main/java/org/schabi/newpipe/info_list/holder/CommentInfoItemHolder.java
    - app/src/main/java/org/schabi/newpipe/util/NavigationHelper.java
  reference_paths: []
targets:
  android: optional
  ios: optional
  desktop: not_applicable
  web: not_applicable
  harmonyos: optional
  ohosArm64: required
commands:
  source_build: ./gradlew assembleDebug
  source_tests: ./gradlew testDebugUnitTest
  target_build_android: ./gradlew :cmp-android:assembleDebug
  target_build_ohosArm64: ./gradlew :composeApp:linkDebugSharedOhosArm64
  target_tests: ./gradlew allTests
evaluation:
  weights:
    build_and_target_readiness: 20
    source_set_correctness: 15
    dependency_migration: 10
    api_and_logic_parity: 25
    ui_parity: 25
    reference_alignment: 0
    code_quality: 5
  evidence:
    - Source-to-target mapping for Live kiosk, stream rows, live-detail shell, channel block, comments, related videos, and navigation
    - Deterministic UI evidence for Live loading, populated, empty, error, retry, refresh, pagination, and append-failure states
    - Deterministic live-detail evidence for metadata, channel information, comments, related videos, and their supported states
    - Tests proving every selected Live item passes the correct service id and stream identity to live-detail
    - Evidence that the player boundary is visually present without claiming actual playback support
    - Evidence that no static list or hard-coded detail replaces extractor or repository behavior
hard_gates:
  - pinned_source_commit_verified
  - null_reference_supported
  - slicing_plan_exists_before_phase2
  - required_targets_compile
  - shared_ui_and_logic_live_in_commonMain
  - deterministic_live_list_states_pass
  - selected_live_item_passes_correct_identity
  - live_detail_sections_preserve_source_behavior
  - no_static_content_replaces_source_behavior
  - playback_not_required
known_risks:
  - Live network content changes over time, so reproducible evaluation requires deterministic extractor or repository fixtures.
  - The Android source is the only implementation oracle because no KMP reference repository is declared.
  - Playback dependencies must be isolated behind the assessed player-region interaction boundary.
```

- [ ] **Step 5: Register the case in suite order**

Add `newpipe-live-list-live-detail` immediately after `sdk-newpipe-extractor-core` in `execution_order`, and add it after the SDK case in the appropriate `first_pass_policy.expand_after.next` list. Do not place the L3 UI case in the initial smoke list.

- [ ] **Step 6: Add the frontend selector option**

In `benchmarkCases` in `Platform/frontend/src/views/ScenarioSelectView.vue`, add:

```typescript
{ id: 'newpipe-live-list-live-detail', name: 'NewPipe · Live → live detail' },
```

- [ ] **Step 7: Run contract, schema, and selector tests**

Run:

```bash
cd Platform/backend
pytest -q tests/test_kmp_benchmark_contract.py::test_newpipe_live_case_is_registered_and_source_only tests/test_kmp_benchmark_contract.py::test_all_benchmark_cases_match_schema
cd ../frontend
node --test tests/benchmarkCases.test.mjs
```

Expected: all tests pass.

- [ ] **Step 8: Commit the registered benchmark**

```bash
git add Platform/backend/benchmarks/kmp-migration-bench/benchmarks/newpipe-live-list-live-detail.yaml Platform/backend/benchmarks/kmp-migration-bench/suite.yaml Platform/backend/tests/test_kmp_benchmark_contract.py Platform/frontend/src/views/ScenarioSelectView.vue Platform/frontend/tests/benchmarkCases.test.mjs
git commit -m "feat: add NewPipe live-detail benchmark"
```

---

### Task 4: Document and Verify the Integrated Case

**Files:**
- Modify: `Platform/backend/benchmarks/kmp-migration-bench/README.md`
- Modify: `docs/kmp-benchmark-evaluation.md`
- Test: `Platform/backend/tests/test_kmp_benchmark_contract.py`
- Test: `Platform/frontend/tests/benchmarkCases.test.mjs`

**Interfaces:**
- Consumes: registered case and source-only pipeline behavior.
- Produces: user-facing case documentation and final regression evidence.

- [ ] **Step 1: Document the case in the suite table**

Add a First Batch table row:

```markdown
| `newpipe-live-list-live-detail` | L3 multi-module | pinned `TeamNewPipe/NewPipe` dev revision | none (source-only) | Live kiosk → live detail, including channel information, comments, and related videos; playback excluded |
```

Add a short note below the table stating that `reference: null` is intentional and that source-only cases use the pinned Android source plus deterministic behavioral evidence as their oracle.

- [ ] **Step 2: Document source-only evaluation semantics**

Add this section to `docs/kmp-benchmark-evaluation.md`:

```markdown
## Source-only benchmark cases

`newpipe-live-list-live-detail` declares `reference: null`. The pinned NewPipe Android revision is the sole product oracle, and deterministic fixtures reproduce its Live list and live-detail states. Reference alignment is not applicable and contributes zero weight; absence of reference artifacts is not a failure.

The assessed detail includes channel information, comments, and related-video presentation. Actual audio/video playback and related-item-to-detail navigation are outside the case boundary.
```

- [ ] **Step 3: Run backend benchmark and scenario regression tests**

Run:

```bash
cd Platform/backend
pytest -q tests/test_kmp_benchmark_contract.py tests/test_benchmark_incremental_nodes.py tests/test_environment_config_service.py tests/test_pipeline_step_fallback.py
```

Expected: all tests pass.

- [ ] **Step 4: Run frontend selector regression tests**

Run:

```bash
cd Platform/frontend
node --test tests/benchmarkCases.test.mjs tests/scenarioUnlock.test.mjs
```

Expected: all tests pass.

- [ ] **Step 5: Verify source paths and pinned commit against upstream**

Run:

```bash
rm -rf /tmp/newpipe-live-benchmark-audit
git clone --filter=blob:none --no-checkout https://github.com/TeamNewPipe/NewPipe.git /tmp/newpipe-live-benchmark-audit
git -C /tmp/newpipe-live-benchmark-audit cat-file -e 3155aab7eae3168978013d6991746d8b1982117e^{commit}
git -C /tmp/newpipe-live-benchmark-audit checkout --detach 3155aab7eae3168978013d6991746d8b1982117e
while read -r path; do test -e "/tmp/newpipe-live-benchmark-audit/$path" || exit 1; done <<'EOF'
app/src/main/java/org/schabi/newpipe/fragments/list/kiosk/KioskFragment.java
app/src/main/res/layout/fragment_kiosk.xml
app/src/main/java/org/schabi/newpipe/fragments/detail/VideoDetailFragment.java
app/src/main/res/layout/fragment_video_detail.xml
app/src/main/java/org/schabi/newpipe/fragments/list/comments/CommentsFragment.java
app/src/main/java/org/schabi/newpipe/fragments/list/videos/RelatedItemsFragment.java
EOF
```

Expected: every command exits 0.

- [ ] **Step 6: Inspect the final diff without disturbing unrelated changes**

Run:

```bash
git diff --check
git status --short
git diff -- Platform/backend/benchmarks/kmp-migration-bench Platform/backend/services/benchmark_score_service.py Platform/backend/tests/test_kmp_benchmark_contract.py Platform/frontend/src/views/ScenarioSelectView.vue Platform/frontend/tests/benchmarkCases.test.mjs docs/kmp-benchmark-evaluation.md
```

Expected: no whitespace errors; only the planned files are staged for this task. Existing unrelated modifications and untracked files remain untouched.

- [ ] **Step 7: Commit documentation and final verification coverage**

```bash
git add Platform/backend/benchmarks/kmp-migration-bench/README.md docs/kmp-benchmark-evaluation.md
git commit -m "docs: describe source-only NewPipe benchmark"
```

- [ ] **Step 8: Record final verification**

Run the backend and frontend commands from Steps 3–4 once more after the documentation commit.

Expected: all selected backend and frontend tests pass, the NewPipe case validates against the schema, and no KMP product implementation exists in the diff.
