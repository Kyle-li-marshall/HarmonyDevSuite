"""planner.perception_aware_model DOM/视觉路由测试。

路由纯由「输入是否含图」决定（黑屏预检在 decision_hooks 注入层完成）：
含图 → base_model；纯文本 → dom_model；DOM 失败/无法决策/无行动输出 → 回退视觉。
"""

import asyncio
from types import SimpleNamespace

from AutoTest.execution.planner.perception_aware_model import PerceptionAwarePlannerModel


class FakeModel:
    def __init__(self, name, output=None):
        self.name = name
        self.calls = []
        self.output = output if output is not None else SimpleNamespace(output=[])

    async def get_response(self, *args, **kwargs):
        self.calls.append(kwargs)
        return self.output


def _actionable_output():
    return SimpleNamespace(output=[SimpleNamespace(type="function_call", name="execute")])


def _text_messages():
    return [{"role": "user", "content": [{"type": "input_text", "text": "DOM..."}]}]


def _image_messages():
    return [{"role": "user", "content": [{"type": "input_image", "image_url": "x"}]}]


def test_text_uses_dom_model():
    """纯文本输入：DOM 模型产生工具调用 → 用 DOM，不调 base。"""
    dom = FakeModel("dom", output=_actionable_output())
    base = FakeModel("base")
    model = PerceptionAwarePlannerModel(base, dom)

    asyncio.run(model.get_response(input=_text_messages()))

    assert dom.calls and not base.calls


def test_text_no_actionable_falls_back_to_visual():
    """纯文本输入但 DOM 无工具调用输出 → 回退视觉 base。"""
    dom = FakeModel("dom")  # 空 output，无工具调用
    base = FakeModel("base")
    model = PerceptionAwarePlannerModel(base, dom)

    asyncio.run(model.get_response(input=_text_messages()))

    assert base.calls and dom.calls


def test_image_uses_base_model():
    """含图片输入 → 直接走视觉 base，不调 dom。"""
    dom = FakeModel("dom")
    base = FakeModel("base")
    model = PerceptionAwarePlannerModel(base, dom)

    asyncio.run(model.get_response(input=_image_messages()))

    assert base.calls and not dom.calls


def test_dom_system_prompt_replaces_system_instructions():
    """配置 DOM 提示词时，dom 模型收到的 system_instructions 被替换为 DOM 提示词。"""
    dom = FakeModel("dom", output=_actionable_output())
    base = FakeModel("base")
    dom_prompt = "DOM 专用提示词"
    model = PerceptionAwarePlannerModel(base, dom, dom_system_prompt=dom_prompt)
    messages = _text_messages()

    asyncio.run(model.get_response(input=messages, system_instructions="默认 planner 提示词"))

    assert dom.calls
    assert dom.calls[0]["system_instructions"] == dom_prompt
    assert dom.calls[0]["input"] == messages


def test_image_route_keeps_original_system_instructions():
    """含图片输入走 base 时，保留原始 system_instructions。"""
    dom = FakeModel("dom")
    base = FakeModel("base")
    model = PerceptionAwarePlannerModel(base, dom)

    asyncio.run(model.get_response(input=_image_messages(), system_instructions="默认 planner 提示词"))

    assert base.calls
    assert base.calls[0]["system_instructions"] == "默认 planner 提示词"


def test_dom_model_exception_falls_back_to_visual():
    """DOM 模型调用异常 → 回退视觉 base，不中断。"""

    class FailingDom:
        async def get_response(self, *args, **kwargs):
            raise RuntimeError("dom model down")

    base = FakeModel("base")
    model = PerceptionAwarePlannerModel(base, FailingDom())

    asyncio.run(model.get_response(input=_text_messages()))

    assert base.calls


def test_self_declared_fail_from_output_falls_back_to_visual():
    """DOM 模型输出文本含'无法决策'标记 → 回退视觉 base。"""
    dom = FakeModel(
        "dom", output=SimpleNamespace(output=[SimpleNamespace(type="text", text="无法决策：找不到目标控件")])
    )
    base = FakeModel("base")
    model = PerceptionAwarePlannerModel(base, dom)

    asyncio.run(model.get_response(input=_text_messages()))

    assert base.calls and dom.calls


def test_visual_fallback_uses_original_instructions_and_injects_screenshot():
    """回退视觉时保留原始 system_instructions，并注入截图到 input。"""
    dom = FakeModel("dom")  # 空输出 → 回退
    base = FakeModel("base")
    screenshot = SimpleNamespace(base64_data="QUJD")  # "ABC"
    model = PerceptionAwarePlannerModel(base, dom, screenshot_getter=lambda: screenshot)

    asyncio.run(model.get_response(input=_text_messages(), system_instructions="默认 planner 提示词"))

    assert base.calls
    sent = base.calls[0]
    assert sent["system_instructions"] == "默认 planner 提示词"
    content = sent["input"][0]["content"]
    assert content[-1]["type"] == "input_image"
    assert content[-1]["image_url"].endswith(";base64,QUJD")


def test_no_action_after_verify_treated_as_concluded():
    """决策层已调用 verify 后，DOM 无行动输出 → 视为任务结项直接采纳，不回退视觉。"""
    dom = FakeModel("dom", output=SimpleNamespace(output=[SimpleNamespace(type="text", text="验证已通过，任务完成")]))
    base = FakeModel("base")
    model = PerceptionAwarePlannerModel(base, dom, verify_state_getter=lambda: True)

    result = asyncio.run(model.get_response(input=_text_messages()))

    assert dom.calls and not base.calls
    assert result is dom.output


def test_no_action_without_verify_still_falls_back():
    """未调用 verify 且无行动输出/无结项标记 → 仍回退视觉。"""
    dom = FakeModel("dom", output=SimpleNamespace(output=[SimpleNamespace(type="text", text="点击按钮成功")]))
    base = FakeModel("base")
    model = PerceptionAwarePlannerModel(base, dom, verify_state_getter=lambda: False)

    asyncio.run(model.get_response(input=_text_messages()))

    assert dom.calls and base.calls


def test_task_concluded_does_not_fallback_to_visual():
    """DOM 模型已输出任务结项（任务结果: 通过），无 tool_call → 直接采纳，不回退视觉。"""
    dom = FakeModel("dom", output=SimpleNamespace(output=[SimpleNamespace(type="text", text="任务结果: 通过")]))
    base = FakeModel("base")
    model = PerceptionAwarePlannerModel(base, dom)

    result = asyncio.run(model.get_response(input=_text_messages()))

    assert dom.calls and not base.calls
    assert result is dom.output
