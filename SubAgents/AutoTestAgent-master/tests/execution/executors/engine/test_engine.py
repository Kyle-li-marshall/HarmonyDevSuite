"""executors.engine.engine MCPExecutionEngine 本体单测。

Mock 策略复用 delegate_skill e2e 先例：伪造 _stream_request、
_MockDevice/SimpleNamespace 配置、FunctionToolExecutor + spy 工具，
不触网、不依赖 DOM 模型。
"""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from AutoTest.common.config import config_manager
from AutoTest.common.runtime import runtime as agent_registry
from AutoTest.execution.executors.engine import MCPExecutionEngine
from AutoTest.execution.executors.engine.engine import DOM_SYSTEM_PROMPT
from AutoTest.execution.executors.engine.tool_executors import FunctionToolExecutor
from AutoTest.execution.tools.mcp_tools.tool_output import build_tool_output, parse_tool_output

# 最小可解析 layout：Video 元素覆盖点击区域（供录制链路产出 click_caches）
LAYOUT_DATA = json.dumps(
    {
        "attributes": {"type": "orgRoot"},
        "children": [
            {
                "attributes": {
                    "type": "Video",
                    "bounds": "[0,800][1216,2688]",
                    "hierarchy": "orgRoot/root/Video",
                    "id": "video_area",
                },
                "children": [],
            }
        ],
    }
)

# 点击后取证应捕捉到的瞬时 toast（下轮 LLM 感知时已消失）
TOAST_LAYOUT = json.dumps(
    {
        "attributes": {"type": "orgRoot"},
        "children": [
            {
                "attributes": {
                    "type": "Video",
                    "bounds": "[0,800][1216,2688]",
                    "hierarchy": "orgRoot/root/Video",
                    "id": "video_area",
                },
                "children": [],
            },
            {
                "attributes": {"type": "Toast", "text": "开始下载", "bounds": "[400,1300][816,1400]"},
                "children": [],
            },
        ],
    }
)


class _MockScreenshot:
    width = 1216
    height = 2688
    base64_data = "bW9jaw=="
    screenshot_path = "mock_screenshot.png"

    def __init__(self, layout=None):
        self.layout_data = layout


class _MockDevice:
    def __init__(self, layout=None):
        self._layout = layout

    def get_screenshot(self, *args, **kwargs):
        return _MockScreenshot(self._layout)

    def get_current_app(self):
        return "com.mock.app"


class _ToastDevice(_MockDevice):
    """步初截图（save_to_report=True）返回 before，动作后取证返回 after，模拟瞬时 toast。"""

    def __init__(self, before_layout, after_layout):
        super().__init__(before_layout)
        self._after_layout = after_layout
        self.probe_calls = 0

    def get_screenshot(self, save_to_report=True, *args, **kwargs):
        if save_to_report:
            return _MockScreenshot(self._layout)
        self.probe_calls += 1
        return _MockScreenshot(self._after_layout)


def _model_config():
    return SimpleNamespace(
        model_name="mock-model",
        max_tokens=4096,
        temperature=0.1,
        top_p=1.0,
        frequency_penalty=0.0,
        extra_body={},
        base_url="http://localhost:8000/v1",
        api_key="mock-key",
    )


def _agent_config(max_steps=10, post_action_probe=True):
    return SimpleNamespace(
        max_steps=max_steps,
        verbose=False,
        system_prompt=None,
        execute_models=[],
        dom_models=[],
        dom_node_min_count=3,
        max_history_image=2,
        post_action_probe=post_action_probe,
        restate_task_per_step=True,
    )


def _click_tc(log="点击播放", pos=(500, 500)):
    return {
        "id": "call_click",
        "type": "function",
        "function": {
            "name": "click",
            "arguments": json.dumps({"pos": list(pos), "log": log}, ensure_ascii=False),
        },
    }


@pytest.fixture(autouse=True)
def _clean_registry():
    """单例 click_caches 跨用例隔离。"""
    agent_registry.clear_last_click_cache()
    yield
    agent_registry.clear_last_click_cache()


@pytest.fixture()
def make_engine(monkeypatch):
    """工厂 fixture：返回 (engine, click_spy)；感知固定为 visual。"""

    def _factory(*, layout=None, max_steps=10, report=None, fail_click=False, device=None, probe=True, log_tag=None):
        monkeypatch.setattr(
            config_manager,
            "get_effective_config",
            lambda: SimpleNamespace(perception_mode="visual", llm_stream_timeout=0),
        )
        calls = []

        def _click(pos=None, log=None, **kwargs):
            calls.append({"pos": pos, "log": log})
            if fail_click:
                return build_tool_output("click", success=False, error="mock click failure")
            return build_tool_output("click", message=f"tap {pos}")

        tools = [
            {
                "name": "click",
                "description": "点击指定坐标",
                "params_schema": {
                    "type": "object",
                    "properties": {"pos": {"type": "array", "items": {"type": "number"}}},
                },
                "func": _click,
            }
        ]
        engine = MCPExecutionEngine(
            _model_config(),
            _agent_config(max_steps, post_action_probe=probe),
            device or _MockDevice(layout),
            report_generator=report,
            tool_executor=FunctionToolExecutor(tools),
            log_tag=log_tag or "HypiumMCPAgent",
        )
        return engine, calls

    return _factory


@pytest.fixture()
def set_stream(monkeypatch):
    """按预设序列伪造 _stream_request：("tool", tc) / ("finish", raw)。"""

    def _setter(steps):
        state = {"i": 0}

        def fake(self, messages, on_thinking_chunk=None):
            i = min(state["i"], len(steps) - 1)
            state["i"] += 1
            kind, payload = steps[i]
            if kind == "tool":
                self._pending_tool_calls = [payload]
                return "", f"调用工具 {payload['function']['name']}"
            self._pending_tool_calls = None
            return "", payload

        monkeypatch.setattr(MCPExecutionEngine, "_stream_request", fake)

    return _setter


class TestConstruction:
    def test_tool_executor_required(self, make_engine):
        with pytest.raises(ValueError, match="tool_executor is required"):
            MCPExecutionEngine(
                _model_config(), _agent_config(), _MockDevice(), report_generator=None, tool_executor=None
            )

    def test_dom_system_prompt_defaults_to_generic(self, make_engine):
        engine, _ = make_engine()
        assert engine._dom_executor._system_prompt == DOM_SYSTEM_PROMPT

    def test_dom_system_prompt_passthrough(self, make_engine):
        # SkillSubAgent 注入技能流程 DOM prompt：须透传到 DomExecutor
        engine, _ = make_engine()
        custom = MCPExecutionEngine(
            _model_config(),
            _agent_config(),
            _MockDevice(),
            report_generator=None,
            tool_executor=engine._tool_executor,
            dom_system_prompt="技能 DOM 指令",
        )
        assert custom._dom_executor._system_prompt == "技能 DOM 指令"

    def test_log_tag_defaults_to_hypium(self, make_engine):
        # 主 executor 引擎默认 log_tag：日志前缀与 token source 均为 HypiumMCPAgent
        engine, _ = make_engine()
        assert engine._log_tag == "HypiumMCPAgent"
        assert engine._dom_executor._log_tag == "HypiumMCPAgent"
        assert engine._perception._log_tag == "HypiumMCPAgent"

    def test_log_tag_passthrough_for_skill_sub_agent(self, make_engine):
        # SkillSubAgent 注入 log_tag：须贯穿到 DomExecutor 与感知编排器，日志前缀才可区分两 agent
        engine, _ = make_engine(log_tag="SkillSubAgent")
        assert engine._log_tag == "SkillSubAgent"
        assert engine._dom_executor._log_tag == "SkillSubAgent"
        assert engine._perception._log_tag == "SkillSubAgent"


class TestExecuteTool:
    def test_invalid_json_arguments(self, make_engine):
        engine, _ = make_engine()
        output = engine._execute_tool("click", "not-a-json")
        payload = parse_tool_output(output)
        assert payload is not None
        assert payload["success"] is False
        assert "Invalid JSON arguments" in payload["error"]

    def test_log_and_target_text_stripped_from_dispatch(self, make_engine):
        engine, calls = make_engine()
        args = json.dumps({"pos": [10, 20], "log": "点击按钮", "target_text": "按钮"}, ensure_ascii=False)
        engine._execute_tool("click", args)
        assert len(calls) == 1
        assert calls[0]["pos"] == [10, 20]
        assert calls[0]["log"] is None  # log 已剥离，不传给底层工具

    def test_success_envelope(self, make_engine):
        engine, _ = make_engine()
        output = engine._execute_tool("click", json.dumps({"pos": [1, 2]}))
        payload = parse_tool_output(output)
        assert payload["success"] is True
        assert payload["action"] == "click"

    def test_self_reported_failure_propagates(self, make_engine):
        engine, _ = make_engine(fail_click=True)
        output = engine._execute_tool("click", json.dumps({"pos": [1, 2]}))
        payload = parse_tool_output(output)
        assert payload["success"] is False
        assert "mock click failure" in payload["error"]

    def test_click_cache_recorded(self, make_engine):
        engine, _ = make_engine(layout=LAYOUT_DATA)
        # 真实链路中 _execute_step 先截图填充 layout；此处直接置位模拟已截图状态
        engine._current_layout_data = LAYOUT_DATA
        args = json.dumps({"pos": [500, 500], "log": "点击视频"}, ensure_ascii=False)
        engine._execute_tool("click", args)
        caches = agent_registry.get_last_click_caches()
        assert len(caches) >= 1
        assert caches[-1]["action"] == "click"
        assert caches[-1]["target_text"] == ""


class TestPostActionProbe:
    """动作后即时取证：diff 结论以 post_action_check 字段回灌 tool result。"""

    def test_toast_detected_and_fed_back(self, make_engine):
        device = _ToastDevice(LAYOUT_DATA, TOAST_LAYOUT)
        engine, _ = make_engine(device=device)
        engine._current_layout_data = LAYOUT_DATA
        output = engine._execute_tool("click", json.dumps({"pos": [500, 500]}))
        payload = parse_tool_output(output)
        assert payload["success"] is True
        assert "[Toast]'开始下载'" in payload["post_action_check"]
        assert device.probe_calls == 1

    def test_no_change_reports_neutral_conclusion(self, make_engine):
        # before/after 一致：中性结论（不引导模型判定点击失败）
        device = _ToastDevice(LAYOUT_DATA, LAYOUT_DATA)
        engine, _ = make_engine(device=device)
        engine._current_layout_data = LAYOUT_DATA
        output = engine._execute_tool("click", json.dumps({"pos": [500, 500]}))
        payload = parse_tool_output(output)
        assert "无可见变化" in payload["post_action_check"]

    def test_probe_disabled_by_config(self, make_engine):
        device = _ToastDevice(LAYOUT_DATA, TOAST_LAYOUT)
        engine, _ = make_engine(device=device, probe=False)
        engine._current_layout_data = LAYOUT_DATA
        payload = parse_tool_output(engine._execute_tool("click", json.dumps({"pos": [500, 500]})))
        assert "post_action_check" not in payload
        assert device.probe_calls == 0

    def test_probe_skipped_on_tool_failure(self, make_engine):
        device = _ToastDevice(LAYOUT_DATA, TOAST_LAYOUT)
        engine, _ = make_engine(device=device, fail_click=True)
        engine._current_layout_data = LAYOUT_DATA
        payload = parse_tool_output(engine._execute_tool("click", json.dumps({"pos": [1, 2]})))
        assert payload["success"] is False
        assert "post_action_check" not in payload
        assert device.probe_calls == 0

    def test_probe_absent_without_before_snapshot(self, make_engine):
        # 未经 _execute_step 直接调用：无步初快照，不拼结论
        engine, _ = make_engine()
        payload = parse_tool_output(engine._execute_tool("click", json.dumps({"pos": [1, 2]})))
        assert "post_action_check" not in payload

    def test_probe_conclusion_in_run_context(self, make_engine, set_stream):
        # 完整 run 链路：取证结论落入回灌给模型的 tool 消息
        device = _ToastDevice(LAYOUT_DATA, TOAST_LAYOUT)
        engine, _ = make_engine(device=device)
        set_stream([("tool", _click_tc()), ("finish", "任务完成")])
        assert engine.run("点击下载") == "任务完成"
        tool_msgs = [m for m in engine.context if m["role"] == "tool"]
        assert len(tool_msgs) == 1
        assert "[Toast]'开始下载'" in tool_msgs[0]["content"]
        assert device.probe_calls == 1


class TestRunLoop:
    def test_first_step_finish_returns_message(self, make_engine, set_stream):
        engine, _ = make_engine()
        set_stream([("finish", "任务完成：已打开应用")])
        assert engine.run("打开应用") == "任务完成：已打开应用"

    def test_two_steps_then_finish(self, make_engine, set_stream):
        engine, calls = make_engine()
        set_stream([("tool", _click_tc()), ("finish", "任务完成")])
        result = engine.run("点击播放")
        assert result == "任务完成"
        assert len(calls) == 1

    def test_max_steps_reached(self, make_engine, set_stream):
        engine, calls = make_engine(max_steps=2)
        # 两步不同 log，避免 repeat guard 先行强制结项
        set_stream([("tool", _click_tc(log="点击1")), ("tool", _click_tc(log="点击2"))])
        assert engine.run("循环点击") == "Max steps reached"
        assert len(calls) == 2

    def test_is_running_false_after_run(self, make_engine, set_stream):
        engine, _ = make_engine()
        set_stream([("finish", "done")])
        engine.run("任务")
        assert engine.is_running is False


class TestExecuteStepBranches:
    def test_first_step_context_structure(self, make_engine, set_stream):
        engine, _ = make_engine()
        set_stream([("finish", "完成")])
        engine._execute_step("打开设置应用", is_first=True)
        ctx = engine.context
        assert ctx[0]["role"] == "system"
        assert ctx[1]["role"] == "user"
        assert "打开设置应用" in json.dumps(ctx[1]["content"], ensure_ascii=False)

    def test_perception_error_returns_model_error(self, make_engine, monkeypatch):
        engine, _ = make_engine()
        monkeypatch.setattr(engine._perception, "dispatch", MagicMock(side_effect=RuntimeError("boom")))
        result = engine._execute_step("任务", is_first=True)
        assert result.success is False
        assert result.finished is True
        assert result.message.startswith("Model error:")

    def test_no_tool_calls_marks_finished(self, make_engine, set_stream):
        engine, _ = make_engine()
        set_stream([("finish", "任务已完成：全部步骤执行完毕")])
        result = engine._execute_step("任务", is_first=True)
        assert result.finished is True
        assert result.action["_metadata"] == "finish"

    def test_tool_execution_appends_context(self, make_engine, set_stream):
        engine, _ = make_engine()
        set_stream([("tool", _click_tc())])
        result = engine._execute_step("点击播放", is_first=True)
        assert result.finished is False
        roles = [m["role"] for m in engine.context]
        assert roles == ["system", "user", "assistant", "assistant", "tool"]

    def test_finish_keyword_in_raw_content(self, make_engine, set_stream, monkeypatch):
        engine, _ = make_engine()

        def fake(self, messages, on_thinking_chunk=None):
            self._pending_tool_calls = [_click_tc()]
            return "", "操作完成，可以 finish 了"

        monkeypatch.setattr(MCPExecutionEngine, "_stream_request", fake)
        result = engine._execute_step("任务", is_first=True)
        assert result.finished is True


class TestTaskRestate:
    """任务锚定注入：第 2 步起 user 消息重申指令原文与已执行动作。"""

    @staticmethod
    def _last_user_text(engine):
        last_user = [m for m in engine._context if m["role"] == "user"][-1]
        return [item for item in last_user["content"] if item.get("type") == "text"][0]["text"]

    def test_restate_injected_on_followup_step(self, make_engine, set_stream):
        engine, _ = make_engine(max_steps=2)
        set_stream([("tool", _click_tc(log="点击播放")), ("tool", _click_tc(log="再点一次"))])
        engine.run("点击搜索按钮")
        text = self._last_user_text(engine)
        assert text.startswith("** 当前任务 **")
        assert "点击搜索按钮" in text
        assert "** 已执行动作 **" in text
        assert "1、点击播放" in text
        assert "** Screen Info **" in text

    def test_restate_disabled_keeps_legacy_text(self, make_engine, set_stream):
        engine, _ = make_engine(max_steps=2)
        engine.agent_config.restate_task_per_step = False
        set_stream([("tool", _click_tc()), ("tool", _click_tc())])
        engine.run("任务")
        text = self._last_user_text(engine)
        assert text.startswith("** Screen Info **")
        assert "当前任务" not in text

    def test_restate_skipped_when_no_task(self, make_engine, set_stream):
        engine, _ = make_engine(max_steps=2)
        set_stream([("tool", _click_tc()), ("tool", _click_tc())])
        engine.run("")
        text = self._last_user_text(engine)
        assert text.startswith("** Screen Info **")

    def test_run_clears_history_across_runs(self, make_engine, set_stream):
        engine, _ = make_engine()
        set_stream([("tool", _click_tc(log="首次动作")), ("finish", "已完成")])
        engine.run("任务A")
        set_stream([("tool", _click_tc(log="二次动作")), ("finish", "已完成")])
        engine.run("任务B")
        engine._execute_step(is_first=False)
        text = self._last_user_text(engine)
        assert "任务B" in text
        assert "首次动作" not in text
        assert "1、二次动作" in text


class TestManageHistoryImages:
    def test_prune_keeps_recent_images(self, make_engine):
        from AutoTest.execution.executors.message_builder import MessageBuilder

        engine, _ = make_engine()
        for i in range(3):
            engine._context.append(MessageBuilder.create_user_message(text=f"step{i}", image_base64=f"img{i}"))
        engine._manage_history_images(2)
        remaining = []
        for msg in engine._context:
            if isinstance(msg["content"], list):
                has_img = any(item.get("type") == "image_url" for item in msg["content"])
                remaining.append(has_img)
        assert remaining == [False, True, True]

    def test_keep_zero_and_negative(self, make_engine):
        from AutoTest.execution.executors.message_builder import MessageBuilder

        engine, _ = make_engine()
        engine._context.append(MessageBuilder.create_user_message(text="s0", image_base64="i0"))
        engine._context.append(MessageBuilder.create_user_message(text="s1", image_base64="i1"))

        engine._manage_history_images(0)
        assert all(
            not any(item.get("type") == "image_url" for item in msg["content"])
            for msg in engine._context
            if isinstance(msg["content"], list)
        )

        engine._context = [MessageBuilder.create_user_message(text="s", image_base64="i")]
        engine._manage_history_images(-1)
        msg = engine._context[0]
        assert any(item.get("type") == "image_url" for item in msg["content"])


class TestPropertiesAndReset:
    def test_properties_return_copies(self, make_engine, set_stream):
        engine, _ = make_engine()
        set_stream([("finish", "done")])
        engine.run("任务")
        ctx_len = len(engine.context)
        engine.context.append({"role": "user", "content": "pollute"})
        assert len(engine._context) == ctx_len
        engine.history.append("pollute")
        assert all("pollute" not in item for item in engine._history)

    def test_reset_clears_state(self, make_engine, set_stream):
        engine, _ = make_engine()
        set_stream([("finish", "done")])
        engine.run("任务")
        assert engine.step_count == 1
        engine.reset()
        assert engine.step_count == 0
        assert engine.context == []
        assert engine.history == []


class TestStreamRequest:
    @staticmethod
    def _chunk(delta=None, usage=None):
        return SimpleNamespace(usage=usage, choices=[SimpleNamespace(delta=delta)] if delta else [])

    @staticmethod
    def _delta(reasoning=None, content=None, tool_calls=None):
        return SimpleNamespace(reasoning_content=reasoning, content=content, tool_calls=tool_calls)

    def test_accumulates_thinking_content_tool_calls(self, make_engine, monkeypatch):
        engine, _ = make_engine()
        chunks = [
            self._chunk(usage=object()),  # usage chunk 应被跳过
            self._chunk(delta=self._delta(reasoning="思考中")),
            self._chunk(delta=self._delta(content="答案")),
            self._chunk(
                delta=self._delta(
                    tool_calls=[
                        SimpleNamespace(index=0, id="c1", function=SimpleNamespace(name="cli", arguments='{"a":'))
                    ]
                )
            ),
            self._chunk(
                delta=self._delta(
                    tool_calls=[SimpleNamespace(index=0, id=None, function=SimpleNamespace(name=None, arguments="1}"))]
                )
            ),
        ]
        monkeypatch.setattr(
            engine,
            "openai_client",
            SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: iter(chunks)))),
        )
        thinking, raw = engine._stream_request([])
        assert thinking == "思考中"
        assert raw == "答案"
        assert engine._pending_tool_calls == [
            {"id": "c1", "type": "function", "function": {"name": "cli", "arguments": '{"a":1}'}}
        ]

    def test_usage_chunk_reports_tokens(self, make_engine, monkeypatch):
        report = MagicMock()
        engine, _ = make_engine(report=report)
        usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15)
        chunks = [self._chunk(usage=usage), self._chunk(delta=self._delta(content="ok"))]
        monkeypatch.setattr(
            engine,
            "openai_client",
            SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: iter(chunks)))),
        )
        engine._stream_request([])
        assert report.token_usage.call_count == 1
        kwargs = report.token_usage.call_args.kwargs
        assert kwargs["usage"]["input_tokens"] == 10
        assert kwargs["source"] == "HypiumMCPAgent"

    def test_usage_chunk_source_follows_log_tag(self, make_engine, monkeypatch):
        # SkillSubAgent 引擎的 token 上报 source 随 log_tag 区分，报告层按 agent 分桶统计
        report = MagicMock()
        engine, _ = make_engine(report=report, log_tag="SkillSubAgent")
        usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15)
        chunks = [self._chunk(usage=usage), self._chunk(delta=self._delta(content="ok"))]
        monkeypatch.setattr(
            engine,
            "openai_client",
            SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: iter(chunks)))),
        )
        engine._stream_request([])
        kwargs = report.token_usage.call_args.kwargs
        assert kwargs["source"] == "SkillSubAgent"
