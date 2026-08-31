"""回放步骤的 LLM 分析与失败恢复：截图分析、弹窗判定、失败重试。

从 tool_executor 拆出的分析职责：不直接执行工具，只负责用 LLM 判断
屏幕状态（弹窗检测）并基于判断结果跳过/重试失败步骤。
"""

import asyncio
import json

from openai import AsyncAzureOpenAI, AsyncOpenAI

from AutoTest.common.logger import logger
from AutoTest.common.model_call_stats import measure_model_call
from AutoTest.execution.memory.tool_executor import execute_tool_async


async def analyze_screenshot_with_llm(player, prompt: str) -> str:
    """用 LLM 分析当前截图并返回响应文本。"""
    try:
        screenshot = player.device.get_screenshot(save_to_report=True)
        if not screenshot or not screenshot.base64_data:
            logger.warning("[ToolPlayer] No screenshot available for LLM analysis")
            return ""

        api_version = player.config.decision_api_version if player.config else None
        api_key = player.config.decision_api_key if player.config else ""
        base_url = player.config.decision_base_url if player.config else ""
        model_name = player.config.decision_model_name if player.config else ""

        if api_version:
            client = AsyncAzureOpenAI(
                azure_endpoint=base_url, api_key=api_key, api_version=api_version, timeout=120, max_retries=1
            )
        else:
            client = AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=120, max_retries=1)

        with measure_model_call():
            response = await asyncio.wait_for(
                client.chat.completions.create(
                    model=model_name,
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt},
                                {
                                    "type": "image_url",
                                    "image_url": {"url": f"data:image/jpeg;base64,{screenshot.base64_data}"},
                                },
                            ],
                        }
                    ],
                    temperature=0.1,
                    max_tokens=2048,
                ),
                timeout=60,
            )

        result_text = response.choices[0].message.content or ""
        logger.info(f"[ToolPlayer] LLM analysis result: {result_text[:200]}")
        return result_text

    except asyncio.TimeoutError:
        logger.error("[ToolPlayer] LLM screenshot analysis timed out")
        return ""
    except Exception as e:
        logger.error(f"[ToolPlayer] LLM screenshot analysis failed: {e}")
        return ""


async def analyze_step_and_screen(player, arguments: dict) -> dict:
    """一次 LLM 调用判断步骤是否弹窗相关 + 当前屏幕是否有弹窗。"""
    try:
        message_text = arguments.get("message", "") if isinstance(arguments, dict) else str(arguments)
        screenshot = player.device.get_screenshot(save_to_report=True)
        img_width = screenshot.width
        img_height = screenshot.height

        prompt = f"""请分析以下操作步骤描述和当前屏幕截图，回答两个问题。

问题1：该操作步骤是否与"关闭弹窗/对话框/弹窗广告/系统弹窗/权限申请弹窗"相关？
操作描述：{message_text}

问题2：当前屏幕截图是否存在弹窗（对话框、弹窗广告、系统权限请求、提示框等）？

请按以下JSON格式回答（只返回JSON，不要包含其他文字）：
{{
    "is_popup_operation": true或false,
    "has_popup": true或false,
    "popup_type": "如果存在弹窗，填写弹窗类型；否则填空字符串",
    "close_x": 如果存在弹窗，填写处理该弹窗需要点击的按钮的X坐标（0-1000归一化）；否则填0,
    "close_y": 如果存在弹窗，填写处理该弹窗需要点击的按钮的Y坐标（0-1000归一化）；否则填0
}}"""

        response_text = await analyze_screenshot_with_llm(player, prompt)
        if not response_text:
            return {"is_popup_operation": False, "has_popup": False, "device_x": 0, "device_y": 0, "popup_type": ""}

        json_start = response_text.find("{")
        json_end = response_text.rfind("}") + 1
        if json_start >= 0 and json_end > json_start:
            json_str = response_text[json_start:json_end]
            result = json.loads(json_str)

            close_x = result.get("close_x", 0)
            close_y = result.get("close_y", 0)
            device_x = int(close_x / 1000 * img_width) if close_x else 0
            device_y = int(close_y / 1000 * img_height) if close_y else 0
            device_x = max(0, min(device_x, img_width - 1))
            device_y = max(0, min(device_y, img_height - 1))

            logger.info(
                f"[ToolPlayer] Step analysis: is_popup={result.get('is_popup_operation')}, "
                f"has_popup={result.get('has_popup')}, "
                f"popup_type={result.get('popup_type')}, "
                f"device=({device_x}, {device_y})"
            )
            return {
                "is_popup_operation": result.get("is_popup_operation", False),
                "has_popup": result.get("has_popup", False),
                "device_x": device_x,
                "device_y": device_y,
                "popup_type": result.get("popup_type", ""),
            }

        return {"is_popup_operation": False, "has_popup": False, "device_x": 0, "device_y": 0, "popup_type": ""}

    except json.JSONDecodeError as e:
        logger.warning(f"[ToolPlayer] Failed to parse step and screen analysis JSON: {e}")
        return {"is_popup_operation": False, "has_popup": False, "device_x": 0, "device_y": 0, "popup_type": ""}
    except Exception as e:
        logger.warning(f"[ToolPlayer] _analyze_step_and_screen failed: {e}")
        return {"is_popup_operation": False, "has_popup": False, "device_x": 0, "device_y": 0, "popup_type": ""}


async def retry_failed_step(player, failed_step_index: int) -> bool:
    """重试失败的回放步骤。"""
    try:
        if not player._current_session or failed_step_index >= len(player._current_session.recordings):
            logger.error(f"[ToolPlayer] Invalid failed_step_index: {failed_step_index}")
            return False

        original_recording = player._current_session.recordings[failed_step_index]
        tool_name = original_recording.get("tool_name", "")
        arguments = original_recording.get("arguments", {})
        click_caches = original_recording.get("click_caches")

        # 跳过无需回放的工具
        if tool_name in player.SKIP_REPLAY_TOOLS:
            logger.info(f"[ToolPlayer] 跳过重试工具: {tool_name}")
            return True

        logger.info(f"[ToolPlayer] Retrying step {failed_step_index}: {tool_name}({arguments})")

        retry_result = await execute_tool_async(player, tool_name, arguments, click_caches)

        is_success = True
        if tool_name in ("execute", "delegate_skill"):
            try:
                result_data = json.loads(retry_result) if retry_result.startswith("{") else {}
                if result_data.get("replan_required", False):
                    is_success = False
            except json.JSONDecodeError:
                if any(keyword in retry_result for keyword in player.FAILURE_KEYWORDS):
                    is_success = False

        playback_record = {
            "order": original_recording.get("order", failed_step_index),
            "tool_name": tool_name,
            "arguments": arguments,
            "result": retry_result,
            "timestamp": original_recording.get("timestamp", ""),
            "click_caches": click_caches,
            "is_played": True,
            "is_retry": True,
        }

        if failed_step_index < len(player._current_recordings):
            player._current_recordings[failed_step_index] = playback_record
        else:
            player._current_recordings.append(playback_record)

        logger.info(f"[ToolPlayer] Retry step {failed_step_index}: {'SUCCESS' if is_success else 'FAILED'}")
        return is_success

    except Exception as e:
        logger.error(f"[ToolPlayer] Retry failed step {failed_step_index} error: {e}")
        return False


async def try_resolve_step_failure(player, failed_step_index: int, recording: dict, arguments: dict) -> str:
    """尝试通过弹窗处理解决步骤失败。

    Returns: "skip" | "retry_success" | "failed"
    """
    if not player.popup_config.enabled:
        return "failed"

    if player.popup_config.skip_popup_steps:
        analysis = await analyze_step_and_screen(player, arguments)
        if analysis.get("is_popup_operation") and (
            not analysis.get("has_popup") or (analysis.get("device_x") == 0 and analysis.get("device_y") == 0)
        ):
            await player._skip_popup_step(recording, failed_step_index)
            return "skip"

    handled = await player._handle_unexpected_popup(failed_step_index)
    if handled:
        return "retry_success"

    return "failed"
