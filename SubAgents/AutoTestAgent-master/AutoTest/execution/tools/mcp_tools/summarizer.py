"""执行历史摘要：把 executor 的历史 context 归纳为简明中文报告。"""

import json

from agents.models.interface import ModelTracing

from AutoTest.common.config import config_manager
from AutoTest.common.logger import logger
from AutoTest.common.model_factory import create_multi_model
from AutoTest.common.utils import extract_text_from_response
from AutoTest.execution.prompts.loader import load_prompt_by_key


async def _summarize_context(executor_agent) -> str:
    """将执行历史总结为简明中文报告。"""
    filtered_context = []
    for msg in executor_agent.context:
        if msg.get("role") == "system":
            continue

        new_msg = msg.copy()
        content = msg.get("content")
        if isinstance(content, list):
            new_msg["content"] = [
                item for item in content if not isinstance(item, dict) or item.get("type") not in ["image_url", "image"]
            ]

        filtered_context.append(new_msg)
    try:
        report_generator = getattr(executor_agent, "_report_generator", None)
        if not report_generator:
            report_generator = getattr(executor_agent, "report_generator", None)

        config = config_manager.get_effective_config()

        summary_model, summary_settings = create_multi_model(config.decision_models)
        system_instruction = load_prompt_by_key("summarizer_context", category="summarizer")

        message = json.dumps(filtered_context, ensure_ascii=False)
        user_input = {"role": "user", "content": [{"type": "input_text", "text": f"历史执行记录: {message}"}]}

        response = await summary_model.get_response(
            system_instructions=system_instruction,
            input=[user_input],
            model_settings=summary_settings,
            tools=[],
            output_schema=None,
            handoffs=[],
            tracing=ModelTracing.DISABLED,
            previous_response_id=None,
            conversation_id=None,
            prompt=None,
            validate_actionable=False,
        )

        if response.usage:
            logger.info(
                f"[Executor] Summary Token Usage: Input={response.usage.input_tokens}, "
                f"Output={response.usage.output_tokens}, "
                f"Total={response.usage.total_tokens}"
            )
            if report_generator:
                report_generator.token_usage(
                    usage={
                        "input_tokens": response.usage.input_tokens,
                        "output_tokens": response.usage.output_tokens,
                        "total_tokens": response.usage.total_tokens,
                    },
                    source="Executor(Summary)",
                )
        return extract_text_from_response(response)
    except Exception as e:
        logger.info(f"[Executor] Summary Error: {e}")
        context_json = json.dumps(filtered_context, ensure_ascii=False)
        return context_json
