"""图片与 DOM 布局断言：单图/双图对比/跨步骤/参考图/黑屏步骤降级（dom_assert）。"""

from pathlib import Path

from AutoTest.common.config import AppConfig
from AutoTest.common.logger import logger
from AutoTest.common.protocols.reporter_abs import ReporterAbs
from AutoTest.execution.perception.dom_observation import build_observation
from AutoTest.execution.prompts.loader import load_prompt_by_key

from .assert_common import _call_vision_model, _load_image_base64

# User Prompt - 具体的验证任务描述（动态内容）
ONE_IMAGE_USER_PROMPT = """请验证当前截图是否符合以下描述：

{description}"""

MULTI_IMAGE_USER_PROMPT = """请对比以下两张截图，验证界面变化是否符合预期：

**图片顺序说明**：
- 图片1：当前截图（操作后状态）
- 图片2：之前截图（操作前状态）

**验证描述**：
{description}"""

CROSS_STEP_USER_PROMPT = """请验证跨步骤场景「{scene_name}」是否符合以下描述：

**图片顺序说明**：
- 图片1：当前步骤截图
- 图片2：跨步骤关联截图

**验证描述**：
{description}"""

REFER_IMAGE_USER_PROMPT = """请验证当前截图与参考图片的一致性是否符合以下描述：

**图片顺序说明**：
- 图片1：当前截图（待验证）
- 图片2：参考截图（预期标准）

**验证描述**：
{description}"""

DOM_USER_PROMPT = """请根据以下 DOM 布局信息验证页面状态是否符合描述：

**布局说明**（按提供顺序，最后一项为最新状态；多布局时用于前后对比）：
{dom_sections}

**验证描述**：
{description}"""


def one_image_assert(
    description: str,
    image_path: str,
    config: AppConfig | None = None,
    report: ReporterAbs | None = None,
) -> tuple[bool, str]:
    """
    单图验证 - 验证单个图片是否符合预期描述

    Args:
        description: 验证描述
        image_path: 图片路径
        config: 应用配置（可选，用于测试时传入）
        report: 报告器（可选，用于上报模型 token 消耗）

    Returns:
        (是否通过, 验证摘要) 元组
    """
    logger.info(f"[one_image_assert] 开始验证: {description}")
    logger.info(f"[one_image_assert] 图片路径: {image_path}")

    # 加载图片
    image_base64 = _load_image_base64(image_path)
    if not image_base64:
        return False, f"无法加载图片: {image_path}"

    # 如果没有传入配置，使用全局配置
    if config is None:
        from AutoTest.common.config import config_manager

        config = config_manager.get_effective_config()

    # 构建提示词
    system_prompt = load_prompt_by_key("verifier_one_image", category="verify")
    user_prompt = ONE_IMAGE_USER_PROMPT.format(description=description)

    # 调用视觉模型
    return _call_vision_model(config, system_prompt, user_prompt, [image_base64], report=report)


def multi_image_assert(
    description: str,
    current_image_path: str,
    prev_image_path: str,
    config: AppConfig | None = None,
    report: ReporterAbs | None = None,
) -> tuple[bool, str]:
    """
    双图对比验证 - 验证两张图片的变化是否符合预期

    Args:
        description: 验证描述
        current_image_path: 当前图片路径
        prev_image_path: 之前图片路径
        config: 应用配置（可选）
        report: 报告器（可选，用于上报模型 token 消耗）

    Returns:
        (是否通过, 验证摘要) 元组
    """
    logger.info(f"[multi_image_assert] 开始验证: {description}")
    logger.info(f"[multi_image_assert] 当前图片: {current_image_path}")
    logger.info(f"[multi_image_assert] 之前图片: {prev_image_path}")

    # 加载图片
    current_image = _load_image_base64(current_image_path)
    prev_image = _load_image_base64(prev_image_path)

    if not current_image:
        return False, f"无法加载当前图片: {current_image_path}"
    if not prev_image:
        return False, f"无法加载之前图片: {prev_image_path}"

    # 如果没有传入配置，使用全局配置
    if config is None:
        from AutoTest.common.config import config_manager

        config = config_manager.get_effective_config()

    # 构建提示词
    system_prompt = load_prompt_by_key("verifier_multi_image", category="verify")
    user_prompt = MULTI_IMAGE_USER_PROMPT.format(description=description)

    # 调用视觉模型（先传当前图片，再传之前图片）
    return _call_vision_model(config, system_prompt, user_prompt, [current_image, prev_image], report=report)


def cross_step_image_assert(
    description: str,
    current_image_path: str,
    cross_step_image_path: str,
    cross_step_scene_name: str,
    config: AppConfig | None = None,
    report: ReporterAbs | None = None,
) -> tuple[bool, str]:
    """
    跨步骤验证 - 验证跨步骤/跨场景的图片对比

    Args:
        description: 验证描述
        current_image_path: 当前图片路径
        cross_step_image_path: 跨步骤图片路径
        cross_step_scene_name: 跨步骤场景名称
        config: 应用配置（可选）
        report: 报告器（可选，用于上报模型 token 消耗）

    Returns:
        (是否通过, 验证摘要) 元组
    """
    logger.info(f"[cross_step_image_assert] 开始验证: {description}")
    logger.info(f"[cross_step_image_assert] 当前图片: {current_image_path}")
    logger.info(f"[cross_step_image_assert] 跨步骤图片: {cross_step_image_path}")
    logger.info(f"[cross_step_image_assert] 场景名称: {cross_step_scene_name}")

    # 加载图片
    current_image = _load_image_base64(current_image_path)
    cross_step_image = _load_image_base64(cross_step_image_path)

    if not current_image:
        return False, f"无法加载当前图片: {current_image_path}"
    if not cross_step_image:
        return False, f"无法加载跨步骤图片: {cross_step_image_path}"

    # 如果没有传入配置，使用全局配置
    if config is None:
        from AutoTest.common.config import config_manager

        config = config_manager.get_effective_config()

    # 构建提示词
    system_prompt = load_prompt_by_key("verifier_cross_step", category="verify")
    user_prompt = load_prompt_by_key(
        "cross_step_user", category="verify", description=description, scene_name=cross_step_scene_name
    )

    # 调用视觉模型
    return _call_vision_model(config, system_prompt, user_prompt, [current_image, cross_step_image], report=report)


def refer_image_assert(
    description: str,
    current_image_path: str,
    refer_image_path: str,
    config: AppConfig | None = None,
    report: ReporterAbs | None = None,
) -> tuple[bool, str]:
    """
    参考图片验证 - 验证当前图片与参考图片的一致性

    Args:
        description: 验证描述
        current_image_path: 当前图片路径
        refer_image_path: 参考图片路径
        config: 应用配置（可选）
        report: 报告器（可选，用于上报模型 token 消耗）

    Returns:
        (是否通过, 验证摘要) 元组
    """
    logger.info(f"[refer_image_assert] 开始验证: {description}")
    logger.info(f"[refer_image_assert] 当前图片: {current_image_path}")
    logger.info(f"[refer_image_assert] 参考图片: {refer_image_path}")

    # 加载图片
    current_image = _load_image_base64(current_image_path)
    refer_image = _load_image_base64(refer_image_path)

    if not current_image:
        return False, f"无法加载当前图片: {current_image_path}"
    if not refer_image:
        return False, f"无法加载参考图片: {refer_image_path}"

    # 如果没有传入配置，使用全局配置
    if config is None:
        from AutoTest.common.config import config_manager

        config = config_manager.get_effective_config()

    # 构建提示词
    system_prompt = load_prompt_by_key("verifier_refer_image", category="verify")
    user_prompt = REFER_IMAGE_USER_PROMPT.format(description=description)

    # 调用视觉模型
    return _call_vision_model(config, system_prompt, user_prompt, [current_image, refer_image], report=report)


def _load_dom_observation_text(dom_path: str) -> str:
    """读取布局 JSON 文件并压缩为喂模型的紧凑文本；不可用返回空字符串。"""
    try:
        path = Path(dom_path)
        if not path.exists():
            logger.error(f"DOM布局文件不存在: {dom_path}")
            return ""
        layout_data = path.read_text(encoding="utf-8")
    except Exception as e:
        logger.error(f"读取DOM布局文件失败: {dom_path}, 错误: {e}")
        return ""
    obs = build_observation(layout_data)
    if not obs.available or obs.node_count < 1:
        logger.warning(f"DOM布局不可用或无节点: {dom_path}")
        return ""
    return obs.text


def dom_assert(
    description: str,
    dom_paths: list[str],
    config: AppConfig | None = None,
    report: ReporterAbs | None = None,
) -> tuple[bool, str]:
    """
    DOM 布局验证 - 黑屏步骤的降级验证方式（纯文本，不依赖截图）

    Args:
        description: 验证描述
        dom_paths: DOM 布局 JSON 文件路径列表（按时间顺序，最后一项为最新状态；
            多个路径时保留前后对比语义）
        config: 应用配置（可选）
        report: 报告器（可选，用于上报模型 token 消耗）

    Returns:
        (是否通过, 验证摘要) 元组
    """
    logger.info(f"[dom_assert] 开始验证: {description}")
    logger.info(f"[dom_assert] DOM布局文件: {dom_paths}")

    sections = []
    for i, dom_path in enumerate(dom_paths, start=1):
        text = _load_dom_observation_text(dom_path)
        if text:
            sections.append(f"**布局{i}**\n{text}")

    if not sections:
        return False, f"黑屏步骤无可用DOM布局，无法验证: {description}"

    # 如果没有传入配置，使用全局配置
    if config is None:
        from AutoTest.common.config import config_manager

        config = config_manager.get_effective_config()

    system_prompt = load_prompt_by_key("verifier_dom", category="verify")
    user_prompt = DOM_USER_PROMPT.format(dom_sections="\n\n".join(sections), description=description)

    return _call_vision_model(config, system_prompt, user_prompt, [], report=report)


__all__ = [
    "one_image_assert",
    "multi_image_assert",
    "cross_step_image_assert",
    "refer_image_assert",
    "dom_assert",
]
