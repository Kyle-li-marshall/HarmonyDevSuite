import json
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import yaml
from jsonschema import Draft202012Validator

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.benchmark_score_service import BenchmarkScoreService


BENCH_ROOT = BACKEND_ROOT / "benchmarks" / "kmp-migration-bench"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(cwd), *args], text=True).strip()


def _load_yaml(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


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


def test_source_only_reference_detection_is_null_safe():
    service = BenchmarkScoreService()
    assert service._has_reference_repository({"reference": None}) is False
    assert service._has_reference_repository({
        "reference": {"repo": "https://example.com/reference.git"},
    }) is True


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
    with zipfile.ZipFile(template_zip, "w") as archive:
        archive.write(template_dir / "settings.gradle.kts", "settings.gradle.kts")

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
        "reference": {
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

    benchmark = _load_yaml(suite_dir / "benchmarks" / "local-case.yaml")
    reference_root = service._ensure_reference_root_for_scoring(task, benchmark)
    assert reference_root is not None
    assert _git(reference_root, "rev-parse", "HEAD") == pinned
    assert (reference_root / "marker.txt").read_text() == "xml"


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


def test_all_benchmark_cases_match_schema():
    schema = json.loads((BENCH_ROOT / "schema" / "benchmark.schema.json").read_text())
    validator = Draft202012Validator(schema)
    for case_path in sorted((BENCH_ROOT / "benchmarks").glob("*.yaml")):
        errors = sorted(validator.iter_errors(_load_yaml(case_path)), key=lambda error: list(error.path))
        assert errors == [], f"{case_path.name}: {[error.message for error in errors]}"


def test_benchmark_context_falls_back_when_prompt_suite_path_is_stale(tmp_path, monkeypatch):
    suite_dir = tmp_path / "suite"
    (suite_dir / "benchmarks").mkdir(parents=True)
    suite_path = suite_dir / "suite.yaml"
    suite_path.write_text("id: local-suite\n", encoding="utf-8")
    (suite_dir / "benchmarks" / "local-case.yaml").write_text(
        "id: local-case\n",
        encoding="utf-8",
    )

    service = BenchmarkScoreService()
    monkeypatch.setattr(service, "_default_suite_path", lambda: suite_path)

    resolved_path, benchmark_id, _, benchmark = service._benchmark_context(
        "benchmark_id: local-case\n"
        "benchmark_suite_path: /Users/another-machine/missing/suite.yaml\n"
    )

    assert resolved_path == suite_path
    assert benchmark_id == "local-case"
    assert benchmark["id"] == "local-case"
