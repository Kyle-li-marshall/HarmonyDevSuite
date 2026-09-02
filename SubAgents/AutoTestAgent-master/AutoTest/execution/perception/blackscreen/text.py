"""文本行检测（边缘轮廓法）。

移植自 C++ TextLineDetector::hasTextLines，用于把含真实文字的黑底页面
从全屏黑屏判定中排除。
"""

import numpy as np

# ===== 常量（对齐 C++ TextLineDetector::OptimizedParams）=====

GRAY_THRESHOLD_SQ = 64  # 灰度差平方阈值（8^2）
EDGE_THRESHOLD_BASE = 1  # 行边缘数阈值下限
EDGE_THRESHOLD_DIVISOR = 100  # 行边缘数阈值 = 图像宽度 / 100
MIN_CONSECUTIVE_LINES = 1  # 构成一个文本块所需的最少连续边缘行
MAX_SAMPLE_ROWS = 80  # 最大采样行数
MAX_SAMPLE_COLS = 150  # 最大采样列数


def has_text_lines(
    rgb: np.ndarray,
    *,
    min_text_blocks: int = 10,
    min_avg_edges: int = 5,
    min_text_row_ratio_percent: int = 20,
) -> bool:
    """检测整图是否存在文本行。

    判定条件：(文本块数 >= min_text_blocks 或 文本行比例 > min_text_row_ratio_percent)
    且 平均边缘数 >= min_avg_edges。
    """
    height, width = rgb.shape[:2]
    if width <= 0 or height <= 0:
        return False

    sample_rows = min(MAX_SAMPLE_ROWS, height)
    sample_cols = min(MAX_SAMPLE_COLS, width)
    row_step = max(1, height // max(1, sample_rows))
    col_step = max(1, width // max(1, sample_cols))
    sample_rows = max(1, sample_rows)

    if sample_rows <= 5:
        return False

    # 逐采样行统计灰度跳变数（相邻采样点灰度差平方 > 64 记一次边缘）
    profile: list[int] = []
    for y in range(0, height, row_step):
        row = rgb[y, ::col_step]
        grays = row.astype(np.int32).sum(axis=-1) // 3
        if grays.size < 2:
            profile.append(0)
            continue
        diffs = grays[1:] - grays[:-1]
        profile.append(int((diffs * diffs > GRAY_THRESHOLD_SQ).sum()))
    if not profile:
        return False

    threshold = max(EDGE_THRESHOLD_BASE, width // EDGE_THRESHOLD_DIVISOR)

    text_lines = 0
    total_text_rows = 0
    in_text_region = False
    consecutive_text_lines = 0

    for edges in profile:
        has_edges = edges > threshold
        if has_edges:
            total_text_rows += 1
            if in_text_region:
                consecutive_text_lines += 1
            else:
                in_text_region = True
                consecutive_text_lines = 1
        else:
            if in_text_region and consecutive_text_lines >= MIN_CONSECUTIVE_LINES:
                text_lines += 1
            in_text_region = False
            consecutive_text_lines = 0

    if in_text_region and consecutive_text_lines >= MIN_CONSECUTIVE_LINES:
        text_lines += 1

    n = len(profile)
    text_row_ratio_percent = total_text_rows * 100 // n
    avg_edges = sum(profile) // n

    has_enough_text_features = text_lines >= min_text_blocks or text_row_ratio_percent > min_text_row_ratio_percent
    has_enough_edge_density = avg_edges >= min_avg_edges
    return has_enough_text_features and has_enough_edge_density
