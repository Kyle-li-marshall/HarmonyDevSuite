"""黑屏预检：base64 截图 → 全屏黑屏判定。

供 planner 决策钩子与执行感知编排共用：判定命中时跳过视觉 LLM 调用，
直接走 DOM 感知（纯黑截图对视觉模型无信息量）。
"""

import base64
from io import BytesIO

import numpy as np
from PIL import Image

from AutoTest.common.logger import logger
from AutoTest.execution.perception.blackscreen import BlackScreenDetector

# 检测器无状态（仅持配置），模块级单例避免每步重建
_DETECTOR = BlackScreenDetector()


def is_full_black_screen(base64_data: str | None) -> bool:
    """判断 base64 编码截图是否为全屏黑屏。

    任何解码/检测异常均返回 False（fail-open：预检故障不阻断视觉路径）。
    """
    if not base64_data:
        return False
    try:
        img = Image.open(BytesIO(base64.b64decode(base64_data))).convert("RGB")
        rgb = np.asarray(img, dtype=np.uint8)
        return _DETECTOR.detect(rgb).is_full_black
    except Exception as e:  # noqa: BLE001 - 预检失败按非黑屏处理，回退视觉
        logger.warning(f"[ScreenAnalyzer] black screen precheck failed: {e}")
        return False
