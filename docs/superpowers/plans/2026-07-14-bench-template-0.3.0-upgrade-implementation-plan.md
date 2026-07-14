# Bench KMP Template 0.3.0 Upgrade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make every new KMP benchmark run start from a verified BiFrostEco 0.3.0 template ZIP whose ArkTS host forwards both page visibility lifecycle callbacks.

**Architecture:** Keep the benchmark preparation service unchanged and replace only its configured immutable ZIP input. Contract tests inspect the ZIP directly, so version drift and missing ArkTS lifecycle forwarding fail before a benchmark starts; networking dependencies remain a migration-time decision.

**Tech Stack:** Python `zipfile`/pytest, Gradle Kotlin DSL, Kotlin Multiplatform, Compose Multiplatform for OHOS, ArkTS/Hvigor.

## Global Constraints

- Do not modify any existing benchmark run workspace.
- Select `BiFrostEco-KMP-template-0.3.0-OH.zip` for all new runs.
- Use Kotlin `2.2.21-0.3.0`, coroutines `1.10.2-0.3.0`, atomicfu `0.31.0-0.3.0`, and the verified Compose export 0.3.0 coordinate.
- Do not add Ktor to the template; migration code generation selects `io.ktor:ktor-client-cio:3.3.3-0.3.0` only when needed.
- Preserve Android, iOS, `ohosArm64`, `ohosX64`, Harmony host, signing, fullscreen, and packaging structure.
- `Index.ets` must guard the controller and forward both `onPageShow()` and `onPageHide()`.

---

### Task 1: Lock the new archive contract

**Files:**
- Modify: `Platform/backend/tests/test_kmp_benchmark_contract.py`

**Interfaces:**
- Consumes: `Platform/backend/benchmarks/kmp-migration-bench/suite.yaml` and its `default_target_template.zip_path`.
- Produces: `test_default_template_uses_verified_0_3_0_archive()` as the regression gate for Task 2.

- [ ] **Step 1: Write the failing test**

Add a test that opens the configured ZIP and checks the immutable contents:

```python
def test_default_template_uses_verified_0_3_0_archive():
    suite = _load_yaml(BENCH_ROOT / "suite.yaml")
    relative_zip = suite["default_target_template"]["zip_path"]
    assert relative_zip == "templates/BiFrostEco-KMP-template-0.3.0-OH.zip"

    with zipfile.ZipFile(BENCH_ROOT / relative_zip) as archive:
        versions = archive.read("kmp-shell/gradle/libs.versions.toml").decode()
        index_ets = archive.read(
            "kmp-shell/harmonyApp/entry/src/main/ets/pages/Index.ets"
        ).decode()

    assert 'kotlin = "2.2.21-0.3.0"' in versions
    assert 'kotlinx-coroutines = "1.10.2-0.3.0"' in versions
    assert 'atomicFu = "0.31.0-0.3.0"' in versions
    assert "ktor-client-cio" not in versions
    assert "onPageShow()" in index_ets
    assert "this.controller.onPageShow();" in index_ets
    assert "onPageHide()" in index_ets
    assert "this.controller.onPageHide();" in index_ets
```

- [ ] **Step 2: Run the test and verify RED**

Run:

```bash
cd Platform/backend
uv run --with pytest --with jsonschema --with-requirements requirements.txt \
  python -m pytest tests/test_kmp_benchmark_contract.py::test_default_template_uses_verified_0_3_0_archive -q
```

Expected: FAIL because `suite.yaml` still selects the 0.2.0 archive.

- [ ] **Step 3: Commit the failing contract test**

```bash
git add Platform/backend/tests/test_kmp_benchmark_contract.py
git commit -m "test(kmp): require benchmark template 0.3.0"
```

### Task 2: Build and select the 0.3.0 template archive

**Files:**
- Create: `Platform/backend/benchmarks/kmp-migration-bench/templates/BiFrostEco-KMP-template-0.3.0-OH.zip`
- Modify: `Platform/backend/benchmarks/kmp-migration-bench/suite.yaml`
- Modify: `Platform/backend/benchmarks/kmp-migration-bench/templates/bifrosteco-kmp-shell.yaml`
- Test: `Platform/backend/tests/test_kmp_benchmark_contract.py`

**Interfaces:**
- Consumes: the clean `kmp-shell/` tree from `BiFrostEco-KMP-template-0.2.0-OH.zip`.
- Produces: a clean, deterministic 0.3.0 ZIP referenced by the suite; no generated task directories are inputs or outputs.

- [ ] **Step 1: Extract the clean archive to a disposable directory**

```bash
rm -rf /tmp/bifrosteco-kmp-template-0.3.0
mkdir -p /tmp/bifrosteco-kmp-template-0.3.0
unzip -q Platform/backend/benchmarks/kmp-migration-bench/templates/BiFrostEco-KMP-template-0.2.0-OH.zip \
  -d /tmp/bifrosteco-kmp-template-0.3.0
```

- [ ] **Step 2: Update only the verified 0.3.0 baseline coordinates**

In `/tmp/bifrosteco-kmp-template-0.3.0/kmp-shell/gradle/libs.versions.toml`, apply:

```diff
-composeMultiplatform = "1.9.2-0.2.0"
+composeMultiplatform = "1.9.2-0.3.0-c15"
-kotlin = "2.2.21-0.2.0"
-kotlinx-coroutines = "1.10.2-0.2.0"
-atomicFu = "0.31.0-0.2.0"
+kotlin = "2.2.21-0.3.0"
+kotlinx-coroutines = "1.10.2-0.3.0"
+atomicFu = "0.31.0-0.3.0"
```

Do not add a Ktor alias or dependency to the template.

- [ ] **Step 3: Restore the missing ArkTS page-show callback**

Insert before `onPageHide()` in `kmp-shell/harmonyApp/entry/src/main/ets/pages/Index.ets`:

```ts
  onPageShow() {
    if (this.controller) {
      this.controller.onPageShow();
    }
  }
```

- [ ] **Step 4: Rebuild the immutable archive and update metadata**

Create the ZIP with `kmp-shell/` as its single project root. Change both YAML files to `BiFrostEco-KMP-template-0.3.0-OH.zip`; set plugin/template version and clone policy text to `0.3.0-OH`. Keep the 0.2.0 ZIP as rollback material.

- [ ] **Step 5: Run the focused contract test and verify GREEN**

Run the Task 1 pytest command.

Expected: PASS.

- [ ] **Step 6: Verify a fresh extraction**

Run from a new disposable extraction:

```bash
./gradlew projects
./gradlew :composeApp:assembleDebug
./gradlew :composeApp:linkDebugSharedOhosArm64
./gradlew :composeApp:linkDebugSharedOhosX64
```

Then publish to `harmonyApp`, run `ohpm install --all`, and execute the repository's existing Hvigor debug HAP assembly command. Expected: every command exits 0 and produces a debug HAP.

- [ ] **Step 7: Run benchmark contract regression tests**

```bash
cd Platform/backend
uv run --with pytest --with jsonschema --with-requirements requirements.txt \
  python -m pytest tests/test_kmp_benchmark_contract.py tests/test_benchmark_incremental_nodes.py -q
```

Expected: PASS.

- [ ] **Step 8: Commit the archive upgrade**

```bash
git add Platform/backend/benchmarks/kmp-migration-bench Platform/backend/tests/test_kmp_benchmark_contract.py
git commit -m "feat(kmp): upgrade benchmark template to 0.3.0"
```
