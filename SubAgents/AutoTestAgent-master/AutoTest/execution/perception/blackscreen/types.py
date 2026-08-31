"""全屏黑屏检测库的数据类型与配置。

阈值语义对齐 C++ 实现（BlankScreenDetector 预检查的全屏黑屏分支）。
"""

from dataclasses import dataclass

MAX_PIXELS = 100_000_000  # 输入图像最大像素数


@dataclass
class DetectionResult:
    """全屏黑屏检测结果。"""

    is_full_black: bool  # 是否判定为全屏黑屏
    black_ratio: float  # 采样点中纯黑像素比例（0~1）
    summary: str  # 判定说明


@dataclass
class BlackScreenConfig:
    """检测配置（默认值对齐 C++ DetectionConfig / TextLineDetector 常量）。"""

    black_max: int = 8  # 黑色像素最大通道值
    sample_step: int = 16  # 采样步长
    detection_ratio: float = 0.90  # 全屏黑屏判定阈值
    gradient_threshold: float = 30.0  # 颜色梯度阈值（内容丰富守卫）
    min_text_blocks: int = 10  # 最小文本块数量
    min_avg_edges: int = 5  # 最小平均边缘数
    min_text_row_ratio_percent: int = 20  # 最小文本行比例 (%)
