"""report.renderers HTML/Markdown/JSON 渲染测试（使用轻量 fake generator）。"""

import json
from types import SimpleNamespace

from AutoTest.common.types.reporter_types import EventType, ReportEvent
from AutoTest.report.renderers import render_html, render_json, render_markdown


def _fake_generator(**overrides):
    """构造最小可用的 ReportGenerator 替身，仅暴露渲染所需的只读字段。"""
    base_time = __import__("datetime").datetime(2026, 1, 1, 10, 0, 0)
    defaults = {
        "task": "打开设置",
        "test_case": "TC-001",
        "start_time": base_time,
        "end_time": base_time,
        "status": "PASS",
        "events": [],
        "total_tokens": {"total": 10, "Planner": 10},
        "token_io": {"Planner": {"input": 7, "output": 3, "total": 10}},
        "token_summary_buckets": lambda: {"Planner": {"input": 7, "output": 3, "total": 10}},
    }
    return SimpleNamespace(**{**defaults, **overrides})


def _event(event_type, content="", data=None, screenshot_path=None, step_number=None):
    return ReportEvent(
        event_type=event_type,
        content=content,
        data=data or {},
        screenshot_path=screenshot_path,
        step_number=step_number,
    )


class TestRenderJson:
    def test_basic_structure(self):
        gen = _fake_generator(events=[_event(EventType.TASK_START, "start")])
        data = json.loads(render_json(gen))
        assert data["test_case"] == "TC-001"
        assert data["task"] == "打开设置"
        assert data["total_tokens"]["total"] == 10
        assert len(data["events"]) == 1
        assert data["events"][0]["event_type"] == "task_start"

    def test_start_time_none(self):
        gen = _fake_generator(start_time=None, end_time=None)
        data = json.loads(render_json(gen))
        assert data["start_time"] is None
        assert data["end_time"] is None

    def test_events_serializable(self):
        ev = _event(EventType.GLM_ACTION, "click", data={"action": {"element": [1, 2]}}, screenshot_path="a.png")
        data = json.loads(render_json(_fake_generator(events=[ev])))
        assert data["events"][0]["data"]["action"] == {"element": [1, 2]}


class TestRenderMarkdown:
    def test_contains_task_info(self):
        md = render_markdown(_fake_generator())
        assert "TC-001" in md
        assert "打开设置" in md

    def test_renders_event_content(self):
        gen = _fake_generator(events=[_event(EventType.PLANNER_TOOL_CALL, "调用execute工具")])
        md = render_markdown(gen)
        assert "调用execute工具" in md
        assert "planner_tool_call" in md

    def test_event_data_rendered_as_json(self):
        gen = _fake_generator(events=[_event(EventType.MCP_TOOL_END, data={"tool_name": "click"})])
        md = render_markdown(gen)
        assert '"tool_name": "click"' in md

    def test_screenshot_path_embedded(self):
        gen = _fake_generator(events=[_event(EventType.SCREENSHOT, screenshot_path="path/to/shot.png")])
        md = render_markdown(gen)
        assert "shot.png" in md

    def test_no_events(self):
        md = render_markdown(_fake_generator())
        assert "## 执行时间线" in md


class TestRenderHtml:
    def test_contains_status_badge(self):
        html = render_html(_fake_generator(status="PASS"))
        assert "status-pass" in html
        html_fail = render_html(_fake_generator(status="FAIL"))
        assert "status-fail" in html_fail

    def test_renders_event_in_timeline(self):
        gen = _fake_generator(events=[_event(EventType.TASK_START, "Task started")])
        html = render_html(gen)
        assert "Task started" in html
        assert "task_start" in html

    def test_screenshot_img_tag(self):
        gen = _fake_generator(events=[_event(EventType.SCREENSHOT, screenshot_path="screenPath/x.jpeg")])
        html = render_html(gen)
        assert 'src="screenPath/x.jpeg"' in html
