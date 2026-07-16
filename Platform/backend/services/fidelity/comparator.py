"""comparator.py — 对比流程编排模块。

将数据提取、归一化、匹配、评分等步骤串联为完整对比流程，
产出单页对比结果 dict，供报告模块使用。

主要函数：
  compare       — 单次对比（指定 Figma/鸿蒙 JSON 路径 + 提取函数）
  process_pair  — 执行三路对比（去噪 / 原始 / 叶子）
"""

import json
from pathlib import Path

from PIL import Image

from .constants import (
    WEIGHTS, LEAF_WEIGHTS, HARMONY_CONTAINER_TYPES,
)
from .extractor import extract_figma, extract_figma_raw, extract_harmony
from .normalizer import normalize, align_by_text_anchors
from .matcher import match_nodes
from .scorer import (
    dim_position_size, dim_text, dim_style,
    dim_structure, dim_type_distribution, dim_node_count, grade,
)


def _normalize_image(img_path, root, std_w, std_h, out_path):
    """按坐标归一化的相同逻辑裁剪并缩放图片。

    坐标归一化: nx = (x - root_x) / root_w, ny = (y - root_y) / root_h
    图片归一化: 裁剪到根节点区域 (root_x, root_y, root_x+root_w, root_y+root_h)，
                再缩放到 (std_w, std_h)，使归一化坐标 [0,1] 对应图片像素位置。

    如果根节点原点超出图片范围（如 Figma 截图已是帧区域），则直接缩放整张图片。
    """
    img_path = Path(img_path)
    if not img_path.exists():
        return None
    img = Image.open(img_path).convert("RGB")
    rx = root["x"] or 0
    ry = root["y"] or 0
    rw = root["w"] or 1
    rh = root["h"] or 1
    # 尝试裁剪到根节点区域
    cx1, cy1 = int(rx), int(ry)
    cx2, cy2 = int(rx + rw), int(ry + rh)
    # 仅当根节点区域完全在图片范围内时才裁剪（避免负坐标或超出范围的错误裁剪）
    if cx1 >= 0 and cy1 >= 0 and cx2 <= img.width and cy2 <= img.height:
        if cx2 > cx1 and cy2 > cy1:
            img = img.crop((cx1, cy1, cx2, cy2))
    # 缩放到标准尺寸（与 Figma 根节点尺寸一致）
    img = img.resize((int(std_w), int(std_h)), Image.Resampling.LANCZOS)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    return str(out_path)


def compare(fpath, hpath, extract_fn, pair_id="1", leaf_only=False,
            figma_img=None, harmony_img=None, out_dir=None):
    """执行一次 Figma × 鸿蒙对比，返回结果 dict。

    Args:
        fpath: Figma JSON 文件路径
        hpath: 鸿蒙 JSON 文件路径
        extract_fn: 节点提取函数（extract_figma / extract_figma_raw）
        pair_id: 页面编号/标识（用于命名输出文件）
        leaf_only: 是否仅对比叶子节点
        figma_img: Figma 截图文件路径（显式指定）
        harmony_img: 鸿蒙截图文件路径（显式指定）
        out_dir: 输出目录

    Returns:
        包含所有对比数据的 dict（dims, total, grade, pairs 等）
    """
    out_dir = Path(out_dir) if out_dir else Path(".")
    # ---- 1. 读取 JSON 并提取节点 ----
    with open(fpath, encoding="utf-8") as f:
        froot = json.load(f)
    with open(hpath, encoding="utf-8") as f:
        hroot = json.load(f)
    fnodes = extract_fn(froot)
    hnodes = extract_harmony(hroot)

    # ---- 2. 计算尺度比与宽高比误差 ----
    froot_node = fnodes[0]
    hroot_node = hnodes[0]
    rw_f = froot_node["w"] or 1
    rh_f = froot_node["h"] or 1
    rw_h = hroot_node["w"] or 1
    rh_h = hroot_node["h"] or 1
    sx = rw_h / rw_f   # 宽度尺度比（px→px）
    sy = rh_h / rh_f   # 高度尺度比
    aspect_err = abs(sx - sy) / max(sx, sy)

    # ---- 2.5 计算屏幕密度（px/vp）----
    # 鸿蒙 bounds 为 px，fontSize 为 fp(=vp)，需用密度换算
    density = 1.0
    for n in hnodes:
        wvp = n.get("width_vp")
        if wvp and wvp > 0 and n.get("w") and n["w"] > 0:
            density = n["w"] / wvp
            break

    # ---- 3. 坐标归一化 ----
    normalize(fnodes, froot_node)
    normalize(hnodes, hroot_node)
    # 保存对齐前的归一化坐标（ox/oy/ow/oh = original）
    for n in fnodes + hnodes:
        n["ox"] = n["nx"]
        n["oy"] = n["ny"]
        n["ow"] = n["nw"]
        n["oh"] = n["nh"]

    # ---- 3.5 图片归一化 ----
    vis_dir = out_dir / "visual"
    figma_norm_path = None
    harmony_norm_path = None
    if figma_img:
        figma_norm_path = _normalize_image(
            figma_img, froot_node, rw_f, rh_f,
            vis_dir / "figma_normalized.png",
        )
    if harmony_img:
        harmony_norm_path = _normalize_image(
            harmony_img, hroot_node, rw_f, rh_f,
            vis_dir / "harmony_normalized.png",
        )

    # ---- 4. 文本锚点对齐 ----
    dx, dy, n_anchor = align_by_text_anchors(fnodes, hnodes)

    # 获取鸿蒙页面名称
    hname = hnodes[1]["page_path"] if len(hnodes) > 1 and hnodes[1].get("page_path") else f"鸿蒙_{pair_id}"

    # ---- 5. 叶子模式过滤 ----
    if leaf_only:
        # Figma 侧：无子节点 + 深度 ≥ 1
        fnodes = [n for n in fnodes if not n["has_children"] and n["depth"] >= 1]
        # 鸿蒙侧：无子节点 + 非容器类型 + 深度 ≥ 1
        hnodes = [n for n in hnodes if not n["has_children"] and n["type"] not in HARMONY_CONTAINER_TYPES and n["depth"] >= 1]

    # ---- 6. 三阶段节点匹配 ----
    leaf_pairs, container_pairs, unf, unh = match_nodes(fnodes, hnodes)
    all_pairs = leaf_pairs + container_pairs

    # ---- 7. 六维度评分 ----
    s1 = dim_position_size(leaf_pairs + container_pairs)
    s2 = dim_text(fnodes, hnodes, leaf_pairs)
    s3 = dim_style(leaf_pairs, container_pairs, sx, density)
    s4 = dim_structure(fnodes, hnodes, leaf_pairs, container_pairs)
    s5 = dim_type_distribution(fnodes, hnodes)
    s6 = dim_node_count(fnodes, hnodes)
    dims = {"S1": s1, "S2": s2, "S3": s3, "S4": s4, "S5": s5, "S6": s6}

    # 加权总分（叶子模式使用叶子权重）
    w = LEAF_WEIGHTS if leaf_only else WEIGHTS
    total = sum(dims[k]["score"] * w[k] for k in w)

    return {
        "N": pair_id, "fname": froot_node["name"], "hname": hname,
        "scale_x": sx, "scale_y": sy, "aspect_err": aspect_err,
        "rw_f": rw_f, "rh_f": rh_f, "rw_h": rw_h, "rh_h": rh_h,
        "align_dx": dx, "align_dy": dy, "n_anchor": n_anchor,
        "leaf_pairs": leaf_pairs, "container_pairs": container_pairs,
        "unf": unf, "unh": unh, "n_pairs": len(all_pairs),
        "fnodes": fnodes, "hnodes": hnodes,
        "dims": dims, "total": total, "grade": grade(total), "weights": w,
        "figma_norm_img": figma_norm_path,
        "harmony_norm_img": harmony_norm_path,
    }


def process_pair(figma_cleaned_json, figma_raw_json, harmony_cleaned_json, harmony_raw_json,
                figma_img=None, harmony_img=None, out_dir=None, pair_id="1"):
    """执行三路对比（去噪 / 原始 / 叶子）。

    Args:
        figma_cleaned_json: Figma 清洗后布局树 JSON 路径
        figma_raw_json: Figma 原始布局树 JSON 路径
        harmony_cleaned_json: 鸿蒙清洗后布局树 JSON 路径
        harmony_raw_json: 鸿蒙原始/精简布局树 JSON 路径
        figma_img: Figma 截图文件路径
        harmony_img: 鸿蒙截图文件路径
        out_dir: 输出目录
        pair_id: 页面标识（用于命名输出文件）

    Returns:
        (denoised, raw, leaf) 三元组，每个元素为 compare() 的结果 dict
    """
    common_kwargs = dict(
        pair_id=pair_id,
        figma_img=figma_img,
        harmony_img=harmony_img,
        out_dir=out_dir,
    )
    # 去噪对比：使用清洗后的 JSON
    denoised = compare(
        figma_cleaned_json, harmony_cleaned_json,
        extract_figma, **common_kwargs,
    )
    # 原始对比：使用原始 API/采集 JSON
    raw = compare(
        figma_raw_json, harmony_raw_json,
        extract_figma_raw, **common_kwargs,
    )
    # 叶子对比：基于去噪数据，仅对比叶子节点
    leaf = compare(
        figma_cleaned_json, harmony_cleaned_json,
        extract_figma, leaf_only=True, **common_kwargs,
    )
    return denoised, raw, leaf
