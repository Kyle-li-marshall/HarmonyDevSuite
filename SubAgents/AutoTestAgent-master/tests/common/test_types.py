"""AutoTest.common.types.reporter_types 数据类型测试。"""

from datetime import datetime

from AutoTest.common.types.reporter_types import EventType, ReportEvent, Step, TimeCalculate


class TestEventType:
    def test_values(self):
        assert EventType.TASK_START.value == "task_start"
        assert EventType.GLM_ACTION.value == "glm_action"
        assert EventType.SCREENSHOT.value == "screenshot"


class TestReportEvent:
    def test_to_dict_roundtrip(self):
        ev = ReportEvent(event_type=EventType.PLANNER_TOOL_CALL, content="click", step_number=2)
        d = ev.to_dict()
        assert d["event_type"] == "planner_tool_call"
        assert d["content"] == "click"
        assert d["step_number"] == 2
        assert d["data"] == {}
        assert "timestamp" in d

    def test_defaults(self):
        ev = ReportEvent(event_type=EventType.TASK_END)
        assert ev.content == ""
        assert ev.data == {}
        assert ev.screenshot_path is None
        assert ev.step_number is None


class TestTimeCalculate:
    def test_duration_seconds(self):
        start = datetime(2026, 1, 1, 10, 0, 0)
        end = datetime(2026, 1, 1, 10, 0, 5)
        tc = TimeCalculate(start_time=start, end_time=end)
        assert tc.duration == 5.0


class TestStep:
    def test_defaults(self):
        s = Step()
        assert s.index == -1
        assert s.step_type == ""
        assert s.timestamp == 0
