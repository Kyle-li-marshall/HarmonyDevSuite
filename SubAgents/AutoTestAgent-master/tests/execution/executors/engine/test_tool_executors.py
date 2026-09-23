"""engine.tool_executors FunctionToolExecutor / CompositeToolExecutor 测试。"""

import json

from AutoTest.execution.executors.engine.tool_executors import CompositeToolExecutor, FunctionToolExecutor


def _func_tool(name, func, params_schema=None):
    schema = params_schema or {"type": "object", "properties": {}}
    return {"name": name, "description": f"{name}描述", "params_schema": schema, "func": func}


class TestFunctionToolExecutor:
    def test_list_tools(self):
        executor = FunctionToolExecutor([_func_tool("a", lambda: "x")])
        tools = executor.list_tools()
        assert len(tools) == 1
        assert tools[0].name == "a"
        assert tools[0].input_schema["type"] == "object"

    def test_call_tool_success(self):
        executor = FunctionToolExecutor([_func_tool("add", lambda a, b: str(a + b))])
        result = executor.call_tool("add", {"a": 1, "b": 2})
        assert result.success is True
        assert result.output == "3"

    def test_call_tool_unknown_raises(self):
        executor = FunctionToolExecutor([_func_tool("a", lambda: "x")])
        try:
            executor.call_tool("nope", {})
        except KeyError:
            pass
        else:
            raise AssertionError("should raise KeyError")

    def test_call_tool_captures_exception(self):
        def boom():
            raise ValueError("boom")

        executor = FunctionToolExecutor([_func_tool("boom", boom)])
        result = executor.call_tool("boom", {})
        assert result.success is False
        assert "boom" in result.error_msg

    def test_call_tool_payload_failure_marks_unsuccessful(self):
        """统一格式产出 success=False 时，即使函数正常返回也判定失败。"""

        def fail_tool():
            return json.dumps({"success": False, "action": "x", "error": "boom"}, ensure_ascii=False)

        executor = FunctionToolExecutor([_func_tool("x", fail_tool)])
        result = executor.call_tool("x", {})
        assert result.success is False
        assert result.error_msg == "boom"

    def test_call_tool_payload_success_true(self):
        def ok_tool():
            return json.dumps({"success": True, "action": "x", "message": "ok"}, ensure_ascii=False)

        executor = FunctionToolExecutor([_func_tool("x", ok_tool)])
        result = executor.call_tool("x", {})
        assert result.success is True
        assert result.error_msg is None


class TestCompositeToolExecutor:
    @staticmethod
    def _first():
        return FunctionToolExecutor([_func_tool("a", lambda: "A")])

    @staticmethod
    def _second():
        return FunctionToolExecutor([_func_tool("b", lambda: "B")])

    def test_list_tools_merges(self):
        composite = CompositeToolExecutor(self._first(), self._second())
        assert [t.name for t in composite.list_tools()] == ["a", "b"]

    def test_call_tool_routes_to_owner(self):
        composite = CompositeToolExecutor(self._first(), self._second())
        assert composite.call_tool("a", {}).output == "A"
        assert composite.call_tool("b", {}).output == "B"

    def test_call_tool_unknown_raises(self):
        composite = CompositeToolExecutor(self._first())
        try:
            composite.call_tool("z", {})
        except KeyError:
            pass
        else:
            raise AssertionError("should raise KeyError")

    def test_first_executor_wins_on_collision(self):
        first = FunctionToolExecutor([_func_tool("a", lambda: "first")])
        second = FunctionToolExecutor([_func_tool("a", lambda: "second")])
        composite = CompositeToolExecutor(first, second)
        assert composite.call_tool("a", {}).output == "first"
