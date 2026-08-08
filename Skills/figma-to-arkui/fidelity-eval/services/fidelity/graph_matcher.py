"""graph_matcher.py — 图匹配模块（Step 5 + Step 6）。

Step 5: 候选对构造
  - 文本相似 / 中心距离 / 类型兼容 任一达标即为候选
  - 算属性相似度 s_attr

Step 6: 图匹配优化
  - 属性相似度 + 结构正则（父子/兄弟一致性）
  - 迭代贪心优化
  - 输出 1:1 配对 + 未配节点

替代 matcher.py 的 match_nodes（三阶段串行匈牙利）。
"""

import math

from .constants import CAN_PAIR, figma_category, harmony_category
from .utils import norm_text, text_ratio
from .matcher import iou, rect


# ============================================================
# Step 5: 候选对构造
# ============================================================

# 候选条件阈值
_CENTER_DIST_MAX = 0.15       # 归一化中心距离 ≤ 0.15 才算位置候选
_TEXT_RATIO_MIN = 0.8          # 文本相似度 ≥ 0.8 才算文本候选
_ASPECT_RATIO_MIN = 0.3       # 宽高比匹配度 ≥ 0.3 才算候选（挡"横幅文本 vs 小图标"）

# 属性相似度权重（尺寸权重提高，避免位置接近但尺寸差大的元素错配）
_W_TEXT = 0.25
_W_CENTER = 0.15
_W_SIZE = 0.25
_W_TYPE = 0.10
_W_ASPECT = 0.25


def _node_center(n):
    """归一化中心点 (cx, cy)。"""
    return n["nx"] + n["nw"] / 2, n["ny"] + n["nh"] / 2


def _center_distance(f, h):
    """归一化中心点欧氏距离。"""
    fcx, fcy = _node_center(f)
    hcx, hcy = _node_center(h)
    return math.hypot(fcx - hcx, fcy - hcy)


def _size_similarity(f, h):
    """尺寸相似度（对数尺度，[0,1]）。
    
    用对数尺度因为 vp↔px 换算的尺寸差异是倍数关系。
    面积比 0.5（差2倍）应得 0.5 分，面积比 0.01（差100倍）应得接近 0 分。
    """
    fa = (f["nw"] or 0) * (f["nh"] or 0)
    ha = (h["nw"] or 0) * (h["nh"] or 0)
    if fa <= 0 or ha <= 0:
        return 0.0
    ratio = min(fa, ha) / max(fa, ha)
    if ratio <= 0:
        return 0.0
    # 对数尺度：ratio=1→1.0, ratio=0.5→0.5, ratio=0.01→0.01
    return max(0.0, 1.0 - abs(math.log(max(fa, ha) / min(fa, ha))) / 4.0)


def _aspect_ratio_match(f, h):
    """宽高比匹配度（[0,1]）。
    
    用于区分"横幅文本 vs 小图标"和"小图标 vs 小图标"。
    横幅文本宽高比 ~20，小图标宽高比 ~1，差20倍→接近0分。
    两个小图标宽高比都接近1→接近1分。
    """
    fw = f.get("w") or 0
    fh = f.get("h") or 0
    hw = h.get("w") or 0
    hh = h.get("h") or 0
    if fw <= 0 or fh <= 0 or hw <= 0 or hh <= 0:
        return 0.0
    fr = fw / fh
    hr = hw / hh
    if fr <= 0 or hr <= 0:
        return 0.0
    # 对数尺度：比值=1→1.0, 比值=2→0.85, 比值=20→0.25
    return max(0.0, 1.0 - abs(math.log(max(fr, hr) / min(fr, hr))) / 3.0)


def _type_compatibility(f, h):
    """类型兼容度（基于 CAN_PAIR 矩阵）。"""
    fcat = figma_category(f)
    hcat = harmony_category(h)
    if hcat in CAN_PAIR.get(fcat, set()):
        return 1.0
    return 0.0


def _is_candidate(f, h):
    """判断 (f, h) 是否为候选对。

    任一条件达标即为候选：
    1. 文本完全一致
    2. 文本模糊相似度 ≥ 0.8
    3. 中心距离 ≤ 0.15 且 类型兼容 且 宽高比匹配度 ≥ 0.3
       且两端都无文本（避免图片错配文本节点）
       （宽高比挡"横幅文本 vs 小图标"，尺寸差异在 s_attr 评分中自然区分）
    """
    # 条件1：文本完全一致
    ft = norm_text(f.get("text") or "")
    ht = norm_text(h.get("text") or "")
    if ft and ht and ft == ht:
        return True

    # 条件2：文本模糊匹配
    if ft and ht and text_ratio(ft, ht) >= _TEXT_RATIO_MIN:
        return True

    # 条件3：位置 + 类型 + 宽高比（仅当两端都无文本时）
    if not ft and not ht:
        if _type_compatibility(f, h) > 0:
            if _center_distance(f, h) <= _CENTER_DIST_MAX:
                if _aspect_ratio_match(f, h) >= _ASPECT_RATIO_MIN:
                    return True

    return False


def _attr_similarity(f, h):
    """算属性相似度 s_attr（0-1）。

    weight = _W_TEXT * text_sim + _W_CENTER * center_sim
           + _W_SIZE * size_sim + _W_TYPE * type_compat
           + _W_ASPECT * aspect_sim
    """
    # 文本相似度
    ft = norm_text(f.get("text") or "")
    ht = norm_text(h.get("text") or "")
    if ft and ht:
        text_sim = text_ratio(ft, ht)
    else:
        text_sim = 0.0

    # 中心距离归一化（1 - dist，dist 最大 sqrt(2)≈1.414）
    cd = _center_distance(f, h)
    center_sim = max(0.0, 1.0 - cd / 1.414)

    # 尺寸相似度
    size_sim = _size_similarity(f, h)

    # 类型兼容
    type_compat = _type_compatibility(f, h)

    # 宽高比匹配度
    aspect_sim = _aspect_ratio_match(f, h)

    return (
        _W_TEXT * text_sim
        + _W_CENTER * center_sim
        + _W_SIZE * size_sim
        + _W_TYPE * type_compat
        + _W_ASPECT * aspect_sim
    )


# 交互文本类型：placeholder 视觉上等同文本，配对后额外生成容器配对
INTERACTIVE_TEXT_TYPES = frozenset({"TextArea", "TextInput", "TextField"})


def _find_raw_counterpart(fn, raw_fnodes):
    """用文本内容 + bounds 匹配 denoised 路节点到 raw 路中的对应节点。

    denoised 路过滤后重新编号 seq，无法用 seq 直接对应。
    用 text + (x, y, w, h) 四元组匹配。
    """
    fn_text = fn.get("text") or ""
    fn_x = fn.get("x")
    fn_y = fn.get("y")
    fn_w = fn.get("w")
    fn_h = fn.get("h")
    for n in raw_fnodes:
        if n.get("text") == fn_text:
            if (fn_x is not None and n.get("x") == fn_x
                    and fn_y is not None and n.get("y") == fn_y
                    and fn_w is not None and n.get("w") == fn_w
                    and fn_h is not None and n.get("h") == fn_h):
                return n
    # 退化：仅文本一致
    for n in raw_fnodes:
        if n.get("text") == fn_text and fn_text:
            return n
    return None


def _find_height_jump_ancestor(text_node, fnodes, f_parent, threshold=2.0):
    """从文本节点往上找第一个高度明显跳变的父级容器。

    判定：parent.h > text_node.h * threshold 则视为跳变。

    Args:
        text_node: 参考端文本节点
        fnodes: 参考端节点列表（用于按 seq 查找）
        f_parent: {seq: parent_seq} 映射
        threshold: 高度放大倍数阈值

    Returns:
        跳变的父级节点，或 None
    """
    text_h = text_node.get("h") or 0
    if text_h <= 0:
        return None
    # 构建 seq -> node 映射
    node_map = {n["seq"]: n for n in fnodes}
    seq = text_node["seq"]
    visited = set()
    while seq in f_parent:
        seq = f_parent[seq]
        if seq in visited or seq not in node_map:
            break
        visited.add(seq)
        parent = node_map[seq]
        parent_h = parent.get("h") or 0
        if parent_h > text_h * threshold:
            return parent
    return None


def build_candidates(fnodes, hnodes):
    """构造候选对集合。

    Args:
        fnodes: Figma/React 节点列表
        hnodes: 鸿蒙节点列表

    Returns:
        list[dict]: 候选对列表，每个含 f_seq, h_seq, s_attr, breakdown
    """
    candidates = []
    for fn in fnodes:
        if fn["nx"] is None or fn["depth"] < 1:
            continue
        for hn in hnodes:
            if hn["nx"] is None or hn["depth"] < 1:
                continue
            if _is_candidate(fn, hn):
                s = _attr_similarity(fn, hn)
                candidates.append({
                    "f_seq": fn["seq"],
                    "h_seq": hn["seq"],
                    "s_attr": s,
                    "f_node": fn,
                    "h_node": hn,
                })
    return candidates


# ============================================================
# Step 6: 图匹配优化
# ============================================================

# 结构正则参数
_STRUCT_LAMBDA = 0.3          # 结构正则权重
_SON_GAIN = 1.0               # 父子保持增益
_SIBLING_GAIN = 0.6           # 兄弟保持增益
_PARENT_BREAK_PENALTY = 0.5   # 父子断裂惩罚
_MAX_ITERATIONS = 3           # 迭代轮数
_IMPROVE_THRESHOLD = 0.01     # 接受交换的最小改善量
_CONFIDENCE_THRESHOLD = 0.3   # 置信度下限


def _struct_consistency(f, h, f2, h2, f_parent, h_parent):
    """算两对配对之间的结构一致性 s_struct。

    Args:
        f, h: 第一对配对的 f/h 节点
        f2, h2: 第二对配对的 f/h 节点
        f_parent: {seq: parent_seq} 映射
        h_parent: {seq: parent_seq} 映射

    Returns:
        float: 结构一致性分数
    """
    f_seq, h_seq = f["seq"], h["seq"]
    f2_seq, h2_seq = f2["seq"], h2["seq"]

    # f2 是 f 的子？
    f_child = f_parent.get(f2_seq) == f_seq
    # h2 是 h 的子？
    h_child = h_parent.get(h2_seq) == h_seq

    if f_child and h_child:
        return _SON_GAIN
    if f_child != h_child:
        return -_PARENT_BREAK_PENALTY

    # f2 是 f 的兄弟？
    f_sib = f_parent.get(f2_seq) == f_parent.get(f_seq) and f_parent.get(f_seq) is not None
    h_sib = h_parent.get(h2_seq) == h_parent.get(h_seq) and h_parent.get(h_seq) is not None
    if f_sib and h_sib:
        return _SIBLING_GAIN

    return 0.0


def _build_parent_maps(fnodes, hnodes):
    """构建 {seq: parent_seq} 映射。"""
    f_parent = {}
    for n in fnodes:
        if n.get("parent_seq") is not None:
            f_parent[n["seq"]] = n["parent_seq"]
    h_parent = {}
    for n in hnodes:
        if n.get("parent_seq") is not None:
            h_parent[n["seq"]] = n["parent_seq"]
    return f_parent, h_parent


def match_graph(fnodes, hnodes, raw_fnodes=None):
    """图匹配优化：属性相似度 + 结构正则，迭代贪心。

    Args:
        fnodes: Figma/React 节点列表
        hnodes: 鸿蒙节点列表

    Returns:
        (leaf_pairs, container_pairs, unmatched_f, unmatched_h)
        - leaf_pairs: [(fn, hn, method, confidence)]
        - container_pairs: [(fn, hn, method, confidence)]
        - unmatched_f: 未匹配 Figma 节点
        - unmatched_h: 未匹配鸿蒙节点
    """
    # Step 5: 构造候选对
    candidates = build_candidates(fnodes, hnodes)

    if not candidates:
        unf = [n for n in fnodes if n["nx"] is not None and n["depth"] >= 1]
        unh = [n for n in hnodes if n["nx"] is not None and n["depth"] >= 1]
        return [], [], unf, unh

    # 构建 parent 映射
    f_parent, h_parent = _build_parent_maps(fnodes, hnodes)

    # Step 6.1: 初始解——每个 f 取 s_attr 最高的候选
    # 按 s_attr 降序排，贪心分配（保证 1:1）
    candidates.sort(key=lambda c: c["s_attr"], reverse=True)
    used_f = set()
    used_h = set()
    pairing = {}  # {f_seq: candidate}

    for c in candidates:
        if c["f_seq"] in used_f or c["h_seq"] in used_h:
            continue
        pairing[c["f_seq"]] = c
        used_f.add(c["f_seq"])
        used_h.add(c["h_seq"])

    # Step 6.2: 迭代优化
    for _ in range(_MAX_ITERATIONS):
        improved = False
        # 对每个已配对的 f，尝试换一个 h，看总 Score 是否提升
        for f_seq, curr in list(pairing.items()):
            curr_f_node = curr["f_node"]
            curr_h_node = curr["h_node"]

            # 算当前配对的结构正则
            curr_struct = 0.0
            for other_f_seq, other in pairing.items():
                if other_f_seq == f_seq:
                    continue
                curr_struct += _struct_consistency(
                    curr_f_node, curr_h_node,
                    other["f_node"], other["h_node"],
                    f_parent, h_parent,
                )

            curr_score = curr["s_attr"] + _STRUCT_LAMBDA * curr_struct

            # 尝试换一个 h
            best_swap = None
            best_score_gain = 0.0

            for c in candidates:
                if c["f_seq"] != f_seq:
                    continue
                if c["h_seq"] == curr["h_seq"]:
                    continue
                # 候选 h 必须未被占用，或占用它的 f 愿意放
                if c["h_seq"] in used_h:
                    # 找到当前占用这个 h 的 f
                    other_f = None
                    for of_seq, of_pair in pairing.items():
                        if of_pair["h_seq"] == c["h_seq"]:
                            other_f = of_seq
                            break
                    if other_f is None:
                        continue
                    # 简单策略：不抢占别人的 h（避免连锁交换）
                    continue

                # 算换后结构正则
                new_struct = 0.0
                for other_f_seq, other in pairing.items():
                    if other_f_seq == f_seq:
                        continue
                    new_struct += _struct_consistency(
                        c["f_node"], c["h_node"],
                        other["f_node"], other["h_node"],
                        f_parent, h_parent,
                    )

                new_score = c["s_attr"] + _STRUCT_LAMBDA * new_struct
                gain = new_score - curr_score

                if gain > best_score_gain:
                    best_score_gain = gain
                    best_swap = c

            if best_swap and best_score_gain > _IMPROVE_THRESHOLD:
                # 执行交换
                used_h.discard(curr["h_seq"])
                used_h.add(best_swap["h_seq"])
                pairing[f_seq] = best_swap
                improved = True

        if not improved:
            break

    # Step 6.3: 计算最终置信度
    results = []
    for f_seq, c in pairing.items():
        # 算结构正则
        struct_sum = 0.0
        for other_f_seq, other in pairing.items():
            if other_f_seq == f_seq:
                continue
            struct_sum += _struct_consistency(
                c["f_node"], c["h_node"],
                other["f_node"], other["h_node"],
                f_parent, h_parent,
            )
        confidence = c["s_attr"] + _STRUCT_LAMBDA * struct_sum / max(1, len(pairing) - 1)
        results.append((c["f_node"], c["h_node"], "graph", confidence))

    # 交互组件容器上溯：TextArea/TextInput 已与参考端文本节点配对后，
    # 额外生成一个"容器配对"——从参考端文本节点往上找第一个高度跳变的父级容器，
    # 让该父级也与 TextArea 配对，走正常 S1 合格判定。
    # 使用 raw_fnodes（原始树节点）查找，避免 transparent 容器被 denoised 路过滤后链断裂。
    raw_f_parent, _ = _build_parent_maps(raw_fnodes or [], [])
    raw_node_map = {n["seq"]: n for n in (raw_fnodes or [])}
    # 构建已配对 fn 的 seq -> results 索引映射，用于检测容器上溯是否与已有配对冲突
    paired_fn_seq = {}
    for idx, (fn, hn, method, conf) in enumerate(results):
        fseq = fn.get("seq")
        if fseq is not None:
            paired_fn_seq[fseq] = idx
    for fn, hn, method, conf in list(results):  # 遍历副本，避免 append 触发重复迭代
        if hn.get("type") not in INTERACTIVE_TEXT_TYPES:
            continue
        if not hn.get("text"):
            continue
        # denoised 路和 raw 路的 seq 不一致（过滤后重新编号），
        # 用文本内容 + bounds 匹配到 raw 路中的对应节点
        raw_fn = _find_raw_counterpart(fn, raw_fnodes or [])
        if raw_fn is None:
            continue
        ancestor = _find_height_jump_ancestor(raw_fn, raw_fnodes or [], raw_f_parent, threshold=2.0)
        if not ancestor:
            continue
        ancestor_seq = ancestor.get("seq")
        # 如果 ancestor 已在 results 中配对给了非交互组件（如 Column），
        # 替换那个配对的 hn 为 TextArea（TextArea 是更精确的容器匹配）。
        # 这避免同一个 fn 出现在两个配对中。
        if ancestor_seq in paired_fn_seq:
            existing_idx = paired_fn_seq[ancestor_seq]
            e_fn, e_hn, e_method, e_conf = results[existing_idx]
            if e_hn.get("type") not in INTERACTIVE_TEXT_TYPES:
                # 替换：把 ancestor 的配对从 (ancestor, Column) 改为 (ancestor, TextArea)
                results[existing_idx] = (ancestor, hn, "interactive_container", conf)
            # ancestor 已配对且配对的也是交互组件（不应发生），不重复 append
            continue
        results.append((ancestor, hn, "interactive_container", conf))
        paired_fn_seq[ancestor_seq] = len(results) - 1

    # 分叶子对和容器对
    leaf_pairs = []
    container_pairs = []
    for fn, hn, method, conf in results:
        if not fn["has_children"] and not hn["has_children"]:
            leaf_pairs.append((fn, hn, method, conf))
        else:
            container_pairs.append((fn, hn, method, conf))

    # 收集未匹配节点
    matched_f = {c["f_seq"] for c in pairing.values()}
    matched_h = {c["h_seq"] for c in pairing.values()}
    unf = [n for n in fnodes if n["seq"] not in matched_f
           and n["nx"] is not None and n["depth"] >= 1]
    unh = [n for n in hnodes if n["seq"] not in matched_h
           and n["nx"] is not None and n["depth"] >= 1]

    return leaf_pairs, container_pairs, unf, unh
