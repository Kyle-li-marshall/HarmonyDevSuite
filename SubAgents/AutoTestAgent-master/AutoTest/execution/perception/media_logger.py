"""模型输入媒体标识打印：模型调用前输出本次传入的最新截图/布局树文件名。"""

import os

from AutoTest.common.logger import logger
from AutoTest.common.protocols.device_protocol import Screenshot
from AutoTest.common.protocols.reporter_abs import ReporterAbs


def log_model_input_media(screenshot: Screenshot | None, report_generator: ReporterAbs | None = None) -> None:
    """模型调用前打印本次传入的最新截图与布局树文件名。

    上下文（历史消息）中可能累积多张截图/多份 DOM 观察，这里只打印本次实际
    传入模型的最新一份的文件名；布局树 JSON 与截图在报告层一一配对，经截图
    路径反查文件名。

    Args:
        screenshot: 本次传入模型的最新截图对象；为 None 时打印无截图提示。
        report_generator: 报告生成器，用于反查布局树 JSON 文件名；缺省只打印截图名。
    """
    if screenshot is None:
        logger.info("[ModelInput] No screenshot passed to model")
        return
    # getattr 兜底：部分调用方（如 DomExecutor）的 screenshot 为鸭子类型替身，可能无该属性
    screenshot_path = getattr(screenshot, "screenshot_path", None)
    screenshot_name = os.path.basename(screenshot_path) if screenshot_path else "<unsaved>"
    layout_name = ""
    if report_generator is not None and screenshot_path:
        layout_path = report_generator.get_layout_path(screenshot_path)
        if layout_path:
            layout_name = os.path.basename(layout_path)
    if layout_name:
        logger.info(f"[ModelInput] Screenshot: {screenshot_name} | Layout: {layout_name}")
    else:
        logger.info(f"[ModelInput] Screenshot: {screenshot_name}")
