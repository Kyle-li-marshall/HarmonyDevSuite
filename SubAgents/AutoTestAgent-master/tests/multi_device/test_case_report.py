"""多设备用例级 HTML 报告生成测试。

覆盖：
- write_case_index 落盘 index.html（含终局结论、段表、段报告相对链接）
- 异常终止（无 conclusion）时的降级渲染
- _find_first_html 嵌套时间戳目录发现与相对路径
- HTML 转义（用例名/步骤中的尖括号）
- plan.json 缺失时安全返回 None
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from AutoTest.multi_device.plan import (  # noqa: E402
    ExecutedSegment,
    MultiDevicePlan,
    PlannedSegment,
    SegmentAttempt,
    Conclusion,
    save_plan,
)
from AutoTest.multi_device.report import (  # noqa: E402
    _find_first_html,
    render_case_index,
    write_case_index,
)


def make_plan(case_dir) -> MultiDevicePlan:
    seg1_dir = os.path.join(case_dir, "segments", "seg-001")
    seg2_dir = os.path.join(case_dir, "segments", "seg-002")
    # main.py 在段目录下再建时间戳子目录存放 HTML 与截图
    ts1 = os.path.join(seg1_dir, "2026-09-11-10-00-00")
    os.makedirs(ts1, exist_ok=True)
    with open(os.path.join(ts1, "report.html"), "w", encoding="utf-8") as f:
        f.write("<html>seg1</html>")
    os.makedirs(os.path.join(seg1_dir, "screenPath"), exist_ok=True)
    with open(os.path.join(seg1_dir, "screenPath", "shot.jpeg"), "wb") as f:
        f.write(b"fake")

    plan = MultiDevicePlan(
        case_name="双端通话 <冒烟>",
        test_steps="用户A拨打用户B，B接听后通话10秒",
        app_package="com.demo.call",
        devices=["sn-aaa", "sn-bbb"],
        version=5,
        executed=[
            ExecutedSegment(
                id="seg-001",
                device="sn-aaa",
                steps="打开通话应用，拨打用户B",
                status="succeeded",
                attempts=[SegmentAttempt(
                    attempt_dir=seg1_dir, result="PASS", reason="",
                    final_screenshot=os.path.join(seg1_dir, "screenPath", "shot.jpeg"),
                    screenshot_count=1,
                    start_time="2026-09-11 10:00:00", end_time="2026-09-11 10:01:30",
                )],
            ),
            ExecutedSegment(
                id="seg-002",
                device="sn-bbb",
                steps="接听来电并确认通话建立",
                status="failed",
                attempts=[SegmentAttempt(
                    attempt_dir=seg2_dir, result="FAIL",
                    reason="来电界面未出现 <超时>",
                    screenshot_count=0,
                    start_time="2026-09-11 10:01:30", end_time="2026-09-11 10:03:00",
                )],
            ),
        ],
        pending=[PlannedSegment(id="seg-003", device="sn-aaa", steps="挂断并确认通话记录")],
    )
    return plan


class TestFindFirstHtml:
    def test_finds_nested_html_with_relative_link(self, tmp_path):
        ts = tmp_path / "2026-09-11-10-00-00"
        ts.mkdir()
        (ts / "report.html").write_text("<html></html>", encoding="utf-8")
        link = _find_first_html(str(tmp_path), str(tmp_path.parent))
        assert link == "./" + tmp_path.name + "/2026-09-11-10-00-00/report.html"

    def test_prefers_sorted_first(self, tmp_path):
        (tmp_path / "b.html").write_text("b", encoding="utf-8")
        (tmp_path / "a.html").write_text("a", encoding="utf-8")
        assert _find_first_html(str(tmp_path), str(tmp_path)).endswith("a.html")

    def test_missing_dir_returns_empty(self, tmp_path):
        assert _find_first_html(str(tmp_path / "nope"), str(tmp_path)) == ""
        assert _find_first_html("", str(tmp_path)) == ""


class TestRenderCaseIndex:
    def test_renders_conclusion_segments_links_and_escaping(self, tmp_path):
        case_dir = str(tmp_path)
        plan = make_plan(case_dir)
        plan.conclusion = Conclusion(status="FAIL", reason="段 seg-002 失败：来电界面未出现")
        html_text = render_case_index(plan, case_dir)

        assert "多设备协同用例报告" in html_text
        # 用例名转义
        assert "双端通话 &lt;冒烟&gt;" in html_text
        # 原因转义
        assert "来电界面未出现 &lt;超时&gt;" in html_text
        # 终局结论
        assert "终局结论" in html_text and "不通过" in html_text
        # 段表内容
        assert "seg-001" in html_text and "seg-002" in html_text
        assert "sn-aaa" in html_text and "sn-bbb" in html_text
        # 段报告相对链接（seg-001 有 HTML）
        assert "./segments/seg-001/2026-09-11-10-00-00/report.html" in html_text
        # seg-002 无报告
        assert "无报告" in html_text
        # 未执行段
        assert "未执行段" in html_text and "挂断并确认通话记录" in html_text

    def test_renders_without_conclusion(self, tmp_path):
        case_dir = str(tmp_path)
        plan = make_plan(case_dir)
        html_text = render_case_index(plan, case_dir)
        assert "未产生终局结论" in html_text


class TestWriteCaseIndex:
    def test_writes_index_next_to_plan(self, tmp_path):
        case_dir = str(tmp_path)
        plan = make_plan(case_dir)
        plan.conclusion = Conclusion(status="PASS", reason="双端通话验证通过")
        plan.pending = []
        plan_path = os.path.join(case_dir, "plan.json")
        save_plan(plan, plan_path)

        index_path = write_case_index(plan_path)
        assert index_path is not None
        assert os.path.basename(index_path) == "index.html"
        assert os.path.dirname(os.path.abspath(index_path)) == os.path.abspath(case_dir)
        content = open(index_path, encoding="utf-8").read()
        assert "双端通话验证通过" in content

    def test_missing_plan_returns_none(self, tmp_path):
        assert write_case_index(str(tmp_path / "no-plan.json")) is None

    def test_broken_plan_returns_none(self, tmp_path):
        plan_path = tmp_path / "plan.json"
        plan_path.write_text("{ not valid json", encoding="utf-8")
        assert write_case_index(str(plan_path)) is None
