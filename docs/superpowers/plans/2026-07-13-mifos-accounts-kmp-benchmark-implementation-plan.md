# Mifos Accounts KMP Benchmark Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a reproducible Mifos Mobile accounts-list benchmark that evaluates Android XML/View UI to CMP and Android application logic to KMP.

**Architecture:** Extend the repository contract and benchmark workspace preparer to honor immutable commit SHAs, then add a bounded Mifos case that pairs the 2023 XML implementation with the 2025 CMP/KMP implementation. Register the case in the existing suite and protect its scope, scoring, and reproducibility with focused backend tests.

**Tech Stack:** Python 3, pytest, PyYAML, JSON Schema contract, Git CLI, HarmonyAINativeSUITE benchmark YAML.

---

## File Structure

- Modify `Platform/backend/benchmarks/kmp-migration-bench/schema/benchmark.schema.json` to define immutable repository revisions.
- Modify `Platform/backend/services/benchmark_score_service.py` to clone and checkout the declared source revision deterministically.
- Create `Platform/backend/benchmarks/kmp-migration-bench/benchmarks/mifos-mobile-accounts-list-detail-nav.yaml` as the end-to-end migration contract.
- Modify `Platform/backend/benchmarks/kmp-migration-bench/suite.yaml` to register the case.
- Modify `Platform/backend/benchmarks/kmp-migration-bench/README.md` to document the new benchmark.
- Create `Platform/backend/tests/test_kmp_benchmark_contract.py` for pinned-checkout and Mifos contract regression tests.

### Task 1: Enforce pinned repository revisions

**Files:**
- Modify: `Platform/backend/benchmarks/kmp-migration-bench/schema/benchmark.schema.json`
- Test: `Platform/backend/tests/test_kmp_benchmark_contract.py`

- [ ] **Step 1: Write the failing schema test**

Create `Platform/backend/tests/test_kmp_benchmark_contract.py` with a test that loads the schema and validates a repository carrying a 40-character SHA:

```python
import json
from pathlib import Path

from jsonschema import Draft202012Validator


BACKEND_ROOT = Path(__file__).resolve().parents[1]
BENCH_ROOT = BACKEND_ROOT / "benchmarks" / "kmp-migration-bench"


def test_benchmark_schema_accepts_immutable_repository_commit():
    schema = json.loads((BENCH_ROOT / "schema" / "benchmark.schema.json").read_text())
    repository_schema = schema["$defs"]["repository"]
    validator = Draft202012Validator(repository_schema)
    errors = list(validator.iter_errors({
        "repo": "https://github.com/openMF/Mifos-mobile.git",
        "default_branch": "development",
        "commit": "baa45b7ab0955d19b447632ec3b08f103609387b",
        "pin_policy": "pinned_commit",
    }))
    assert errors == []
```

- [ ] **Step 2: Run the test and verify failure**

Run:

```bash
cd Platform/backend
pytest -q tests/test_kmp_benchmark_contract.py::test_benchmark_schema_accepts_immutable_repository_commit
```

Expected: FAIL because `pinned_commit` is not an allowed policy and `commit` is not defined by the repository contract.

- [ ] **Step 3: Extend the repository schema**

Update the repository definition to include an immutable revision and make `pinned_commit` explicit:

```json
"commit": {
  "type": "string",
  "pattern": "^[0-9a-f]{40}$"
},
"pin_policy": {
  "enum": [
    "pinned_commit",
    "pin_before_run",
    "floating_allowed_for_discovery"
  ]
}
```

Add an `allOf` condition requiring `commit` when `pin_policy` equals `pinned_commit`:

```json
"allOf": [
  {
    "if": {
      "properties": { "pin_policy": { "const": "pinned_commit" } },
      "required": ["pin_policy"]
    },
    "then": { "required": ["commit"] }
  }
]
```

- [ ] **Step 4: Run the schema test**

Run the Task 1 pytest command again.

Expected: PASS.

- [ ] **Step 5: Commit the schema contract**

```bash
git add Platform/backend/benchmarks/kmp-migration-bench/schema/benchmark.schema.json Platform/backend/tests/test_kmp_benchmark_contract.py
git commit -m "feat: support pinned benchmark revisions"
```

### Task 2: Checkout pinned source commits during preparation

**Files:**
- Modify: `Platform/backend/services/benchmark_score_service.py`
- Test: `Platform/backend/tests/test_kmp_benchmark_contract.py`

- [ ] **Step 1: Write failing checkout tests**

Append tests using a temporary local Git repository so no network is required:

```python
import subprocess
from types import SimpleNamespace

import yaml

from services.benchmark_score_service import BenchmarkScoreService


def _git(cwd: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(cwd), *args], text=True).strip()


def test_prepare_workspace_checks_out_declared_source_commit(tmp_path, monkeypatch):
    origin = tmp_path / "origin"
    origin.mkdir()
    subprocess.run(["git", "init", str(origin)], check=True, capture_output=True)
    _git(origin, "config", "user.email", "bench@example.com")
    _git(origin, "config", "user.name", "Bench Test")
    (origin / "marker.txt").write_text("xml", encoding="utf-8")
    _git(origin, "add", "marker.txt")
    _git(origin, "commit", "-m", "xml baseline")
    pinned = _git(origin, "rev-parse", "HEAD")
    (origin / "marker.txt").write_text("floating", encoding="utf-8")
    _git(origin, "commit", "-am", "new head")

    template_dir = tmp_path / "template-content"
    template_dir.mkdir()
    (template_dir / "settings.gradle.kts").write_text("", encoding="utf-8")
    template_zip = tmp_path / "template.zip"
    subprocess.run(["zip", "-qr", str(template_zip), "."], cwd=template_dir, check=True)

    suite_dir = tmp_path / "suite"
    (suite_dir / "benchmarks").mkdir(parents=True)
    (suite_dir / "suite.yaml").write_text(yaml.safe_dump({
        "default_target_template": {
            "zip_path": str(template_zip),
            "unpack_dir_name": "",
        },
    }), encoding="utf-8")
    (suite_dir / "benchmarks" / "local-case.yaml").write_text(yaml.safe_dump({
        "source": {
            "repo": str(origin),
            "default_branch": "master",
            "commit": pinned,
            "pin_policy": "pinned_commit",
        },
    }), encoding="utf-8")

    service = BenchmarkScoreService()
    monkeypatch.setattr(service, "_default_workspace_root", lambda: tmp_path / "runs")
    task = SimpleNamespace(
        id="run-1",
        custom_prompt=f"benchmark_id: local-case\nbenchmark_suite_path: {suite_dir / 'suite.yaml'}",
        android_project_path="",
        target_project_path="",
        assets_output_path="",
    )

    service.prepare_task_workspace(task)

    assert _git(Path(task.android_project_path), "rev-parse", "HEAD") == pinned
    assert (Path(task.android_project_path) / "marker.txt").read_text() == "xml"
```

- [ ] **Step 2: Run the checkout test and verify failure**

Run:

```bash
cd Platform/backend
pytest -q tests/test_kmp_benchmark_contract.py::test_prepare_workspace_checks_out_declared_source_commit
```

Expected: FAIL because preparation clones only the current default-branch head.

- [ ] **Step 3: Implement deterministic clone and checkout**

Add a focused helper to `BenchmarkScoreService`:

```python
def _clone_repository(self, repository: Dict[str, Any], destination: Path) -> str:
    repo = str(repository.get("repo") or "").strip()
    commit = str(repository.get("commit") or "").strip()
    pin_policy = str(repository.get("pin_policy") or "").strip()
    if pin_policy == "pinned_commit" and not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("pinned_commit repository requires a 40-character lowercase commit SHA")

    command = ["git", "clone"]
    if commit:
        command.extend(["--filter=blob:none", "--no-checkout"])
    else:
        command.extend(["--depth", "1"])
    command.extend([repo, str(destination)])
    subprocess.run(
        command,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=1800,
    )
    if commit:
        subprocess.run(
            ["git", "-C", str(destination), "checkout", "--detach", commit],
            check=True,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=1800,
        )
    return subprocess.check_output(
        ["git", "-C", str(destination), "rev-parse", "HEAD"],
        text=True,
    ).strip()
```

Replace the inline source clone in `prepare_task_workspace` with `_clone_repository(source, source_dir)`. If a source directory already exists, compare its `HEAD` with `source.commit`; delete and reclone when they differ. Add the resolved SHA to preparation logs. Reuse the same helper from `_ensure_reference_root_for_scoring`; compare an existing reference checkout with `reference.commit` and reclone on mismatch so both sides of the pair are immutable.

- [ ] **Step 4: Run focused tests**

```bash
cd Platform/backend
pytest -q tests/test_kmp_benchmark_contract.py
```

Expected: both tests PASS.

- [ ] **Step 5: Commit deterministic preparation**

```bash
git add Platform/backend/services/benchmark_score_service.py Platform/backend/tests/test_kmp_benchmark_contract.py
git commit -m "fix: checkout pinned benchmark source commits"
```

### Task 3: Add the Mifos accounts benchmark contract

**Files:**
- Create: `Platform/backend/benchmarks/kmp-migration-bench/benchmarks/mifos-mobile-accounts-list-detail-nav.yaml`
- Modify: `Platform/backend/benchmarks/kmp-migration-bench/suite.yaml`
- Test: `Platform/backend/tests/test_kmp_benchmark_contract.py`

- [ ] **Step 1: Write the failing contract test**

Append:

```python
def _load_yaml(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_mifos_accounts_case_is_registered_and_end_to_end():
    case_id = "mifos-mobile-accounts-list-detail-nav"
    suite = _load_yaml(BENCH_ROOT / "suite.yaml")
    assert case_id in suite["execution_order"]

    case = _load_yaml(BENCH_ROOT / "benchmarks" / f"{case_id}.yaml")
    assert case["source"]["commit"] == "baa45b7ab0955d19b447632ec3b08f103609387b"
    assert case["reference"]["commit"] == "3d073c47b1eab82b2f7de15972f4f3e79fb9a3e4"
    assert case["status"] == "draft"
    assert case["source"]["pin_policy"] == "pinned_commit"
    assert case["reference"]["pin_policy"] == "pinned_commit"
    assert case["targets"]["ohosArm64"] == "required"
    assert sum(case["evaluation"]["weights"].values()) == 100

    scope = "\n".join(case["scope"]["in_scope"]).lower()
    assert "xml" in scope and "recyclerview" in scope
    assert "commonmain" in scope and "repository" in scope
    assert all(state in scope for state in ("loading", "populated", "empty", "error", "retry"))

    gates = set(case["hard_gates"])
    assert "shared_ui_and_logic_live_in_commonMain" in gates
    assert "account_selection_passes_correct_account_id" in gates
    assert "no_static_accounts_replace_repository_behavior" in gates
```

- [ ] **Step 2: Run the test and verify failure**

```bash
cd Platform/backend
pytest -q tests/test_kmp_benchmark_contract.py::test_mifos_accounts_case_is_registered_and_end_to_end
```

Expected: FAIL because the case file and suite registration do not exist.

- [ ] **Step 3: Create the benchmark YAML**

Create the case with these immutable repositories:

```yaml
id: mifos-mobile-accounts-list-detail-nav
version: 1
status: draft
layer: L3_MULTI_MODULE
source:
  repo: https://github.com/openMF/Mifos-mobile.git
  default_branch: development
  commit: baa45b7ab0955d19b447632ec3b08f103609387b
  pin_policy: pinned_commit
reference:
  repo: https://github.com/openMF/Mifos-mobile.git
  default_branch: development
  commit: 3d073c47b1eab82b2f7de15972f4f3e79fb9a3e4
  pin_policy: pinned_commit
scope:
  type: project_slice
  name: accounts_list_and_detail_navigation
  description: Migrate the Android XML accounts list and its application logic to shared CMP UI and KMP logic, stopping at the detail navigation boundary.
  in_scope:
    - Android XML fragment_accounts and account row layouts with RecyclerView adapters
    - CMP commonMain accounts screen and LazyColumn item rendering
    - Loading, populated, empty, error, and retry UI states
    - Shared commonMain ViewModel or state holder and coroutine state
    - Accounts repository, network boundary, DTO/domain mapping, and user-visible error mapping
    - Account selection event and correct account id passed to detail navigation
    - Deterministic account fixtures for success, empty, failure, and retry tests
  out_of_scope:
    - Account detail page body
    - Authentication and production session acquisition
    - Transfers, beneficiaries, transaction history, and offline synchronization
    - Live production server availability
  entry_points:
    - app/src/main/java/org/mifos/mobile/ui/fragments/AccountsFragment.kt
    - app/src/main/res/layout/fragment_accounts.xml
    - feature/accounts/src/commonMain/kotlin/org/mifos/mobile/feature/accounts/screen/AccountsScreen.kt
    - feature/accounts/src/commonMain/kotlin/org/mifos/mobile/feature/accounts/viewmodel/AccountsViewModel.kt
  reference_paths:
    - feature/accounts/src/commonMain
    - core/data/src/commonMain
    - core/model/src/commonMain
    - core/network/src/commonMain
targets:
  android: optional
  ios: optional
  desktop: not_applicable
  web: not_applicable
  harmonyos: optional
  ohosArm64: required
commands:
  source_build: ./gradlew :app:assembleDebug
  source_tests: ./gradlew :app:testDebugUnitTest
  target_build_android: ./gradlew :cmp-android:assembleDebug
  target_build_ohosArm64: ./gradlew :composeApp:linkDebugSharedOhosArm64
  target_build_ios: ./gradlew :feature:accounts:compileKotlinIosSimulatorArm64
  target_tests: ./gradlew :feature:accounts:allTests
evaluation:
  weights:
    build_and_target_readiness: 20
    source_set_correctness: 15
    dependency_migration: 10
    api_and_logic_parity: 25
    ui_parity: 25
    code_quality: 5
  evidence:
    - Source-to-target mapping for XML, Fragment, adapters, ViewModel, repository, API, models, and navigation
    - UI evidence for loading, populated, empty, error, and retry states
    - Deterministic tests for loading success, empty results, failure followed by retry, and account id navigation
    - Mapping tests for every account field visible in the migrated row
hard_gates:
  - pinned_source_and_reference_commits_verified
  - slicing_plan_exists_before_phase2
  - required_targets_compile
  - shared_ui_and_logic_live_in_commonMain
  - deterministic_accounts_state_tests_pass
  - account_selection_passes_correct_account_id
  - no_static_accounts_replace_repository_behavior
known_risks:
  - The source and reference revisions span product evolution; evaluation is restricted to the documented behavior intersection.
  - Authentication and live backend access must be isolated with deterministic fixtures.
```

Register the id immediately after `nia-topic-bookmark-slice` in `execution_order` and in the expanded first-pass list.

Keep the case `draft` in this task. Promotion to `active` requires a separate preparation/build smoke run of the pinned historical revisions, as required by the approved design.

- [ ] **Step 4: Run the contract test**

```bash
cd Platform/backend
pytest -q tests/test_kmp_benchmark_contract.py
```

Expected: all tests PASS.

- [ ] **Step 5: Commit the case**

```bash
git add Platform/backend/benchmarks/kmp-migration-bench/benchmarks/mifos-mobile-accounts-list-detail-nav.yaml Platform/backend/benchmarks/kmp-migration-bench/suite.yaml Platform/backend/tests/test_kmp_benchmark_contract.py
git commit -m "feat: add Mifos accounts migration benchmark"
```

### Task 4: Document and validate the integrated benchmark

**Files:**
- Modify: `Platform/backend/benchmarks/kmp-migration-bench/README.md`
- Modify: `docs/kmp-benchmark-evaluation.md`
- Test: `Platform/backend/tests/test_kmp_benchmark_contract.py`

- [ ] **Step 1: Add schema validation for every case**

Append:

```python
def test_all_benchmark_cases_match_schema():
    schema = json.loads((BENCH_ROOT / "schema" / "benchmark.schema.json").read_text())
    validator = Draft202012Validator(schema)
    for case_path in sorted((BENCH_ROOT / "benchmarks").glob("*.yaml")):
        errors = sorted(validator.iter_errors(_load_yaml(case_path)), key=lambda error: list(error.path))
        assert errors == [], f"{case_path.name}: {[error.message for error in errors]}"
```

- [ ] **Step 2: Run the full case-schema test**

```bash
cd Platform/backend
pytest -q tests/test_kmp_benchmark_contract.py::test_all_benchmark_cases_match_schema
```

Expected: PASS for existing cases and the new Mifos case.

- [ ] **Step 3: Update benchmark documentation**

Add `mifos-mobile-accounts-list-detail-nav` to the README First Batch table with:

```text
L3 multi-module | openMF/Mifos-mobile XML revision | same-repository CMP/KMP revision | accounts list, state/repository logic, detail navigation boundary
```

Add a short section to `docs/kmp-benchmark-evaluation.md` explaining that this is the first benchmark that explicitly scores both XML/View→CMP UI and Android logic→KMP shared logic, and listing the five deterministic UI states.

- [ ] **Step 4: Run backend regression tests**

```bash
cd Platform/backend
pytest -q tests/test_kmp_benchmark_contract.py tests/test_environment_config_service.py tests/test_pipeline_step_fallback.py
```

Expected: all selected tests PASS.

- [ ] **Step 5: Verify repository diff**

```bash
git diff --check
git status --short
```

Expected: no whitespace errors; only the planned benchmark, schema, service, test, suite, and documentation files are modified. Pre-existing unrelated untracked files remain untouched.

- [ ] **Step 6: Commit documentation and validation**

```bash
git add Platform/backend/benchmarks/kmp-migration-bench/README.md docs/kmp-benchmark-evaluation.md Platform/backend/tests/test_kmp_benchmark_contract.py
git commit -m "docs: describe Mifos end-to-end benchmark"
```

### Task 5: Final verification

**Files:**
- Verify only; no planned modifications.

- [ ] **Step 1: Run the complete focused verification**

```bash
cd Platform/backend
pytest -q tests/test_kmp_benchmark_contract.py tests/test_environment_config_service.py tests/test_pipeline_step_fallback.py
```

Expected: all tests PASS.

- [ ] **Step 2: Verify pinned revisions exist remotely**

```bash
git ls-remote https://github.com/openMF/Mifos-mobile.git baa45b7ab0955d19b447632ec3b08f103609387b
git ls-remote https://github.com/openMF/Mifos-mobile.git 3d073c47b1eab82b2f7de15972f4f3e79fb9a3e4
```

If the hosting service does not advertise raw commit SHAs through `ls-remote`, verify them with detached checkouts in the audited clone:

```bash
git -C /tmp/mifos-mobile-bench-audit cat-file -e baa45b7ab0955d19b447632ec3b08f103609387b^{commit}
git -C /tmp/mifos-mobile-bench-audit cat-file -e 3d073c47b1eab82b2f7de15972f4f3e79fb9a3e4^{commit}
```

Expected: both commit objects resolve.

- [ ] **Step 3: Review the final commits and working tree**

```bash
git log -5 --oneline
git status --short
```

Expected: the implementation commits are present and no unrelated existing files were staged or committed.
