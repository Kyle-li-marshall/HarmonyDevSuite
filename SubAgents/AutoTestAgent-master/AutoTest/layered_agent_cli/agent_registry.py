# 在 execute_agents/registry.py 中
class AgentRegistry:
    _instance = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def set_executor_agent(self, agent):
        self.executor_agent = agent
        self._initialized = True

    def get_executor_agent(self):
        return getattr(self, 'executor_agent', None)


# 全局实例
agent_registry = AgentRegistry()
