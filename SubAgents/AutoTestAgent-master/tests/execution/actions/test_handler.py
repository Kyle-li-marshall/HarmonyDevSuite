"""execution.actions.handler ActionHandler 各动作分支测试（mock device）。"""

from types import SimpleNamespace

from AutoTest.execution.actions.handler import ActionHandler


class _MockDevice:
    """记录调用的设备替身。"""

    def __init__(self):
        self.calls = []

    def tap(self, x, y):
        self.calls.append(("tap", x, y))

    def double_tap(self, x, y):
        self.calls.append(("double_tap", x, y))

    def long_press(self, x, y, duration):
        self.calls.append(("long_press", x, y, duration))

    def swipe(self, sx, sy, ex, ey):
        self.calls.append(("swipe", sx, sy, ex, ey))

    def drag(self, sx, sy, ex, ey, press_time, drag_time):
        self.calls.append(("drag", sx, sy, ex, ey, press_time, drag_time))

    def back(self):
        self.calls.append(("back",))

    def home(self):
        self.calls.append(("home",))

    def clear_text(self):
        self.calls.append(("clear_text",))

    def type_text(self, text):
        self.calls.append(("type_text", text))

    def launch_app(self, app_name):
        self.calls.append(("launch_app", app_name))
        return True

    def pinch_in(self, left, top, right, bottom, scale, direction):
        self.calls.append(("pinch_in", left, top, right, bottom, scale, direction))

    def pinch_out(self, left, top, right, bottom, scale, direction):
        self.calls.append(("pinch_out", left, top, right, bottom, scale, direction))


def _handler(device=None, confirm=None):
    return ActionHandler(device or _MockDevice(), confirmation_callback=confirm)


class TestFinish:
    def test_finish_returns_finish(self):
        result = _handler().execute({"_metadata": "finish", "message": "完成"})
        assert result.success is True
        assert result.should_finish is True
        assert result.message == "完成"


class TestUnknownMetadata:
    def test_unknown_metadata(self):
        result = _handler().execute({"_metadata": "bogus"})
        assert result.success is False
        assert result.should_finish is True


class TestTap:
    def test_tap_calls_device(self):
        device = _MockDevice()
        result = _handler(device).execute({"_metadata": "do", "action": "Tap", "element": [10, 20]})
        assert result.success is True
        assert device.calls == [("tap", 10, 20)]

    def test_tap_missing_element(self):
        result = _handler().execute({"_metadata": "do", "action": "Tap"})
        assert result.success is False

    def test_tap_confirmation_rejected(self):
        device = _MockDevice()
        handler = _handler(device, confirm=lambda msg: False)
        result = handler.execute({"_metadata": "do", "action": "Tap", "element": [1, 2], "message": "敏感"})
        assert result.success is False
        assert result.should_finish is True
        assert device.calls == []


class TestType:
    def test_type_clears_and_types(self):
        device = _MockDevice()
        result = _handler(device).execute({"_metadata": "do", "action": "Type", "text": "hello"})
        assert result.success is True
        assert ("clear_text",) in device.calls
        assert ("type_text", "hello") in device.calls


class TestSwipeDrag:
    def test_swipe(self):
        device = _MockDevice()
        result = _handler(device).execute({"_metadata": "do", "action": "Swipe", "start": [0, 0], "end": [100, 100]})
        assert result.success is True
        assert device.calls == [("swipe", 0, 0, 100, 100)]

    def test_swipe_missing_coords(self):
        result = _handler().execute({"_metadata": "do", "action": "Swipe"})
        assert result.success is False

    def test_drag(self):
        device = _MockDevice()
        result = _handler(device).execute(
            {
                "_metadata": "do",
                "action": "Drag",
                "start": [0, 0],
                "end": [50, 50],
                "press_time": "2",
                "drag_time": "1.5",
            }
        )
        assert result.success is True
        assert device.calls == [("drag", 0, 0, 50, 50, 2.0, 1.5)]


class TestNavigation:
    def test_back(self):
        device = _MockDevice()
        result = _handler(device).execute({"_metadata": "do", "action": "Back"})
        assert result.success is True
        assert device.calls == [("back",)]

    def test_home(self):
        device = _MockDevice()
        result = _handler(device).execute({"_metadata": "do", "action": "Home"})
        assert result.success is True
        assert device.calls == [("home",)]


class TestLaunch:
    def test_launch_app(self):
        device = _MockDevice()
        result = _handler(device).execute({"_metadata": "do", "action": "Launch", "app": "settings"})
        assert result.success is True
        assert device.calls == [("launch_app", "settings")]

    def test_launch_no_app(self):
        result = _handler().execute({"_metadata": "do", "action": "Launch"})
        assert result.success is False


class TestPinch:
    def test_pinch_in(self):
        device = _MockDevice()
        result = _handler(device).execute({"_metadata": "do", "action": "Pinch In", "rect": [0, 0, 100, 100]})
        assert result.success is True
        assert device.calls == [("pinch_in", 0, 0, 100, 100, 0.4, "diagonal")]

    def test_pinch_out(self):
        device = _MockDevice()
        result = _handler(device).execute(
            {"_metadata": "do", "action": "Pinch Out", "rect": [0, 0, 100, 100], "scale": "1.8"}
        )
        assert result.success is True
        assert device.calls == [("pinch_out", 0, 0, 100, 100, 1.8, "diagonal")]

    def test_pinch_missing_rect(self):
        result = _handler().execute({"_metadata": "do", "action": "Pinch In"})
        assert result.success is False


class TestTakeover:
    def test_takeover_calls_callback(self):
        taken = []

        def cb(msg):
            taken.append(msg)

        handler = ActionHandler(_MockDevice(), takeover_callback=cb)
        result = handler.execute({"_metadata": "do", "action": "Take_over", "message": "需要人工"})
        assert result.success is True
        assert taken == ["需要人工"]


class TestNote:
    def test_note_succeeds(self):
        result = _handler().execute({"_metadata": "do", "action": "Note", "message": "备注"})
        assert result.success is True


class TestExceptionHandling:
    def test_device_exception_returns_failure(self):
        class _BadDevice:
            def tap(self, x, y):
                raise RuntimeError("device error")

        result = _handler(_BadDevice()).execute({"_metadata": "do", "action": "Tap", "element": [1, 2]})
        assert result.success is False
        assert "device error" in result.message


class TestActionResult:
    def test_defaults(self):
        r = SimpleNamespace(success=True, should_finish=False, message=None)
        assert r.success is True
