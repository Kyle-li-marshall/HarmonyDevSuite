"""executors.agents_factory AgentFactory 注册与获取测试。"""

import pytest

from AutoTest.execution.executors.agents_factory import AgentFactory


@pytest.fixture(autouse=True)
def clean_registry():
    """快照并恢复注册表，避免测试间相互污染。"""
    saved = dict(AgentFactory._registry)
    AgentFactory._registry = {}
    yield
    AgentFactory._registry = saved


class _FakeAgent:
    def __init__(self, *args, **kwargs):
        pass


class TestAgentFactory:
    def test_register_and_get(self):
        AgentFactory.register("dummy")(_FakeAgent)
        assert AgentFactory.get_agent_class("dummy") is _FakeAgent

    def test_register_returns_original_class(self):
        wrapped = AgentFactory.register("keep")(_FakeAgent)
        assert wrapped is _FakeAgent

    def test_get_unknown_falls_back_to_general(self):
        AgentFactory.register("general")(_FakeAgent)
        cls = AgentFactory.get_agent_class("unknown_provider")
        assert cls is _FakeAgent

    def test_create_returns_instance(self):
        AgentFactory.register("general")(_FakeAgent)
        agent = AgentFactory.create("general")
        assert isinstance(agent, _FakeAgent)

    def test_get_without_general_raises(self):
        AgentFactory.register("only")(_FakeAgent)
        with pytest.raises(ValueError):
            AgentFactory.get_agent_class("missing_provider")
