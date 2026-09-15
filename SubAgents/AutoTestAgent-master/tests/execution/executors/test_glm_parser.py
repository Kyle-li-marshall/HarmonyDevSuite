"""executors.glm.parser GLMParser 解析测试。"""

import pytest

from AutoTest.execution.executors.glm.parser import GLMParser


@pytest.fixture
def parser():
    return GLMParser()


class TestFinish:
    def test_finish_with_message(self, parser):
        result = parser.parse('finish(message="任务完成")', 400, 800)
        assert result["_metadata"] == "finish"
        assert result["message"] == "任务完成"

    def test_finish_default_message(self, parser):
        result = parser.parse("finish()", 400, 800)
        assert result["message"] == "Task completed"


class TestDo:
    def test_do_with_action(self, parser):
        result = parser.parse('do(action="Tap", element=[500, 250])', 1000, 1000)
        assert result["_metadata"] == "do"
        assert result["action"] == "Tap"
        assert result["element"] == [500, 250]

    def test_do_converts_relative_coords(self, parser):
        result = parser.parse('do(action="Tap", element=[500, 250])', 1000, 1000)
        assert result["element"] == [500, 250]

    def test_scaled_coordinate_conversion(self, parser):
        result = parser.parse('do(action="Tap", element=[100, 200])', 1000, 500)
        assert result["element"] == [100, 100]

    def test_do_keeps_non_coord_params(self, parser):
        result = parser.parse('do(action="Type", text="hello")', 400, 800)
        assert result["action"] == "Type"
        assert result["text"] == "hello"


class TestUnknownFormat:
    def test_raises(self, parser):
        with pytest.raises(ValueError):
            parser.parse("random_text", 400, 800)


class TestQuotedParams:
    def test_quoted_chinese_text(self, parser):
        result = parser.parse('finish(message="点击了「登录」按钮")', 400, 800)
        assert result["message"] == "点击了「登录」按钮"
