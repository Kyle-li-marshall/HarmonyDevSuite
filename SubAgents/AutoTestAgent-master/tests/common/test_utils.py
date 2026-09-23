"""AutoTest.common.utils 纯函数测试。"""

import contextlib
from types import SimpleNamespace

import pytest

from AutoTest.common.utils import (
    extract_text_from_response,
    filter_images_from_message,
    normalize_coord,
    parse_tool_arguments,
    retry_on_exception,
)


class TestNormalizeCoord:
    def test_decimal_between_0_and_1_returned_as_is(self):
        assert normalize_coord(0.5) == 0.5
        assert normalize_coord(0) == 0
        assert normalize_coord(1) == 1

    def test_pixel_value_normalized_to_ratio(self):
        assert normalize_coord(500) == 0.5
        assert normalize_coord(1000) == 1.0

    def test_large_value_normalized(self):
        assert normalize_coord(1216) == 1.216


class TestParseToolArguments:
    def test_valid_json_parsed_directly(self):
        assert parse_tool_arguments('{"pos": [250, 83]}') == {"pos": [250, 83]}

    def test_empty_raw_returns_empty_dict(self):
        assert parse_tool_arguments("") == {}
        assert parse_tool_arguments("   ") == {}

    def test_missing_comma_in_array_repaired(self):
        """LLM 坐标数组缺逗号形态（真实线上案例）：[250 83] → [250, 83]。"""
        raw = '{"pos": [250 83], "log": "重新点击搜索框", "target_text": "花开锦绣"}'
        assert parse_tool_arguments(raw) == {
            "pos": [250, 83],
            "log": "重新点击搜索框",
            "target_text": "花开锦绣",
        }

    def test_missing_comma_float_and_negative_repaired(self):
        raw = '{"start": [12.5 -3], "end": [100 200]}'
        assert parse_tool_arguments(raw) == {"start": [12.5, -3], "end": [100, 200]}

    def test_valid_payload_with_number_text_not_corrupted(self):
        """合法 JSON 不做修复，字符串值内的数字保持原样。"""
        raw = '{"log": "坐标 [250 83] 已记录"}'
        assert parse_tool_arguments(raw) == {"log": "坐标 [250 83] 已记录"}

    def test_unrepairable_returns_none(self):
        assert parse_tool_arguments('{"pos": ') is None
        assert parse_tool_arguments('{"a": "b" "c"}') is None

    def test_non_dict_result_returns_none(self):
        assert parse_tool_arguments("[1, 2]") is None
        assert parse_tool_arguments('"text"') is None


class TestFilterImagesFromMessage:
    def test_strip_image_url_items(self):
        msg = {
            "role": "user",
            "content": [
                {"type": "text", "text": "hi"},
                {"type": "image_url", "image_url": {"url": "data:..."}},
                {"type": "input_image", "image_url": "data:..."},
            ],
        }
        filtered = filter_images_from_message(msg)
        types = [item["type"] for item in filtered["content"]]
        assert types == ["text"]

    def test_text_only_content_unchanged(self):
        msg = {"role": "user", "content": "hello"}
        assert filter_images_from_message(msg)["content"] == "hello"

    def test_original_not_mutated(self):
        msg = {"role": "user", "content": [{"type": "image_url"}]}
        original = {"role": "user", "content": [{"type": "image_url"}]}
        filter_images_from_message(msg)
        assert msg == original


class TestRetryOnException:
    def test_return_on_first_success(self):
        calls = []

        @retry_on_exception(max_retries=3, delay=0)
        def func():
            calls.append(1)
            return "ok"

        assert func() == "ok"
        assert len(calls) == 1

    def test_retry_until_success(self):
        calls = []

        @retry_on_exception(max_retries=3, delay=0)
        def func():
            calls.append(1)
            if len(calls) < 3:
                raise ValueError("fail")
            return "ok"

        assert func() == "ok"
        assert len(calls) == 3

    def test_raise_after_max_retries(self):
        @retry_on_exception(max_retries=2, delay=0, exceptions=ValueError)
        def func():
            raise ValueError("always fail")

        with pytest.raises(ValueError):
            func()

    def test_non_matching_exception_not_retried(self):
        calls = []

        @retry_on_exception(max_retries=3, delay=0, exceptions=ValueError)
        def func():
            calls.append(1)
            raise KeyError("not retried")

        with contextlib.suppress(KeyError):
            func()
        assert len(calls) == 1

    def test_no_retry_exception_raised_immediately(self):
        """no_retry 命中时不重试，直接抛出（熔断/取消语义）。"""
        calls = []

        @retry_on_exception(max_retries=3, delay=0, no_retry=(RuntimeError,))
        def func():
            calls.append(1)
            raise RuntimeError("熔断")

        with pytest.raises(RuntimeError, match="熔断"):
            func()
        assert len(calls) == 1

    def test_no_retry_not_hit_still_retries(self):
        """no_retry 未命中时保持原有重试行为。"""
        calls = []

        @retry_on_exception(max_retries=3, delay=0, no_retry=(KeyError,))
        def func():
            calls.append(1)
            if len(calls) < 3:
                raise ValueError("可重试错误")
            return "ok"

        assert func() == "ok"
        assert len(calls) == 3


class TestExtractTextFromResponse:
    def test_extract_assistant_output_text(self):
        content_item = SimpleNamespace(type="output_text", text="answer")
        message = SimpleNamespace(type="message", role="assistant", content=[content_item])
        response = SimpleNamespace(output=[message])
        assert extract_text_from_response(response) == "answer"

    def test_skip_non_assistant_message(self):
        message = SimpleNamespace(type="message", role="user", content=[])
        response = SimpleNamespace(output=[message])
        assert extract_text_from_response(response) == ""

    def test_concat_multiple_output_texts(self):
        items = [
            SimpleNamespace(
                type="message",
                role="assistant",
                content=[SimpleNamespace(type="output_text", text="A"), SimpleNamespace(type="output_text", text="B")],
            )
        ]
        assert extract_text_from_response(SimpleNamespace(output=items)) == "AB"
