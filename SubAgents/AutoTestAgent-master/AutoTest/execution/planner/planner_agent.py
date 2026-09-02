"""Planner agent factory for creating planner agents in playback mode."""

from typing import Any

from agents import Agent

from AutoTest.common.config import AgentConfig, AppConfig, ModelConfig
from AutoTest.common.logger import logger
from AutoTest.common.model_factory import create_multi_model
from AutoTest.common.runtime import runtime as agent_registry
from AutoTest.execution.executors.agents_factory import create_agent
from AutoTest.execution.executors.skill_sub_agent import delegate_skill  # noqa: F401  # 触发 delegate_skill 工具注册
from AutoTest.execution.prompts.loader import load_prompt_by_key
from AutoTest.execution.skill.skill_manager import SkillManager
from AutoTest.execution.tools.mcp_tools import get_registered_tools

from .planner_model import PlannerSensitiveContentFallbackModel


def _is_same_case_executor(executor: Any, report_generator: Any) -> bool:
    """判定 registry 中的 executor 是否属于当前用例（构造时注入同一 report_generator 实例）。

    批量模式每个用例都新建 ReportGenerator，身份不一致即跨用例。
    """
    return getattr(executor, "report_generator", None) is report_generator


def _register_new_executor(config: AppConfig, device, report_generator) -> None:
    """构建新 executor agent 并注册到 registry（execute/delegate_skill 等工具每次调用现取）。"""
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
    ExecuteAgent = create_agent(executor_model_config.provider)
    executor = ExecuteAgent(
        model_config=executor_model_config,
        agent_config=executor_agent_config,
        device=device,
        report_generator=report_generator,
    )
    agent_registry.set_executor_agent(executor)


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

        # 3. Executor agent：仅同一用例内（report_generator 身份一致）复用 registry 实例；
        #    跨用例必须重建——引擎构造时固定持有 report_generator/device 引用，
        #    复用旧实例会把后续用例的 execute 子步骤/截图/token 写入上个用例的报告
        existing_executor = agent_registry.get_executor_agent()
        if existing_executor is not None and _is_same_case_executor(existing_executor, report_generator):
            logger.info("[PlannerAgent] Using existing executor_agent from registry (same case)")
        else:
            if existing_executor is not None:
                logger.info("[PlannerAgent] executor_agent bound to a previous case, rebuilding")
            else:
                logger.info("[PlannerAgent] No executor_agent found in registry, creating new one")
            _register_new_executor(config, device, report_generator)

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
