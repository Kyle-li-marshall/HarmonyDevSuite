"""动态加载工具文件：从 .py 文件触发 @collect_function_tool 注册。"""

import glob
import importlib.util
import os
import sys

from AutoTest.common.logger import logger
from AutoTest.execution.tools.mcp_tools.registry import TOOL_REGISTRY


def load_tools_from_file(file_path: str) -> list[str]:
    """从指定的 Python 文件中动态导入工具函数。

    加载 .py 文件并执行其代码（触发 @collect_function_tool 装饰器注册）。
    """
    if not os.path.exists(file_path):
        logger.error(f"file not exist: {file_path}")
        return []

    try:
        file_name = os.path.basename(file_path)
        module_name = f"custom_tool_{os.path.splitext(file_name)[0]}"

        spec = importlib.util.spec_from_file_location(module_name, file_path)
        if spec is None or spec.loader is None:
            logger.error(f"Cannot create module spec: {file_path}")
            return []

        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module

        spec.loader.exec_module(module)

        logger.info(f"success import {file_path}")

        return list(TOOL_REGISTRY.keys())

    except Exception as e:
        logger.error(f"import file failed: {e}")
        return []


def load_tools_from_directory(dir_path: str, pattern: str = "*.py") -> list[str]:
    """从指定目录批量导入 Python 文件中的工具函数。"""
    if not os.path.isdir(dir_path):
        logger.error(f"dir is no exist {dir_path}")
        return []

    loaded_tools = []
    for file_path in glob.glob(os.path.join(dir_path, pattern)):
        if os.path.basename(file_path).startswith("_"):
            continue
        tools = load_tools_from_file(file_path)
        loaded_tools.extend(tools)

    return loaded_tools
