"""感知编排：按 perception_mode 调度 DOM/视觉感知，产出统一决策结果。

从 :class:`~AutoTest.execution.executors.engine.MCPExecutionEngine._execute_step`
抽取的纯编排逻辑（两段式）：

- :meth:`PerceptionOrchestrator.pre_step_dom`：dom mode 在本步上下文 append
  **前**的 DOM 预决策（history 为 append 前快照）；
- :meth:`PerceptionOrchestrator.dispatch`：三模式（visual / dom / visual-first）
  分派，在本步上下文 append **后**调用（visual-first 黑屏降级时的 DOM 调用
  使用 append 后快照）。

visual-first 黑屏降级：截图预检为全屏黑屏时跳过视觉 LLM 调用，直接 DOM
感知；DOM 不可用（fallback）时回退视觉兜底。

时序约束由调用方（engine）保证：两段之间插入本步 system/user 消息构建。
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from AutoTest.common.logger import logger
from AutoTest.execution.perception.dom_executor import DomExecResult, DomExecutor
from AutoTest.execution.perception.screen_analyzer import is_full_black_screen


@dataclass
class VisualDecision:
    """视觉决策产出（视觉 LLM 调用结果，不含 action）。"""

    llm_start_time: datetime
    llm_end_time: datetime
    thinking: str
    raw_content: str
    tool_calls: list[dict[str, Any]] | None


@dataclass
class PerceptionOutcome:
    """感知编排单步产出，与 _execute_step 决策段输出一一对应。"""

    llm_start_time: datetime
    llm_end_time: datetime
    thinking: str
    raw_content: str
    action: dict[str, Any]
    tool_calls: list[dict[str, Any]] | None
    # 本步截图预检为全屏黑屏（无论 DOM 是否成功），供报告层标记步骤、
    # verify 层据此降级为 DOM 布局验证
    black_screen: bool = False


class PerceptionOrchestrator:
    """按 perception_mode 调度 DOM/视觉感知。

    通过回调与引擎解耦：``visual_decider``（视觉 LLM 调用，含重试）、
    ``action_builder``（tool_calls → 报告 action dict），自身不持有引擎状态、
    不读全局配置。感知异常不在本层捕获（由调用方统一处理）；
    DomExecutor 内部自兜底，任何失败均返回 fallback。
    """

    def __init__(
        self,
        dom_executor: DomExecutor,
        visual_decider: Callable[[], VisualDecision],
        action_builder: Callable[[list[dict[str, Any]] | None], dict[str, Any]],
        log_tag: str = "HypiumMCPAgent",
    ) -> None:
        self._dom_executor = dom_executor
        self._visual_decider = visual_decider
        self._action_builder = action_builder
        # 日志前缀的 agent 标识：由引擎注入（HypiumMCPAgent / SkillSubAgent），区分两 agent 的感知编排日志
        self._log_tag = log_tag

    def pre_step_dom(
        self,
        layout_data: str | None,
        screenshot,
        step_count: int,
        task: str,
        history: list[dict[str, Any]],
        screen_sizes: dict[str, tuple[int, int]] | None = None,
    ) -> DomExecResult:
        """dom mode 专用：本步上下文 append 前的 DOM 预决策。"""
        return self._dom_executor.try_action(
            layout_data, screenshot, step_count, task=task, history=history, screen_sizes=screen_sizes
        )

    def dispatch(
        self,
        mode: str,
        dom_result: DomExecResult | None,
        layout_data: str | None,
        screenshot,
        step_count: int,
        task: str,
        history: list[dict[str, Any]],
        screen_sizes: dict[str, tuple[int, int]] | None = None,
    ) -> PerceptionOutcome:
        """按 mode 分派感知路径，产出统一决策结果。

        - visual: 纯视觉；
        - dom: 采纳预决策的 action/finished，fallback 回退视觉；
        - visual-first: 黑屏预检命中时直接 DOM 感知（跳过视觉调用），
          非黑屏或 DOM 不可用则走视觉。
        """
        if mode == "visual-first":
            return self._dispatch_visual_first(layout_data, screenshot, step_count, task, history, screen_sizes)
        if mode == "dom":
            return self._dispatch_dom(dom_result)
        return self._from_visual()

    def _dispatch_dom(self, dom_result: DomExecResult | None) -> PerceptionOutcome:
        """dom mode：采纳预决策三态，fallback 回退视觉。"""
        outcome = self._from_dom_result(dom_result)
        if outcome is not None:
            return outcome
        return self._from_visual()

    def _dispatch_visual_first(
        self,
        layout_data: str | None,
        screenshot,
        step_count: int,
        task: str,
        history: list[dict[str, Any]],
        screen_sizes: dict[str, tuple[int, int]] | None = None,
    ) -> PerceptionOutcome:
        """visual-first mode：黑屏预检命中 → 直接 DOM；否则视觉。"""
        if not is_full_black_screen(getattr(screenshot, "base64_data", None)):
            return self._from_visual()

        logger.info(f"[{self._log_tag}] Full black screen detected, using DOM perception directly")
        dom_result = self._dom_executor.try_action(
            layout_data, screenshot, step_count, task=task, history=history, screen_sizes=screen_sizes
        )
        outcome = self._from_dom_result(dom_result)
        if outcome is None:
            logger.info(f"[{self._log_tag}] DOM unavailable on black screen, fallback to visual")
            outcome = self._from_visual()
        outcome.black_screen = True
        return outcome

    def _from_dom_result(self, dom_result: DomExecResult | None) -> PerceptionOutcome | None:
        """DOM 三态结果 → 统一产出；fallback（或 None 输入）返回 None，由调用方回退视觉。"""
        state = dom_result.state if dom_result else "fallback"
        if state == "action":
            tool_calls = dom_result.tool_calls
            action = self._action_builder(tool_calls)
            now = datetime.now()
            return PerceptionOutcome(
                llm_start_time=now,
                llm_end_time=now,
                thinking="",
                raw_content=action.get("log", "DOM action"),
                action=action,
                tool_calls=tool_calls,
            )
        if state == "finished":
            message = dom_result.message or "任务已完成"
            now = datetime.now()
            return PerceptionOutcome(
                llm_start_time=now,
                llm_end_time=now,
                thinking="",
                raw_content=message,
                action={"_metadata": "finish", "message": message},
                tool_calls=None,
            )
        return None

    def _from_visual(self) -> PerceptionOutcome:
        """视觉决策 → 统一产出（action 由 action_builder 从 tool_calls 构建）。"""
        visual = self._visual_decider()
        action = self._action_builder(visual.tool_calls)
        return PerceptionOutcome(
            llm_start_time=visual.llm_start_time,
            llm_end_time=visual.llm_end_time,
            thinking=visual.thinking,
            raw_content=visual.raw_content,
            action=action,
            tool_calls=visual.tool_calls,
        )
