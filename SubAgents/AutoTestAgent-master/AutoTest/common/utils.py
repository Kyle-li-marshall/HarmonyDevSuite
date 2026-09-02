import functools
import json
import re
import time
from typing import Any

from AutoTest.common.logger import logger

# LLM 输出的坐标数组缺逗号形态，如 pos: [250 83]（应修复为 [250, 83]）
_SPACE_SEPARATED_NUM_ARRAY = re.compile(r"\[\s*-?\d+(?:\.\d+)?(?:\s+-?\d+(?:\.\d+)?)+\s*\]")


def normalize_coord(coord: float) -> float:
    if 0 <= coord <= 1:
        return coord
    return coord / 1000


def _repair_json_arguments(raw: str) -> str:
    """轻量修复 LLM 生成的非法 JSON：仅为数组内空格分隔的数字补逗号。"""
    return _SPACE_SEPARATED_NUM_ARRAY.sub(
        lambda m: "[" + ", ".join(re.findall(r"-?\d+(?:\.\d+)?", m.group(0))) + "]",
        raw,
    )


def parse_tool_arguments(raw: str) -> dict[str, Any] | None:
    """容错解析 tool_call 的 arguments JSON 字符串。

    先直接解析；失败时做轻量修复（数组内数字缺逗号）后重试；
    仍失败返回 None，由调用方决定兜底策略（如反馈模型重试）。

    Args:
        raw: tool_call function.arguments 原始字符串。

    Returns:
        参数 dict；raw 为空返回 {}，无法解析（含非 dict 结果）返回 None。
    """
    if not raw or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        try:
            parsed = json.loads(_repair_json_arguments(raw))
        except json.JSONDecodeError:
            logger.warning(f"tool arguments 解析失败（含轻量修复）: {raw}")
            return None
    return parsed if isinstance(parsed, dict) else None


def extract_text_from_response(response) -> str:
    """
    Extract text content from the model response.

    Args:
        response: The model response object

    Returns:
        Extracted text content
    """
    text_parts = []
    for item in response.output:
        item_type = getattr(item, "type", None)

        # Check for Reasoning (Thinking)
        if item_type == "reasoning":
            thinking_parts = []
            for summary in getattr(item, "summary", []):
                if getattr(summary, "type", None) == "summary_text":
                    thinking_parts.append(getattr(summary, "text", ""))

            if thinking_parts:
                logger.debug(f"\n[Model Thinking]\n{''.join(thinking_parts)}")

        # Check for ResponseOutputMessage (type='message', role='assistant')
        if item_type == "message" and getattr(item, "role", None) == "assistant":
            for content in getattr(item, "content", []):
                if getattr(content, "type", None) == "output_text":
                    text_parts.append(getattr(content, "text", ""))

    return "".join(text_parts)


def retry_on_exception(max_retries=3, delay=1, backoff=2, exceptions=(Exception,), no_retry=()):
    """通用重试装饰器；命中 no_retry 中的异常类型时立即抛出，不重试。"""

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            current_delay = delay
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except no_retry:
                    # 熔断/取消类异常直接终止，不做无谓重试
                    raise
                except exceptions as e:
                    if attempt == max_retries - 1:
                        raise
                    logger.warning(f"{func.__name__} 失败 (尝试 {attempt + 1}/{max_retries}): {e}")
                    time.sleep(current_delay)
                    current_delay *= backoff
            return None

        return wrapper

    return decorator


def filter_images_from_message(message: dict[str, Any]) -> dict[str, Any]:
    filtered_msg = message.copy()
    content = filtered_msg.get("content", "")

    if isinstance(content, list):
        filtered_content = []
        for item in content:
            if isinstance(item, dict) and item.get("type") not in ["input_image", "image_url"]:
                filtered_content.append(item)
        filtered_msg["content"] = filtered_content

    return filtered_msg
