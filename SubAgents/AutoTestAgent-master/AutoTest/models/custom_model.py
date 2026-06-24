from copy import deepcopy
from typing import Any, overload, Literal
from openai.types.chat import ChatCompletion, ChatCompletionChunk
from openai import AsyncStream, BadRequestError
from agents.items import TResponseInputItem
from agents.models.openai_chatcompletions import OpenAIChatCompletionsModel
from agents.tracing import Span, GenerationSpanData
from agents.models.interface import ModelTracing
from agents import ModelSettings, Tool, AgentOutputSchemaBase, Handoff
from openai.types.responses import Response
from openai.types.responses.response_prompt_param import ResponsePromptParam
from AutoTest.logger import logger


def _strip_image_content(input_data: str | list[TResponseInputItem]) -> str | list[TResponseInputItem]:
    if isinstance(input_data, str):
        return input_data

    stripped = deepcopy(input_data)
    for item in stripped:
        if not isinstance(item, dict):
            continue
        content = item.get("content")
        if not isinstance(content, list):
            continue

        text_parts: list[Any] = []
        removed_images = 0
        for part in content:
            if isinstance(part, dict) and part.get("type") in {"input_image", "image_url"}:
                removed_images += 1
                continue
            text_parts.append(part)

        if removed_images:
            text_parts.insert(
                0,
                {
                    "type": "input_text",
                    "text": f"[已移除 {removed_images} 张截图：当前模型或接口不支持图片 content item]",
                },
            )
            item["content"] = text_parts

    return stripped


class CustomOpenAIChatCompletionsModel(OpenAIChatCompletionsModel):
    @overload
    async def _fetch_response(
        self,
        system_instructions: str | None,
        input: str | list[TResponseInputItem],
        model_settings: ModelSettings,
        tools: list[Tool],
        output_schema: AgentOutputSchemaBase | None,
        handoffs: list[Handoff],
        span: Span[GenerationSpanData],
        tracing: ModelTracing,
        stream: Literal[True],
        prompt: ResponsePromptParam | None = None,
    ) -> tuple[Response, AsyncStream[ChatCompletionChunk]]: ...

    @overload
    async def _fetch_response(
        self,
        system_instructions: str | None,
        input: str | list[TResponseInputItem],
        model_settings: ModelSettings,
        tools: list[Tool],
        output_schema: AgentOutputSchemaBase | None,
        handoffs: list[Handoff],
        span: Span[GenerationSpanData],
        tracing: ModelTracing,
        stream: Literal[False],
        prompt: ResponsePromptParam | None = None,
    ) -> ChatCompletion: ...

    async def _fetch_response(
        self,
        system_instructions: str | None,
        input: str | list[TResponseInputItem],
        model_settings: ModelSettings,
        tools: list[Tool],
        output_schema: AgentOutputSchemaBase | None,
        handoffs: list[Handoff],
        span: Span[GenerationSpanData],
        tracing: ModelTracing,
        stream: bool = False,
        prompt: ResponsePromptParam | None = None,
    ) -> ChatCompletion | tuple[Response, AsyncStream[ChatCompletionChunk]]:
        try:
            try:
                result = await super()._fetch_response(
                    system_instructions,
                    input,
                    model_settings,
                    tools,
                    output_schema,
                    handoffs,
                    span,
                    tracing,
                    stream,
                    prompt,
                )
            except BadRequestError as e:
                error_body = e.body if hasattr(e, 'body') else {}
                error_info = error_body.get('error', {}) if isinstance(error_body, dict) else {}
                error_msg = error_info.get('message', '')
                if "Unexpected item type in content" not in error_msg:
                    raise

                logger.warning(
                    "[CustomModel] 模型接口不接受图片/多模态 content item，移除图片后重试"
                )
                result = await super()._fetch_response(
                    system_instructions,
                    _strip_image_content(input),
                    model_settings,
                    tools,
                    output_schema,
                    handoffs,
                    span,
                    tracing,
                    stream,
                    prompt,
                )

            if not stream and isinstance(result, ChatCompletion):
                if result.choices:
                    message = result.choices[0].message
                    if hasattr(message, "model_extra") and message.model_extra:
                        reasoning = message.model_extra.get("reasoning")
                        if reasoning:
                            setattr(message, "reasoning_content", reasoning)

            return result
            
        except BadRequestError as e:
            # 处理阿里云内容审核错误
            error_body = e.body if hasattr(e, 'body') else {}
            error_info = error_body.get('error', {}) if isinstance(error_body, dict) else {}
            error_code = error_info.get('code', '')
            
            if error_code == 'data_inspection_failed':
                error_msg = error_info.get('message', '内容审核失败')
                logger.error(
                    f"[CustomModel] 内容审核失败，任务终止: {error_msg}"
                )
                # 正常终止任务，抛出异常让上层处理
                raise
            
            # 其他 BadRequestError 继续抛出
            raise
