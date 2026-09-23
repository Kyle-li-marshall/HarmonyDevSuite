"""create_planner_agent 的 executor 复用/重建策略测试。

引擎（MCPExecutionEngine）构造时固定持有 report_generator/device 引用：
跨用例复用旧 executor 会把后续用例的 execute 子步骤/截图/token 写入
上个用例的报告（2026-09-01 批次会话 4b349205 实证）。此处验证
"同一用例复用、跨用例重建"的身份校验策略，全程 mock 不触网不连设备。
"""

from types import SimpleNamespace

import pytest

from AutoTest.common.runtime import runtime
from AutoTest.execution.planner import planner_agent as planner_agent_module
from AutoTest.execution.planner.planner_agent import create_planner_agent


def _config() -> SimpleNamespace:
    """create_planner_agent 所需的最小配置（dom_models 置空跳过 DOM 感知分支）。"""
    return SimpleNamespace(
        decision_models=[{"model_name": "mock-decision"}],
        dom_models=[],
        execute_model_name="mock-executor",
        execute_base_url="http://localhost",
        execute_api_version=None,
        execute_api_key="key",
        execute_provider="hypium_mcp_agent",
        verbose=False,
        execute_max_steps=5,
        execute_mode="mcp",
        execute_system_prompt=None,
        execute_max_history_image=2,
        dom_node_min_count=50,
        execute_models=[],
    )


@pytest.fixture()
def created_executors(monkeypatch):
    """打桩外部依赖（模型/Agent/技能/提示词），捕获新建的 executor 实例。"""
    created = []

    class FakeExecuteAgent:
        def __init__(self, model_config, agent_config, device, report_generator, **kwargs):
            self.model_config = model_config
            self.device = device
            self.report_generator = report_generator
            created.append(self)

    monkeypatch.setattr(planner_agent_module, "create_multi_model", lambda models: (object(), object()))
    monkeypatch.setattr(planner_agent_module, "create_agent", lambda provider: FakeExecuteAgent)
    monkeypatch.setattr(planner_agent_module, "Agent", lambda **kwargs: object())
    monkeypatch.setattr(planner_agent_module, "SkillManager", lambda: SimpleNamespace(get_skills_metadata=lambda: []))
    monkeypatch.setattr(planner_agent_module, "load_prompt_by_key", lambda *args, **kwargs: "prompt")
    return created


@pytest.fixture(autouse=True)
def _restore_registry():
    """runtime 为进程级单例：保存并恢复 executor_agent，隔离测试间状态。"""
    had_attr = hasattr(runtime, "executor_agent")
    saved = getattr(runtime, "executor_agent", None)
    yield
    if had_attr:
        runtime.executor_agent = saved
    elif hasattr(runtime, "executor_agent"):
        delattr(runtime, "executor_agent")


class TestExecutorLifecycle:
    def test_creates_and_registers_when_absent(self, created_executors):
        """registry 无 executor：新建并注册，绑定当前用例的 report/device。"""
        report, device = object(), object()

        planner = create_planner_agent(_config(), device, report)

        assert planner is not None
        assert len(created_executors) == 1
        assert runtime.get_executor_agent() is created_executors[0]
        assert created_executors[0].report_generator is report
        assert created_executors[0].device is device

    def test_rebuilds_for_new_case(self, created_executors):
        """registry 持有上个用例的 executor（report 身份不一致）：必须重建并替换注册，
        且不再就地篡改旧实例属性（旧 hack 只改 BaseAgent 属性，引擎内部引用不会跟着变）。"""
        old_report, new_report = object(), object()
        stale = SimpleNamespace(report_generator=old_report, device=object())
        runtime.set_executor_agent(stale)

        planner = create_planner_agent(_config(), object(), new_report)

        assert planner is not None
        assert runtime.get_executor_agent() is not stale
        assert stale.report_generator is old_report
        assert len(created_executors) == 1
        assert created_executors[0].report_generator is new_report

    def test_reuses_within_same_case(self, created_executors):
        """registry 中 executor 的 report 与当前一致（同用例重复装配）：安全复用，不重建。"""
        report, device = object(), object()
        current = SimpleNamespace(report_generator=report, device=device)
        runtime.set_executor_agent(current)

        planner = create_planner_agent(_config(), device, report)

        assert planner is not None
        assert len(created_executors) == 0
        assert runtime.get_executor_agent() is current
