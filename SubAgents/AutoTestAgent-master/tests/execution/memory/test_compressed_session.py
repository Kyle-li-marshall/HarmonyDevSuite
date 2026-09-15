"""memory.compressed_session 图片保留过滤测试。"""

from AutoTest.execution.memory.compressed_session import DOM_MARKER, CompressedSession, is_dom_message


def _item(content):
    return {"role": "user", "content": content}


def _dom(step):
    return _item([{"type": "text", "text": f"{DOM_MARKER}\nDOM tree of step {step}"}])


class TestFilterImagesToKeepRecent:
    def test_keeps_all_within_limit(self):
        session = CompressedSession(auto_compress=False)
        items = [
            _item([{"type": "text", "text": "a"}, {"type": "input_image", "image_url": "img1"}]),
            _item([{"type": "input_image", "image_url": "img2"}]),
        ]
        result = session._filter_images_to_keep_recent(items)
        assert len(result) == 2
        assert len(result[0]["content"]) == 2

    def test_trims_oldest_images(self):
        # max_history_image 默认 2，3 张图应去掉最旧的 1 张
        session = CompressedSession(auto_compress=False)
        items = [
            _item([{"type": "input_image", "image_url": "img1"}]),
            _item([{"type": "text", "text": "t1"}, {"type": "input_image", "image_url": "img2"}]),
            _item([{"type": "input_image", "image_url": "img3"}]),
        ]
        result = session._filter_images_to_keep_recent(items)
        # 最旧消息的图片被移除
        assert result[0]["content"] == []
        assert result[1]["content"] == [{"type": "text", "text": "t1"}, {"type": "input_image", "image_url": "img2"}]
        assert result[2]["content"] == [{"type": "input_image", "image_url": "img3"}]

    def test_no_images_unchanged(self):
        session = CompressedSession(auto_compress=False)
        items = [_item([{"type": "text", "text": "a"}])]
        assert session._filter_images_to_keep_recent(items) == items


class TestSessionBasic:
    def test_add_and_get_items(self):
        import asyncio

        session = CompressedSession(auto_compress=False)
        item = _item([{"type": "text", "text": "hi"}])

        async def _run():
            await session.add_items([item])
            return await session.get_items()

        items = asyncio.run(_run())
        assert len(items) == 1

    def test_pop_item_empty(self):
        import asyncio

        session = CompressedSession(auto_compress=False)
        assert asyncio.run(session.pop_item()) is None


class TestFilterDomMessagesToKeepRecent:
    def test_keeps_only_most_recent_by_default(self):
        # dom_history_count 默认 1：仅保留最近一条 DOM
        session = CompressedSession(auto_compress=False)
        items = [_dom(1), _dom(2), _dom(3)]
        result = session._filter_dom_messages_to_keep_recent(items)
        assert len(result) == 1
        assert "step 3" in result[0]["content"][0]["text"]

    def test_keeps_n_most_recent_when_configured(self):
        session = CompressedSession(auto_compress=False)
        session.dom_history_count = 2
        items = [_dom(1), _dom(2), _dom(3)]
        result = session._filter_dom_messages_to_keep_recent(items)
        assert len(result) == 2
        assert "step 2" in result[0]["content"][0]["text"]
        assert "step 3" in result[1]["content"][0]["text"]

    def test_preserves_non_dom_messages(self):
        session = CompressedSession(auto_compress=False)
        items = [_item([{"type": "text", "text": "normal"}]), _dom(1), _dom(2)]
        result = session._filter_dom_messages_to_keep_recent(items)
        assert len(result) == 2
        assert result[0]["content"][0]["text"] == "normal"
        assert "step 2" in result[1]["content"][0]["text"]


class TestIsDomMessage:
    def test_marks_dom_message(self):
        assert is_dom_message(_dom(1)) is True

    def test_marks_non_dom_message(self):
        assert is_dom_message(_item([{"type": "text", "text": "hello"}])) is False
