"""report_md.py — Markdown 报告生成模块。

将对比结果输出为 Markdown 格式的单页报告和汇总报告。

主要函数：
  write_report   — 生成单页 Markdown 对比报告
  write_summary  — 生成 Markdown 汇总报告
"""

from datetime import datetime

from .constants import DIM_NAMES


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
