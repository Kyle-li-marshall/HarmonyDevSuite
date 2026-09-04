"""SkillSubAgent 专属技能工具。

提供子代理渐进式加载/执行技能所需的工具（``list_skill_scripts`` /
``read_skill_reference`` / ``run_skill_script`` + 借入的 ``go_back``/
媒体生成），经 ``@register_skill_tool`` 注解注册到独立注册表
``SKILL_TOOL_REGISTRY``，供
:class:`~AutoTest.execution.executors.engine.tool_executors.FunctionToolExecutor`
包装后注入 SkillSubAgent。与 Planner 侧 ``TOOL_REGISTRY`` 相互隔离，
这些工具不注册到 Planner。``wait`` 由 SDK（hypium_mcp basic）提供，此处
不重复注册，避免 schema（duration）与技能版参数名（times）不一致引发
TypeError。
"""

import asyncio
from typing import Any

from AutoTest.execution.executors.skill_sub_agent.script_runner import run_skill_script_impl
from AutoTest.execution.tools.function_registry import build_registry_tools, create_tool_registry
from AutoTest.execution.tools.mcp_tools import _go_back
from AutoTest.execution.tools.mcp_tools.custom.media_generator import (
    generate_random_gradient_image_to_device as _generate_image_impl,
    generate_random_gradient_video_to_device as _generate_video_impl,
)
from AutoTest.execution.tools.mcp_tools.registry import skill_manager
from AutoTest.execution.tools.mcp_tools.tool_output import build_tool_output

SKILL_TOOL_REGISTRY, register_skill_tool = create_tool_registry()


@register_skill_tool
def list_skill_scripts(skill_name: str) -> str:
    """列出指定技能 scripts 目录下所有可用脚本文件。

    Args:
        skill_name: 技能名称。
    """
    scripts = skill_manager.list_scripts(skill_name)
    if not scripts:
        has_skill = skill_manager.get_skill(skill_name) is not None
        if not has_skill:
            return build_tool_output("list_skill_scripts", success=False, error=f"未找到技能 '{skill_name}'")
        return build_tool_output("list_skill_scripts", success=False, error=f"技能 '{skill_name}' 没有可用的脚本文件。")
    script_list = "\n".join(f"  - {s}" for s in scripts)
    message = (
        f"技能 '{skill_name}' 的可用脚本:\n{script_list}\n\n"
        f"使用 run_skill_script('{skill_name}', '<script_name>', [args...]) 执行。"
    )
    return build_tool_output("list_skill_scripts", message=message)


@register_skill_tool
def read_skill_reference(skill_name: str, filename: str) -> str:
    """读取指定技能 references 目录下的参考文档内容。

    Args:
        skill_name: 技能名称。
        filename: 参考文档文件名。
    """
    content = skill_manager.read_reference(skill_name, filename)
    if content is None:
        refs = skill_manager.list_references(skill_name)
        available = ", ".join(refs) if refs else "无"
        has_skill = skill_manager.get_skill(skill_name) is not None
        if not has_skill:
            return build_tool_output("read_skill_reference", success=False, error=f"未找到技能 '{skill_name}'")
        error = f"参考文档 '{filename}' 未在技能 '{skill_name}' 中找到。可用文档: {available}"
        return build_tool_output("read_skill_reference", success=False, error=error)
    return build_tool_output("read_skill_reference", message=f"参考文档 '{skill_name}/{filename}' 内容：\n\n{content}")


@register_skill_tool
def run_skill_script(
    skill_name: str, script_name: str, args: str = "", coords: list | None = None, timeout: int = 300
) -> str:
    """执行指定技能 scripts 目录下的脚本文件。

    返回值透传 script_runner 的结构化 JSON（含 success/output 等字段），
    回放链路依赖该格式，不做二次包裹。

    Args:
        skill_name: 技能名称。
        script_name: 脚本文件名。
        args: 非坐标类命令行参数（空格分隔，如等待秒数），坐标禁止放此处。
        coords: 坐标参数 [[x, y], ...]，按脚本文档参数顺序排列，坐标系与其他工具一致。
        timeout: 超时时间（秒）。
    """
    return asyncio.run(run_skill_script_impl(skill_name, script_name, args, timeout, coords))


@register_skill_tool
def go_back() -> str:
    """按系统返回键返回上一页。"""
    return _go_back()


@register_skill_tool
def generate_random_gradient_image_to_device() -> str:
    """在系统图库中新增一张随机渐变图片。"""
    return _generate_image_impl()


@register_skill_tool
def generate_random_gradient_video_to_device() -> str:
    """在系统图库中新增一个随机渐变视频（时长 5 秒）。"""
    return _generate_video_impl()


def get_skill_tools() -> list[dict[str, Any]]:
    """返回 SkillSubAgent 专属工具清单（FunctionToolExecutor 接受的 dict 形式）。"""
    return build_registry_tools(SKILL_TOOL_REGISTRY)
