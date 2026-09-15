"""planner.decision_hooks 测试：知识库提取 + on_llm_start 感知注入（黑屏预检/DOM）。"""

import asyncio
import base64
from datetime import datetime
from io import BytesIO
import json
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
import pytest

from AutoTest.common.config import AppConfig
from AutoTest.common.runtime import runtime as agent_registry
from AutoTest.execution.memory.compressed_session import DOM_MARKER, is_dom_message
from AutoTest.execution.planner.decision_hooks import (
    DecisionHooks,
    _dom_registry_get,
    _strip_history_images,
    _upsert_dom_messages,
)


class TestKnowledgeExtraction:
    def test_extracts_knowledge_from_task(self):
        hooks = DecisionHooks(
            device=SimpleNamespace(),
            session=SimpleNamespace(),
            task="打开视频应用 知识库：请先播放短视频\n再验证",
        )
        assert "知识库：请先播放短视频" in hooks._knowledge

    def test_no_knowledge_when_absent(self):
        hooks = DecisionHooks(device=SimpleNamespace(), session=SimpleNamespace(), task="打开设置")
        assert hooks._knowledge == ""

    def test_knowledge_stored_in_registry(self):
        DecisionHooks(
            device=SimpleNamespace(),
            session=SimpleNamespace(),
            task="任务 知识库：内容A",
        )
        assert "内容A" in agent_registry.get_knowledge()


class TestDomRegistryGet:
    def test_empty_returns_none(self):
        from AutoTest.execution.planner import decision_hooks

        original = dict(decision_hooks._dom_screenshot_registry)
        decision_hooks._dom_screenshot_registry.clear()
        try:
            assert _dom_registry_get() is None
        finally:
            decision_hooks._dom_screenshot_registry.update(original)

    def test_returns_most_recent(self):
        from AutoTest.execution.planner import decision_hooks

        original = dict(decision_hooks._dom_screenshot_registry)
        decision_hooks._dom_screenshot_registry.clear()
        try:
            decision_hooks._dom_screenshot_registry["a"] = "shot_a"
            decision_hooks._dom_screenshot_registry["b"] = "shot_b"
            assert _dom_registry_get() == "shot_b"
        finally:
            decision_hooks._dom_screenshot_registry.clear()
            decision_hooks._dom_screenshot_registry.update(original)


# ===== on_llm_start 感知注入（黑屏预检 / DOM）=====

# 4 节点布局树（根 + 3 子节点），满足默认 dom_node_min_count=3
_LAYOUT_JSON = json.dumps(
    {
        "attributes": {},
        "children": [
            {"attributes": {"text": "标题"}, "children": []},
            {"attributes": {"text": "按钮A"}, "children": []},
            {"attributes": {"text": "按钮B"}, "children": []},
        ],
    }
)


def _png_b64(color: tuple[int, int, int]) -> str:
    img = Image.new("RGB", (64, 64), color=color)
    buffered = BytesIO()
    img.save(buffered, format="PNG")
    return base64.b64encode(buffered.getvalue()).decode("utf-8")


class FakeSession:
    def __init__(self):
        self.items = []

    async def add_items(self, items):
        self.items.extend(items)


class FakeDevice:
    def __init__(self, screenshot):
        self._screenshot = screenshot

    def get_screenshot(self, save_to_report=False):
        return self._screenshot

    def get_current_app(self):
        return "com.test.app"


def _make_screenshot(base64_data: str, layout_data: str = _LAYOUT_JSON) -> SimpleNamespace:
    return SimpleNamespace(base64_data=base64_data, layout_data=layout_data)


def _run_on_llm_start(hooks: DecisionHooks, cfg: AppConfig, input_items: list | None = None) -> list:
    agent = SimpleNamespace(name="planner")
    if input_items is None:
        input_items = []
    with patch(
        "AutoTest.execution.planner.decision_hooks.config_manager.get_effective_config",
        return_value=cfg,
    ):
        asyncio.run(hooks.on_llm_start(None, agent, None, input_items))
    return input_items


def _vf_config() -> AppConfig:
    return AppConfig(
        perception_mode="visual-first",
        dom_models=[{"name": "dom-model", "base_url": "http://localhost", "api_key": "test-key"}],
    )


class TestBlackScreenDomInjection:
    """on_llm_start 黑屏预检：黑屏且 DOM 可用 → 注入 DOM 文本而非截图。"""

    def test_black_screen_with_dom_injects_dom_text(self):
        hooks = DecisionHooks(device=FakeDevice(_make_screenshot(_png_b64((0, 0, 0)))), session=FakeSession())
        session: FakeSession = hooks.session

        input_items = _run_on_llm_start(hooks, _vf_config())

        assert len(input_items) == 1
        parts = input_items[0]["content"]
        assert all(part["type"] == "input_text" for part in parts)
        assert DOM_MARKER in parts[0]["text"]
        assert "DOM 布局" in parts[0]["text"]
        assert len(session.items) == 1

    def test_black_screen_without_dom_falls_back_to_image(self):
        # 黑屏但布局缺失 → DOM 不可用，回退视觉注入截图
        hooks = DecisionHooks(
            device=FakeDevice(_make_screenshot(_png_b64((0, 0, 0)), layout_data="")), session=FakeSession()
        )

        input_items = _run_on_llm_start(hooks, _vf_config())

        parts = input_items[0]["content"]
        assert any(part["type"] == "input_image" for part in parts)

    def test_non_black_screen_uses_image(self):
        # 白屏（非黑屏）→ 正常视觉路径注入截图，不注入 DOM
        hooks = DecisionHooks(device=FakeDevice(_make_screenshot(_png_b64((255, 255, 255)))), session=FakeSession())

        input_items = _run_on_llm_start(hooks, _vf_config())

        parts = input_items[0]["content"]
        assert any(part["type"] == "input_image" for part in parts)
        assert all(DOM_MARKER not in str(part.get("text", "")) for part in parts)

    def test_black_screen_strips_history_images_for_dom_routing(self):
        # 黑屏轮注入 DOM 时剔除历史截图消息中的图片 part，
        # 保证纯文本输入 → PerceptionAwarePlannerModel 路由 dom_model 而非视觉
        hooks = DecisionHooks(device=FakeDevice(_make_screenshot(_png_b64((0, 0, 0)))), session=FakeSession())
        history = [_history_image_message()]

        input_items = _run_on_llm_start(hooks, _vf_config(), input_items=history)

        assert _image_part_count(input_items) == 0
        assert any(is_dom_message(item) for item in input_items)


class TestDomModeInjection:
    """dom mode 注入路径回归（抽取 _inject_dom_layout 后行为不变）。"""

    def test_dom_mode_injects_dom_text(self):
        hooks = DecisionHooks(device=FakeDevice(_make_screenshot(_png_b64((255, 255, 255)))), session=FakeSession())

        input_items = _run_on_llm_start(
            hooks,
            AppConfig(
                perception_mode="dom",
                dom_models=[{"name": "dom-model", "base_url": "http://localhost", "api_key": "test-key"}],
            ),
        )

        assert len(input_items) == 1
        parts = input_items[0]["content"]
        assert all(part["type"] == "input_text" for part in parts)
        assert DOM_MARKER in parts[0]["text"]

    def test_dom_mode_insufficient_nodes_falls_back_to_image(self):
        # 布局不可解析 → 节点数不足，回退视觉注入截图
        hooks = DecisionHooks(
            device=FakeDevice(_make_screenshot(_png_b64((255, 255, 255)), layout_data="not-json")),
            session=FakeSession(),
        )

        input_items = _run_on_llm_start(
            hooks,
            AppConfig(
                perception_mode="dom",
                dom_models=[{"name": "dom-model", "base_url": "http://localhost", "api_key": "test-key"}],
            ),
        )

        parts = input_items[0]["content"]
        assert any(part["type"] == "input_image" for part in parts)

    def test_dom_mode_strips_history_images(self):
        # dom 模式注入 DOM 时剔除历史图片，保证纯文本输入路由 dom_model
        hooks = DecisionHooks(device=FakeDevice(_make_screenshot(_png_b64((255, 255, 255)))), session=FakeSession())
        history = [_history_image_message()]

        input_items = _run_on_llm_start(
            hooks,
            AppConfig(
                perception_mode="dom",
                dom_models=[{"name": "dom-model", "base_url": "http://localhost", "api_key": "test-key"}],
            ),
            input_items=history,
        )

        assert _image_part_count(input_items) == 0
        assert any(is_dom_message(item) for item in input_items)
        # 文本 part 保留
        assert any(
            isinstance(item.get("content"), list)
            and any(p.get("type") == "input_text" and "Screen Info" in p.get("text", "") for p in item["content"])
            for item in input_items
        )


def _history_image_message() -> dict:
    """构造一条带图历史截图消息（模拟 Runner 从 session 恢复的历史）。"""
    return {
        "role": "user",
        "content": [
            {"type": "input_text", "text": "** Screen Info **\n\nCurrent app: com.test.app"},
            {"type": "input_image", "image_url": "data:image/jpeg;base64,history-img"},
        ],
    }


def _image_part_count(input_items: list) -> int:
    count = 0
    for item in input_items:
        content = item.get("content") if isinstance(item, dict) else None
        if isinstance(content, list):
            count += sum(1 for p in content if isinstance(p, dict) and p.get("type") in ("input_image", "image_url"))
    return count


class TestStripHistoryImages:
    """_strip_history_images 单元测试：剔图保文、空消息删除、不污染原消息。"""

    def test_removes_image_parts_keeps_text(self):
        msg = _history_image_message()
        input_items = [msg]

        removed = _strip_history_images(input_items)

        assert removed == 1
        assert input_items[0]["content"] == [
            {"type": "input_text", "text": "** Screen Info **\n\nCurrent app: com.test.app"}
        ]

    def test_removes_image_only_message_entirely(self):
        input_items = [{"role": "user", "content": [{"type": "input_image", "image_url": "data:..."}]}]

        removed = _strip_history_images(input_items)

        assert removed == 1
        assert input_items == []

    def test_string_content_untouched(self):
        input_items = [{"role": "user", "content": "纯文本消息"}]

        assert _strip_history_images(input_items) == 0
        assert input_items[0]["content"] == "纯文本消息"

    def test_covers_image_url_type(self):
        # 与 CompressedSession 图片过滤一致，input_image/image_url 两种 part 都剔
        input_items = [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:..."}}]}]

        assert _strip_history_images(input_items) == 1
        assert input_items == []

    def test_does_not_mutate_original_message(self):
        # Runner 对 session 历史是浅拷贝，消息 dict 共享引用；
        # 剔图必须替换为新 dict，不得污染 session 存储的原始消息
        original = _history_image_message()
        snapshot = {"role": original["role"], "content": list(original["content"])}
        input_items = [original]

        _strip_history_images(input_items)

        assert original["content"] == snapshot["content"]
        assert input_items[0] is not original


def _dom_msg(step):
    return {"role": "user", "content": [{"type": "input_text", "text": f"{DOM_MARKER}\nDOM {step}"}]}


def _text_msg(text):
    return {"role": "user", "content": [{"type": "input_text", "text": text}]}


class TestUpsertDomMessages:
    def test_appends_when_no_existing_dom(self):
        input_items = [{"role": "user", "content": [{"type": "input_text", "text": "normal"}]}]
        _upsert_dom_messages(input_items, _dom_msg(1), 1)
        assert len(input_items) == 2
        assert DOM_MARKER in input_items[-1]["content"][0]["text"]

    def test_keeps_only_latest_dom_default(self):
        input_items = [_text_msg("a"), _dom_msg(1), _text_msg("b"), _dom_msg(2)]
        _upsert_dom_messages(input_items, _dom_msg(3), 1)
        dom_count = sum(1 for it in input_items if DOM_MARKER in it["content"][0]["text"])
        assert dom_count == 1
        assert DOM_MARKER in input_items[-1]["content"][0]["text"]

    def test_keeps_n_most_recent_dom_when_configured(self):
        input_items = [_text_msg("a"), _dom_msg(1), _text_msg("b"), _dom_msg(2)]
        _upsert_dom_messages(input_items, _dom_msg(3), 2)
        dom_msg = [it for it in input_items if DOM_MARKER in it["content"][0]["text"]]
        assert len(dom_msg) == 2
        assert "DOM 2" in dom_msg[0]["content"][0]["text"]
        assert "DOM 3" in dom_msg[1]["content"][0]["text"]


class TestToolFailureTerminal:
    """on_tool_end 统一格式失败检测：非豁免工具 success=False 即终局。"""

    def _make_hooks(self) -> DecisionHooks:
        hooks = DecisionHooks(device=SimpleNamespace(), session=SimpleNamespace(), task="任务")
        hooks._tool_start_time = datetime.now()
        return hooks

    def _run_tool_end(self, hooks: DecisionHooks, tool_name: str, result: str) -> None:
        agent = SimpleNamespace(name="planner")
        tool = SimpleNamespace(name=tool_name)
        asyncio.run(hooks.on_tool_end(None, agent, tool, result))

    def test_non_exempt_tool_failure_raises(self):
        hooks = self._make_hooks()
        result = json.dumps(
            {"success": False, "action": "start_app", "error": "start 设置 failed: 10s 内未检测到应用前台"},
            ensure_ascii=False,
        )
        with pytest.raises(RuntimeError, match="start_app"):
            self._run_tool_end(hooks, "start_app", result)

    def test_exempt_execute_failure_does_not_raise(self):
        hooks = self._make_hooks()
        result = json.dumps(
            {"result": "失败", "steps": 5, "success": False, "replan_required": True}, ensure_ascii=False
        )
        self._run_tool_end(hooks, "execute", result)  # execute 失败走 replan，不终局

    def test_exempt_summary_and_verify_not_terminated(self):
        hooks = self._make_hooks()
        verify_result = json.dumps({"result": "不通过", "reason": "断言失败", "success": False}, ensure_ascii=False)
        self._run_tool_end(hooks, "verify", verify_result)
        self._run_tool_end(hooks, "summary", "✅ 进度已记录。")

    def test_non_json_result_does_not_raise(self):
        hooks = self._make_hooks()
        self._run_tool_end(hooks, "go_back", "go back successfully")
