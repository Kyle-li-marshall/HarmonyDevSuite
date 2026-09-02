"""全屏黑屏检测器（规则算法）。

移植自 C++ BlankScreenDetector 预检查的全屏黑屏分支，流程：
step=16 采样 → 颜色梯度守卫（内容丰富则非黑屏）
  → 纯黑像素比例 >= 0.90 → 文本行排除 → 全屏黑屏判定。
"""

import numpy as np

from AutoTest.execution.perception.blackscreen.text import has_text_lines
from AutoTest.execution.perception.blackscreen.types import MAX_PIXELS, BlackScreenConfig, DetectionResult


class BlackScreenDetector:
    """全屏黑屏检测器。

    用法::

        detector = BlackScreenDetector()
        result = detector.detect(image)  # image: (H, W, 3) RGB 或 (H, W, 4) RGBA, uint8
        result.is_full_black
    """

    def __init__(self, config: BlackScreenConfig | None = None):
        self._config = config if config is not None else BlackScreenConfig()

    def detect(self, image: np.ndarray) -> DetectionResult:
        """对一张图像执行全屏黑屏检测。

        Args:
            image: numpy uint8 数组，形状 (H, W, 3) RGB 或 (H, W, 4) RGBA
                （alpha 通道不参与判定）。

        Raises:
            ValueError: 输入不合法时抛出。
        """
        cfg = self._config
        rgb = self._validate_input(image, cfg)

        height, width = rgb.shape[:2]
        step = cfg.sample_step

        samples = rgb[::step, ::step].astype(np.int32)
        n_rows, n_cols = samples.shape[:2]
        total_samples = n_rows * n_cols

        r, g, b = samples[..., 0], samples[..., 1], samples[..., 2]
        black_mask = (r <= cfg.black_max) & (g <= cfg.black_max) & (b <= cfg.black_max)
        black_ratio = float(black_mask.sum()) / total_samples

        # 平均梯度：采样网格内部点（x+step<width 且 y+step<height）的
        # sqrt(右邻颜色距离^2 + 下邻颜色距离^2) 均值
        avg_gradient = 0.0
        if n_rows > 1 and n_cols > 1:
            dx = samples[:-1, 1:] - samples[:-1, :-1]
            dy = samples[1:, :-1] - samples[:-1, :-1]
            gradient = np.sqrt((dx * dx).sum(axis=-1) + (dy * dy).sum(axis=-1))
            avg_gradient = float(gradient.mean())

        # 内容丰富守卫：高梯度说明画面有丰富内容，不是黑屏
        if avg_gradient > cfg.gradient_threshold:
            return DetectionResult(
                is_full_black=False,
                black_ratio=black_ratio,
                summary="Screen has varied content (high gradient)",
            )

        if black_ratio >= cfg.detection_ratio:
            # 文本排除：黑底上有可读文字（如错误提示页）不算黑屏
            if has_text_lines(
                rgb,
                min_text_blocks=cfg.min_text_blocks,
                min_avg_edges=cfg.min_avg_edges,
                min_text_row_ratio_percent=cfg.min_text_row_ratio_percent,
            ):
                return DetectionResult(
                    is_full_black=False,
                    black_ratio=black_ratio,
                    summary="Text content detected",
                )
            return DetectionResult(
                is_full_black=True,
                black_ratio=black_ratio,
                summary="Full black screen detected",
            )

        return DetectionResult(
            is_full_black=False,
            black_ratio=black_ratio,
            summary=f"Black pixel ratio {int(black_ratio * 100)}% below detection threshold",
        )

    def _validate_input(self, image: np.ndarray, cfg: BlackScreenConfig) -> np.ndarray:
        if image is None:
            raise ValueError("image is None")
        if not isinstance(image, np.ndarray):
            raise ValueError("image must be a numpy.ndarray")
        if image.ndim != 3:
            raise ValueError("image must be a 3-dimensional array of shape (H, W, C)")
        height, width, channels = image.shape
        if height <= 0 or width <= 0:
            raise ValueError("image width and height must be positive")
        if channels not in (3, 4):
            raise ValueError("image must have 3 (RGB) or 4 (RGBA) channels")
        if image.dtype != np.uint8:
            raise ValueError("image dtype must be uint8")
        if height * width > MAX_PIXELS:
            raise ValueError("image too large")
        if cfg.sample_step <= 0:
            raise ValueError("config sample_step must be positive")
        return image[:, :, :3]


def detect_from_file(path, config: BlackScreenConfig | None = None) -> DetectionResult:
    """从图片文件加载并检测（需要 Pillow）。"""
    try:
        from PIL import Image
    except ImportError as exc:
        raise ImportError("detect_from_file requires Pillow: pip install Pillow") from exc

    with Image.open(path) as img:
        rgb = np.asarray(img.convert("RGB"), dtype=np.uint8)
    return BlackScreenDetector(config).detect(rgb)
