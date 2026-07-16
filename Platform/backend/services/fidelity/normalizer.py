"""normalizer.py — 坐标归一化与文本锚点对齐模块。

将 Figma 和鸿蒙两端的绝对坐标归一化到 [0,1] 空间，
并通过文本锚点自动对齐修正两端系统性偏移。
"""

import statistics

from .utils import norm_text


def normalize(nodes, root):
    """将节点坐标归一化到 [0,1] 空间。

    以根节点为参考，将所有节点的 (x, y, w, h) 转换为相对于根节点的比例坐标。
    归一化后字段：nx, ny, nw, nh（n = normalized）

    Args:
        nodes: 节点列表
        root: 根节点（提供参考原点和尺寸）
    """
    ox = root["x"] or 0
    oy = root["y"] or 0
    rw = root["w"] or 1
    rh = root["h"] or 1
    for n in nodes:
        if n["x"] is None or n["w"] is None:
            n["nx"] = n["ny"] = n["nw"] = n["nh"] = None
            continue
        n["nx"] = (n["x"] - ox) / rw
        n["ny"] = (n["y"] - oy) / rh
        n["nw"] = n["w"] / rw
        n["nh"] = n["h"] / rh


def _iou_norm(a, b):
    """计算两个归一化矩形 (nx,ny,nw,nh) 的 IoU。"""
    ax2, ay2 = a[0] + a[2], a[1] + a[3]
    bx2, by2 = b[0] + b[2], b[1] + b[3]
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    union = a[2] * a[3] + b[2] * b[3] - inter
    return inter / union if union > 0 else 0.0


def align_by_text_anchors(fnodes, hnodes):
    """通过文本锚点自动对齐修正两端系统性偏移。

    对每个文本内容，在两端各取一个 IoU 最高的节点对作为锚点
    （避免同文本多候选导致的偏置），计算归一化坐标偏移量 (dx, dy)，
    用 IQR 法剔除离群点后取中位数作为全局偏移修正量，应用到鸿蒙端所有节点。

    当有效锚点数 ≥ 3 时才执行修正，否则不修正（偏移设为 0）。

    Args:
        fnodes: Figma 节点列表
        hnodes: 鸿蒙节点列表

    Returns:
        (dx, dy, anchor_count)：水平偏移、垂直偏移、有效锚点数量
    """
    # 收集两端有文本且有归一化坐标的节点
    ftexts = [n for n in fnodes if n.get("text") and n["nx"] is not None]
    htexts = [n for n in hnodes if n.get("text") and n["nx"] is not None]

    # 按归一化文本分组
    f_by_text = {}
    for n in ftexts:
        f_by_text.setdefault(norm_text(n["text"]), []).append(n)
    h_by_text = {}
    for n in htexts:
        h_by_text.setdefault(norm_text(n["text"]), []).append(n)

    # 对每个文本取 IoU 最高的节点对作为锚点
    dys, dxs = [], []
    for key, flist in f_by_text.items():
        hlist = h_by_text.get(key)
        if not hlist:
            continue
        best_iou, best_fn, best_hn = -1.0, None, None
        for fn in flist:
            for hn in hlist:
                v = _iou_norm(
                    (fn["nx"], fn["ny"], fn["nw"], fn["nh"]),
                    (hn["nx"], hn["ny"], hn["nw"], hn["nh"]),
                )
                if v > best_iou:
                    best_iou, best_fn, best_hn = v, fn, hn
        if best_fn and best_hn:
            dys.append(best_hn["ny"] - best_fn["ny"])
            dxs.append(best_hn["nx"] - best_fn["nx"])

    # 有效锚点数 ≥ 3 时，IQR 剔除离群点后取中位数
    if len(dys) >= 3:
        dy = _median_iqr(dys)
        dx = _median_iqr(dxs)
    else:
        dy = dx = 0.0

    # 将修正量应用到鸿蒙端所有节点
    for n in hnodes:
        if n["ny"] is not None:
            n["ny"] -= dy
            n["nx"] -= dx
    return dx, dy, len(dys)


def _median_iqr(values):
    """用 IQR 法剔除离群点后返回中位数。

    计算 Q1、Q3，剔除 < Q1-1.5*IQR 或 > Q3+1.5*IQR 的值，
    对剩余值取中位数；若剔除后为空，返回原中位数。
    """
    if not values:
        return 0.0
    s = sorted(values)
    n = len(s)
    med = statistics.median(s)
    if n < 4:
        return med
    q1 = statistics.median(s[: n // 2])
    q3 = statistics.median(s[(n + 1) // 2:])
    iqr = q3 - q1
    lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    kept = [v for v in s if lo <= v <= hi]
    return statistics.median(kept) if kept else med
