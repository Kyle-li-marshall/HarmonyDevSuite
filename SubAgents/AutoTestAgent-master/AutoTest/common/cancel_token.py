"""协作式取消令牌：用例超时/异常终止时，跨线程通知派生的子任务停止执行。

线程无法被强杀（``asyncio.to_thread`` 的工作线程），只能在检查点协作退出。
``CancelToken`` 借助 ContextVar 随 ``asyncio.to_thread`` 的 context 复制自动
传播到工作线程：决策层超时后 ``cancel()``，执行引擎在步骤/流式 chunk 检查点
抛出 :class:`TaskCancelledError` 快速结束。
"""

from contextlib import contextmanager
from contextvars import ContextVar
import threading


class TaskCancelledError(RuntimeError):
    """任务已被取消；调用方据此快速结束，不应触发重试。"""


class CancelToken:
    """线程安全的取消标记。"""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._reason = ""

    def cancel(self, reason: str = "") -> None:
        """标记取消；reason 记录取消原因供日志输出。"""
        self._reason = reason
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    @property
    def reason(self) -> str:
        return self._reason

    def raise_if_cancelled(self) -> None:
        """检查点调用：已取消时抛出 TaskCancelledError。"""
        if self._event.is_set():
            raise TaskCancelledError(self._reason or "任务已取消")


# 当前用例的取消令牌；asyncio 上下文内 set 后，经 to_thread 的 context 复制进工作线程
_current_token: ContextVar[CancelToken | None] = ContextVar("current_cancel_token", default=None)


def current_cancel_token() -> CancelToken | None:
    """获取当前上下文的取消令牌；未绑定用例（单测/回放等）时为 None。"""
    return _current_token.get()


@contextmanager
def cancel_scope(token: CancelToken | None = None):
    """绑定令牌到当前上下文，退出时复位；不传 token 时新建。

    决策层可先建 token 传入，使 except 分支能持有引用并在超时/异常时 cancel。
    """
    if token is None:
        token = CancelToken()
    reset = _current_token.set(token)
    try:
        yield token
    finally:
        _current_token.reset(reset)
