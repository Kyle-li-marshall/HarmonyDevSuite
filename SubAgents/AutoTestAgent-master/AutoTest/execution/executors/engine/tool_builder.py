"""工具定义构建与工具分发（供中性执行引擎复用）。"""

from typing import Any

from AutoTest.common.logger import logger
from AutoTest.common.protocols.tool_executor import ToolExecutor

# 需要额外记录 target_text 以便回放时定位元素的工具
XPATH_CACHE_TOOLS = {"click", "double_click", "long_click", "drag", "swipe", "pinch_in", "pinch_out"}

# 坐标类参数的格式示例：SDK 的 Tuple[int, int] 生成 prefixItems schema（多数 LLM 不可读），
# 且原始描述无格式示例，模型易输出缺逗号的 [250 83]；补充 [x, y] 示例引导输出合法 JSON
COORD_PARAM_EXAMPLES = {
    "pos": "[x, y]，如 [250, 83]",
    "start": "[x, y]，如 [100, 200]",
    "end": "[x, y]，如 [300, 400]",
    "coords": "[[x, y], ...]，如 [[250, 83]] 或 [[100, 200], [300, 400]]",
}


def build_tool_definitions(executor: ToolExecutor) -> list[dict[str, Any]]:
    """从 ToolExecutor 构建 OpenAI function-calling 工具定义。"""
    tools = []

    for tool in executor.list_tools():
        params_schema = (tool.input_schema or {}).copy()

        if "properties" in params_schema:
            # 复制 properties，避免原地修改执行器缓存的 schema
            params_schema["properties"] = dict(params_schema["properties"])
            for param, example in COORD_PARAM_EXAMPLES.items():
                if param in params_schema["properties"]:
                    # 同样复制单属性 schema 再改写描述，避免污染缓存
                    prop = dict(params_schema["properties"][param])
                    desc = (prop.get("description") or "").strip()
                    prop["description"] = f"{desc}，格式为 {example}" if desc else f"格式为 {example}"
                    params_schema["properties"][param] = prop
            params_schema["properties"]["log"] = {"type": "string", "description": "模型输入对应的描述"}
            if tool.name in XPATH_CACHE_TOOLS:
                params_schema["properties"]["target_text"] = {
                    "type": "string",
                    "description": "目标元素的可见文本;如果目标没有文本则填空字符串",
                }

            if "required" in params_schema:
                params_schema["required"] = list(params_schema["required"]) + ["log"]
            else:
                params_schema["required"] = ["log"]
            if tool.name in XPATH_CACHE_TOOLS and "target_text" not in params_schema["required"]:
                params_schema["required"].append("target_text")

        tool_def = {
            "type": "function",
            "function": {
                "name": tool.name,
                "strict": True,
                "description": tool.description,
                "parameters": params_schema,
            },
        }
        tools.append(tool_def)
        logger.info(
            f"[ToolBuilder] 构建工具定义: tool={tool.name}, "
            f"注入target_text={tool.name in XPATH_CACHE_TOOLS}, "
            f"required={params_schema.get('required')}"
        )

    logger.info(f"[ToolBuilder] 工具定义构建完成，共 {len(tools)} 个工具")
    return tools


def dispatch_tool(executor: ToolExecutor, name: str, args: dict) -> tuple[Any, bool]:
    """调用工具，返回 (output, success)。"""
    logger.info(f"[ToolBuilder] dispatch 开始: tool={name}, args_keys={list(args.keys())}")
    try:
        result = executor.call_tool(name, args)
        output_preview = str(result.output)[:200] if result.output is not None else ""
        logger.info(f"[ToolBuilder] dispatch 完成: tool={name}, success={result.success}, output={output_preview}")
        return result.output, result.success
    except Exception as e:
        logger.exception(f"Tool execution failed {name}: {e}")
        logger.info(f"[ToolBuilder] dispatch 异常: tool={name}, error={e}")
        return str(e), False
