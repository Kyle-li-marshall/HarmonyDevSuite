"""回放弹窗处理：检测弹窗、点击关闭、跳过弹窗步骤。"""

import asyncio
import json
import time

from AutoTest.common.logger import logger


def ensure_first_verify_screenshot(player, tool_name: str, screenshot) -> None:
    """首次 verify 前将当前截图附加到 step 0。"""
    if tool_name != "verify" or player._current_index != 0:
        return

    if not player.report_generator or not screenshot:
        return

    step_content = getattr(player.report_generator, "step_content", None)
    if not step_content:
        return

    first_step = step_content[0]
    if getattr(first_step, "screenshot_path", ""):
        return

    first_step.screenshot_path = screenshot.screenshot_path
    first_step.timestamp = time.time()

    if not getattr(first_step, "step_type", ""):
        first_step.step_type = "task"

    logger.info(f"[ToolPlayer] Attached initial screenshot to step 0 before first verify: {screenshot.screenshot_path}")


async def is_popup_still_exists(player) -> dict | None:
    """通过 LLM 截图分析判断屏幕上是否仍存在弹窗。"""
    try:
        screenshot = player.device.get_screenshot(save_to_report=True)
        img_width = screenshot.width
        img_height = screenshot.height

        prompt = """请仔细分析当前屏幕截图，判断是否存在弹窗（popup/dialog/alert/对话框/弹窗/系统弹窗/广告弹窗）。

请按以下JSON格式回答（只返回JSON，不要包含其他文字）：
如果存在弹窗，请找出处理该弹窗需要点击的按钮的中心坐标（用0-1000的归一化坐标表示，0=最左边/最上边，1000=最右边/最下边）：
{
    "has_popup": true,
    "popup_type": "弹窗类型（如：隐私协议确认、系统权限弹窗、广告弹窗、更新提示、确认对话框等）",
    "action": "需要点击的按钮文本（如：同意、关闭、确定、取消、允许等）",
    "close_x": 按钮中心的X坐标（0-1000范围）,
    "close_y": 按钮中心的Y坐标（0-1000范围）
}
如果不存在弹窗：
{
    "has_popup": false
}"""

        response_text = await player._analyze_screenshot_with_llm(prompt)
        if not response_text:
            return None

        json_start = response_text.find("{")
        json_end = response_text.rfind("}") + 1
        if json_start >= 0 and json_end > json_start:
            json_str = response_text[json_start:json_end]
            result = json.loads(json_str)

            if result.get("has_popup", False):
                close_x = result.get("close_x")
                close_y = result.get("close_y")
                device_x = int(close_x / 1000 * img_width) if close_x is not None else 0
                device_y = int(close_y / 1000 * img_height) if close_y is not None else 0
                device_x = max(0, min(device_x, img_width - 1))
                device_y = max(0, min(device_y, img_height - 1))
                action = result.get("action", "关闭")
                logger.warning(
                    f"[ToolPlayer] Popup detected: type={result.get('popup_type')}, "
                    f"action={action}, "
                    f"normalized ({close_x}, {close_y}) "
                    f"-> device ({device_x}, {device_y}), "
                    f"device={img_width}x{img_height}"
                )
                player._popup_stats["detected"] += 1
                return {
                    "popup_type": result.get("popup_type", "unknown"),
                    "action": action,
                    "device_x": device_x,
                    "device_y": device_y,
                }
            else:
                logger.info("[ToolPlayer] No popup detected on screen")
                return None

        logger.warning("[ToolPlayer] Failed to parse popup detection response")
        return None

    except json.JSONDecodeError as e:
        logger.warning(f"[ToolPlayer] Failed to parse popup detection JSON: {e}")
        return None
    except Exception as e:
        logger.warning(f"[ToolPlayer] _is_popup_still_exists failed: {e}")
        return None


async def handle_unexpected_popup(player, failed_step_index: int) -> bool:
    """检测并处理意外弹窗，然后重试失败步骤。"""
    if not player.popup_config.enabled:
        logger.info("[ToolPlayer] Popup handling disabled, skipping")
        return False

    max_attempts = player.popup_config.max_retry_attempts
    logger.warning(
        f"[ToolPlayer] Checking for unexpected popup (step {failed_step_index}, max_attempts={max_attempts})"
    )

    for attempt in range(max_attempts):
        popup_info = await is_popup_still_exists(player)
        if popup_info is None:
            logger.info("[ToolPlayer] No popup detected, cannot handle")
            return False

        device_x = popup_info.get("device_x")
        device_y = popup_info.get("device_y")
        action = popup_info.get("action", "关闭")

        logger.warning(
            f"[ToolPlayer] Attempt {attempt + 1}/{max_attempts}: Handling popup - "
            f"type={popup_info.get('popup_type')}, "
            f"action={action}, "
            f"device at ({device_x}, {device_y})"
        )

        try:
            if device_x is not None and device_y is not None:
                await tap_at_coordinates(player, device_x, device_y)
            else:
                logger.warning("[ToolPlayer] No close coordinates from LLM, falling back to go_back")
                await player._execute_tool_async("go_back", {})

            await asyncio.sleep(1)

            verify_result = await is_popup_still_exists(player)
            if verify_result is None:
                logger.warning(f"[ToolPlayer] Popup closed successfully on attempt {attempt + 1}")
                player._popup_stats["closed"] += 1

                retry_success = await player._retry_failed_step(failed_step_index)
                if retry_success:
                    player._popup_stats["retry_success"] += 1
                    logger.warning("[ToolPlayer] Retry succeeded after popup handling")
                    return True
                else:
                    player._popup_stats["retry_failed"] += 1
                    logger.warning("[ToolPlayer] Retry failed after popup handling")
                    return False
            else:
                logger.warning(f"[ToolPlayer] Popup still exists after attempt {attempt + 1}, retrying...")

        except Exception as e:
            logger.error(f"[ToolPlayer] Failed to close popup on attempt {attempt + 1}: {e}")

    logger.warning(f"[ToolPlayer] Failed to handle popup after {max_attempts} attempts")
    return False


async def tap_at_coordinates(player, device_x: int, device_y: int):
    """在预计算的设备像素坐标处点击。"""
    try:
        logger.info(f"[ToolPlayer] Tapping at device ({device_x}, {device_y})")
        player.device.tap(device_x, device_y)
    except Exception as e:
        logger.error(f"[ToolPlayer] _tap_at_coordinates failed: {e}")
        raise


async def skip_popup_step(player, recording: dict, step_index: int) -> bool:
    """弹窗不再存在时跳过弹窗相关步骤。"""
    message_text = (
        recording.get("arguments", {}).get("message", "")
        if isinstance(recording.get("arguments"), dict)
        else str(recording.get("arguments", ""))
    )
    logger.info(
        f"[ToolPlayer] Skipping popup step {step_index}: LLM confirmed popup no longer exists (message: {message_text[:80]})"
    )
    player._popup_stats["skipped"] += 1

    recording["is_played"] = True
    recording["is_skipped"] = True
    recording["result"] = "[SKIPPED] Popup no longer exists, step skipped"

    return True
