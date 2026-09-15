import importlib.util
import json
from pathlib import Path


MODULE_PATH = (
    Path(__file__).resolve().parents[2]
    / "testcase-manager"
    / "backend"
    / "batch_execute.py"
)
SPEC = importlib.util.spec_from_file_location("autotest_batch_execute", MODULE_PATH)
batch_execute = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(batch_execute)


def test_run_uses_backend_entry_and_updates_manager_records(tmp_path, monkeypatch):
    project_root = tmp_path
    work_dir = project_root / "AutoTest"
    work_dir.mkdir()
    testset_root = project_root / "testset"
    testset_root.mkdir()
    category = "smoke"
    (testset_root / f"{category}.json").write_text(
        json.dumps([{"uuid": "u1", "case_name": "case", "auto_result": "UNKNOWN"}]),
        encoding="utf-8",
    )
    task_dir = project_root / "reports" / "run-1"
    result = {
        "uuid": "u1",
        "status": "PASS",
        "report_dir": str(task_dir / "u1_case"),
        "case_dir": "u1_case",
        "html_path": "u1_case/report.html",
        "report_status": "generated",
        "start_time": "2026-09-09 10:00:00",
        "end_time": "2026-09-09 10:00:01",
        "duration_seconds": 1.0,
        "total_tokens": 12,
    }
    captured = {}

    def fake_execute_batch(**kwargs):
        captured.update(kwargs)
        result_file = Path(kwargs["task_dir"]) / "task_results.jsonl"
        result_file.parent.mkdir(parents=True, exist_ok=True)
        result_file.write_text("", encoding="utf-8")
        kwargs["on_result"](result)
        return {"total_cases": 1, "pass_count": 1, "fail_count": 0}

    monkeypatch.setattr(batch_execute, "execute_batch", fake_execute_batch)

    returned = batch_execute.run(
        task_dir=str(task_dir),
        testcases=str(task_dir / "cases.jsonl"),
        category=category,
        work_dir=str(work_dir),
        testset_root=str(testset_root),
    )

    assert captured["task_dir"] == str(task_dir)
    assert captured["category"] == category
    assert captured["work_dir"] == str(work_dir)
    assert returned == {"result_file": str(task_dir / "task_results.jsonl")}

    managed = json.loads((testset_root / f"{category}.json").read_text(encoding="utf-8"))
    assert managed[0]["auto_result"] == "PASS"

    reports = json.loads((testset_root / f"{category}_reports.json").read_text(encoding="utf-8"))
    assert reports[0]["case_dir"] == "u1_case"
    assert reports[0]["html_path"] == "u1_case/report.html"
    assert reports[0]["report_status"] == "generated"
    assert reports[0]["report_dir"] == "reports/run-1/u1_case"
