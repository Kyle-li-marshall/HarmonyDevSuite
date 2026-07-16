"""matcher.py — 三阶段节点匹配模块。

将 Figma 和鸿蒙两端的节点进行配对，匹配策略按优先级串行执行：
  1. 文本精确匹配：两端文本完全一致（去空格小写后），IoU 作为 tiebreaker
  2. 文本模糊匹配：difflib 相似度 ≥ 0.8 的文本配对
  3. 空间 IoU 匹配：无文本节点按位置重叠度（IoU ≥ 0.5）+ 类别配对矩阵配对

阶段1/2 内部使用匈牙利算法做全局最优 1:1 分配，避免逐节点贪心导致次优。
阶段3 按 CAN_PAIR 矩阵分级约束，允许 Icon↔Image 等跨细分配对。

匹配结果分为叶子对（leaf_pairs）和容器对（container_pairs），
以及未匹配的 Figma 节点（unf）和鸿蒙节点（unh）。
"""

import numpy as np
from scipy.optimize import linear_sum_assignment

from .constants import (
    IOU_MATCH, TEXT_FUZZY, DECO_TYPES, CAN_PAIR,
    figma_category, harmony_category,
)
from .utils import norm_text, text_ratio


def iou(a, b):
    """计算两个矩形框的交并比（Intersection over Union）。

    Args:
        a, b: (x, y, w, h) 元组，x/y 为左上角坐标，w/h 为宽高

    Returns:
        IoU 值（0~1），无重叠或零面积时返回 0.0
    """
    ax2, ay2 = a[0] + a[2], a[1] + a[3]
    bx2, by2 = b[0] + b[2], b[1] + b[3]
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    union = a[2] * a[3] + b[2] * b[3] - inter
    return inter / union if union > 0 else 0.0


def rect(n):
    """从节点提取归一化矩形 (nx, ny, nw, nh)。"""
    return (n["nx"], n["ny"], n["nw"], n["nh"])


def hungarian_match(fnodes, hnodes, weight_fn, w_min=0.0):
    """匈牙利全局最优 1:1 匹配。

    构造代价矩阵（cost = 1 - weight），调用 linear_sum_assignment 求最小代价分配。
    低于 w_min 的配对设为最大代价（1.0），并在结果中过滤。

    Args:
        fnodes: Figma 候选节点列表
        hnodes: 鸿蒙候选节点列表
        weight_fn: (fn, hn) -> 权重值（0~1，越大越优）
        w_min: 权重下限，低于此值的配对被过滤（阶段1 设 0.0 表示不过滤）

    Returns:
        [(fn, hn, weight)] 有效配对列表
    """
    if not fnodes or not hnodes:
        return []
    m, n = len(fnodes), len(hnodes)
    cost = np.full((m, n), 1.0)  # 默认最大代价（无效配对）
    for i, fn in enumerate(fnodes):
        for j, hn in enumerate(hnodes):
            w = weight_fn(fn, hn)
            if w >= w_min:
                cost[i, j] = 1.0 - w
    row, col = linear_sum_assignment(cost)
    pairs = []
    for i, j in zip(row, col):
        w = 1.0 - cost[i, j]
        if w >= w_min:
            pairs.append((fnodes[i], hnodes[j], w))
    return pairs


def match_nodes(fnodes, hnodes):
    """三阶段串行匹配 Figma 与鸿蒙节点。

    阶段 1 — 文本精确匹配：
      两端文本归一化后完全一致的节点配对。
      唯一候选直接配对（无 IoU 要求），多候选用匈牙利按 IoU 全局最优分配。
    阶段 2 — 文本模糊匹配：
      剩余未匹配文本节点，权重 w = 0.7·text_ratio + 0.3·iou，下限 w ≥ TEXT_FUZZY。
      匈牙利全局最优分配。
    阶段 3 — 空间 IoU 匹配：
      剩余无文本（或未匹配）节点，按 CAN_PAIR 类别矩阵约束 + IoU ≥ IOU_MATCH 配对。
      按类别分桶，每桶内匈牙利匹配。

    Args:
        fnodes: Figma 节点列表
        hnodes: 鸿蒙节点列表

    Returns:
        (leaf_pairs, container_pairs, unf, unh)
        - leaf_pairs: [(fn, hn, method, iou)] 叶子节点对
        - container_pairs: [(fn, hn, method, iou)] 容器节点对
        - unf: 未匹配的 Figma 节点列表
        - unh: 未匹配的鸿蒙节点列表
    """
    leaf_pairs = []
    container_pairs = []
    used_f, used_h = set(), set()

    # --- 阶段 1：文本精确匹配 ---
    ftexts = [n for n in fnodes if n.get("text") and n["nx"] is not None and n["depth"] >= 1]
    htexts = [n for n in hnodes if n.get("text") and n["nx"] is not None and n["depth"] >= 1]

    # 按归一化文本分组
    f_by_text = {}
    for n in ftexts:
        f_by_text.setdefault(norm_text(n["text"]), []).append(n)
    h_by_text = {}
    for n in htexts:
        h_by_text.setdefault(norm_text(n["text"]), []).append(n)

    for key, flist in f_by_text.items():
        hlist = h_by_text.get(key, [])
        if not hlist:
            continue
        avail_f = [fn for fn in flist if fn["seq"] not in used_f]
        avail_h = [hn for hn in hlist if hn["seq"] not in used_h]
        if not avail_f or not avail_h:
            continue
        # 唯一候选直接配对（无 IoU 要求，位置偏移由 S1 评分反映）
        if len(avail_f) == 1 and len(avail_h) == 1:
            v = iou(rect(avail_f[0]), rect(avail_h[0]))
            leaf_pairs.append((avail_f[0], avail_h[0], "text", v))
            used_f.add(avail_f[0]["seq"])
            used_h.add(avail_h[0]["seq"])
        else:
            # 多候选：匈牙利全局最优分配，无 IoU 下限
            pairs = hungarian_match(
                avail_f, avail_h,
                weight_fn=lambda f, h: iou(rect(f), rect(h)),
                w_min=0.0,
            )
            for fn, hn, v in pairs:
                leaf_pairs.append((fn, hn, "text", v))
                used_f.add(fn["seq"])
                used_h.add(hn["seq"])

    # --- 阶段 2：文本模糊匹配 ---
    # 文本相似度达标即视为候选（IoU 仅作 tiebreaker，不参与下限判断），
    # 避免两端系统性尺寸/位置差异导致长文本误判为不匹配。
    # weight 设计：text_ratio≥TEXT_FUZZY 时 w≥TEXT_FUZZY（保证通过 w_min），
    # IoU 仅在 text_ratio 相近时拉开差距，引导匈牙利选位置更近的对。
    def _fuzzy_weight(f, h):
        tr = text_ratio(norm_text(f["text"]), norm_text(h["text"]))
        if tr < TEXT_FUZZY:
            return 0.0
        # 文本相似度达标后，IoU 作为次要排序因子（权重 0.2，封顶不影响达标）
        return tr + 0.2 * iou(rect(f), rect(h))

    rem_f = [n for n in ftexts if n["seq"] not in used_f]
    rem_h = [n for n in htexts if n["seq"] not in used_h]
    pairs = hungarian_match(
        rem_f, rem_h,
        weight_fn=_fuzzy_weight,
        w_min=TEXT_FUZZY,
    )
    for fn, hn, w in pairs:
        leaf_pairs.append((fn, hn, "text-fuzzy", iou(rect(fn), rect(hn))))
        used_f.add(fn["seq"])
        used_h.add(hn["seq"])

    # --- 阶段 3：空间 IoU 匹配 ---
    def cand(nodes, used):
        """获取候选节点：未匹配 + 有坐标 + depth≥1 + 非装饰类型"""
        return [n for n in nodes if n["seq"] not in used and n["nx"] is not None
                and n["depth"] >= 1 and n["type"] not in DECO_TYPES]

    f_cand = cand(fnodes, used_f)
    h_cand = cand(hnodes, used_h)

    # 按 Figma 细分类别分桶，每桶内按 CAN_PAIR 矩阵约束匈牙利匹配
    # 注：Text 桶不再跳过——阶段1/2 只处理两端均有文本的配对，
    # Figma 有文本但鸿蒙端为非文本（如图标 Image/Shape）的节点需在此跨形态配对
    f_by_cat = {}
    for fn in f_cand:
        fcat = figma_category(fn)
        f_by_cat.setdefault(fcat, []).append(fn)

    for fcat, fnodes_cat in f_by_cat.items():
        allowed = CAN_PAIR.get(fcat, set())
        if not allowed:
            continue
        hnodes_cat = [hn for hn in h_cand
                      if harmony_category(hn) in allowed and hn["seq"] not in used_h]
        if not hnodes_cat:
            continue
        pairs = hungarian_match(
            fnodes_cat, hnodes_cat,
            weight_fn=lambda f, h: iou(rect(f), rect(h)),
            w_min=IOU_MATCH,
        )
        for fn, hn, v in pairs:
            if not fn["has_children"] and not hn["has_children"]:
                leaf_pairs.append((fn, hn, "spatial-leaf", v))
            else:
                container_pairs.append((fn, hn, "spatial-container", v))
            used_f.add(fn["seq"])
            used_h.add(hn["seq"])

    # 收集未匹配节点（两端对称过滤）
    unf = [n for n in fnodes if n["seq"] not in used_f and n["nx"] is not None
           and n["depth"] >= 1 and n["type"] not in DECO_TYPES]
    unh = [n for n in hnodes if n["seq"] not in used_h and n["nx"] is not None
           and n["depth"] >= 1 and n["type"] not in DECO_TYPES]
    return leaf_pairs, container_pairs, unf, unh
