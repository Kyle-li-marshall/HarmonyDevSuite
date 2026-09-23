"""memory.tool_executor delegate_skill 多步缓存回放测试。"""

from datetime import datetime
import json

import pytest

from AutoTest.execution.memory import tool_executor
from AutoTest.execution.memory.tool_executor import execute_tool_async


class _StubScreenshot:
    width = 1216
    height = 2688


class _StubDevice:
    def get_screenshot(self, *args, **kwargs):
        return _StubScreenshot()


class _StubPlayer:
    """回放所需的最小 player 桩：截图/报告均为空实现。"""

    def __init__(self):
        self.device = _StubDevice()
        self.report_generator = None
        self._current_index = 0
        self._current_screenshot = None

    def _ensure_first_verify_screenshot(self, tool_name, screenshot):
        pass


def _script_cache(**overrides) -> dict:
    cache = {
        "action": "run_skill_script",
        "skill_name": "video",
        "script_name": "swipe_video_progress_bar.py",
        "args": "10 20 30 40",
        "timeout": 60,
        "use_xpath": False,
    }
    cache.update(overrides)
    return cache


@pytest.fixture()
def script_calls(monkeypatch):
    """mock 脚本执行实现：记录参数并返回成功结果。"""
    calls: list[tuple] = []

    async def _fake_impl(skill_name, script_name, args, timeout):
        calls.append((skill_name, script_name, args, timeout))
        return json.dumps({"success": True, "output": "script done"}, ensure_ascii=False)

    from AutoTest.execution.executors.skill_sub_agent import script_runner

    monkeypatch.setattr(script_runner, "run_skill_script_impl", _fake_impl)
    return calls


class TestExecuteSkillMultiStepReplay:
    async def test_single_script_step_replayed_directly(self, script_calls):
        player = _StubPlayer()
        caches = [_script_cache()]

        result = await execute_tool_async(
            player, "delegate_skill", {"skill_name": "video", "task": "拖动进度条"}, caches
        )

        assert script_calls == [("video", "swipe_video_progress_bar.py", "10 20 30 40", 60)]
        data = json.loads(result)
        assert data["success"] is True
        assert data["replan_required"] is False
        assert data["completed"] == 1

    async def test_script_failure_appends_error_for_failure_detection(self, monkeypatch):
        from AutoTest.execution.executors.skill_sub_agent import script_runner

        async def _failing_impl(skill_name, script_name, args, timeout):
            return json.dumps({"success": False, "output": "exit code 1"}, ensure_ascii=False)

        monkeypatch.setattr(script_runner, "run_skill_script_impl", _failing_impl)
        player = _StubPlayer()
        caches = [_script_cache()]

        result = await execute_tool_async(player, "delegate_skill", {"skill_name": "video", "task": "t"}, caches)

        # 失败结果补充 error/replan_required 语义，命中子步骤失败判定与 replan 汇总
        data = json.loads(result)
        assert data["success"] is False
        assert data["replan_required"] is True
        assert data["failure_reason"] == "exit code 1"
        assert data["failed_step"] == "run_skill_script: swipe_video_progress_bar.py"

    async def test_progress_bar_marked_step_skipped(self, script_calls, monkeypatch):
        """被进度条坐标获取替代的 UI 子步骤应跳过，不进入 executor 回放。"""
        executor_calls: list[dict] = []

        async def _fake_via_executor(player, sub_cache, arguments, screenshot, is_single_step=False):
            executor_calls.append(dict(sub_cache))
            return json.dumps({"action": "ok"}, ensure_ascii=False)

        async def _fake_sleep(seconds):
            pass

        monkeypatch.setattr(tool_executor, "_replay_step_via_executor", _fake_via_executor)
        monkeypatch.setattr(tool_executor.asyncio, "sleep", _fake_sleep)
        player = _StubPlayer()
        caches = [
            {"action": "click", "_progress_bar_capture_handled": True, "log": "点击视频画面唤起进度条"},
            _script_cache(),
        ]

        result = await execute_tool_async(player, "delegate_skill", {"skill_name": "video", "task": "t"}, caches)

        assert executor_calls == []
        assert len(script_calls) == 1
        data = json.loads(result)
        assert data["completed"] == 2
        history = data["history"]
        assert history[0].startswith('{"action": "skip"')

    async def test_wait_5s_when_script_follows_ui_action(self, script_calls, monkeypatch):
        """run_skill_script 紧跟 UI 操作子步骤时应等待 5 秒（模拟时效性控件消失）。"""
        sleeps: list[float] = []

        async def _fake_sleep(seconds):
            sleeps.append(seconds)

        monkeypatch.setattr(tool_executor.asyncio, "sleep", _fake_sleep)

        async def _fake_via_executor(player, sub_cache, arguments, screenshot, is_single_step=False):
            return json.dumps({"action": "ok"}, ensure_ascii=False)

        monkeypatch.setattr(tool_executor, "_replay_step_via_executor", _fake_via_executor)
        player = _StubPlayer()
        caches = [
            {"action": "click", "use_xpath": False, "log": "点击播放按钮"},
            _script_cache(),
        ]

        await execute_tool_async(player, "delegate_skill", {"skill_name": "video", "task": "t"}, caches)

        assert sleeps == [5]

    async def test_no_wait_when_script_is_first_step(self, script_calls, monkeypatch):
        sleeps: list[float] = []

        async def _fake_sleep(seconds):
            sleeps.append(seconds)

        monkeypatch.setattr(tool_executor.asyncio, "sleep", _fake_sleep)
        player = _StubPlayer()
        caches = [_script_cache()]

        await execute_tool_async(player, "delegate_skill", {"skill_name": "video", "task": "t"}, caches)

        assert sleeps == []


class _RecordingReportGenerator:
    """记录 do_start/do_end 调用顺序的报告桩。"""

    def __init__(self):
        self.calls: list[str] = []

    def execute_agent_do_start(self, **kwargs):
        self.calls.append("do_start")

    def execute_agent_do_end(self, **kwargs):
        self.calls.append("do_end")


class _ReportPlayer:
    """report_action 所需最小 player 桩：ACTION_MAP 取真实 ToolPlayer 的 UI 子集。"""

    ACTION_MAP = {
        "click": "Tap",
        "double_click": "Double Tap",
        "long_click": "Long Press",
        "drag": "Drag",
        "swipe": "Swipe",
        "pinch_in": "Pinch In",
        "pinch_out": "Pinch Out",
        "input_text": "Type",
        "clear_text": "Clear Text",
    }

    def __init__(self):
        self.device = _StubDevice()
        self.report_generator = _RecordingReportGenerator()
        self._current_index = 0


class TestReportActionSettleWait:
    """UI 动作上报的 post 截图前稳定等待（防旧页面挂上时间线导致 verify 误判）。"""

    def _report(self, action_name: str, monkeypatch) -> tuple[list[float], _ReportPlayer]:
        sleeps: list[float] = []
        monkeypatch.setattr(tool_executor.time, "sleep", lambda s: sleeps.append(s))
        player = _ReportPlayer()
        tool_executor.report_action(player, {"action": action_name, "log": "步骤"}, _StubScreenshot(), datetime.now())
        return sleeps, player

    def test_mapped_ui_action_waits_before_post_screenshot(self, monkeypatch):
        """ACTION_MAP 映射后的 UI 动作名（Tap 等）取证前应等待页面稳定。"""
        sleeps, player = self._report("Tap", monkeypatch)

        assert sleeps == [tool_executor._POST_ACTION_SETTLE_SECONDS]
        assert player.report_generator.calls == ["do_start", "do_end"]

    def test_raw_ui_tool_name_waits(self, monkeypatch):
        """raw 工具名（click 等，通用分支直报场景）同样命中等待。"""
        sleeps, _ = self._report("click", monkeypatch)

        assert sleeps == [tool_executor._POST_ACTION_SETTLE_SECONDS]

    def test_non_ui_action_skips_wait(self, monkeypatch):
        """非 UI 动作（run_skill_script/verify 等）取证前不等待。"""
        sleeps, player = self._report("run_skill_script", monkeypatch)

        assert sleeps == []
        assert player.report_generator.calls == ["do_start", "do_end"]


class _OrderReportGenerator:
    """按共享事件流记录 do_start/do_end 顺序的报告桩。"""

    def __init__(self, events: list[str]):
        self._events = events
        self.start_screenshots: list = []

    def execute_agent_do_start(self, **kwargs):
        self._events.append("do_start")
        self.start_screenshots.append(kwargs.get("screenshot"))

    def execute_agent_do_end(self, **kwargs):
        self._events.append("do_end")


class _FakeTool:
    """TOOL_REGISTRY 桩工具：记录调用顺序，可配置抛异常。"""

    def __init__(self, events: list[str], raise_error: bool = False):
        self._events = events
        self._raise_error = raise_error

    async def on_invoke_tool(self, ctx, args_json):
        self._events.append("invoke")
        if self._raise_error:
            raise RuntimeError("verify boom")
        return '{"result": true}'


class _VerifyPlayer:
    """execute_tool_async 通用分支所需最小 player 桩。"""

    def __init__(self, report_generator):
        self.device = _StubDevice()
        self.report_generator = report_generator
        self._current_index = 0
        self._current_screenshot = None

    def _ensure_first_verify_screenshot(self, tool_name, screenshot):
        pass


class TestVerifyEarlyReport:
    """verify 工具 do_start 提前上报：时间线包含 verify 开始时的最新截图。"""

    async def test_do_start_reported_before_invocation(self, monkeypatch):
        """do_start 先于 on_invoke_tool，do_end 在工具返回后闭合。"""
        events: list[str] = []
        report = _OrderReportGenerator(events)
        monkeypatch.setattr(tool_executor, "TOOL_REGISTRY", {"verify": _FakeTool(events)})
        monkeypatch.setattr(tool_executor.time, "sleep", lambda s: events.append(f"sleep({s})"))

        result = await execute_tool_async(_VerifyPlayer(report), "verify", {"description": "d"})

        assert result == '{"result": true}'
        assert events == ["do_start", "invoke", "sleep(3)", "do_end"]

    async def test_do_start_screenshot_is_fresh_one(self, monkeypatch):
        """do_start 挂载的截图必须是 verify 步开始时新抓的（非历史旧图）。"""
        events: list[str] = []
        report = _OrderReportGenerator(events)
        monkeypatch.setattr(tool_executor, "TOOL_REGISTRY", {"verify": _FakeTool(events)})
        monkeypatch.setattr(tool_executor.time, "sleep", lambda s: None)

        player = _VerifyPlayer(report)
        await execute_tool_async(player, "verify", {"description": "d"})

        # execute_tool_async 步初抓的截图即 do_start 挂载的截图，且已存入 player
        assert report.start_screenshots == [player._current_screenshot]

    async def test_invocation_exception_still_closes_do_steps(self, monkeypatch):
        """verify 工具抛异常时 do_end 仍被调用（finally 闭合），结果为 error JSON。"""
        events: list[str] = []
        report = _OrderReportGenerator(events)
        monkeypatch.setattr(tool_executor, "TOOL_REGISTRY", {"verify": _FakeTool(events, raise_error=True)})
        monkeypatch.setattr(tool_executor.time, "sleep", lambda s: events.append(f"sleep({s})"))

        result = await execute_tool_async(_VerifyPlayer(report), "verify", {"description": "d"})

        assert "verify boom" in result
        assert events == ["do_start", "invoke", "sleep(3)", "do_end"]

    async def test_non_verify_tool_reports_after_invocation(self, monkeypatch):
        """非 verify 工具保持旧路径：先调用后上报。"""
        events: list[str] = []
        report = _OrderReportGenerator(events)
        monkeypatch.setattr(tool_executor, "TOOL_REGISTRY", {"wait": _FakeTool(events)})
        monkeypatch.setattr(tool_executor.time, "sleep", lambda s: events.append(f"sleep({s})"))

        result = await execute_tool_async(_VerifyPlayer(report), "wait", {"seconds": 1})

        assert result == '{"result": true}'
        assert events == ["invoke", "sleep(3)", "do_start", "do_end"]
