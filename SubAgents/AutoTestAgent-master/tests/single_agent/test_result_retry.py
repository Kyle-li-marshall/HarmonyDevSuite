"""Single Agent 结果检查和重试逻辑测试

测试 Runner.run() 之后的结果检查和重试逻辑：
- 结果包含"通过"时不重试
- 结果包含"不通过"时不重试
- 结果不包含关键词时重试
- 重试后结果包含关键词时停止
- 达到最大重试次数时停止
"""

import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from AutoTest.single_agent.agent import single_agent_chat


class MockResult:
    """模拟 Runner.run() 返回的结果对象"""

    def __init__(self, final_output):
        self.final_output = final_output


@pytest.fixture
def mock_args():
    """创建模拟的命令行参数"""
    args = MagicMock()
    args.task = "测试任务"
    args.task_name = "test_case"
    args.device = "test_device"
    args.ip = None
    args.port = None
    args.report_dir = "./test_reports"
    return args


@pytest.fixture
def mock_config():
    """创建模拟的配置"""
    config = MagicMock()
    config.unified_model_name = "test-model"
    config.unified_base_url = "http://test.api"
    config.unified_api_key = "test-key"
    config.unified_provider = "openai"
    config.unified_temperature = 0.7
    config.unified_top_p = 0.9
    config.unified_frequency_penalty = 0.0
    config.device_sn = "test_device"
    config.ip = None
    config.port = None
    config.max_steps = 10
    config.max_result_retries = 3
    config.enable_preprocess = False
    config.debug_mode = None
    return config


@pytest.fixture
def mock_dependencies():
    """Mock 所有外部依赖"""
    with patch("AutoTest.single_agent.agent.ReportGenerator") as mock_reporter, \
         patch("AutoTest.single_agent.agent.create_client") as mock_create_client, \
         patch("AutoTest.single_agent.agent.CustomOpenAIChatCompletionsModel") as mock_model, \
         patch("AutoTest.single_agent.agent.create_adapter_from_device_info") as mock_adapter_factory, \
         patch("AutoTest.single_agent.agent.Agent") as mock_agent_class, \
         patch("AutoTest.single_agent.agent.Runner") as mock_runner:

        mock_reporter_instance = MagicMock()
        mock_reporter_instance.report_dir = MagicMock()
        mock_reporter_instance.save_all.return_value = {}
        mock_reporter.return_value = mock_reporter_instance

        mock_client = MagicMock()
        mock_model_settings = MagicMock()
        mock_create_client.return_value = (mock_client, mock_model_settings)

        mock_adapter = AsyncMock()
        mock_adapter.__aenter__ = AsyncMock(return_value=mock_adapter)
        mock_adapter.__aexit__ = AsyncMock(return_value=None)
        mock_adapter.mcp_server = MagicMock()
        mock_adapter_factory.return_value = mock_adapter

        mock_agent_instance = MagicMock()
        mock_agent_class.return_value = mock_agent_instance

        yield {
            "reporter": mock_reporter_instance,
            "runner": mock_runner,
            "adapter": mock_adapter,
            "agent": mock_agent_instance,
        }


class TestResultRetryLogic:
    """测试结果检查和重试逻辑"""

    @pytest.mark.asyncio
    async def test_no_retry_when_result_contains_pass(self, mock_args, mock_config, mock_dependencies):
        """结果包含"通过"时不重试"""
        mock_dependencies["runner"].run = AsyncMock(
            return_value=MockResult("任务结果: 通过")
        )

        await single_agent_chat(mock_args, mock_config)

        assert mock_dependencies["runner"].run.call_count == 1

    @pytest.mark.asyncio
    async def test_no_retry_when_result_contains_fail(self, mock_args, mock_config, mock_dependencies):
        """结果包含"不通过"时不重试"""
        mock_dependencies["runner"].run = AsyncMock(
            return_value=MockResult("任务结果: 不通过")
        )

        await single_agent_chat(mock_args, mock_config)

        assert mock_dependencies["runner"].run.call_count == 1

    @pytest.mark.asyncio
    async def test_retry_when_result_missing_verdict(self, mock_args, mock_config, mock_dependencies):
        """结果不包含关键词时重试，重试后包含关键词时停止"""
        mock_dependencies["runner"].run = AsyncMock(
            side_effect=[
                MockResult("任务执行中..."),
                MockResult("任务结果: 通过"),
            ]
        )

        await single_agent_chat(mock_args, mock_config)

        assert mock_dependencies["runner"].run.call_count == 2

    @pytest.mark.asyncio
    async def test_retry_multiple_times(self, mock_args, mock_config, mock_dependencies):
        """多次重试后结果包含关键词时停止"""
        mock_dependencies["runner"].run = AsyncMock(
            side_effect=[
                MockResult("执行中"),
                MockResult("继续执行"),
                MockResult("任务结果: 不通过"),
            ]
        )

        await single_agent_chat(mock_args, mock_config)

        assert mock_dependencies["runner"].run.call_count == 3

    @pytest.mark.asyncio
    async def test_stop_at_max_retries(self, mock_args, mock_config, mock_dependencies):
        """达到最大重试次数时停止"""
        mock_dependencies["runner"].run = AsyncMock(
            return_value=MockResult("没有结果关键词")
        )

        await single_agent_chat(mock_args, mock_config)

        assert mock_dependencies["runner"].run.call_count == mock_config.max_result_retries + 1

    @pytest.mark.asyncio
    async def test_retry_with_empty_output(self, mock_args, mock_config, mock_dependencies):
        """结果为空时触发重试"""
        mock_dependencies["runner"].run = AsyncMock(
            side_effect=[
                MockResult(None),
                MockResult("任务结果: 通过"),
            ]
        )

        await single_agent_chat(mock_args, mock_config)

        assert mock_dependencies["runner"].run.call_count == 2

    @pytest.mark.asyncio
    async def test_max_retries_from_config(self, mock_args, mock_config, mock_dependencies):
        """验证 max_result_retries 从 config 读取"""
        mock_config.max_result_retries = 1
        mock_dependencies["runner"].run = AsyncMock(
            return_value=MockResult("没有结果关键词")
        )

        await single_agent_chat(mock_args, mock_config)

        assert mock_dependencies["runner"].run.call_count == 2

    @pytest.mark.asyncio
    async def test_retry_sends_continuation_message(self, mock_args, mock_config, mock_dependencies):
        """验证重试时发送继续执行消息"""
        mock_dependencies["runner"].run = AsyncMock(
            side_effect=[
                MockResult("没有结果"),
                MockResult("任务结果: 通过"),
            ]
        )

        await single_agent_chat(mock_args, mock_config)

        second_call_args = mock_dependencies["runner"].run.call_args_list[1]
        continuation_msg = second_call_args[0][1]
        assert "继续完成" in continuation_msg
        assert "最终结果" in continuation_msg

    @pytest.mark.asyncio
    async def test_final_result_reported(self, mock_args, mock_config, mock_dependencies):
        """验证最终结果被报告给 ReportGenerator"""
        expected_result = "任务结果: 通过"
        mock_dependencies["runner"].run = AsyncMock(
            return_value=MockResult(expected_result)
        )

        await single_agent_chat(mock_args, mock_config)

        mock_dependencies["reporter"].end_task.assert_called_once_with(expected_result)
