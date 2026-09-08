import asyncio
from dataclasses import dataclass
from datetime import datetime
import json
import re
from typing import Any

from hypium import BY

from AutoTest.common.logger import logger
from AutoTest.common.runtime import runtime as agent_registry
from AutoTest.common.utils import retry_on_exception
from AutoTest.execution.tools.mcp_tools import TOOL_REGISTRY

from .popup_handler import (
    ensure_first_verify_screenshot,
    handle_unexpected_popup,
    is_popup_still_exists,
    skip_popup_step,
    tap_at_coordinates,
)
from .progress_bar import (
    build_swipe_args_from_progress_bar_result,
    is_progress_bar_capture_message,
    refresh_progress_bar_args_for_skill_steps,
    replay_progress_bar_capture,
)
from .replanner import build_replan_prompt, judge_result as judge_result_impl, trigger_replan
from .step_analyzer import (
    analyze_screenshot_with_llm,
    analyze_step_and_screen,
    retry_failed_step,
    try_resolve_step_failure,
)
from .tool_executor import execute_tool_async, report_action
from .tool_recorder import RecordingSession, ToolCallRecord, ToolRecorder


@dataclass
class MockTool:
    """Mock tool object for report generator."""

    name: str


@dataclass
class PopupHandlingConfig:
    """Configuration for popup handling during playback."""

    enabled: bool = True
    max_retry_attempts: int = 1
    skip_popup_steps: bool = True


class ToolPlayer:
    """
    Player for replaying recorded MCP tool calls.

    Loads a recording from JSON file and executes the tool calls
    in order without calling the LLM model.
    """

    ACTION_MAP = {
        "click": "Tap",
        "double_click": "Double Tap",
        "long_click": "Long Press",
        "drag": "Drag",
        "swipe": "Swipe",
        "pinch_in": "Pinch In",
        "pinch_out": "Pinch Out",
        "input_text": "Type",
        "clear_text": "Clear Text",
    }

    # 回放时直接跳过的工具（无设备副作用、仅用于录制阶段梳理进度的过程性工具）
    SKIP_REPLAY_TOOLS: set[str] = {"summary"}
    # 执行 agent 返回结果中的失败语义关键词，用于判断操作是否真正成功
    FAILURE_KEYWORDS = ("无法", "未找到", "不存在", "失败")

    def __init__(
        self,
        device,
        report_generator=None,
        executor_agent=None,
        verify_agent=None,
        planner_agent=None,
        config=None,
        replan_hooks_factory=None,
        replan_input_filter_factory=None,
    ):
        """
        Initialize the player.

        Args:
            device: Device protocol instance (HDCDevice)
            report_generator: Optional report generator
            executor_agent: Optional executor agent for execute tool
            verify_agent: Optional verify agent for verify tool
            planner_agent: Optional planner agent for replanning on failure
            config: Optional configuration for replanning
            replan_hooks_factory: Optional factory ``(device, session, report, recorder) -> RunHooks``
                injected by main.py to avoid reverse dependency on planner.
            replan_input_filter_factory: Optional async factory ``(session) -> input_filter``.
        """
        self.device = device
        self.report_generator = report_generator
        self.executor_agent = executor_agent
        self.verify_agent = verify_agent
        self.planner_agent = planner_agent
        self.config = config
        self._replan_hooks_factory = replan_hooks_factory
        self._replan_input_filter_factory = replan_input_filter_factory
        self.popup_config = PopupHandlingConfig()
        self._current_session: RecordingSession | None = None
        self._current_recordings: list[dict] = []  # 保存所有执行记录，用于合并
        self._current_index = 0
        self._last_playback_results: list[dict] | None = None
        self._step_count = 0
        self._replan_triggered: bool = False
        self._last_execute_failure = None
        self._popup_stats = {"detected": 0, "closed": 0, "skipped": 0, "retry_success": 0, "retry_failed": 0}

        logger.info(f"[ToolPlayer] Available tools: {list(TOOL_REGISTRY.keys())}")

    def load_record(self, file_path: str) -> bool:
        """Load recording from JSON file."""
        session = ToolRecorder.load_from_file(file_path)
        if session:
            self._current_session = session
            self._current_index = 0
            # 加载历史记录
            self._current_recordings = list(session.recordings)
            logger.info(
                f"[ToolPlayer] Loaded: {session.task} ({session.total_calls} calls), {len(self._current_recordings)} recordings"
            )
            return True
        logger.error(f"[ToolPlayer] Failed to load: {file_path}")
        return False

    def load_by_task(self, task: str, memory_dir: str = "memory") -> bool:
        """Load recording by task hash or full task description."""
        session = ToolRecorder.find_recording(task, memory_dir)
        if session:
            self._current_session = session
            self._current_index = 0
            # 加载历史记录
            self._current_recordings = list(session.recordings)
            logger.info(
                f"[ToolPlayer] Loaded: {session.task} ({session.total_calls} calls), {len(self._current_recordings)} recordings"
            )
            return True
        logger.error(f"[ToolPlayer] Failed to load for task: {task}")
        return False

    async def _execute_tool_async(
        self, tool_name: str, arguments: dict[str, Any], click_caches: list[dict[str, Any]] | None = None
    ) -> str:
        return await execute_tool_async(self, tool_name, arguments, click_caches)

    def _report_action(self, action: dict[str, Any], screenshot, tool_start_time: datetime):
        return report_action(self, action, screenshot, tool_start_time)

    async def _analyze_screenshot_with_llm(self, prompt: str) -> str:
        return await analyze_screenshot_with_llm(self, prompt)

    async def _retry_failed_step(self, failed_step_index: int) -> bool:
        return await retry_failed_step(self, failed_step_index)

    async def _try_resolve_step_failure(self, failed_step_index: int, recording: dict, arguments: dict) -> str:
        return await try_resolve_step_failure(self, failed_step_index, recording, arguments)

    async def _analyze_step_and_screen(self, arguments: dict) -> dict:
        return await analyze_step_and_screen(self, arguments)

    def _ensure_first_verify_screenshot(self, tool_name: str, screenshot) -> None:
        ensure_first_verify_screenshot(self, tool_name, screenshot)

    async def _is_popup_still_exists(self) -> dict | None:
        return await is_popup_still_exists(self)

    async def _handle_unexpected_popup(self, failed_step_index: int) -> bool:
        return await handle_unexpected_popup(self, failed_step_index)

    async def _tap_at_coordinates(self, device_x: int, device_y: int):
        return await tap_at_coordinates(self, device_x, device_y)

    async def _skip_popup_step(self, recording: dict, step_index: int) -> bool:
        return await skip_popup_step(self, recording, step_index)

    def _is_progress_bar_capture_message(self, message: str | None) -> bool:
        return is_progress_bar_capture_message(message)

    async def _replay_progress_bar_capture(self, arguments: dict[str, Any]) -> str:
        return await replay_progress_bar_capture(self, arguments)

    def _build_swipe_args_from_progress_bar_result(
        self, fresh_result: str, recorded_result: str, original_args: str
    ) -> str | None:
        return build_swipe_args_from_progress_bar_result(fresh_result, recorded_result, original_args)

    def _build_replan_prompt(self, original_task: str, full_history: list[dict], failure_info: dict) -> str:
        """构造重新规划的 prompt（委托 replanner）。"""
        return build_replan_prompt(original_task, full_history, failure_info)

    async def _trigger_replan(self, failure_info: dict, remaining_timeout: float = None):
        """触发重新规划（委托 replanner）。"""
        return await trigger_replan(self, failure_info, remaining_timeout)

    @retry_on_exception(max_retries=2)
    async def judge_result(self, config) -> dict[str, Any]:
        """让大模型判断回放结果是否通过（委托 replanner）。"""
        return await judge_result_impl(self, config)

    async def play_async(self) -> dict[str, Any]:
        """Play all recorded tool calls in order."""
        if not self._current_session:
            return {"success": False, "error": "No recording loaded"}

        logger.info(f"[ToolPlayer] Starting playback: {self._current_session.total_calls} calls")

        start_time = datetime.now()
        results = []
        self._current_index = 0
        self._step_count = 0
        # 清空之前的记录，只保留回放成功的新记录
        self._current_recordings = []
        # 重置重规划标记
        self._replan_triggered = False

        # 超时管理
        task_timeout = self.config.task_timeout if self.config else 1800
        playback_start_time = datetime.now()

        def get_remaining_timeout():
            """获取剩余的超时时间（秒）"""
            elapsed = (datetime.now() - playback_start_time).total_seconds()
            return max(0, task_timeout - elapsed)

        for i, recording in enumerate(self._current_session.recordings):
            self._current_index = i

            # 跳过无需回放的工具：不执行、不计数、不产生报告步骤
            if recording.get("tool_name") in self.SKIP_REPLAY_TOOLS:
                logger.info(f"[ToolPlayer] 跳过回放工具: {recording.get('tool_name')}")
                continue

            self._step_count += 1

            # 回放 fallback 会绕过 Planner hook 累积全局缓存；每个外层步骤开始前先清空，
            # 避免上一步或上个用例的动作被后续录制归属到无关工具
            agent_registry.clear_last_click_cache()

            if self.report_generator:
                try:
                    self.report_generator.execute_agent_step_start(step_count=self._step_count)
                except Exception as e:
                    logger.warning(f"[ToolPlayer] execute_agent_step_start failed: {e}")

            click_caches = recording.get("click_caches")
            record = ToolCallRecord(
                order=recording["order"],
                tool_name=recording["tool_name"],
                arguments=recording["arguments"],
                result=recording["result"],
                timestamp=recording["timestamp"],
            )

            # 检查是否已超时
            remaining = get_remaining_timeout()
            if remaining <= 0:
                logger.warning(f"[ToolPlayer] Playback timeout after {self._step_count} steps")
                return {
                    "success": False,
                    "timeout": True,
                    "task": self._current_session.task if self._current_session else "",
                    "message": f"Playback timeout after {self._step_count} steps",
                    "step_count": self._step_count,
                    "elapsed_seconds": task_timeout,
                }

            # === delegate_skill 子代理步骤的进度条坐标刷新 ===
            # SkillSubAgent 场景下「唤起进度条 + run_skill_script swipe 脚本」
            # 是 delegate_skill 记录 click_caches 中的连续子步骤。回放时先实际
            # 执行「唤起+获取坐标」获取最新进度条坐标，替换 swipe 脚本参数；
            # 被替代的 UI 子步骤打标记，回放循环会跳过（详见 progress_bar 模块）。
            if record.tool_name == "delegate_skill" and click_caches:
                await refresh_progress_bar_args_for_skill_steps(self, click_caches, recording)

            try:
                result = await self._execute_tool_async(record.tool_name, record.arguments, click_caches)

                # 记录执行结果
                playback_record = {
                    "order": record.order,
                    "tool_name": record.tool_name,
                    "arguments": record.arguments,
                    "result": result,
                    "timestamp": record.timestamp,
                    "click_caches": click_caches,
                    "is_played": True,  # 标记为已回放
                }

                # Check if execute/delegate_skill failed in playback mode
                failed_step_index = None
                popup_resolved = False
                if record.tool_name in ("execute", "delegate_skill"):
                    try:
                        result_data = json.loads(result) if result.startswith("{") else {}
                        if result_data.get("replan_required", False):
                            failed_step_index = len(self._current_recordings)
                            logger.warning(
                                f"[ToolPlayer] Execute failed at step {failed_step_index}: "
                                f"failure_reason={result_data.get('failure_reason')}, "
                                f"failed_step={result_data.get('failed_step')}"
                            )
                            resolve_status = await self._try_resolve_step_failure(
                                failed_step_index, recording, record.arguments
                            )
                            if resolve_status == "skip":
                                popup_resolved = True
                                results.append(
                                    {
                                        "order": record.order,
                                        "tool_name": record.tool_name,
                                        "arguments": record.arguments,
                                        "original_result": record.result,
                                        "playback_result": "[SKIPPED] Popup no longer exists, step skipped",
                                        "success": True,
                                        "skipped": True,
                                    }
                                )
                                logger.info(f"[ToolPlayer] #{record.order} SKIPPED (popup no longer exists)")
                            elif resolve_status == "retry_success":
                                popup_resolved = True
                                logger.warning(
                                    f"[ToolPlayer] Popup handling resolved step {failed_step_index}, continuing playback"
                                )
                                results.append(
                                    {
                                        "order": record.order,
                                        "tool_name": record.tool_name,
                                        "arguments": record.arguments,
                                        "original_result": record.result,
                                        "playback_result": "[POPUP_HANDLED] Popup closed and step retried successfully",
                                        "success": True,
                                        "popup_handled": True,
                                    }
                                )
                            else:
                                failure_info = result_data
                                failure_info["failed_step_index"] = failed_step_index
                                await self._trigger_replan(failure_info, remaining_timeout=get_remaining_timeout())
                                return {
                                    "success": True,
                                    "replan_triggered": True,
                                    "task": self._current_session.task if self._current_session else "",
                                    "failure_info": failure_info,
                                    "message": "Playback interrupted, replan triggered",
                                }

                    except json.JSONDecodeError:
                        if any(keyword in result for keyword in self.FAILURE_KEYWORDS):
                            failed_step_index = len(self._current_recordings)
                            logger.warning(
                                f"[ToolPlayer] Execute failed (keyword detected) at step {failed_step_index}"
                            )
                            resolve_status = await self._try_resolve_step_failure(
                                failed_step_index, recording, record.arguments
                            )
                            if resolve_status == "skip":
                                popup_resolved = True
                                results.append(
                                    {
                                        "order": record.order,
                                        "tool_name": record.tool_name,
                                        "arguments": record.arguments,
                                        "original_result": record.result,
                                        "playback_result": "[SKIPPED] Popup no longer exists, step skipped",
                                        "success": True,
                                        "skipped": True,
                                    }
                                )
                                logger.info(f"[ToolPlayer] #{record.order} SKIPPED (popup no longer exists)")
                            elif resolve_status == "retry_success":
                                popup_resolved = True
                                logger.warning(
                                    f"[ToolPlayer] Popup handling resolved step {failed_step_index}, continuing playback"
                                )
                                results.append(
                                    {
                                        "order": record.order,
                                        "tool_name": record.tool_name,
                                        "arguments": record.arguments,
                                        "original_result": record.result,
                                        "playback_result": "[POPUP_HANDLED] Popup closed and step retried successfully",
                                        "success": True,
                                        "popup_handled": True,
                                    }
                                )
                            else:
                                failure_info = {
                                    "replan_required": True,
                                    "result": result,
                                    "failure_reason": result,
                                    "failed_step": record.arguments.get("message", "Unknown"),
                                    "failed_step_index": failed_step_index,
                                }
                                await self._trigger_replan(failure_info, remaining_timeout=get_remaining_timeout())
                                return {
                                    "success": True,
                                    "replan_triggered": True,
                                    "task": self._current_session.task if self._current_session else "",
                                    "failure_info": failure_info,
                                    "message": "Playback interrupted, replan triggered",
                                }

                if popup_resolved:
                    if self.report_generator:
                        try:
                            self.report_generator.execute_agent_step_end()
                        except Exception as e:
                            logger.warning(f"[ToolPlayer] execute_agent_step_end failed: {e}")
                    continue

                # 如果没有触发重新规划，则追加到 _current_recordings
                if failed_step_index is None:
                    self._current_recordings.append(playback_record)

                # 对于 verify 工具，解析业务验证结果
                business_pass = True
                if record.tool_name == "verify":
                    verify_info = self._parse_verify_result(result)
                    business_pass = verify_info["business_pass"]

                results.append(
                    {
                        "order": record.order,
                        "tool_name": record.tool_name,
                        "arguments": record.arguments,
                        "original_result": record.result,
                        "playback_result": result,
                        "success": True,
                        "business_pass": business_pass,
                    }
                )
                logger.info(f"[ToolPlayer] #{record.order} OK: {result[:80]}...")
            except Exception as e:
                # 对于 verify 工具，解析业务验证结果（即使工具调用失败，也要检查业务验证是否通过）
                business_pass = False
                if record.tool_name == "verify":
                    verify_info = self._parse_verify_result(f'{{"result": false, "reason": "{str(e)}"}}')
                    business_pass = verify_info["business_pass"]

                results.append(
                    {
                        "order": record.order,
                        "tool_name": record.tool_name,
                        "arguments": record.arguments,
                        "original_result": record.result,
                        "playback_result": f'{{"error": "{str(e)}"}}',
                        "success": False,
                        "error": str(e),
                        "business_pass": business_pass,
                    }
                )
                logger.error(f"[ToolPlayer] #{record.order} FAILED: {e}")

            if self.report_generator:
                try:
                    self.report_generator.execute_agent_step_end()
                except Exception as e:
                    logger.warning(f"[ToolPlayer] execute_agent_step_end failed: {e}")

        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        success_count = sum(1 for r in results if r["success"])
        business_pass_count = sum(1 for r in results if r.get("business_pass", r["success"]))
        verify_count = sum(1 for r in results if r["tool_name"] == "verify")
        verify_pass_count = sum(1 for r in results if r["tool_name"] == "verify" and r.get("business_pass", False))

        summary = {
            "success": True,
            "task": self._current_session.task,
            "task_hash": self._current_session.task_hash,
            "total_calls": len(results),
            "successful_calls": success_count,
            "failed_calls": len(results) - success_count,
            "business_pass_count": business_pass_count,
            "verify_count": verify_count,
            "verify_pass_count": verify_pass_count,
            "duration_seconds": duration,
            "results": results,
        }

        logger.info(f"[ToolPlayer] Done: {success_count}/{len(results)} OK in {duration:.1f}s")
        if verify_count > 0:
            logger.info(f"[ToolPlayer] Business verification: {verify_pass_count}/{verify_count} verify steps passed")

        self._last_playback_results = results

        return summary

    def play(self) -> dict[str, Any]:
        """Sync version of play_async."""
        return asyncio.run(self.play_async())

    def _parse_verify_result(self, playback_result: str) -> dict[str, Any]:
        """
        解析 verify 工具的 playback_result，提取业务验证结果。

        Args:
            playback_result: verify 工具返回的结果字符串

        Returns:
            包含 business_pass, verify_result, verify_reason 的字典
        """
        try:
            if playback_result.startswith("{"):
                result_data = json.loads(playback_result)
                if "result" in result_data:
                    return {
                        "business_pass": result_data["result"] is True,
                        "verify_result": result_data["result"],
                        "verify_reason": result_data.get("reason", ""),
                    }
        except json.JSONDecodeError:
            pass

        # 如果无法解析，默认认为工具调用成功但业务验证未通过
        return {"business_pass": False, "verify_result": None, "verify_reason": "无法解析验证结果"}

    def get_session(self) -> RecordingSession | None:
        return self._current_session

    def get_total_steps(self) -> int:
        return self._current_session.total_calls if self._current_session else 0

    def get_current_step(self) -> int:
        return self._current_index

    def _get_driver(self):
        """Get UiDriver from device or executor_agent."""
        if hasattr(self.device, "driver") and self.device.driver:
            return self.device.driver
        if self.executor_agent and hasattr(self.executor_agent, "device"):
            device = self.executor_agent.device
            if hasattr(device, "driver"):
                return device.driver
        return None

    @staticmethod
    def _parse_bounds_center(bounds: str | None) -> tuple[int, int] | None:
        """Parse '[x1,y1][x2,y2]' bounds and return center point."""
        if not bounds:
            return None
        match = re.search(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", str(bounds))
        if not match:
            return None
        x1, y1, x2, y2 = (int(value) for value in match.groups())
        return (x1 + x2) // 2, (y1 + y2) // 2

    @staticmethod
    def _normalize_cached_point(x: Any, y: Any) -> tuple[int, int] | None:
        if x is None or y is None:
            return None
        try:
            return int(float(x)), int(float(y))
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _get_component_center(component) -> tuple[int, int] | None:
        if not component:
            return None
        try:
            center = component.getBoundsCenter()
            return int(center.X), int(center.Y)
        except Exception as e:
            logger.warning(f"[ToolPlayer] Failed to get component center: {e}")
            return None

    def _find_best_component_by_xpath(
        self,
        driver,
        xpath: str,
        bounds: str | None = None,
        fallback_x: Any = None,
        fallback_y: Any = None,
        label: str = "",
    ):
        """Find xpath candidates and choose the one nearest to cached bounds or coordinate."""
        locator = BY.xpath(xpath)
        candidates = []

        # hypium 的多控件查找 API 是 find_all_components（不传 index 返回全部匹配列表）
        if hasattr(driver, "find_all_components"):
            try:
                found = driver.find_all_components(locator)
                if isinstance(found, (list, tuple)):
                    candidates.extend(item for item in found if item)
                elif found:
                    candidates.append(found)
            except Exception as e:
                logger.warning(f"[ToolPlayer] find_all_components failed for {label or 'component'} xpath: {e}")

        if not candidates:
            # find_component 第二个参数是 scroll_target（滚动容器），不能传 0
            component = driver.find_component(locator)
            if component:
                candidates.append(component)

        if not candidates:
            return None

        target_center = self._parse_bounds_center(bounds) or self._normalize_cached_point(fallback_x, fallback_y)
        if len(candidates) == 1 or not target_center:
            if len(candidates) > 1:
                logger.info(
                    f"[ToolPlayer] XPath matched {len(candidates)} components, "
                    f"but no cached target for {label or 'component'}; using first"
                )
            return candidates[0]

        def distance_to_target(component) -> float:
            center = self._get_component_center(component)
            if not center:
                return float("inf")
            return (center[0] - target_center[0]) ** 2 + (center[1] - target_center[1]) ** 2

        best_component = min(candidates, key=distance_to_target)
        best_center = self._get_component_center(best_component)
        logger.info(
            f"[ToolPlayer] XPath matched {len(candidates)} components for {label or 'component'}, "
            f"target_center={target_center}, selected_center={best_center}"
        )
        return best_component

    @property
    def last_playback_results(self):
        return self._last_playback_results

    def _call_mcp_tool(self, tool_name: str, args: dict) -> str | None:
        """
        通过 MCP 调用工具

        Args:
            tool_name: 工具名称 (e.g., 'click', 'double_click', 'long_click')
            args: 工具参数字典 (e.g., {'x': 500, 'y': 500})

        Returns:
            成功时返回 JSON 字符串结果，失败时返回 None
        """
        try:
            if not self.executor_agent or not hasattr(self.executor_agent, "_mcp_extension"):
                logger.error("[ToolPlayer] executor_agent 或 _mcp_extension 不可用")
                return None

            mcp_ext = self.executor_agent._mcp_extension
            if not mcp_ext or not hasattr(mcp_ext, "call_tool"):
                logger.error("[ToolPlayer] _mcp_extension 不可用")
                return None

            logger.info(f"[ToolPlayer] MCP: {tool_name}({args})")
            result = mcp_ext.call_tool(tool_name, args)

            if result.success:
                return result.output
            else:
                logger.error(f"[ToolPlayer] MCP {tool_name} failed: {result.error_msg or result.output}")
                return None

        except Exception as e:
            logger.error(f"[ToolPlayer] MCP {tool_name} exception: {e}")
            return None
