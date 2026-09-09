"""录制坐标直放：跳过执行模型，按缓存坐标调用 MCP 工具。"""

from dataclasses import dataclass
import json
import math
from typing import Any

from AutoTest.common.logger import logger

_SINGLE_POINT_ACTIONS = frozenset({"click", "double_click", "long_click"})
_DUAL_POINT_ACTIONS = frozenset({"drag", "swipe"})
_RECT_ACTIONS = frozenset({"pinch_in", "pinch_out"})
_PINCH_DEFAULT_SCALES = {"pinch_in": 0.4, "pinch_out": 1.6}


@dataclass(frozen=True)
class CoordinateReplayRequest:
    """一次录制坐标直放所需的 MCP 参数、报告动作与结果载荷。"""

    tool_name: str
    mcp_args: dict[str, Any]
    action: dict[str, Any]
    result_payload: dict[str, Any]


@dataclass(frozen=True)
class RecordedCoordinateReplayOutcome:
    """录制坐标直放结果：result 供回放历史保存，action 供报告层取证。"""

    result: str
    action: dict[str, Any]


def _parse_coordinate(value: Any) -> int | None:
    """解析录制缓存中的像素坐标，非法值返回 None。"""
    try:
        coordinate = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(coordinate):
        return None
    return int(coordinate)


def _screen_size(screenshot) -> tuple[int, int] | None:
    """读取当前截图尺寸，坐标换算依赖有效宽高。"""
    try:
        width = int(screenshot.width)
        height = int(screenshot.height)
    except (AttributeError, TypeError, ValueError):
        return None
    if width <= 0 or height <= 0:
        return None
    return width, height


def _normalize(value: int, total: int) -> int:
    """把录制像素坐标转换为 MCP 使用的 0-1000 归一化坐标。"""
    return int((value / total) * 1000)


def _report_action(action_type: str, arguments: dict[str, Any], action_map: dict[str, str] | None) -> dict[str, Any]:
    """构造报告层 do 动作的基础字段。"""
    return {
        "_metadata": "do",
        "action": (action_map or {}).get(action_type, action_type.replace("_", " ").title()),
        "log": arguments.get("message", ""),
    }


def _build_single_point_request(
    sub_cache: dict[str, Any],
    screenshot,
    arguments: dict[str, Any],
    action_map: dict[str, str] | None,
) -> CoordinateReplayRequest | None:
    """构造 click/double_click/long_click 的坐标直放请求。"""
    x = _parse_coordinate(sub_cache.get("click_x"))
    y = _parse_coordinate(sub_cache.get("click_y"))
    size = _screen_size(screenshot)
    if x is None or y is None or size is None:
        return None

    width, height = size
    normalized_x = _normalize(x, width)
    normalized_y = _normalize(y, height)
    action_type = sub_cache["action"]
    action = _report_action(action_type, arguments, action_map)
    action["element"] = [x, y]
    return CoordinateReplayRequest(
        tool_name=action_type,
        mcp_args={"pos": [normalized_x, normalized_y]},
        action=action,
        result_payload={
            "action": action_type,
            "x": x,
            "y": y,
            "normalized_x": normalized_x,
            "normalized_y": normalized_y,
            "replay_mode": "recorded_coordinates",
            "message": f"{action_type.replace('_', ' ').title()} at ({x}, {y}) using recorded coordinates",
        },
    )


def _build_dual_point_request(
    sub_cache: dict[str, Any],
    screenshot,
    arguments: dict[str, Any],
    action_map: dict[str, str] | None,
) -> CoordinateReplayRequest | None:
    """构造 drag/swipe 的起终点坐标直放请求。"""
    start_x = _parse_coordinate(sub_cache.get("click_x"))
    start_y = _parse_coordinate(sub_cache.get("click_y"))
    end_x = _parse_coordinate(sub_cache.get("click_x_end"))
    end_y = _parse_coordinate(sub_cache.get("click_y_end"))
    size = _screen_size(screenshot)
    if None in (start_x, start_y, end_x, end_y) or size is None:
        return None

    width, height = size
    normalized_start = [_normalize(start_x, width), _normalize(start_y, height)]
    normalized_end = [_normalize(end_x, width), _normalize(end_y, height)]
    action_type = sub_cache["action"]
    action = _report_action(action_type, arguments, action_map)
    action["start"] = [start_x, start_y]
    action["end"] = [end_x, end_y]
    return CoordinateReplayRequest(
        tool_name=action_type,
        mcp_args={"start": normalized_start, "end": normalized_end},
        action=action,
        result_payload={
            "action": action_type,
            "start": [start_x, start_y],
            "end": [end_x, end_y],
            "normalized_start": normalized_start,
            "normalized_end": normalized_end,
            "replay_mode": "recorded_coordinates",
            "message": f"{action_type.title()} from ({start_x}, {start_y}) to ({end_x}, {end_y}) using recorded coordinates",
        },
    )


def _build_rect_request(
    sub_cache: dict[str, Any],
    screenshot,
    arguments: dict[str, Any],
    action_map: dict[str, str] | None,
) -> CoordinateReplayRequest | None:
    """构造 pinch_in/pinch_out 的矩形坐标直放请求。"""
    rect = sub_cache.get("rect")
    if not isinstance(rect, dict):
        return None

    left = _parse_coordinate(rect.get("left"))
    top = _parse_coordinate(rect.get("top"))
    right = _parse_coordinate(rect.get("right"))
    bottom = _parse_coordinate(rect.get("bottom"))
    size = _screen_size(screenshot)
    if None in (left, top, right, bottom) or size is None:
        return None

    width, height = size
    action_type = sub_cache["action"]
    scale = sub_cache.get("scale", _PINCH_DEFAULT_SCALES[action_type])
    direction = sub_cache.get("direction", "diagonal")
    normalized_rect = [
        _normalize(left, width),
        _normalize(top, height),
        _normalize(right, width),
        _normalize(bottom, height),
    ]
    action = _report_action(action_type, arguments, action_map)
    action["rect"] = [left, top, right, bottom]
    action["scale"] = scale
    action["direction"] = direction
    return CoordinateReplayRequest(
        tool_name=action_type,
        mcp_args={
            "left": normalized_rect[0],
            "top": normalized_rect[1],
            "right": normalized_rect[2],
            "bottom": normalized_rect[3],
            "scale": scale,
            "direction": direction,
        },
        action=action,
        result_payload={
            "action": action_type,
            "rect": [left, top, right, bottom],
            "normalized_rect": normalized_rect,
            "scale": scale,
            "direction": direction,
            "replay_mode": "recorded_coordinates",
            "message": f"{action_type.replace('_', ' ').title()} using recorded rect [{left},{top}][{right},{bottom}]",
        },
    )


def build_recorded_coordinate_replay(
    sub_cache: dict[str, Any],
    screenshot,
    arguments: dict[str, Any],
    action_map: dict[str, str] | None = None,
) -> CoordinateReplayRequest | None:
    """根据录制缓存构造坐标直放请求；不支持或坐标缺失时返回 None。

    Args:
        sub_cache: 单个 UI 子步骤录制缓存。
        screenshot: 当前截图，用于像素坐标到 0-1000 坐标换算。
        arguments: 外层工具参数，报告动作复用其中 message。
        action_map: 工具名到报告动作名的映射。

    Returns:
        可执行的坐标直放请求；无法安全构造时返回 None。
    """
    if sub_cache.get("use_xpath") is not False:
        return None

    action_type = sub_cache.get("action")
    if action_type in _SINGLE_POINT_ACTIONS:
        return _build_single_point_request(sub_cache, screenshot, arguments, action_map)
    if action_type in _DUAL_POINT_ACTIONS:
        return _build_dual_point_request(sub_cache, screenshot, arguments, action_map)
    if action_type in _RECT_ACTIONS:
        return _build_rect_request(sub_cache, screenshot, arguments, action_map)
    return None


def replay_step_by_recorded_coordinates(
    player,
    sub_cache: dict[str, Any],
    screenshot,
    arguments: dict[str, Any],
) -> RecordedCoordinateReplayOutcome | None:
    """按录制坐标直接调用 MCP 工具，成功时返回结果与报告动作。

    Args:
        player: ToolPlayer 实例。
        sub_cache: 单个 UI 子步骤录制缓存。
        screenshot: 当前截图，用于坐标换算。
        arguments: 外层工具参数。

    Returns:
        MCP 调用成功时返回直放结果；不支持、缺坐标或 MCP 失败时返回 None。
    """
    request = build_recorded_coordinate_replay(
        sub_cache,
        screenshot,
        arguments,
        action_map=getattr(player, "ACTION_MAP", None),
    )
    if request is None:
        logger.info("[ToolPlayer] Recorded coordinate replay unavailable, fallback to executor")
        return None

    logger.info(f"[ToolPlayer] Recorded coordinate replay: {request.tool_name}({request.mcp_args})")
    mcp_result = player._call_mcp_tool(request.tool_name, request.mcp_args)
    if not mcp_result:
        logger.warning(f"[ToolPlayer] Recorded coordinate MCP {request.tool_name} failed, fallback to executor")
        return None

    return RecordedCoordinateReplayOutcome(
        result=json.dumps(request.result_payload, ensure_ascii=False),
        action=request.action,
    )
