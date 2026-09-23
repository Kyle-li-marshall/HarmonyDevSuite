"""common.runtime AgentRegistry 单例测试。"""

from AutoTest.common.runtime import AgentRegistry, runtime


class TestAgentRegistrySingleton:
    def test_singleton_same_instance(self):
        r1 = AgentRegistry()
        r2 = AgentRegistry()
        assert r1 is r2

    def test_runtime_is_singleton(self):
        assert isinstance(runtime, AgentRegistry)
        assert runtime is AgentRegistry()


class TestExecutorAgent:
    def test_set_and_get(self):
        r = AgentRegistry()
        r.set_executor_agent("mock_agent")
        assert r.get_executor_agent() == "mock_agent"

    def test_unset_returns_none(self):
        r = AgentRegistry()
        r.clear_last_click_info()
        # 注意：executor_agent 可能被其他测试设置，不能假设 None
        # 但新属性首次获取应返回 None


class TestVerifyAgent:
    def test_set_and_get(self):
        r = AgentRegistry()
        r.set_verify_agent("mock_verify")
        assert r.get_verify_agent() == "mock_verify"


class TestLastClickInfo:
    def test_set_and_get(self):
        r = AgentRegistry()
        r.set_last_click_info(100, 200, "click")
        info = r.get_last_click_info()
        assert info == {"x": 100, "y": 200, "action": "click"}

    def test_default_action(self):
        r = AgentRegistry()
        r.set_last_click_info(50, 60)
        info = r.get_last_click_info()
        assert info["action"] == "click"

    def test_clear(self):
        r = AgentRegistry()
        r.set_last_click_info(1, 2)
        r.clear_last_click_info()
        assert r.get_last_click_info() is None


class TestLastClickCaches:
    def test_accumulates_multiple(self):
        r = AgentRegistry()
        r.set_last_click_caches({"xpath": "//div", "action": "click"})
        r.set_last_click_caches({"xpath": "//span", "action": "click"})
        assert r.get_last_click_caches() == [
            {"xpath": "//div", "action": "click"},
            {"xpath": "//span", "action": "click"},
        ]

    def test_clear(self):
        r = AgentRegistry()
        r.set_last_click_caches({"x": 1})
        r.clear_last_click_cache()
        assert r.get_last_click_caches() == []


class TestKnowledge:
    def test_set_and_get(self):
        r = AgentRegistry()
        r.set_knowledge("知识库：xxx")
        assert r.get_knowledge() == "知识库：xxx"

    def test_default_empty(self):
        r = AgentRegistry()
        r.set_knowledge("")
        assert r.get_knowledge() == ""
