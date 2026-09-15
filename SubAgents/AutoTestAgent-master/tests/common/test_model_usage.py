"""Chat Completions usage 转换与上报测试。"""

from types import SimpleNamespace
from unittest.mock import MagicMock

from AutoTest.common.model_usage import build_chat_completion_usage, report_chat_completion_usage


class TestBuildChatCompletionUsage:
    def test_converts_openai_usage_fields(self):
        usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15)
        assert build_chat_completion_usage(usage) == {
            "input_tokens": 10,
            "output_tokens": 5,
            "total_tokens": 15,
        }

    def test_calculates_total_when_missing(self):
        usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=None)
        assert build_chat_completion_usage(usage) == {
            "input_tokens": 10,
            "output_tokens": 5,
            "total_tokens": 15,
        }

    def test_none_and_empty_usage_return_none(self):
        assert build_chat_completion_usage(None) is None
        assert build_chat_completion_usage(SimpleNamespace()) is None


class TestReportChatCompletionUsage:
    def test_reports_usage_with_keyword_arguments(self):
        report = MagicMock()
        usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15)

        report_chat_completion_usage(report, usage, "Verify")

        report.token_usage.assert_called_once_with(
            usage={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
            source="Verify",
        )

    def test_skips_report_without_usage_or_reporter(self):
        report = MagicMock()
        report_chat_completion_usage(report, None, "Verify")
        report_chat_completion_usage(None, SimpleNamespace(prompt_tokens=1), "Verify")
        report.token_usage.assert_not_called()
