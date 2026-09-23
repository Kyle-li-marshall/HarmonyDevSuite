"""memory.popup_handler 首次验证截图与弹窗坐标计算测试。"""

from types import SimpleNamespace

from AutoTest.execution.memory.popup_handler import ensure_first_verify_screenshot


def _player(step_content=None, report_generator=None):
    return SimpleNamespace(
        _current_index=0,
        report_generator=report_generator or SimpleNamespace(step_content=step_content or []),
    )


def _screenshot(path="s.png"):
    return SimpleNamespace(screenshot_path=path)


class TestEnsureFirstVerifyScreenshot:
    def test_attaches_screenshot_to_first_step(self):
        step = SimpleNamespace(screenshot_path="", step_type="", timestamp=0)
        player = _player(step_content=[step])
        ensure_first_verify_screenshot(player, "verify", _screenshot())
        assert step.screenshot_path == "s.png"
        assert step.step_type == "task"
        assert step.timestamp > 0

    def test_non_verify_tool_ignored(self):
        step = SimpleNamespace(screenshot_path="")
        player = _player(step_content=[step])
        ensure_first_verify_screenshot(player, "execute", _screenshot())
        assert step.screenshot_path == ""

    def test_not_first_index_ignored(self):
        step = SimpleNamespace(screenshot_path="")
        player = _player(step_content=[step])
        player._current_index = 1
        ensure_first_verify_screenshot(player, "verify", _screenshot())
        assert step.screenshot_path == ""

    def test_no_report_generator_ignored(self):
        player = SimpleNamespace(_current_index=0, report_generator=None)
        ensure_first_verify_screenshot(player, "verify", _screenshot())

    def test_no_screenshot_ignored(self):
        step = SimpleNamespace(screenshot_path="")
        player = _player(step_content=[step])
        ensure_first_verify_screenshot(player, "verify", None)
        assert step.screenshot_path == ""

    def test_already_has_screenshot_skipped(self):
        step = SimpleNamespace(screenshot_path="existing.png", step_type="task", timestamp=1)
        player = _player(step_content=[step])
        ensure_first_verify_screenshot(player, "verify", _screenshot())
        assert step.screenshot_path == "existing.png"
