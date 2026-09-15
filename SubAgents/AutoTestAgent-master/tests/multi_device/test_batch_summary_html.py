"""batch.py 批量汇总 HTML 报告集成测试。

覆盖：
- find_case_html：单设备用例嵌套时间戳目录 HTML 的相对链接
- generate_summary：落盘 task_dir/index.html（汇总页），含单设备行链接、
  多设备行用例级 index 链接、通过率与 token 汇总
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import batch as batch_module  # noqa: E402


def write_row(jsonl_path, **row):
    default = {
        'exec_index': 1, 'uuid': 'u1', 'spec': '', 'case_name': 'case', 'category': 'cat',
        'test_steps': 'steps', 'app_package': 'pkg', 'report_dir': '',
        'start_time': '2026-09-11 10:00:00', 'end_time': '2026-09-11 10:01:00',
        'duration_seconds': 60.0, 'status': 'PASS', 'return_code': 0, 'reason': '',
    }
    default.update(row)
    with open(jsonl_path, 'a', encoding='utf-8') as f:
        f.write(json.dumps(default, ensure_ascii=False) + '\n')


class TestFindCaseHtml:
    def test_nested_timestamp_html(self, tmp_path):
        case_dir = tmp_path / "u1_case"
        ts = case_dir / "2026-09-11-10-00-00"
        ts.mkdir(parents=True)
        (ts / "report.html").write_text("<html></html>", encoding="utf-8")
        link = batch_module.find_case_html(str(case_dir), str(tmp_path))
        assert link == "./u1_case/2026-09-11-10-00-00/report.html"

    def test_missing_dir(self, tmp_path):
        assert batch_module.find_case_html(str(tmp_path / "nope"), str(tmp_path)) == ""


class TestGenerateSummaryHtml:
    def test_single_device_rows_link_to_case_html(self, tmp_path):
        task_dir = tmp_path
        case_dir = tmp_path / "u1_登录检查"
        ts = case_dir / "2026-09-11-10-00-00"
        ts.mkdir(parents=True)
        (ts / "report.html").write_text("<html>case</html>", encoding="utf-8")
        # 报告 JSON 携带 token
        (ts / "report.json").write_text(json.dumps({"total_tokens": {"total": 123}}), encoding="utf-8")

        jsonl = task_dir / "task_results.jsonl"
        write_row(jsonl, case_name="登录检查", report_dir=str(case_dir).replace('\\', '/'),
                  status='PASS')

        summary = batch_module.generate_summary(str(task_dir), 'cat')
        assert summary['pass_count'] == 1

        index = task_dir / "index.html"
        assert index.exists()
        content = index.read_text(encoding='utf-8')
        assert "批量测试执行汇总报告" in content
        assert "登录检查" in content
        assert "u1_登录检查/2026-09-11-10-00-00/report.html" in content
        assert "123" in content  # token

    def test_multi_device_row_links_to_case_index(self, tmp_path):
        task_dir = tmp_path
        case_dir = tmp_path / "u1_双端通话"
        seg_dir = case_dir / "segments" / "seg-001" / "2026-09-11-10-00-00"
        seg_dir.mkdir(parents=True)
        (seg_dir / "report.html").write_text("<html>seg</html>", encoding="utf-8")
        (seg_dir / "report.json").write_text(json.dumps({"total_tokens": {"total": 45}}), encoding="utf-8")
        # 用例级 index.html（write_case_index 产物）
        (case_dir / "index.html").write_text("<html>case index</html>", encoding="utf-8")

        plan = {
            'case_name': '双端通话', 'test_steps': 'A拨打B', 'app_package': 'pkg',
            'devices': ['sn-a', 'sn-b'], 'version': 3,
            'executed': [{
                'id': 'seg-001', 'device': 'sn-a', 'steps': '拨打', 'status': 'succeeded',
                'attempts': [{'attempt_dir': str(case_dir / 'segments' / 'seg-001').replace('\\', '/'),
                              'result': 'PASS', 'reason': '', 'final_screenshot': None,
                              'screenshot_count': 0, 'start_time': '', 'end_time': ''}],
            }],
            'pending': [], 'conclusion': {'status': 'PASS', 'reason': 'ok'},
        }
        plan_path = case_dir / "plan.json"
        plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")

        jsonl = task_dir / "task_results.jsonl"
        write_row(jsonl, case_name="双端通话", report_dir=str(case_dir).replace('\\', '/'),
                  status='PASS', devices='sn-a,sn-b', plan_path=str(plan_path).replace('\\', '/'))

        batch_module.generate_summary(str(task_dir), 'cat')

        index = task_dir / "index.html"
        content = index.read_text(encoding='utf-8')
        # 多设备行链接到用例级 index.html，而非段报告
        assert "u1_双端通话/index.html" in content
        # 多设备 token 从段报告汇总
        assert "45" in content

    def test_mixed_rows_and_pass_rate(self, tmp_path):
        task_dir = tmp_path
        case1 = task_dir / "u1_pass"
        ts1 = case1 / "2026-09-11-10-00-00"
        ts1.mkdir(parents=True)
        (ts1 / "report.html").write_text("<html></html>", encoding="utf-8")

        jsonl = task_dir / "task_results.jsonl"
        write_row(jsonl, case_name="pass", report_dir=str(case1).replace('\\', '/'), status='PASS')
        write_row(jsonl, exec_index=2, uuid='u2', case_name="fail", status='FAIL',
                  report_dir=str(task_dir / "u2_fail").replace('\\', '/'), reason='段失败')
        write_row(jsonl, exec_index=3, uuid='u3', case_name="unknown", status='UNKNOWN',
                  report_dir='', return_code=-1)

        summary = batch_module.generate_summary(str(task_dir), 'cat')
        assert summary['pass_count'] == 1
        assert summary['fail_count'] == 1

        content = (task_dir / "index.html").read_text(encoding='utf-8')
        assert "未知" in content
        assert "无报告" in content  # fail/unknown 行无报告目录
        # 通过率 1/3
        assert "33.3%" in content
