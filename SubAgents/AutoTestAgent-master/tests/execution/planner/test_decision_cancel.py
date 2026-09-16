"""decision() 用例级取消令牌接线测试。

Monkeypatch Runner.run / create_planner_agent / 会话与依赖，不触网；
覆盖超时 cancel、异常 cancel、正常完成不 cancel 三条路径。
"""

import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from AutoTest.common.cancel_token import current_cancel_token
from AutoTest.execution.planner import decision as decision_module
from AutoTest.execution.planner.decision import decision


def _config(task_timeout: float) -> SimpleNamespace:
    return SimpleNamespace(
        decision_model_name="mock-decision",
        max_steps=5,
        task_timeout=task_timeout,
    )


@pytest.fixture()
def planner_env(monkeypatch):
    """打桩 planner 创建、会话、hooks 与录制器，捕获本次用例的取消令牌。"""
    report = MagicMock()
    device = MagicMock()

    async def _get_items():
        return []

    session = MagicMock()
    session.get_items = _get_items

    monkeypatch.setattr(decision_module, "create_planner_agent", lambda *a, **kw: object())
    monkeypatch.setattr(decision_module, "CompressedSession", lambda **kw: session)
    monkeypatch.setattr(decision_module, "DecisionHooks", lambda *a, **kw: MagicMock())
    monkeypatch.setattr(
        decision_module, "ToolRecorder", lambda *a, **kw: MagicMock(**{"save_to_file.return_value": "x.json"})
    )

    token_holder = decision_module.CancelToken()
    monkeypatch.setattr(decision_module, "CancelToken", lambda: token_holder)
    return report, device, token_holder


class TestDecisionCancel:
    async def test_timeout_cancels_token(self, planner_env, monkeypatch):
        """Runner.run 挂起至超时：返回超时结论，令牌被 cancel。"""
        report, device, token = planner_env

        async def hang_run(*args, **kwargs):
            await asyncio.Event().wait()

        monkeypatch.setattr(decision_module.Runner, "run", staticmethod(hang_run))

        result = await decision("任务", _config(task_timeout=0.1), report, device)

        assert "任务执行超时" in result
        assert token.cancelled is True
        assert "超时" in token.reason

    async def test_exception_cancels_token(self, planner_env, monkeypatch):
        """Runner.run 抛普通异常：令牌同样被 cancel（防遗留 in-flight 线程）。"""
        report, device, token = planner_env

        async def broken_run(*args, **kwargs):
            raise RuntimeError("模型连接失败")

        monkeypatch.setattr(decision_module.Runner, "run", staticmethod(broken_run))

        result = await decision("任务", _config(task_timeout=5), report, device)

        assert "模型连接失败" in result
        assert token.cancelled is True
        assert "任务异常终止" in token.reason

    async def test_normal_completion_not_cancelled(self, planner_env, monkeypatch):
        """Runner.run 正常完成：令牌不被 cancel。"""
        report, device, token = planner_env

        async def ok_run(*args, **kwargs):
            return SimpleNamespace(final_output="任务结果: 通过")

        monkeypatch.setattr(decision_module.Runner, "run", staticmethod(ok_run))

        result = await decision("任务", _config(task_timeout=5), report, device)

        assert result == "任务结果: 通过"
        assert token.cancelled is False

    async def test_token_visible_inside_runner(self, planner_env, monkeypatch):
        """cancel_scope 内 Runner.run 可通过 current_cancel_token() 拿到同一令牌。"""
        report, device, token = planner_env
        seen = {}

        async def spy_run(*args, **kwargs):
            seen["token"] = current_cancel_token()
            return SimpleNamespace(final_output="任务结果: 通过")

        monkeypatch.setattr(decision_module.Runner, "run", staticmethod(spy_run))

        await decision("任务", _config(task_timeout=5), report, device)

        assert seen["token"] is token
