"""visual_segmenter.py — 截图视觉覆盖度计算模块。

不独立做图块分割（纯图像处理难以把 UI 视觉元素切干净：白色字漏切、
单字被切碎都是通病）。改为用布局树节点 bbox 作为先验，在截图上验证
"这个 bbox 区域有没有像素"，计算覆盖度。

覆盖度 = bbox 内非背景像素数 / bbox 面积。
- 覆盖度 ≈ 0 → 该布局树节点是透明容器（纯布局，不渲染像素）
- 覆盖度 > 0.5 → 该节点是视觉叶子（直接渲染了像素）
- 0.1-0.5 → 视觉容器（有背景但内容由子节点渲染）

背景判定：不固定阈值，用 bbox 四角像素的中位数作为局部背景色，
再算 bbox 内与背景色差异 > 容差的像素比例。这样能适应白底白字
（白字边缘有灰度梯度，与纯白背景有差异）和深底白字。

主要函数：
  compute_coverage(screenshot_path, bbox) -> float
  compute_coverage_batch(screenshot_path, bboxes) -> list[float]
"""

import numpy as np
from PIL import Image


# ============================================================
# 常量
# ============================================================
# 下采样最大宽度（加速覆盖度计算）
SEGMENT_MAX_WIDTH = 480

# 与背景色的灰度差异阈值（> 此值视为非背景像素，即"有内容"）
BG_DIFF_THRESHOLD = 15

# 四角采样范围（像素，用于取背景色）
CORNER_SAMPLE_SIZE = 3


# ============================================================
# 图片预处理
# ============================================================
def _load_rgb(path: str) -> Image.Image:
    """加载图片并转为 RGB 模式（处理 EXIF 旋转和透明通道）。"""
    from PIL import ImageOps

    image = Image.open(path)
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA"):
        background = Image.new("RGB", image.size, "white")
        background.paste(image, mask=image.getchannel("A"))
        return background
    return image.convert("RGB")


def _resize_to_width(image: Image.Image, width: int) -> tuple[Image.Image, float]:
    """等比缩放图片到指定宽度，返回缩放后图片和缩放比。"""
    if image.width == width:
        return image.copy(), 1.0
    height = max(1, round(image.height * width / image.width))
    return image.resize((width, height), Image.Resampling.LANCZOS), width / image.width


# ============================================================
# 覆盖度计算
# ============================================================
def _to_gray(rgb: np.ndarray) -> np.ndarray:
    """RGB 数组转灰度（float32）。"""
    return (
        rgb[:, :, 0].astype(np.float32) * 0.299
        + rgb[:, :, 1].astype(np.float32) * 0.587
        + rgb[:, :, 2].astype(np.float32) * 0.114
    )


def _sample_background_color(gray: np.ndarray, x1: int, y1: int, x2: int, y2: int) -> float:
    """从 bbox 四角采样背景色（灰度值）。

    取四角各 CORNER_SAMPLE_SIZE×CORNER_SAMPLE_SIZE 像素的中位数作为背景色。
    四角通常落在元素之间的空白处，能代表局部背景。
    """
    samples = []
    s = CORNER_SAMPLE_SIZE
    corners = [
        (x1, y1),                       # 左上
        (max(x2 - s, x1), y1),          # 右上
        (x1, max(y2 - s, y1)),          # 左下
        (max(x2 - s, x1), max(y2 - s, y1)),  # 右下
    ]
    h, w = gray.shape
    for cx, cy in corners:
        cx = max(0, min(cx, w - 1))
        cy = max(0, min(cy, h - 1))
        patch = gray[
            max(0, cy): min(cy + s, h),
            max(0, cx): min(cx + s, w),
        ]
        if patch.size > 0:
            samples.extend(patch.flatten())
    if not samples:
        return 255.0  # 默认白色背景
    return float(np.median(samples))


def _compute_coverage_for_bbox(
    gray: np.ndarray, bg_color: float, x1: int, y1: int, x2: int, y2: int
) -> float:
    """计算单个 bbox 在灰度图上的覆盖度。

    覆盖度 = bbox 内与背景色差异 > BG_DIFF_THRESHOLD 的像素比例。
    """
    h, w = gray.shape
    # 裁剪到图片范围内
    x1 = max(0, min(x1, w))
    x2 = max(0, min(x2, w))
    y1 = max(0, min(y1, h))
    y2 = max(0, min(y2, h))
    if x2 <= x1 or y2 <= y1:
        return 0.0
    region = gray[y1:y2, x1:x2]
    if region.size == 0:
        return 0.0
    # 与背景色的灰度差异
    diff = np.abs(region - bg_color)
    fg_count = np.sum(diff > BG_DIFF_THRESHOLD)
    return float(fg_count) / region.size


def compute_coverage(screenshot_path: str, bbox: tuple[float, float, float, float]) -> float:
    """计算一个 bbox 在截图上的像素覆盖度。

    Args:
        screenshot_path: 截图文件路径
        bbox: (x1, y1, x2, y2) 截图像素坐标

    Returns:
        覆盖度 0.0-1.0。0.0 表示该区域无内容（透明容器），
        1.0 表示该区域全部有内容。
    """
    img = _load_rgb(screenshot_path)
    small, scale = _resize_to_width(img, SEGMENT_MAX_WIDTH)
    gray = _to_gray(np.array(small))
    # bbox 坐标转到下采样坐标系
    x1 = int(bbox[0] * scale)
    y1 = int(bbox[1] * scale)
    x2 = int(bbox[2] * scale)
    y2 = int(bbox[3] * scale)
    bg = _sample_background_color(gray, x1, y1, x2, y2)
    return _compute_coverage_for_bbox(gray, bg, x1, y1, x2, y2)


def compute_coverage_batch(
    screenshot_path: str, bboxes: list[tuple[float, float, float, float]]
) -> list[float]:
    """批量计算多个 bbox 的覆盖度（共享图片加载和灰度化，高效）。

    Args:
        screenshot_path: 截图文件路径
        bboxes: [(x1, y1, x2, y2), ...] 截图像素坐标列表

    Returns:
        覆盖度列表，与 bboxes 一一对应
    """
    img = _load_rgb(screenshot_path)
    small, scale = _resize_to_width(img, SEGMENT_MAX_WIDTH)
    gray = _to_gray(np.array(small))
    results = []
    for bbox in bboxes:
        x1 = int(bbox[0] * scale)
        y1 = int(bbox[1] * scale)
        x2 = int(bbox[2] * scale)
        y2 = int(bbox[3] * scale)
        bg = _sample_background_color(gray, x1, y1, x2, y2)
        results.append(_compute_coverage_for_bbox(gray, bg, x1, y1, x2, y2))
    return results


# ============================================================
# 节点角色判定（类型感知 + 覆盖度）
# ============================================================
# 叶子类型：像素稀疏（文字笔画、图标线条），覆盖度阈值低
LEAF_TYPES = frozenset({
    "Text", "Span", "RichText", "RichEditor",  # 文本类
    "TextArea", "TextInput", "TextField",  # 交互文本类（placeholder 视觉上等同文本）
    "Image", "Icon",  # 图标图片类
    "Shape", "Path", "Divider",  # 形状类
    "RECTANGLE", "ELLIPSE", "VECTOR", "LINE", "STAR", "REGULAR_POLYGON",
    "BOOLEAN_OPERATION",
})
# 交互文本类型：透明背景，coverage 只来自 placeholder 文字像素，阈值更低
INTERACTIVE_TEXT_TYPES = frozenset({"TextArea", "TextInput", "TextField"})
INTERACTIVE_TEXT_MIN_COVERAGE = 0.005
# 容器类型：可能有背景色，覆盖度高才算视觉容器
CONTAINER_TYPES = frozenset({
    "div", "root", "FRAME", "COMPONENT", "GROUP", "SECTION",
    "Row", "Column", "Flex", "Stack", "RelativeContainer",
    "Grid", "List", "Scroll", "Tabs", "Swiper",
})

# 叶子类型的最低覆盖度阈值（低于此值视为噪音/空白叶子，丢弃）
LEAF_MIN_COVERAGE = 0.02
# 容器类型：覆盖度 >= 此值判 visual_container，否则判 transparent
CONTAINER_VISUAL_THRESHOLD = 0.15
# 容器边界模糊区：覆盖度在此区间内时，用绝对面积兜底（避免阈值边界跳动）
CONTAINER_AMBIGUOUS_LO, CONTAINER_AMBIGUOUS_HI = 0.10, 0.25
# 绝对面积兜底阈值（下采样坐标系，像素数）：
# 边界模糊区内，若内容绝对面积 >= 此值，判 visual_container
CONTAINER_MIN_ABS_AREA = 300


def classify_node_role(
    node_type: str,
    coverage: float,
    has_children: bool,
    bbox: tuple[float, float, float, float] | None = None,
) -> str:
    """根据节点类型 + 覆盖度 + 是否有子节点 + bbox，判定节点的视觉角色。

    返回值：
      "visual_leaf"        — 视觉叶子，直接渲染像素（文字/图标/图片/形状）
      "visual_container"  — 视觉容器，有背景/边框的卡片区块
      "transparent"       — 透明布局容器，不渲染像素（纯布局包装）
      "noise"             — 噪音，覆盖度过低的叶子（空白图标/隐藏元素）

    判定逻辑（类型感知 + 边界兜底）：
      - 叶子类型（Text/Image/Icon/Shape）：
          覆盖度 >= LEAF_MIN_COVERAGE → visual_leaf
          否则 → noise（丢弃）
      - 容器类型（div/Row/Column/Frame）：
          覆盖度 >= CONTAINER_VISUAL_THRESHOLD → visual_container
          覆盖度在 [0.10, 0.25) 边界模糊区：
              内容绝对面积 >= CONTAINER_MIN_ABS_AREA → visual_container
              否则 → transparent
          覆盖度 < 0.10 → transparent
      - 其他类型：按是否有子节点回退
    """
    if node_type in LEAF_TYPES:
        # 交互文本类型（TextArea/TextInput）：透明背景，coverage 只来自 placeholder 像素，阈值更低
        if node_type in INTERACTIVE_TEXT_TYPES:
            return "visual_leaf" if coverage >= INTERACTIVE_TEXT_MIN_COVERAGE else "noise"
        return "visual_leaf" if coverage >= LEAF_MIN_COVERAGE else "noise"
    if node_type in CONTAINER_TYPES:
        if coverage >= CONTAINER_VISUAL_THRESHOLD:
            return "visual_container"
        # 边界模糊区：用绝对面积兜底
        if CONTAINER_AMBIGUOUS_LO <= coverage < CONTAINER_AMBIGUOUS_HI and bbox:
            # 内容绝对面积 = bbox 面积 × 覆盖度（用下采样后的面积近似）
            # 注意 coverage 是在下采样图上算的，bbox 是原坐标系，需统一
            # 这里用 bbox 的原始面积 × 覆盖度，量级足够区分
            x1, y1, x2, y2 = bbox
            abs_area = (x2 - x1) * (y2 - y1) * coverage
            if abs_area >= CONTAINER_MIN_ABS_AREA:
                return "visual_container"
        return "transparent"
    # 未知类型：按是否有子节点回退
    if has_children:
        if coverage >= CONTAINER_VISUAL_THRESHOLD:
            return "visual_container"
        if CONTAINER_AMBIGUOUS_LO <= coverage < CONTAINER_AMBIGUOUS_HI and bbox:
            x1, y1, x2, y2 = bbox
            abs_area = (x2 - x1) * (y2 - y1) * coverage
            if abs_area >= CONTAINER_MIN_ABS_AREA:
                return "visual_container"
        return "transparent"
    return "visual_leaf" if coverage >= LEAF_MIN_COVERAGE else "noise"


def debug_visualize_coverage(
    screenshot_path: str,
    bboxes: list[tuple[float, float, float, float]],
    coverages: list[float],
    out_path: str,
    node_types: list[str] | None = None,
    has_children: list[bool] | None = None,
    root_size: tuple[float, float] | None = None,
) -> None:
    """调试用：在截图上画 bbox 边框，按角色上色，保存到 out_path。

    颜色编码：
      红色 = visual_leaf（视觉叶子：文字/图标/图片/形状）
      黄色 = visual_container（视觉容器：有背景的卡片区块）
      绿色 = transparent（透明布局容器：纯布局包装）
      灰色 = noise（噪音：覆盖度过低的叶子）

    root_size 为根节点在布局树坐标系下的 (width, height)。当截图分辨率与
    布局树坐标系不一致时（典型：Figma 截图为 2x，布局树为 1x），需传入
    root_size 以把 bbox 从布局树坐标缩放到截图像素坐标，否则所有框会
    聚集在左上角。若 bbox 已是截图像素坐标（如鸿蒙 bounds），传 None 跳过缩放。
    """
    from pathlib import Path

    from PIL import ImageDraw

    img = _load_rgb(screenshot_path)
    draw = ImageDraw.Draw(img)
    w, h = img.size
    # 根据图宽动态计算线宽，图越大线越粗（1080px → 约6px）
    lw = max(4, w // 120)
    if node_types is None:
        node_types = [""] * len(bboxes)
    if has_children is None:
        has_children = [False] * len(bboxes)
    # 布局树坐标 → 截图像素坐标的缩放因子（两者分辨率不一致时必需）
    scale_x = scale_y = 1.0
    if root_size and root_size[0] > 0 and root_size[1] > 0:
        scale_x = w / root_size[0]
        scale_y = h / root_size[1]
    for bbox, cov, nt, hc in zip(bboxes, coverages, node_types, has_children):
        x1, y1, x2, y2 = bbox
        if scale_x != 1.0 or scale_y != 1.0:
            x1 *= scale_x
            x2 *= scale_x
            y1 *= scale_y
            y2 *= scale_y
        role = classify_node_role(nt, cov, hc, bbox)
        color = {
            "visual_leaf": (255, 0, 0),        # 红
            "visual_container": (255, 200, 0),  # 黄
            "transparent": (0, 200, 0),         # 绿
            "noise": (128, 128, 128),          # 灰
        }[role]
        draw.rectangle([x1, y1, x2, y2], outline=color, width=lw)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    print(f"覆盖度可视化已保存: {out_path}（共 {len(bboxes)} 个 bbox）")
