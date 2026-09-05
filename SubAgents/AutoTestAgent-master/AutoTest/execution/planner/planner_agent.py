"""Planner agent factory for creating planner agents in playback mode."""

from agents import Agent

from AutoTest.common.config import AgentConfig, AppConfig, ModelConfig
from AutoTest.common.logger import logger
from AutoTest.common.model_factory import create_multi_model
from AutoTest.execution.executors.agents_factory import create_agent
from AutoTest.execution.executors.skill_sub_agent import (  # noqa: F401
    delegate_skill,  # 触发 delegate_skill 工具注册
)
from AutoTest.execution.prompts.loader import load_prompt_by_key
from AutoTest.execution.skill.skill_manager import SkillManager
from AutoTest.execution.tools.mcp_tools import get_registered_tools

from .planner_model import PlannerSensitiveContentFallbackModel

_SKILL_DELEGATION_EXECUTOR = "hypium_mcp_agent"


def _supports_skill_delegation(executor) -> bool:
    """Return whether an executor exposes the MCP tools used by delegate_skill."""
    return getattr(executor, "tool_executor", None) is not None


def create_planner_agent(config: AppConfig, device, report_generator) -> Agent | None:
    """Create a planner agent for replanning on failure.

    Args:
        config: Application configuration
        device: Device protocol instance
        report_generator: Report generator

    Returns:
        Planner agent instance or None if creation fails
    """
    try:
        # 1. Initialize Model
        try:
            if not config.decision_models:
                raise ValueError(
                    "No valid decision models found in configuration. "
                    "Please check 'decision_model' or 'decision_models' in config.yaml."
                )

            multi_model, default_settings = create_multi_model(config.decision_models)

            from .decision_hooks import _dom_registry_get, _dom_verify_state_get
            from .perception_aware_model import PerceptionAwarePlannerModel

            if config.dom_models:
                dom_multi_model, _ = create_multi_model(config.dom_models)
                skills_metadata = SkillManager().get_skills_metadata()
                dom_system_prompt = load_prompt_by_key(
                    "planner_dom_system", category="planner", skills_metadata=skills_metadata
                )
                planner_model = PerceptionAwarePlannerModel(
                    base_model=PlannerSensitiveContentFallbackModel(multi_model),
                    dom_model=dom_multi_model,
                    screenshot_getter=_dom_registry_get,
                    dom_system_prompt=dom_system_prompt,
                    verify_state_getter=_dom_verify_state_get,
                )
            else:
                # DOM 未配置时保持原行为，避免回归
                planner_model = PlannerSensitiveContentFallbackModel(multi_model)

        except ValueError as e:
            logger.error(str(e))
            raise e

        # 3. Reuse executor_agent from agent_registry (already created in playback_cli)
        from AutoTest.common.runtime import runtime as reg

        existing_executor = reg.get_executor_agent()
        if existing_executor and _supports_skill_delegation(existing_executor):
            logger.info("[PlannerAgent] Using existing executor_agent from registry")
            # 更新用例级依赖，避免复用上个用例的 report_generator / device 导致步骤记录写入错误的报告
            existing_executor._report_generator = report_generator
            if getattr(existing_executor, "device", None) is not None:
                existing_executor.device = device
        else:
            # If no existing executor, create one
            if existing_executor:
                logger.warning(
                    "[PlannerAgent] Existing executor does not expose MCP tools; "
                    "creating a skill-capable executor"
                )
            else:
                logger.warning("[PlannerAgent] No executor_agent found in registry, creating new one")
            # 3. Initialize Executor Agent
            executor_model_config = ModelConfig(
                model_name=config.execute_model_name,
                base_url=config.execute_base_url,
                api_version=config.execute_api_version,
                api_key=config.execute_api_key,
                provider=config.execute_provider,
            )

            executor_agent_config = AgentConfig(
                verbose=config.verbose,
                max_steps=config.execute_max_steps,
                mode=config.execute_mode,
                system_prompt=config.execute_system_prompt,
                max_history_image=config.execute_max_history_image,
                dom_models=config.dom_models,
                dom_node_min_count=config.dom_node_min_count,
                execute_models=config.execute_models,
            )
            # ``provider`` identifies the model API (for example, ``openai``),
            # while AgentFactory expects an executor implementation name.  A
            # planner's delegate_skill requires the Hypium MCP executor, so do
            # not pass the model provider into the executor factory.
            ExecuteAgent = create_agent(_SKILL_DELEGATION_EXECUTOR)
            executor = ExecuteAgent(
                model_config=executor_model_config,
                agent_config=executor_agent_config,
                device=device,
                report_generator=report_generator,
            )
            reg.set_executor_agent(executor)

        # 4. Create Planner
        skill_manager = SkillManager()
        skills_metadata = skill_manager.get_skills_metadata()
        formatted_instructions = load_prompt_by_key(
            "planner_instructions", category="planner", skills_metadata=skills_metadata
        )

        planner = Agent(
            name="Planner",
            instructions=formatted_instructions,
            model=planner_model,
            tools=get_registered_tools(),
            model_settings=default_settings,
        )

        logger.info("[PlannerAgent] Planner agent created successfully")
        return planner

    except Exception as e:
        logger.error(f"[PlannerAgent] Failed to create planner agent: {e}")
        return None
