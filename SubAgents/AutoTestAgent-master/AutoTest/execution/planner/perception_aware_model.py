"""决策层 DOM/视觉双路径路由模型：含图走视觉 base_model，纯文本走 dom_model，失败回退视觉。"""

from typing import Any

from agents.models.interface import Model

from AutoTest.common.logger import logger
from AutoTest.execution.perception.perception_router import (
    has_task_concluded,
    is_self_declared_fail,
)


def _has_image(input_items) -> bool:
    for item in input_items or []:
        content = item.get("content") if isinstance(item, dict) else None
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "input_image":
                    return True
    return False


def _has_actionable_tool_call(result) -> bool:
    output = getattr(result, "output", None) or []
    return any(getattr(item, "type", None) == "function_call" for item in output)


def _append_image_part(input_items: list, image_part: dict) -> list:
    """把图片 part 追加到第一个消息的 content 列表（无 content 列表则新建消息）。

    通过浅拷贝避免原地修改调用方传入的共享消息结构。
    """
    if input_items and isinstance(input_items[0].get("content"), list):
        input_items = list(input_items)
        input_items[0] = dict(input_items[0])
        input_items[0]["content"] = list(input_items[0]["content"]) + [image_part]
    else:
        input_items.append({"role": "user", "content": [image_part]})
    return input_items


def _extract_output_text(result) -> str:
    """抽取模型输出中的文本内容（用于识别自我声明的无法决策标记）。"""
    output = getattr(result, "output", None) or []
    parts = []
    for item in output:
        text = getattr(item, "text", None)
        if text:
            parts.append(text)
    return "\n".join(parts)


class PerceptionAwarePlannerModel(Model):
    """按输入是否含图片路由到 dom_model 或 base_model；dom 无法决策时回退视觉。

    适配 agents 框架：``get_response(system_instructions=..., input=..., ...)`` 全关键字传入。
    """

    def __init__(
        self,
        base_model: Any,
        dom_model: Any,
        screenshot_getter=None,
        dom_system_prompt: str | None = None,
        verify_state_getter=None,
    ):
        self.base_model = base_model
        self.dom_model = dom_model
        self._screenshot_getter = screenshot_getter
        self._dom_system_prompt = dom_system_prompt
        self._verify_state_getter = verify_state_getter

    def __getattr__(self, item):
        return getattr(self.base_model, item)

    @staticmethod
    def _input_from(args, kwargs) -> list | None:
        """从框架调用参数中取 input 消息列表（优先关键字 input，兼容位置参数）。"""
        return kwargs.get("input") or (args[1] if len(args) > 1 else None)

    async def get_response(self, *args, **kwargs):
        input_items = self._input_from(args, kwargs)

        if _has_image(input_items):
            return await self.base_model.get_response(*args, **kwargs)

        # DOM 路径：用 DOM 专用 system prompt 覆盖默认 planner 提示词（不改原始 kwargs）
        dom_kwargs = dict(kwargs)
        if self._dom_system_prompt:
            dom_kwargs["system_instructions"] = self._dom_system_prompt

        try:
            result = await self.dom_model.get_response(*args, **dom_kwargs)
        except Exception as e:
            logger.warning(f"[PerceptionAwarePlannerModel] dom_model failed: {e}, fallback to visual")
            return await self._fallback_visual(input_items, kwargs)

        if _has_actionable_tool_call(result):
            return result

        output_text = _extract_output_text(result)

        # 从模型输出检测自我声明的无法决策标记，命中即回退视觉
        if is_self_declared_fail(output_text):
            logger.info("[PerceptionAwarePlannerModel] dom_model declared cannot-decide, fallback to visual")
            return await self._fallback_visual(input_items, kwargs)

        # 决策层已调用 verify 后（任务进入收尾），dom 无行动输出且非无法决策 → 视为任务结项，
        # 直接采纳，不再回退视觉。依赖 verify 调用状态而非模型文本措辞，判定更稳定。
        if self._verify_state_getter is not None and self._verify_state_getter():
            logger.info(
                "[PerceptionAwarePlannerModel] dom_model no action after verify, treat as concluded, return directly"
            )
            return result

        # DOM 已任务结项（任务结果: 通过/不通过）：终态，直接采纳，不回退视觉
        if has_task_concluded(output_text):
            logger.info("[PerceptionAwarePlannerModel] dom_model concluded task, return directly")
            return result

        # 无行动输出且非自我声明：仍回退视觉兜底
        logger.info("[PerceptionAwarePlannerModel] dom_model no actionable output, fallback to visual")
        return await self._fallback_visual(input_items, kwargs)

    async def _fallback_visual(self, input_items, kwargs):
        """取回注册表截图，追加到 input 并基于原始 kwargs 调用 base_model（视觉）。"""
        new_items = list(input_items or [])
        if self._screenshot_getter is not None:
            screenshot = self._screenshot_getter()
            if screenshot is not None and getattr(screenshot, "base64_data", None):
                image_part = {
                    "type": "input_image",
                    "image_url": f"data:image/jpeg;base64,{screenshot.base64_data}",
                }
                new_items = _append_image_part(new_items, image_part)
        visual_kwargs = dict(kwargs)
        visual_kwargs["input"] = new_items
        return await self.base_model.get_response(**visual_kwargs)

    def stream_response(self, *args, **kwargs):
        input_items = self._input_from(args, kwargs)
        if _has_image(input_items):
            return self.base_model.stream_response(*args, **kwargs)
        return self.dom_model.stream_response(*args, **kwargs)
