"""engine.tool_builder 工具定义构建与分发测试。"""

from AutoTest.common.protocols.tool_executor import ToolCallResult, ToolDefinition
from AutoTest.execution.executors.engine.tool_builder import build_tool_definitions, dispatch_tool


class _FakeExecutor:
    def __init__(self, tools, results=None, error=None):
        self._tools = tools
        self._results = results or {}
        self._error = error

    def list_tools(self):
        return self._tools

    def call_tool(self, name, args):
        if self._error:
            raise self._error
        return ToolCallResult(output=self._results[name], success=True)


def _tool(name, properties, required=None):
    schema = {"type": "object", "properties": properties, "required": required or []}
    return ToolDefinition(name=name, description=f"{name}描述", input_schema=schema)


class TestBuildToolDefinitions:
    def test_injects_log_and_target_text_for_xpath_tool(self):
        tool = _tool("click", {"pos": {"type": "array"}})
        fn = build_tool_definitions(_FakeExecutor([tool]))[0]["function"]
        assert fn["name"] == "click"
        assert fn["strict"] is True
        assert "log" in fn["parameters"]["properties"]
        assert "target_text" in fn["parameters"]["properties"]
        assert fn["parameters"]["required"] == ["log", "target_text"]

    def test_does_not_inject_target_text_for_non_xpath_tool(self):
        tool = _tool("input_text", {"text": {"type": "string"}})
        fn = build_tool_definitions(_FakeExecutor([tool]))[0]["function"]
        assert "target_text" not in fn["parameters"]["properties"]
        assert "log" in fn["parameters"]["properties"]
        assert fn["parameters"]["required"] == ["log"]

    def test_preserves_existing_required(self):
        tool = _tool("click", {"pos": {"type": "array"}}, required=["pos"])
        fn = build_tool_definitions(_FakeExecutor([tool]))[0]["function"]
        assert fn["parameters"]["required"] == ["pos", "log", "target_text"]

    def test_does_not_mutate_input_schema(self):
        properties = {"pos": {"type": "array"}}
        build_tool_definitions(_FakeExecutor([_tool("click", properties)]))
        assert "log" not in properties
        assert "target_text" not in properties

    def test_no_properties_keeps_no_log(self):
        tool = ToolDefinition(name="plain", description="d", input_schema={"type": "object"})
        fn = build_tool_definitions(_FakeExecutor([tool]))[0]["function"]
        assert "log" not in fn["parameters"].get("properties", {})

    def test_coord_params_get_format_example(self):
        """坐标类参数描述追加 [x, y] 格式示例，引导模型输出合法 JSON 数组。"""
        tool = _tool(
            "click",
            {
                "pos": {"type": "array", "prefixItems": [{"type": "integer"}, {"type": "integer"}]},
            },
        )
        fn = build_tool_definitions(_FakeExecutor([tool]))[0]["function"]
        desc = fn["parameters"]["properties"]["pos"]["description"]
        assert "格式为 [x, y]，如 [250, 83]" in desc

    def test_start_end_params_get_format_example(self):
        tool = _tool(
            "drag",
            {
                "start": {"type": "array"},
                "end": {"type": "array"},
            },
        )
        fn = build_tool_definitions(_FakeExecutor([tool]))[0]["function"]
        props = fn["parameters"]["properties"]
        assert "格式为 [x, y]，如 [100, 200]" in props["start"]["description"]
        assert "格式为 [x, y]，如 [300, 400]" in props["end"]["description"]

    def test_coord_description_without_original_desc(self):
        """原始描述为空时仍补充格式示例。"""
        tool = _tool("click", {"pos": {"type": "array", "description": ""}})
        fn = build_tool_definitions(_FakeExecutor([tool]))[0]["function"]
        assert fn["parameters"]["properties"]["pos"]["description"] == "格式为 [x, y]，如 [250, 83]"

    def test_coord_property_schema_not_mutated(self):
        """改写描述不污染执行器缓存的原始属性 schema。"""
        pos_prop = {"type": "array", "description": "点击坐标"}
        tool = _tool("click", {"pos": pos_prop})
        fn = build_tool_definitions(_FakeExecutor([tool]))[0]["function"]
        assert "[x, y]" in fn["parameters"]["properties"]["pos"]["description"]
        assert pos_prop["description"] == "点击坐标"

    def test_non_coord_param_desc_unchanged(self):
        tool = _tool("input_text", {"text": {"type": "string", "description": "输入文本"}})
        fn = build_tool_definitions(_FakeExecutor([tool]))[0]["function"]
        assert fn["parameters"]["properties"]["text"]["description"] == "输入文本"


class TestDispatchTool:
    def test_returns_output_and_success(self):
        executor = _FakeExecutor([], results={"go": "done"})
        output, success = dispatch_tool(executor, "go", {})
        assert output == "done"
        assert success is True

    def test_returns_false_on_exception(self):
        executor = _FakeExecutor([], error=KeyError("missing"))
        output, success = dispatch_tool(executor, "go", {})
        assert success is False
        assert "missing" in output
