"""perception.orchestrator 三模式分派与两段式编排契约测试。

用 stub DomExecutor / visual_decider / action_builder 验证：
- visual：纯视觉透传；
- dom：采纳预决策三态（action/finished/fallback）；
- visual-first：黑屏预检命中时跳过视觉直接 DOM、DOM fallback 回退视觉、
  非黑屏走视觉；
- pre_step_dom：参数透传给 DomExecutor。
"""

import base64
from datetime import datetime
from io import BytesIO
from types import SimpleNamespace

from PIL import Image

from AutoTest.execution.perception.dom_executor import DomExecResult
from AutoTest.execution.perception.orchestrator import (
    PerceptionOrchestrator,
    VisualDecision,
)

T1 = datetime(2026, 8, 22, 10, 0, 0)
T2 = datetime(2026, 8, 22, 10, 0, 5)


def _png_b64(color: tuple[int, int, int], size: tuple[int, int] = (64, 64)) -> str:
    """生成指定纯色的 PNG base64（黑/白截图 stub）。"""
    img = Image.new("RGB", size, color=color)
    buffered = BytesIO()
    img.save(buffered, format="PNG")
    return base64.b64encode(buffered.getvalue()).decode("utf-8")


class DomExecutorStub:
    """记录调用的 DomExecutor 替身。"""

    def __init__(self, result: DomExecResult) -> None:
        self.result = result
        self.calls: list[dict] = []

    def try_action(
        self, layout_data, screenshot, step_count, task=None, history=None, screen_sizes=None
    ) -> DomExecResult:
        self.calls.append(
            {
                "layout_data": layout_data,
                "screenshot": screenshot,
                "step_count": step_count,
                "task": task,
                "history": history,
                "screen_sizes": screen_sizes,
            }
        )
        return self.result


class VisualDeciderStub:
    """记录调用次数的 visual_decider 替身。"""

    def __init__(self, decision: VisualDecision) -> None:
        self.decision = decision
        self.call_count = 0

    def __call__(self) -> VisualDecision:
        self.call_count += 1
        return self.decision


class ActionBuilderStub:
    """记录入参的 action_builder 替身。"""

    def __init__(self) -> None:
        self.received: list = []

    def __call__(self, tool_calls):
        self.received.append(tool_calls)
        return {"_metadata": "do", "action": "Tap", "log": "点击播放按钮"}


_DEFAULT_TOOL_CALLS: list = [{"id": "c1", "function": {"name": "click", "arguments": "{}"}}]
# 哨兵对象区分「未传 tool_calls」与「显式传 None」
_UNSET = object()


def _visual_decision(raw_content: str = "点击播放按钮", tool_calls=_UNSET) -> VisualDecision:
    return VisualDecision(
        llm_start_time=T1,
        llm_end_time=T2,
        thinking="分析屏幕",
        raw_content=raw_content,
        tool_calls=_DEFAULT_TOOL_CALLS if tool_calls is _UNSET else tool_calls,
    )


def _make_orchestrator(dom_result: DomExecResult, visual: VisualDecision):
    dom_stub = DomExecutorStub(dom_result)
    visual_stub = VisualDeciderStub(visual)
    builder = ActionBuilderStub()
    orch = PerceptionOrchestrator(
        dom_executor=dom_stub,
        visual_decider=visual_stub,
        action_builder=builder,
    )
    return orch, dom_stub, visual_stub, builder


class TestDispatchVisual:
    def test_visual_mode_uses_visual_decider(self):
        visual = _visual_decision()
        orch, dom_stub, visual_stub, builder = _make_orchestrator(DomExecResult(state="fallback"), visual)

        outcome = orch.dispatch("visual", None, "layout", "shot", 1, "任务", [])

        assert visual_stub.call_count == 1
        assert dom_stub.calls == []
        assert outcome.tool_calls == visual.tool_calls
        assert outcome.action == {"_metadata": "do", "action": "Tap", "log": "点击播放按钮"}
        assert (outcome.llm_start_time, outcome.llm_end_time) == (T1, T2)
        assert outcome.thinking == "分析屏幕"
        assert outcome.raw_content == "点击播放按钮"

    def test_visual_mode_no_tool_calls(self):
        visual = _visual_decision(raw_content="任务已完成", tool_calls=None)
        orch, _, _, builder = _make_orchestrator(DomExecResult(state="fallback"), visual)

        outcome = orch.dispatch("visual", None, "layout", "shot", 1, "任务", [])

        assert outcome.tool_calls is None
        assert builder.received == [None]


class TestDispatchDom:
    def test_dom_action_adopts_tool_calls(self):
        dom_calls = [{"id": "d1", "function": {"name": "click", "arguments": "{}"}}]
        visual = _visual_decision()
        orch, _, visual_stub, builder = _make_orchestrator(DomExecResult(state="action", tool_calls=dom_calls), visual)

        outcome = orch.dispatch(
            "dom", DomExecResult(state="action", tool_calls=dom_calls), "layout", "shot", 2, "任务", []
        )

        assert visual_stub.call_count == 0
        assert builder.received == [dom_calls]
        assert outcome.tool_calls == dom_calls
        assert outcome.thinking == ""
        assert outcome.raw_content == "点击播放按钮"  # 取 action.log
        assert outcome.action["action"] == "Tap"

    def test_dom_finished_builds_finish_action(self):
        visual = _visual_decision()
        orch, _, visual_stub, _ = _make_orchestrator(DomExecResult(state="fallback"), visual)

        outcome = orch.dispatch(
            "dom", DomExecResult(state="finished", message="任务完成：通过"), "layout", "shot", 2, "任务", []
        )

        assert visual_stub.call_count == 0
        assert outcome.tool_calls is None
        assert outcome.action == {"_metadata": "finish", "message": "任务完成：通过"}
        assert outcome.raw_content == "任务完成：通过"
        assert outcome.thinking == ""

    def test_dom_fallback_falls_to_visual(self):
        visual = _visual_decision()
        orch, _, visual_stub, _ = _make_orchestrator(DomExecResult(state="fallback"), visual)

        outcome = orch.dispatch("dom", DomExecResult(state="fallback"), "layout", "shot", 2, "任务", [])

        assert visual_stub.call_count == 1
        assert outcome.tool_calls == visual.tool_calls
        assert outcome.raw_content == "点击播放按钮"

    def test_dom_none_result_falls_to_visual(self):
        visual = _visual_decision()
        orch, _, visual_stub, _ = _make_orchestrator(DomExecResult(state="fallback"), visual)

        outcome = orch.dispatch("dom", None, "layout", "shot", 2, "任务", [])

        assert visual_stub.call_count == 1
        assert outcome.tool_calls == visual.tool_calls


class TestDispatchVisualFirst:
    def test_visual_first_normal_skips_dom(self):
        visual = _visual_decision(raw_content="正常输出")
        orch, dom_stub, visual_stub, _ = _make_orchestrator(DomExecResult(state="fallback"), visual)

        outcome = orch.dispatch("visual-first", None, "layout", "shot", 3, "任务", [])

        assert visual_stub.call_count == 1
        assert dom_stub.calls == []
        assert outcome.tool_calls == visual.tool_calls
        assert outcome.raw_content == "正常输出"

    def test_visual_first_real_image_not_black_uses_visual(self):
        # 真实非黑截图（白屏）→ 走视觉路径，不调 DOM
        visual = _visual_decision()
        shot = SimpleNamespace(base64_data=_png_b64((255, 255, 255)))
        orch, dom_stub, visual_stub, _ = _make_orchestrator(DomExecResult(state="fallback"), visual)

        outcome = orch.dispatch("visual-first", None, "layout", shot, 3, "任务", [])

        assert visual_stub.call_count == 1
        assert dom_stub.calls == []
        assert outcome.tool_calls == visual.tool_calls

    def test_black_screen_skips_visual_uses_dom_action(self):
        visual = _visual_decision()
        dom_calls = [{"id": "d1", "function": {"name": "click", "arguments": "{}"}}]
        orch, dom_stub, visual_stub, builder = _make_orchestrator(
            DomExecResult(state="action", tool_calls=dom_calls), visual
        )
        shot = SimpleNamespace(base64_data=_png_b64((0, 0, 0)))

        outcome = orch.dispatch("visual-first", None, "layout", shot, 3, "任务", [])

        assert visual_stub.call_count == 0
        assert len(dom_stub.calls) == 1
        assert dom_stub.calls[0]["task"] == "任务"
        assert builder.received == [dom_calls]
        assert outcome.tool_calls == dom_calls
        assert outcome.action["action"] == "Tap"
        assert outcome.thinking == ""

    def test_black_screen_dom_finished(self):
        visual = _visual_decision()
        orch, _, visual_stub, _ = _make_orchestrator(DomExecResult(state="finished", message="任务完成：受阻"), visual)
        shot = SimpleNamespace(base64_data=_png_b64((0, 0, 0)))

        outcome = orch.dispatch("visual-first", None, "layout", shot, 3, "任务", [])

        assert visual_stub.call_count == 0
        assert outcome.tool_calls is None
        assert outcome.action == {"_metadata": "finish", "message": "任务完成：受阻"}
        assert outcome.raw_content == "任务完成：受阻"

    def test_black_screen_dom_fallback_uses_visual(self):
        # 黑屏但 DOM 不可用（fallback）→ 回退视觉兜底
        visual = _visual_decision()
        orch, dom_stub, visual_stub, _ = _make_orchestrator(DomExecResult(state="fallback"), visual)
        shot = SimpleNamespace(base64_data=_png_b64((0, 0, 0)))

        outcome = orch.dispatch("visual-first", None, "layout", shot, 3, "任务", [])

        assert len(dom_stub.calls) == 1
        assert visual_stub.call_count == 1
        assert outcome.tool_calls == visual.tool_calls
        assert outcome.raw_content == "点击播放按钮"

    def test_black_screen_outcomes_carry_flag(self):
        # 黑屏路径的产出（action/finished/fallback）均携带 black_screen 标记，
        # 供报告层标记步骤、verify 层降级 DOM 布局验证
        black_shot = SimpleNamespace(base64_data=_png_b64((0, 0, 0)))
        dom_calls = [{"id": "d1", "function": {"name": "click", "arguments": "{}"}}]

        orch, _, _, _ = _make_orchestrator(DomExecResult(state="action", tool_calls=dom_calls), _visual_decision())
        assert orch.dispatch("visual-first", None, "layout", black_shot, 3, "任务", []).black_screen is True

        orch, _, _, _ = _make_orchestrator(DomExecResult(state="finished", message="任务完成"), _visual_decision())
        assert orch.dispatch("visual-first", None, "layout", black_shot, 3, "任务", []).black_screen is True

        orch, _, _, _ = _make_orchestrator(DomExecResult(state="fallback"), _visual_decision())
        assert orch.dispatch("visual-first", None, "layout", black_shot, 3, "任务", []).black_screen is True

    def test_non_black_screen_outcome_no_flag(self):
        visual = _visual_decision()
        orch, _, _, _ = _make_orchestrator(DomExecResult(state="fallback"), visual)
        shot = SimpleNamespace(base64_data=_png_b64((255, 255, 255)))

        outcome = orch.dispatch("visual-first", None, "layout", shot, 3, "任务", [])

        assert outcome.black_screen is False

    def test_dom_and_visual_mode_outcomes_no_flag(self):
        # dom/visual 模式无黑屏预检，标记恒为 False（verify 侧由像素兜底覆盖）
        visual = _visual_decision()
        orch, _, _, _ = _make_orchestrator(DomExecResult(state="action"), visual)

        assert orch.dispatch("dom", None, "layout", "shot", 1, "任务", []).black_screen is False
        assert orch.dispatch("visual", None, "layout", "shot", 1, "任务", []).black_screen is False


class TestPreStepDom:
    def test_pre_step_dom_delegates_with_args(self):
        dom_calls = [{"id": "d1", "function": {"name": "click", "arguments": "{}"}}]
        orch, dom_stub, _, _ = _make_orchestrator(
            DomExecResult(state="action", tool_calls=dom_calls), _visual_decision()
        )

        history = [{"role": "user", "content": "历史"}]
        result = orch.pre_step_dom("layout-data", "shot-obj", 5, task="当前任务", history=history)

        assert result.state == "action"
        assert result.tool_calls == dom_calls
        assert len(dom_stub.calls) == 1
        call = dom_stub.calls[0]
        assert call["layout_data"] == "layout-data"
        assert call["screenshot"] == "shot-obj"
        assert call["step_count"] == 5
        assert call["task"] == "当前任务"
        assert call["history"] == history

    def test_pre_step_dom_passes_screen_sizes(self):
        # screen_sizes 快照原样透传给 DomExecutor（屏幕旋转后历史坐标不失真的前提）
        orch, dom_stub, _, _ = _make_orchestrator(DomExecResult(state="fallback"), _visual_decision())
        sizes = {"call_1": (1280, 2832)}

        orch.pre_step_dom("layout", "shot", 1, task="任务", history=[], screen_sizes=sizes)

        assert dom_stub.calls[0]["screen_sizes"] is sizes

    def test_action_builder_receives_visual_tool_calls(self):
        visual = _visual_decision()
        orch, _, _, builder = _make_orchestrator(DomExecResult(state="fallback"), visual)

        orch.dispatch("visual", None, "layout", "shot", 1, "任务", [])

        assert builder.received == [visual.tool_calls]
