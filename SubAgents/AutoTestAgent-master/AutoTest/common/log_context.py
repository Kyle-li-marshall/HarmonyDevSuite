"""日志用例上下文：为每条日志注入当前用例名，解决跨用例输出误读问题。

残留工作线程（如被超时放弃的子代理）持有 context 快照，其迟到日志
仍携带旧用例名，可明确归属而非混入下一用例时间线。
"""

from contextlib import contextmanager
from contextvars import ContextVar
import logging

DEFAULT_CASE_NAME = "-"

# 当前用例名；经 asyncio.to_thread 的 context 复制传播到工作线程
_case_name: ContextVar[str] = ContextVar("case_name", default=DEFAULT_CASE_NAME)


def current_case_name() -> str:
    """获取当前上下文的用例名；未绑定（批量前/后处理）时为 '-'。"""
    return _case_name.get()


class CaseLogFilter(logging.Filter):
    """为日志记录注入 case 字段，供 formatter 的 %(case)s 使用。"""

    def filter(self, record: logging.LogRecord) -> bool:
        record.case = _case_name.get()
        return True


@contextmanager
def case_log_scope(name: str):
    """绑定用例名到当前上下文，退出时复位。"""
    reset = _case_name.set(name or DEFAULT_CASE_NAME)
    try:
        yield
    finally:
        _case_name.reset(reset)
