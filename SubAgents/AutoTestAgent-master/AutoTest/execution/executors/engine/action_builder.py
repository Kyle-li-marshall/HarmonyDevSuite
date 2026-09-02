"""tool_call 列表 → 像素 action dict（GLM_ACTION 报告格式适配）。

视觉与 DOM 感知路径共用；坐标为 0-1000 归一化，按工具类型换算为像素。
"""

from typing import Any

from AutoTest.common.logger import logger
from AutoTest.common.utils import normalize_coord, parse_tool_arguments

_ACTION_MAP = {
    "click": "Tap",
    "double_click": "Double Tap",
    "long_click": "Long Press",
    "drag": "Drag",
    "swipe": "Swipe",
    "pinch_in": "Pinch In",
    "pinch_out": "Pinch Out",
}


def build_action_from_tool_calls(tool_calls: list[dict[str, Any]] | None, screenshot) -> dict[str, Any]:
    """把 tool_call 列表首条解析为像素 action dict（供报告/下游使用）。"""
    action: dict[str, Any] = {"_metadata": "do", "action": "Unknown"}

    if not tool_calls:
        return action

    tc = tool_calls[0]
    tool_name = tc.get("function", {}).get("name", "unknown")
    tool_args = tc.get("function", {}).get("arguments", "{}")

    args_dict = parse_tool_arguments(tool_args)
    if args_dict is None:
        # arguments 非法 JSON（轻量修复仍失败）：返回默认 action，不中断单步；
        # 工具执行侧会反馈 Invalid JSON arguments 供模型自我纠正
        logger.warning(f"[ActionBuilder] tool args 解析失败: {tool_name} args: {tool_args}")
        return action

    log_param = args_dict.pop("log", None)
    if log_param:
        action["log"] = log_param

    action["action"] = _ACTION_MAP.get(tool_name, tool_name.title())

    if screenshot:
        screen_width = screenshot.width
        screen_height = screenshot.height

        if tool_name in ["click", "double_click", "long_click"]:
            # 新版 hypium_mcp SDK 入参为 pos: [x, y]；兼容旧版 x/y
            pos = args_dict.get("pos")
            if pos is not None and len(pos) == 2:
                x = normalize_coord(pos[0])
                y = normalize_coord(pos[1])
            elif "x" in args_dict and "y" in args_dict:
                x = normalize_coord(args_dict["x"])
                y = normalize_coord(args_dict["y"])
            else:
                x = y = None
            if x is not None and y is not None:
                action["element"] = [int(float(x) * screen_width), int(float(y) * screen_height)]

        elif tool_name in ["drag", "swipe"]:
            # 新版 hypium_mcp SDK 入参为 start: [x, y] / end: [x, y]；兼容旧版 start_x/start_y/end_x/end_y
            start = args_dict.get("start")
            end = args_dict.get("end")
            if start is not None and len(start) == 2 and end is not None and len(end) == 2:
                start_x = normalize_coord(start[0])
                start_y = normalize_coord(start[1])
                end_x = normalize_coord(end[0])
                end_y = normalize_coord(end[1])
            elif all(k in args_dict for k in ["start_x", "start_y", "end_x", "end_y"]):
                start_x = normalize_coord(args_dict["start_x"])
                start_y = normalize_coord(args_dict["start_y"])
                end_x = normalize_coord(args_dict["end_x"])
                end_y = normalize_coord(args_dict["end_y"])
            else:
                start_x = start_y = end_x = end_y = None
            if None not in [start_x, start_y, end_x, end_y]:
                action["start"] = [int(float(start_x) * screen_width), int(float(start_y) * screen_height)]
                action["end"] = [int(float(end_x) * screen_width), int(float(end_y) * screen_height)]

        elif tool_name in ["pinch_in", "pinch_out"]:
            # rect: [left_px, top_px, right_px, bottom_px]
            if all(k in args_dict for k in ["left", "top", "right", "bottom"]):
                left = normalize_coord(args_dict["left"])
                top = normalize_coord(args_dict["top"])
                right = normalize_coord(args_dict["right"])
                bottom = normalize_coord(args_dict["bottom"])
                action["rect"] = [
                    int(left * screen_width),
                    int(top * screen_height),
                    int(right * screen_width),
                    int(bottom * screen_height),
                ]
            action["scale"] = args_dict.get("scale", 0.4 if tool_name == "pinch_in" else 1.6)
            action["direction"] = args_dict.get("direction", "diagonal")

    return action
