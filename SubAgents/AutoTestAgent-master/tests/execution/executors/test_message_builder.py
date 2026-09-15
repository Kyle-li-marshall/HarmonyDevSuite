"""executors.message_builder 消息构建测试。"""

from AutoTest.execution.executors.message_builder import MessageBuilder


class TestCreateSystemMessage:
    def test_basic(self):
        assert MessageBuilder.create_system_message("hi") == {"role": "system", "content": "hi"}


class TestCreateUserMessage:
    def test_text_only(self):
        msg = MessageBuilder.create_user_message("hello")
        assert msg["role"] == "user"
        assert msg["content"] == [{"type": "text", "text": "hello"}]

    def test_with_image(self):
        msg = MessageBuilder.create_user_message("hi", image_base64="QUJD")
        assert msg["content"][0]["type"] == "image_url"
        assert msg["content"][0]["image_url"]["url"] == "data:image/jpeg;base64,QUJD"
        assert msg["content"][1]["text"] == "hi"


class TestCreateAssistantMessage:
    def test_basic(self):
        assert MessageBuilder.create_assistant_message("ok") == {"role": "assistant", "content": "ok"}


class TestRemoveImagesFromMessage:
    def test_removes_images_keeps_text(self):
        msg = {
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": "x"}},
                {"type": "text", "text": "keep"},
            ],
        }
        result = MessageBuilder.remove_images_from_message(msg)
        assert result["content"] == [{"type": "text", "text": "keep"}]


class TestBuildScreenInfo:
    def test_with_extra(self):
        assert (
            MessageBuilder.build_screen_info("Settings", density=1.5) == '{"current_app": "Settings", "density": 1.5}'
        )


class TestCreateToolCallMessage:
    def test_basic(self):
        msg = MessageBuilder.create_tool_call_message("call_1", "click", '{"x": 1}')
        assert msg["role"] == "assistant"
        assert msg["tool_calls"][0]["function"]["name"] == "click"
        assert msg["tool_calls"][0]["function"]["arguments"] == '{"x": 1}'


class TestCreateToolResultMessage:
    def test_basic(self):
        msg = MessageBuilder.create_tool_result_message("call_1", "click", "ok")
        assert msg["role"] == "tool"
        assert msg["tool_call_id"] == "call_1"
        assert msg["content"] == "ok"
