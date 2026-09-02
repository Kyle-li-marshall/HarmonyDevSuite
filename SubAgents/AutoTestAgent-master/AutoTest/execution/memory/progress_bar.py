"""视频进度条回放：识别「唤起进度条获取坐标 + swipe」两步模式并刷新拖动坐标。"""

import json
import re
from typing import Any

from AutoTest.common.logger import logger
from AutoTest.execution.tools.mcp_tools.registry import TOOL_REGISTRY


def is_progress_bar_capture_message(message: str | None) -> bool:
    """判断 execute 指令是否为「唤起进度条并获取坐标」类操作。

    这类操作在录制时会返回进度条坐标（x1/y1/x2/y2/x3/y3），但回放时按
    click_caches 的 xpath 回放只会点击、不会返回坐标，需要特殊处理。
    """
    if not message:
        return False
    return (
        "进度条" in message
        and ("唤起" in message or "获取" in message)
        and ("x1" in message or "x2" in message or "x3" in message)
    )


# 进度条拖动脚本名：出现该脚本的子步骤必然依赖新鲜的进度条坐标
_PROGRESS_BAR_SWIPE_SCRIPT = "swipe_video_progress_bar.py"

# 单点 UI 操作：可作为「唤起进度条」的子步骤动作
_INVOKE_ACTION_TOOLS = ("click", "double_click", "long_click")


async def refresh_progress_bar_args_for_skill_steps(player, click_caches: list[dict], record: dict) -> None:
    """刷新 delegate_skill 子步骤中「唤起进度条 + swipe 脚本」模式的拖动坐标。

    SkillSubAgent 场景下，进度条拖动的常见录制模式是 click_caches 中
    第 j 个子步骤为 UI 操作「点击视频画面唤起进度条」，第 j+1 个子步骤为
    run_skill_script swipe_video_progress_bar.py <坐标参数>。回放时进度条
    当前位置可能与录制时不同，沿用录制时的硬编码坐标会拖错位置。

    处理方式与旧版顶层「execute + run_skill_script 连续两步」模式一致：
    先实际执行「唤起+获取坐标」（复用 execute 工具，由执行模型基于当前
    屏幕分析），用最新坐标替换 swipe 脚本参数；被替代的 UI 子步骤打上
    ``_progress_bar_capture_handled`` 标记，回放循环据此跳过，避免重复唤起。

    Args:
        player: ToolPlayer 实例。
        click_caches: delegate_skill 记录的子步骤缓存列表（原地更新）。
        record: 当前 delegate_skill 录制记录（提供录制时的 result 做坐标语义匹配）。
    """
    for j in range(len(click_caches) - 1):
        cur_step = click_caches[j] or {}
        next_step = click_caches[j + 1] or {}
        if (
            cur_step.get("action") in _INVOKE_ACTION_TOOLS
            and next_step.get("action") == "run_skill_script"
            and next_step.get("script_name") == _PROGRESS_BAR_SWIPE_SCRIPT
            and not cur_step.get("_progress_bar_capture_handled")
        ):
            logger.info(
                "[ToolPlayer] 检测到 delegate_skill 子步骤中「唤起进度条 + "
                "swipe_video_progress_bar」连续模式，实际执行获取最新进度条坐标"
            )
            invoke_log = cur_step.get("log") or "点击视频画面唤起进度条"
            pb_arguments = {"message": f"{invoke_log}，并获取进度条坐标"}
            try:
                pb_result = await replay_progress_bar_capture(player, pb_arguments)
            except Exception as e:
                logger.warning(f"[ToolPlayer] 进度条坐标获取异常，回退到常规子步骤回放: {e}")
                continue

            new_args = build_swipe_args_from_progress_bar_result(
                pb_result,
                str(record.get("result") or ""),
                str(next_step.get("args") or ""),
            )
            if new_args:
                next_step["args"] = new_args
                logger.info(f"[ToolPlayer] 已用最新进度条坐标更新 swipe 子步骤参数: {new_args}")
            else:
                logger.warning("[ToolPlayer] 未能从 execute 结果解析进度条坐标，swipe 子步骤将沿用录制时的原始参数")
            cur_step["_progress_bar_capture_handled"] = True


async def replay_progress_bar_capture(player, arguments: dict[str, Any]) -> str:
    """实际调用 execute 工具执行「唤起进度条获取坐标」指令。

    回放时 execute 步骤通常按 click_caches 走 xpath 精确回放，只会点击对应控件
    而不会返回进度条坐标。这里直接调用 execute MCP 工具，让执行模型基于当前
    屏幕重新唤起进度条并分析最新坐标，返回与录制时同构的结果（execute 内部会
    自行处理动作上报）。

    Args:
        player: ToolPlayer 实例，用于截图与 MCP 调用。
        arguments: execute 步骤的原始参数。

    Returns:
        execute 工具返回的 JSON 字符串（含 result/steps/success 等字段）。
    """
    try:
        screenshot = player.device.get_screenshot(save_to_report=True)
        player._current_screenshot = screenshot
    except Exception as e:
        logger.warning(f"[ToolPlayer] 进度条坐标获取截图失败: {e}")

    if "execute" not in TOOL_REGISTRY:
        return json.dumps({"error": "execute tool not registered"}, ensure_ascii=False)

    tool_obj = TOOL_REGISTRY["execute"]
    # 追加格式约束，避免模型返回各种自由格式导致坐标解析失败
    fmt_hint = (
        "\n\n请务必严格按以下格式返回坐标（括号内填实际坐标），"
        "每行一组，不要加 markdown 加粗、不要加多余说明：\n"
        "起点坐标 (x1, y1)：(x1值, y1值)\n"
        "终点坐标 (x2, y2)：(x2值, y2值)\n"
        "当前进度坐标 (x3, y3)：(x3值, y3值)"
    )
    pb_arguments = dict(arguments)
    pb_arguments["message"] = arguments.get("message", "") + fmt_hint
    args_json = json.dumps(pb_arguments, ensure_ascii=False)

    from agents.tool import ToolContext
    from agents.usage import Usage

    ctx = ToolContext(
        context={},
        usage=Usage(),
        tool_name="execute",
        tool_call_id="call_execute_progress_bar",
        tool_arguments=args_json,
    )
    try:
        result = await tool_obj.on_invoke_tool(ctx, args_json)
        return str(result) if result is not None else ""
    except Exception as e:
        logger.error(f"[ToolPlayer] 进度条坐标获取(execute)失败: {e}")
        return json.dumps(
            {
                "error": f"execute 调用失败: {str(e)}",
                "replan_required": True,
                "failure_reason": str(e),
                "failed_step": arguments.get("message", ""),
            },
            ensure_ascii=False,
        )


def extract_progress_bar_coords(result_str: str | None) -> dict[str, int] | None:
    """从 execute 结果文本中解析进度条坐标 x1/y1/x2/y2/x3/y3。

    结果可能为 JSON 字符串（含 result 字段）或纯文本，均尝试解析。
    主格式（execute 格式约束输出）：起点坐标 (x1, y1)：(80, 820)
    兜底格式（录制时旧结果）：x1=80, y1=820

    Args:
        result_str: execute 工具返回的结果文本。

    Returns:
        至少包含 x2/y2/x3/y3 的坐标字典；解析不到时返回 None。
    """
    text = result_str or ""
    if text.strip().startswith("{"):
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                text = data.get("result", "") or text
        except json.JSONDecodeError:
            pass
    if not text:
        return None
    coords: dict[str, int] = {}
    # 主格式：起点坐标 (x1, y1)：(80, 820)
    # 冒号与值括号间可能有"约"/"**"等修饰，用 .*? 跳过
    for n in ("1", "2", "3"):
        xk, yk = f"x{n}", f"y{n}"
        m = re.search(rf"{xk}.*?{yk}.*?[：:].*?[\(（]\s*(\d+)\s*[,，]\s*(\d+)\s*[\)）]", text)
        if m:
            coords[xk] = int(m.group(1))
            coords[yk] = int(m.group(2))
    # 兜底格式：x1=80, y1=820（补全主格式未匹配到的坐标）
    for key in ("x1", "y1", "x2", "y2", "x3", "y3"):
        if key in coords:
            continue
        m = re.search(rf"{key}\s*[=：:]\s*(\d+)", text)
        if m:
            coords[key] = int(m.group(1))
    # 至少需要 x2/y2/x3/y3 才能构造 swipe 参数
    if all(k in coords for k in ("x2", "y2", "x3", "y3")):
        return coords
    return None


def build_swipe_args_from_progress_bar_result(
    fresh_result: str, recorded_result: str, original_args: str
) -> str | None:
    """根据 execute 返回的最新进度条坐标，构造 swipe_video_progress_bar 脚本参数。

    录制时 swipe 参数顺序为 <from_x from_y to_x to_y>（from 为拖动起点，通常是
    当前播放位置；to 为拖动终点，即进度条起点或终点）。通过将录制时的参数值与
    录制时获取的坐标做匹配，确定每个参数对应的进度条坐标语义，再用最新坐标替换，
    保证回放时拖动到正确的终点。

    匹配失败时退化为「当前进度 -> 终点」的常见模式（快进到终点）。

    Args:
        fresh_result: execute 重新调用后的最新结果文本。
        recorded_result: 录制时的原始 execute 结果文本。
        original_args: 录制时 swipe 脚本的参数串。

    Returns:
        替换后的新参数串；最新结果不可解析时返回 None。
    """
    fresh = extract_progress_bar_coords(fresh_result)
    if not fresh:
        return None
    # 退化模式：当前播放位置 -> 进度条终点
    fallback = f"{fresh['x3']} {fresh['y3']} {fresh['x2']} {fresh['y2']}"

    recorded = extract_progress_bar_coords(recorded_result)
    if not recorded or not original_args:
        return fallback

    parts = original_args.split()
    if len(parts) != 4:
        return fallback
    try:
        vals = [int(p) for p in parts]
    except ValueError:
        return fallback

    # 三个进度条坐标点：起点 / 终点 / 当前播放位置
    rec_pts = [
        ("x1", recorded["x1"], recorded["y1"]),
        ("x2", recorded["x2"], recorded["y2"]),
        ("x3", recorded["x3"], recorded["y3"]),
    ]
    fresh_pts = {
        "x1": (fresh["x1"], fresh["y1"]),
        "x2": (fresh["x2"], fresh["y2"]),
        "x3": (fresh["x3"], fresh["y3"]),
    }

    def map_point(px: int) -> str | None:
        for key, rx, _ry in rec_pts:
            if rx == px:
                fx, fy = fresh_pts[key]
                return f"{fx} {fy}"
        return None

    # 参数第 1、3 位为 x 坐标，按 x 值匹配进度条坐标语义
    p1 = map_point(vals[0])
    p2 = map_point(vals[2])
    if p1 and p2:
        return f"{p1} {p2}"
    return fallback
