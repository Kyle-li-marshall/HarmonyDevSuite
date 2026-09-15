"""context_compressor 纯函数测试。"""

from AutoTest.execution.memory.context_compressor import (
    _fallback_compression,
    count_images_in_messages,
    estimate_tokens,
    extract_text_from_messages,
)


class TestEstimateTokens:
    def test_empty_messages(self):
        assert estimate_tokens([]) == 0

    def test_simple_message(self):
        msgs = [{"role": "user", "content": "hello world"}]
        tokens = estimate_tokens(msgs)
        assert tokens > 0

    def test_more_text_more_tokens(self):
        short = [{"role": "user", "content": "hi"}]
        long = [{"role": "user", "content": "a" * 100}]
        assert estimate_tokens(long) > estimate_tokens(short)

    def test_includes_all_fields(self):
        msgs = [{"role": "assistant", "content": "ok", "tool_call_id": "call_123", "id": "msg_1"}]
        tokens = estimate_tokens(msgs)
        assert tokens > 0


class TestCountImagesInMessages:
    def test_no_images(self):
        msgs = [{"role": "user", "content": "text"}]
        assert count_images_in_messages(msgs) == []

    def test_single_image_url(self):
        msgs = [{"role": "user", "content": [{"type": "image_url", "image_url": "data:image/png;base64,abc"}]}]
        imgs = count_images_in_messages(msgs)
        assert len(imgs) == 1
        idx, img_data = imgs[0]
        assert isinstance(idx, int)

    def test_mixed_text_and_image(self):
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "看这张图"},
                    {"type": "image_url", "image_url": "data:..."},
                ],
            }
        ]
        imgs = count_images_in_messages(msgs)
        assert len(imgs) == 1

    def test_multiple_messages(self):
        msgs = [
            {"role": "user", "content": [{"type": "image_url", "image_url": "data:1"}]},
            {"role": "assistant", "content": "ok"},
            {"role": "user", "content": [{"type": "image_url", "image_url": "data:2"}]},
        ]
        imgs = count_images_in_messages(msgs)
        assert len(imgs) == 2


class TestExtractTextFromMessages:
    def test_string_content(self):
        msgs = [{"role": "user", "content": "hello"}]
        assert "hello" in extract_text_from_messages(msgs)

    def test_list_content_text(self):
        msgs = [{"role": "user", "content": [{"type": "text", "text": "world"}]}]
        assert "world" in extract_text_from_messages(msgs)

    def test_mixed_content(self):
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "check"},
                    {"type": "image_url", "image_url": "data:..."},
                ],
            }
        ]
        result = extract_text_from_messages(msgs)
        assert "check" in result

    def test_empty_messages(self):
        assert extract_text_from_messages([]) == ""


class TestFallbackCompression:
    def test_returns_string(self):
        result = _fallback_compression("some text")
        assert isinstance(result, str)

    def test_non_empty_output(self):
        result = _fallback_compression("对话内容")
        assert len(result) > 0
