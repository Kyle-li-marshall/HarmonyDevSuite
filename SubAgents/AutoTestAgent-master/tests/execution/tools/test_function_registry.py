"""execution.tools.function_registry 注册表工厂与 schema 推断测试。"""

from AutoTest.execution.tools.function_registry import (
    build_registry_tools,
    create_tool_registry,
    infer_param_type,
    parse_docstring,
)


class TestCreateToolRegistry:
    def test_register_keeps_function_callable(self):
        registry, register = create_tool_registry()

        @register
        def sample(times: int) -> str:
            return f"ok-{times}"

        assert registry["sample"] is sample
        assert sample(3) == "ok-3"

    def test_same_name_keeps_first_registration(self):
        registry, register = create_tool_registry()

        @register
        def tool_a() -> str:
            return "first"

        first = tool_a

        @register
        def tool_a() -> str:  # noqa: F811  # 故意同名注册，验证去重
            return "second"

        assert registry["tool_a"] is first

    def test_build_keeps_registration_order(self):
        registry, register = create_tool_registry()

        @register
        def alpha() -> str:
            """alpha 工具。"""

        @register
        def beta() -> str:
            """beta 工具。"""

        assert [tool["name"] for tool in build_registry_tools(registry)] == ["alpha", "beta"]


class TestInferParamType:
    def test_annotation_mapping(self):
        assert infer_param_type(int) == "integer"
        assert infer_param_type(float) == "number"
        assert infer_param_type(bool) == "boolean"
        assert infer_param_type(str) == "string"

    def test_optional_union_takes_non_none_branch(self):
        assert infer_param_type(int | None) == "integer"
        assert infer_param_type(str | None) == "string"

    def test_default_value_fallback(self):
        assert infer_param_type(int, default=5) == "integer"
        assert infer_param_type(bool, default=True) == "boolean"
        assert infer_param_type(type(None), default="x") == "string"

    def test_unknown_annotation_falls_back_to_string(self):
        assert infer_param_type(dict) == "string"

    def test_list_annotation_maps_to_array(self):
        assert infer_param_type(list) == "array"
        assert infer_param_type(list | None) == "array"

    def test_none_annotation_falls_back_to_string(self):
        assert infer_param_type(None) == "string"


class TestParseDocstring:
    def test_summary_and_args(self):
        def sample(skill_name: str, times: int) -> str:
            """执行某个技能。

            更详细的第二行说明。

            Args:
                skill_name: 技能名称。
                times: 等待秒数。
            """

        description, arg_docs = parse_docstring(sample)
        assert description == "执行某个技能。 更详细的第二行说明。"
        assert arg_docs == {"skill_name": "技能名称。", "times": "等待秒数。"}

    def test_chinese_colon_supported(self):
        def sample(name: str) -> str:
            """工具描述。

            Args:
                name：中文名。
            """

        _, arg_docs = parse_docstring(sample)
        assert arg_docs == {"name": "中文名。"}

    def test_missing_arg_doc_falls_back_later(self):
        def sample(name: str) -> str:
            """工具描述。"""

        description, arg_docs = parse_docstring(sample)
        assert description == "工具描述。"
        assert arg_docs == {}

    def test_no_docstring_falls_back_to_func_name(self):
        def sample(name: str) -> str:
            return name

        description, arg_docs = parse_docstring(sample)
        assert description == "sample"
        assert arg_docs == {}


class TestBuildRegistryTools:
    def test_output_shape(self):
        registry, register = create_tool_registry()

        @register
        def run(skill_name: str, times: int = 5) -> str:
            """执行技能脚本。

            Args:
                skill_name: 技能名称。
                times: 等待秒数。
            """

        (tool,) = build_registry_tools(registry)
        assert tool["name"] == "run"
        assert tool["description"] == "执行技能脚本。"
        assert tool["func"] is run
        assert tool["params_schema"]["required"] == ["skill_name"]
        assert tool["params_schema"]["properties"]["skill_name"] == {
            "type": "string",
            "description": "技能名称。",
        }
        # 有默认值的参数不进 required，类型由注解推断
        assert tool["params_schema"]["properties"]["times"]["type"] == "integer"

    def test_no_args_doc_uses_param_name_as_description(self):
        registry, register = create_tool_registry()

        @register
        def plain(filename: str) -> str:
            """纯工具。"""

        (tool,) = build_registry_tools(registry)
        assert tool["params_schema"]["properties"]["filename"]["description"] == "filename"

    def test_empty_registry_returns_empty_list(self):
        registry, _ = create_tool_registry()
        assert build_registry_tools(registry) == []
