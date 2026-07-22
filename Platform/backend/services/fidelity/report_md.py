"""report_md.py — Markdown 报告生成模块。

将对比结果输出为 Markdown 格式的单页报告和汇总报告。

主要函数：
  write_report             — 生成单页 Markdown 对比报告
  write_summary            — 生成 Markdown 汇总报告
  write_s1_report          — S1 位置与尺寸分维度报告
  write_s2_report          — S2 文本内容分维度报告
  write_s3_non_text_report — S3 非文本样式分维度报告
  write_s3_text_report     — S3 文本样式分维度报告
  write_structure_brief    — S4/S5/S6 结构概览报告
  write_summary_report     — 综合诊断报告（跨维度）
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
        hn = pair[1] if isinstance(pair, list) else pair.get("hn")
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



def write_report(r, out_dir):
    """生成单页 Markdown 对比报告。

    Args:
        r: compare() 返回的结果 dict
        out_dir: 输出目录

    Returns:
        生成的文件路径
    """
    N = r["N"]
    path = out_dir / f"对比报告.md"
    d = r["dims"]
    L = []
    L.append(f"# 对比报告 {N}：{r['fname']} / {r['hname']}\n")
    L.append(f"> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}")
    L.append(f"> 还原度总分：**{r['total']:.1f}**  评级：**{r['grade']}**\n")
    L.append("## 1. 概览\n")
    L.append("| 维度 | 名称 | 得分 |")
    L.append("|---|---|---|")
    for k in ["S1", "S2", "S3", "S4", "S5", "S6"]:
        L.append(f"| {k} | {DIM_NAMES[k]} | {d[k]['score']:.1f} |")
    L.append(f"\n## 2. 坐标归一化校验\n")
    L.append(f"- 尺度比：宽 {r['scale_x']:.3f} / 高 {r['scale_y']:.3f}，宽高比误差 {r['aspect_err']*100:.2f}%")
    L.append(f"- 文本锚点对齐：{r['n_anchor']} 个锚点，水平偏移 {r['align_dx']:.4f}，垂直偏移 {r['align_dy']:.4f}")
    if r['aspect_err'] > 0.02:
        L.append("- ⚠️ 宽高比误差 >2%，位置维度结果仅供参考")
    L.append(f"\n## 3. 节点匹配结果\n")
    methods = {}
    for _, _, m, _ in r["leaf_pairs"] + r["container_pairs"]:
        methods[m] = methods.get(m, 0) + 1
    L.append(f"- 配对总数：{r['n_pairs']}（{methods}）")
    L.append(f"- 未匹配 Figma 节点：{len(r['unf'])}")
    L.append(f"- 未匹配 鸿蒙 节点：{len(r['unh'])}")
    min_nodes = min(len(r['unf']) + r['n_pairs'], len(r['unh']) + r['n_pairs'])
    if r['n_pairs'] < min_nodes * 0.5 and min_nodes > 0:
        L.append(f"- ⚠️ 配对率过低（{r['n_pairs']}/{min_nodes}），S1/S3 仅按已配对样本计算，标注「样本不足」")
    L.append(f"\n## 4. 维度明细\n")
    s1 = d["S1"]
    L.append(f"### S1 位置与尺寸（{s1['score']:.1f}）\n")
    L.append(f"- 配对 {s1['total']}，合格 {s1['pass']}，合格率 {s1['score']:.1f}%，平均 IoU {s1['mean_iou']:.3f}，最大偏差 {s1['max_dev']:.4f}（≈{s1['max_dev']*100:.1f}%）")
    L.append("- 注：偏差为归一化比例（[0,1] 空间），括号内为设计稿像素近似值；文本对仅校验位置(Δx,Δy)与高度(Δh)，跳过宽度(Δw)——两端文本边界框语义不同")
    if s1["top"]:
        rw_f = r.get("rw_f", 1)
        rh_f = r.get("rh_f", 1)
        L.append("\n| Figma | 鸿蒙 | 方式 | Δx | Δy | Δw | Δh | IoU | 合格 |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        for dev, fn, hn, m, dx, dy, dw, dh, v, ok, is_text in s1["top"]:
            dw_disp = "—" if is_text else f"{dw:.4f} (≈{dw*rw_f:.1f}px)"
            L.append(f"| {fn} | {hn} | {m} | {dx:.4f} (≈{dx*rw_f:.1f}px) | {dy:.4f} (≈{dy*rh_f:.1f}px) | {dw_disp} | {dh:.4f} (≈{dh*rh_f:.1f}px) | {v:.3f} | {'✓' if ok else '✗'} |")
    s2 = d["S2"]
    L.append(f"\n### S2 文本内容（{s2['score']:.1f}）\n")
    L.append(f"- Figma 文本 {s2['f_count']}，鸿蒙文本 {s2['h_count']}，完全匹配 {s2['matched']}，近似匹配 {s2['fuzzy_count']}")
    if s2["missing"]:
        L.append(f"- 缺失文本（Figma 有/鸿蒙无，{len(s2['missing'])}）：{', '.join(list(s2['missing'])[:20])}")
    if s2["extra"]:
        L.append(f"- 多余文本（鸿蒙有/Figma 无，{len(s2['extra'])}）：{', '.join(list(s2['extra'])[:20])}")
    if s2["fuzzy"]:
        L.append("- 近似匹配：")
        for m, e, ratio in s2["fuzzy"][:10]:
            L.append(f"  - `{m}` ≈ `{e}` ({ratio:.2f})")
    s3 = d["S3"]
    L.append(f"\n### S3 样式（{s3['score']:.1f}）\n")
    L.append(f"- 非文本样式（{s3['non_text_score']:.1f}）：颜色 {s3['color_pass']}/{s3['color_items']}；透明度 {s3['op_pass']}/{s3['op_items']}；圆角 {s3['cr_pass']}/{s3['cr_items']}")
    L.append(f"- 文本样式（{s3['text_score']:.1f}）：字号 {s3['fs_pass']}/{s3['fs_items']}；字色 {s3['fc_pass']}/{s3['fc_items']}；字重 {s3['fw_pass']}/{s3['fw_items']}；截断 {s3['tr_pass']}/{s3['tr_items']}")
    L.append(f"- 评分公式：非文本 × 0.2 + 文本 × 0.8 = {s3['non_text_score']:.1f} × 0.2 + {s3['text_score']:.1f} × 0.8 = {s3['score']:.1f}")
    nd = s3.get("non_text_details", [])
    if nd:
        L.append("\n| Figma | 鸿蒙 | 背景色ΔE | 圆角差 | 透明度差 | 结果 |")
        L.append("|---|---|---|---|---|---|")
        for nt in nd:
            cl = nt.get("color")
            cr = nt.get("cornerRadius")
            op = nt.get("opacity")
            cl_s = f"{cl['de']} {'✓' if cl['ok'] else '✗'}" if cl else "—"
            cr_s = f"{cr['diff']} {'✓' if cr['ok'] else '✗'}" if cr else "—"
            op_s = f"{op['diff']} {'✓' if op['ok'] else '✗'}" if op else "—"
            fnl = nt['fn'].get('text') or nt['fn'].get('name') or '-'
            hnl = nt['hn'].get('text') or nt['hn'].get('name') or '-'
            L.append(f"| {fnl} | {hnl} | {cl_s} | {cr_s} | {op_s} | {'✓' if nt['ok'] else '✗'} |")
    s4 = d["S4"]
    L.append(f"\n### S4 结构与层级（{s4['score']:.1f}）\n")
    L.append(f"- 最大深度 Figma {s4['maxf']} / 鸿蒙 {s4['maxh']}，深度相似度 {s4['depth_sim']:.3f}")
    L.append(f"- 层级分布余弦相似度 {s4['level_cos']:.3f}")
    L.append(f"- 平均分支数 Figma {s4['fb']:.2f} / 鸿蒙 {s4['hb']:.2f}")
    L.append(f"- 父子保持率 {s4['parent_pres']:.3f}（{s4['preserved']}/{s4['checked']}）")
    s5 = d["S5"]
    L.append(f"\n### S5 类型分布（{s5['score']:.1f}）\n")
    L.append("| 类别 | Figma | 鸿蒙 | Figma占比 | 鸿蒙占比 |")
    L.append("|---|---|---|---|---|")
    for c in ["Container", "Text", "Visual", "Interactive", "Other"]:
        L.append(f"| {c} | {s5['fc'][c]} | {s5['hc'][c]} | {s5['fc'][c]/s5['ftot']:.2%} | {s5['hc'][c]/s5['htot']:.2%} |")
    s6 = d["S6"]
    L.append(f"\n### S6 节点数量（{s6['score']:.1f}）\n")
    L.append(f"- Figma 总数 {s6['nf']} / 鸿蒙总数 {s6['nh']}")
    L.append(f"\n## 5. 差异截图\n")
    L.append(f"- Figma 标注：`figma_resource_result/{N}_cleaned_annotated.png`")
    L.append(f"- 鸿蒙 标注：`harmony_resource_result/{N}_cleaned_annotated.png`")
    L.append(f"\n## 6. 结论\n")
    L.append(f"- 还原度 {r['total']:.1f}（{r['grade']}）")
    weak = sorted(["S1", "S2", "S3", "S4", "S5", "S6"], key=lambda k: d[k]["score"])[:2]
    L.append(f"- 薄弱维度：{', '.join(DIM_NAMES[w] for w in weak)}，建议优先回归。")
    path.write_text("\n".join(L), encoding="utf-8")
    return path


def write_summary(results, out_dir):
    """生成 Markdown 汇总报告。

    Args:
        results: 结果 dict 列表
        out_dir: 输出目录

    Returns:
        生成的文件路径
    """
    path = out_dir / "汇总报告.md"
    L = ["# Figma × 鸿蒙 还原度对比汇总报告\n", f"> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}\n"]
    L.append("| 页面 | Figma名 | 鸿蒙页 | 还原度 | 评级 | S1 | S2 | S3 | S4 | S5 | S6 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in results:
        d = r["dims"]
        L.append(f"| {r['N']} | {r['fname']} | {r['hname']} | {r['total']:.1f} | {r['grade']} | "
                 f"{d['S1']['score']:.0f} | {d['S2']['score']:.0f} | {d['S3']['score']:.0f} | "
                 f"{d['S4']['score']:.0f} | {d['S5']['score']:.0f} | {d['S6']['score']:.0f} |")
    w = r["weights"]
    wstr = "  ".join(f"{k}×{w[k]:.2f}" for k in ["S1","S2","S3","S4","S5","S6"])
    L.append(f"\n> 权重：{wstr}")
    L.append("> 评级：≥90 优秀 / 80-89 良好 / 70-79 一般 / <70 待改进")
    path.write_text("\n".join(L), encoding="utf-8")
    return path


def write_s1_report(r, out_dir):
    """生成 S1 位置与尺寸分维度报告（仅不合格项，客观数据）。

    供修复 agent 按需读取，避免全量报告噪音。优化点：
      - Figma/鸿蒙坐标尺寸均给出 vp 值，口径对齐（修复 px/vp 误换算）
      - Δ 同时给设计稿 px 与鸿蒙 vp 两个近似值
      - 文本对 IoU 不参与判定，标注"—"避免误读为严重错位
      - 同源问题聚类（Δx/Δy 模式相同者分组）
      - 鸿蒙节点附 locator（seq/parent_seq/depth/type 便于反查 ets）
      - 边缘不合格标记（IoU≥0.85 且 max_dev<2×tol）
      - 不含主观修复建议，纯客观数据

    Args:
        r: compare() 返回的结果 dict
        out_dir: 输出目录

    Returns:
        生成的文件路径
    """
    N = r["N"]
    path = out_dir / f"位置与尺寸报告_{N}.md"
    s1 = r["dims"]["S1"]
    rw_f = r.get("rw_f", 1)
    rh_f = r.get("rh_f", 1)
    density = _recover_density(r)
    fx, fy = _f_to_vp_factors(r, density)

    L = [f"# 位置与尺寸报告 {N}：{r['fname']} / {r['hname']}\n",
         f"> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
         f"> S1 得分：**{s1['score']:.1f}**  合格：{s1['pass']}/{s1['total']}  "
         f"平均 IoU：{s1['mean_iou']:.3f}  密度(px/vp)：{density:.3f}",
         f"> 尺度比：宽 {r.get('rw_h',1)/rw_f:.3f} / 高 {r.get('rh_h',1)/rh_f:.3f}，"
         f"宽高比误差 {r.get('aspect_err',0)*100:.2f}%\n",
         "> 仅列出不合格（✗）项，按偏差降序。坐标/尺寸同时给出 **设计稿px** 与 **鸿蒙vp**；"
         "Δ 同时给设计稿px 与 鸿蒙vp 近似值。文本对 IoU 标注为「—」（不参与判定）。\n"]

    fails = [t for t in s1["top"] if not t[9]]
    if not fails:
        L.append("无不合格项。")
        path.write_text("\n".join(L), encoding="utf-8")
        return path

    L += ["## 不合格组件明细\n",
          "| 编号 | Figma组件 | Figma坐标(x,y) | Figma尺寸(w×h) | "
          "鸿蒙节点 | 鸿蒙坐标(x,y) | 鸿蒙尺寸(w×h) | Δx | Δy | Δh | IoU | locator |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]

    for idx, t in enumerate(fails, 1):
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
        iou_disp = "—" if is_text else f"{v:.3f}"
        L.append(
            f"| {idx} | {f_name} | ({f_x},{f_y}) ({f_x*fx:.1f},{f_y*fy:.1f}vp) | "
            f"{f_w:.1f}×{f_h:.1f} ({f_w*fx:.1f}×{f_h*fy:.1f}vp) | "
            f"{h_name} | ({h_x},{h_y}) | "
            f"{h_w:.1f}×{h_h:.1f} ({h_w_vp:.1f}×{h_h_vp:.1f}vp) | "
            f"{dx:.4f} (≈{dx_px:.1f}px/{dx_vp:.1f}vp) | "
            f"{dy:.4f} (≈{dy_px:.1f}px/{dy_vp:.1f}vp) | "
            f"{dh:.4f} (≈{dh*rh_f:.1f}px/{dh_vp:.1f}vp) | {iou_disp} | {_locator(hn)} |"
        )
    L.append(f"\n> 共 {len(fails)} 项不合格（文本对仅校验 Δx/Δy/Δh，跳过 Δw）")

    # 边缘不合格
    L += ["\n## 边缘不合格项（接近合格，建议小改）\n",
          "| 编号 | Figma组件 | 鸿蒙节点 | IoU | max_dev | 阈值 |",
          "|---|---|---|---|---|---|"]
    edge = 0
    for idx, t in enumerate(fails, 1):
        max_dev, fn, hn, m, dx, dy, dw, dh, v, _ok, is_text = t
        tol = POS_TOL if is_text else max(POS_TOL, SIZE_TOL)
        if v >= 0.85 and max_dev < 2 * tol:
            L.append(f"| {idx} | {_node_name(fn)} | {_node_name(hn)} | {v:.3f} | {max_dev:.4f} | {tol:.3f} |")
            edge += 1
    if edge == 0:
        L.append("| — | — | — | — | — | — |")
    L.append(f"\n> 共 {edge} 项边缘不合格")

    # 同源聚类
    L += ["\n## 同源问题聚类\n",
          "> 按主要偏差维度（Δx/Δy/Δh/Δw）与数量级分组，便于一次性修复而非逐项改。\n"]
    groups = {}
    for idx, t in enumerate(fails, 1):
        max_dev, fn, hn, m, dx, dy, dw, dh, v, _ok, is_text = t
        cands = [("Δx", dx), ("Δy", dy), ("Δh", dh)]
        if not is_text:
            cands.append(("Δw", dw))
        dim, val = max(cands, key=lambda x: x[1])
        bucket = round(val * 20)
        groups.setdefault((dim, bucket), []).append((idx, hn))
    L += ["| 聚类ID | 主偏差 | 量级桶 | 项数 | 编号清单 | 共性特征 |",
          "|---|---|---|---|---|---|"]
    for gid, (key, items) in enumerate(sorted(groups.items(), key=lambda x: -len(x[1])), 1):
        dim, bucket = key
        ids = ", ".join(str(i[0]) for i in items[:10])
        if len(items) > 10:
            ids += f" ... (+{len(items)-10})"
        feat = f"{items[0][1].get('type','?')} 类节点，主偏差 {dim}≈{bucket*0.05:.2f}"
        L.append(f"| G{gid} | {dim} | ~{bucket*0.05:.2f} | {len(items)} | {ids} | {feat} |")
    L.append("\n> 建议：同组项目根因相近，应一次性修父节点布局/间距，"
             "而非逐项改子节点属性（避免之前 padding 12↔10 循环）")

    path.write_text("\n".join(L), encoding="utf-8")
    return path


# ============================================================
# S2: 文本内容
# ============================================================

def write_s2_report(r, out_dir):
    """生成 S2 文本内容分维度报告。

    输出缺失/多余文本清单 + locator（便于 agent 反查 ets 节点）。
    """
    N = r["N"]
    path = out_dir / f"文本内容报告_{N}.md"
    s2 = r["dims"]["S2"]

    L = [f"# 文本内容报告 {N}：{r['fname']} / {r['hname']}\n",
         f"> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
         f"> S2 得分：**{s2['score']:.2f}**  Figma文本：{s2['f_count']}  "
         f"鸿蒙文本：{s2['h_count']}  匹配：{s2['matched']}  模糊：{s2['fuzzy_count']}\n",
         "> 评估文本内容一致性。缺失文本需在鸿蒙侧补回。\n"]

    # 缺失
    missing = s2.get("missing", [])
    L.append("## 缺失文本清单（Figma 有，鸿蒙无）\n")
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
        L.append(f"\n> 共 {len(missing)} 项缺失文本")

    # 多余
    extra = s2.get("extra", [])
    L.append("\n## 多余文本清单（鸿蒙有，Figma 无）\n")
    if not extra:
        L.append("无多余文本。\n")
    else:
        L.append("| 编号 | 鸿蒙文本 |")
        L.append("|---|---|")
        for i, t in enumerate(extra, 1):
            L.append(f"| {i} | {t} |")
        L.append(f"\n> 共 {len(extra)} 项多余文本")

    # 匹配统计
    L.append(f"\n## 匹配统计\n"
             f"> {s2['matched']} 项文本已匹配（含精确/模糊），内容一致。"
             f"文本样式差异见 [样式报告-文本_{N}.md](./样式报告-文本_{N}.md)。")

    path.write_text("\n".join(L), encoding="utf-8")
    return path


# ============================================================
# S3 非文本: 样式
# ============================================================

def write_s3_non_text_report(r, out_dir):
    """生成 S3 非文本样式分维度报告（颜色/圆角/透明度）。"""
    N = r["N"]
    path = out_dir / f"样式报告-非文本_{N}.md"
    s3 = r["dims"]["S3"]

    L = [f"# 样式报告-非文本 {N}：{r['fname']} / {r['hname']}\n",
         f"> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
         f"> S3 非文本得分：**{s3.get('non_text_score', 0):.1f}**  "
         f"样式项：{s3.get('color_items',0)}  颜色合格：{s3.get('color_pass',0)}/"
         f"{s3.get('color_items',0)}  圆角合格：{s3.get('cr_pass',0)}/{s3.get('cr_items',0)}  "
         f"透明度合格：{s3.get('op_pass',0)}/{s3.get('op_items',0)}\n",
         "> 仅列出非文本节点的样式不合格项。\n"]

    details = s3.get("non_text_details", [])
    fails = []
    for d in details:
        bad = []
        c = d.get("color")
        if c and not c.get("ok", True):
            bad.append(("颜色", c.get("f_val"), c.get("h_val"), f"ΔE={c.get('de',0):.1f}"))
        cr = d.get("cornerRadius")
        if cr and not cr.get("ok", True):
            bad.append(("圆角", cr.get("f_val"), cr.get("h_val"), f"diff={cr.get('diff',0):.1f}"))
        op = d.get("opacity")
        if op and not op.get("ok", True):
            bad.append(("透明度", op.get("f_val"), op.get("h_val"), f"diff={op.get('diff',0):.2f}"))
        if bad:
            fails.append((d, bad))

    if not fails:
        L.append("无不合格项。")
        path.write_text("\n".join(L), encoding="utf-8")
        return path

    L += ["## 不合格组件明细\n",
          "| 编号 | Figma组件 | 鸿蒙节点 | IoU | 样式类型 | Figma值 | 鸿蒙值 | 差异 | locator |",
          "|---|---|---|---|---|---|---|---|---|"]
    for idx, (d, bads) in enumerate(fails, 1):
        fn, hn = d.get("fn", {}), d.get("hn", {})
        iou = d.get("iou", 0)
        for stype, fval, hval, diff in bads:
            L.append(f"| {idx} | {_node_name(fn)} | {_node_name(hn)} | {iou:.3f} | "
                     f"{stype} | {fval} | {hval} | {diff} | {_locator(hn)} |")

    L.append(f"\n> 共 {len(fails)} 个节点存在样式不合格")

    # 聚类：按样式类型 + 差异模式
    L += ["\n## 同源问题聚类\n",
          "| 聚类ID | 样式类型 | 差异模式 | 项数 | 编号 |",
          "|---|---|---|---|---|"]
    clusters = {}
    for idx, (d, bads) in enumerate(fails, 1):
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

    path.write_text("\n".join(L), encoding="utf-8")
    return path


# ============================================================
# S3 文本: 样式
# ============================================================

def write_s3_text_report(r, out_dir):
    """生成 S3 文本样式分维度报告（fontSize/fontColor/fontWeight/truncation）。"""
    N = r["N"]
    path = out_dir / f"样式报告-文本_{N}.md"
    s3 = r["dims"]["S3"]

    L = [f"# 样式报告-文本 {N}：{r['fname']} / {r['hname']}\n",
         f"> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
         f"> S3 文本得分：**{s3.get('text_score', 0):.2f}**  "
         f"文本样式项：{len(s3.get('text_details', []))}\n",
         "> 仅列出文本节点样式不合格项（fontSize/fontColor/fontWeight/truncation）。\n"]

    details = s3.get("text_details", [])
    fails = []
    for d in details:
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
            fails.append((d, bad))

    if not fails:
        L.append("无不合格项。")
        path.write_text("\n".join(L), encoding="utf-8")
        return path

    L += ["## 不合格文本样式明细\n",
          "| 编号 | Figma文本 | 鸿蒙文本 | IoU | 样式类型 | Figma值 | 鸿蒙值 | 差异 | locator |",
          "|---|---|---|---|---|---|---|---|---|"]
    for idx, (d, bads) in enumerate(fails, 1):
        fn, hn = d.get("fn", {}), d.get("hn", {})
        iou = d.get("iou", 0)
        for stype, fval, hval, diff in bads:
            L.append(f"| {idx} | {_node_name(fn)} | {_node_name(hn)} | {iou:.3f} | "
                     f"{stype} | {fval} | {hval} | {diff} | {_locator(hn)} |")
    L.append(f"\n> 共 {len(fails)} 个文本节点存在样式不合格")

    path.write_text("\n".join(L), encoding="utf-8")
    return path


# ============================================================
# 结构概览（S4/S5/S6）
# ============================================================

def write_structure_brief(r, out_dir):
    """生成 S4/S5/S6 结构概览报告（压缩版，不含明细）。"""
    N = r["N"]
    path = out_dir / f"结构概览报告_{N}.md"
    s4, s5, s6 = r["dims"]["S4"], r["dims"]["S5"], r["dims"]["S6"]

    L = [f"# 结构概览报告 {N}：{r['fname']} / {r['hname']}\n",
         f"> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
         "> 结构维度（S4 层级/S5 类型分布/S6 节点数量）压缩概览，不含明细。"
         "结构问题多需重构，agent 修改属性难修复，仅作诊断用。\n",
         "## 维度得分汇总\n",
         "| 维度 | 名称 | 得分 | 权重 |",
         "|---|---|---|---|"]
    weights = r.get("weights", {})
    L.append(f"| S4 | 结构层级 | {s4.get('score',0):.1f} | {weights.get('S4',0)} |")
    L.append(f"| S5 | 类型分布 | {s5.get('score',0):.1f} | {weights.get('S5',0)} |")
    L.append(f"| S6 | 节点数量 | {s6.get('score',0):.1f} | {weights.get('S6',0)} |")

    # S4
    L += [f"\n## S4 结构层级（得分 {s4.get('score',0):.1f}）\n",
          "| 指标 | 值 | 说明 |",
          "|---|---|---|"]
    L.append(f"| Figma 最大深度 | {s4.get('maxf','?')} | 设计稿层级最深 |")
    L.append(f"| 鸿蒙最大深度 | {s4.get('maxh','?')} | 鸿蒙层级最深 |")
    L.append(f"| 深度相似度 | {s4.get('depth_sim',0):.3f} | depth_sim |")
    L.append(f"| 层级余弦 | {s4.get('level_cos',0):.3f} | level_cos |")
    L.append(f"| 父节点保持率 | {s4.get('parent_pres',0):.3f} | "
              f"{s4.get('preserved',0)}/{s4.get('checked',0)} 项保持 |")
    L.append(f"| Figma 分支因子 | {s4.get('fb',0):.3f} | 平均每节点子项数 |")
    L.append(f"| 鸿蒙分支因子 | {s4.get('hb',0):.3f} | 平均每节点子项数 |")

    # S5
    L += [f"\n## S5 类型分布（得分 {s5.get('score',0):.1f}）\n",
          "| 类型 | Figma 数量 | 鸿蒙数量 | 差异 |",
          "|---|---|---|---|"]
    fc, hc = s5.get("fc", {}), s5.get("hc", {})
    for k in sorted(set(list(fc.keys()) + list(hc.keys()))):
        f_v, h_v = fc.get(k, 0), hc.get(k, 0)
        L.append(f"| {k} | {f_v} | {h_v} | {h_v - f_v:+d} |")
    L.append(f"| **合计** | **{s5.get('ftot',0)}** | **{s5.get('htot',0)}** | "
             f"{s5.get('htot',0) - s5.get('ftot',0):+d} |")

    # S6
    L += [f"\n## S6 节点数量（得分 {s6.get('score',0):.1f}）\n",
          "| 指标 | 值 |",
          "|---|---|"]
    nf, nh = s6.get("nf", 0), s6.get("nh", 0)
    L.append(f"| Figma 节点总数 | {nf} |")
    L.append(f"| 鸿蒙节点总数 | {nh} |")
    L.append(f"| 节点缺失 | {nf - nh} ({(nf-nh)/nf*100 if nf else 0:.1f}%) |")

    path.write_text("\n".join(L), encoding="utf-8")
    return path


# ============================================================
# 综合诊断（跨维度）
# ============================================================

def write_summary_report(r, out_dir):
    """生成综合诊断报告（跨维度优先级 + 关联 + 禁忌）。"""
    N = r["N"]
    path = out_dir / f"综合诊断报告_{N}.md"
    dims = r["dims"]
    weights = r.get("weights", {})
    total = r.get("total", 0)
    grade = r.get("grade", "")
    density = _recover_density(r)

    L = [f"# 综合诊断报告 {N}：{r['fname']} / {r['hname']}\n",
         f"> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
         f"> 综合得分：**{total:.2f}**（{grade}）  密度(px/vp)：{density:.3f}\n",
         "> 本报告汇总六维度得分，并给出修复优先级与跨维度关联。"
         "agent 修复时应优先看本报告的「修复优先级」。\n",
         "## 六维度得分\n",
         "| 维度 | 名称 | 得分 | 权重 | 加权 | 状态 | 分维度报告 |",
         "|---|---|---|---|---|---|---|"]
    dim_names = {"S1": "位置与尺寸", "S2": "文本内容", "S3": "样式",
                 "S4": "结构层级", "S5": "类型分布", "S6": "节点数量"}
    reports_map = {
        "S1": f"[位置与尺寸报告_{N}.md](./位置与尺寸报告_{N}.md)",
        "S2": f"[文本内容报告_{N}.md](./文本内容报告_{N}.md)",
        "S3": f"[样式报告-非文本_{N}.md](./样式报告-非文本_{N}.md) / "
              f"[样式报告-文本_{N}.md](./样式报告-文本_{N}.md)",
        "S4": "本报告",
        "S5": "本报告",
        "S6": "本报告",
    }
    for k in ["S1", "S2", "S3", "S4", "S5", "S6"]:
        sc = dims[k].get("score", 0)
        w = weights.get(k, 0)
        status = "优秀" if sc >= 90 else "良好" if sc >= 80 else "一般" if sc >= 70 else "待改进"
        L.append(f"| {k} | {dim_names[k]} | {sc:.1f} | {w} | {sc*w:.2f} | {status} | {reports_map[k]} |")
    L.append(f"| **合计** | | | **1.00** | **{total:.2f}** | {grade} | |")

    # 修复优先级：按"权重 × 缺失分"排序
    L += ["\n## 修复优先级（按加权收益降序）\n",
          "| 优先级 | 维度 | 问题描述 | 加权收益 | 依据 |",
          "|---|---|---|---|---|"]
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
                 f"{gain:.2f} | [见分维度报告] |")

    # 跨维度关联（规则化：S4 parent_pres 低 + S1 多项 ✗ → 结构问题）
    L += ["\n## 跨维度关联（规则化判定）\n"]
    s4 = dims.get("S4", {})
    s5 = dims.get("S5", {})
    s6 = dims.get("S6", {})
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

    L += ["\n## 修复禁忌（勿做）\n",
          "1. 勿逐项改 padding/margin：S1 同源聚类组应一次性修父节点，参考位置与尺寸报告的同源聚类表",
          "2. 勿改 IoU≥0.85 的边缘不合格项：小改即可，大改会破坏",
          "3. 勿尝试修 S4/S5/S6：结构层差异需重构，agent 修改属性无效"]

    path.write_text("\n".join(L), encoding="utf-8")
    return path
