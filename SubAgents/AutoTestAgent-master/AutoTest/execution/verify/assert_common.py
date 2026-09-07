"""验证断言共享底层：图片加载、模型客户端构建、视觉模型调用与结果解析。

供 image_asserts / video_asserts / agent（黑屏像素检测）复用。
"""

import base64
from pathlib import Path
import re

from openai import AzureOpenAI, OpenAI

from AutoTest.common.config import AppConfig
from AutoTest.common.logger import logger
from AutoTest.common.model_call_stats import LAYER_VERIFY, measure_model_call
from AutoTest.common.model_usage import report_chat_completion_usage
from AutoTest.common.protocols.reporter_abs import ReporterAbs


def _load_image_base64(image_path: str) -> str:
    """
    加载图片并转换为 base64 编码

    Args:
        image_path: 图片文件路径

    Returns:
        base64 编码的图片数据
    """
    if not image_path:
        return ""

    try:
        path = Path(image_path)
        if path.exists():
            with open(path, "rb") as f:
                return base64.b64encode(f.read()).decode("utf-8")
        else:
            logger.error(f"图片文件不存在: {image_path}")
    except Exception as e:
        logger.error(f"加载图片失败: {image_path}, 错误: {e}")

    return ""


def _create_client(config: AppConfig) -> tuple[OpenAI | AzureOpenAI, str]:
    """
    创建 OpenAI 客户端

    Args:
        config: 应用配置

    Returns:
        (client, model_name) 元组
    """
    if config.verify_api_version:
        client = AzureOpenAI(
            azure_endpoint=config.verify_base_url,
            api_key=config.verify_api_key,
            api_version=config.verify_api_version,
            timeout=300,
            max_retries=2,
        )
    else:
        client = OpenAI(base_url=config.verify_base_url, api_key=config.verify_api_key, timeout=300, max_retries=2)

    return client, config.verify_model_name


def _call_vision_model(
    config: AppConfig,
    system_prompt: str,
    user_prompt: str,
    images: list[str],
    report: ReporterAbs | None = None,
) -> tuple[bool, str]:
    """
    调用视觉模型进行验证

    Args:
        config: 应用配置
        system_prompt: 系统提示词
        user_prompt: 用户提示词
        images: base64 编码的图片列表（空列表 = 纯文本验证，如 dom_assert）
        report: 报告器（可选，用于上报模型 token 消耗）

    Returns:
        (是否通过, 验证摘要) 元组
    """
    try:
        client, model_name = _create_client(config)

        # 构建消息内容
        content = [{"type": "text", "text": user_prompt}]

        for _i, image_base64 in enumerate(images):
            if image_base64:
                content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_base64}"}})

        messages = [{"role": "system", "content": system_prompt}, {"role": "user", "content": content}]

        with measure_model_call(LAYER_VERIFY):
            response = client.chat.completions.create(
                model=model_name,
                messages=messages,
                temperature=config.verify_temperature,
                top_p=config.verify_top_p,
                frequency_penalty=config.verify_frequency_penalty,
                max_tokens=4096,
            )

        report_chat_completion_usage(report, response.usage, "Verify")
        result_text = response.choices[0].message.content.strip()
        logger.info(f"[VerifyTools] 模型返回: {result_text}")

        # 解析结果
        passed = _parse_verification_result(result_text)

        return passed, result_text

    except Exception as e:
        logger.error(f"[VerifyTools] 调用视觉模型失败: {e}")
        return False, f"验证调用失败: {str(e)}"


def _parse_verification_result(result_text: str) -> bool:
    """
    解析验证结果文本，判断是否通过验证。

    解析规则：
    1. 优先检查第一行是否明确包含"通过"或"PASS"（不包含"失败"/"FAIL"）
    2. 支持格式：结论：通过 / 结论: PASS / 通过 / PASS 等
    3. 如果第一行无法判断，检查前50个字符
    4. 默认返回 False（验证失败）

    Args:
        result_text: 模型返回的验证结果文本

    Returns:
        bool: True 表示验证通过，False 表示验证失败
    """
    if not result_text:
        return False

    # 定义关键词
    PASS_KEYWORDS = ("通过", "PASS", "✓", "√")
    FAIL_KEYWORDS = ("失败", "FAIL", "✗", "×")

    # 获取第一行和前缀内容用于分析
    lines = result_text.strip().split("\n")
    first_line = lines[0].strip() if lines else ""
    prefix_content = result_text[:100]  # 扩大检查范围

    # 辅助函数：检查字符串是否包含关键词
    def contains_keyword(text: str, keywords: tuple) -> bool:
        return any(kw in text.upper() if kw.isascii() else kw in text for kw in keywords)

    # 辅助函数：检查是否同时包含通过和失败关键词（歧义情况）
    def is_ambiguous(text: str) -> bool:
        return contains_keyword(text, PASS_KEYWORDS) and contains_keyword(text, FAIL_KEYWORDS)

    # 策略1：检查第一行是否明确给出结论
    if not is_ambiguous(first_line):
        if contains_keyword(first_line, PASS_KEYWORDS):
            return True
        if contains_keyword(first_line, FAIL_KEYWORDS):
            return False

    # 策略2：使用正则表达式匹配更规范的格式
    # 匹配格式：结论：通过 / 结论: PASS / 结果：通过 等
    conclusion_pattern = r"(?:结论|结果|验证)[：:]\s*(通过|失败|PASS|FAIL)"
    match = re.search(conclusion_pattern, result_text, flags=re.IGNORECASE)
    if match:
        result_keyword = match.group(1).upper()
        return result_keyword in ("通过", "PASS")

    # 策略3：检查前缀内容（排除歧义情况）
    if not is_ambiguous(prefix_content):
        if contains_keyword(prefix_content, PASS_KEYWORDS):
            return True
        if contains_keyword(prefix_content, FAIL_KEYWORDS):
            return False

    # 策略4：统计通过和失败关键词出现次数
    pass_count = sum(1 for kw in PASS_KEYWORDS if kw in prefix_content or kw.upper() in prefix_content.upper())
    fail_count = sum(1 for kw in FAIL_KEYWORDS if kw in prefix_content or kw.upper() in prefix_content.upper())

    if pass_count > fail_count:
        return True
    if fail_count > pass_count:
        return False

    # 默认：验证失败
    return False
