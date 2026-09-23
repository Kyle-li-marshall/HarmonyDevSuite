"""executors.general.parser GeneralParser 解析测试。"""

import pytest

from AutoTest.execution.executors.general.parser import GeneralParser


@pytest.fixture
def parser():
    return GeneralParser()


class TestCompleteGoal:
    def test_returns_finish(self, parser):
        result = parser.parse("<complete-goal>任务完成</complete-goal>", 400, 800)
        assert result == {"_metadata": "finish", "message": "任务完成"}

    def test_empty_message_default(self, parser):
        result = parser.parse("<complete-goal></complete-goal>", 400, 800)
        assert result["message"] == "Task completed"


class TestErrorTag:
    def test_error_returns_finish(self, parser):
        result = parser.parse("<error>发生错误</error>", 400, 800)
        assert result["_metadata"] == "finish"
        assert result["message"] == "发生错误"


class TestTap:
    def test_tap_with_element(self, parser):
        result = parser.parse(
            '<action-type>Tap</action-type><action-param-json>{"element": [500, 250]}</action-param-json>', 1000, 1000
        )
        assert result["_metadata"] == "do"
        assert result["action"] == "Tap"
        assert result["element"] == [500, 250]

    def test_tap_normalized_ratio(self, parser):
        result = parser.parse(
            '<action-type>Tap</action-type><action-param-json>{"element": [0.5, 0.25]}</action-param-json>', 1000, 1000
        )
        assert result["element"] == [500, 250]

    def test_tap_missing_element(self, parser):
        result = parser.parse("<action-type>Tap</action-type><action-param-json>{}</action-param-json>", 400, 800)
        assert result["_metadata"] == "finish"
        assert "Unsupported action" in result["message"]


class TestType:
    def test_type_text(self, parser):
        result = parser.parse(
            '<action-type>Type</action-type><action-param-json>{"text": "hello"}</action-param-json>', 400, 800
        )
        assert result["action"] == "Type"
        assert result["text"] == "hello"

    def test_type_uses_value(self, parser):
        result = parser.parse(
            '<action-type>Type</action-type><action-param-json>{"value": "world"}</action-param-json>', 400, 800
        )
        assert result["text"] == "world"


class TestSwipe:
    def test_swipe(self, parser):
        result = parser.parse(
            '<action-type>Swipe</action-type><action-param-json>{"start": [0, 500], "end": [1000, 500]}</action-param-json>',
            1000,
            1000,
        )
        assert result["action"] == "Swipe"
        assert result["start"] == [0, 500]
        assert result["end"] == [1000, 500]


class TestMissingActionType:
    def test_raises(self, parser):
        with pytest.raises(ValueError):
            parser.parse("<action-param-json>{}</action-param-json>", 400, 800)


class TestUnsupportedAction:
    def test_returns_finish_message(self, parser):
        result = parser.parse("<action-type>Unknown</action-type><action-param-json>{}</action-param-json>", 400, 800)
        assert result["_metadata"] == "finish"
        assert "Unsupported action" in result["message"]


class TestLogAttachment:
    def test_log_attached(self, parser):
        result = parser.parse(
            '<action-type>Tap</action-type><log>点击一下</log><action-param-json>{"element": [100, 100]}</action-param-json>',
            400,
            800,
        )
        assert result["log"] == "点击一下"


class TestBack:
    def test_back(self, parser):
        result = parser.parse("<action-type>Back</action-type><action-param-json>{}</action-param-json>", 400, 800)
        assert result["action"] == "Back"
