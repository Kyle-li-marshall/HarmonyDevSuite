"""memory.tool_player 回放跳过（SKIP_REPLAY_TOOLS）测试。"""

from AutoTest.common.runtime import runtime as agent_registry
from AutoTest.execution.memory.tool_player import ToolPlayer
from AutoTest.execution.memory.tool_recorder import RecordingSession


class _BoomDevice:
    """任何设备调用都视为不应发生：被跳过的工具不得触碰设备。"""

    def get_screenshot(self, *args, **kwargs):
        raise AssertionError("skipped tool must not touch device")


def _rec(tool_name: str, order: int) -> dict:
    return {
        "order": order,
        "tool_name": tool_name,
        "arguments": {},
        "result": "ok",
        "timestamp": "2026-01-01T00:00:00",
        "click_caches": None,
    }


def _player(recordings: list[dict]) -> ToolPlayer:
    player = ToolPlayer(device=_BoomDevice())
    player._current_session = RecordingSession(
        task="t",
        task_hash="h",
        total_calls=len(recordings),
        recordings=recordings,
        created_at="2026-01-01T00:00:00",
    )
    return player


class TestSkipReplayTools:
    def test_summary_in_skip_set(self):
        assert "summary" in ToolPlayer.SKIP_REPLAY_TOOLS

    async def test_summary_steps_skipped_without_execution(self):
        player = _player([_rec("summary", 1), _rec("summary", 2)])

        result = await player.play_async()

        assert result["success"] is True
        assert result["total_calls"] == 0
        assert result["results"] == []
        assert player._current_recordings == []
        assert player._step_count == 0


class TestReplayClickCacheBoundary:
    async def test_each_step_starts_without_stale_click_caches(self, monkeypatch):
        """上一步回放 fallback 写入的全局缓存，不得泄漏到下一个外层步骤。"""
        agent_registry.clear_last_click_cache()
        agent_registry.set_last_click_caches({"action": "click", "xpath": "//old"})
        snapshots = []

        async def _fake_execute(tool_name, arguments, click_caches=None):
            snapshots.append(agent_registry.get_last_click_caches())
            # 模拟本步骤 fallback 执行器写入的点击缓存
            agent_registry.set_last_click_caches({"action": "click", "xpath": f"//{tool_name}"})
            return '{"success": true}'

        player = _player([_rec("wait", 1), _rec("wait", 2)])
        monkeypatch.setattr(player, "_execute_tool_async", _fake_execute)

        await player.play_async()

        assert snapshots == [[], []]

        agent_registry.clear_last_click_cache()


class _Point:
    """模拟 hypium 控件中心点对象（X/Y 属性）。"""

    def __init__(self, x: int, y: int):
        self.X, self.Y = x, y


class _FakeComponent:
    def __init__(self, cx: int, cy: int):
        self._center = _Point(cx, cy)

    def getBoundsCenter(self) -> _Point:  # noqa: N802 与 hypium 控件 API 驼峰命名保持一致
        return self._center


class _FakeHypiumDriver:
    """模拟 hypium UiDriver 查找语义。

    find_component 第二个参数是 scroll_target：传入 0 等非 None 值时，
    hypium 会对其调用 scrollSearch 并抛 AttributeError（即本次修复的 bug）。
    """

    def __init__(self, all_components=None, single_component=None):
        self._all = all_components
        self._single = single_component
        self.all_calls: list[tuple] = []
        self.single_calls: list[tuple] = []

    def find_all_components(self, target, index=None):
        self.all_calls.append((target, index))
        return list(self._all) if self._all is not None else None

    def find_component(self, target, scroll_target=None):
        self.single_calls.append((target, scroll_target))
        if scroll_target is not None:
            raise AttributeError(f"'{type(scroll_target).__name__}' object has no attribute 'scrollSearch'")
        return self._single


class TestFindBestComponentByXpath:
    def test_multiple_candidates_select_nearest_without_index_arg(self):
        comp_a = _FakeComponent(100, 100)
        comp_b = _FakeComponent(900, 900)
        driver = _FakeHypiumDriver(all_components=[comp_a, comp_b])
        player = ToolPlayer(device=_BoomDevice())

        found = player._find_best_component_by_xpath(driver, "//Text[@text='x']", bounds="[880,880][920,920]")

        assert found is comp_b
        # find_all_components 不传 index 才能拿到全部候选（传 0 会退化为单查找）
        assert driver.all_calls[0][1] is None
        # 已命中候选，不应再走单组件查找
        assert driver.single_calls == []

    def test_fallback_find_component_without_scroll_target(self):
        comp = _FakeComponent(960, 2645)
        driver = _FakeHypiumDriver(single_component=comp)
        player = ToolPlayer(device=_BoomDevice())

        found = player._find_best_component_by_xpath(driver, "//Text[@text='删除(1)']")

        assert found is comp
        # 回归保护：旧实现调用 find_component(locator, 0)，0 被 hypium 当作
        # scroll_target，触发 'int' object has no attribute 'scrollSearch'
        assert driver.single_calls[0][1] is None
