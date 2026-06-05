"""本地辅助工具

仅保留需要在本地执行的工具，不通过MCP协议调用。

当前工具：
- wait: 等待指定秒数
- load_skill: 加载技能步骤

注意：
- Agent的其他工具（tap、swipe、start_app等）通过mcp_servers参数自动调用
- 不再使用mcp_tools.py中的工具函数
"""

import asyncio

from agents import function_tool

from AutoTest.logger import logger


@function_tool
async def wait(seconds: int) -> str:
    """等待指定秒数
    
    Args:
        seconds: 等待秒数（如1、2、5等）
    
    Returns:
        等待完成提示
    
    Example:
        await wait(2)  # 等待2秒
    """
    await asyncio.sleep(seconds)
    logger.debug(f"[Tool] 等待了 {seconds} 秒")
    return f"等待了 {seconds} 秒"


@function_tool
async def load_skill(skill_name: str) -> str:
    """加载技能步骤
    
    从技能管理器加载指定技能的详细步骤。
    
    Args:
        skill_name: 技能名称（如"微信点赞"、"发送消息"等）
    
    Returns:
        技能步骤内容，如果未找到返回提示信息
    
    Example:
        await load_skill("微信点赞")
    """
    from AutoTest.layered_agent_cli.skill_manager import SkillManager
    
    skill_manager = SkillManager()
    content = skill_manager.get_skill_content(skill_name)
    
    if content:
        logger.debug(f"[Tool] 加载技能 '{skill_name}' 成功")
        return content
    else:
        logger.warning(f"[Tool] 未找到技能 '{skill_name}'")
        return f"未找到技能 '{skill_name}'，请检查技能文件是否存在"