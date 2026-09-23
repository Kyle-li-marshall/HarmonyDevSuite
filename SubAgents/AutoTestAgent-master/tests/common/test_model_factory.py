"""common.model_factory MultiProviderModel 输出判定与配置解析测试。"""

import asyncio
from types import SimpleNamespace

from agents.models.interface import Model
from openai.types.responses import (
    ResponseFunctionToolCall,
    ResponseOutputMessage,
    ResponseOutputText,
)

from AutoTest.common.model_factory import MultiProviderModel, create_client_from_dict


def _tool_call(name="execute"):
    return ResponseFunctionToolCall(id="fc_1", type="function_call", call_id="call_1", name=name, arguments="{}")


def _output_message(text):
    return ResponseOutputMessage(
        id="msg_1",
        type="message",
        role="assistant",
        status="completed",
        content=[ResponseOutputText(text=text, type="output_text", annotations=[])],
    )


class TestHasActionableOutput:
    def test_tool_call_is_actionable(self):
        result = __import__("types").SimpleNamespace(output=[_tool_call()])
        assert MultiProviderModel._has_actionable_output(result) is True

    def test_finish_message_is_actionable(self):
        result = __import__("types").SimpleNamespace(output=[_output_message("任务结果: 通过")])
        assert MultiProviderModel._has_actionable_output(result) is True

    def test_plain_message_not_actionable(self):
        result = __import__("types").SimpleNamespace(output=[_output_message("正在思考下一步")])
        assert MultiProviderModel._has_actionable_output(result) is False

    def test_empty_output_not_actionable(self):
        result = __import__("types").SimpleNamespace(output=[])
        assert MultiProviderModel._has_actionable_output(result) is False

    def test_none_output_not_actionable(self):
        result = __import__("types").SimpleNamespace(output=None)
        assert MultiProviderModel._has_actionable_output(result) is False


class TestMultiProviderModelConstructor:
    def test_empty_raises(self):
        import pytest

        with pytest.raises(ValueError):
            MultiProviderModel([])


class TestCreateClientFromDict:
    def test_standard_client(self):
        client, settings = create_client_from_dict({"base_url": "http://x", "api_key": "k", "name": "m"})
        assert client is not None
        assert settings is not None

    def test_azure_client(self):
        client, settings = create_client_from_dict(
            {"base_url": "http://x", "api_key": "k", "api_version": "2024-01", "name": "m"}
        )
        assert client is not None
        assert settings is not None


class _FakeModel(Model):
    """记录调用顺序并按配置决定成败的假模型。"""

    def __init__(self, name, succeed=False, raise_error=False):
        self.name = name
        self.model = name
        self.succeed = succeed
        self.raise_error = raise_error
        self.calls = 0

    async def get_response(self, *args, **kwargs):
        self.calls += 1
        if self.raise_error:
            raise RuntimeError(f"{self.name} failed")
        if not self.succeed:
            return SimpleNamespace(output=[])
        return SimpleNamespace(output=[_tool_call()])

    def stream_response(self, *args, **kwargs):
        raise NotImplementedError


def _ordered_models(specs):
    models_data = [(_FakeModel(**spec), None) for spec in specs]
    return MultiProviderModel(models_data), models_data


class _PlainTextModel(Model):
    """固定返回非可行动纯文本输出的模型。"""

    def __init__(self, name):
        self.name = name
        self.model = name
        self.calls = 0

    async def get_response(self, *args, **kwargs):
        self.calls += 1
        return SimpleNamespace(output=[_output_message("正在思考下一步")])

    def stream_response(self, *args, **kwargs):
        raise NotImplementedError


class TestMultiProviderModelOrderedFallback:
    def test_first_succeeds_uses_first_only(self):
        multi, _ = _ordered_models(
            [
                {"name": "A", "succeed": True},
                {"name": "B", "succeed": True},
            ]
        )
        result = asyncio.run(multi.get_response())
        assert result is not None
        assert multi.models_data[0][0].calls == 1
        assert multi.models_data[1][0].calls == 0

    def test_plain_text_retries_when_validate_actionable(self):
        """默认开启可行动校验时，非可行动纯文本输出会触发重试（同一模型多次调用）。"""
        import pytest

        multi = MultiProviderModel([(_PlainTextModel("A"), None)])
        model: _PlainTextModel = multi.models_data[0][0]
        with pytest.raises(RuntimeError, match="Model failed to return valid output after 3 retries"):
            asyncio.run(multi.get_response())
        assert model.calls == 3

    def test_plain_text_accepted_when_validate_actionable_false(self):
        """关闭可行动校验后，非可行动纯文本输出一次性通过，不触发重试。"""
        multi = MultiProviderModel([(_PlainTextModel("A"), None)])
        model: _PlainTextModel = multi.models_data[0][0]
        result = asyncio.run(multi.get_response(validate_actionable=False))
        assert result is not None
        assert model.calls == 1

    def test_first_fails_switches_to_second(self):
        multi, _ = _ordered_models(
            [
                {"name": "A", "raise_error": True},
                {"name": "B", "succeed": True},
            ]
        )
        result = asyncio.run(multi.get_response())
        assert result is not None
        # A 失败后触发切换，B 被调用并成功返回
        assert multi.models_data[1][0].calls >= 1

    def test_all_fail_raises_last_error(self):
        import pytest

        multi, _ = _ordered_models(
            [
                {"name": "A", "raise_error": True},
                {"name": "B", "raise_error": True},
            ]
        )
        with pytest.raises(RuntimeError, match="B failed"):
            asyncio.run(multi.get_response())

    def test_config_order_is_preserved(self):
        """即使首个可重试仍应从第一个开始，不被随机打乱。"""
        multi, models_data = _ordered_models(
            [
                {"name": "A", "succeed": True},
                {"name": "B", "succeed": True},
            ]
        )
        asyncio.run(multi.get_response())
        # 顺序未打乱：A 始终在 models_data[0]
        assert models_data[0][0].name == "A"
