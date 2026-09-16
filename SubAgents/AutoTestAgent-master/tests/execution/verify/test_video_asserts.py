"""video_asserts 测试：call_video_verify_api 应用层重试与 video_assert_tool 兜底。"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
from openai import APIConnectionError
import pytest

from AutoTest.execution.verify.video_asserts import call_video_verify_api, video_assert_tool


def _conn_error() -> APIConnectionError:
    return APIConnectionError(message="Server disconnected", request=httpx.Request("POST", "https://fake.api"))


def _fake_response() -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="结论：通过"))],
        usage=None,
    )


def _make_client(side_effect) -> MagicMock:
    client = MagicMock()
    client.chat.completions.create.side_effect = side_effect
    return client


@patch("AutoTest.common.utils.time")  # 隔离退避 sleep，避免测试真实等待
@patch("AutoTest.execution.verify.video_asserts._create_client")
class TestCallVideoVerifyApiRetry:
    def test_transient_failures_retried_then_success(self, mock_create_client, mock_time, tmp_path):
        video = tmp_path / "clip.mp4"
        video.write_bytes(b"fake-video")
        # 前两次连接断开，第三次成功
        client = _make_client([_conn_error(), _conn_error(), _fake_response()])
        mock_create_client.return_value = (client, "test-model")

        result = call_video_verify_api(str(video), "验证播放", config=MagicMock(), system_prompt="sys")

        assert result == "结论：通过"
        assert client.chat.completions.create.call_count == 3
        assert mock_time.sleep.call_count == 2  # 两次退避：5s、10s

    def test_retry_exhausted_raises_final_error(self, mock_create_client, mock_time, tmp_path):
        video = tmp_path / "clip.mp4"
        video.write_bytes(b"fake-video")
        client = _make_client(_conn_error())  # 永远失败
        mock_create_client.return_value = (client, "test-model")

        with pytest.raises(APIConnectionError):
            call_video_verify_api(str(video), "验证播放", config=MagicMock(), system_prompt="sys")

        assert client.chat.completions.create.call_count == 3

    def test_non_retryable_error_fails_immediately(self, mock_create_client, mock_time):
        # 文件缺失不属于瞬态服务端错误：不进入退避重试，立即抛出
        with pytest.raises(FileNotFoundError):
            call_video_verify_api("missing.mp4", "验证播放", config=MagicMock(), system_prompt="sys")

        mock_time.sleep.assert_not_called()
        mock_create_client.assert_not_called()


@patch("AutoTest.common.utils.time")
@patch("AutoTest.execution.verify.video_asserts.prepare_video_for_verification")
@patch("AutoTest.execution.verify.video_asserts._create_client")
def test_video_assert_tool_retries_survive_outer_catch(mock_create_client, mock_prepare, mock_time, tmp_path):
    """外层 except 不打断重试：3 次尝试全部完成后才转为 (False, 原因)。"""
    video = tmp_path / "screen.mp4"
    video.write_bytes(b"fake-video")
    mock_prepare.return_value = str(video)
    client = _make_client(_conn_error())
    mock_create_client.return_value = (client, "test-model")

    passed, summary = video_assert_tool("验证播放", 0.0, 1.0, video_path=str(video), config=MagicMock())

    assert passed is False
    assert "Video verification failed" in summary
    assert client.chat.completions.create.call_count == 3


def test_call_video_verify_api_reports_usage(tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"fake-video")
    report = MagicMock()
    response = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="结论：通过"))],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15),
    )
    client = _make_client([response])

    with patch("AutoTest.execution.verify.video_asserts._create_client") as mock_create_client:
        mock_create_client.return_value = (client, "test-model")
        result = call_video_verify_api(
            str(video),
            "验证播放",
            config=MagicMock(),
            system_prompt="sys",
            report=report,
        )

    assert result == "结论：通过"
    report.token_usage.assert_called_once_with(
        usage={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
        source="Verify",
    )
