"""delegate_skill 取消竞态回归：engine.reset() 必须在工作线程内串行执行。

线上「空 messages」400 根因：外层协程被 asyncio 取消（如 wait_for 用例
超时）时，CancelledError 是 BaseException，不进 ``except Exception``，
但外层 ``finally`` 照常执行；若 reset 放在外层协程 finally，会与仍在
运行的工作线程（``asyncio.to_thread`` 无法被强杀）并发清空 engine 的
context / _current_screenshot，产生空 messages 请求与无截图调用。
"""

import asyncio
import json
import threading
import time
from types import SimpleNamespace

import pytest

from AutoTest.common.config import AgentConfig, config_manager
from AutoTest.common.runtime import runtime as agent_registry
from AutoTest.execution.executors.engine import MCPExecutionEngine
from AutoTest.execution.executors.engine.tool_executors import FunctionToolExecutor
from AutoTest.execution.executors.skill_sub_agent import agent as skill_agent_module
from AutoTest.execution.tools.mcp_tools.registry import TOOL_REGISTRY, skill_manager

SKILL_NAME = "mock_skill"
# 工作线程内 run 持续时长，须大于外层 wait_for 超时，保证取消发生在 run 进行中
RUN_DURATION = 0.3
WAIT_TIMEOUT = 0.05


class _MockDevice:
    def get_screenshot(self, *args, **kwargs):
        return SimpleNamespace(width=1216, height=2688, base64_data="", screenshot_path=None, layout_data=None)

    def get_current_app(self):
        return "com.mock.app"


@pytest.fixture()
def env(monkeypatch, tmp_path):
    """装配 delegate_skill 全链路 mock：技能注册、prompt/配置、引擎 run/reset 桩。"""
    saved_skills = skill_manager.skills
    skill_manager.skills = {
        SKILL_NAME: {
            "metadata": {"name": SKILL_NAME, "description": "mock"},
            "content": "1. 模拟长耗时步骤",
            "file_path": str(tmp_path),
            "scripts_dir": None,
            "references_dir": None,
            "assets_dir": None,
        }
    }
    # 绕开模板加载（模板路径依赖 config.yaml prompts 配置，与本测试无关）
    monkeypatch.setattr(skill_agent_module, "build_skill_system_prompt", lambda name, content: "skill-system")
    monkeypatch.setattr(skill_agent_module, "build_skill_dom_system_prompt", lambda name, content: "skill-dom-system")
    monkeypatch.setattr(
        config_manager,
        "get_effective_config",
        lambda: SimpleNamespace(perception_mode="visual", skill_max_steps=0),
    )

    executor_agent = SimpleNamespace(
        tool_executor=FunctionToolExecutor([]),
        model_config=SimpleNamespace(
            model_name="mock-model",
            max_tokens=4096,
            temperature=0.1,
            top_p=1.0,
            frequency_penalty=0.0,
            extra_body={},
            base_url="http://localhost:8000/v1",
            api_key="mock-key",
        ),
        agent_config=AgentConfig(max_steps=10, execute_models=[], dom_models=[]),
        device=_MockDevice(),
        report_generator=None,
    )
    saved_executor = agent_registry.get_executor_agent()
    agent_registry.set_executor_agent(executor_agent)

    events: list[tuple[str, str]] = []
    reset_done = threading.Event()

    def fake_run(self, task):
        events.append(("run_start", threading.current_thread().name))
        # 模拟运行中填充 context；外层取消后引擎仍在使用它
        self._context = [{"role": "user", "content": task}]
        time.sleep(RUN_DURATION)
        # 取消此刻必然已发生（wait_for 早已超时）：context 若被并发清空即竞态
        events.append(("context_alive_after_cancel", len(self._context)))
        events.append(("run_end", threading.current_thread().name))
        return "done"

    def fake_reset(self):
        events.append(("reset", threading.current_thread().name))
        reset_done.set()

    monkeypatch.setattr(MCPExecutionEngine, "run", fake_run)
    monkeypatch.setattr(MCPExecutionEngine, "reset", fake_reset)

    yield SimpleNamespace(events=events, reset_done=reset_done)

    agent_registry.set_executor_agent(saved_executor)
    skill_manager.skills = saved_skills


class TestDelegateSkillCancelRace:
    async def test_reset_serialized_in_worker_thread_after_cancel(self, env):
        """外层取消后 reset 等待 run 结束，在同一工作线程内串行执行。"""
        from agents.tool import ToolContext
        from agents.usage import Usage

        skill_args = json.dumps({"skill_name": SKILL_NAME, "task": "模拟任务"}, ensure_ascii=False)
        ctx = ToolContext(
            context={},
            usage=Usage(),
            tool_name="delegate_skill",
            tool_call_id="call_reset_race",
            tool_arguments=skill_args,
        )

        # 外层超时取消协程：CancelledError 不进 delegate_skill 的 except Exception
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(
                TOOL_REGISTRY["delegate_skill"].on_invoke_tool(ctx, skill_args),
                timeout=WAIT_TIMEOUT,
            )

        # 工作线程无法被取消：等待其内部 finally 完成 reset（事件同步，非固定 sleep）
        assert await asyncio.to_thread(env.reset_done.wait, 10), "工作线程内 reset 未执行"

        names = [e[0] for e in env.events]
        # reset 在 run 结束之后串行执行，而非取消瞬间与 run 并发
        assert names == ["run_start", "context_alive_after_cancel", "run_end", "reset"]
        # run 期间 context 未被外层协程并发清空（旧 bug 此处为 0 → 空 messages 请求）
        assert env.events[1][1] > 0
        # reset 与 run 在同一工作线程内执行（而非主协程线程）
        assert env.events[3][1] == env.events[0][1]
        assert env.events[3][1] != threading.main_thread().name
