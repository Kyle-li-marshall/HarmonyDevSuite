class _KnowledgeManager:

    def __init__(self):
        self.ldmanager = None

    def init(self):
        if self.ldmanager is not None:
            return
        from ..database.LanceDBManager import LanceDBManager
        self.ldmanager = LanceDBManager()

    def add_knowledge(self, task):
        self.init()
        rag_content = self.ldmanager.search(task)
        task_width_reference_info = f"{task}。\n参考信息：{rag_content}" if rag_content else task
        return task_width_reference_info


KnowledgeManager = _KnowledgeManager()
