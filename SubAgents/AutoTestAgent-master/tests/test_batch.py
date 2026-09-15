import csv
import json
from pathlib import Path

from AutoTest.batch import execute_batch, read_testcases, sanitize_filename


def _write_testcase(path: Path, testcase: dict) -> None:
    path.write_text(json.dumps(testcase, ensure_ascii=False) + "\n", encoding="utf-8")


def test_read_testcases_strips_bom(tmp_path):
    testcase_file = tmp_path / "cases.jsonl"
    testcase_file.write_bytes(b"\xef\xbb\xbf" + json.dumps({"case_name": "case"}).encode("utf-8") + b"\n")

    assert read_testcases(testcase_file) == [{"case_name": "case"}]


def test_execute_batch_persists_report_contract(tmp_path):
    testcase_file = tmp_path / "cases.jsonl"
    _write_testcase(
        testcase_file,
        {
            "uuid": "u1",
            "case_name": "case/a",
            "test_steps": "打开设置",
            "app_package": "com.example.app",
        },
    )
    task_dir = tmp_path / "reports"
    callbacks = []

    def case_runner(test_steps, report_dir, app_package):
        assert test_steps == "打开设置"
        assert app_package == "com.example.app"
        report_path = Path(report_dir)
        report_path.mkdir(parents=True, exist_ok=True)
        (report_path / "report.html").write_text("<span>PASS</span>", encoding="utf-8")
        return 0

    summary = execute_batch(
        task_dir=str(task_dir),
        testcases=str(testcase_file),
        category="smoke",
        work_dir=str(tmp_path),
        case_runner=case_runner,
        on_result=callbacks.append,
    )

    result = json.loads((task_dir / "task_results.jsonl").read_text(encoding="utf-8"))
    assert result["case_dir"] == "u1"
    assert result["html_path"] == "u1/report.html"
    assert result["report_status"] == "generated"
    assert result["status"] == "PASS"
    assert summary["total_cases"] == 1
    assert summary["pass_count"] == 1
    assert callbacks == [result]

    with (task_dir / "task_results.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert rows[0]["case_dir"] == "u1"
    assert rows[0]["html_path"] == "u1/report.html"
    assert rows[0]["report_status"] == "generated"


def test_execute_batch_downgrades_pass_without_html_report(tmp_path):
    testcase_file = tmp_path / "cases.jsonl"
    _write_testcase(testcase_file, {"uuid": "u1", "case_name": "case", "test_steps": "打开设置"})
    task_dir = tmp_path / "reports"

    def case_runner(test_steps, report_dir, app_package):
        report_path = Path(report_dir)
        report_path.mkdir(parents=True, exist_ok=True)
        (report_path / "task.json").write_text(
            json.dumps({"events": [{"event_type": "task_end", "content": "任务结果: 通过"}]}, ensure_ascii=False),
            encoding="utf-8",
        )
        return 0

    summary = execute_batch(
        task_dir=str(task_dir),
        testcases=str(testcase_file),
        category="smoke",
        work_dir=str(tmp_path),
        case_runner=case_runner,
    )

    result = json.loads((task_dir / "task_results.jsonl").read_text(encoding="utf-8"))
    assert result["status"] == "FAIL"
    assert result["html_path"] == ""
    assert result["report_status"] == "report_missing"
    assert "报告缺失" in result["reason"]
    assert summary["fail_count"] == 1
    assert summary["pass_count"] == 0


def test_sanitize_filename_removes_windows_invalid_trailing_characters():
    assert sanitize_filename("case name... ") == "case_name"
    assert sanitize_filename('a/b\\c:d*e?f"g<h>i|j') == "a_b_c_d_e_f_g_h_i_j"
    assert sanitize_filename("") == "_case"


def test_sanitize_filename_limits_length_without_trailing_dot():
    assert sanitize_filename("x" * 100) == "x" * 80
    truncated = sanitize_filename("x" * 79 + "...")
    assert truncated == "x" * 79
    assert len(truncated) <= 80
    assert not truncated.endswith((" ", "."))


def test_execute_batch_uses_index_when_uuid_is_missing(tmp_path):
    testcase_file = tmp_path / "cases.jsonl"
    _write_testcase(
        testcase_file,
        {"case_name": "case name...", "test_steps": "打开设置"},
    )
    task_dir = tmp_path / "reports"

    def case_runner(test_steps, report_dir, app_package):
        Path(report_dir).mkdir(parents=True, exist_ok=True)
        (Path(report_dir) / "report.html").write_text("<span>PASS</span>", encoding="utf-8")
        return 0

    execute_batch(
        task_dir=str(task_dir),
        testcases=str(testcase_file),
        category="smoke",
        work_dir=str(tmp_path),
        case_runner=case_runner,
    )

    result = json.loads((task_dir / "task_results.jsonl").read_text(encoding="utf-8"))
    assert result["case_name"] == "case name..."
    assert result["case_dir"] == "1"
