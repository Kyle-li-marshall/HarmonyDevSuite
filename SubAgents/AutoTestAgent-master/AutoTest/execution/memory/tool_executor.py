"""回放工具执行：单步/多步缓存回放、动作上报。"""

import asyncio
from datetime import datetime
import json
import time
from typing import Any

from AutoTest.common.logger import logger
from AutoTest.common.types.reporter_types import TimeCalculate
from AutoTest.execution.memory.recorded_coordinate_replay import replay_step_by_recorded_coordinates
from AutoTest.execution.tools.mcp_tools.registry import TOOL_REGISTRY

try:
    from hypium import BY
except ImportError:
    BY = None

# UI 操作类子步骤：run_skill_script 紧跟此类操作时，回放前等待 5 秒
# 模拟录制时模型决策耗时（时效性控件消失），同旧版顶层等待逻辑
_UI_ACTION_TOOLS = (
    "click",
    "double_click",
    "long_click",
    "drag",
    "swipe",
    "pinch_in",
    "pinch_out",
    "input_text",
    "clear_text",
)

# UI 动作上报 post 截图前的页面稳定等待：MCP 返回时跳转/动画可能未完成，
# 立即取证会把旧页面挂上时间线，verify 按步骤取图时误判失败
_POST_ACTION_SETTLE_SECONDS = 2


async def execute_tool_async(
    player, tool_name: str, arguments: dict[str, Any], click_caches: list[dict[str, Any]] | None = None
) -> str:
    """执行单个工具调用。"""
    logger.info(f"[ToolPlayer] #{player._current_index + 1}: {tool_name}({arguments})")
    if click_caches:
        logger.info(
            f"[ToolPlayer]   click_caches: {len(click_caches)} sub-steps, "
            f"actions={[c.get('action') for c in click_caches if c]}, "
            f"use_xpath_flags={[c.get('use_xpath') for c in click_caches if c]}"
        )

    tool_start_time = datetime.now()
    result = None

    screenshot = player.device.get_screenshot(save_to_report=True)
    player._current_screenshot = screenshot
    player._ensure_first_verify_screenshot(tool_name, screenshot)

    # === execute/delegate_skill 工具的多步缓存回放 ===
    # 当 execute 工具在录制阶段触发了 Executor 内部的多步 click 时，
    # click_caches 列表按顺序记录了每一步的缓存。
    # delegate_skill（SkillSubAgent）同理：子代理内部的 UI 操作与
    # run_skill_script 调用都按顺序记录在 click_caches 中。
    # 回放时按顺序执行所有子步骤：
    #   - use_xpath=True 的子步骤走 xpath 精确回放
    #   - use_xpath=False 的 UI 子步骤优先按录制坐标直放，失败再交给执行 agent
    #   - run_skill_script 子步骤直接执行技能脚本（不重跑子代理）
    # 失败处理：中间步骤失败继续执行后续；最后一步失败则中断。
    if tool_name in ("execute", "delegate_skill") and click_caches and len(click_caches) > 0:
        logger.info(f"[ToolPlayer] {tool_name} 多步缓存回放: {len(click_caches)} 个子步骤")
        sub_results = []
        last_error = None
        total = len(click_caches)
        # click_caches 只有 1 个子步骤时视为单步操作：
        # 回放时优先用外层 message（用户原始意图），而非 target_text
        is_single_step = total == 1

        for idx, sub_cache in enumerate(click_caches):
            is_last_step = idx == total - 1
            step_desc = (
                f"子步骤 {idx + 1}/{total}: "
                f"action={sub_cache.get('action')}, "
                f"use_xpath={sub_cache.get('use_xpath')}, "
                f"is_last={is_last_step}"
            )
            logger.info(f"[ToolPlayer]   {step_desc}")

            # 进度条坐标获取子步骤已由 replay_progress_bar_capture 单独回放，跳过
            if sub_cache.get("_progress_bar_capture_handled"):
                logger.info(f"[ToolPlayer]   子步骤 {idx + 1} 进度条坐标获取已单独回放，跳过")
                sub_results.append(
                    json.dumps(
                        {"action": "skip", "message": "进度条坐标获取已由 execute 单独回放"},
                        ensure_ascii=False,
                    )
                )
                continue

            # 每个子步骤前重新截图，保证 xpath 查找基于最新 UI
            try:
                screenshot = player.device.get_screenshot(save_to_report=True)
                player._current_screenshot = screenshot
            except Exception as e:
                logger.warning(f"[ToolPlayer]   子步骤 {idx + 1} 截图失败: {e}")

            sub_result = None
            try:
                sub_action = sub_cache.get("action")
                if sub_action == "run_skill_script":
                    # 紧跟 UI 操作的脚本调用等待 5 秒，模拟录制时模型决策耗时，
                    # 避免脚本内置逻辑在时效性控件仍可见时重复命中（同旧版
                    # 「run_skill_script 紧跟 execute」的等待逻辑）
                    prev_cache = click_caches[idx - 1] if idx > 0 else None
                    if prev_cache and prev_cache.get("action") in _UI_ACTION_TOOLS:
                        logger.info("[ToolPlayer]   run_skill_script 紧跟 UI 操作，等待5秒让时效性控件消失")
                        await asyncio.sleep(5)
                    sub_result = await _replay_run_skill_script(player, sub_cache, screenshot, tool_start_time)
                elif sub_action in ("input_text", "clear_text"):
                    # 文本类操作：与单步回放一致，直接走 MCP 执行
                    sub_result = _replay_text_action(player, sub_cache, arguments, screenshot, tool_start_time)
                elif sub_cache.get("use_xpath") and sub_cache.get("xpath"):
                    # 有 xpath，精确回放
                    sub_result = await _replay_single_click_cache(
                        player, sub_cache, screenshot, tool_start_time, arguments
                    )
                    # xpath 回放返回 None 表示查找失败，fallback 到执行 agent 单步执行
                    if sub_result is None:
                        logger.info(f"[ToolPlayer]   子步骤 {idx + 1} xpath 回放失败，fallback 到执行 agent")
                        sub_result = await _replay_step_via_executor(
                            player, sub_cache, arguments, screenshot, is_single_step=is_single_step
                        )
                else:
                    # 信任录制时 use_xpath=False：UI 动作优先按记录坐标直放，避免执行模型开销
                    coordinate_replay = replay_step_by_recorded_coordinates(player, sub_cache, screenshot, arguments)
                    if coordinate_replay:
                        report_action(player, coordinate_replay.action, screenshot, tool_start_time)
                        sub_result = coordinate_replay.result
                    else:
                        sub_result = await _replay_step_via_executor(
                            player, sub_cache, arguments, screenshot, is_single_step=is_single_step
                        )
            except Exception as e:
                logger.warning(f"[ToolPlayer]   子步骤 {idx + 1} 执行异常: {e}")
                sub_result = json.dumps({"error": f"sub-step {idx + 1} exception: {str(e)}"}, ensure_ascii=False)

            sub_results.append(sub_result)

            # 判断本子步骤是否失败
            sub_failed = isinstance(sub_result, str) and ('"error"' in sub_result or sub_result.startswith('{"error"'))

            if sub_failed:
                last_error = sub_result
                logger.warning(
                    f"[ToolPlayer]   子步骤 {idx + 1} 失败"
                    f"{'（最后一步，中断）' if is_last_step else '（中间步骤，继续）'}: "
                    f"{sub_result[:200]}"
                )
                if is_last_step:
                    break
            else:
                logger.info(f"[ToolPlayer]   子步骤 {idx + 1} 完成")

        # 只有最后一个子步骤失败才触发 replan
        replan_required = False
        failure_reason = ""
        failed_step = ""
        last_sub_result = sub_results[-1] if sub_results else None
        if isinstance(last_sub_result, str):
            try:
                last_sr_data = json.loads(last_sub_result)
                if last_sr_data.get("replan_required"):
                    replan_required = True
                    failure_reason = last_sr_data.get("failure_reason", last_sr_data.get("error", ""))
                    failed_step = last_sr_data.get("failed_step", last_sr_data.get("instruction", ""))
            except (json.JSONDecodeError, AttributeError):
                pass

        # 汇总结果：success 只取决于最后一个子步骤是否成功
        last_step_failed = replan_required
        result = json.dumps(
            {
                "action": "execute_replay",
                "steps": total,
                "completed": len(sub_results),
                "success": not last_step_failed,
                "replan_required": replan_required,
                "failure_reason": failure_reason,
                "failed_step": failed_step,
                "history": sub_results,
                "message": f"回放 {tool_name}: 完成 {len(sub_results)}/{total} 步"
                + (f"，最后一步失败: {last_error[:100]}" if last_error else ""),
            },
            ensure_ascii=False,
        )

        logger.info(
            f"[ToolPlayer] {tool_name} 多步回放结束: success={not last_step_failed}, completed={len(sub_results)}/{total}"
        )

    elif (
        click_caches
        and len(click_caches) == 1
        and click_caches[0]
        and click_caches[0].get("use_xpath")
        and click_caches[0].get("xpath")
    ):
        # 单步 xpath 精确回放
        result = await _replay_single_click_cache(player, click_caches[0], screenshot, tool_start_time, arguments)

    elif (
        click_caches
        and len(click_caches) == 1
        and click_caches[0]
        and click_caches[0].get("action") in ("input_text", "clear_text")
    ):
        result = _replay_text_action(player, click_caches[0], arguments, screenshot, tool_start_time)

    elif click_caches and len(click_caches) == 1 and click_caches[0] and click_caches[0].get("use_xpath") is False:
        coordinate_replay = replay_step_by_recorded_coordinates(player, click_caches[0], screenshot, arguments)
        if coordinate_replay:
            report_action(player, coordinate_replay.action, screenshot, tool_start_time)
            result = coordinate_replay.result

    if result is None:
        if tool_name not in TOOL_REGISTRY:
            result = f'{{"error": "Tool not found: {tool_name}"}}'
        else:
            try:
                tool_obj = TOOL_REGISTRY[tool_name]
                args_json = json.dumps(arguments)

                from agents.tool import ToolContext
                from agents.usage import Usage

                ctx = ToolContext(
                    context={},
                    usage=Usage(),
                    tool_name=tool_name,
                    tool_call_id=f"call_{tool_name}",
                    tool_arguments=args_json,
                )

                # 根据工具类型生成有描述性的标题，便于验证代理准确选择步骤
                if tool_name == "run_skill_script":
                    script_name = arguments.get("script_name", "")
                    script_args = arguments.get("args", "")
                    action_log = f"执行run_skill_script: {script_name} ({script_args})"
                else:
                    action_log = f"执行{tool_name}工具"

                action = {"_metadata": "do", "action": tool_name, "log": action_log, "element": []}

                if tool_name == "verify":
                    # do_start 先于调用上报：VerifyAgent 构建时间线时已包含 verify
                    # 开始时的最新截图（动作后页面已稳定），可作为"当前页"证据，
                    # 避免取到跳转前的旧 post 截图
                    report_action_start(player, action, screenshot, tool_start_time)
                    try:
                        result = await tool_obj.on_invoke_tool(ctx, args_json)
                        result = str(result) if result is not None else "OK"
                    finally:
                        # 异常也闭合 do 步骤，保证报告成对；保留与旧路径一致的收尾等待
                        time.sleep(3)
                        report_action_end(player, action, tool_start_time)
                else:
                    result = await tool_obj.on_invoke_tool(ctx, args_json)
                    result = str(result) if result is not None else "OK"

                    time.sleep(3)
                    report_action(player, action, screenshot, tool_start_time)
            except Exception as e:
                logger.error(f"[ToolPlayer] {tool_name} failed: {e}")
                result = f'{{"error": "{str(e)}"}}'

    return result or ""


async def _replay_single_click_cache(
    player, sub_cache: dict[str, Any], screenshot, tool_start_time: datetime, arguments: dict[str, Any]
) -> str | None:
    """单个子步骤缓存走 xpath 精确回放。

    供单步回放和 execute 多步回放中的 use_xpath=True 子步骤复用。
    成功时返回 JSON 字符串形式的结果；失败时返回 None，调用方可据此决定是否 fallback。
    """
    action_type = sub_cache.get("action", "click")
    xpath = sub_cache.get("xpath")
    logger.info(
        f"[ToolPlayer] Trying cached xpath: {xpath}, action={action_type} (distance={sub_cache.get('distance')}px)"
    )
    try:
        driver = player._get_driver()
        if not driver:
            logger.warning("[ToolPlayer] Driver not available, fallback to execute")
            return None
        if not BY:
            logger.warning("[ToolPlayer] Hypium BY not available, fallback to execute")
            return None

        component = player._find_best_component_by_xpath(
            driver,
            xpath,
            bounds=sub_cache.get("start_bounds") or sub_cache.get("element_bounds"),
            fallback_x=sub_cache.get("click_x"),
            fallback_y=sub_cache.get("click_y"),
            label="start",
        )
        if not component:
            logger.warning(f"[ToolPlayer] Cached xpath not found: {xpath}, fallback to execute")
            return None

        center = component.getBoundsCenter()
        cx, cy = center.X, center.Y
        logger.info(f"[ToolPlayer] Found component at center ({cx}, {cy})")

        # 通过 MCP 执行操作（坐标需要缩放到 0-1000）
        mcp_tool_name = action_type if action_type != "long_click" else "long_click"
        screen_width = screenshot.width if screenshot else None
        screen_height = screenshot.height if screenshot else None

        def normalize_for_mcp(px: int, py: int) -> tuple[int, int]:
            if screen_width and screen_height:
                normalized_x = int((px / screen_width) * 1000)
                normalized_y = int((py / screen_height) * 1000)
                logger.info(
                    f"[ToolPlayer] Coordinate conversion: ({px}, {py}) -> "
                    f"({normalized_x}, {normalized_y}) for screen {screen_width}x{screen_height}"
                )
                return normalized_x, normalized_y
            logger.warning("[ToolPlayer] No screenshot available for coordinate normalization")
            return int(px), int(py)

        if action_type in ("swipe", "drag"):
            xpath_end = sub_cache.get("xpath_end")
            # 滑动操作直接使用录制坐标，xpath 仅用于验证当前页面
            rec_start_x = sub_cache.get("click_x")
            rec_start_y = sub_cache.get("click_y")
            if rec_start_x is not None and rec_start_y is not None:
                cx, cy = int(float(rec_start_x)), int(float(rec_start_y))
                logger.info(f"[ToolPlayer] Using recorded start ({cx}, {cy})")

            end_x = sub_cache.get("click_x_end")
            end_y = sub_cache.get("click_y_end")
            if end_x is not None and end_y is not None:
                end_x, end_y = int(float(end_x)), int(float(end_y))
                logger.info(f"[ToolPlayer] Using recorded end ({end_x}, {end_y})")
            else:
                logger.warning(f"[ToolPlayer] Missing end coordinate for {action_type}")
                return None

            normalized_start_x, normalized_start_y = normalize_for_mcp(cx, cy)
            normalized_end_x, normalized_end_y = normalize_for_mcp(end_x, end_y)
            # MCP swipe/drag 工具签名：start: Tuple[int,int], end: Tuple[int,int]
            mcp_args = {"start": [normalized_start_x, normalized_start_y], "end": [normalized_end_x, normalized_end_y]}
            mcp_result = player._call_mcp_tool(mcp_tool_name, mcp_args)

            if mcp_result:
                result = json.dumps(
                    {
                        "action": action_type,
                        "start": [cx, cy],
                        "end": [end_x, end_y],
                        "normalized_start": [normalized_start_x, normalized_start_y],
                        "normalized_end": [normalized_end_x, normalized_end_y],
                        "xpath": xpath,
                        "xpath_end": xpath_end,
                        "message": f"{action_type.title()} from ({cx}, {cy}) to ({end_x}, {end_y}) using xpath",
                    }
                )
            else:
                result = f'{{"error": "MCP {action_type} failed from ({cx}, {cy}) to ({end_x}, {end_y})"}}'

            action = {
                "_metadata": "do",
                "action": player.ACTION_MAP.get(action_type, action_type.title()),
                "log": arguments.get("message", ""),
                "start": [cx, cy],
                "end": [end_x, end_y],
            }
            report_action(player, action, screenshot, tool_start_time)
        else:
            normalized_x, normalized_y = normalize_for_mcp(cx, cy)
            # MCP click/double_click/long_click 工具签名：pos: Tuple[int,int]
            mcp_args = {"pos": [normalized_x, normalized_y]}
            mcp_result = player._call_mcp_tool(mcp_tool_name, mcp_args)

            if mcp_result:
                result = json.dumps(
                    {
                        "action": action_type,
                        "x": cx,
                        "y": cy,
                        "normalized_x": normalized_x,
                        "normalized_y": normalized_y,
                        "xpath": xpath,
                        "message": f"{action_type.title()} at ({cx}, {cy}) using xpath",
                    }
                )
            else:
                result = f'{{"error": "MCP {action_type} failed at ({cx}, {cy})"}}'

            action = {
                "_metadata": "do",
                "action": player.ACTION_MAP.get(action_type, action_type.title()),
                "log": arguments.get("message", ""),
                "element": [cx, cy],
            }
            report_action(player, action, screenshot, tool_start_time)

        return result
    except Exception as e:
        logger.warning(f"[ToolPlayer] Cached click failed: {e}, fallback to execute")
        return None


async def _replay_run_skill_script(player, sub_cache: dict[str, Any], screenshot, tool_start_time: datetime) -> str:
    """回放 run_skill_script 子步骤：直接执行技能脚本，不重跑 SkillSubAgent。

    录制时子代理调用 run_skill_script 的参数已缓存在 sub_cache 中，
    回放时直接调用脚本执行实现，与录制时行为一致。
    """
    from AutoTest.execution.executors.skill_sub_agent.script_runner import run_skill_script_impl

    skill_name = str(sub_cache.get("skill_name") or "")
    script_name = str(sub_cache.get("script_name") or "")
    script_args = str(sub_cache.get("args") or "")
    timeout = int(sub_cache.get("timeout") or 300)

    logger.info(
        f"[ToolPlayer]   回放 run_skill_script 子步骤: skill={skill_name}, script={script_name}, args={script_args}"
    )
    result = await run_skill_script_impl(skill_name, script_name, script_args, timeout)

    # 脚本执行失败时补充 error/replan_required 语义（与执行 agent 单步失败格式一致），
    # 使子步骤失败判定与汇总 replan 逻辑生效
    try:
        result_data = json.loads(result)
        if isinstance(result_data, dict) and result_data.get("success") is False and "error" not in result_data:
            failure_msg = str(result_data.get("output", "skill script failed"))
            result = json.dumps(
                {
                    **result_data,
                    "error": failure_msg,
                    "replan_required": True,
                    "failure_reason": failure_msg,
                    "failed_step": f"run_skill_script: {script_name}",
                },
                ensure_ascii=False,
            )
    except json.JSONDecodeError:
        pass

    action_log = f"执行run_skill_script: {script_name} ({script_args})"
    action = {"_metadata": "do", "action": "run_skill_script", "log": action_log, "element": []}
    report_action(player, action, screenshot, tool_start_time)
    return result


def _replay_text_action(
    player, sub_cache: dict[str, Any], arguments: dict[str, Any], screenshot, tool_start_time: datetime
) -> str:
    """回放文本类操作（input_text/clear_text）。"""
    text_action = sub_cache.get("action")
    text = sub_cache.get("text", "")
    logger.info(f"[ToolPlayer]   MCP execution: action={text_action}, text_len={len(text)}, has_text={bool(text)}")

    if text_action == "input_text" and text:
        mcp_result = player._call_mcp_tool("input_text", {"text": text})
        if mcp_result:
            result = json.dumps(
                {"action": "input_text", "text": text, "message": f"Input text: {text[:50]}..."}, ensure_ascii=False
            )
            action = {
                "_metadata": "do",
                "action": player.ACTION_MAP.get("input_text", "Type"),
                "log": arguments.get("message", ""),
                "element": [],
            }
            report_action(player, action, screenshot, tool_start_time)
        else:
            result = '{"error": "MCP input_text failed"}'
        return result

    if text_action == "clear_text":
        mcp_result = player._call_mcp_tool("clear_text", {})
        if mcp_result:
            result = json.dumps({"action": "clear_text", "message": "Cleared text"}, ensure_ascii=False)
            action = {
                "_metadata": "do",
                "action": player.ACTION_MAP.get("clear_text", "Clear Text"),
                "log": arguments.get("message", ""),
                "element": [],
            }
            report_action(player, action, screenshot, tool_start_time)
        else:
            result = '{"error": "MCP clear_text failed"}'
        return result

    return json.dumps({"error": f"Unsupported text action: {text_action}"}, ensure_ascii=False)


async def _replay_step_via_executor(
    player, sub_cache: dict[str, Any], arguments: dict[str, Any], screenshot, is_single_step: bool = False
) -> str:
    """无 xpath 的单步动作，交给执行 agent 执行这一个动作。"""
    action = sub_cache.get("action", "click")
    click_x = sub_cache.get("click_x")
    click_y = sub_cache.get("click_y")
    target_text = sub_cache.get("target_text", "")
    step_log = sub_cache.get("log", "")
    outer_message = arguments.get("message", "")

    action_map = {
        "click": "点击",
        "double_click": "双击",
        "long_click": "长按",
        "drag": "拖动",
        "swipe": "滑动",
    }
    verb = action_map.get(action, "点击")

    if is_single_step:
        if outer_message:
            step_instruction = outer_message
        elif step_log:
            step_instruction = step_log
        elif target_text:
            step_instruction = f'{verb}"{target_text}"'
        elif click_x is not None and click_y is not None:
            step_instruction = f"在坐标 ({click_x}, {click_y}) 附近执行 {action} 操作"
        else:
            return json.dumps({"error": "无法构造单步指令：缺少 target_text/log/message/坐标"}, ensure_ascii=False)
    else:
        if step_log:
            step_instruction = step_log
        elif target_text:
            step_instruction = f'{verb}"{target_text}"'
        elif outer_message:
            step_instruction = outer_message
        elif click_x is not None and click_y is not None:
            step_instruction = f"在坐标 ({click_x}, {click_y}) 附近执行 {action} 操作"
        else:
            return json.dumps({"error": "无法构造单步指令：缺少 log/target_text/message/坐标"}, ensure_ascii=False)

    logger.info(f"[ToolPlayer] 无 xpath 子步骤，交给执行 agent 单步执行: {step_instruction}")

    executor_agent = player.executor_agent
    if not executor_agent:
        try:
            from AutoTest.common.runtime import runtime as agent_registry

            executor_agent = agent_registry.get_executor_agent()
        except Exception:
            executor_agent = None

    if not executor_agent:
        logger.warning("[ToolPlayer] 执行 agent 不可用，无法回放无 xpath 子步骤")
        return json.dumps({"error": "执行 agent 不可用"}, ensure_ascii=False)

    try:

        def run_sync():
            executor_agent.reset()
            run_result = executor_agent.run(step_instruction)
            return run_result, executor_agent.step_count

        run_result, steps = await asyncio.to_thread(run_sync)
        result_str = str(run_result)
        logger.info(f"[ToolPlayer] 执行 agent 完成: steps={steps}, result={result_str[:200]}")
        if any(keyword in result_str for keyword in player.FAILURE_KEYWORDS):
            logger.warning(f"[ToolPlayer] 执行 agent 返回失败语义: {result_str[:200]}")
            return json.dumps(
                {
                    "error": f"执行 agent 返回失败语义: {result_str}",
                    "action": action,
                    "instruction": step_instruction,
                    "steps": steps,
                    "replan_required": True,
                    "failure_reason": result_str,
                    "failed_step": step_instruction,
                },
                ensure_ascii=False,
            )
        return json.dumps(
            {
                "action": action,
                "instruction": step_instruction,
                "steps": steps,
                "result": result_str,
                "message": f"无 xpath 子步骤由执行 agent 完成: {step_instruction}",
            },
            ensure_ascii=False,
        )
    except Exception as e:
        logger.error(f"[ToolPlayer] 执行 agent 单步执行失败: {e}")
        return json.dumps({"error": f"执行 agent 单步执行失败: {str(e)}"}, ensure_ascii=False)


def _is_ui_report_action(player, action: dict[str, Any]) -> bool:
    """判断上报动作是否 UI 动作类（raw 工具名或 ACTION_MAP 映射后的报告名）。"""
    action_name = action.get("action", "")
    if action_name in _UI_ACTION_TOOLS:
        return True
    action_map = getattr(player, "ACTION_MAP", {})
    return action_name in {action_map.get(tool) for tool in _UI_ACTION_TOOLS}


def report_action(player, action: dict[str, Any], screenshot, tool_start_time: datetime):
    """上报动作到报告生成器（do_start + 取证 do_end 一次完成，供既有调用方复用）。"""
    report_action_start(player, action, screenshot, tool_start_time)
    report_action_end(player, action, tool_start_time)


def report_action_start(player, action: dict[str, Any], screenshot, tool_start_time: datetime):
    """上报 do_start：动作前截图挂上时间线。"""
    try:
        time_calculate_start = TimeCalculate(tool_start_time, tool_start_time)
        player.report_generator.execute_agent_do_start(
            time_calculate=time_calculate_start,
            thinking="",
            screenshot=screenshot,
            action=action,
            step_count=player._current_index + 1,
        )
    except Exception as e:
        logger.warning(f"[ToolPlayer] report_action_start failed: {e}")


def report_action_end(player, action: dict[str, Any], tool_start_time: datetime):
    """取证 post 截图并上报 do_end（UI 动作先等待页面稳定）。"""
    try:
        # UI 动作后等页面稳定再取证，避免 post 截图仍是跳转前的旧页面
        if _is_ui_report_action(player, action):
            logger.info(f"[ToolPlayer] UI 动作后等待 {_POST_ACTION_SETTLE_SECONDS}s 待页面稳定后取证")
            time.sleep(_POST_ACTION_SETTLE_SECONDS)

        post_screenshot = player.device.get_screenshot(save_to_report=True)
        tool_end_time = datetime.now()
        time_calculate_end = TimeCalculate(tool_start_time, tool_end_time)
        action_result = {"success": True, "message": ""}
        player.report_generator.execute_agent_do_end(
            time_calculate=time_calculate_end,
            screenshot=post_screenshot,
            result=type("obj", (object,), action_result),
            step_count=player._current_index + 1,
        )
    except Exception as e:
        logger.warning(f"[ToolPlayer] report_action_end failed: {e}")
