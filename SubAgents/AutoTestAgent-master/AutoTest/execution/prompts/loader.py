"""Prompt 模板加载器。

从仓库根 ``templates/`` 目录加载 markdown prompt，按 ``{category}/{name}_{version}.md`` 定位。
加载时自动注入 ``formatted_date``（当前日期），并支持额外 ``**format_vars`` 填充模板占位符。

用法::

    from AutoTest.execution.prompts.loader import load_prompt

    prompt = load_prompt("hypium_mcp_system", version="v2", category="executor")
    prompt = load_prompt("planner_instructions", category="planner", skills_metadata="...")
"""

from datetime import datetime
from pathlib import Path

_WEEKDAY_NAMES = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]


def _templates_root() -> Path:
    """返回 prompts/templates/ 目录（loader 同级）。"""
    return Path(__file__).resolve().parent / "templates"


def _formatted_date() -> str:
    """当前中文日期，如 ``2026年08月01日 星期六``。"""
    today = datetime.today()
    weekday = _WEEKDAY_NAMES[today.weekday()]
    return f"{today.year}年{today.month:02d}月{today.day:02d}日 {weekday}"


def load_prompt(name: str, version: str = "v1", category: str = "executor", **format_vars) -> str:
    """加载 prompt 模板并格式化。

    Args:
        name: prompt 名称，对应文件 ``{name}_{version}.md`` 的 name 部分。
        version: 版本标识，默认 ``v1``。
        category: 用途分类（``planner``/``executor``/``verify``/``summarizer``）。
        **format_vars: 模板占位符变量；``formatted_date`` 默认注入。

    Returns:
        格式化后的 prompt 字符串。

    Raises:
        FileNotFoundError: 模板文件不存在。
    """
    path = _templates_root() / category / f"{name}_{version}.md"
    content = path.read_text(encoding="utf-8")
    defaults = {"formatted_date": _formatted_date()}
    defaults.update(format_vars)
    for key, val in defaults.items():
        content = content.replace("{" + key + "}", str(val))
    return content


def load_prompt_by_key(key: str, category: str, version: str | None = None, **format_vars) -> str:
    """按配置 key 加载 prompt（name+version 从 config.yaml prompts 节读取）。

    Args:
        key: prompt 逻辑标识（config.yaml prompts 节的 key）。
        category: 用途分类。
        version: 可选版本覆盖；None 时用 config 配置的默认版本。
        **format_vars: 模板占位符变量。

    Returns:
        格式化后的 prompt 字符串。

    Example::

        # config.yaml: prompts: executor_general: {name: general_system, version: v2}
        load_prompt_by_key("executor_general", category="executor")
    """
    from AutoTest.common.config import config_manager

    name, default_version = config_manager.get_prompt_config(key)
    actual_version = version or default_version
    return load_prompt(name, actual_version, category, **format_vars)
