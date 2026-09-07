"""视频断言工具：视频验证模型调用与时间区间裁剪验证。"""

from pathlib import Path
import tempfile

from openai import APIConnectionError, APITimeoutError, InternalServerError

from AutoTest.common.config import AppConfig
from AutoTest.common.logger import logger
from AutoTest.common.model_call_stats import LAYER_VERIFY, measure_model_call
from AutoTest.common.model_usage import report_chat_completion_usage
from AutoTest.common.protocols.reporter_abs import ReporterAbs
from AutoTest.common.utils import retry_on_exception
from AutoTest.execution.prompts.loader import load_prompt_by_key

from .assert_common import _create_client, _parse_verification_result
from .video_tools.mapping import prepare_video_for_verification
from .video_tools.video_ops import encode_video_base64, get_video_mime_type

VIDEO_USER_PROMPT = """请验证视频内容是否符合以下描述：

{description}"""

# 仅瞬态服务端错误值得应用层重试：SDK 内部已有 2 次短退避（约 0.5s/1s），
# 这里再以 5s 起始的长退避给服务端恢复时间；文件缺失、参数错误等重试无意义，立即失败
_RETRYABLE_API_ERRORS = (APIConnectionError, APITimeoutError, InternalServerError)


@retry_on_exception(max_retries=3, delay=5, exceptions=_RETRYABLE_API_ERRORS)
def call_video_verify_api(
    video_path: str,
    prompt: str,
    config: AppConfig | None = None,
    system_prompt: str | None = None,
    report: ReporterAbs | None = None,
) -> str:
    """
    直接调用视频验证模型 API。

    Args:
        video_path: 待验证的视频文件路径
        prompt: 发送给模型的文本提示词（用户提示词）
        config: 应用配置
        system_prompt: 系统提示词（可选，默认使用 load_prompt_by_key("verifier_video", category="verify")）
        report: 报告器（可选，用于上报模型 token 消耗）

    Returns:
        模型返回的原始文本

    连接断开/超时/5xx 错误自动重试：5s 起始指数退避，最多 3 次尝试。
    """
    if system_prompt is None:
        system_prompt = load_prompt_by_key("verifier_video", category="verify")
    if config is None:
        from AutoTest.common.config import config_manager

        config = config_manager.get_effective_config()

    video_file = Path(video_path)
    if not video_file.exists():
        raise FileNotFoundError(f"Video file does not exist: {video_path}")

    client, model_name = _create_client(config)
    base64_video = encode_video_base64(video_file)
    mime_type = get_video_mime_type(video_file)

    with measure_model_call(LAYER_VERIFY):
        response = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "video_url",
                            "video_url": {"url": f"data:{mime_type};base64,{base64_video}"},
                        },
                        {
                            "type": "text",
                            "text": prompt,
                        },
                    ],
                },
            ],
            temperature=config.verify_temperature,
            top_p=config.verify_top_p,
            frequency_penalty=config.verify_frequency_penalty,
            max_tokens=4096,
        )

    report_chat_completion_usage(report, response.usage, "Verify")
    result_text = response.choices[0].message.content
    if isinstance(result_text, list):
        return "\n".join(item.get("text", "") for item in result_text if isinstance(item, dict)).strip()
    return str(result_text).strip()


def video_assert_tool(
    description: str,
    start_time: float,
    end_time: float,
    video_path: str | None = None,
    task_start_timestamp: float | None = None,
    config: AppConfig | None = None,
    report: ReporterAbs | None = None,
) -> tuple[bool, str]:
    """
    Video verification via the openai client using video_url + text input.
    """
    logger.info(f"[video_assert_tool] Start verify: {description}")
    logger.info(f"[video_assert_tool] Time range: {start_time} - {end_time}")
    logger.info(f"[video_assert_tool] Video path: {video_path}")

    if config is None:
        from AutoTest.common.config import config_manager

        config = config_manager.get_effective_config()

    video_file: Path | None = None
    temp_clip_path: Path | None = None
    try:
        if not video_path:
            return False, "Video file not found for verification"

        video_file = Path(video_path)
        if not video_file.exists():
            return False, f"Video file does not exist: {video_path}"

        if end_time <= start_time:
            return False, "end_time must be greater than start_time"

        with tempfile.NamedTemporaryFile(suffix=video_file.suffix or ".mp4", delete=False) as temp_file:
            temp_clip_path = Path(temp_file.name)

        clip_path = Path(
            prepare_video_for_verification(
                video_path=video_file,
                start_time=start_time,
                end_time=end_time,
                task_start_timestamp=task_start_timestamp,
                output_path=temp_clip_path,
                re_encode=True,
            )
        )

        # 构建提示词
        user_prompt = VIDEO_USER_PROMPT.format(description=description)
        result_text = call_video_verify_api(
            video_path=str(clip_path),
            prompt=user_prompt,
            config=config,
            report=report,
        )

        logger.info(f"[video_assert_tool] Model response: {result_text}")
        return _parse_verification_result(result_text), result_text
    except Exception as e:
        # 重试已在 call_video_verify_api 装饰器内完成（外层 catch 不会打断重试），
        # 此处仅是重试耗尽后的最终兜底：转为 (False, 原因) 供上层记录断言失败
        logger.exception(f"[video_assert_tool] Video verification failed: {e}")
        return False, f"Video verification failed: {str(e)}"
    finally:
        # 将裁剪后的视频移动到 videoPath 目录
        if temp_clip_path and temp_clip_path.exists():
            try:
                clip_output = video_file.parent / f"clip_{int(start_time)}_{int(end_time)}.mp4"
                temp_clip_path.rename(clip_output)
                logger.info(f"[video_assert_tool] 裁剪视频已保存: {clip_output}")
            except Exception as e:
                logger.warning(f"[video_assert_tool] 保存裁剪视频失败: {temp_clip_path}, 错误: {str(e)}")
                temp_clip_path.unlink(missing_ok=True)
        # merged_video 裁剪后必须删除
        if video_file is not None and video_file.name.startswith("merged_video"):
            try:
                video_file.unlink(missing_ok=True)
                logger.info(f"[video_assert_tool] 删除合并视频: {video_file}")
            except Exception:
                logger.warning(f"[video_assert_tool] 删除合并视频失败: {video_file}")
            # 同时清理时间映射表 sidecar 文件
            mapping_file = video_file.with_suffix(".mapping.json")
            if mapping_file.exists():
                try:
                    mapping_file.unlink(missing_ok=True)
                except Exception:
                    logger.warning(f"[video_assert_tool] 删除映射表失败: {mapping_file}")


__all__ = [
    "call_video_verify_api",
    "video_assert_tool",
]
