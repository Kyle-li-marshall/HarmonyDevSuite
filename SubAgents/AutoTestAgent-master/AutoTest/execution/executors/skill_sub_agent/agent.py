"""SkillSubAgent：全权执行单个技能的决策与操作，用完即销毁。

作为 Planner 的 as_tool 工具（``delegate_skill``）暴露。复用中立执行引擎
:class:`~AutoTest.execution.executors.engine.MCPExecutionEngine` 与 executor
的底层 MCP 工具连接，每次调用都新建独立引擎实例（独立 context/history），
执行完毕即销毁，不污染主 executor 状态。
"""

import asyncio
from dataclasses import replace
import json

from AutoTest.common.cancel_token import TaskCancelledError
from AutoTest.common.config import AgentConfig, config_manager
from AutoTest.common.logger import logger
from AutoTest.common.runtime import runtime as agent_registry
from AutoTest.execution.executors.engine import MCPExecutionEngine
from AutoTest.execution.executors.engine.tool_executors import CompositeToolExecutor, FunctionToolExecutor
from AutoTest.execution.executors.skill_sub_agent.skill_tools import get_skill_tools
from AutoTest.execution.prompts.loader import load_prompt_by_key
from AutoTest.execution.tools.mcp_tools.registry import CHAT_LOCK, collect_function_tool, skill_manager


def build_skill_system_prompt(skill_name: str, content: str) -> str:
    """组装技能子代理的完整 system prompt（独立于 executor 基础模板）。

    SKILL.md 以子代理第一视角编写（直接描述动作/判定/脚本调用）。
    模板位于 templates/executor/skill_agent_system_v1.md（版本可经
    config.yaml prompts.skill_agent_system 覆盖），经 agent_config.system_prompt
    替换式注入引擎，不再叠加 executor 的 hypium_mcp_system 基础模板。
    """
    return load_prompt_by_key("skill_agent_system", category="executor", skill_name=skill_name, skill_content=content)


def build_skill_dom_system_prompt(skill_name: str, content: str) -> str:
    """组装技能子代理 DOM 感知的 system prompt（降级 DOM 时携带技能流程）。

    模板位于 templates/executor/skill_dom_system_v1.md，在通用 dom_system 的
    DOM 机制性约束（短键名/坐标换算/终态标记）之上注入技能操作流程，
    版本可经 config.yaml prompts.skill_dom_system 覆盖。
    """
    return load_prompt_by_key("skill_dom_system", category="executor", skill_name=skill_name, skill_content=content)


def build_skill_agent_config(base_config: AgentConfig, skill_max_steps: int, system_prompt: str) -> AgentConfig:
    """派生技能子代理的 agent_config：注入独立 system_prompt 与步数，不污染主 executor 共享实例。

    skill_max_steps <= 0 视为未配置，步数沿用 base_config。
    任务锚定注入同步关闭：技能子代理为多步全权执行语义，无需 executor 的
    防越界锚定，保持既有行为零影响。
    """
    max_steps = skill_max_steps if skill_max_steps > 0 else base_config.max_steps
    return replace(
        base_config,
        max_steps=max_steps,
        system_prompt=system_prompt,
        restate_task_per_step=False,
    )


@collect_function_tool
async def delegate_skill(skill_name: str, task: str) -> str:
    """全权执行指定技能的完整操作流程（内部自决策+自执行），执行完毕即销毁子代理。

    Args:
        skill_name: 技能名称（需已注册在技能目录中）。
        task: 本次需要该技能完成的具体操作目标（如“在搜索框输入 华为手机”）。
    """
    async with CHAT_LOCK:
        content = skill_manager.get_skill_content(skill_name)
        if not content:
            available = ", ".join(skill_manager.list_skills()) or "无"
            return json.dumps(
                {"result": f"未找到技能 '{skill_name}'。可用技能列表: {available}", "success": False, "steps": 0},
                ensure_ascii=False,
            )

        executor_agent = agent_registry.get_executor_agent()
        if executor_agent is None:
            return json.dumps({"result": "执行 Agent 未初始化", "success": False, "steps": 0}, ensure_ascii=False)

        # 复用 executor 的底层 MCP 工具连接，并注入子代理专属技能工具
        tool_executor = CompositeToolExecutor(
            executor_agent.tool_executor,
            FunctionToolExecutor(get_skill_tools()),
        )

        engine = MCPExecutionEngine(
            model_config=executor_agent.model_config,
            agent_config=build_skill_agent_config(
                executor_agent.agent_config,
                config_manager.get_effective_config().skill_max_steps,
                system_prompt=build_skill_system_prompt(skill_name, content),
            ),
            device=executor_agent.device,
            report_generator=executor_agent.report_generator,
            tool_executor=tool_executor,
            dom_system_prompt=build_skill_dom_system_prompt(skill_name, content),
            log_tag="SkillSubAgent",
        )
        logger.info(f"[SkillSubAgent] 创建子代理引擎: skill={skill_name}, task={task}")

        def run_sync() -> tuple[str, int]:
            # reset 必须留在工作线程内：asyncio 取消本协程无法中断 to_thread 的工作线程，
            # 若在外层协程 finally reset，会与仍在运行的引擎并发清空 context（空 messages 竞态）
            try:
                return engine.run(task), engine.step_count
            finally:
                logger.info(f"[SkillSubAgent] 准备销毁子代理: skill={skill_name}, steps={engine.step_count}")
                engine.reset()
                logger.info(f"[SkillSubAgent] 子代理已销毁: skill={skill_name}")

        try:
            result, steps = await asyncio.to_thread(run_sync)
            logger.info(f"[SkillSubAgent] skill={skill_name} result ({steps} steps): {result}")
            return json.dumps({"result": result, "success": True, "steps": steps}, ensure_ascii=False)
        except TaskCancelledError as e:
            # 用例超时/取消是决策层已记录的预期终止：仅留一条简要日志，不打堆栈
            logger.info(f"[SkillSubAgent] skill={skill_name} 用例已终止: {e}")
            return json.dumps({"result": str(e), "success": False, "steps": engine.step_count}, ensure_ascii=False)
        except Exception as e:
            logger.exception(f"[SkillSubAgent] skill={skill_name} failed: {e}")
            return json.dumps({"result": str(e), "success": False, "steps": engine.step_count}, ensure_ascii=False)
