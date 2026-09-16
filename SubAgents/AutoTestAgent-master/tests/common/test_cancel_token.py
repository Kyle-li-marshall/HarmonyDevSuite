"""AutoTest.common.cancel_token 协作式取消令牌测试。"""

import asyncio

import pytest

from AutoTest.common.cancel_token import (
    CancelToken,
    TaskCancelledError,
    cancel_scope,
    current_cancel_token,
)


class TestCancelToken:
    def test_initial_state_not_cancelled(self):
        token = CancelToken()
        assert token.cancelled is False
        assert token.reason == ""

    def test_cancel_sets_flag_and_reason(self):
        token = CancelToken()
        token.cancel("任务执行超时")
        assert token.cancelled is True
        assert token.reason == "任务执行超时"

    def test_raise_if_cancelled_silent_when_active(self):
        token = CancelToken()
        token.raise_if_cancelled()  # 未取消时应静默通过

    def test_raise_if_cancelled_raises_after_cancel(self):
        token = CancelToken()
        token.cancel("超时")
        with pytest.raises(TaskCancelledError, match="超时"):
            token.raise_if_cancelled()

    def test_raise_if_cancelled_default_reason(self):
        token = CancelToken()
        token.cancel()
        with pytest.raises(TaskCancelledError, match="任务已取消"):
            token.raise_if_cancelled()


class TestCancelScope:
    def test_scope_binds_and_resets_token(self):
        assert current_cancel_token() is None
        with cancel_scope() as token:
            assert current_cancel_token() is token
        assert current_cancel_token() is None

    def test_nested_scope_isolated(self):
        with cancel_scope() as outer:
            with cancel_scope() as inner:
                assert current_cancel_token() is inner
            assert current_cancel_token() is outer

    @pytest.mark.asyncio
    async def test_token_propagates_into_to_thread(self):
        """asyncio.to_thread 复制 context：工作线程内可见同一令牌对象。"""
        with cancel_scope() as token:
            seen_in_thread = await asyncio.to_thread(current_cancel_token)
            assert seen_in_thread is token

    @pytest.mark.asyncio
    async def test_cancel_visible_in_thread(self):
        """线程持有同一 Event：主线程 cancel 后线程内立即可见。"""
        with cancel_scope() as token:

            def check_in_thread() -> bool:
                return token.cancelled

            assert await asyncio.to_thread(check_in_thread) is False
            token.cancel("超时终止")
            assert await asyncio.to_thread(check_in_thread) is True

    async def test_thread_captures_context_snapshot(self):
        """to_thread 捕获的是调用时的 context 快照：scope 退出后线程仍见旧令牌。"""

        def read_token():
            return current_cancel_token()

        with cancel_scope() as token:
            task = asyncio.create_task(asyncio.to_thread(read_token))
        # scope 已退出并复位，但线程启动于 scope 内，仍应看到快照中的令牌
        assert await task is token
        assert current_cancel_token() is None
