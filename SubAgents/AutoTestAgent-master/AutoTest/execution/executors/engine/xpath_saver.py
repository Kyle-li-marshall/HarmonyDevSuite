"""XPath/click 缓存保存：单点/双点/矩形/文本工具的坐标与元素缓存。"""

from dataclasses import dataclass
import re
from typing import Any

from AutoTest.common.logger import logger
from AutoTest.common.runtime import runtime as agent_registry
from AutoTest.common.utils import normalize_coord

# 搜索框/输入框场景关键字：命中此类场景时强制使用完整层级路径 xpath，
# 避免记录到搜索历史/热搜/联想词等动态内容的 text-based xpath
_SEARCH_BOX_KEYWORDS = ("搜索框", "输入框", "搜索栏")

# 与 tool_recorder 中的正则保持一致：匹配成对引号包围的内容
_QUOTED_CONTENT_PATTERN = re.compile(r'(?:"([^"]+)"|“([^”]+)”|‘([^’]+)’)(?:文字)?')


@dataclass
class RecordingContext:
    """录制所需的引擎只读快照（替代原先传入 engine 实例）。"""

    current_screenshot: Any = None
    current_layout_data: str | None = None
    current_task: str = ""
    distance_threshold: int = 100
    # 日志前缀的 agent 标识：由引擎注入（HypiumMCPAgent / SkillSubAgent），区分两 agent 的缓存录制日志
    log_tag: str = "HypiumMCPAgent"


def _is_search_box_scenario(ctx: RecordingContext) -> bool:
    """判定当前是否为搜索框/输入框场景。

    基于当前任务文本（外层 execute 的 message）检测搜索框/输入框关键字。
    此类场景下点击命中的往往是搜索历史/热搜/联想词等动态内容，
    其 text-based xpath 不可靠，应使用完整层级路径 xpath。
    """
    return any(kw in ctx.current_task for kw in _SEARCH_BOX_KEYWORDS)


def _desensitize_log(ctx, log) -> str:
    """对搜索框/输入框场景的 log 进行脱敏。

    将成对引号（英文"/中文“”/英文'）包围的具体内容统一替换为"文字"。
    非搜索框场景原样返回。
    """
    if not log or not isinstance(log, str):
        return log
    if not _is_search_box_scenario(ctx):
        return log
    return _QUOTED_CONTENT_PATTERN.sub("文字", log)


def save_click_info(ctx, tool_name: str, args: dict) -> None:
    """根据工具类型分发到对应的缓存保存逻辑。"""
    single_point_tools = ["click", "double_click", "long_click"]
    dual_point_tools = ["drag", "swipe"]
    rect_tools = ["pinch_in", "pinch_out"]
    text_tools = ["input_text", "clear_text"]

    screen_width = 1216
    screen_height = 2688
    if ctx.current_screenshot:
        screen_width = ctx.current_screenshot.width
        screen_height = ctx.current_screenshot.height

    try:
        if tool_name in single_point_tools:
            save_single_point_xpath(ctx, tool_name, args, screen_width, screen_height)
        elif tool_name in dual_point_tools:
            save_dual_point_xpath(ctx, tool_name, args, screen_width, screen_height)
        elif tool_name in rect_tools:
            save_rect_xpath(ctx, tool_name, args, screen_width, screen_height)
        elif tool_name in text_tools:
            save_text_cache(ctx, tool_name, args)
        elif tool_name == "run_skill_script":
            save_skill_script_cache(ctx, tool_name, args)
    except Exception as e:
        logger.warning(f"[{ctx.log_tag}] Failed to generate click cache: {e}")


def save_single_point_xpath(ctx, tool_name: str, args: dict, screen_width: int, screen_height: int) -> None:
    """为单点工具（click, double_click, long_click）保存 xpath。"""
    pos = args.get("pos")
    if pos is not None and len(pos) == 2:
        x, y = pos[0], pos[1]
    else:
        x = args.get("x")
        y = args.get("y")
    target_text = str(args.get("target_text", "") or "").strip()
    if x is None or y is None:
        return

    normalized_x = normalize_coord(x)
    normalized_y = normalize_coord(y)
    scaled_x = int(normalized_x * screen_width)
    scaled_y = int(normalized_y * screen_height)

    agent_registry.set_last_click_info(scaled_x, scaled_y, tool_name)
    logger.info(
        f"[{ctx.log_tag}] Saved click info: ({scaled_x}, {scaled_y}), "
        f"normalized=({normalized_x:.2f}, {normalized_y:.2f}), "
        f"screen={screen_width}x{screen_height}, action={tool_name}"
    )

    if not ctx.current_layout_data:
        return

    from AutoTest.execution.memory.xpath_cache import LayoutToXPath

    layout = LayoutToXPath(ctx.current_layout_data)
    element = layout.find_element_at(scaled_x, scaled_y, target_text=target_text)

    if element:
        distance = element.distance_to_point(scaled_x, scaled_y)
        # 搜索框/输入框场景：命中元素通常是搜索历史/热搜/联想词等动态内容，
        # 其 text-based xpath（如 //Text[@text='xxx']）在回放时不可靠，
        # 此类场景强制使用完整层级路径 xpath（如 /orgRoot/root/.../Text）
        is_search_box_scenario = _is_search_box_scenario(ctx)
        if is_search_box_scenario:
            xpath = layout.to_full_xpath(element)
            logger.info(f"[{ctx.log_tag}] Search-box scenario detected, using full-path xpath: {xpath}")
        else:
            xpath = layout.to_xpath(element)

        click_cache = {
            "action": tool_name,
            "xpath": xpath if xpath else None,
            "element_type": element.element_type,
            "element_text": element.text,
            "element_id": element.id,
            "element_bounds": element.bounds,
            "target_text": target_text,
            "log": _desensitize_log(ctx, str(args.get("log", "") or "")),
            "click_x": scaled_x,
            "click_y": scaled_y,
            "distance": round(distance, 2),
            "use_xpath": distance <= ctx.distance_threshold and bool(xpath),
        }
        agent_registry.set_last_click_caches(click_cache)
        logger.info(
            f"[{ctx.log_tag}] Saved click_cache: action={tool_name}, "
            f"xpath={xpath}, distance={distance:.2f}px, "
            f"use_xpath={distance <= ctx.distance_threshold and bool(xpath)}, "
            f"search_box_scenario={is_search_box_scenario}"
        )
    else:
        click_cache = {
            "action": tool_name,
            "xpath": None,
            "element_type": None,
            "element_text": None,
            "element_id": None,
            "element_bounds": None,
            "target_text": target_text,
            "log": _desensitize_log(ctx, str(args.get("log", "") or "")),
            "click_x": scaled_x,
            "click_y": scaled_y,
            "distance": None,
            "use_xpath": False,
        }
        agent_registry.set_last_click_caches(click_cache)
        logger.info(
            f"[{ctx.log_tag}] Saved click_cache WITHOUT element: action={tool_name}, click=({scaled_x}, {scaled_y})"
        )


def save_dual_point_xpath(ctx, tool_name: str, args: dict, screen_width: int, screen_height: int) -> None:
    """为双点工具（drag, swipe）保存起点和终点的 xpath。"""
    start = args.get("start")
    end = args.get("end")
    if start is not None and len(start) == 2:
        start_x, start_y = start[0], start[1]
    else:
        start_x = args.get("start_x")
        start_y = args.get("start_y")
    if end is not None and len(end) == 2:
        end_x, end_y = end[0], end[1]
    else:
        end_x = args.get("end_x")
        end_y = args.get("end_y")
    target_text = str(args.get("target_text", "") or "").strip()

    if None in [start_x, start_y, end_x, end_y]:
        return

    norm_start_x = normalize_coord(start_x)
    norm_start_y = normalize_coord(start_y)
    norm_end_x = normalize_coord(end_x)
    norm_end_y = normalize_coord(end_y)

    scaled_start_x = int(norm_start_x * screen_width)
    scaled_start_y = int(norm_start_y * screen_height)
    scaled_end_x = int(norm_end_x * screen_width)
    scaled_end_y = int(norm_end_y * screen_height)

    agent_registry.set_last_click_info(scaled_start_x, scaled_start_y, tool_name)
    logger.info(
        f"[{ctx.log_tag}] Saved dual-point info: start=({scaled_start_x}, {scaled_start_y}), "
        f"end=({scaled_end_x}, {scaled_end_y}), action={tool_name}"
    )

    if not ctx.current_layout_data:
        return

    from AutoTest.execution.memory.xpath_cache import LayoutToXPath

    layout = LayoutToXPath(ctx.current_layout_data)

    start_element = layout.find_element_at(scaled_start_x, scaled_start_y, target_text=target_text)
    end_element = layout.find_element_at(scaled_end_x, scaled_end_y, target_text=target_text)

    start_xpath = layout.to_xpath(start_element) if start_element else None
    end_xpath = layout.to_xpath(end_element) if end_element else None

    start_distance = start_element.distance_to_point(scaled_start_x, scaled_start_y) if start_element else None
    end_distance = end_element.distance_to_point(scaled_end_x, scaled_end_y) if end_element else None

    click_cache = {
        "action": tool_name,
        "xpath": start_xpath,
        "xpath_end": end_xpath,
        "start_element_type": start_element.element_type if start_element else None,
        "start_element_text": start_element.text if start_element else None,
        "end_element_type": end_element.element_type if end_element else None,
        "end_element_text": end_element.text if end_element else None,
        "start_bounds": start_element.bounds if start_element else None,
        "end_bounds": end_element.bounds if end_element else None,
        "target_text": target_text,
        "log": _desensitize_log(ctx, str(args.get("log", "") or "")),
        "click_x": scaled_start_x,
        "click_y": scaled_start_y,
        "click_x_end": scaled_end_x,
        "click_y_end": scaled_end_y,
        "start_distance": round(start_distance, 2) if start_distance else None,
        "end_distance": round(end_distance, 2) if end_distance else None,
        "use_xpath": (start_distance <= ctx.distance_threshold and bool(start_xpath))
        or (end_distance <= ctx.distance_threshold and bool(end_xpath)),
    }
    agent_registry.set_last_click_caches(click_cache)
    logger.info(
        f"[{ctx.log_tag}] Saved dual-point click_cache: action={tool_name}, "
        f"start_xpath={start_xpath}, end_xpath={end_xpath}, "
        f"start_distance={start_distance:.2f}px, end_distance={end_distance:.2f}px"
    )


def save_rect_xpath(ctx, tool_name: str, args: dict, screen_width: int, screen_height: int) -> None:
    """为矩形工具（pinch_in, pinch_out）保存中心点的 xpath。"""
    left = args.get("left")
    top = args.get("top")
    right = args.get("right")
    bottom = args.get("bottom")
    target_text = str(args.get("target_text", "") or "").strip()

    if None in [left, top, right, bottom]:
        return

    norm_left = normalize_coord(left)
    norm_top = normalize_coord(top)
    norm_right = normalize_coord(right)
    norm_bottom = normalize_coord(bottom)

    scaled_left = int(norm_left * screen_width)
    scaled_top = int(norm_top * screen_height)
    scaled_right = int(norm_right * screen_width)
    scaled_bottom = int(norm_bottom * screen_height)

    center_x = (scaled_left + scaled_right) // 2
    center_y = (scaled_top + scaled_bottom) // 2

    agent_registry.set_last_click_info(center_x, center_y, tool_name)
    logger.info(
        f"[{ctx.log_tag}] Saved rect info: rect=[{scaled_left},{scaled_top}][{scaled_right},{scaled_bottom}], "
        f"center=({center_x}, {center_y}), action={tool_name}"
    )

    if not ctx.current_layout_data:
        return

    from AutoTest.execution.memory.xpath_cache import LayoutToXPath

    layout = LayoutToXPath(ctx.current_layout_data)

    center_element = layout.find_element_at(center_x, center_y, target_text=target_text)
    center_xpath = layout.to_xpath(center_element) if center_element else None
    center_distance = center_element.distance_to_point(center_x, center_y) if center_element else None

    click_cache = {
        "action": tool_name,
        "xpath": center_xpath,
        "rect": {"left": scaled_left, "top": scaled_top, "right": scaled_right, "bottom": scaled_bottom},
        "element_type": center_element.element_type if center_element else None,
        "element_text": center_element.text if center_element else None,
        "element_bounds": center_element.bounds if center_element else None,
        "target_text": target_text,
        "log": _desensitize_log(ctx, str(args.get("log", "") or "")),
        "click_x": center_x,
        "click_y": center_y,
        "distance": round(center_distance, 2) if center_distance else None,
        "use_xpath": center_distance <= ctx.distance_threshold and bool(center_xpath) if center_distance else False,
    }
    agent_registry.set_last_click_caches(click_cache)
    logger.info(
        f"[{ctx.log_tag}] Saved rect click_cache: action={tool_name}, "
        f"center_xpath={center_xpath}, center_distance={center_distance:.2f}px"
    )


def save_text_cache(ctx, tool_name: str, args: dict) -> None:
    """为文本操作工具（input_text, clear_text）保存缓存。"""
    if tool_name == "input_text":
        text = args.get("text", "")
        click_cache = {
            "action": "input_text",
            "text": text,
            "log": _desensitize_log(ctx, str(args.get("log", "") or "")),
            "use_xpath": False,
        }
        agent_registry.set_last_click_caches(click_cache)
        logger.info(f"[{ctx.log_tag}] Saved input_text cache: text={text[:30]}...")
    elif tool_name == "clear_text":
        click_cache = {
            "action": "clear_text",
            "log": _desensitize_log(ctx, str(args.get("log", "") or "")),
            "use_xpath": False,
        }
        agent_registry.set_last_click_caches(click_cache)
        logger.info(f"[{ctx.log_tag}] Saved clear_text cache")


def save_skill_script_cache(ctx, tool_name: str, args: dict) -> None:
    """为 run_skill_script 工具（SkillSubAgent 场景）保存脚本执行缓存。

    子代理调用 run_skill_script 时记录脚本名与参数到 click_caches，
    回放时据此直接执行脚本，无需重跑子代理。coords 与 args 合并后入
    缓存，保证回放与录制实际下发参数一致。
    """
    # 延迟导入：script_runner 所在包的 __init__ 会拉起 agent → engine 链路，
    # 模块级导入将与 engine 形成循环依赖（同 LayoutToXPath 延迟导入先例）
    from AutoTest.execution.executors.skill_sub_agent.script_runner import merge_script_args

    try:
        merged_args = merge_script_args(str(args.get("args", "") or ""), args.get("coords"))
    except ValueError as e:
        logger.warning(f"[{ctx.log_tag}] Invalid coords in run_skill_script: {e}")
        merged_args = str(args.get("args", "") or "")

    click_cache = {
        "action": "run_skill_script",
        "skill_name": args.get("skill_name"),
        "script_name": args.get("script_name"),
        "args": merged_args,
        "timeout": args.get("timeout", 300),
        "log": _desensitize_log(ctx, str(args.get("log", "") or "")),
        "use_xpath": False,
    }
    agent_registry.set_last_click_caches(click_cache)
    logger.info(
        f"[{ctx.log_tag}] Saved run_skill_script cache: "
        f"skill={click_cache['skill_name']}, script={click_cache['script_name']}, args={click_cache['args']}"
    )
