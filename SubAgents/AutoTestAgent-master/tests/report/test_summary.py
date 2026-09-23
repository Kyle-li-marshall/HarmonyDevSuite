"""report.summary 批量汇总报告生成测试。"""

from pathlib import Path

from AutoTest.report.summary import generate_summary_report


def _case(name="用例1", status="success", case_result="PASS", duration=1.5, report_path=""):
    return {
        "name": name,
        "status": status,
        "case_result": case_result,
        "duration": duration,
        "report_path": report_path,
    }


class TestGenerateSummaryReport:
    def test_writes_index_html(self, tmp_path: Path):
        generate_summary_report([_case()], total_duration=10.0, output_dir=str(tmp_path))
        index = tmp_path / "index.html"
        assert index.exists()
        content = index.read_text(encoding="utf-8")
        assert "批量测试执行汇总报告" in content

    def test_pass_rate_calculation(self, tmp_path: Path):
        results = [_case(case_result="PASS"), _case(case_result="FAIL"), _case(case_result="PASS")]
        generate_summary_report(results, total_duration=10.0, output_dir=str(tmp_path))
        content = (tmp_path / "index.html").read_text(encoding="utf-8")
        assert "66.7%" in content

    def test_empty_results_zero_rate(self, tmp_path: Path):
        generate_summary_report([], total_duration=0.0, output_dir=str(tmp_path))
        content = (tmp_path / "index.html").read_text(encoding="utf-8")
        assert "0.0%" in content

    def test_case_names_rendered(self, tmp_path: Path):
        generate_summary_report([_case(name="登录用例"), _case(name="退出用例")], 5.0, str(tmp_path))
        content = (tmp_path / "index.html").read_text(encoding="utf-8")
        assert "登录用例" in content
        assert "退出用例" in content

    def test_report_link_rendered(self, tmp_path: Path):
        generate_summary_report([_case(report_path="reports/x/index.html")], 5.0, str(tmp_path))
        content = (tmp_path / "index.html").read_text(encoding="utf-8")
        assert 'href="reports/x/index.html"' in content

    def test_no_output_dir_returns_none(self, tmp_path: Path):
        assert generate_summary_report([_case()], 5.0, None) is None

    def test_total_tokens_rendered(self, tmp_path: Path):
        case = {**_case(), "total_tokens": 12345}
        generate_summary_report([case], total_duration=10.0, output_dir=str(tmp_path), total_tokens=12345)
        content = (tmp_path / "index.html").read_text(encoding="utf-8")
        assert "总Token消耗" in content
        assert "12345" in content
