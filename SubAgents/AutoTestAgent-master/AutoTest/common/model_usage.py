"""模型 usage 转换与上报工具。"""

from typing import Any

from AutoTest.common.protocols.reporter_abs import ReporterAbs


def _usage_value(usage: Any, field: str) -> int | None:
    value = getattr(usage, field, None)
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def build_chat_completion_usage(usage: Any) -> dict[str, int] | None:
    """转换 Chat Completions usage 为报告层统一格式。

    Args:
        usage: OpenAI Chat Completions 响应中的 usage 对象。

    Returns:
        报告层 usage dict；无有效字段时返回 None。
    """
    input_tokens = _usage_value(usage, "prompt_tokens")
    output_tokens = _usage_value(usage, "completion_tokens")
    total_tokens = _usage_value(usage, "total_tokens")
    if input_tokens is None and output_tokens is None and total_tokens is None:
        return None

    input_tokens = input_tokens or 0
    output_tokens = output_tokens or 0
    total_tokens = total_tokens if total_tokens is not None else input_tokens + output_tokens
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
    }


def report_chat_completion_usage(report: ReporterAbs | None, usage: Any, source: str) -> None:
    """将 Chat Completions usage 上报到报告器；无有效数据时静默跳过。"""
    usage_data = build_chat_completion_usage(usage)
    if report is None or usage_data is None:
        return
    report.token_usage(usage=usage_data, source=source)
