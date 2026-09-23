"""测试执行层多模型 client：单模型退化与失败切换。"""

from unittest.mock import MagicMock, patch

import pytest

from AutoTest.common.config import ModelConfig
from AutoTest.common.multi_model_client import (
    MultiOpenAIClient,
    _Completions,
    build_executor_multi_client,
)


def test_build_single_model_from_fallback():
    """execute_models 为空时，用 fallback 单模型构造一个候选。"""
    fallback = ModelConfig(model_name="m-a", base_url="http://a", api_key="k")
    client = build_executor_multi_client(None, fallback=fallback)
    assert client.model_name == "m-a"
    assert len(client._models) == 1
    assert client._models[0][0] == "m-a"


def test_build_multi_model_from_configs():
    """execute_models 列表解析为多候选，按序保留。"""
    models = [
        {"name": "m1", "base_url": "http://1", "api_key": "k1"},
        {"name": "m2", "base_url": "http://2", "api_key": "k2"},
    ]
    client = build_executor_multi_client(models)
    assert [n for n, _ in client._models] == ["m1", "m2"]


def test_no_valid_config_raises():
    """没有任何合法模型时抛 RuntimeError。"""
    with pytest.raises(RuntimeError):
        MultiOpenAIClient([{"name": "", "base_url": "", "api_key": ""}])


@patch("AutoTest.common.multi_model_client.OpenAI")
def test_create_switches_on_first_failure(mock_openai):
    """首模型报错时，_Completions.create 自动切到下一模型并覆盖 model 参数。"""
    mock1 = MagicMock()
    mock1.chat.completions.create.side_effect = RuntimeError("boom")
    mock2 = MagicMock()
    mock_result = object()
    mock2.chat.completions.create.return_value = mock_result

    comp = _Completions([("m1", mock1), ("m2", mock2)])
    result = comp.create(messages=[], model="should_be_overridden", stream=True)

    assert result is mock_result
    # 首模型传入覆盖后的 model=m1
    mock1.chat.completions.create.assert_called_with(messages=[], model="m1", stream=True)
    # 次模型传入 model=m2
    mock2.chat.completions.create.assert_called_with(messages=[], model="m2", stream=True)


def test_create_raises_when_all_fail():
    """所有模型均失败时，抛出最后一个异常。"""
    mock1 = MagicMock()
    mock1.chat.completions.create.side_effect = RuntimeError("e1")
    comp = _Completions([("m1", mock1)])
    with pytest.raises(RuntimeError, match="e1"):
        comp.create(messages=[], model="x")


@patch("AutoTest.common.multi_model_client.OpenAI")
def test_multi_client_create_path(mock_openai):
    """MultiOpenAIClient 暴露 chat.completions.create，可完成整条调用面。"""
    mock_openai.return_value.chat.completions.create.return_value = "ok"
    client = build_executor_multi_client([{"name": "m1", "base_url": "http://1", "api_key": "k1"}])
    assert client.chat.completions.create(messages=[], model="any", stream=True) == "ok"
