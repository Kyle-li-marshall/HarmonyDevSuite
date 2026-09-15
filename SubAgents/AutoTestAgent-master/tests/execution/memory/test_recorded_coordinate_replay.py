"""录制坐标直放与回放分派测试。"""

import json

from AutoTest.execution.memory import tool_executor
from AutoTest.execution.memory.recorded_coordinate_replay import replay_step_by_recorded_coordinates


class _Screenshot:
    width = 1000
    height = 2000


class _RecordingReportGenerator:
    def __init__(self):
        self.calls: list[str] = []

    def execute_agent_do_start(self, **kwargs):
        self.calls.append("do_start")

    def execute_agent_do_end(self, **kwargs):
        self.calls.append("do_end")


class _Player:
    ACTION_MAP = {
        "click": "Tap",
        "double_click": "Double Tap",
        "long_click": "Long Press",
        "drag": "Drag",
        "swipe": "Swipe",
        "pinch_in": "Pinch In",
        "pinch_out": "Pinch Out",
    }

    def __init__(self, mcp_success: bool = True):
        self.device = self
        self.report_generator = _RecordingReportGenerator()
        self._current_index = 0
        self._current_screenshot = None
        self.mcp_calls: list[tuple[str, dict]] = []
        self._mcp_success = mcp_success

    def get_screenshot(self, *args, **kwargs):
        return _Screenshot()

    def _ensure_first_verify_screenshot(self, tool_name, screenshot):
        pass

    def _call_mcp_tool(self, tool_name: str, args: dict):
        self.mcp_calls.append((tool_name, args))
        return "OK" if self._mcp_success else None


class TestRecordedCoordinateReplay:
    def test_click_uses_recorded_pixel_coordinates(self):
        player = _Player()
        cache = {"action": "click", "use_xpath": False, "click_x": 250, "click_y": 500}

        outcome = replay_step_by_recorded_coordinates(player, cache, _Screenshot(), {"message": "打开视频"})

        assert player.mcp_calls == [("click", {"pos": [250, 250]})]
        assert outcome.action == {"_metadata": "do", "action": "Tap", "log": "打开视频", "element": [250, 500]}
        assert json.loads(outcome.result)["replay_mode"] == "recorded_coordinates"

    def test_swipe_uses_recorded_start_and_end_coordinates(self):
        player = _Player()
        cache = {
            "action": "swipe",
            "use_xpath": False,
            "click_x": 100,
            "click_y": 200,
            "click_x_end": 300,
            "click_y_end": 600,
        }

        outcome = replay_step_by_recorded_coordinates(player, cache, _Screenshot(), {})

        assert player.mcp_calls == [("swipe", {"start": [100, 100], "end": [300, 300]})]
        assert outcome.action["start"] == [100, 200]
        assert outcome.action["end"] == [300, 600]

    def test_pinch_uses_recorded_rect(self):
        player = _Player()
        cache = {
            "action": "pinch_in",
            "use_xpath": False,
            "rect": {"left": 100, "top": 200, "right": 300, "bottom": 600},
        }

        outcome = replay_step_by_recorded_coordinates(player, cache, _Screenshot(), {})

        assert player.mcp_calls == [
            (
                "pinch_in",
                {"left": 100, "top": 100, "right": 300, "bottom": 300, "scale": 0.4, "direction": "diagonal"},
            )
        ]
        assert outcome.action["rect"] == [100, 200, 300, 600]

    def test_missing_coordinates_are_not_replayed(self):
        player = _Player()
        cache = {"action": "click", "use_xpath": False, "log": "点击播放"}

        assert replay_step_by_recorded_coordinates(player, cache, _Screenshot(), {}) is None
        assert player.mcp_calls == []

    def test_xpath_cache_is_not_redirected_to_coordinate_replay(self):
        player = _Player()
        cache = {"action": "click", "use_xpath": True, "click_x": 250, "click_y": 500}

        assert replay_step_by_recorded_coordinates(player, cache, _Screenshot(), {}) is None
        assert player.mcp_calls == []


class TestExecuteToolCoordinateReplay:
    def _patch_executor(self, monkeypatch, calls: list[dict]):
        async def fake_executor(player, sub_cache, arguments, screenshot, is_single_step=False):
            calls.append(dict(sub_cache))
            return json.dumps({"action": "executor", "message": "ok"}, ensure_ascii=False)

        monkeypatch.setattr(tool_executor, "_replay_step_via_executor", fake_executor)

    async def test_multi_step_false_click_bypasses_executor(self, monkeypatch):
        sleeps: list[float] = []
        executor_calls: list[dict] = []
        monkeypatch.setattr(tool_executor.time, "sleep", lambda seconds: sleeps.append(seconds))
        self._patch_executor(monkeypatch, executor_calls)
        player = _Player()
        caches = [{"action": "click", "use_xpath": False, "click_x": 250, "click_y": 500}]

        result = await tool_executor.execute_tool_async(player, "execute", {"message": "点击按钮"}, caches)

        assert player.mcp_calls == [("click", {"pos": [250, 250]})]
        assert executor_calls == []
        assert player.report_generator.calls == ["do_start", "do_end"]
        assert sleeps == [tool_executor._POST_ACTION_SETTLE_SECONDS]
        assert json.loads(json.loads(result)["history"][0])["replay_mode"] == "recorded_coordinates"

    async def test_false_swipe_bypasses_executor(self, monkeypatch):
        executor_calls: list[dict] = []
        monkeypatch.setattr(tool_executor.time, "sleep", lambda seconds: None)
        self._patch_executor(monkeypatch, executor_calls)
        player = _Player()
        caches = [
            {
                "action": "swipe",
                "use_xpath": False,
                "click_x": 100,
                "click_y": 200,
                "click_x_end": 300,
                "click_y_end": 600,
            }
        ]

        await tool_executor.execute_tool_async(player, "execute", {}, caches)

        assert player.mcp_calls == [("swipe", {"start": [100, 100], "end": [300, 300]})]
        assert executor_calls == []

    async def test_missing_coordinates_fallback_to_executor(self, monkeypatch):
        executor_calls: list[dict] = []
        monkeypatch.setattr(tool_executor.time, "sleep", lambda seconds: None)
        self._patch_executor(monkeypatch, executor_calls)
        player = _Player()
        caches = [{"action": "click", "use_xpath": False, "log": "点击播放"}]

        result = await tool_executor.execute_tool_async(player, "execute", {}, caches)

        assert player.mcp_calls == []
        assert len(executor_calls) == 1
        assert json.loads(json.loads(result)["history"][0])["action"] == "executor"

    async def test_mcp_failure_fallback_to_executor(self, monkeypatch):
        executor_calls: list[dict] = []
        monkeypatch.setattr(tool_executor.time, "sleep", lambda seconds: None)
        self._patch_executor(monkeypatch, executor_calls)
        player = _Player(mcp_success=False)
        caches = [{"action": "click", "use_xpath": False, "click_x": 250, "click_y": 500}]

        result = await tool_executor.execute_tool_async(player, "execute", {}, caches)

        assert len(player.mcp_calls) == 1
        assert len(executor_calls) == 1
        assert json.loads(json.loads(result)["history"][0])["action"] == "executor"

    async def test_single_step_false_click_bypasses_generic_tool(self, monkeypatch):
        sleeps: list[float] = []
        monkeypatch.setattr(tool_executor.time, "sleep", lambda seconds: sleeps.append(seconds))
        monkeypatch.setattr(tool_executor, "TOOL_REGISTRY", {})
        player = _Player()
        caches = [{"action": "click", "use_xpath": False, "click_x": 250, "click_y": 500}]

        result = await tool_executor.execute_tool_async(player, "click", {"message": "点击按钮"}, caches)

        assert player.mcp_calls == [("click", {"pos": [250, 250]})]
        assert player.report_generator.calls == ["do_start", "do_end"]
        assert sleeps == [tool_executor._POST_ACTION_SETTLE_SECONDS]
        assert json.loads(result)["replay_mode"] == "recorded_coordinates"
