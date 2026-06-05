"""
测试 CustomOpenAIChatCompletionsModel 的内容审核错误处理

验证目标：
1. 当遇到 data_inspection_failed 错误时，正常终止任务（抛出异常）
2. 其他 BadRequestError 正常抛出
3. 记录错误日志
"""

import sys
from pathlib import Path
from unittest.mock import Mock, AsyncMock, patch
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


@pytest.mark.asyncio
async def test_fetch_response_raises_on_data_inspection_failed():
    """测试 _fetch_response 在 data_inspection_failed 时抛出异常终止任务"""
    from AutoTest.models.custom_model import CustomOpenAIChatCompletionsModel
    from openai import BadRequestError
    
    # 创建 mock client
    mock_client = Mock()
    
    model = CustomOpenAIChatCompletionsModel(
        model="test-model",
        openai_client=mock_client
    )
    
    # 构造包含图片的输入
    input_items = [
        {
            "role": "user",
            "content": [
                {"type": "input_text", "text": "这是文本内容"},
                {"type": "input_image", "image_url": "data:image/jpeg;base64,/9j/4AAQ..."}
            ]
        }
    ]
    
    # 创建 data_inspection_failed 错误
    error_response = Mock()
    error_response.status_code = 400
    error_body = {
        "error": {
            "code": "data_inspection_failed",
            "message": "Input image data may contain inappropriate content."
        }
    }
    
    bad_request_error = BadRequestError(
        message="Bad Request",
        response=error_response,
        body=error_body
    )
    
    # Mock super()._fetch_response 抛出错误
    async def mock_fetch_response(*args, **kwargs):
        raise bad_request_error
    
    with patch.object(
        CustomOpenAIChatCompletionsModel.__bases__[0],
        '_fetch_response',
        side_effect=mock_fetch_response
    ):
        # 调用 _fetch_response 应该抛出错误
        with pytest.raises(BadRequestError) as exc_info:
            await model._fetch_response(
                system_instructions="系统指令",
                input=input_items,
                model_settings=Mock(),
                tools=[],
                output_schema=None,
                handoffs=[],
                span=Mock(),
                tracing=Mock(),
                stream=False
            )
        
        # 验证错误被正确抛出
        assert exc_info.value == bad_request_error
    
    print("✓ _fetch_response 在 data_inspection_failed 时抛出异常终止任务")


@pytest.mark.asyncio
async def test_fetch_response_logs_data_inspection_failed():
    """测试 _fetch_response 在 data_inspection_failed 时记录错误日志"""
    from AutoTest.models.custom_model import CustomOpenAIChatCompletionsModel
    from openai import BadRequestError
    
    # 创建 mock client
    mock_client = Mock()
    
    model = CustomOpenAIChatCompletionsModel(
        model="test-model",
        openai_client=mock_client
    )
    
    # 创建 data_inspection_failed 错误
    error_response = Mock()
    error_response.status_code = 400
    error_body = {
        "error": {
            "code": "data_inspection_failed",
            "message": "Input image data may contain inappropriate content."
        }
    }
    
    bad_request_error = BadRequestError(
        message="Bad Request",
        response=error_response,
        body=error_body
    )
    
    # Mock super()._fetch_response 抛出错误
    async def mock_fetch_response(*args, **kwargs):
        raise bad_request_error
    
    # Mock logger
    with patch('AutoTest.models.custom_model.logger') as mock_logger:
        with patch.object(
            CustomOpenAIChatCompletionsModel.__bases__[0],
            '_fetch_response',
            side_effect=mock_fetch_response
        ):
            # 调用 _fetch_response 应该抛出错误
            with pytest.raises(BadRequestError):
                await model._fetch_response(
                    system_instructions="系统指令",
                    input="测试输入",
                    model_settings=Mock(),
                    tools=[],
                    output_schema=None,
                    handoffs=[],
                    span=Mock(),
                    tracing=Mock(),
                    stream=False
                )
            
            # 验证记录了错误日志
            mock_logger.error.assert_called_once()
            call_args = mock_logger.error.call_args[0][0]
            assert "内容审核失败" in call_args
            assert "任务终止" in call_args
    
    print("✓ _fetch_response 在 data_inspection_failed 时记录错误日志")


@pytest.mark.asyncio
async def test_fetch_response_raises_other_bad_request_errors():
    """测试 _fetch_response 抛出其他 BadRequestError"""
    from AutoTest.models.custom_model import CustomOpenAIChatCompletionsModel
    from openai import BadRequestError
    
    # 创建 mock client
    mock_client = Mock()
    
    model = CustomOpenAIChatCompletionsModel(
        model="test-model",
        openai_client=mock_client
    )
    
    # 构造其他类型的 BadRequestError
    error_response = Mock()
    error_response.status_code = 400
    error_body = {
        "error": {
            "code": "invalid_request",
            "message": "Invalid request format"
        }
    }
    
    bad_request_error = BadRequestError(
        message="Bad Request",
        response=error_response,
        body=error_body
    )
    
    # Mock super()._fetch_response 抛出错误
    async def mock_fetch_response(*args, **kwargs):
        raise bad_request_error
    
    with patch.object(
        CustomOpenAIChatCompletionsModel.__bases__[0],
        '_fetch_response',
        side_effect=mock_fetch_response
    ):
        # 调用 _fetch_response 应该抛出错误
        with pytest.raises(BadRequestError) as exc_info:
            await model._fetch_response(
                system_instructions="系统指令",
                input="测试输入",
                model_settings=Mock(),
                tools=[],
                output_schema=None,
                handoffs=[],
                span=Mock(),
                tracing=Mock(),
                stream=False
            )
        
        # 验证错误被正确抛出
        assert exc_info.value == bad_request_error
    
    print("✓ _fetch_response 抛出其他 BadRequestError")


if __name__ == "__main__":
    import asyncio
    
    print("=" * 70)
    print("CustomOpenAIChatCompletionsModel 内容审核错误处理测试")
    print("=" * 70)
    
    # 异步测试
    asyncio.run(test_fetch_response_raises_on_data_inspection_failed())
    asyncio.run(test_fetch_response_logs_data_inspection_failed())
    asyncio.run(test_fetch_response_raises_other_bad_request_errors())
    
    print("\n" + "=" * 70)
    print("所有测试通过")
    print("=" * 70)
