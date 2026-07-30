"""report_md.py — Markdown 诊断报告生成模块。

将对比结果输出为单一 Markdown 诊断报告，整合所有维度的客观数据。
基于诊断模式(original_aligned) + 过滤树(denoised)数据，聚焦不合格项明细，
供 LLM 分析修复使用。

主要函数：
  write_diagnostic_report — 生成还原度诊断报告（含配对总览 + 不合格明细 + 结构概览 + 修复优先级）
"""

from datetime import datetime

from .constants import DIM_NAMES, POS_TOL, SIZE_TOL


# ============================================================
# 内部工具函数（供分维度报告共用）
# ============================================================

def _recover_density(r):
    """从 leaf_pairs/container_pairs 的 width_vp 反推 density。

    优先使用 r['density']；缺失时从配对节点的 width_vp / w 反推。
    """
    density = r.get("density")
    if density and density > 0:
        return density
    for pair in r.get("leaf_pairs", []) + r.get("container_pairs", []):
        if isinstance(pair, (list, tuple)):
            hn = pair[1] if len(pair) > 1 else None
        elif isinstance(pair, dict):
            hn = pair.get("hn")
        else:
            continue
        if not hn:
            continue
        wvp = hn.get("width_vp")
        if wvp and wvp > 0 and hn.get("w") and hn["w"] > 0:
            return hn["w"] / wvp
    return 1.0


def _f_to_vp_factors(r, density):
    """设计稿 px → vp 换算系数 (fx, fy)。"""
    rw_f = r.get("rw_f", 1)
    rh_f = r.get("rh_f", 1)
    rw_h = r.get("rw_h", rw_f * density)
    rh_h = r.get("rh_h", rh_f * density)
    fx = (rw_h / density) / rw_f if rw_f else 1.0
    fy = (rh_h / density) / rh_f if rh_f else 1.0
    return fx, fy


def _locator(hn):
    """生成鸿蒙节点定位字符串（seq/parent/depth/type）。"""
    return (
        f"seq={hn.get('seq', '?')}/parent={hn.get('parent_seq', '?')}/"
        f"d{hn.get('depth', '?')}/{hn.get('type', '?')}"
    )


def _node_name(n, limit=24):
    """取节点显示名（name 优先，次选 text）。"""
    return (n.get("name") or n.get("text") or "-")[:limit]


# ============================================================
# 诊断报告（单一报告，整合所有维度）
# ============================================================

def write_diagnostic_report(r, out_dir, filename=None, range_label="过滤树(denoised)"):
    """生成还原度诊断报告（含配对总览 + 不合格明细 + 结构概览 + 修复优先级）。

    Args:
        r: 重建结果 dict，顶层字段=诊断模式数据（denoised/raw/leaf 均可）
        out_dir: 输出目录
        filename: 输出文件名，默认为 "还原度诊断报告.md"
        range_label: 对比范围标签，用于报告头部描述

    Returns:
        生成的文件路径
    """
    path = out_dir / (filename or "diagnostic_report.md")
    dims = r["dims"]
    weights = r.get("weights", {})
    total = r.get("total", 0)
    grade = r.get("grade", "")
    density = _recover_density(r)
    rw_f = r.get("rw_f", 1)
    rh_f = r.get("rh_f", 1)
    fx, fy = _f_to_vp_factors(r, density)

    dim_names = {"S1": "位置与尺寸", "S2": "文本内容", "S3": "样式",
                 "S4": "结构层级", "S5": "类型分布", "S6": "节点数量"}

    L = [f"# 还原度诊断报告：{r['fname']} / {r['hname']}\n",
         f"> 生成时间：{datetime.now()}",
         f"> 对比范围：{range_label} | 对比模式：诊断模式(original_aligned)",
         f"> 综合得分：**{total:.1f}**（{grade}） 密度(px/vp)：{density:.3f} "
         f"尺度比：宽{r.get('rw_h',1)/rw_f:.3f}/高{r.get('rh_h',1)/rh_f:.3f}\n"]

    # =========================================================
    # 一、组件配对总览
    # =========================================================
    leaf_pairs = r.get("leaf_pairs", [])
    container_pairs = r.get("container_pairs", [])
    unf = r.get("unf", [])
    unh = r.get("unh", [])

    methods = {}
    for p in leaf_pairs + container_pairs:
        if isinstance(p, (list, tuple)):
            m = p[2] if len(p) > 2 else None
        elif isinstance(p, dict):
            m = p.get("m")
        else:
            m = None
        if m is not None:
            methods[m] = methods.get(m, 0) + 1

    L += ["## 一、组件配对总览\n",
          f"- 配对总数：{r.get('n_pairs', len(leaf_pairs)+len(container_pairs))}"
          f"（leaf {len(leaf_pairs)} + container {len(container_pairs)}）",
          f"- 匹配方式分布：{methods}",
          f"- 未匹配：Figma端 {len(unf)} 个 / 鸿蒙端 {len(unh)} 个\n",
          "六维度得分速览：\n",
          "| 维度 | 名称 | 得分 | 权重 | 加权 | 状态 |",
          "|---|---|---|---|---|---|"]
    for k in ["S1", "S2", "S3", "S4", "S5", "S6"]:
        sc = dims[k].get("score", 0)
        w = weights.get(k, 0)
        status = "优秀" if sc >= 90 else "良好" if sc >= 80 else "一般" if sc >= 70 else "待改进"
        L.append(f"| {k} | {dim_names[k]} | {sc:.1f} | {w} | {sc*w:.2f} | {status} |")
    L.append(f"| **合计** | | | **1.00** | **{total:.2f}** | {grade} |")
    L.append("")

    # =========================================================
    # 二、组件配对不合格明细（供 LLM 分析修复）
    # =========================================================
    L.append("## 二、组件配对不合格明细（供 LLM 分析修复）\n")

    # ---- 2.1 位置与尺寸（S1）----
    s1 = dims["S1"]
    L.append(f"### 2.1 位置与尺寸不合格（S1，得分 {s1['score']:.1f}）\n")
    L.append("仅列不合格项 s1[\"top\"] 中 ok=False 的项，按偏差降序。\n")

    fails = [t for t in s1["top"] if not t[9]]
    if not fails:
        L.append("无不合格项。\n")
    else:
        non_text_fails = [t for t in fails if not t[10]]
        text_fails = [t for t in fails if t[10]]

        # 非文本节点表
        L.append("#### 非文本节点\n")
        if not non_text_fails:
            L.append("无不合格项。\n")
        else:
            L.append("| 编号 | Figma组件 | Figma坐标(x,y) | Figma尺寸(w×h) | "
                     "鸿蒙节点 | 鸿蒙坐标(x,y) | 鸿蒙尺寸(w×h) | Δx | Δy | Δw | Δh | IoU | locator |")
            L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
            for idx, t in enumerate(non_text_fails, 1):
                _max_dev, fn, hn, m, dx, dy, dw, dh, v, _ok, is_text = t
                f_name = _node_name(fn)
                f_x, f_y = fn.get("x", 0), fn.get("y", 0)
                f_w, f_h = fn.get("w", 0), fn.get("h", 0)
                h_name = _node_name(hn)
                h_x, h_y = hn.get("x", 0), hn.get("y", 0)
                h_w, h_h = hn.get("w", 0), hn.get("h", 0)
                h_w_vp = hn.get("width_vp")
                h_w_vp = h_w_vp if h_w_vp is not None else (h_w / density if h_w else 0)
                h_h_vp = h_h / density if h_h else 0
                dx_px, dy_px = dx * rw_f, dy * rh_f
                dx_vp, dy_vp, dh_vp = dx_px * fx, dy_px * fy, dh * rh_f * fy
                dw_px, dw_vp = dw * rw_f, dw * rw_f * fx
                L.append(
                    f"| {idx} | {f_name} | ({f_x},{f_y}) ({f_x*fx:.1f},{f_y*fy:.1f}vp) | "
                    f"{f_w:.1f}×{f_h:.1f} ({f_w*fx:.1f}×{f_h*fy:.1f}vp) | "
                    f"{h_name} | ({h_x},{h_y}) | "
                    f"{h_w:.1f}×{h_h:.1f} ({h_w_vp:.1f}×{h_h_vp:.1f}vp) | "
                    f"{dx:.4f} (≈{dx_px:.1f}px/{dx_vp:.1f}vp) | "
                    f"{dy:.4f} (≈{dy_px:.1f}px/{dy_vp:.1f}vp) | "
                    f"{dw:.4f} (≈{dw_px:.1f}px/{dw_vp:.1f}vp) | "
                    f"{dh:.4f} (≈{dh*rh_f:.1f}px/{dh_vp:.1f}vp) | {v:.3f} | {_locator(hn)} |"
                )
            L.append(f"\n> 共 {len(non_text_fails)} 项不合格（非文本节点，Δx/Δy/Δw/Δh 参与判定，IoU 仅参考）\n")

        # 文本节点表（仅校验 Δx/Δy/Δh，跳过 Δw）
        L.append("#### 文本节点（仅校验 Δx/Δy/Δh，跳过 Δw）\n")
        if not text_fails:
            L.append("无不合格项。\n")
        else:
            L.append("| 编号 | Figma文本 | Figma坐标(x,y) | Figma尺寸(w×h) | "
                     "鸿蒙文本 | 鸿蒙坐标(x,y) | 鸿蒙尺寸(w×h) | Δx | Δy | Δh | IoU | locator |")
            L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
            for idx, t in enumerate(text_fails, 1):
                _max_dev, fn, hn, m, dx, dy, dw, dh, v, _ok, is_text = t
                f_name = _node_name(fn)
                f_x, f_y = fn.get("x", 0), fn.get("y", 0)
                f_w, f_h = fn.get("w", 0), fn.get("h", 0)
                h_name = _node_name(hn)
                h_x, h_y = hn.get("x", 0), hn.get("y", 0)
                h_w, h_h = hn.get("w", 0), hn.get("h", 0)
                h_w_vp = hn.get("width_vp")
                h_w_vp = h_w_vp if h_w_vp is not None else (h_w / density if h_w else 0)
                h_h_vp = h_h / density if h_h else 0
                dx_px, dy_px = dx * rw_f, dy * rh_f
                dx_vp, dy_vp, dh_vp = dx_px * fx, dy_px * fy, dh * rh_f * fy
                L.append(
                    f"| {idx} | {f_name} | ({f_x},{f_y}) ({f_x*fx:.1f},{f_y*fy:.1f}vp) | "
                    f"{f_w:.1f}×{f_h:.1f} ({f_w*fx:.1f}×{f_h*fy:.1f}vp) | "
                    f"{h_name} | ({h_x},{h_y}) | "
                    f"{h_w:.1f}×{h_h:.1f} ({h_w_vp:.1f}×{h_h_vp:.1f}vp) | "
                    f"{dx:.4f} (≈{dx_px:.1f}px/{dx_vp:.1f}vp) | "
                    f"{dy:.4f} (≈{dy_px:.1f}px/{dy_vp:.1f}vp) | "
                    f"{dh:.4f} (≈{dh*rh_f:.1f}px/{dh_vp:.1f}vp) | — | {_locator(hn)} |"
                )
            L.append(f"\n> 共 {len(text_fails)} 项不合格（文本节点，仅校验 Δx/Δy/Δh，跳过 Δw，IoU 不参与判定）\n")

    # ---- 2.2 文本内容差异（S2）----
    s2 = dims["S2"]
    L.append(f"### 2.2 文本内容差异（S2，得分 {s2['score']:.2f}）\n")

    # 缺失文本清单（Figma 有，鸿蒙无）
    missing = s2.get("missing", [])
    L.append("#### 缺失文本清单（Figma 有，鸿蒙无）\n")
    if not missing:
        L.append("无缺失文本。\n")
    else:
        L.append("| 编号 | Figma文本 | locator |")
        L.append("|---|---|---|")
        for i, txt in enumerate(missing, 1):
            fn = None
            for n in r.get("fnodes", []):
                if n.get("text") == txt or n.get("name") == txt:
                    fn = n
                    break
            if fn:
                L.append(f"| {i} | {txt} | seq={fn.get('seq','?')}/parent={fn.get('parent_seq','?')}/"
                          f"d{fn.get('depth','?')}/{fn.get('type','?')} |")
            else:
                L.append(f"| {i} | {txt} | (未找到节点) |")
        L.append(f"\n> 共 {len(missing)} 项缺失文本\n")

    # 多余文本清单（鸿蒙有，Figma 无）
    extra = s2.get("extra", [])
    L.append("#### 多余文本清单（鸿蒙有，Figma 无）\n")
    if not extra:
        L.append("无多余文本。\n")
    else:
        L.append("| 编号 | 鸿蒙文本 |")
        L.append("|---|---|")
        for i, t in enumerate(extra, 1):
            L.append(f"| {i} | {t} |")
        L.append(f"\n> 共 {len(extra)} 项多余文本\n")

    # ---- 2.3 非文本样式不合格（S3）----
    s3 = dims["S3"]
    L.append(f"### 2.3 非文本样式不合格（S3，得分 {s3.get('non_text_score', 0):.1f}）\n")

    details = s3.get("non_text_details", [])
    non_text_fails = []
    for d in details:
        bad = []
        c = d.get("color")
        if c and c.get("ok") is False:
            bad.append(("颜色", c.get("f_val"), c.get("h_val"), f"ΔE={c.get('de',0):.1f}"))
        cr = d.get("cornerRadius")
        if cr and cr.get("ok") is False:
            bad.append(("圆角", cr.get("f_val"), cr.get("h_val"), f"diff={cr.get('diff',0):.1f}"))
        op = d.get("opacity")
        if op and op.get("ok") is False:
            bad.append(("透明度", op.get("f_val"), op.get("h_val"), f"diff={op.get('diff',0):.2f}"))
        if bad:
            non_text_fails.append((d, bad))

    if not non_text_fails:
        L.append("无不合格项。\n")
    else:
        L.append("| 编号 | Figma组件 | 鸿蒙节点 | IoU | 样式类型 | Figma值 | 鸿蒙值 | 差异 | locator |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        for idx, (d, bads) in enumerate(non_text_fails, 1):
            fn, hn = d.get("fn", {}), d.get("hn", {})
            iou = d.get("iou", 0)
            for stype, fval, hval, diff in bads:
                L.append(f"| {idx} | {_node_name(fn)} | {_node_name(hn)} | {iou:.3f} | "
                         f"{stype} | {fval} | {hval} | {diff} | {_locator(hn)} |")
        L.append(f"\n> 共 {len(non_text_fails)} 个节点存在样式不合格\n")

        # 同源问题聚类表
        L.append("同源问题聚类表：\n")
        L.append("| 聚类ID | 样式类型 | 差异模式 | 项数 | 编号 |")
        L.append("|---|---|---|---|---|")
        clusters = {}
        for idx, (d, bads) in enumerate(non_text_fails, 1):
            for stype, fval, hval, diff in bads:
                if stype == "圆角" and str(hval) == "999.0":
                    pattern = "cornerRadius=999"
                elif stype == "颜色" and str(hval) == "#00000000":
                    pattern = "color=transparent"
                else:
                    pattern = f"{stype}={hval}"
                clusters.setdefault((stype, pattern), []).append(idx)
        for gid, (key, ids) in enumerate(sorted(clusters.items(), key=lambda x: -len(x[1])), 1):
            stype, pattern = key
            uniq_ids = sorted(set(ids))
            ids_str = ", ".join(str(i) for i in uniq_ids[:10])
            if len(uniq_ids) > 10:
                ids_str += f" ... (+{len(uniq_ids)-10})"
            L.append(f"| G{gid} | {stype} | {pattern} | {len(uniq_ids)} | {ids_str} |")
        L.append("")

    # ---- 2.4 文本样式不合格（S3）----
    L.append(f"### 2.4 文本样式不合格（S3，得分 {s3.get('text_score', 0):.2f}）\n")

    text_details = s3.get("text_details", [])
    text_fails = []
    for d in text_details:
        bad = []
        fs = d.get("fontSize")
        if fs and not fs.get("ok", True):
            bad.append(("fontSize", fs.get("f_val"), fs.get("h_val"),
                        f"diff={fs.get('diff',0):.1f} (figma_fp={fs.get('figma_fp','?')})"))
        fc = d.get("fontColor")
        if fc and not fc.get("ok", True):
            bad.append(("fontColor", fc.get("f_val"), fc.get("h_val"),
                        f"ΔE={fc.get('de',0):.1f}"))
        fw = d.get("fontWeight")
        if fw and not fw.get("ok", True):
            bad.append(("fontWeight", fw.get("f_val"), fw.get("h_val"),
                        f"diff={fw.get('diff',0)}"))
        tr = d.get("truncation", {})
        if tr and tr.get("risk") and tr.get("risk") != "无风险":
            bad.append(("truncation", tr.get("f_w"), tr.get("h_w"),
                        f"risk={tr.get('risk')} ratio={tr.get('width_ratio',0):.3f}"))
        if bad:
            text_fails.append((d, bad))

    if not text_fails:
        L.append("无不合格项。\n")
    else:
        L.append("| 编号 | Figma文本 | 鸿蒙文本 | IoU | 样式类型 | Figma值 | 鸿蒙值 | 差异 | locator |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        for idx, (d, bads) in enumerate(text_fails, 1):
            fn, hn = d.get("fn", {}), d.get("hn", {})
            iou = d.get("iou", 0)
            for stype, fval, hval, diff in bads:
                L.append(f"| {idx} | {_node_name(fn)} | {_node_name(hn)} | {iou:.3f} | "
                         f"{stype} | {fval} | {hval} | {diff} | {_locator(hn)} |")
        L.append(f"\n> 共 {len(text_fails)} 个文本节点存在样式不合格\n")

    # ---- 2.5 未匹配节点 ----
    L.append("### 2.5 未匹配节点\n")

    # reference端未匹配（设计稿有，鸿蒙无匹配）
    L.append("#### reference端未匹配（设计稿有，鸿蒙无匹配）\n")
    if not unf:
        L.append("无未匹配项。\n")
    else:
        L.append("| 编号 | 组件 | 坐标(x,y) | 尺寸(w×h) | 类型 | opacity | text | parent_seq | depth |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        for idx, n in enumerate(unf, 1):
            f_name = _node_name(n)
            nx, ny = n.get("x", 0) or 0, n.get("y", 0) or 0
            nw, nh = n.get("w", 0) or 0, n.get("h", 0) or 0
            ntype = n.get("type", "")
            op = n.get("opacity")
            op_str = f"{op}" if op is not None else "—"
            txt = (n.get("text") or "")[:24]
            ps = n.get("parent_seq", "?")
            dp = n.get("depth", "?")
            L.append(
                f"| {idx} | {f_name} | ({nx},{ny}) ({nx*fx:.1f},{ny*fy:.1f}vp) | "
                f"{nw:.1f}×{nh:.1f} ({nw*fx:.1f}×{nh*fy:.1f}vp) | "
                f"{ntype} | {op_str} | {txt} | {ps} | {dp} |"
            )
        L.append(f"\n> 共 {len(unf)} 项未匹配（坐标为设计稿px，括号内为鸿蒙vp近似值）\n")

    # 鸿蒙端未匹配（鸿蒙有，设计稿无匹配）
    L.append("#### 鸿蒙端未匹配（鸿蒙有，设计稿无匹配）\n")
    if not unh:
        L.append("无未匹配项。\n")
    else:
        L.append("| 编号 | 组件 | 坐标(x,y) | 尺寸(w×h) | 类型 | opacity | text | locator | parent_seq | depth |")
        L.append("|---|---|---|---|---|---|---|---|---|---|")
        for idx, n in enumerate(unh, 1):
            h_name = _node_name(n)
            nx, ny = n.get("x", 0) or 0, n.get("y", 0) or 0
            nw, nh = n.get("w", 0) or 0, n.get("h", 0) or 0
            ntype = n.get("type", "")
            op = n.get("opacity")
            op_str = f"{op}" if op is not None else "—"
            txt = (n.get("text") or "")[:24]
            h_w_vp = n.get("width_vp")
            h_w_vp = h_w_vp if h_w_vp is not None else (nw / density if nw and density else 0)
            h_h_vp = nh / density if nh and density else 0
            loc = _locator(n)
            ps = n.get("parent_seq", "?")
            dp = n.get("depth", "?")
            L.append(
                f"| {idx} | {h_name} | ({nx},{ny}) | "
                f"{nw:.1f}×{nh:.1f} ({h_w_vp:.1f}×{h_h_vp:.1f}vp) | "
                f"{ntype} | {op_str} | {txt} | {loc} | {ps} | {dp} |"
            )
        L.append(f"\n> 共 {len(unh)} 项未匹配（坐标为鸿蒙px，括号内为vp值）\n")

    # =========================================================
    # 三、结构维度概览（压缩，仅诊断用）
    # =========================================================
    s4, s5, s6 = dims["S4"], dims["S5"], dims["S6"]
    L.append("## 三、结构维度概览（压缩，仅诊断用）\n")

    # S4
    L.append(f"### S4：结构层级（得分 {s4.get('score',0):.1f}）\n")
    L.append("| 指标 | Figma | 鸿蒙 | 说明 |")
    L.append("|---|---|---|---|")
    L.append(f"| 最大深度 | {s4.get('maxf','?')} | {s4.get('maxh','?')} | 设计稿/鸿蒙层级最深 |")
    L.append(f"| 深度相似度 | {s4.get('depth_sim',0):.3f} | — | depth_sim |")
    L.append(f"| 层级余弦 | {s4.get('level_cos',0):.3f} | — | level_cos |")
    L.append(f"| 父子保持率 | {s4.get('parent_pres',0):.3f} | — | "
             f"{s4.get('preserved',0)}/{s4.get('checked',0)} 项保持 |")
    L.append(f"| 分支因子 | {s4.get('fb',0):.3f} | {s4.get('hb',0):.3f} | 平均每节点子项数 |")
    L.append("")

    # S5
    L.append(f"### S5：类型分布（得分 {s5.get('score',0):.1f}）\n")
    L.append("| 类型 | Figma 数量 | 鸿蒙数量 | 差异 |")
    L.append("|---|---|---|---|")
    fc, hc = s5.get("fc", {}), s5.get("hc", {})
    for k in sorted(set(list(fc.keys()) + list(hc.keys()))):
        f_v, h_v = fc.get(k, 0), hc.get(k, 0)
        L.append(f"| {k} | {f_v} | {h_v} | {h_v - f_v:+d} |")
    L.append(f"| **合计** | **{s5.get('ftot',0)}** | **{s5.get('htot',0)}** | "
             f"{s5.get('htot',0) - s5.get('ftot',0):+d} |")
    L.append("")

    # S6
    nf, nh = s6.get("nf", 0), s6.get("nh", 0)
    L.append(f"### S6：节点数量（得分 {s6.get('score',0):.1f}）\n")
    L.append("| 指标 | 值 |")
    L.append("|---|---|")
    L.append(f"| Figma 节点总数 | {nf} |")
    L.append(f"| 鸿蒙节点总数 | {nh} |")
    L.append(f"| 节点缺失 | {nf - nh} ({(nf-nh)/nf*100 if nf else 0:.1f}%) |")
    L.append("")
    L.append("> 结构问题多需重构，agent 修改属性难修复，仅作诊断用\n")

    # =========================================================
    # 四、修复优先级（跨维度）
    # =========================================================
    L.append("## 四、修复优先级（跨维度）\n")

    # 修复优先级：按"加权收益（gap × weight）"降序 Top5
    L.append("按加权收益（gap × weight）降序 Top5：\n")
    L.append("| 优先级 | 维度 | 问题描述 | 加权收益 | 依据 |")
    L.append("|---|---|---|---|---|")
    prios = []
    for k in ["S1", "S2", "S3", "S4", "S5", "S6"]:
        sc = dims[k].get("score", 0)
        w = weights.get(k, 0)
        gap = 100 - sc
        if gap <= 5:
            continue
        prios.append((k, sc, w, gap * w))
    prios.sort(key=lambda x: -x[3])
    for i, (k, sc, w, gain) in enumerate(prios[:5], 1):
        L.append(f"| P{i} | {k} {dim_names[k]} | 得分 {sc:.1f}，距离 100 差 {100-sc:.1f} | "
                 f"{gain:.2f} | [见上方对应章节] |")
    if not prios:
        L.append("| — | 无需修复 | 各维度得分均 ≥95 | — | — |")
    L.append("")

    # 跨维度关联（规则化判定）
    L.append("跨维度关联规则化判定：\n")
    if s4.get("parent_pres", 1) < 0.5:
        L.append(f"- **S4 parent_pres={s4.get('parent_pres',0):.3f} 偏低**：父节点保持率 <50%，"
                 f"说明鸿蒙侧层级结构与 Figma 不一致，S1 的位置偏差多源于此（非单纯 padding 问题）")
    if s6.get("nf", 0) - s6.get("nh", 0) > 10:
        L.append(f"- **S6 节点缺失 {s6.get('nf',0)-s6.get('nh',0)} 个**："
                 f"鸿蒙比 Figma 少 {s6.get('nf',0)-s6.get('nh',0)} 个节点，"
                 f"与 S5 类型分布差异一致（Visual/Container 缺失）")
    fc, hc = s5.get("fc", {}), s5.get("hc", {})
    visual_diff = (fc.get("Visual", 0) - hc.get("Visual", 0))
    if visual_diff > 5:
        L.append(f"- **S5 Visual 类缺失 {visual_diff} 个**：Image/Icon 渲染缺失，"
                 f"对应 S3 非文本样式可能少项")
    if not (s4.get("parent_pres", 1) < 0.5 or s6.get("nf", 0) - s6.get("nh", 0) > 10 or visual_diff > 5):
        L.append("- 未检测到明显的跨维度关联问题")
    L.append("")

    # 修复禁忌
    L.append("修复禁忌：\n")
    L.append("1. 勿逐项改 padding/margin：S1 同源聚类组应一次性修父节点，参考位置与尺寸的同源聚类表")
    L.append("2. 勿改 IoU≥0.85 的边缘不合格项：小改即可，大改会破坏")
    L.append("3. S4/S5/S6 结构差异优先级低：结构层差异多需重构而非属性调整，")
    L.append("   agent 应优先修复 S1/S2/S3，结构差异在属性修复后重新评测")

    path.write_text("\n".join(L), encoding="utf-8")
    return path
