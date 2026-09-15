"""planner.planner_model 敏感内容回退判定与响应构建测试。"""

import asyncio

import pytest

from AutoTest.execution.planner.planner_model import (
    SENSITIVE_CONTENT_ERROR_CODE,
    SENSITIVE_CONTENT_EXECUTE_MESSAGE,
    PlannerSensitiveContentFallbackModel,
)


class TestIsDataInspectionFailedError:
    def test_error_code_match(self):
        assert (
            PlannerSensitiveContentFallbackModel._is_data_inspection_failed_error(
                Exception(f"请求失败 {SENSITIVE_CONTENT_ERROR_CODE}")
            )
            is True
        )

    def test_hints_match(self):
        err = Exception(
            "data_inspection_failed InternalError.Algo.DataInspectionFailed Input image data may contain inappropriate content"
        )
        assert PlannerSensitiveContentFallbackModel._is_data_inspection_failed_error(err) is True

    def test_unrelated_error(self):
        assert PlannerSensitiveContentFallbackModel._is_data_inspection_failed_error(Exception("连接超时")) is False


class TestBuildFallbackResponse:
    def test_contains_swipe_execute(self):
        response = PlannerSensitiveContentFallbackModel._build_sensitive_content_fallback_response(Exception("错误"))
        output = response.output
        assert len(output) >= 2
        tool_calls = [item for item in output if getattr(item, "type", "") == "function_call"]
        assert tool_calls
        assert tool_calls[0].name == "execute"
        assert SENSITIVE_CONTENT_EXECUTE_MESSAGE in tool_calls[0].arguments


class _FakeBaseModel:
    def __init__(self, error=None):
        self.error = error
        self.calls = 0

    async def get_response(self, *args, **kwargs):
        self.calls += 1
        if self.error:
            raise self.error
        return "ok"

    def stream_response(self, *args, **kwargs):
        return "stream"


class TestGetResponse:
    def test_normal_response_passthrough(self):
        base = _FakeBaseModel()
        model = PlannerSensitiveContentFallbackModel(base)
        result = asyncio.run(model.get_response())
        assert result == "ok"

    def test_sensitive_error_returns_fallback(self):
        base = _FakeBaseModel(error=Exception(f"bad {SENSITIVE_CONTENT_ERROR_CODE}"))
        model = PlannerSensitiveContentFallbackModel(base)
        result = asyncio.run(model.get_response())
        assert result is not None
        assert model._sensitive_content_fallback_count == 1

    def test_unrelated_error_re_raises(self):
        base = _FakeBaseModel(error=Exception("连接失败"))
        model = PlannerSensitiveContentFallbackModel(base)
        with pytest.raises(Exception) as exc_info:
            asyncio.run(model.get_response())
        assert "连接失败" in str(exc_info.value)

    def test_fallback_limit_reached_raises(self):
        base = _FakeBaseModel(error=Exception(f"bad {SENSITIVE_CONTENT_ERROR_CODE}"))
        model = PlannerSensitiveContentFallbackModel(base)
        for _ in range(3):
            asyncio.run(model.get_response())
        with pytest.raises(Exception) as exc_info:
            asyncio.run(model.get_response())
        assert SENSITIVE_CONTENT_ERROR_CODE in str(exc_info.value) or "bad" in str(exc_info.value)

    def test_success_resets_counter(self):
        class _Flaky:
            def __init__(self):
                self.calls = 0

            async def get_response(self, *args, **kwargs):
                self.calls += 1
                if self.calls == 1:
                    raise Exception(f"bad {SENSITIVE_CONTENT_ERROR_CODE}")
                return "ok"

        model = PlannerSensitiveContentFallbackModel(_Flaky())
        asyncio.run(model.get_response())
        assert model._sensitive_content_fallback_count == 1
        asyncio.run(model.get_response())
        assert model._sensitive_content_fallback_count == 0
