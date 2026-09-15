"""engine._stream_request 流式熔断与取消检查点测试。

不触网：伪造 openai_client 返回可控行为的 _FakeStream，
覆盖超时熔断、取消断流、no_retry 语义与 run() 步间取消。
"""

import threading
import time
from types import SimpleNamespace

import pytest

from AutoTest.common.cancel_token import TaskCancelledError, cancel_scope, current_cancel_token
from AutoTest.common.config import config_manager
from AutoTest.execution.executors.engine.engine import LLMStreamTimeoutError, MCPExecutionEngine
from AutoTest.execution.executors.engine.tool_executors import FunctionToolExecutor


class _MockScreenshot:
    width = 1216
    height = 2688
    base64_data = "bW9jaw=="
    screenshot_path = "mock_screenshot.png"
    layout_data = None


class _MockDevice:
    def get_screenshot(self, *args, **kwargs):
        return _MockScreenshot()

    def get_current_app(self):
        return "com.mock.app"


def _content_chunk(text: str) -> SimpleNamespace:
    delta = SimpleNamespace(reasoning_content=None, content=text, tool_calls=None)
    choice = SimpleNamespace(delta=delta)
    return SimpleNamespace(choices=[choice], usage=None)


class _FakeStream:
    """可控流：无限产出 content chunk，chunk 间可注入延时，记录 close()。"""

    def __init__(self, chunk_delay: float = 0.0):
        self.chunk_delay = chunk_delay
        self.closed = False
        self.yielded = 0

    def close(self):
        self.closed = True

    def __iter__(self):
        while not self.closed:
            if self.chunk_delay:
                time.sleep(self.chunk_delay)
            self.yielded += 1
            yield _content_chunk("x")


class _FakeCreate:
    """伪造 chat.completions.create：记录调用次数，返回持有的 _FakeStream。"""

    def __init__(self, stream: _FakeStream):
        self._stream = stream
        self.calls = 0

    def __call__(self, **kwargs):
        self.calls += 1
        return self._stream


def _model_config() -> SimpleNamespace:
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


def _agent_config(max_steps: int = 10) -> SimpleNamespace:
    return SimpleNamespace(
        max_steps=max_steps,
        verbose=False,
        system_prompt=None,
        execute_models=[],
        dom_models=[],
        dom_node_min_count=3,
        max_history_image=2,
    )


@pytest.fixture()
def make_engine(monkeypatch):
    """工厂 fixture：注入感知模式与流式超时配置，伪造 openai_client。"""

    def _factory(*, stream_timeout: float, chunk_delay: float = 0.001):
        monkeypatch.setattr(
            config_manager,
            "get_effective_config",
            lambda: SimpleNamespace(perception_mode="visual", llm_stream_timeout=stream_timeout),
        )
        stream = _FakeStream(chunk_delay=chunk_delay)
        create = _FakeCreate(stream)
        engine = MCPExecutionEngine(
            _model_config(),
            _agent_config(),
            _MockDevice(),
            tool_executor=FunctionToolExecutor([]),
        )
        engine.openai_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        return engine, stream, create

    return _factory


class TestStreamTimeoutGuard:
    def test_timeout_closes_stream_and_raises(self, make_engine):
        engine, stream, _ = make_engine(stream_timeout=0.05, chunk_delay=0.01)
        with pytest.raises(LLMStreamTimeoutError, match="熔断"):
            engine._stream_request([])
        assert stream.closed is True

    def test_timeout_not_retried(self, make_engine):
        """no_retry 语义：熔断后 create 只被调用一次，不进入重试。"""
        engine, _, create = make_engine(stream_timeout=0.05, chunk_delay=0.01)
        with pytest.raises(LLMStreamTimeoutError):
            engine._stream_request([])
        assert create.calls == 1

    def test_zero_timeout_disables_guard(self, make_engine):
        """llm_stream_timeout=0 关闭熔断：流自然耗尽后正常返回。"""
        engine, stream, _ = make_engine(stream_timeout=0, chunk_delay=0.0)
        stream.close()  # 预关闭使迭代立即结束，模拟正常短流
        thinking, raw = engine._stream_request([])
        assert thinking == ""
        assert raw == ""


class TestStreamCancelGuard:
    def test_cancel_closes_stream_and_raises(self, make_engine):
        engine, stream, _ = make_engine(stream_timeout=0, chunk_delay=0.005)
        with cancel_scope() as token:
            # 线程内延迟取消：先产出若干 chunk 再 cancel，验证 chunk 检查点生效
            timer = threading.Timer(0.03, token.cancel, args=("任务执行超时",))
            timer.start()
            try:
                with pytest.raises(TaskCancelledError, match="任务执行超时"):
                    engine._stream_request([])
            finally:
                timer.cancel()
        assert stream.closed is True

    def test_no_token_outside_scope_stream_unaffected(self, make_engine):
        """无令牌上下文（回放/单测）不受检查点影响：短流正常返回。"""
        assert current_cancel_token() is None
        engine, stream, _ = make_engine(stream_timeout=0, chunk_delay=0.0)
        stream.close()
        thinking, raw = engine._stream_request([])
        assert (thinking, raw) == ("", "")

    def test_cancelled_before_request_not_sent(self, make_engine):
        """请求前预检：token 已取消（如用例超时后）则直接抛出，create 根本不发出。"""
        engine, _, create = make_engine(stream_timeout=0)
        with cancel_scope() as token:
            token.cancel("任务执行超时")
            with pytest.raises(TaskCancelledError):
                engine._stream_request([])
        assert create.calls == 0


class TestDecideVisualCancelGuard:
    """超时取消链路回归：_decide_visual 不得对已取消任务重发模型请求。

    线上根因之一：用例超时后 _decide_visual 的重试装饰器把
    TaskCancelledError 当可重试异常，sleep 后再次发出无效请求，
    引擎状态已被并发 reset，导致「空 messages」400。
    """

    def test_decide_visual_cancel_not_retried(self, make_engine, monkeypatch):
        """no_retry 语义：取消异常从 _stream_request 抛出后直接终止，不进入重试循环。"""
        engine, _, _ = make_engine(stream_timeout=0)
        calls = []

        def raise_cancelled(messages, on_thinking_chunk=None):
            calls.append(messages)
            raise TaskCancelledError("任务执行超时")

        monkeypatch.setattr(engine, "_stream_request", raise_cancelled)
        with cancel_scope() as token:
            token.cancel("任务执行超时")
            with pytest.raises(TaskCancelledError):
                engine._decide_visual()
        assert len(calls) == 1

    def test_decide_visual_cancel_no_extra_request(self, make_engine):
        """B+C 联动（线上场景）：流中途取消后 _decide_visual 不再发出第二次模型请求。"""
        engine, _, create = make_engine(stream_timeout=0, chunk_delay=0.005)
        with cancel_scope() as token:
            timer = threading.Timer(0.03, token.cancel, args=("任务执行超时",))
            timer.start()
            try:
                with pytest.raises(TaskCancelledError):
                    engine._decide_visual()
            finally:
                timer.cancel()
        assert create.calls == 1


class TestRunStepCancelGuard:
    def test_run_aborts_between_steps_when_cancelled(self, make_engine, monkeypatch):
        """第一步未完成、步间已取消：run() 抛 TaskCancelledError 且不再执行下一步。"""
        engine, _, _ = make_engine(stream_timeout=0)
        step_calls = []

        def fake_step(user_prompt=None, is_first=False):
            step_calls.append(is_first)
            engine._step_count += 1  # 补齐真实 _execute_step 的步数递增，防 while 失界
            return SimpleNamespace(success=True, finished=False, action={}, thinking="", message="")

        monkeypatch.setattr(engine, "_execute_step", fake_step)
        with cancel_scope() as token:
            token.cancel("任务执行超时")
            with pytest.raises(TaskCancelledError):
                engine.run("任务")
        # 仅首步执行，步间检查点拦截了后续步骤
        assert step_calls == [True]

    def test_run_completes_when_not_cancelled(self, make_engine, monkeypatch):
        engine, _, _ = make_engine(stream_timeout=0)
        monkeypatch.setattr(
            engine,
            "_execute_step",
            lambda user_prompt=None, is_first=False: SimpleNamespace(
                success=True, finished=True, action={}, thinking="", message="done"
            ),
        )
        with cancel_scope():
            assert engine.run("任务") == "done"


class TestExecuteStepCancelGuard:
    @pytest.mark.parametrize("exc", [TaskCancelledError, LLMStreamTimeoutError])
    def test_step_terminal_error_returns_finished_without_reraise(self, make_engine, monkeypatch, exc):
        """预期终止类异常（用例取消/流式熔断）：_execute_step 不上抛，返回 finished 的失败结果（不打堆栈）。"""

        def raise_terminal(*args, **kwargs):
            raise exc("预期终止")

        engine, _, _ = make_engine(stream_timeout=0)
        monkeypatch.setattr(engine, "_perception", SimpleNamespace(dispatch=raise_terminal))
        result = engine._execute_step("任务", is_first=True)
        assert result.finished is True
        assert result.success is False
        assert "预期终止" in result.message
