"""回放失败重规划：构建重规划提示、触发规划器、结果评判。"""

import asyncio
import json
import re
from typing import Any

from openai import AsyncAzureOpenAI, AsyncOpenAI

from AutoTest.common.logger import logger
from AutoTest.common.model_call_stats import LAYER_PLANNER, measure_model_call
from AutoTest.common.model_usage import report_chat_completion_usage
from AutoTest.common.runtime import runtime as agent_registry
from AutoTest.common.utils import retry_on_exception
from AutoTest.execution.memory.compressed_session import CompressedSession
from AutoTest.execution.memory.tool_recorder import ToolRecorder

try:
    from agents import RunConfig, Runner
except ImportError:
    Runner = None
    RunConfig = None


def build_replan_prompt(original_task: str, full_history: list[dict], failure_info: dict) -> str:
    """构造重新规划的 prompt。"""
    failure_reason = failure_info.get("failure_reason", "未知原因")
    failed_step = failure_info.get("failed_step", "未知步骤")
    suggestion = failure_info.get("suggestion", "")

    history_text = ""
    if full_history:
        history_lines = []
        for i, rec in enumerate(full_history, 1):
            tool_name = rec.get("tool_name", "unknown")
            arguments = rec.get("arguments", {})
            result = rec.get("result", "")
            message_text = arguments.get("message", "") if isinstance(arguments, dict) else str(arguments)

            if isinstance(message_text, str) and message_text.strip().startswith("{"):
                try:
                    msg_data = json.loads(message_text)
                    action = msg_data.get("action", "操作")
                    log = msg_data.get("log", "")
                    if log:
                        message_text = log
                    else:
                        msg_data.get("x", "")
                        msg_data.get("y", "")
                        if action == "click":
                            message_text = "点击"
                        elif action == "double_click":
                            message_text = "双击"
                        elif action == "long_click":
                            message_text = "长按"
                        elif action == "swipe":
                            message_text = "滑动"
                        elif action == "input":
                            message_text = "输入"
                        else:
                            message_text = action
                except Exception:
                    pass

            def parse_result(result_obj):
                """解析各种类型的结果对象，返回 (result_text, result_data, is_success)。"""
                result_data = {}
                result_text = ""
                is_success = True

                if result_obj is None:
                    return "无结果", {}, True

                if isinstance(result_obj, bool):
                    is_success = result_obj
                    return "成功" if result_obj else "失败", {}, result_obj

                if isinstance(result_obj, dict):
                    result_data = result_obj
                    if "success" in result_obj:
                        is_success = bool(result_obj["success"])
                    if "result" in result_obj:
                        result_text = str(result_obj["result"])
                    elif "message" in result_obj:
                        result_text = str(result_obj["message"])
                    elif "error" in result_obj:
                        result_text = str(result_obj["error"])
                        is_success = False
                    else:
                        result_text = str(result_obj)
                    return result_text, result_data, is_success

                if isinstance(result_obj, list):
                    if len(result_obj) == 0:
                        return "空列表", {}, True
                    elif len(result_obj) == 1:
                        return parse_result(result_obj[0])
                    else:
                        return f"列表({len(result_obj)}项)", {}, True

                if isinstance(result_obj, str):
                    result_text = result_obj
                    if result_text.startswith("{") or result_text.startswith("["):
                        try:
                            parsed = json.loads(result_text)
                            return parse_result(parsed)
                        except Exception:
                            pass

                    if "[FAILURE]" in result_text or "[FAIL]" in result_text or "[ERROR]" in result_text:
                        is_success = False
                    elif "[SUCCESS]" in result_text or "[OK]" in result_text or "[DONE]" in result_text:
                        is_success = True
                    elif result_text.lower().startswith("error"):
                        is_success = False

                    return result_text, {}, is_success

                return str(result_obj), {}, True

            result_text, result_data, is_success = parse_result(result)

            if "[SUCCESS]" in result_text:
                success_match = re.search(r"\[SUCCESS\]\s*(.+)", result_text, re.DOTALL)
                if success_match:
                    result_text = success_match.group(1).strip().split("\n")[0][:60]
            elif "[FAILURE]" in result_text:
                failure_match = re.search(r"\[FAILURE\]\s*(.+)", result_text, re.DOTALL)
                if failure_match:
                    result_text = failure_match.group(1).strip().split("\n")[0][:60]

            if tool_name == "execute":
                step_summary = f"执行：{message_text or '操作'}"
            elif tool_name == "verify":
                desc = arguments.get("description", "检查") if isinstance(arguments, dict) else "检查"
                step_summary = f"验证：{desc}"
                if result_text and len(result_text) > 5:
                    step_summary += f" - {result_text[:40]}"
            else:
                step_summary = f"{tool_name}"
                if result_text and len(result_text) > 5:
                    step_summary += f" - {result_text[:40]}"

            status_icon = "✅" if is_success else "❌"
            history_lines.append(f"  {i}. {status_icon} {step_summary}")

        history_text = "\n".join(history_lines)
    else:
        history_text = "无执行历史"

    replan_prompt = f"""## 任务执行失败，需要重新规划

### 原始任务
{original_task}

### 已回放的步骤
{history_text}

### 当前失败信息
- **失败原因**: {failure_reason}
- **失败步骤**: {failed_step}

### 重新规划要求
请分析失败原因和执行历史，重新规划执行方案：
1. 查看完整执行历史，理解之前的成功步骤和当前失败
2. 检查失败原因，判断是否需要更换操作方式
3. 如果目标选项不存在，尝试寻找替代方案
4. 如果操作方式不对，调整操作策略
5. 输出新的执行指令

{suggestion if suggestion else ""}

请根据以上分析，给出新的执行方案。
"""

    return replan_prompt


async def trigger_replan(player, failure_info: dict, remaining_timeout: float = None):
    """触发重新规划：回放失败时调用规划器重新执行任务。"""
    if player._replan_triggered:
        logger.warning("[ToolPlayer] Replan already triggered, skipping duplicate call")
        return

    player._replan_triggered = True

    if not player.planner_agent:
        logger.warning("[ToolPlayer] No planner agent available, cannot replan")
        return

    if not player.config:
        logger.warning("[ToolPlayer] No config available, cannot replan")
        return

    # 回放 fallback 会绕过 Planner hook 累积全局缓存；重规划是新的录制边界，不能带入旧动作
    agent_registry.clear_last_click_cache()

    original_task = (
        player._current_session.task if player._current_session else failure_info.get("original_task", "未知任务")
    )

    failed_step_index = failure_info.get("failed_step_index", 0)

    full_history = player._current_recordings[:failed_step_index]

    replan_prompt = build_replan_prompt(original_task, full_history, failure_info)
    logger.warning(f"[ToolPlayer] Triggering replan with prompt:\n{replan_prompt}")

    if remaining_timeout is None:
        remaining_timeout = player.config.task_timeout
    logger.info(f"[ToolPlayer] Replan timeout: {remaining_timeout}s")
    max_turns = player.config.max_steps

    tool_recorder = ToolRecorder(original_task)

    failed_step_index = failure_info.get("failed_step_index", 0)
    history_records = [rec for rec in player._current_recordings if rec.get("is_played", False)]
    if history_records:
        logger.info(
            f"[ToolPlayer] Merging {len(history_records)} history records before failed step {failed_step_index}"
        )
        for rec in history_records:
            tool_recorder.record_tool_call(
                tool_name=rec.get("tool_name"),
                arguments=rec.get("arguments", {}),
                result=rec.get("result", ""),
                click_caches=rec.get("click_caches"),
            )

    session = CompressedSession(auto_compress=True)

    input_filter = None
    if player._replan_input_filter_factory is not None:
        input_filter = await player._replan_input_filter_factory(session)

    run_config = RunConfig(
        call_model_input_filter=input_filter,
    )

    try:
        hooks = None
        if player._replan_hooks_factory is not None:
            hooks = player._replan_hooks_factory(player.device, session, player.report_generator, tool_recorder)
        result = await asyncio.wait_for(
            Runner.run(
                player.planner_agent,
                replan_prompt,
                max_turns=max_turns,
                hooks=hooks,
                session=session,
                run_config=run_config,
            ),
            timeout=remaining_timeout,
        )
        replan_result = str(result.final_output)
        logger.info(f"[ToolPlayer] Replan completed: {replan_result}")

        if player._last_playback_results is None:
            player._last_playback_results = []

        player._last_playback_results.append(
            {
                "order": -1,
                "tool_name": "replan",
                "arguments": {"prompt": replan_prompt},
                "original_result": None,
                "playback_result": replan_result,
                "success": True,
                "is_replan": True,
            }
        )

        try:
            if replan_result and "任务结果: 不通过" in replan_result:
                logger.info("[ToolPlayer] Replan task not passed, skip saving tool recording")
            else:
                recording_path = tool_recorder.save_to_file()
                logger.info(f"[ToolPlayer] Tool calls saved to: {recording_path}")
        except Exception as e:
            logger.warning(f"[ToolPlayer] Failed to save tool recording: {e}")

    except asyncio.TimeoutError:
        logger.error(f"[ToolPlayer] Replan timed out after {remaining_timeout}s")
        if player._last_playback_results is None:
            player._last_playback_results = []
        player._last_playback_results.append(
            {
                "order": -1,
                "tool_name": "replan",
                "arguments": {"prompt": replan_prompt},
                "original_result": None,
                "playback_result": f"Timeout after {remaining_timeout}s",
                "success": False,
                "error": "Replan timeout",
                "is_replan": True,
            }
        )
    except Exception as e:
        logger.error(f"[ToolPlayer] Replan failed: {e}")
        if player._last_playback_results is None:
            player._last_playback_results = []
        player._last_playback_results.append(
            {
                "order": -1,
                "tool_name": "replan",
                "arguments": {"prompt": replan_prompt},
                "original_result": None,
                "playback_result": str(e),
                "success": False,
                "error": str(e),
                "is_replan": True,
            }
        )
    finally:
        try:
            new_recordings = tool_recorder.get_recordings()
            if new_recordings:
                recordings_dict = [
                    {
                        "order": rec.order,
                        "tool_name": rec.tool_name,
                        "arguments": rec.arguments,
                        "result": rec.result,
                        "timestamp": rec.timestamp,
                        "click_caches": rec.click_caches,
                    }
                    for rec in new_recordings
                ]
                player._current_recordings = recordings_dict
                logger.info(f"[ToolPlayer] Replaced recordings with {len(recordings_dict)} records from replan")
        except Exception as e:
            logger.warning(f"[ToolPlayer] Failed to process replan recordings: {e}")


@retry_on_exception(max_retries=2)
async def judge_result(player, config) -> dict[str, Any]:
    """让大模型判断回放结果是否通过。"""
    if not player._current_session:
        return {"pass": False, "reason": "No recording loaded"}

    if player._last_playback_results is not None:
        results = []
        for r in player._last_playback_results:
            step_info = {
                "step": r["order"],
                "tool": r["tool_name"],
                "arguments": r["arguments"],
                "tool_call_success": r.get("success", False),
                "playback_result": r.get("playback_result", ""),
            }

            if r["tool_name"] == "verify":
                verify_info = player._parse_verify_result(r.get("playback_result", ""))
                step_info.update(
                    {
                        "business_pass": verify_info["business_pass"],
                        "verify_result": verify_info["verify_result"],
                        "verify_reason": verify_info["verify_reason"],
                    }
                )
            else:
                step_info["business_pass"] = r.get("success", False)

            results.append(step_info)
    else:
        results = [
            {
                "step": recording["order"],
                "tool": recording["tool_name"],
                "arguments": recording["arguments"],
                "playback_result": "N/A (playback not executed)",
                "tool_call_success": False,
                "business_pass": False,
            }
            for recording in player._current_session.recordings
        ]

    task_info = player._current_session.task
    results_text = json.dumps(results, ensure_ascii=False, indent=2)

    judge_prompt = f"""## 任务信息
任务描述: {task_info}

## 回放结果详情
{results_text}

## 字段说明
- tool_call_success: 工具调用是否成功（是否正常执行，无异常）
- business_pass: 业务验证是否通过（是否符合预期结果）
- verify_result: verify 工具的业务验证结果（true/false）
- verify_reason: verify 工具的验证理由
- playback_result: 回放时的实际结果

## 评审要求
请仔细分析每个步骤的执行情况，特别注意：
1. **工具调用成功 ≠ 业务验证通过**
   - 工具调用成功只表示工具正常执行，没有抛出异常
   - 对于 verify 工具，必须检查 business_pass 和 verify_result 字段
   - 业务验证通过才表示实际结果符合预期

2. **判断标准**：
   - 如果是 verify 工具：以 business_pass 为准
   - 如果是其他工具（execute 等）：以 tool_call_success 为准

3. 请按以下格式输出评审结果：

### 步骤执行详情
请逐个描述每个步骤的执行情况：
- **步骤1**: [工具名称] - [执行动作描述] - 工具调用: [成功/失败] - 业务验证: [通过/失败] - [详细说明]
- **步骤2**: [工具名称] - [执行动作描述] - 工具调用: [成功/失败] - 业务验证: [通过/失败] - [详细说明]
...（以此类推）

### 执行摘要
总共 [总数] 个步骤，工具调用成功 [工具成功数]，业务验证通过 [验证通过数]。

### 任务判断
**任务结果: 通过/不通过**

### 判断理由
[详细说明为什么任务通过或不通过，包括：]
1. 每个步骤的工具调用是否成功
2. 每个步骤的业务验证是否通过
3. 关键操作是否成功完成
4. 最终目标是否达成
5. 如果失败，具体原因是什么
6. **注意**关注最终verify结果，过程中业务失败不一定导致任务不通过，需要综合考虑

请确保输出完整、详细的评审报告。"""

    try:
        api_version = config.decision_api_version or config.verify_api_version
        api_key = config.decision_api_key or config.verify_api_key or config.execute_api_key or ""
        base_url = config.decision_base_url or config.verify_base_url or config.execute_base_url or ""

        if api_version:
            client = AsyncAzureOpenAI(
                azure_endpoint=base_url, api_key=api_key, api_version=api_version, timeout=300, max_retries=2
            )
        else:
            client = AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=300, max_retries=2)

        model_name = config.decision_model_name or config.verify_model_name or "glm-4"
        with measure_model_call(LAYER_PLANNER):
            response = await client.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": "你是一个测试结果评审专家，负责判断自动化测试回放结果是否通过。"},
                    {"role": "user", "content": judge_prompt},
                ],
                temperature=0.1,
                max_tokens=4096,
            )

        judge_result_text = response.choices[0].message.content
        report_chat_completion_usage(player.report_generator, response.usage, "Judge")

        pass_marker = "任务结果: 通过" in judge_result_text
        fail_marker = "任务结果: 不通过" in judge_result_text

        return {"pass": pass_marker, "fail": fail_marker, "reason": judge_result_text, "model_used": model_name}

    except Exception as e:
        logger.error(f"[ToolPlayer] Judge failed: {e}")
        return {
            "pass": False,
            "reason": f"Judge error: {str(e)}",
            "model_used": model_name if "model_name" in dir() else "unknown",
        }
