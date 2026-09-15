"""memory.progress_bar 进度条坐标解析/回放参数构造测试。"""

import pytest

from AutoTest.execution.memory import progress_bar
from AutoTest.execution.memory.progress_bar import (
    build_swipe_args_from_progress_bar_result,
    extract_progress_bar_coords,
    is_progress_bar_capture_message,
    refresh_progress_bar_args_for_skill_steps,
)

COORDS_TEXT = "起点坐标 (x1, y1)：(80, 820)\n终点坐标 (x2, y2)：(880, 820)\n当前进度坐标 (x3, y3)：(120, 820)"
EXPECTED_COORDS = {"x1": 80, "y1": 820, "x2": 880, "y2": 820, "x3": 120, "y3": 820}


class TestIsProgressBarCaptureMessage:
    def test_recognizes_capture_message(self):
        msg = "点击视频画面唤起进度条，获取进度条坐标（x1 y1 x2 y2 x3 y3）"
        assert is_progress_bar_capture_message(msg) is True

    def test_requires_progress_bar_keyword(self):
        assert is_progress_bar_capture_message("唤起 x1 y1 x2 y2 x3 y3") is False

    def test_requires_capture_action_keyword(self):
        assert is_progress_bar_capture_message("进度条信息 x1 y1 x2 y2 x3 y3") is False

    def test_requires_coord_reference(self):
        assert is_progress_bar_capture_message("点击视频画面唤起进度条") is False

    def test_empty_message_false(self):
        assert is_progress_bar_capture_message("") is False

    def test_none_false(self):
        assert is_progress_bar_capture_message(None) is False


class TestExtractProgressBarCoords:
    def test_parse_main_format(self):
        assert extract_progress_bar_coords(COORDS_TEXT) == EXPECTED_COORDS

    def test_parse_fallback_format(self):
        text = "x1=80, y1=820 x2=880 y2=820 x3=120 y3=820"
        assert extract_progress_bar_coords(text) == EXPECTED_COORDS

    def test_parse_json_wrapped_result(self):
        import json

        text = json.dumps({"result": COORDS_TEXT, "success": True}, ensure_ascii=False)
        assert extract_progress_bar_coords(text) == EXPECTED_COORDS

    def test_mixed_main_and_fallback_merged(self):
        text = "终点坐标 (x2, y2)：(880, 820)\n当前进度坐标 (x3, y3)：(120, 820)\nx1=80, y1=820"
        assert extract_progress_bar_coords(text) == EXPECTED_COORDS

    def test_decorated_values_parsed(self):
        text = "起点坐标 (x1, y1)：约**(80, 820)**\n终点坐标 (x2, y2)：(880, 820)\n当前进度坐标 (x3, y3)：(120, 820)"
        assert extract_progress_bar_coords(text) == EXPECTED_COORDS

    def test_fullwidth_punctuation_parsed(self):
        text = "起点坐标 (x1，y1)：(80，820)\n终点坐标 (x2，y2)：(880，820)\n当前进度坐标 (x3，y3)：(120，820)"
        assert extract_progress_bar_coords(text) == EXPECTED_COORDS

    def test_empty_returns_none(self):
        assert extract_progress_bar_coords("") is None

    def test_none_returns_none(self):
        assert extract_progress_bar_coords(None) is None

    def test_missing_required_coords_returns_none(self):
        text = "起点坐标 (x1, y1)：(80, 820)"
        assert extract_progress_bar_coords(text) is None

    def test_json_without_coords_returns_none(self):
        text = '{"result": "", "success": true}'
        assert extract_progress_bar_coords(text) is None


class TestBuildSwipeArgsFromProgressBarResult:
    FRESH_TEXT = "起点坐标 (x1, y1)：(90, 48)\n终点坐标 (x2, y2)：(810, 58)\n当前进度坐标 (x3, y3)：(120, 50)"
    RECORDED_TEXT = "起点坐标 (x1, y1)：(80, 50)\n终点坐标 (x2, y2)：(800, 60)\n当前进度坐标 (x3, y3)：(100, 55)"

    def test_matches_start_and_end_by_recorded_x(self):
        result = build_swipe_args_from_progress_bar_result(self.FRESH_TEXT, self.RECORDED_TEXT, "80 50 800 60")
        assert result == "90 48 810 58"

    def test_maps_current_position_to_current(self):
        result = build_swipe_args_from_progress_bar_result(self.FRESH_TEXT, self.RECORDED_TEXT, "100 55 100 55")
        assert result == "120 50 120 50"

    def test_fallback_to_current_to_end_when_recorded_unparsable(self):
        result = build_swipe_args_from_progress_bar_result(self.FRESH_TEXT, "", "80 50 800 60")
        assert result == "120 50 810 58"

    def test_fallback_when_args_wrong_length(self):
        result = build_swipe_args_from_progress_bar_result(self.FRESH_TEXT, self.RECORDED_TEXT, "80 50 800")
        assert result == "120 50 810 58"

    def test_fallback_when_args_non_numeric(self):
        result = build_swipe_args_from_progress_bar_result(self.FRESH_TEXT, self.RECORDED_TEXT, "a b c d")
        assert result == "120 50 810 58"

    def test_fallback_when_no_x_match(self):
        result = build_swipe_args_from_progress_bar_result(self.FRESH_TEXT, self.RECORDED_TEXT, "1 1 2 2")
        assert result == "120 50 810 58"

    def test_returns_none_when_fresh_unparsable(self):
        assert build_swipe_args_from_progress_bar_result("", self.RECORDED_TEXT, "80 50 800 60") is None


class TestRefreshProgressBarArgsForSkillSteps:
    """delegate_skill 子步骤「唤起进度条 + swipe 脚本」模式的坐标刷新测试。"""

    FRESH_TEXT = "起点坐标 (x1, y1)：(90, 48)\n终点坐标 (x2, y2)：(810, 58)\n当前进度坐标 (x3, y3)：(120, 50)"
    RECORDED_TEXT = "起点坐标 (x1, y1)：(80, 50)\n终点坐标 (x2, y2)：(800, 60)\n当前进度坐标 (x3, y3)：(100, 55)"

    @staticmethod
    def _caches() -> list[dict]:
        return [
            {"action": "click", "log": "点击视频画面唤起进度条", "use_xpath": False},
            {
                "action": "run_skill_script",
                "skill_name": "video",
                "script_name": "swipe_video_progress_bar.py",
                "args": "80 50 800 60",
                "use_xpath": False,
            },
        ]

    @pytest.fixture()
    def capture_calls(self, monkeypatch):
        """mock 坐标获取：记录调用参数并返回最新坐标文本。"""
        calls: list[dict] = []

        async def _fake_capture(player, arguments):
            calls.append(arguments)
            return TestRefreshProgressBarArgsForSkillSteps.FRESH_TEXT

        monkeypatch.setattr(progress_bar, "replay_progress_bar_capture", _fake_capture)
        return calls

    async def test_updates_swipe_args_and_marks_invoke_step(self, capture_calls):
        caches = self._caches()
        record = {"result": self.RECORDED_TEXT}

        await refresh_progress_bar_args_for_skill_steps(player=None, click_caches=caches, record=record)

        assert caches[0]["_progress_bar_capture_handled"] is True
        assert caches[1]["args"] == "90 48 810 58"
        assert len(capture_calls) == 1
        assert "唤起进度条" in capture_calls[0]["message"]
        assert "获取进度条坐标" in capture_calls[0]["message"]

    async def test_non_swipe_script_not_touched(self, capture_calls):
        caches = self._caches()
        caches[1]["script_name"] = "other_script.py"

        await refresh_progress_bar_args_for_skill_steps(player=None, click_caches=caches, record={})

        assert "_progress_bar_capture_handled" not in caches[0]
        assert caches[1]["args"] == "80 50 800 60"
        assert capture_calls == []

    async def test_non_ui_invoke_step_not_touched(self, capture_calls):
        caches = self._caches()
        caches[0]["action"] = "input_text"

        await refresh_progress_bar_args_for_skill_steps(player=None, click_caches=caches, record={})

        assert "_progress_bar_capture_handled" not in caches[0]
        assert capture_calls == []

    async def test_capture_exception_falls_back_without_mark(self, monkeypatch):
        async def _boom(player, arguments):
            raise RuntimeError("boom")

        monkeypatch.setattr(progress_bar, "replay_progress_bar_capture", _boom)
        caches = self._caches()

        await refresh_progress_bar_args_for_skill_steps(player=None, click_caches=caches, record={})

        assert "_progress_bar_capture_handled" not in caches[0]
        assert caches[1]["args"] == "80 50 800 60"

    async def test_unparsable_fresh_result_keeps_original_args(self, monkeypatch):
        async def _empty_capture(player, arguments):
            return ""

        monkeypatch.setattr(progress_bar, "replay_progress_bar_capture", _empty_capture)
        caches = self._caches()

        await refresh_progress_bar_args_for_skill_steps(player=None, click_caches=caches, record={})

        assert caches[0]["_progress_bar_capture_handled"] is True
        assert caches[1]["args"] == "80 50 800 60"
