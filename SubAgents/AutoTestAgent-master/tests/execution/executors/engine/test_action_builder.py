"""executors.engine.action_builder 工具调用到像素 action 的转换测试。"""

import json

from AutoTest.execution.executors.engine.action_builder import build_action_from_tool_calls


class _Shot:
    def __init__(self, width=1000, height=2000):
        self.width = width
        self.height = height


def _tc(name, args):
    return [{"id": "1", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]


class TestBuildActionFromToolCalls:
    def test_no_tool_calls_returns_unknown(self):
        action = build_action_from_tool_calls(None, _Shot())
        assert action == {"_metadata": "do", "action": "Unknown"}

        action = build_action_from_tool_calls([], _Shot())
        assert action["action"] == "Unknown"

    def test_click_pos_new_style_args(self):
        action = build_action_from_tool_calls(_tc("click", {"pos": [500, 250]}), _Shot())
        assert action["action"] == "Tap"
        assert action["element"] == [500, 500]

    def test_click_xy_legacy_args(self):
        action = build_action_from_tool_calls(_tc("click", {"x": 100, "y": 50}), _Shot())
        assert action["element"] == [100, 100]

    def test_click_without_coords(self):
        action = build_action_from_tool_calls(_tc("click", {}), _Shot())
        assert "element" not in action

    def test_drag_start_end_new_style_args(self):
        action = build_action_from_tool_calls(_tc("drag", {"start": [100, 200], "end": [300, 400]}), _Shot())
        assert action["action"] == "Drag"
        assert action["start"] == [100, 400]
        assert action["end"] == [300, 800]

    def test_drag_legacy_args(self):
        action = build_action_from_tool_calls(
            _tc("swipe", {"start_x": 0, "start_y": 0, "end_x": 1000, "end_y": 1000}), _Shot()
        )
        assert action["action"] == "Swipe"
        assert action["start"] == [0, 0]
        assert action["end"] == [1000, 2000]

    def test_pinch_defaults_and_rect(self):
        action = build_action_from_tool_calls(
            _tc("pinch_in", {"left": 0, "top": 0, "right": 500, "bottom": 500}), _Shot()
        )
        assert action["action"] == "Pinch In"
        assert action["rect"] == [0, 0, 500, 1000]
        assert action["scale"] == 0.4
        assert action["direction"] == "diagonal"

    def test_pinch_out_scale_default(self):
        action = build_action_from_tool_calls(_tc("pinch_out", {}), _Shot())
        assert action["scale"] == 1.6

    def test_log_param_extracted(self):
        action = build_action_from_tool_calls(_tc("click", {"pos": [1, 1], "log": "点击按钮"}), _Shot())
        assert action["log"] == "点击按钮"

    def test_unknown_tool_uses_title(self):
        action = build_action_from_tool_calls(_tc("scroll_down", {}), _Shot())
        assert action["action"] == "Scroll_Down"

    def test_screenshot_none_skips_coords(self):
        action = build_action_from_tool_calls(_tc("click", {"pos": [500, 250]}), None)
        assert action["action"] == "Tap"
        assert "element" not in action

    def test_missing_comma_args_repaired(self):
        """LLM 坐标数组缺逗号（真实线上案例）：轻量修复后正常构建 action。"""
        raw_args = '{"pos": [250 83], "log": "重新点击搜索框", "target_text": "花开锦绣"}'
        tool_calls = [{"id": "1", "type": "function", "function": {"name": "click", "arguments": raw_args}}]
        action = build_action_from_tool_calls(tool_calls, _Shot())
        assert action["action"] == "Tap"
        assert action["element"] == [250, 166]
        assert action["log"] == "重新点击搜索框"

    def test_unparseable_args_returns_unknown_without_raise(self):
        """arguments 不可解析时返回默认 action，不抛异常中断单步。"""
        tool_calls = [{"id": "1", "type": "function", "function": {"name": "click", "arguments": "{"}}]
        action = build_action_from_tool_calls(tool_calls, _Shot())
        assert action == {"_metadata": "do", "action": "Unknown"}
