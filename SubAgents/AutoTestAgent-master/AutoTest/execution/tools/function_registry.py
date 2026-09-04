"""原生函数工具注册表基础设施：注册装饰器工厂 + schema 推断构建。

供执行层各消费端（SkillSubAgent 等）以注解方式组装工具：注册原生函数到
独立注册表，消费时经 :func:`build_registry_tools` 产出
``dict{name, description, params_schema, func}``，供
:class:`~AutoTest.execution.executors.engine.tool_executors.FunctionToolExecutor` 包装。

与 Planner 侧 ``collect_function_tool``（mcp_tools/registry.py，包装为 agents SDK
FunctionTool 对象并注册到 ``TOOL_REGISTRY``）职责不同：本模块注册原生函数、
保持函数可直调，各注册表相互隔离，禁止混用。
"""

from collections.abc import Callable
import inspect
import re
import types
from typing import Any, Union

_JSON_TYPES = {
    "int": "integer",
    "integer": "integer",
    "float": "number",
    "number": "number",
    "bool": "boolean",
    "boolean": "boolean",
    "str": "string",
    "string": "string",
    "list": "array",
}

# Google 风格 docstring Args 段内的参数行：``param: 描述``（兼容中文冒号）
_ARG_LINE = re.compile(r"^(\w+)\s*[：:]\s*(.+)$")

# Args: 段头（兼容中英文冒号）
_ARGS_HEADER = re.compile(r"^args[：:]$", re.IGNORECASE)


def create_tool_registry() -> tuple[dict[str, Callable], Callable]:
    """创建独立工具注册表与配套注册装饰器。

    装饰器注册原生函数并原样返回（保持可直调/可测）；同名工具保留首次
    注册，去重语义与 Planner 侧 ``collect_function_tool`` 一致。
    """

    registry: dict[str, Callable] = {}

    def register(func: Callable) -> Callable:
        if func.__name__ not in registry:
            registry[func.__name__] = func
        return func

    return registry, register


def _unwrap_optional(annotation: Any) -> Any:
    """解开 ``X | None`` 联合类型，取首个非 None 分支。"""
    is_union = isinstance(annotation, types.UnionType) or getattr(annotation, "__origin__", None) is Union
    if is_union:
        non_none = [arg for arg in getattr(annotation, "__args__", ()) if arg is not type(None)]
        if non_none:
            return non_none[0]
    return annotation


def infer_param_type(annotation: Any, default: Any = inspect.Parameter.empty) -> str:
    """从类型注解或默认值推断 JSON schema 参数类型，无法判定时回退 string。"""
    if annotation is inspect.Parameter.empty:
        annotation = type(default) if default is not inspect.Parameter.empty else None
    annotation = _unwrap_optional(annotation)
    name = getattr(annotation, "__name__", None)
    return _JSON_TYPES.get(name or "", "string")


def parse_docstring(func: Callable) -> tuple[str, dict[str, str]]:
    """解析 Google 风格 docstring：Args 段前的文本为工具 description，段内参数行入 arg_docs。

    Args: 段内仅接受缩进行；参数缺失描述、无 docstring 时分别回退参数名/函数名。
    """
    doc = inspect.getdoc(func)
    if not doc:
        return func.__name__, {}

    summary_parts: list[str] = []
    arg_docs: dict[str, str] = {}
    in_args = False
    for line in doc.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if not in_args:
            # 顶格的 Args: 段头进入参数段，其余顶格行归入 summary
            if not line[:1].isspace() and _ARGS_HEADER.match(stripped):
                in_args = True
            else:
                summary_parts.append(stripped)
            continue
        # Args 段内：缩进行按参数行解析，顶格行视为段结束（其后内容忽略）
        if line[:1].isspace():
            match = _ARG_LINE.match(stripped)
            if match:
                arg_docs[match.group(1)] = match.group(2).strip()

    return " ".join(summary_parts) or func.__name__, arg_docs


def build_registry_tools(registry: dict[str, Callable]) -> list[dict[str, Any]]:
    """从注册表构建 FunctionToolExecutor 接受的工具 dict 清单（按注册顺序）。"""
    tools: list[dict[str, Any]] = []
    for func in registry.values():
        description, arg_docs = parse_docstring(func)
        params_schema: dict[str, Any] = {"type": "object", "properties": {}, "required": []}
        for param_name, param in inspect.signature(func).parameters.items():
            if param.default is inspect.Parameter.empty:
                params_schema["required"].append(param_name)
            params_schema["properties"][param_name] = {
                "type": infer_param_type(param.annotation, param.default),
                "description": arg_docs.get(param_name, param_name),
            }
        tools.append(
            {
                "name": func.__name__,
                "description": description,
                "params_schema": params_schema,
                "func": func,
            }
        )
    return tools
