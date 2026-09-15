"""AutoTest.common.log_context 日志用例上下文测试。"""

import asyncio
import logging

from AutoTest.common.log_context import (
    DEFAULT_CASE_NAME,
    CaseLogFilter,
    case_log_scope,
    current_case_name,
)


def _make_record(msg: str = "hello") -> logging.LogRecord:
    return logging.LogRecord(
        name="test.logger", level=logging.INFO, pathname=__file__, lineno=1, msg=msg, args=(), exc_info=None
    )


class TestCurrentCaseName:
    def test_default_dash_outside_scope(self):
        assert current_case_name() == DEFAULT_CASE_NAME

    def test_scope_sets_and_resets(self):
        with case_log_scope("会员用券UI检查"):
            assert current_case_name() == "会员用券UI检查"
        assert current_case_name() == DEFAULT_CASE_NAME

    def test_empty_name_falls_back_to_default(self):
        with case_log_scope(""):
            assert current_case_name() == DEFAULT_CASE_NAME

    def test_nested_scope_restores_outer(self):
        with case_log_scope("外层用例"):
            with case_log_scope("内层用例"):
                assert current_case_name() == "内层用例"
            assert current_case_name() == "外层用例"


class TestCaseLogFilter:
    def test_filter_injects_case_into_record(self):
        record = _make_record()
        with case_log_scope("视频播放模式控制栏UI展示校验"):
            assert CaseLogFilter().filter(record) is True
        assert record.case == "视频播放模式控制栏UI展示校验"

    def test_filter_injects_default_outside_scope(self):
        record = _make_record()
        CaseLogFilter().filter(record)
        assert record.case == DEFAULT_CASE_NAME

    def test_thread_sees_snapshot_case_name(self):
        """工作线程持有 context 快照：scope 退出后仍携带旧用例名（迟到日志归属）。"""

        async def main():
            task = None
            with case_log_scope("旧用例"):
                task = asyncio.create_task(asyncio.to_thread(current_case_name))
            return await task

        assert asyncio.run(main()) == "旧用例"
