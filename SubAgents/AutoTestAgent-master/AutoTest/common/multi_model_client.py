"""执行层多模型客户端：按序对 OpenAI 同步客户端做透明 fallback。

执行 agent（general/mcp/glm/hypium_mcp）统一通过 ``openai_client.chat.completions.create``
调用模型。本类模拟同一调用面：单个模型出错时自动切换到配置的下一模型，
调用方（agent）无需改动调用逻辑（除 ``__init__`` 构造多模型 client）。
"""

from typing import Any

from openai import OpenAI

from AutoTest.common.config import ModelConfig
from AutoTest.common.logger import logger

_CLIENT_TIMEOUT = 120
_CLIENT_MAX_RETRIES = 3


class _Completions:
    """透出 ``chat.completions`` 调用面，内部分模型重试。"""

    def __init__(self, models: list[tuple[str, OpenAI]]):
        self._models = models

    def create(self, **kwargs: Any) -> Any:
        last_exception = None
        for idx, (model_name, client) in enumerate(self._models, start=1):
            try:
                call_kwargs = dict(kwargs)
                # 覆盖模型名，切换到当前候选模型
                call_kwargs["model"] = model_name
                logger.info(f"[ExecutorMultiClient] Trying model #{idx}: {model_name}")
                return client.chat.completions.create(**call_kwargs)
            except Exception as e:
                last_exception = e
                logger.warning(f"[ExecutorMultiClient] Model #{idx} ({model_name}) failed: {e}; switching next")
        if last_exception:
            raise last_exception
        raise RuntimeError("No executor model configured")


class _Chat:
    """透出 ``chat`` 调用面。"""

    def __init__(self, models: list[tuple[str, OpenAI]]):
        self.completions = _Completions(models)


class MultiOpenAIClient:
    """透明的多模型 OpenAI 客户端；未配置多模型时退化为单模型。"""

    def __init__(self, model_configs: list[dict[str, Any]]):
        models: list[tuple[str, OpenAI]] = []
        for conf in model_configs:
            name = conf.get("name", "")
            base_url = conf.get("base_url", "")
            api_key = conf.get("api_key", "")
            if not name:
                logger.warning(f"[ExecutorMultiClient] skip model config without name: {conf}")
                continue
            if not base_url or not api_key:
                logger.warning(f"[ExecutorMultiClient] model '{name}' missing base_url/api_key, skip")
                continue
            client = OpenAI(
                base_url=base_url, api_key=api_key, timeout=_CLIENT_TIMEOUT, max_retries=_CLIENT_MAX_RETRIES
            )
            models.append((name, client))

        if not models:
            raise RuntimeError("No valid executor model configured")

        self.chat = _Chat(models)
        self._models = models

    @property
    def model_name(self) -> str:
        """返回首选模型名（兼容部分调用方按 model_config.model_name 取名的场景）。"""
        return self._models[0][0]


def build_executor_multi_client(
    models: list[dict[str, Any]] | None, fallback: ModelConfig | None = None
) -> MultiOpenAIClient:
    """按 execute_models 构造多模型 client；空则用单模型 fallback 兜底。

    Args:
        models: config.yaml execute_model 列表（可为空）。
        fallback: 单模型 ModelConfig，models 为空时构造单一候选。

    Returns:
        多模型透明 client 实例。
    """
    configs = list(models or [])
    if not configs and fallback and fallback.model_name:
        configs = [
            {
                "name": fallback.model_name,
                "base_url": fallback.base_url,
                "api_key": fallback.api_key,
            }
        ]
    return MultiOpenAIClient(configs)
