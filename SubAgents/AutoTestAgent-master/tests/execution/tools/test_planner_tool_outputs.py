"""Planner 侧设备操作类工具统一产出格式测试。"""

import json
from unittest.mock import MagicMock, patch

import pytest

from AutoTest.driver.hdc import APP_PACKAGES
from AutoTest.execution.tools.mcp_tools import (
    _clear_app,
    _get_package_name,
    _go_back,
    _go_back_twice,
    _go_home,
    _start_app,
    _start_deeplink,
    _stop_app,
    _wait,
)
from AutoTest.execution.tools.mcp_tools.tool_output import parse_tool_output


def _mock_driver() -> MagicMock:
    return MagicMock()


class TestSuccessOutputs:
    """成功路径：输出可被 parse_tool_output 解析且 success=True。"""

    @pytest.mark.parametrize(
        ("func", "args", "action"),
        [
            (_clear_app, ("设置",), "clear_app"),
            (_go_back, (), "go_back"),
            (_go_back_twice, (), "go_back_twice"),
            (_go_home, (), "go_home"),
            (_stop_app, ("设置",), "stop_app"),
        ],
    )
    def test_unified_success_output(self, func, args, action):
        with patch("AutoTest.execution.tools.mcp_tools.get_driver", return_value=_mock_driver()):
            output = func(*args)
        payload = parse_tool_output(output)
        assert payload is not None
        assert payload["success"] is True
        assert payload["action"] == action

    def test_stop_app_keeps_finish_guidance(self):
        with patch("AutoTest.execution.tools.mcp_tools.get_driver", return_value=_mock_driver()):
            output = _stop_app("设置")
        payload = parse_tool_output(output)
        assert "Task Finished" in payload["message"]
        assert "final result" in payload["message"]

    def test_wait_output_contains_seconds(self):
        payload = parse_tool_output(_wait(0))
        assert payload is not None
        assert payload["success"] is True
        assert payload["action"] == "wait"
        assert payload["seconds"] == 0


class TestStartApp:
    def _known_app(self) -> str:
        return next(iter(APP_PACKAGES))

    def test_success_branch(self):
        app = self._known_app()
        with (
            patch("AutoTest.execution.tools.mcp_tools.get_driver", return_value=_mock_driver()),
            patch("AutoTest.driver.hdc.get_current_app", return_value=app),
        ):
            output = _start_app(app)
        payload = parse_tool_output(output)
        assert payload is not None
        assert payload["success"] is True
        assert "successfully" in payload["message"]

    def test_timeout_branch_marks_failure(self):
        # time 侧返回 [0, 100]：起始 0，首次循环判定即超时退出
        fake_time = MagicMock()
        fake_time.time.side_effect = [0, 100]
        with (
            patch("AutoTest.execution.tools.mcp_tools.get_driver", return_value=_mock_driver()),
            patch("AutoTest.execution.tools.mcp_tools.time", fake_time),
        ):
            output = _start_app("不存在的应用")
        payload = parse_tool_output(output)
        assert payload is not None
        assert payload["success"] is False
        assert "failed" in payload["error"]


class TestStartDeeplink:
    def test_success_branch(self):
        driver = _mock_driver()
        driver.shell.return_value = "start ability successfully"
        with patch("AutoTest.execution.tools.mcp_tools.get_driver", return_value=driver):
            output = _start_deeplink("hwalarms://main")
        payload = parse_tool_output(output)
        assert payload is not None
        assert payload["success"] is True
        assert payload["action"] == "start_deeplink"
        assert payload["output"] == "start ability successfully"
        driver.shell.assert_called_once_with("aa start -U hwalarms://main")

    def test_shell_exception_marks_failure(self):
        driver = _mock_driver()
        driver.shell.side_effect = RuntimeError("device disconnected")
        with patch("AutoTest.execution.tools.mcp_tools.get_driver", return_value=driver):
            output = _start_deeplink("hwalarms://main")
        payload = parse_tool_output(output)
        assert payload is not None
        assert payload["success"] is False
        assert "device disconnected" in payload["error"]

    @pytest.mark.parametrize("empty_link", ["", "   "])
    def test_empty_link_marks_failure(self, empty_link):
        payload = parse_tool_output(_start_deeplink(empty_link))
        assert payload is not None
        assert payload["success"] is False
        assert "deep_link" in payload["error"]


class TestGetPackageName:
    def test_returns_json_string_with_packages(self):
        output = _get_package_name()
        assert isinstance(output, str)
        payload = parse_tool_output(output)
        assert payload is not None
        assert payload["success"] is True
        assert payload["packages"] == APP_PACKAGES


class TestExemptToolsUntouched:
    def test_execute_output_keeps_own_contract(self):
        # execute 的自有契约字段（result/steps/history）不因本改造变化（豁免）
        result = json.dumps({"result": "done", "steps": 3, "success": True, "history": ["h"]}, ensure_ascii=False)
        payload = parse_tool_output(result)
        assert payload is not None
        assert "result" in payload and "steps" in payload
