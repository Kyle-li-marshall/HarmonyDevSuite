"""report_html.py — HTML 报告生成模块。

将对比结果输出为交互式 HTML 报告，包含：
  - 六维度雷达图 + 得分卡片
  - 组件对比可视化（合格/不合格/缺失）
  - 各维度配对明细表格（可折叠、分页、点击弹窗）
  - Tab 切换壳（iframe 隔离去噪/原始/叶子三份报告）

主要函数：
  write_html_report      — 生成单页 HTML 对比报告
  write_html_summary     — 生成 HTML 汇总报告
  build_tab_shell        — 生成单页 Tab 切换壳
  build_summary_tab_shell — 生成汇总 Tab 切换壳
"""

import os
import math
import statistics
import html as html_mod
import json
from pathlib import Path
from datetime import datetime

from .constants import (
    POS_TOL, SIZE_TOL, IOU_MATCH, COLOR_DE,
    OPACITY_TOL, FONT_SIZE_TOL, FONT_WEIGHT_TOL, TEXT_FUZZY,
    DIM_NAMES, WEIGHTS, DECO_TYPES,
    figma_category, harmony_category,
    figma_super_category, harmony_super_category,
)
from .scorer import grade
from .matcher import iou as calc_iou


# ============================================================
# HTML 辅助函数
# ============================================================

def _esc(s):
    """HTML 转义。"""
    return html_mod.escape(str(s)) if s is not None else ""


def _css_color(h, alpha_first=False):
    """将 hex 颜色字符串转换为 CSS 兼容格式。

    鸿蒙端 #AARRGGBB 格式会被 CSS 误解为 #RRGGBBAA，
    统一转换为 rgba() 格式以正确显示。
    """
    if not h or not isinstance(h, str):
        return ""
    h = h.strip()
    if not h.startswith("#"):
        return ""
    p = h[1:]
    try:
        if len(p) == 6:
            return h  # #RRGGBB, CSS 原生支持
        elif len(p) == 8:
            if alpha_first:
                a, r, g, b = int(p[0:2], 16), int(p[2:4], 16), int(p[4:6], 16), int(p[6:8], 16)
            else:
                r, g, b, a = int(p[0:2], 16), int(p[2:4], 16), int(p[4:6], 16), int(p[6:8], 16)
            return f"rgba({r},{g},{b},{a/255:.3f})"
    except ValueError:
        pass
    return h


def _node_label(n):
    """获取节点显示标签（优先文本，其次名称）。"""
    name = n.get("name", "") or ""
    text = n.get("text", "") or ""
    if text:
        return text
    return (name or "-").strip()


def _node_display_label(n):
    """获取节点显示标签（文本节点显示文本内容，非文本节点显示组件类型）。

    用于配对明细表中 Figma 节点列的展示。
    """
    text = n.get("text", "") or ""
    if text:
        return text
    return n.get("type", "-") or "-"


def _table_label(n):
    """获取表格中使用的标签（类型名不显示）。"""
    label = _node_label(n)
    if label and label == n.get("type", ""):
        return "-"
    return label


def _box_pct(n):
    """提取节点的对齐前归一化坐标百分比字符串（用于弹框图片上绘制框）。

    使用 ox/oy/ow/oh（对齐前坐标），与截图实际位置一致。
    nx/ny 是对齐后坐标，仅用于评分逻辑，不用于图片绘制。
    """
    ox, oy, ow, oh = n.get("ox"), n.get("oy"), n.get("ow"), n.get("oh")
    if ox is None or ow is None or ow <= 0 or oh is None or oh <= 0:
        return "", "", "", ""
    return f"{ox*100:.6f}", f"{oy*100:.6f}", f"{ow*100:.6f}", f"{oh*100:.6f}"


def _pair_data_attrs(fn, hn, idx, ok, iou):
    """生成配对行的 data-* 属性字符串（用于弹窗定位框）。

    data-fx/fy/fw/fh 和 data-hx/hy/hw/hh 使用 ox/oy（对齐前坐标），
    与弹框图片实际位置一致。IoU 用 ox/oy 重算，与绘制的框一致。
    """
    fx, fy, fw, fh = _box_pct(fn)
    hx, hy, hw, hh = _box_pct(hn)
    fnx = f"{fn['ox']:.6f}" if fn.get("ox") is not None else ""
    fny = f"{fn['oy']:.6f}" if fn.get("oy") is not None else ""
    fnw = f"{fn['ow']:.6f}" if fn.get("ow") is not None else ""
    fnh = f"{fn['oh']:.6f}" if fn.get("oh") is not None else ""
    hnx = f"{hn['ox']:.6f}" if hn.get("ox") is not None else ""
    hny = f"{hn['oy']:.6f}" if hn.get("oy") is not None else ""
    hnw = f"{hn['ow']:.6f}" if hn.get("ow") is not None else ""
    hnh = f"{hn['oh']:.6f}" if hn.get("oh") is not None else ""
    # 用对齐前坐标(ox/oy)重算IoU，与弹框中绘制的框一致
    if fn.get("ox") is not None and hn.get("ox") is not None:
        disp_iou = calc_iou((fn["ox"], fn["oy"], fn["ow"], fn["oh"]),
                            (hn["ox"], hn["oy"], hn["ow"], hn["oh"]))
    else:
        disp_iou = iou
    return (f"data-idx='{idx}' data-ok='{1 if ok else 0}' "
            f"data-fx='{fx}' data-fy='{fy}' data-fw='{fw}' data-fh='{fh}' "
            f"data-hx='{hx}' data-hy='{hy}' data-hw='{hw}' data-hh='{hh}' "
            f"data-fnx='{fnx}' data-fny='{fny}' data-fnw='{fnw}' data-fnh='{fnh}' "
            f"data-hnx='{hnx}' data-hny='{hny}' data-hnw='{hnw}' data-hnh='{hnh}' "
            f"data-iou='{disp_iou:.3f}'")


def _single_data_attrs(node, idx, ok, side):
    """生成单节点行的 data-* 属性字符串（缺失/多余节点）。"""
    bx, by, bw, bh = _box_pct(node)
    if side == 'f':
        return (f"data-idx='{idx}' data-ok='{1 if ok else 0}' "
                f"data-fx='{bx}' data-fy='{by}' data-fw='{bw}' data-fh='{bh}' "
                f"data-hx='' data-hy='' data-hw='' data-hh='' data-iou='0'")
    return (f"data-idx='{idx}' data-ok='{1 if ok else 0}' "
            f"data-fx='' data-fy='' data-fw='' data-fh='' "
            f"data-hx='{bx}' data-hy='{by}' data-hw='{bw}' data-hh='{bh}' data-iou='0'")


def _rel_img(target, source_dir):
    """计算图片相对于输出目录的相对路径。"""
    return os.path.relpath(str(target), str(source_dir)).replace("\\", "/")


def _resolve_asset(assets_dir, n: int, default_ext: str = ".png"):
    """Return the actual asset path for index N under `assets_dir`.

    The fidelity pipeline writes screenshots to ``assets/<N><ext>`` where
    ``ext`` follows the source screenshot's actual extension (e.g. Harmony
    screenshots from hdc are ``.png``, so the file is ``1.png``, not
    ``1.jpeg``). Callers previously hard-coded ``.jpeg`` for Harmony and
    ``.png`` for Figma, which broke whenever the source screenshot used a
    different extension — the HTML referenced a non-existent file.

    This helper tries the caller-supplied ``default_ext`` first, then falls
    back to any other common image extension actually present on disk. If
    nothing matches it returns the default-ext path (preserving legacy
    behaviour for missing assets so the <img> still renders its alt text).
    """
    if assets_dir is None:
        return Path(f"{n}{default_ext}")
    base = Path(assets_dir)
    candidates = [base / f"{n}{default_ext}"]
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        cand = base / f"{n}{ext}"
        if cand not in candidates:
            candidates.append(cand)
    for cand in candidates:
        if cand.exists():
            return cand
    return candidates[0]


def _build_pair_list(leaf_pairs, container_pairs, rw_f=1, rh_f=1):
    """构建配对列表，计算每对的偏差和合格状态。

    使用 ox/oy/ow/oh（对齐前归一化坐标）计算偏差，与弹框图片上绘制的框一致。
    偏差同时换算为设计稿像素近似值（× rw_f / rh_f）便于直观理解。
    """
    pairs = []
    for i, (fn, hn, method, v) in enumerate(leaf_pairs + container_pairs):
        is_text = method.startswith("text")
        dx = abs(fn["ox"] - hn["ox"]) if fn.get("ox") is not None and hn.get("ox") is not None else None
        dy = abs(fn["oy"] - hn["oy"]) if fn.get("oy") is not None and hn.get("oy") is not None else None
        dw = abs(fn["ow"] - hn["ow"]) if fn.get("ow") is not None and hn.get("ow") is not None else None
        dh = abs(fn["oh"] - hn["oh"]) if fn.get("oh") is not None and hn.get("oh") is not None else None
        # 用对齐前坐标(ox/oy)重算IoU，与弹框中绘制的框一致
        if fn.get("ox") is not None and hn.get("ox") is not None:
            disp_iou = calc_iou((fn["ox"], fn["oy"], fn["ow"], fn["oh"]),
                                (hn["ox"], hn["oy"], hn["ow"], hn["oh"]))
        else:
            disp_iou = v
        if is_text:
            ok = dx <= POS_TOL and dy <= POS_TOL and dh <= SIZE_TOL
        else:
            ok = dx <= POS_TOL and dy <= POS_TOL and dw <= SIZE_TOL and dh <= SIZE_TOL
        # 每项偏差关联对应的参考画布尺寸（水平→rw_f，垂直→rh_f）用于像素换算
        checks = [("Δx", dx, POS_TOL, rw_f), ("Δy", dy, POS_TOL, rh_f)]
        if not is_text:
            checks.append(("Δw", dw, SIZE_TOL, rw_f))
        checks.append(("Δh", dh, SIZE_TOL, rh_f))
        parts = []
        for name, val, tol, ref in checks:
            if val is None:
                continue
            passed = val <= tol
            parts.append(f"{name}={val:.4f}(≈{val*ref:.1f}px){'≤' if passed else '>'}{tol}{'✓' if passed else '✗'}")
        detail = "；".join(parts)
        if ok:
            reason = f"合格：位置与尺寸均在容差内。{detail}"
        else:
            reason = f"不合格：以下指标超出容差。{detail}"
        _method_cn = {"text": "文本精确匹配", "text-fuzzy": "文本模糊匹配",
                      "spatial-leaf": "空间IoU匹配", "spatial-container": "空间IoU匹配"}.get(method, method)
        pairs.append({
            "idx": i + 1, "method": _method_cn, "is_text": is_text,
            "fn": fn, "hn": hn, "iou": disp_iou,
            "dx": dx, "dy": dy, "dw": dw, "dh": dh, "ok": ok,
            "dx_px": dx * rw_f if dx is not None else None,
            "dy_px": dy * rh_f if dy is not None else None,
            "dw_px": dw * rw_f if dw is not None else None,
            "dh_px": dh * rh_f if dh is not None else None,
            "reason": reason,
        })
    return pairs


def _build_all_nodes(fnodes, hnodes, leaf_pairs, container_pairs):
    """构建 Figma/鸿蒙全量节点列表，关联匹配信息、IoU、合格状态。

    合格判断：已匹配到对端组件即为合格，未匹配为不合格。
    组件编号：使用匹配对端在 all_f/all_h 列表中的行索引（与 # 列一致）。

    Returns:
        (all_f, all_h) — all_f 为 Figma 全量节点列表，all_h 为鸿蒙全量节点列表。
        每个元素为 dict，包含 node/matched/对端行索引/iou/qualified 字段。
    """
    # 建立 seq → 匹配信息 的映射
    f_match = {}
    h_match = {}
    for fn, hn, method, iou in leaf_pairs + container_pairs:
        f_match[fn["seq"]] = {"hn": hn, "iou": iou}
        h_match[hn["seq"]] = {"fn": fn, "iou": iou}

    all_f = []
    # 临时记录 seq → all_f 行索引 的映射，供鸿蒙侧查找
    f_seq_to_idx = {}
    for n in fnodes:
        if n.get("nx") is None or n["depth"] < 1 or n["type"] in DECO_TYPES:
            continue
        m = f_match.get(n["seq"])
        cat = figma_super_category(n)
        matched = m is not None
        qualified = matched
        row_idx = len(all_f)
        all_f.append({
            "node": n, "matched": matched,
            "h_seq": m["hn"]["seq"] if m else None,
            "iou": m["iou"] if m else 0.0,
            "qualified": qualified,
            "cat": cat,
        })
        f_seq_to_idx[n["seq"]] = row_idx

    all_h = []
    # 临时记录 seq → all_h 行索引 的映射，供查找
    h_seq_to_idx = {}
    for n in hnodes:
        if n.get("nx") is None or n["depth"] < 1:
            continue
        m = h_match.get(n["seq"])
        cat = harmony_super_category(n)
        matched = m is not None
        qualified = matched
        row_idx = len(all_h)
        all_h.append({
            "node": n, "matched": matched,
            "f_seq": m["fn"]["seq"] if m else None,
            "iou": m["iou"] if m else 0.0,
            "qualified": qualified,
            "cat": cat,
        })
        h_seq_to_idx[n["seq"]] = row_idx

    # 将 h_seq / f_seq（seq 序号）替换为对端行索引
    for item in all_f:
        h_seq = item["h_seq"]
        item["h_idx"] = h_seq_to_idx.get(h_seq) if h_seq is not None else None
    for item in all_h:
        f_seq = item["f_seq"]
        item["f_idx"] = f_seq_to_idx.get(f_seq) if f_seq is not None else None

    return all_f, all_h


# ============================================================
# CSS 样式常量
# ============================================================

_HTML_CSS = """
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;background:#f0f2f5;color:#1a1a2e;line-height:1.6}
header{position:relative;background:linear-gradient(135deg,#667eea,#764ba2);color:#fff;padding:18px 28px;margin:16px 20px 0;border-radius:14px;box-shadow:0 2px 12px rgba(0,0,0,.05)}
header h1{font-size:18px;margin-bottom:6px}
.meta{font-size:13px;opacity:.75;margin-left:auto}
.score-row{display:flex;gap:16px;align-items:center;margin-top:20px}
.total-score{font-size:32px;font-weight:800;line-height:1}
.stars{font-size:22px;letter-spacing:3px;line-height:1}
.stars .star-empty{opacity:.25}
section{background:#fff;margin:16px 20px;padding:22px 28px;border-radius:14px;box-shadow:0 2px 12px rgba(0,0,0,.05)}
h2{font-size:18px;margin-bottom:16px;padding-bottom:10px;border-bottom:2px solid #eef0f4;color:#333}
.dim-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
.dim-card{padding:14px 16px;border-radius:10px;background:#f8f9fb;border-left:4px solid #667eea}
.dim-card .label{font-size:12px;color:#636e72;margin-bottom:4px}
.dim-card .value{font-size:26px;font-weight:700;color:#2d3436}
.dim-card .bar{height:6px;border-radius:3px;background:#e0e0e0;margin-top:8px;overflow:hidden}
.dim-card .bar-fill{height:100%;border-radius:3px}
.dim-layout{display:flex;gap:24px;align-items:center;flex-wrap:wrap}
.dim-layout .dim-left{flex:1 1 56%;min-width:300px}
.dim-layout .dim-left .dim-grid{grid-template-columns:repeat(2,1fr)}
.dim-layout .dim-right{flex:1 1 40%;min-width:280px;display:flex;flex-direction:column;align-items:center;justify-content:center}
.radar-svg{width:100%;max-width:340px;height:auto}
.radar-cap{text-align:center;font-size:13px;color:#636e72;margin-top:4px}
.basis-box{background:#f8f9fb;border-radius:10px;padding:16px 20px;font-size:14px;color:#444}
.basis-box ul{margin-left:20px;margin-top:6px}
.basis-box li{margin-bottom:4px}
.basis-box code{background:#eef;padding:1px 5px;border-radius:3px;font-size:12px}
.controls{display:flex;gap:8px;margin-bottom:14px;flex-wrap:wrap}
.controls button{padding:6px 14px;border:1px solid #ddd;border-radius:8px;background:#fff;cursor:pointer;font-size:13px;transition:all .15s}
.controls button:hover{border-color:#667eea}
.controls button.active{background:#667eea;color:#fff;border-color:#667eea}
.th-filter{cursor:pointer;user-select:none;position:relative}
.th-filter:hover{background:#eef0f4}
.th-filter.active{background:#667eea;color:#fff}
.th-filter .th-filter-arrow{display:inline-block;margin-left:4px;font-size:10px;opacity:.6}
.th-filter .th-filter-menu{position:absolute;top:100%;left:0;background:#fff;border:1px solid #ddd;border-radius:6px;box-shadow:0 4px 12px rgba(0,0,0,.12);z-index:200;display:none;min-width:120px}
.th-filter .th-filter-menu.show{display:block}
.th-filter-menu div{padding:6px 12px;cursor:pointer;font-size:13px;font-weight:400;white-space:nowrap}
.th-filter-menu div:hover{background:#f0f0f0}
.th-filter-menu div.checked{background:#667eea;color:#fff}
.th-filter .th-help{pointer-events:none}
.image-compare{display:flex;gap:18px;align-items:flex-start}
.image-panel{flex:1;min-width:0}
.image-panel h3{text-align:center;font-size:14px;margin-bottom:8px;color:#555}
.image-wrap{position:relative;display:inline-block;width:100%;border:1px solid #ddd;border-radius:6px;overflow:hidden}
.image-wrap img{display:block;width:100%;height:auto}
.box{position:absolute;border:2px solid;border-radius:2px;cursor:pointer;transition:opacity .15s}
.box.pass{border-color:#00b894;background:rgba(0,184,148,.12)}
.box.fail{border-color:#e74c3c;background:rgba(231,76,60,.15)}
.box.text-match{border-style:solid}
.box.spatial-match{border-style:dashed}
.box.missing-f{border-color:#e67e22;background:rgba(230,126,18,.12);border-style:dotted}
.box.missing-h{border-color:#9b59b6;background:rgba(155,89,182,.12);border-style:dotted}
.box-num{position:absolute;top:-1px;left:-1px;background:rgba(0,0,0,.72);color:#fff;font-size:10px;padding:1px 5px;border-radius:0 0 4px 0;font-weight:600}
.box.hidden{display:none}
tr.filter-hidden{display:none !important}
.legend{display:flex;gap:18px;margin-top:14px;font-size:13px;flex-wrap:wrap}
.legend-item{display:flex;align-items:center;gap:6px}
.legend-color{width:18px;height:14px;border:2px solid;border-radius:2px}
table{width:100%;border-collapse:collapse;font-size:13px;margin-top:8px}
th,td{padding:7px 10px;text-align:left;border-bottom:1px solid #eef0f4;white-space:nowrap}
th{background:#f8f9fb;font-weight:600;position:sticky;top:0;z-index:1}
.table-wrap{overflow-x:auto;-webkit-overflow-scrolling:touch;margin-top:8px}
td.text-cell{white-space:nowrap;max-width:200px;overflow:hidden;text-overflow:ellipsis}
tr:hover{background:#f8f9fb}
tr.row-fail{background:rgba(231,76,60,.04)}
.badge{display:inline-block;padding:2px 8px;border-radius:10px;font-size:11px;font-weight:600}
.badge-pass{background:#d4f5e9;color:#00875a}
.badge-fail{background:#ffe0e0;color:#c0392b}
.badge-method{background:#eef0f4;color:#555}
.detail-grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.detail-card{background:#f8f9fb;border-radius:10px;padding:14px 18px}
.detail-card h4{font-size:14px;margin-bottom:8px;color:#333}
.detail-card ul{margin-left:18px;font-size:13px}
.detail-card li{margin-bottom:3px;color:#555}
.bar-chart{display:flex;align-items:flex-end;gap:6px;height:120px;margin-top:12px;padding-bottom:24px;border-bottom:2px solid #ddd;position:relative}
.bar-col{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%}
.bar-col .bar{width:80%;border-radius:4px 4px 0 0;min-height:2px}
.bar-col .label{font-size:11px;margin-top:4px;color:#666}
.bar-col .val{font-size:11px;font-weight:600;margin-bottom:2px}
a{color:#667eea;text-decoration:none}
a:hover{text-decoration:underline}
.collapsible-header{cursor:pointer;background:#f8f9fb;padding:10px 16px;border-radius:8px;display:flex;justify-content:space-between;align-items:center;font-weight:600;font-size:15px;user-select:none}
.collapsible-header:hover{background:#eef0f4}
.collapsible-header .arrow{transition:transform .2s;display:inline-block;width:0;height:0;border-left:5px solid transparent;border-right:5px solid transparent;border-top:6px solid #555}
.collapsible-header.collapsed .arrow{transform:rotate(-90deg)}
.collapsible-content{margin-top:10px}
.collapsible-content.collapsed{display:none}
.bad-val{color:#e74c3c;font-weight:700}
th[title]{cursor:help;text-decoration:underline dotted #999}
.pagination{display:flex;gap:6px;align-items:center;justify-content:center;margin-top:10px;font-size:13px}
.pagination button{padding:4px 12px;border:1px solid #ddd;border-radius:6px;background:#fff;cursor:pointer;transition:all .15s}
.pagination button:hover{background:#667eea;color:#fff;border-color:#667eea}
.pagination button:disabled{opacity:.4;cursor:not-allowed}
.pagination .page-info{padding:0 8px;color:#666}
.th-help{display:inline-flex;align-items:center;justify-content:center;width:14px;height:14px;margin-left:4px;border-radius:50%;background:#bbb;color:#fff;font-size:10px;font-weight:700;cursor:help;vertical-align:middle;position:relative}
.th-help:hover{background:#667eea}
.th-help .tip{visibility:hidden;opacity:0;position:absolute;bottom:140%;left:50%;transform:translateX(-50%);background:#333;color:#fff;padding:6px 10px;border-radius:6px;font-size:12px;font-weight:400;white-space:normal;width:190px;z-index:100;transition:opacity .15s;pointer-events:none;line-height:1.4;text-align:center}
.th-help .tip::after{content:'';position:absolute;top:100%;left:50%;transform:translateX(-50%);border:5px solid transparent;border-top-color:#333}
.th-help:hover .tip{visibility:visible;opacity:1}
.pair-popup{position:fixed;z-index:1000;display:none;top:50%;left:50%;transform:translate(-50%,-50%);background:rgba(255,255,255,.96);border:1px solid #ccc;border-radius:10px;box-shadow:0 8px 30px rgba(0,0,0,.3);padding:14px;max-width:680px;backdrop-filter:blur(4px)}
.pair-popup.show{display:block}
.pair-popup .popup-title{font-size:13px;font-weight:600;margin-bottom:8px;color:#333}
.pair-popup .popup-imgs{display:flex;gap:12px}
.pair-popup .popup-panel{flex:1;min-width:0}
.pair-popup .popup-panel h4{font-size:12px;margin-bottom:4px;color:#666;text-align:center}
.popup-img-wrap{position:relative;display:inline-block;width:100%;border:1px solid #ddd;border-radius:4px;overflow:hidden}
.popup-img-wrap img{display:block;width:100%;height:auto}
.popup-box{position:absolute;border:3px dashed;border-radius:2px;pointer-events:none;display:none}
.popup-box.pass{border-color:#00b894}
.popup-box.fail{border-color:#e74c3c}
tr.row-active{background:#eef0ff!important;outline:2px solid #667eea;outline-offset:-2px;cursor:pointer}
.popup-close{position:absolute;top:8px;right:10px;width:24px;height:24px;border:none;border-radius:50%;background:#eee;color:#666;font-size:16px;cursor:pointer;line-height:1;display:flex;align-items:center;justify-content:center}
.popup-close:hover{background:#ddd;color:#333}
#unf-popup,#unh-popup{max-width:350px}
.anno-line{position:absolute;pointer-events:none;z-index:5}
.anno-line.h-dash{border-top:1.5px dashed #2980b9;height:0}
.anno-line.v-dash{border-left:1.5px dashed #2980b9;width:0}
.anno-line.green.h-dash{border-top-color:#27ae60}
.anno-line.green.v-dash{border-left-color:#27ae60}
.anno-panel{position:absolute;top:4px;left:4px;z-index:7;background:rgba(0,0,0,.72);border-radius:5px;padding:5px 7px;pointer-events:none;font-size:10px;line-height:1.6}
.anno-item{display:flex;gap:5px;align-items:center}
.anno-key{font-weight:700;min-width:20px}
.anno-val{color:#fff;font-family:monospace}
.popup-box-other{position:absolute;border:2px dashed #8e44ad;border-radius:2px;pointer-events:none;display:none;z-index:4}
.popup-box-parent{position:absolute;border:2px dashed #e67e22;border-radius:2px;pointer-events:none;display:none;z-index:4}
.depth-label{position:absolute;pointer-events:none;z-index:9;font-size:10px;font-weight:700;color:#fff;padding:1px 5px;border-radius:3px;white-space:nowrap;line-height:1.4}
.depth-label.parent-lbl{background:rgba(230,126,18,.9)}
.depth-label.child-lbl{background:rgba(0,0,0,.78)}
.color-swatch{display:inline-block;width:16px;height:16px;border-radius:3px;border:1px solid #ccc;vertical-align:middle;margin-right:4px}
.color-val{font-family:'Consolas','Monaco',monospace;font-size:11px;color:#555;vertical-align:middle;margin-right:6px}
.badge-list{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
.badge-list .badge{max-width:240px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sub-section-title{font-size:14px;margin:16px 0 8px;font-weight:600;color:#333}
.dual-bar{display:flex;flex-direction:column;gap:3px;min-width:120px}
.dual-bar-f{height:10px;border-radius:3px;background:#00b894;min-width:2px}
.dual-bar-h{height:10px;border-radius:3px;background:#3498db;min-width:2px}
.metric-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px;margin:8px 0}
.metric-item{background:#f8f9fb;border-radius:8px;padding:10px 14px}
.metric-item span{display:block;font-size:12px;color:#888;margin-bottom:4px}
.metric-item b{font-size:14px;color:#333}
.dist-legend{display:flex;gap:16px;font-size:12px;color:#666;margin-bottom:6px}
.dist-legend .dot{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px;vertical-align:middle}
"""

# Tab 切换壳 CSS
_TAB_CSS = """
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;background:#f0f2f5;color:#1a1a2e}
.tab-bar{display:flex;gap:0;background:#fff;padding:0 20px;border-bottom:2px solid #eef0f4;position:sticky;top:0;z-index:10}
.tab{padding:12px 28px;border:none;background:none;cursor:pointer;font-size:15px;font-weight:600;color:#636e72;border-bottom:3px solid transparent;transition:all .15s}
.tab:hover{color:#667eea}
.tab.active{color:#667eea;border-bottom-color:#667eea}
.tab-content{display:none;width:100%;height:calc(100vh - 49px);overflow:hidden}
.tab-content.active{display:block}
.tab-content iframe{width:100%;height:100%;border:none}
"""

# Tab 切换 JS
_TAB_JS = """
function switchTab(name,btn){
document.querySelectorAll('.tab').forEach(function(t){t.classList.remove('active');});
document.querySelectorAll('.tab-content').forEach(function(c){c.classList.remove('active');});
btn.classList.add('active');
document.getElementById('tab-'+name).classList.add('active');
}
"""

# ============================================================
# 两级 Tab 切换（布局分析 / 元素分析）CSS + JS
# ============================================================
_MAIN_TAB_CSS = """
*{margin:0;padding:0;box-sizing:border-box}
.app-layout{display:flex;height:100vh;overflow:hidden}
/* 侧边栏（一级导航） */
.sidebar{width:200px;background:#fff;display:flex;flex-direction:column;flex-shrink:0;box-shadow:2px 0 8px rgba(0,0,0,0.06);border-right:1px solid #eef0f3;padding-top:0}
.main-tab{padding:16px 22px;font-size:15px;font-weight:600;color:#6b7280;border:none;background:transparent;cursor:pointer;text-align:left;transition:all .25s cubic-bezier(.4,0,.2,1);border-left:3px solid transparent;letter-spacing:.5px}
.main-tab:hover{color:#2563eb;background:#f0f7ff}
.main-tab.active{color:#2563eb;background:#e8f0fe;border-left-color:#2563eb}
/* 右侧区域 */
.main-area{flex:1;display:flex;flex-direction:column;overflow:hidden}
/* 页面分段器 */
.page-bar{display:flex;gap:4px;padding:8px 12px;background:#fff;border-bottom:2px solid #c7d2fe;flex-shrink:0;overflow-x:auto;scrollbar-width:thin;position:relative;align-items:center;min-height:56px}
.page-bar::-webkit-scrollbar{height:4px}
.page-bar::-webkit-scrollbar-thumb{background:#c0c4cc;border-radius:2px}
.page-tab{padding:7px 18px;font-size:13px;font-weight:600;color:#6b7280;border:none;border-radius:6px;background:transparent;cursor:pointer;transition:all .25s;white-space:nowrap;flex-shrink:0;position:relative;z-index:1}
.page-tab:hover{color:#667eea;background:#f0f3ff}
.page-tab.active{color:#fff;font-weight:700;background:linear-gradient(135deg,#667eea,#764ba2);box-shadow:0 2px 6px rgba(102,126,234,.3)}
/* 二级分段器 */
.sub-tab-bar{display:flex;padding:6px 16px;background:#fff;border-bottom:1px solid #e8eaf0;flex-shrink:0;align-items:center}
.seg-control{display:flex;gap:2px;padding:3px;border-radius:8px;background:#f5f5f5;position:relative}
.sub-tab{padding:5px 14px;font-size:13px;font-weight:600;color:#6b7280;border:none;border-radius:6px;background:transparent;cursor:pointer;transition:all .25s;display:flex;align-items:center;gap:5px;letter-spacing:.3px;position:relative;z-index:1}
.sub-tab:hover{color:#667eea}
.sub-tab.active{color:#fff;font-weight:700;background:linear-gradient(135deg,#667eea,#764ba2);box-shadow:0 1px 4px rgba(102,126,234,.3)}
.sub-tab-score{font-size:14px;font-weight:700;background:linear-gradient(135deg,#667eea,#764ba2);-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent}
.sub-tab.active .sub-tab-score{-webkit-text-fill-color:#fff}
/* 滑动指示器 */
.seg-indicator{position:absolute;background:#fff;border-radius:6px;box-shadow:0 1px 4px rgba(0,0,0,0.12);transition:left .3s cubic-bezier(.4,0,.2,1),width .3s cubic-bezier(.4,0,.2,1);z-index:0;pointer-events:none}
.page-bar .seg-indicator{display:none}
.seg-control .seg-indicator{display:none}
/* 内容区 */
.main-tab-content{display:none;flex:1;overflow:hidden}
.main-tab-content.active{display:flex;flex-direction:column}
.sub-tab-content{display:none;flex:1;overflow:hidden}
.sub-tab-content.active{display:block}
.sub-tab-content iframe{width:100%;height:100%;border:none}
.main-tab-content>iframe{width:100%;height:100%;border:none}
/* 视图树悬浮按钮 */
.vt-fab{position:fixed;bottom:24px;right:24px;z-index:9000;display:flex;align-items:center;gap:6px;padding:10px 18px;border:none;border-radius:28px;background:linear-gradient(135deg,#667eea,#764ba2);color:#fff;font-size:14px;font-weight:600;cursor:pointer;box-shadow:0 4px 16px rgba(102,126,234,.4);transition:all .25s}
.vt-fab:hover{transform:translateY(-2px);box-shadow:0 6px 20px rgba(102,126,234,.5)}
.vt-fab svg{width:18px;height:18px;flex-shrink:0}
/* 视图树弹窗 */
.vt-overlay{position:fixed;inset:0;z-index:9999;background:rgba(0,0,0,.5);display:none;align-items:center;justify-content:center}
.vt-overlay.active{display:flex}
.vt-modal{width:90vw;height:85vh;background:#fff;border-radius:12px;display:flex;flex-direction:column;overflow:hidden;box-shadow:0 8px 32px rgba(0,0,0,.2)}
.vt-header{display:flex;align-items:center;justify-content:space-between;padding:12px 20px;background:linear-gradient(135deg,#667eea,#764ba2);color:#fff;flex-shrink:0}
.vt-title{font-size:15px;font-weight:600}
.vt-close{width:28px;height:28px;border:none;border-radius:50%;background:rgba(255,255,255,.2);color:#fff;font-size:16px;cursor:pointer;display:flex;align-items:center;justify-content:center;transition:background .2s}
.vt-close:hover{background:rgba(255,255,255,.35)}
.vt-body{flex:1;display:flex;flex-direction:row;overflow:hidden}
.vt-img-col{flex:1;display:flex;flex-direction:column;overflow:hidden;border-right:1px solid #e8eaf0}
.vt-img-wrap{flex:1;overflow:auto;position:relative;background:#f9f9f9;display:flex;align-items:flex-start;justify-content:center}
.vt-img-wrap img{max-width:100%;max-height:100%;object-fit:contain;cursor:crosshair;user-select:none;-webkit-user-drag:none}
.vt-box-overlay{position:absolute;border:2px solid #2563eb;background:rgba(37,99,235,.12);pointer-events:none;z-index:5}
.vt-box-overlay.harmony{border-color:#00b894;background:rgba(0,184,148,.12)}
.vt-tree-col{flex:1;display:flex;flex-direction:column;overflow:hidden;border-right:1px solid #e8eaf0}
.vt-tree-col:last-child{border-right:none}
.vt-search{flex-shrink:0;padding:6px 8px;border-bottom:1px solid #e8eaf0;display:flex;gap:6px;align-items:center}
.vt-search input{flex:1;padding:5px 10px;border:1px solid #d0d5dd;border-radius:6px;font-size:12px;outline:none}
.vt-search input:focus{border-color:#667eea}
.vt-search button{padding:4px 10px;border:1px solid #d0d5dd;border-radius:6px;background:#fff;font-size:12px;cursor:pointer;color:#555}
.vt-search button:hover{background:#f0f3ff}
.vt-tree{flex:1;min-height:0;overflow:auto;font-size:12px;line-height:1.7;padding:4px 8px;font-family:inherit}
.vt-node{cursor:pointer;border-radius:4px;padding:1px 4px;transition:background .15s;white-space:nowrap}
.vt-node:hover{background:#eef1ff}
.vt-node.selected{background:#d0d8ff;border:1px solid #667eea}
.vt-node.match{background:#fff3cd}
.vt-node.dim{opacity:.35}
.vt-attrs{flex:1;min-height:0;overflow:auto;border-top:1px solid #e8eaf0;background:#fafbfc;padding:6px 10px;font-size:11px;line-height:1.5}
.vt-attrs-title{font-weight:700;color:#5a67d8;margin-bottom:6px;padding-bottom:4px;border-bottom:1px solid #e8eaf0;font-size:10px;text-transform:uppercase;letter-spacing:.5px}
.vt-attrs-row{display:flex;gap:6px;align-items:flex-start;padding:2px 0;border-bottom:1px solid #f0f0f4}
.vt-attrs-row:last-child{border-bottom:none}
.vt-attrs-key{color:#718096;flex-shrink:0;width:110px;text-align:right;font-weight:500;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.vt-attrs-val{color:#2d3748;flex:1;min-width:0;word-break:break-all;font-family:'Consolas','Monaco',monospace;font-size:10px;line-height:1.5}
.vt-toggle{display:inline-block;width:14px;text-align:center;color:#999;user-select:none;flex-shrink:0}
.vt-node-label{color:#333}
.vt-node-type{color:#888;font-size:11px}
.vt-node-text{color:#667eea;font-size:11px;margin-left:4px}
.vt-node-coords{color:#aaa;font-size:10px;margin-left:4px}
.vt-node-norm{color:#bbb;font-size:9px;opacity:.7}
.vt-children{margin-left:16px}
.vt-children.collapsed{display:none}
.vt-empty{padding:20px;text-align:center;color:#999;font-size:13px}
"""

_MAIN_TAB_JS = """
let _navigating=false;
function moveIndicator(container){
  const indicator=container.querySelector('.seg-indicator');
  if(!indicator) return;
  const active=container.querySelector('.page-tab.active, .sub-tab.active');
  if(!active) return;
  indicator.style.left=active.offsetLeft+'px';
  indicator.style.width=active.offsetWidth+'px';
}
function switchMainTab(id,btn){
  document.querySelectorAll('.main-tab').forEach(b=>b.classList.remove('active'));
  document.querySelectorAll('.main-tab-content').forEach(c=>c.classList.remove('active'));
  btn.classList.add('active');
  document.getElementById('main-'+id).classList.add('active');
  updateHash();
}
function switchSubTab(id,btn){
  const parent=btn.closest('.main-tab-content');
  parent.querySelectorAll('.sub-tab').forEach(b=>b.classList.remove('active'));
  parent.querySelectorAll('.sub-tab-content').forEach(c=>c.classList.remove('active'));
  btn.classList.add('active');
  parent.querySelector('#sub-'+id).classList.add('active');
  moveIndicator(btn.closest('.seg-control'));
}
function switchPage(pageId,btn){
  document.querySelectorAll('.page-tab').forEach(b=>b.classList.remove('active'));
  if(!btn){
    btn=document.querySelector('.page-tab[data-page="'+pageId+'"]');
  }
  if(btn) btn.classList.add('active');
  const data=PAGE_DATA[pageId];
  ['original','denoised','leaf'].forEach(key=>{
    const score=data.scores[key];
    const el=document.getElementById('score-'+key);
    if(el){el.textContent=(typeof score==='number')?score.toFixed(1):'-';}
  });
  const setSrc=(id,src)=>{const el=document.getElementById(id);if(el&&src){el.src=src;}};
  setSrc('iframe-original',data.iframes&&data.iframes.original);
  setSrc('iframe-denoised',data.iframes&&data.iframes.denoised);
  setSrc('iframe-leaf',data.iframes&&data.iframes.leaf);
  setSrc('iframe-visual',data.iframes&&data.iframes.visual);
  moveIndicator(document.querySelector('.page-bar'));
  const fab=document.querySelector('.vt-fab');
  if(fab) fab.style.display=(pageId==='overview')?'none':'';
  updateHash();
}
function updateHash(){
  if(_navigating) return;
  const pageTab=document.querySelector('.page-tab.active');
  const mainTab=document.querySelector('.main-tab.active');
  if(!pageTab||!mainTab) return;
  let hash=pageTab.dataset.page;
  if(mainTab.dataset.tab==='visual'){
    hash+='-visual';
  }
  if(location.hash!='#'+hash){
    history.replaceState(null,'','#'+hash);
  }
}
function navigateFromHash(){
  const hash=location.hash.slice(1);
  if(!hash) return;
  _navigating=true;
  let pageId=hash;
  let isVisual=false;
  if(hash.endsWith('-visual')){
    pageId=hash.slice(0,-7);
    isVisual=true;
  }
  const pageTab=document.querySelector('.page-tab[data-page="'+pageId+'"]');
  if(pageTab) switchPage(pageId,pageTab);
  const mainTabBtn=isVisual
    ? document.querySelector('.main-tab[data-tab="visual"]')
    : document.querySelector('.main-tab[data-tab="layout"]');
  if(mainTabBtn) switchMainTab(isVisual?'visual':'layout',mainTabBtn);
  _navigating=false;
}
window.addEventListener('load',function(){
  moveIndicator(document.querySelector('.page-bar'));
  document.querySelectorAll('.seg-control').forEach(moveIndicator);
  navigateFromHash();
  const fab=document.querySelector('.vt-fab');
  if(fab){
    const activePage=document.querySelector('.page-tab.active');
    if(activePage&&activePage.dataset.page==='overview') fab.style.display='none';
  }
});
window.addEventListener('hashchange',navigateFromHash);
window.addEventListener('resize',function(){
  moveIndicator(document.querySelector('.page-bar'));
  document.querySelectorAll('.seg-control').forEach(moveIndicator);
});
/* ============ 视图树 ============ */
let _vtData=null;
let _vtNodeMap={figma:[],harmony:[]};

function openTreeModal(){
  const pageTab=document.querySelector('.page-tab.active');
  if(!pageTab){return;}
  const pageId=pageTab.dataset.page;
  if(pageId==='overview'){return;}
  const activeSub=document.querySelector('#main-layout .sub-tab-content.active');
  let modeKey='original';
  if(activeSub){
    if(activeSub.id==='sub-denoised')modeKey='denoised';
    else if(activeSub.id==='sub-leaf')modeKey='leaf';
  }
  const data=PAGE_DATA[pageId];
  if(!data){alert('页面数据不存在');return;}
  const N=pageId.replace('page-','');
  const td=TREE_DATA&&TREE_DATA[pageId];
  if(!td||!td[modeKey]){alert('该模式下无视图树数据');return;}
  _vtData=td[modeKey];
  const figmaImg='visual/'+N+'/figma_normalized.png';
  const harmonyImg='visual/'+N+'/harmony_normalized.png';
  const modeLabels={original:'全量对比',denoised:'清洗对比',leaf:'内容元素对比'};
  const titleEl=document.getElementById('vt-title');
  if(titleEl){titleEl.textContent='视图树 - '+data.label+' ['+modeLabels[modeKey]+']';}
  const fImg=document.getElementById('vt-figma-img');
  if(fImg){fImg.src=figmaImg;}
  const hImg=document.getElementById('vt-harmony-img');
  if(hImg){hImg.src=harmonyImg;}
  _vtNodeMap={figma:[],harmony:[]};
  renderVtTree('figma',_vtData.figmaTree);
  renderVtTree('harmony',_vtData.harmonyTree);
  clearVtBox('figma');clearVtBox('harmony');
  const overlay=document.getElementById('vt-overlay');
  if(overlay){overlay.classList.add('active');}
}
function closeTreeModal(){
  document.getElementById('vt-overlay').classList.remove('active');
}
function renderVtTree(side,tree){
  const container=document.getElementById('vt-tree-'+side);
  container.innerHTML='';
  if(!tree){container.innerHTML='<div class="vt-empty">无数据</div>';return;}
  _vtNodeMap[side]=[];
  container.appendChild(buildVtNode(tree,side,0));
}
function buildVtNode(node,side,depth){
  const idx=_vtNodeMap[side].length;
  _vtNodeMap[side].push(node);
  const hasChildren=node.children&&node.children.length>0;
  const div=document.createElement('div');
  div.className='vt-node';
  div.dataset.idx=idx;
  div.dataset.side=side;
  let toggle='';
  if(hasChildren){
    toggle='<span class="vt-toggle" onclick="toggleVtNode(this,event)">'+(depth<2?'▼':'▶')+'</span>';
  }else{
    toggle='<span class="vt-toggle">&nbsp;</span>';
  }
  let html=toggle;
  if(node.type&&node.type!==node.name)html+='<span class="vt-node-type">['+escVt(node.type)+']</span>';
  html+='<span class="vt-node-label">'+escVt(node.name||node.type||'')+'</span>';
  if(node.text)html+='<span class="vt-node-text">"'+escVt(truncateVt(node.text,20))+'"</span>';
  html+='<span class="vt-node-coords">'+(node.px!=null?node.px:'?')+','+(node.py!=null?node.py:'?')+' '+(node.pw!=null?node.pw:'?')+'×'+(node.ph!=null?node.ph:'?')+' <span class="vt-node-norm">'+(node.nw?(node.nw*100).toFixed(0)+'%':'?')+'×'+(node.nh?(node.nh*100).toFixed(0)+'%':'?')+'</span></span>';
  div.innerHTML=html;
  div.onclick=function(e){if(e.target.classList.contains('vt-toggle'))return;e.stopPropagation();onVtNodeClick(idx,side);};
  if(hasChildren){
    const childWrap=document.createElement('div');
    childWrap.className='vt-children'+(depth>=2?' collapsed':'');
    for(const c of node.children){
      childWrap.appendChild(buildVtNode(c,side,depth+1));
    }
    div.appendChild(childWrap);
  }
  return div;
}
function toggleVtNode(toggle,e){
  e.stopPropagation();
  const childWrap=toggle.parentElement.querySelector('.vt-children');
  if(!childWrap)return;
  const collapsed=childWrap.classList.toggle('collapsed');
  toggle.textContent=collapsed?'▶':'▼';
}
function onVtNodeClick(idx,side){
  document.querySelectorAll('#vt-tree-'+side+' .vt-node.selected').forEach(n=>n.classList.remove('selected'));
  const node=_vtNodeMap[side][idx];
  if(!node)return;
  const el=document.querySelector('#vt-tree-'+side+' .vt-node[data-idx="'+idx+'"]');
  if(el)el.classList.add('selected');
  drawVtBox(side,node.nx,node.ny,node.nw,node.nh);
  showVtAttrs(side,node);
}
function showVtAttrs(side,node){
  const c=document.getElementById('vt-attrs-'+side);
  if(!c||!node)return;
  let html='<div class="vt-attrs-title">节点属性</div>';
  if(node.props){
    for(const[k,v]of Object.entries(node.props)){
      let val=v;
      if(v!==null&&typeof v==='object')val=JSON.stringify(v);
      html+='<div class="vt-attrs-row"><span class="vt-attrs-key">'+escVt(k)+'</span><span class="vt-attrs-val">'+escVt(val)+'</span></div>';
    }
  }
  c.innerHTML=html;
}
function escVt(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
function drawVtBox(side,nx,ny,nw,nh){
  const wrap=document.getElementById('vt-img-wrap-'+side);
  const img=document.getElementById('vt-'+side+'-img');
  let box=wrap.querySelector('.vt-box-overlay');
  if(!box){box=document.createElement('div');box.className='vt-box-overlay'+(side==='harmony'?' harmony':'');wrap.appendChild(box);}
  if(!nw||!nh){box.style.display='none';return;}
  if(!img.complete||!img.naturalWidth){box.style.display='none';return;}
  const iw=img.clientWidth,ih=img.clientHeight;
  if(!iw||!ih){box.style.display='none';return;}
  box.style.display='block';
  box.style.left=(img.offsetLeft+nx*iw)+'px';
  box.style.top=(img.offsetTop+ny*ih)+'px';
  box.style.width=(nw*iw)+'px';
  box.style.height=(nh*ih)+'px';
}
function clearVtBox(side){
  const box=document.getElementById('vt-img-wrap-'+side).querySelector('.vt-box-overlay');
  if(box)box.style.display='none';
}
function onVtImageClick(e,side){
  const img=e.currentTarget;
  const rect=img.getBoundingClientRect();
  const cx=(e.clientX-rect.left)/rect.width;
  const cy=(e.clientY-rect.top)/rect.height;
  const tree=side==='figma'?_vtData.figmaTree:_vtData.harmonyTree;
  const result=findDeepestVtNode(tree,cx,cy);
  if(!result)return;
  const idx=_vtNodeMap[side].indexOf(result.node);
  if(idx<0)return;
  expandVtToNode(side,idx);
  document.querySelectorAll('#vt-tree-'+side+' .vt-node.selected').forEach(n=>n.classList.remove('selected'));
  const el=document.querySelector('#vt-tree-'+side+' .vt-node[data-idx="'+idx+'"]');
  if(el){el.classList.add('selected');el.scrollIntoView({behavior:'smooth',block:'center'});}
  drawVtBox(side,result.node.nx,result.node.ny,result.node.nw,result.node.nh);
  showVtAttrs(side,result.node);
}
function findDeepestVtNode(tree,cx,cy){
  let best=null;
  function dfs(node){
    if(node.nx==null||node.nw==null||!node.nw)return;
    if(cx>=node.nx&&cx<=node.nx+node.nw&&cy>=node.ny&&cy<=node.ny+node.nh){
      if(!best||node.nw*node.nh<best.nw*best.nh)best=node;
    }
    if(node.children)for(const c of node.children)dfs(c);
  }
  dfs(tree);
  return best?{node:best}:null;
}
function expandVtToNode(side,targetIdx){
  const container=document.getElementById('vt-tree-'+side);
  const target=container.querySelector('.vt-node[data-idx="'+targetIdx+'"]');
  if(!target)return;
  let el=target.parentElement;
  while(el&&el!==container){
    if(el.classList.contains('vt-children')&&el.classList.contains('collapsed')){
      el.classList.remove('collapsed');
      const toggle=el.parentElement.querySelector('.vt-toggle');
      if(toggle)toggle.textContent='▼';
    }
    el=el.parentElement;
  }
}
function searchVtTree(side){
  const input=document.getElementById('vt-search-'+side);
  const kw=input.value.trim().toLowerCase();
  const container=document.getElementById('vt-tree-'+side);
  if(!kw)return;
  let firstMatch=null;
  container.querySelectorAll('.vt-node').forEach(el=>{
    if(firstMatch)return;
    const idx=parseInt(el.dataset.idx);
    const node=_vtNodeMap[side]&&_vtNodeMap[side][idx];
    if(!node)return;
    const name=(node.name||'').toLowerCase();
    const type=(node.type||'').toLowerCase();
    const text=(node.text||'').toLowerCase();
    if(name.includes(kw)||type.includes(kw)||text.includes(kw)){
      firstMatch=el;
    }
  });
  if(firstMatch){
    expandVtToNode(side,parseInt(firstMatch.dataset.idx));
    firstMatch.scrollIntoView({behavior:'smooth',block:'center'});
    onVtNodeClick(parseInt(firstMatch.dataset.idx),side);
  }
}
function escVt(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
function truncateVt(s,n){s=String(s);return s.length>n?s.slice(0,n)+'…':s;}
"""


def _dim_color(score):
    """根据得分返回颜色（绿/橙/红）。"""
    if score >= 80:
        return "#00b894"
    if score >= 70:
        return "#f39c12"
    return "#e74c3c"


def _score_color(score):
    """根据得分返回评级颜色（对应 scorer.grade 边界）。"""
    if score >= 90:
        return "#16a34a"  # 优秀 绿
    if score >= 80:
        return "#2563eb"  # 良好 蓝
    if score >= 70:
        return "#ea580c"  # 一般 橙
    return "#dc2626"      # 待改进 红


def _grade_stars(score):
    """根据得分返回星级 HTML（★★★★☆ 格式）。"""
    if score >= 90:
        filled = 5
    elif score >= 80:
        filled = 4
    elif score >= 70:
        filled = 3
    else:
        filled = 2
    return "&#9733;" * filled + "<span class='star-empty'>" + "&#9733;" * (5 - filled) + "</span>"


def _formula_box(title, formula, substitution, score, extra=None):
    """生成评分公式计算框。"""
    col = _score_color(score)
    parts = [
        f"<div style='background:#f8f9fa;border:1px solid #e0e0e0;border-radius:6px;padding:12px 16px;margin-top:12px'>",
        f"<div style='font-size:13px;font-weight:600;color:#333;margin-bottom:6px'>{_esc(title)}</div>",
        f"<div style='font-size:12px;color:#555;line-height:1.8'>",
        f"<span style='color:#888'>公式：</span><code style='font-size:12px'>{_esc(formula)}</code><br>",
        f"<span style='color:#888'>代入：</span><code style='font-size:12px'>{_esc(substitution)}</code><br>",
        f"<span style='color:#888'>结果：</span><b style='color:{col};font-size:14px'>{score:.1f}</b>",
    ]
    if extra:
        parts.append(f"<br><span style='color:#888'>说明：</span><span style='font-size:11px'>{_esc(extra)}</span>")
    parts.append("</div></div>")
    return "".join(parts)


def _radar_svg(d):
    """生成六维度雷达图 SVG。"""
    keys = ["S1", "S2", "S3", "S4", "S5", "S6"]
    cx, cy, R = 175, 168, 112
    n = len(keys)
    angles = [-math.pi / 2 + i * (2 * math.pi / n) for i in range(n)]
    levels = [20, 40, 60, 80, 100]

    def pt(a, radius):
        return (cx + radius * math.cos(a), cy + radius * math.sin(a))

    P = ["<svg viewBox='-60 0 470 336' class='radar-svg' xmlns='http://www.w3.org/2000/svg'>"]
    for lv in levels:
        pts = []
        for a in angles:
            x, y = pt(a, R * lv / 100)
            pts.append(f"{x:.1f},{y:.1f}")
        P.append(f"<polygon points='{' '.join(pts)}' fill='none' stroke='#e6e8ec' stroke-width='1'/>")
    for lv in levels:
        x, y = pt(angles[0], R * lv / 100)
        P.append(f"<text x='{x + 4:.1f}' y='{y - 3:.1f}' font-size='9' fill='#b2bec3'>{lv}</text>")
    for a in angles:
        x, y = pt(a, R)
        P.append(f"<line x1='{cx}' y1='{cy}' x2='{x:.1f}' y2='{y:.1f}' stroke='#dcdce6' stroke-width='1'/>")
    data_pts = []
    for i, k in enumerate(keys):
        v = d[k]["score"]
        x, y = pt(angles[i], R * v / 100)
        data_pts.append(f"{x:.1f},{y:.1f}")
    P.append(f"<polygon points='{' '.join(data_pts)}' fill='rgba(102,126,234,.22)' stroke='#667eea' stroke-width='2' stroke-linejoin='round'/>")
    for i, k in enumerate(keys):
        v = d[k]["score"]
        x, y = pt(angles[i], R * v / 100)
        P.append(f"<circle cx='{x:.1f}' cy='{y:.1f}' r='4' fill='{_dim_color(v)}' stroke='#fff' stroke-width='1.5'/>")
    for i, k in enumerate(keys):
        v = d[k]["score"]
        lx, ly = pt(angles[i], R + 30)
        if abs(lx - cx) < 6:
            anchor = "middle"
        elif lx > cx:
            anchor = "start"
        else:
            anchor = "end"
        P.append(f"<text x='{lx:.1f}' y='{ly:.1f}' text-anchor='{anchor}' font-size='12' fill='#2d3436' font-weight='700'>{k} {DIM_NAMES[k]}</text>")
        P.append(f"<text x='{lx:.1f}' y='{ly + 15:.1f}' text-anchor='{anchor}' font-size='12' fill='{_dim_color(v)}' font-weight='700'>{v:.1f}</text>")
    P.append("</svg>")
    return "".join(P)


def _build_conclusion(r, d):
    """生成结论区 HTML，仅包含大模型修复指引文本框。"""
    w = r["weights"]
    total = r["total"]

    dims_sorted = sorted(["S1", "S2", "S3", "S4", "S5", "S6"], key=lambda k: d[k]["score"])
    drag = {k: (100 - d[k]["score"]) * w[k] for k in w}

    s1 = d["S1"]
    s2 = d["S2"]
    s3 = d["S3"]

    # 收集样式不合格项
    color_fails = [it for it in s3["non_text_details"] if it.get("color") and not it["color"]["ok"]]
    cr_fails = [it for it in s3["non_text_details"] if it.get("cornerRadius") and not it["cornerRadius"]["ok"]]
    fs_fails = [it for it in s3["text_details"] if it.get("fontSize") and not it["fontSize"]["ok"]]
    fc_fails = [it for it in s3["text_details"] if it.get("fontColor") and not it["fontColor"]["ok"]]
    fw_fails = [it for it in s3["text_details"] if it.get("fontWeight") and not it["fontWeight"]["ok"]]
    tr_fails = [it for it in s3["text_details"] if it.get("truncation") and it["truncation"]["score"] < 70]

    # 按严重度排序的样式问题
    all_fails = []
    for it in color_fails:
        c = it["color"]
        all_fails.append(("背景色", _node_label(it["fn"]), _node_label(it["hn"]),
                          f"{c['f_val']} → {c['h_val']}", f"ΔE={c['de']}", c["de"]))
    for it in cr_fails:
        c = it["cornerRadius"]
        all_fails.append(("圆角", _node_label(it["fn"]), _node_label(it["hn"]),
                          f"{c['f_val']} → {c['h_val']}", f"差{c['diff']}", float(c["diff"])))
    for it in fs_fails:
        c = it["fontSize"]
        all_fails.append(("字号", _node_label(it["fn"]), _node_label(it["hn"]),
                          f"{c['f_val']} → {c['h_val']}", f"差{c['diff']}", float(c["diff"])))
    for it in fc_fails:
        c = it["fontColor"]
        all_fails.append(("字色", _node_label(it["fn"]), _node_label(it["hn"]),
                          f"{c['f_val']} → {c['h_val']}", f"ΔE={c['de']}", c["de"]))
    for it in fw_fails:
        c = it["fontWeight"]
        all_fails.append(("字重", _node_label(it["fn"]), _node_label(it["hn"]),
                          f"{c['f_val']} → {c['h_val']}", f"差{c['diff']}", float(c["diff"])))
    for it in tr_fails:
        c = it["truncation"]
        all_fails.append(("截断", _node_label(it["fn"]), _node_label(it["hn"]),
                          f"压缩比{c['width_ratio']}", c["risk"], 100 - c["score"]))
    all_fails.sort(key=lambda x: -x[5])

    # ---- 构建大模型修复指引纯文本 ----
    lines = []
    lines.append(f"【页面】{r['fname']} / {r['hname']}  还原度 {total:.1f}（{r['grade']}）")
    lines.append("")
    lines.append("【六维度得分】")
    for k in dims_sorted:
        sc = d[k]["score"]
        status = "不合格" if sc < 60 else "合格"
        lines.append(f"  {k} {DIM_NAMES[k]}：{sc:.1f}（权重{int(w[k]*100)}%，{status}，拖累{drag[k]:.1f}分）")
    lines.append("")
    lines.append("【需优先修复的问题】")

    idx = 1
    # S1 问题 — 聚焦位置与尺寸
    pr = s1["pass"] / s1["total"] * 100 if s1["total"] else 0
    lines.append(f"{idx}. [位置与尺寸] 配对{s1['total']}个，合格{s1['pass']}个({pr:.1f}%)，平均IoU {s1['mean_iou']:.3f}，最大偏差{s1['max_dev']:.4f}")

    fail_items = [it for it in s1["top"] if not it[9]]
    if fail_items:
        # 系统性偏移分析
        h_fails = [it for it in fail_items if it[4] > POS_TOL]
        h_right = sum(1 for it in h_fails if it[2]["ox"] > it[1]["ox"])
        h_left = len(h_fails) - h_right
        v_fails = [it for it in fail_items if it[5] > POS_TOL]
        v_down = sum(1 for it in v_fails if it[2]["oy"] > it[1]["oy"])
        v_up = len(v_fails) - v_down
        if h_fails:
            h_avg = sum(it[4] for it in h_fails) / len(h_fails)
            lines.append(f"   系统性偏移：水平 {len(h_fails)}/{s1['total']}个超差（{h_right}个偏右，{h_left}个偏左），平均偏移{h_avg:.4f}")
        if v_fails:
            v_avg = sum(it[5] for it in v_fails) / len(v_fails)
            lines.append(f"   系统性偏移：垂直 {len(v_fails)}/{s1['total']}个超差（{v_down}个偏下，{v_up}个偏上），平均偏移{v_avg:.4f}")

        lines.append(f"   全部偏差元素（{len(fail_items)}个）：")
        for i, item in enumerate(fail_items):
            _, fn, hn, method, dx, dy, dw, dh, iou, _, is_text = item
            if is_text and (fn.get("text") or hn.get("text")):
                label = f"「{fn.get('text') or hn.get('text')}」"
            else:
                label = f"{fn['name']} → {hn['name']}"
            cat = "文本" if is_text else "非文本"
            coords = (f"Figma(x={fn['ox']:.4f},y={fn['oy']:.4f},w={fn['ow']:.4f},h={fn['oh']:.4f}) "
                      f"鸿蒙(x={hn['ox']:.4f},y={hn['oy']:.4f},w={hn['ow']:.4f},h={hn['oh']:.4f})")
            parts = []
            fixes = []
            if dx > POS_TOL:
                direction = "偏右" if hn["ox"] > fn["ox"] else "偏左"
                parts.append(f"水平{direction}{dx:.4f}")
                fixes.append(f"x {hn['ox']:.4f}→{fn['ox']:.4f}")
            if dy > POS_TOL:
                direction = "偏下" if hn["oy"] > fn["oy"] else "偏上"
                parts.append(f"垂直{direction}{dy:.4f}")
                fixes.append(f"y {hn['oy']:.4f}→{fn['oy']:.4f}")
            if not is_text and dw > SIZE_TOL:
                direction = "偏宽" if hn["ow"] > fn["ow"] else "偏窄"
                parts.append(f"宽度{direction}{dw:.4f}")
                fixes.append(f"w {hn['ow']:.4f}→{fn['ow']:.4f}")
            if dh > SIZE_TOL:
                direction = "偏高" if hn["oh"] > fn["oh"] else "偏矮"
                parts.append(f"高度{direction}{dh:.4f}")
                fixes.append(f"h {hn['oh']:.4f}→{fn['oh']:.4f}")
            lines.append(f"   {i+1}. [{cat}]{label} {coords}")
            lines.append(f"      偏差: {'；'.join(parts)} | IoU={iou:.3f} | 修复: {'；'.join(fixes)}")
    idx += 1

    # S2 问题
    if s2["missing"]:
        lines.append(f"{idx}. [文本缺失] {len(s2['missing'])}条：{'、'.join(s2['missing'][:10])}")
        idx += 1
    if s2["extra"]:
        lines.append(f"{idx}. [文本多余] {len(s2['extra'])}条：{'、'.join(s2['extra'][:10])}")
        idx += 1

    # S3 问题
    style_summary = []
    if color_fails:
        style_summary.append(f"背景色{len(color_fails)}项")
    if cr_fails:
        style_summary.append(f"圆角{len(cr_fails)}项")
    if fs_fails:
        style_summary.append(f"字号{len(fs_fails)}项")
    if fc_fails:
        style_summary.append(f"字色{len(fc_fails)}项")
    if fw_fails:
        style_summary.append(f"字重{len(fw_fails)}项")
    if tr_fails:
        style_summary.append(f"截断风险{len(tr_fails)}项")
    if style_summary:
        lines.append(f"{idx}. [样式] {'，'.join(style_summary)}不合格")
        for j, (typ, fl, hl, vc, dev, _) in enumerate(all_fails[:5]):
            lines.append(f"   - [{typ}] {fl} → {hl}：{vc}（{dev}）")
        idx += 1

    lines.append("")
    lines.append("【修复建议】")
    suggestions = []
    if s1["total"] and s1["pass"] / s1["total"] < 0.5:
        dxs = [it[4] for it in fail_items if it[4] > POS_TOL]
        dys = [it[5] for it in fail_items if it[5] > POS_TOL]
        if dxs:
            suggestions.append(f"修正水平方向系统性偏移（平均约{sum(dxs)/len(dxs):.4f}）")
        if dys:
            suggestions.append(f"修正垂直方向系统性偏移（平均约{sum(dys)/len(dys):.4f}）")
    if s2["missing"]:
        suggestions.append(f"补充缺失文本：{'、'.join(s2['missing'][:5])}")
    if cr_fails:
        suggestions.append("修正元素圆角（参考Figma设计稿值）")
    if fs_fails:
        suggestions.append("修正文本字号（参考Figma设计稿值）")
    if fc_fails:
        suggestions.append("修正文本颜色（参考Figma设计稿值）")
    if color_fails:
        suggestions.append("修正元素背景色（参考Figma设计稿值）")
    if fw_fails:
        suggestions.append("修正文本字重（参考Figma设计稿值）")
    for i, s in enumerate(suggestions):
        lines.append(f"  {i+1}. {s}")

    llm_text = "\n".join(lines)
    return (f"<section><h2>12. 结论</h2>"
            f"<p style='margin-bottom:8px'>点击下方文本框可全选复制，直接提供给大模型进行页面修复：</p>"
            f"<textarea readonly style='width:100%;min-height:300px;font-family:Consolas,Monaco,monospace;"
            f"font-size:13px;padding:14px;border:1px solid #ddd;border-radius:8px;background:#f8f9fb;"
            f"color:#333;line-height:1.6' onclick='this.select()'>{_esc(llm_text)}</textarea>"
            f"</section>")


# ============================================================
# 单页 HTML 对比报告
# ============================================================

def write_html_report(r, out_dir, suffix="", figma_dir=None, harmony_dir=None):
    N = r["N"]
    path = out_dir / f"对比报告{suffix}.html"
    d = r["dims"]
    pairs = _build_pair_list(r["leaf_pairs"], r["container_pairs"], r.get("rw_f", 1), r.get("rh_f", 1))
    all_f, all_h = _build_all_nodes(r.get("fnodes", []), r.get("hnodes", []), r["leaf_pairs"], r["container_pairs"])
    figma_img = _rel_img(_resolve_asset(figma_dir, N, ".png"), out_dir)
    harmony_img = _rel_img(_resolve_asset(harmony_dir, N, ".jpeg"), out_dir)
    # 坐标归一化图片（与坐标归一化使用相同根节点区域，用于布局分析弹框展示）
    ref_norm_path = out_dir / "visual" / str(N) / "figma_normalized.png"
    cand_norm_path = out_dir / "visual" / str(N) / "harmony_normalized.png"
    ref_norm_img = _rel_img(ref_norm_path, out_dir) if ref_norm_path.exists() else figma_img
    cand_norm_img = _rel_img(cand_norm_path, out_dir) if cand_norm_path.exists() else harmony_img
    H = []
    H.append("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='UTF-8'>")
    H.append(f"<meta name='viewport' content='width=device-width,initial-scale=1'>")
    H.append(f"<title>对比报告 {N} - {_esc(r['fname'])}</title>")
    H.append(f"<style>{_HTML_CSS}</style></head><body>")

    H.append(f"<header><h1>对比报告 {N}：{_esc(r['fname'])} / {_esc(r['hname'])}</h1>")
    H.append(f"<div class='score-row'><span class='total-score'>{r['total']:.1f}</span>"
             f"<span class='stars'>{_grade_stars(r['total'])}</span>"
             f"<span class='meta'>生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}</span></div></header>")

    H.append("<section><h2>1. 维度得分</h2><div class='dim-layout'>")
    H.append("<div class='dim-left'><div class='dim-grid'>")
    for k in ["S1", "S2", "S3", "S4", "S5", "S6"]:
        sc = d[k]["score"]
        col = _dim_color(sc)
        H.append(f"<div class='dim-card' style='border-left-color:{col}'>"
                 f"<div class='label'>{k} {DIM_NAMES[k]}（权重{int(r['weights'][k]*100)}%）</div>"
                 f"<div class='value'>{sc:.1f}</div>"
                 f"<div class='bar'><div class='bar-fill' style='width:{sc:.0f}%;background:{col}'></div></div>"
                 f"</div>")
    H.append("</div></div>")
    H.append(f"<div class='dim-right'>{_radar_svg(d)}"
             "<div class='radar-cap'>六维度雷达图（满分 100，越接近外圈越好）</div></div>")
    H.append("</div></section>")

    H.append("<section><h2>2. 对比依据</h2><div class='basis-box'>")
    H.append("<p><b>坐标归一化</b>：两端画布尺度不同（Figma ~393×852 / 鸿蒙 ~1320×2856），"
             "统一归一化到 [0,1] 空间后比较。归一化坐标同时用作组件对比可视化的百分比定位。</p>")
    H.append(f"<ul><li>尺度比：宽 {r['scale_x']:.3f} / 高 {r['scale_y']:.3f}，宽高比误差 {r['aspect_err']*100:.2f}%</li>"
             f"<li>文本锚点对齐：{r['n_anchor']} 个锚点，水平偏移 {r['align_dx']:.4f}，垂直偏移 {r['align_dy']:.4f}</li></ul>")
    H.append("<p style='margin-top:8px'><b>三阶段节点匹配</b>（各阶段内部均采用<b>匈牙利算法</b>做全局最优 1:1 分配）：</p><ul>"
             "<li><b>文本精确匹配</b>：两端文本完全一致（去空格小写）的节点配对。唯一候选直接配对（不要求位置重叠），多候选按 IoU 全局最优分配。例如 Figma 中文本「消息」与鸿蒙中 Text「消息」自动配对。</li>"
             f"<li><b>文本模糊匹配</b>：两端文本不完全相同但综合权重 w = 0.7×文本相似度 + 0.3×IoU ≥ {TEXT_FUZZY} 的配对。例如「设置中心」与「设置」可模糊配对。</li>"
             f"<li><b>空间 IoU 匹配</b>：当节点没有文本（如容器、图片、图标）无法通过文字配对时，"
             f"改为比较两端节点在画布上的<b>位置重叠度</b>（IoU = 交集面积 / 并集面积）。"
             f"IoU ≥ {IOU_MATCH} 表示两个节点位置和面积有 {int(IOU_MATCH*100)}% 以上重叠，"
             f"认为是同一个 UI 组件。按<b>类别配对矩阵（CAN_PAIR）</b>约束，允许 Icon↔Image、Divider↔Shape 等跨细分配对。</li></ul>")
    H.append("<p style='margin-top:8px'><b>六维度评分</b>：</p><ul>"
             f"<li><b>S1 位置与尺寸({int(r['weights']['S1']*100)}%)</b>：Δx,Δy ≤ {POS_TOL}，Δw,Δh ≤ {SIZE_TOL} 为合格（归一化比例，明细中括号内为设计稿像素近似值）；文本对跳过 Δw</li>"
             f"<li><b>S2 文本内容({int(r['weights']['S2']*100)}%)</b>：精确匹配数 / max(两端文本数)</li>"
             f"<li><b>S3 样式({int(r['weights']['S3']*100)}%)</b>：非文本样式（背景色 CIE76 ΔE ≤ {COLOR_DE}，透明度差 ≤ {OPACITY_TOL}，圆角差 ≤ 2px）× 0.2 "
             f"+ 文本样式（字号差 ≤ {FONT_SIZE_TOL}fp，字色 ΔE ≤ {COLOR_DE}，字重差 ≤ {FONT_WEIGHT_TOL}，截断压缩比评估）× 0.8</li>"
             f"<li><b>S4 结构与层级({int(r['weights']['S4']*100)}%)</b>：深度相似度40% + 层级分布余弦30% + 父子保持率30%</li>"
             f"<li><b>S5 类型分布({int(r['weights']['S5']*100)}%)</b>：五类节点占比向量的余弦相似度</li>"
             f"<li><b>S6 节点数量({int(r['weights']['S6']*100)}%)</b>：1 - |数量差| / max(数量)</li></ul>")
    H.append("</div></section>")

    H.append("<section><h2>3. 组件对比可视化</h2>")
    H.append("<div class='controls'>"
             "<button class='active' onclick='filterBoxes(\"all\",this)'>全部</button>"
             "<button onclick='filterBoxes(\"pass\",this)'>仅合格</button>"
             "<button onclick='filterBoxes(\"fail\",this)'>仅不合格</button>"
             "<button onclick='filterBoxes(\"text\",this)'>仅文本匹配</button>"
             "<button onclick='filterBoxes(\"spatial\",this)'>仅空间匹配</button>"
             "<button onclick='filterBoxes(\"missing-f\",this)'>Figma特有</button>"
             "<button onclick='filterBoxes(\"missing-h\",this)'>鸿蒙特有</button>"
             "</div>")
    unf = r["unf"]
    unh = r["unh"]
    H.append("<div class='image-compare'>")
    for side, img_src, label in [("figma", figma_img, "Figma 设计稿"), ("harmony", harmony_img, "鸿蒙 实现端")]:
        H.append(f"<div class='image-panel'><h3>{label}</h3><div class='image-wrap' id='{side}-img'>")
        H.append(f"<img src='{img_src}' alt='{label}'>")
        for p in pairs:
            n = p["fn"] if side == "figma" else p["hn"]
            ox, oy, ow, oh = n.get("ox"), n.get("oy"), n.get("ow"), n.get("oh")
            if ox is None or ow is None or ow <= 0 or oh is None or oh <= 0:
                continue
            cls = "box " + ("pass" if p["ok"] else "fail") + " " + ("text-match" if p["is_text"] else "spatial-match")
            H.append(f"<div class='{cls}' data-cat='matched' data-ok='{1 if p['ok'] else 0}' data-method='{p['method']}' "
                     f"style='left:{ox*100:.2f}%;top:{oy*100:.2f}%;width:{ow*100:.2f}%;height:{oh*100:.2f}%'>"
                     f"<span class='box-num'>{p['idx']}</span></div>")
        if side == "figma":
            for j, n in enumerate(unf):
                ox, oy, ow, oh = n.get("ox"), n.get("oy"), n.get("ow"), n.get("oh")
                if ox is None or ow is None or ow <= 0 or oh is None or oh <= 0:
                    continue
                H.append(f"<div class='box missing-f' data-cat='missing-f' "
                         f"style='left:{ox*100:.2f}%;top:{oy*100:.2f}%;width:{ow*100:.2f}%;height:{oh*100:.2f}%'>"
                         f"<span class='box-num'>F{j+1}</span></div>")
        else:
            for j, n in enumerate(unh):
                ox, oy, ow, oh = n.get("ox"), n.get("oy"), n.get("ow"), n.get("oh")
                if ox is None or ow is None or ow <= 0 or oh is None or oh <= 0:
                    continue
                H.append(f"<div class='box missing-h' data-cat='missing-h' "
                         f"style='left:{ox*100:.2f}%;top:{oy*100:.2f}%;width:{ow*100:.2f}%;height:{oh*100:.2f}%'>"
                         f"<span class='box-num'>H{j+1}</span></div>")
        H.append("</div></div>")
    H.append("</div>")
    H.append("<div class='legend'>"
             "<div class='legend-item'><div class='legend-color' style='border-color:#00b894;background:rgba(0,184,148,.12)'></div>合格（位置尺寸在容差内）</div>"
             "<div class='legend-item'><div class='legend-color' style='border-color:#e74c3c;background:rgba(231,76,60,.15)'></div>不合格（位置或尺寸超出容差）</div>"
             "<div class='legend-item'><div class='legend-color' style='border-style:solid;border-color:#555'></div>文本匹配</div>"
             "<div class='legend-item'><div class='legend-color' style='border-style:dashed;border-color:#555'></div>空间匹配（无文本，按位置重叠度配对）</div>"
             "<div class='legend-item'><div class='legend-color' style='border-color:#e67e22;border-style:dotted;background:rgba(230,126,18,.12)'></div>Figma有/鸿蒙缺失</div>"
             "<div class='legend-item'><div class='legend-color' style='border-color:#9b59b6;border-style:dotted;background:rgba(155,89,182,.12)'></div>鸿蒙有/Figma没有</div>"
             "</div>")
    H.append("<script>"
             "function filterBoxes(f,btn){"
             "document.querySelectorAll('.box').forEach(function(b){"
             "var cat=b.dataset.cat||'',ok=b.dataset.ok==='1',m=b.dataset.method||'';"
             "var show=(f==='all')"
             "||(f==='pass'&&cat==='matched'&&ok)"
             "||(f==='fail'&&cat==='matched'&&!ok)"
             "||(f==='text'&&m.startsWith('文本'))"
             "||(f==='spatial'&&cat==='matched'&&!m.startsWith('文本'))"
             "||(f==='missing-f'&&cat==='missing-f')"
             "||(f==='missing-h'&&cat==='missing-h');"
             "b.classList.toggle('hidden',!show);});"
             "document.querySelectorAll('.controls button').forEach(function(b){b.classList.remove('active');});"
             "btn.classList.add('active');}"
             "</script>")
    H.append("</section>")

    H.append("<section>")
    H.append(f"<div class='collapsible-header' onclick='toggleSection(this)'>"
             f"<span>4. 位置与尺寸配对明细</span>"
             f"<span class='arrow'></span></div>")
    H.append("<div class='collapsible-content'>")
    H.append("<table id='pair-table'><thead><tr>"
             "<th>#</th><th>匹配方式</th><th>Figma节点</th><th>鸿蒙节点</th>"
             f"<th>Δx<span class='th-help'>?<span class='tip'>水平位置偏差（归一化比例），≤{POS_TOL} 为合格；括号内为设计稿像素近似值</span></span></th>"
             f"<th>Δy<span class='th-help'>?<span class='tip'>垂直位置偏差（归一化比例），≤{POS_TOL} 为合格；括号内为设计稿像素近似值</span></span></th>"
             f"<th>Δw<span class='th-help'>?<span class='tip'>宽度偏差（归一化比例），≤{SIZE_TOL} 为合格（文本对跳过不比较）；括号内为设计稿像素近似值</span></span></th>"
             f"<th>Δh<span class='th-help'>?<span class='tip'>高度偏差（归一化比例），≤{SIZE_TOL} 为合格；括号内为设计稿像素近似值</span></span></th>"
             "<th>IoU<span class='th-help'>?<span class='tip'>交并比：两端节点位置重叠度，越高越相似</span></span></th>"
             "<th>结果</th></tr></thead><tbody>")
    for p in pairs:
        dw_disp = "—" if p["is_text"] else f"{p['dw']:.4f} (≈{p['dw_px']:.1f}px)"
        dx_cls = " class='bad-val'" if p["dx"] is not None and p["dx"] > POS_TOL else ""
        dy_cls = " class='bad-val'" if p["dy"] is not None and p["dy"] > POS_TOL else ""
        dw_cls = " class='bad-val'" if (not p["is_text"] and p["dw"] is not None and p["dw"] > SIZE_TOL) else ""
        dh_cls = " class='bad-val'" if p["dh"] is not None and p["dh"] > SIZE_TOL else ""
        fx, fy, fw, fh = _box_pct(p["fn"])
        hx, hy, hw, hh = _box_pct(p["hn"])
        fn, hn = p["fn"], p["hn"]
        fnx = f"{fn['ox']:.6f}" if fn.get("ox") is not None else ""
        fny = f"{fn['oy']:.6f}" if fn.get("oy") is not None else ""
        fnw = f"{fn['ow']:.6f}" if fn.get("ow") is not None else ""
        fnh = f"{fn['oh']:.6f}" if fn.get("oh") is not None else ""
        hnx = f"{hn['ox']:.6f}" if hn.get("ox") is not None else ""
        hny = f"{hn['oy']:.6f}" if hn.get("oy") is not None else ""
        hnw = f"{hn['ow']:.6f}" if hn.get("ow") is not None else ""
        hnh = f"{hn['oh']:.6f}" if hn.get("oh") is not None else ""
        H.append(f"<tr class='{'row-fail' if not p['ok'] else ''}' "
                 f"data-idx='{p['idx']}' data-ok='{1 if p['ok'] else 0}' "
                 f"data-fx='{fx}' data-fy='{fy}' data-fw='{fw}' data-fh='{fh}' "
                 f"data-hx='{hx}' data-hy='{hy}' data-hw='{hw}' data-hh='{hh}' "
                 f"data-fnx='{fnx}' data-fny='{fny}' data-fnw='{fnw}' data-fnh='{fnh}' "
                 f"data-hnx='{hnx}' data-hny='{hny}' data-hnw='{hnw}' data-hnh='{hnh}' "
                 f"data-iou='{p['iou']:.3f}'>"
                 f"<td>{p['idx']}</td>"
                 f"<td><span class='badge badge-method'>{_esc(p['method'])}</span></td>"
                 f"<td class='text-cell'>{_esc(_node_display_label(p['fn']))}</td>"
                 f"<td class='text-cell'>{_esc(_node_display_label(p['hn']))}</td>"
                 f"<td{dx_cls}>{p['dx']:.4f} (≈{p['dx_px']:.1f}px)</td><td{dy_cls}>{p['dy']:.4f} (≈{p['dy_px']:.1f}px)</td>"
                 f"<td{dw_cls}>{dw_disp}</td><td{dh_cls}>{p['dh']:.4f} (≈{p['dh_px']:.1f}px)</td>"
                 f"<td>{p['iou']:.3f}</td>"
                 f"<td><span class='badge {'badge-pass' if p['ok'] else 'badge-fail'}'>"
                 f"{'✓合格' if p['ok'] else '✗不合格'}</span></td></tr>")
    H.append("</tbody></table>")
    H.append("<div class='pagination' id='pair-table-pagination'></div>")
    _s1 = d["S1"]
    H.append(_formula_box(
        "S1 位置与尺寸评分",
        "合格配对数 / 总配对数 × 100",
        f"{_s1['pass']} / {_s1['total']} × 100",
        _s1['score'],
        extra=f"共 {_s1['total']} 个配对，合格 {_s1['pass']}，不合格 {_s1['total'] - _s1['pass']}",
    ))
    H.append("</div></section>")

    H.append(f"<div id='pair-popup' class='pair-popup'>"
             f"<button class='popup-close' id='popup-close'>×</button>"
             f"<div class='popup-title' id='popup-title'></div>"
             f"<div class='popup-imgs'>"
             f"<div class='popup-panel'><h4>Figma 设计稿</h4>"
             f"<div class='popup-img-wrap' id='popup-fwrap'>"
             f"<img src='{ref_norm_img}' alt='Figma'>"
             f"<div class='popup-box' id='popup-fbox'></div></div></div>"
             f"<div class='popup-panel'><h4>鸿蒙 实现端</h4>"
             f"<div class='popup-img-wrap' id='popup-hwrap'>"
             f"<img src='{cand_norm_img}' alt='鸿蒙'>"
             f"<div class='popup-box' id='popup-hbox'></div></div></div>"
             f"</div></div>")

    s2 = d["S2"]
    tp = s2["text_pairs"]
    H.append("<section>")
    H.append(f"<div class='collapsible-header' onclick='toggleSection(this)'>"
             f"<span>5. 文本内容配对明细</span>"
             f"<span class='arrow'></span></div>")
    H.append("<div class='collapsible-content'>")
    if tp or s2["missing_nodes"] or s2["extra_nodes"]:
        H.append("<table id='text-pair-table'><thead><tr>"
                 "<th>#</th><th>匹配方式</th><th>Figma文本</th><th>鸿蒙文本</th>"
                 "<th>相似度<span class='th-help'>?<span class='tip'>文本相似度，1.0 为完全一致，≥0.8 为模糊匹配</span></span></th>"
                 "<th>结果</th></tr></thead><tbody>")
        for i, p in enumerate(tp):
            fn, hn = p["fn"], p["hn"]
            H.append(f"<tr {_pair_data_attrs(fn, hn, f'T{i+1}', True, p['iou'])}>"
                     f"<td>T{i+1}</td>"
                     f"<td><span class='badge badge-method'>{_esc(p['method'])}</span></td>"
                     f"<td class='text-cell'>{_esc(_node_label(fn))}</td>"
                     f"<td class='text-cell'>{_esc(_node_label(hn))}</td>"
                     f"<td>{p['ratio']:.4f}</td>"
                     f"<td><span class='badge badge-pass'>✓匹配</span></td></tr>")
        for i, n in enumerate(s2["missing_nodes"]):
            H.append(f"<tr class='row-fail' {_single_data_attrs(n, f'M{i+1}', False, 'f')}>"
                     f"<td>M{i+1}</td>"
                     f"<td><span class='badge badge-fail'>缺失</span></td>"
                     f"<td class='text-cell'>{_esc(_node_label(n))}</td>"
                     f"<td class='text-cell' style='color:#aaa'>—</td>"
                     f"<td>—</td>"
                     f"<td><span class='badge badge-fail'>✗缺失</span></td></tr>")
        for i, n in enumerate(s2["extra_nodes"]):
            H.append(f"<tr class='row-fail' {_single_data_attrs(n, f'X{i+1}', False, 'h')}>"
                     f"<td>X{i+1}</td>"
                     f"<td><span class='badge badge-fail'>多余</span></td>"
                     f"<td class='text-cell' style='color:#aaa'>—</td>"
                     f"<td class='text-cell'>{_esc(_node_label(n))}</td>"
                     f"<td>—</td>"
                     f"<td><span class='badge badge-fail'>✗多余</span></td></tr>")
        H.append("</tbody></table>")
        H.append("<div class='pagination' id='text-pair-table-pagination'></div>")
    else:
        H.append("<p style='font-size:13px;color:#888'>无文本配对数据</p>")
    H.append(_formula_box(
        "S2 文本内容评分",
        "精确匹配数 / max(Figma文本数, 鸿蒙文本数) × 100",
        f"{s2['matched']} / max({s2['f_count']}, {s2['h_count']}) × 100",
        s2['score'],
        extra=f"匹配 {s2['matched'] + s2['fuzzy_count']}：精确 {s2['matched']}，模糊 {s2['fuzzy_count']}"
              f"；缺失 {len(s2['missing_nodes'])}；多余 {len(s2['extra_nodes'])}",
    ))
    H.append("</div></section>")

    s3 = d["S3"]
    H.append("<section>")
    H.append(f"<div class='collapsible-header' onclick='toggleSection(this)'>"
             f"<span>6. 样式配对明细</span>"
             f"<span class='arrow'></span></div>")
    H.append("<div class='collapsible-content'>")
    # ---- 文本样式对比明细 ----
    td = s3.get("text_details", [])
    if td:
        H.append(f"<div class='sub-section-title'>"
                 f"文本样式对比明细</div>")
        H.append("<table id='text-style-table'><thead><tr>"
                 "<th>#</th><th>Figma节点</th><th>鸿蒙节点</th>"
                 "<th>字号</th><th>字色</th><th>字重</th>"
                 "<th>截断风险</th><th>得分</th><th>结果</th>"
                 "</tr></thead><tbody>")
        for i, t in enumerate(td):
            fn, hn = t["fn"], t["hn"]
            ok = t["ok"]
            iou = t["iou"]
            # 构建 data-tstyle JSON 供 anno-panel 使用
            tstyle = {}
            if t.get("fontSize"):
                tstyle["fontSize"] = t["fontSize"]
            if t.get("fontColor"):
                tstyle["fontColor"] = t["fontColor"]
            if t.get("fontWeight"):
                tstyle["fontWeight"] = t["fontWeight"]
            if t.get("truncation"):
                tstyle["truncation"] = t["truncation"]
            tstyle_json = _esc(json.dumps(tstyle, ensure_ascii=False))
            # 字号单元格
            fs = t.get("fontSize")
            if fs:
                fs_cell = (f"<span class='badge {'badge-pass' if fs['ok'] else 'badge-fail'}'>"
                           f"{fs['f_val']}px→{fs['h_val']}fp"
                           f" <span style='font-size:10px'>换算{fs['figma_fp']}fp 差{fs['diff']}</span></span>")
            else:
                fs_cell = "<span style='color:#888'>—</span>"
            # 字色单元格
            fc = t.get("fontColor")
            if fc:
                fc_cell = (f"<span class='color-swatch' style='background:{_css_color(fc['f_val'])}'></span>"
                           f"<span class='color-val'>{_esc(fc['f_val'])}</span>"
                           f"<span class='color-swatch' style='background:{_css_color(fc['h_val'], alpha_first=True)}'></span>"
                           f"<span class='color-val'>{_esc(fc['h_val'])}</span>"
                           f"<span class='badge {'badge-pass' if fc['ok'] else 'badge-fail'}'>ΔE {fc['de']}</span>")
            else:
                fc_cell = "<span style='color:#888'>—</span>"
            # 字重单元格
            fw = t.get("fontWeight")
            if fw:
                fw_cell = (f"<span class='badge {'badge-pass' if fw['ok'] else 'badge-fail'}'>"
                           f"{fw['f_val']}→{fw['h_val']}"
                           f" <span style='font-size:10px'>差{fw['diff']}</span></span>")
            else:
                fw_cell = "<span style='color:#888'>—</span>"
            # 截断风险单元格
            tr = t.get("truncation")
            if tr:
                risk_colors = {"无风险": "#00b894", "低风险": "#f39c12", "中风险": "#e67e22", "高风险": "#e74c3c"}
                rc = risk_colors.get(tr["risk"], "#888")
                tr_cell = (f"<span style='color:{rc};font-weight:600'>{tr['risk']}</span>"
                           f" <span style='font-size:10px;color:#888'>压缩比 {tr['width_ratio']}</span>")
            else:
                tr_cell = "<span style='color:#888'>—</span>"
            H.append(f"<tr class='{'row-fail' if not ok else ''}' "
                     f"{_pair_data_attrs(fn, hn, f'T{i+1}', ok, iou)} "
                     f"data-tstyle='{tstyle_json}'>"
                     f"<td>T{i+1}</td>"
                     f"<td class='text-cell'>{_esc(_node_label(fn))}</td>"
                     f"<td class='text-cell'>{_esc(_node_label(hn))}</td>"
                     f"<td>{fs_cell}</td>"
                     f"<td>{fc_cell}</td>"
                     f"<td>{fw_cell}</td>"
                     f"<td>{tr_cell}</td>"
                     f"<td><strong>{t['score']:.1f}</strong></td>"
                     f"<td><span class='badge {'badge-pass' if ok else 'badge-fail'}'>"
                     f"{'✓合格' if ok else '✗不合格'}</span></td></tr>")
        H.append("</tbody></table>")
        H.append("<div class='pagination' id='text-style-table-pagination'></div>")
    else:
        H.append("<p style='font-size:13px;color:#888'>无文本样式对比数据</p>")
    # ---- 非文本样式对比明细 ----
    nd = s3.get("non_text_details", [])
    if nd:
        H.append(f"<div class='sub-section-title'>"
                 f"非文本样式对比明细</div>")
        H.append("<table id='non-text-style-table'><thead><tr>"
                 "<th>#</th><th>Figma节点</th><th>鸿蒙节点</th>"
                 "<th>背景色</th><th>圆角</th><th>透明度</th>"
                 "<th>得分</th><th>结果</th>"
                 "</tr></thead><tbody>")
        for i, nt in enumerate(nd):
            fn, hn = nt["fn"], nt["hn"]
            ok = nt["ok"]
            iou = nt["iou"]
            # 构建 data-ntstyle JSON 供 anno-panel 使用
            ntstyle = {}
            if nt.get("color"):
                ntstyle["color"] = nt["color"]
            if nt.get("cornerRadius"):
                ntstyle["cornerRadius"] = nt["cornerRadius"]
            if nt.get("opacity"):
                ntstyle["opacity"] = nt["opacity"]
            ntstyle_json = _esc(json.dumps(ntstyle, ensure_ascii=False))
            # 背景色单元格
            cl = nt.get("color")
            if cl:
                cl_cell = (f"<span class='color-swatch' style='background:{_css_color(cl['f_val'])}'></span>"
                           f"<span class='color-val'>{_esc(cl['f_val'])}</span>"
                           f"<span class='color-swatch' style='background:{_css_color(cl['h_val'], alpha_first=True)}'></span>"
                           f"<span class='color-val'>{_esc(cl['h_val'])}</span>"
                           f"<span class='badge {'badge-pass' if cl['ok'] else 'badge-fail'}'>ΔE {cl['de']}</span>")
            else:
                cl_cell = "<span style='color:#888'>—</span>"
            # 圆角单元格
            cr = nt.get("cornerRadius")
            if cr:
                cr_cell = (f"<span class='badge {'badge-pass' if cr['ok'] else 'badge-fail'}'>"
                           f"{cr['f_val']}→{cr['h_val']}"
                           f" <span style='font-size:10px'>差{cr['diff']}</span></span>")
            else:
                cr_cell = "<span style='color:#888'>—</span>"
            # 透明度单元格
            op = nt.get("opacity")
            if op:
                op_cell = (f"<span class='badge {'badge-pass' if op['ok'] else 'badge-fail'}'>"
                           f"{op['f_val']}→{op['h_val']}"
                           f" <span style='font-size:10px'>差{op['diff']}</span></span>")
            else:
                op_cell = "<span style='color:#888'>—</span>"
            H.append(f"<tr class='{'row-fail' if not ok else ''}' "
                     f"{_pair_data_attrs(fn, hn, f'N{i+1}', ok, iou)} "
                     f"data-ntstyle='{ntstyle_json}'>"
                     f"<td>N{i+1}</td>"
                     f"<td class='text-cell'>{_esc(fn.get('type', '-'))}</td>"
                     f"<td class='text-cell'>{_esc(hn.get('type', '-'))}</td>"
                     f"<td>{cl_cell}</td>"
                     f"<td>{cr_cell}</td>"
                     f"<td>{op_cell}</td>"
                     f"<td><strong>{nt['score']:.1f}</strong></td>"
                     f"<td><span class='badge {'badge-pass' if ok else 'badge-fail'}'>"
                     f"{'✓合格' if ok else '✗不合格'}</span></td></tr>")
        H.append("</tbody></table>")
        H.append("<div class='pagination' id='non-text-style-table-pagination'></div>")
    else:
        H.append("<p style='font-size:13px;color:#888'>无非文本样式对比数据</p>")
    H.append(_formula_box(
        "S3 样式评分",
        "非文本样式 × 0.2 + 文本样式 × 0.8",
        f"{s3['non_text_score']:.1f} × 0.2 + {s3['text_score']:.1f} × 0.8",
        s3['score'],
        extra=f"非文本：背景色 {s3['color_pass']}/{s3['color_items']}，透明度 {s3['op_pass']}/{s3['op_items']}，圆角 {s3['cr_pass']}/{s3['cr_items']}；"
              f"文本：字号 {s3['fs_pass']}/{s3['fs_items']}，字色 {s3['fc_pass']}/{s3['fc_items']}，字重 {s3['fw_pass']}/{s3['fw_items']}，截断 {s3['tr_pass']}/{s3['tr_items']}",
    ))
    H.append("</div></section>")

    s4 = d["S4"]
    H.append("<section>")
    H.append(f"<div class='collapsible-header' onclick='toggleSection(this)'>"
             f"<span>7. 结构与层级配对明细</span>"
             f"<span class='arrow'></span></div>")
    H.append("<div class='collapsible-content'>")
    flv, hlv = s4["flv"], s4["hlv"]
    maxdepth4 = max(s4["maxf"], s4["maxh"])
    max_count4 = max(max(flv) if flv else 1, max(hlv) if hlv else 1) or 1
    H.append(f"<div class='sub-section-title'>层级分布对比（深度相似度 {s4['depth_sim']:.3f}，余弦 {s4['level_cos']:.3f}）</div>")
    H.append("<div class='dist-legend'><span><span class='dot' style='background:#00b894'></span>Figma</span>"
             "<span><span class='dot' style='background:#3498db'></span>鸿蒙</span></div>")
    H.append("<table class='dist-table'><thead><tr>"
             "<th>层级</th><th>Figma数量</th><th>鸿蒙数量</th><th>差异</th><th>分布对比</th>"
             "</tr></thead><tbody>")
    for depth in range(maxdepth4 + 1):
        fc4 = flv[depth] if depth < len(flv) else 0
        hc4 = hlv[depth] if depth < len(hlv) else 0
        diff4 = fc4 - hc4
        fwp = fc4 / max_count4 * 100
        hwp = hc4 / max_count4 * 100
        H.append(f"<tr><td>{depth}</td><td>{fc4}</td><td>{hc4}</td>"
                 f"<td class='{'' if diff4 == 0 else 'bad-val'}'>{diff4:+d}</td>"
                 f"<td><div class='dual-bar'>"
                 f"<div class='dual-bar-f' style='width:{fwp:.1f}%'></div>"
                 f"<div class='dual-bar-h' style='width:{hwp:.1f}%'></div>"
                 f"</div></td></tr>")
    H.append("</tbody></table>")
    H.append(f"<div class='sub-section-title'>结构指标摘要</div>")
    H.append(f"<div class='metric-grid'>"
             f"<div class='metric-item'><span>最大深度</span><b>Figma {s4['maxf']} / 鸿蒙 {s4['maxh']}</b></div>"
             f"<div class='metric-item'><span>深度相似度</span><b>{s4['depth_sim']:.3f}</b></div>"
             f"<div class='metric-item'><span>层级分布余弦</span><b>{s4['level_cos']:.3f}</b></div>"
             f"<div class='metric-item'><span>平均分支因子</span><b>Figma {s4['fb']:.2f} / 鸿蒙 {s4['hb']:.2f}</b></div>"
             f"<div class='metric-item'><span>父子保持率</span><b>{s4['preserved']}/{s4['checked']}（{s4['parent_pres']:.3f}）</b></div>"
             f"</div>")
    pd4 = s4["parent_details"]
    if pd4:
        pfail4 = s4["checked"] - s4["preserved"]
        H.append(f"<div class='sub-section-title'>父子保持率明细（共 {len(pd4)} 对，保持 {s4['preserved']}，未保持 {pfail4}）</div>")
        H.append("<table id='structure-table'><thead><tr>"
                 "<th>#</th><th>匹配方式</th><th>Figma节点</th><th>鸿蒙节点</th>"
                 "<th>Figma父节点</th><th>鸿蒙父节点</th><th>结果</th>"
                 "</tr></thead><tbody>")
        for i, p in enumerate(pd4):
            fn, hn = p["fn"], p["hn"]
            fp, hp = p["fp"], p["hp"]
            mlbl = "文本匹配" if p["method"].startswith("text") else "空间匹配"
            fpx, fpy, fpw, fph = _box_pct(fp) if fp else ("", "", "", "")
            hpx, hpy, hpw, hph = _box_pct(hp) if hp else ("", "", "", "")
            fdepth = fn.get("depth", 0)
            hdepth = hn.get("depth", 0)
            fpdepth = fp.get("depth", 0) if fp else -1
            hpdepth = hp.get("depth", 0) if hp else -1
            H.append(f"<tr class='{'row-fail' if not p['preserved'] else ''}' "
                     f"{_pair_data_attrs(fn, hn, f'P{i+1}', p['preserved'], p['iou'])} "
                     f"data-fpx='{fpx}' data-fpy='{fpy}' data-fpw='{fpw}' data-fph='{fph}' "
                     f"data-hpx='{hpx}' data-hpy='{hpy}' data-hpw='{hpw}' data-hph='{hph}' "
                     f"data-fdepth='{fdepth}' data-hdepth='{hdepth}' "
                     f"data-fpdepth='{fpdepth}' data-hpdepth='{hpdepth}'>"
                     f"<td>P{i+1}</td>"
                     f"<td><span class='badge badge-method'>{_esc(mlbl)}</span></td>"
                     f"<td class='text-cell'>{_esc(_node_display_label(fn))}</td>"
                     f"<td class='text-cell'>{_esc(_node_display_label(hn))}</td>"
                     f"<td class='text-cell'>{_esc(_node_display_label(fp)) if fp else '—'}</td>"
                     f"<td class='text-cell'>{_esc(_node_display_label(hp)) if hp else '—'}</td>"
                     f"<td><span class='badge {'badge-pass' if p['preserved'] else 'badge-fail'}'>"
                     f"{'✓保持' if p['preserved'] else '✗未保持'}</span></td></tr>")
        H.append("</tbody></table>")
        H.append("<div class='pagination' id='structure-table-pagination'></div>")
    else:
        H.append("<p style='font-size:13px;color:#888'>无父子保持率明细数据</p>")
    H.append(_formula_box(
        "S4 结构与层级评分",
        "(0.4 × 深度相似度 + 0.3 × 层级分布余弦 + 0.3 × 父子保持率) × 100",
        f"(0.4 × {s4['depth_sim']:.3f} + 0.3 × {s4['level_cos']:.3f} + 0.3 × {s4['parent_pres']:.3f}) × 100",
        s4['score'],
        extra=f"深度相似度={s4['depth_sim']:.3f}（1 - |{s4['maxf']}-{s4['maxh']}| / {max(s4['maxf'], s4['maxh']) or 1}），"
              f"层级余弦={s4['level_cos']:.3f}，父子保持率={s4['parent_pres']:.3f}（{s4['preserved']}/{s4['checked']}）",
    ))
    H.append("</div></section>")

    s5 = d["S5"]
    H.append("<section>")
    H.append(f"<div class='collapsible-header' onclick='toggleSection(this)'>"
             f"<span>8. 类型分布配对明细</span>"
             f"<span class='arrow'></span></div>")
    H.append("<div class='collapsible-content'>")
    H.append(f"<div class='sub-section-title'>类别分布对比（Figma {s5['ftot']} 节点 / 鸿蒙 {s5['htot']} 节点）</div>")
    H.append("<div class='dist-legend'><span><span class='dot' style='background:#00b894'></span>Figma</span>"
             "<span><span class='dot' style='background:#3498db'></span>鸿蒙</span></div>")
    H.append("<table class='dist-table'><thead><tr>"
             "<th>类别</th><th>Figma数量</th><th>Figma占比</th><th>鸿蒙数量</th><th>鸿蒙占比</th><th>占比对比</th>"
             "</tr></thead><tbody>")
    cats5 = ["Container", "Text", "Visual", "Interactive", "Other"]
    cat_names = {"Container": "容器", "Text": "文本", "Visual": "视觉", "Interactive": "交互", "Other": "其他"}
    for c in cats5:
        fc5 = s5["fc"][c]
        hc5 = s5["hc"][c]
        fpct = fc5 / s5["ftot"] * 100 if s5["ftot"] else 0
        hpct = hc5 / s5["htot"] * 100 if s5["htot"] else 0
        H.append(f"<tr><td>{cat_names[c]}</td><td>{fc5}</td><td>{fpct:.1f}%</td>"
                 f"<td>{hc5}</td><td>{hpct:.1f}%</td>"
                 f"<td><div class='dual-bar'>"
                 f"<div class='dual-bar-f' style='width:{fpct:.1f}%'></div>"
                 f"<div class='dual-bar-h' style='width:{hpct:.1f}%'></div>"
                 f"</div></td></tr>")
    H.append("</tbody></table>")
    _s5_cats = ["Container", "Text", "Visual", "Interactive", "Other"]
    _s5_cat_names = {"Container": "容器", "Text": "文本", "Visual": "视觉", "Interactive": "交互", "Other": "其他"}
    _s5_fvec = [f"{s5['fc'][c]/s5['ftot']:.3f}" for c in _s5_cats]
    _s5_hvec = [f"{s5['hc'][c]/s5['htot']:.3f}" for c in _s5_cats]
    H.append(_formula_box(
        "S5 类型分布评分",
        "余弦相似度(Figma占比向量, 鸿蒙占比向量) × 100",
        f"cos([{', '.join(_s5_fvec)}], [{', '.join(_s5_hvec)}]) × 100",
        s5['score'],
        extra=f"五类：容器/文本/视觉/交互/其他，占比 = 该类节点数 / 总节点数；Figma {s5['ftot']} / 鸿蒙 {s5['htot']}",
    ))
    H.append("</div></section>")

    s6 = d["S6"]
    H.append("<section>")
    H.append(f"<div class='collapsible-header' onclick='toggleSection(this)'>"
             f"<span>9. 节点数量明细</span>"
             f"<span class='arrow'></span></div>")
    H.append("<div class='collapsible-content'>")
    max_nc = max(s6["nf"], s6["nh"]) or 1
    H.append("<div class='dist-legend'><span><span class='dot' style='background:#00b894'></span>Figma</span>"
             "<span><span class='dot' style='background:#3498db'></span>鸿蒙</span></div>")
    H.append("<table class='dist-table'><thead><tr>"
             "<th>指标</th><th>数量</th><th>对比</th>"
             "</tr></thead><tbody>")
    for lbl, val in [("Figma 总节点数", s6["nf"]), ("鸿蒙 总节点数", s6["nh"])]:
        wp = val / max_nc * 100
        bar_cls = "dual-bar-f" if "Figma" in lbl else "dual-bar-h"
        H.append(f"<tr><td>{lbl}</td><td>{val}</td>"
                 f"<td><div class='dual-bar'><div class='{bar_cls}' style='width:{wp:.1f}%'></div></div></td></tr>")
    diff6 = abs(s6["nh"] - s6["nf"])
    H.append("</tbody></table>")
    H.append(f"<div class='metric-grid'>"
             f"<div class='metric-item'><span>数量差</span><b>{diff6}</b></div>"
             f"<div class='metric-item'><span>得分</span><b>{s6['score']:.1f}</b></div>"
             f"</div>")
    H.append(_formula_box(
        "S6 节点数量评分",
        "(1 - |鸿蒙数 - Figma数| / max(两者)) × 100",
        f"(1 - |{s6['nh']} - {s6['nf']}| / max({s6['nh']}, {s6['nf']})) × 100",
        s6['score'],
        extra=f"Figma {s6['nf']} 节点，鸿蒙 {s6['nh']} 节点",
    ))
    H.append("</div></section>")

    if all_f:
        H.append("<section>")
        H.append(f"<div class='collapsible-header' onclick='toggleSection(this)'>"
                 f"<span style='color:#e67e22'>10. Figma 全量组件（共 {len(all_f)} 个）</span>"
                 f"<span class='arrow'></span></div>")
        H.append("<div class='collapsible-content'>")
        H.append("<table id='unf-table'><thead><tr>"
                 "<th>#</th>"
                 "<th class='th-filter' data-filter='type'>类型 <span class='th-filter-arrow'>▼</span></th>"
                 "<th>节点</th><th>位置(归一化)</th>"
                 "<th>长<span class='th-help'>?<span class='tip'>节点原始像素高度</span></span></th>"
                 "<th>宽<span class='th-help'>?<span class='tip'>节点原始像素宽度</span></span></th>"
                 "<th>IoU<span class='th-help'>?<span class='tip'>与匹配的鸿蒙组件的交并比，未匹配为 —</span></span></th>"
                 "<th>鸿蒙组件编号<span class='th-help'>?<span class='tip'>三阶段节点匹配（匈牙利全局最优分配：文本精确/文本模糊/空间IoU+CAN_PAIR）对应的鸿蒙表#列编号，未匹配为 —</span></span></th>"
                 "<th class='th-filter' data-filter='qual'>合格 <span class='th-filter-arrow'>▼</span><span class='th-help'>?<span class='tip'>已匹配到鸿蒙组件为合格，未匹配为不合格</span></span></th>"
                 "</tr></thead><tbody>")
        for j, item in enumerate(all_f):
            n = item["node"]
            bx, by, bw, bh = _box_pct(n)
            cat = figma_super_category(n)
            h_idx_text = f"H{item['h_idx']+1}" if item.get("h_idx") is not None else "—"
            iou_text = f"{item['iou']:.3f}" if item["matched"] else "—"
            qual_html = "<span class='badge badge-pass'>✓已匹配</span>" if item["qualified"] else "<span class='badge badge-fail'>✗未匹配</span>"
            w_px = n.get("w") or 0
            h_px = n.get("h") or 0
            x_px = n.get("x") or 0
            y_px = n.get("y") or 0
            H.append(f"<tr data-idx='F{j+1}' data-x='{bx}' data-y='{by}' data-w='{bw}' data-h='{bh}' "
                     f"data-ok='{1 if item['qualified'] else 0}' data-cat='{cat}' data-type='{_esc(n.get('type',''))}'>"
                     f"<td>F{j+1}</td>"
                     f"<td>{_esc(n.get('type',''))}</td>"
                     f"<td class='text-cell'>{_esc(_table_label(n))}</td>"
                     f"<td>({n.get('ox',0):.3f}, {n.get('oy',0):.3f}) {n.get('ow',0):.3f}×{n.get('oh',0):.3f}"
                     f" <span style='font-size:11px;color:#999'>({x_px:.0f}px, {y_px:.0f}px) {w_px:.0f}×{h_px:.0f}</span></td>"
                     f"<td>{h_px:.0f}</td>"
                     f"<td>{w_px:.0f}</td>"
                     f"<td>{iou_text}</td>"
                     f"<td>{h_idx_text}</td>"
                     f"<td>{qual_html}</td></tr>")
        H.append("</tbody></table>")
        H.append("<div class='pagination' id='unf-table-pagination'></div>")
        H.append("</div></section>")

    if all_h:
        H.append("<section>")
        H.append(f"<div class='collapsible-header' onclick='toggleSection(this)'>"
                 f"<span style='color:#9b59b6'>{11 if all_f else 10}. 鸿蒙 全量组件（共 {len(all_h)} 个）</span>"
                 f"<span class='arrow'></span></div>")
        H.append("<div class='collapsible-content'>")
        H.append("<table id='unh-table'><thead><tr>"
                 "<th>#</th>"
                 "<th class='th-filter' data-filter='type'>类型 <span class='th-filter-arrow'>▼</span></th>"
                 "<th>节点</th><th>位置(归一化)</th>"
                 "<th>长<span class='th-help'>?<span class='tip'>节点原始像素高度</span></span></th>"
                 "<th>宽<span class='th-help'>?<span class='tip'>节点原始像素宽度</span></span></th>"
                 "<th>IoU<span class='th-help'>?<span class='tip'>与匹配的Figma组件的交并比，未匹配为 —</span></span></th>"
                 "<th>Figma组件编号<span class='th-help'>?<span class='tip'>三阶段节点匹配（匈牙利全局最优分配：文本精确/文本模糊/空间IoU+CAN_PAIR）对应的Figma表#列编号，未匹配为 —</span></span></th>"
                 "<th class='th-filter' data-filter='qual'>合格 <span class='th-filter-arrow'>▼</span><span class='th-help'>?<span class='tip'>已匹配到Figma组件为合格，未匹配为不合格</span></span></th>"
                 "</tr></thead><tbody>")
        for j, item in enumerate(all_h):
            n = item["node"]
            bx, by, bw, bh = _box_pct(n)
            cat = harmony_super_category(n)
            f_idx_text = f"F{item['f_idx']+1}" if item.get("f_idx") is not None else "—"
            iou_text = f"{item['iou']:.3f}" if item["matched"] else "—"
            qual_html = "<span class='badge badge-pass'>✓已匹配</span>" if item["qualified"] else "<span class='badge badge-fail'>✗未匹配</span>"
            w_px = n.get("w") or 0
            h_px = n.get("h") or 0
            x_px = n.get("x") or 0
            y_px = n.get("y") or 0
            H.append(f"<tr data-idx='H{j+1}' data-x='{bx}' data-y='{by}' data-w='{bw}' data-h='{bh}' "
                     f"data-ok='{1 if item['qualified'] else 0}' data-cat='{cat}' data-type='{_esc(n.get('type',''))}'>"
                     f"<td>H{j+1}</td>"
                     f"<td>{_esc(n.get('type',''))}</td>"
                     f"<td class='text-cell'>{_esc(_table_label(n))}</td>"
                     f"<td>({n.get('ox',0):.3f}, {n.get('oy',0):.3f}) {n.get('ow',0):.3f}×{n.get('oh',0):.3f}"
                     f" <span style='font-size:11px;color:#999'>({x_px:.0f}px, {y_px:.0f}px) {w_px:.0f}×{h_px:.0f}</span></td>"
                     f"<td>{h_px:.0f}</td>"
                     f"<td>{w_px:.0f}</td>"
                     f"<td>{iou_text}</td>"
                     f"<td>{f_idx_text}</td>"
                     f"<td>{qual_html}</td></tr>")
        H.append("</tbody></table>")
        H.append("<div class='pagination' id='unh-table-pagination'></div>")
        H.append("</div></section>")

    if all_f:
        H.append(f"<div id='unf-popup' class='pair-popup'>"
                 f"<button class='popup-close' id='unf-popup-close'>×</button>"
                 f"<div class='popup-title' id='unf-popup-title'></div>"
                 f"<div class='popup-imgs'>"
                 f"<div class='popup-panel'><h4>Figma 设计稿</h4>"
                 f"<div class='popup-img-wrap'>"
                 f"<img src='{ref_norm_img}' alt='Figma'>"
                 f"<div class='popup-box' id='unf-popup-box'></div></div></div>"
                 f"</div></div>")
    if all_h:
        H.append(f"<div id='unh-popup' class='pair-popup'>"
                 f"<button class='popup-close' id='unh-popup-close'>×</button>"
                 f"<div class='popup-title' id='unh-popup-title'></div>"
                 f"<div class='popup-imgs'>"
                 f"<div class='popup-panel'><h4>鸿蒙 实现端</h4>"
                 f"<div class='popup-img-wrap'>"
                 f"<img src='{cand_norm_img}' alt='鸿蒙'>"
                 f"<div class='popup-box' id='unh-popup-box'></div></div></div>"
                 f"</div></div>")

    H.append(_build_conclusion(r, d))

    H.append("<script>"
             "function toggleSection(btn){"
             "btn.classList.toggle('collapsed');"
             "btn.nextElementSibling.classList.toggle('collapsed');}"
             "var PAGE_SIZE=15;"
             "function paginate(tableId,page){"
             "var rows=document.querySelectorAll('#'+tableId+' tbody tr');"
             "var visibleRows=Array.prototype.filter.call(rows,function(r){return !r.classList.contains('filter-hidden');});"
             "var total=visibleRows.length;"
             "var totalPages=Math.ceil(total/PAGE_SIZE)||1;"
             "if(page<1)page=1;if(page>totalPages)page=totalPages;"
             "rows.forEach(function(r){r.style.display='none';});"
             "visibleRows.forEach(function(r,i){r.style.display=(i>=(page-1)*PAGE_SIZE&&i<page*PAGE_SIZE)?'':'none';});"
             "var pag=document.getElementById(tableId+'-pagination');"
             "if(!pag)return;"
             "pag.innerHTML='';"
             "var first=document.createElement('button');"
             "first.textContent='首页';"
             "first.disabled=page<=1;"
             "first.onclick=function(){paginate(tableId,1);};"
             "pag.appendChild(first);"
             "var prev=document.createElement('button');"
             "prev.textContent='上一页';"
             "prev.disabled=page<=1;"
             "prev.onclick=function(){paginate(tableId,page-1);};"
             "pag.appendChild(prev);"
             "var info=document.createElement('span');"
             "info.className='page-info';"
             "info.textContent='第 '+page+' / '+totalPages+' 页（共 '+total+' 条）';"
             "pag.appendChild(info);"
             "var next=document.createElement('button');"
             "next.textContent='下一页';"
             "next.disabled=page>=totalPages;"
             "next.onclick=function(){paginate(tableId,page+1);};"
             "pag.appendChild(next);"
             "var last=document.createElement('button');"
             "last.textContent='尾页';"
             "last.disabled=page>=totalPages;"
             "last.onclick=function(){paginate(tableId,totalPages);};"
             "pag.appendChild(last);}"
             "function filterTableRows(tableId,filter,btn){"
             "var rows=document.querySelectorAll('#'+tableId+' tbody tr');"
             "rows.forEach(function(r){"
             "var ok=r.getAttribute('data-ok')==='1',cat=r.getAttribute('data-cat')||'';"
             "var show=(filter==='all')"
             "||(filter==='pass'&&ok)"
             "||(filter==='fail'&&!ok)"
             "||(filter===cat);"
             "r.classList.toggle('filter-hidden',!show);});"
             "if(btn){btn.parentNode.querySelectorAll('button').forEach(function(b){b.classList.remove('active');});btn.classList.add('active');}"
             "paginate(tableId,1);}"
             "function initThFilters(){"
             "document.querySelectorAll('.th-filter').forEach(function(th){"
             "var tableId=th.closest('table').id;var filterType=th.getAttribute('data-filter');"
             "if(!filterType||!tableId)return;"
             "th.addEventListener('click',function(e){"
             "e.stopPropagation();e.preventDefault();"
             "document.querySelectorAll('.th-filter-menu.show').forEach(function(m){if(m.parentNode!==th)m.classList.remove('show');});"
             "var menu=th.querySelector('.th-filter-menu');"
             "if(!menu){"
             "menu=document.createElement('div');menu.className='th-filter-menu';"
             "var options=[];"
             "if(filterType==='type'){"
             "var vals={};document.querySelectorAll('#'+tableId+' tbody tr').forEach(function(r){var v=r.getAttribute('data-type')||'';if(v)vals[v]=true;});"
             "options=[['all','全部']];Object.keys(vals).sort().forEach(function(v){options.push([v,v]);});"
             "}else if(filterType==='qual'){"
             "options=[['all','全部'],['pass','已匹配'],['fail','未匹配']];"
             "}"
             "options.forEach(function(o){var d=document.createElement('div');d.setAttribute('data-val',o[0]);d.textContent=o[1];d.addEventListener('click',function(e){e.stopPropagation();thFilterRows(tableId,filterType,o[0]);menu.querySelectorAll('div').forEach(function(x){x.classList.remove('checked');});d.classList.add('checked');menu.classList.remove('show');});menu.appendChild(d);});"
             "th.appendChild(menu);"
             "}"
             "menu.classList.toggle('show');"
             "});"
             "});"
             "document.addEventListener('click',function(){document.querySelectorAll('.th-filter-menu.show').forEach(function(m){m.classList.remove('show');});});"
             "}"
             "function thFilterRows(tableId,filterType,val){"
             "var rows=document.querySelectorAll('#'+tableId+' tbody tr');"
             "rows.forEach(function(r){"
             "var show=true;"
             "if(filterType==='type'){var tv=r.getAttribute('data-type')||'';show=(val==='all')||(tv===val);}"
             "else if(filterType==='qual'){var ok=r.getAttribute('data-ok')==='1';show=(val==='all')||(val==='pass'&&ok)||(val==='fail'&&!ok);}"
             "r.classList.toggle('filter-hidden',!show);"
             "});"
             "paginate(tableId,1);"
             "}"
             "document.addEventListener('DOMContentLoaded',function(){"
             "document.querySelectorAll('table').forEach(function(t){"
             "if(t.parentNode.classList.contains('table-wrap'))return;"
             "var w=document.createElement('div');w.className='table-wrap';"
             "t.parentNode.insertBefore(w,t);w.appendChild(t);});"
             "['pair-table','text-pair-table','text-style-table','non-text-style-table','structure-table','unf-table','unh-table'].forEach(function(id){"
             "if(document.getElementById(id)){paginate(id,1);}});"
             "initThFilters();"
             "function setBox(el,x,y,w,h,ok){"
             "if(x===''){el.style.display='none';return;}"
             "el.style.display='block';"
             "el.className='popup-box '+(ok?'pass':'fail');"
             "el.style.left=x+'%';el.style.top=y+'%';el.style.width=w+'%';el.style.height=h+'%';}"
             "var popups=[];"
             "function hideAllPopups(){"
             "popups.forEach(function(p){p.el.classList.remove('show');"
             "if(p.active){p.active.classList.remove('row-active');p.active=null;}});"
             "document.querySelectorAll('.anno-line,.anno-panel,.popup-box-other,.popup-box-parent,.depth-label').forEach(function(e){e.remove();});"
             "document.querySelectorAll('.popup-box').forEach(function(e){e.style.borderStyle='';e.style.borderColor='';e.style.background='';e.style.boxShadow='';});}"
             "function setAnnotations(wrapId,x,y,w,h,ox,oy,ow,oh,iou,vx,vy,vw,vh){"
             "var wrap=document.getElementById(wrapId);if(!wrap)return;"
             "wrap.querySelectorAll('.anno-line,.anno-panel,.popup-box-other,.popup-box-parent,.depth-label').forEach(function(e){e.remove();});"
             "if(!x||x==='')return;"
             "var xf=parseFloat(x),yf=parseFloat(y),wf=parseFloat(w),hf=parseFloat(h);"
             "var xL=document.createElement('div');xL.className='anno-line h-dash';xL.style.left='0%';xL.style.top=y+'%';xL.style.width=x+'%';wrap.appendChild(xL);"
             "var yL=document.createElement('div');yL.className='anno-line v-dash';yL.style.left=x+'%';yL.style.top='0%';yL.style.height=y+'%';wrap.appendChild(yL);"
             "var wL=document.createElement('div');wL.className='anno-line h-dash green';wL.style.left=x+'%';wL.style.top=(yf+hf)+'%';wL.style.width=w+'%';wrap.appendChild(wL);"
             "var hL=document.createElement('div');hL.className='anno-line v-dash green';hL.style.left=(xf+wf)+'%';hL.style.top=y+'%';hL.style.height=h+'%';wrap.appendChild(hL);"
             "if(ox&&ox!==''){"
             "var oB=document.createElement('div');oB.className='popup-box-other';oB.style.display='block';oB.style.left=ox+'%';oB.style.top=oy+'%';oB.style.width=ow+'%';oB.style.height=oh+'%';wrap.appendChild(oB);}"
             "var p=document.createElement('div');p.className='anno-panel';"
             "function ai(k,c,v){var it=document.createElement('div');it.className='anno-item';"
             "var ks=document.createElement('span');ks.className='anno-key';ks.style.color=c;ks.textContent=k;"
             "var vs=document.createElement('span');vs.className='anno-val';vs.textContent=v;"
             "it.appendChild(ks);it.appendChild(vs);p.appendChild(it);}"
             "ai('x','#2980b9',vx?parseFloat(vx).toFixed(4):(xf/100).toFixed(4));ai('y','#2980b9',vy?parseFloat(vy).toFixed(4):(yf/100).toFixed(4));"
             "ai('w','#27ae60',vw?parseFloat(vw).toFixed(4):(wf/100).toFixed(4));ai('h','#27ae60',vh?parseFloat(vh).toFixed(4):(hf/100).toFixed(4));"
             "if(ox&&ox!==''){ai('IoU','#8e44ad',parseFloat(iou).toFixed(3));}"
             "wrap.appendChild(p);}"
             "function setAnnotationsPosSize(wrapId,x,y,w,h,ox,oy,ow,oh,iou,vx,vy,vw,vh){"
             "var wrap=document.getElementById(wrapId);if(!wrap)return;"
             "wrap.querySelectorAll('.anno-line,.anno-panel,.popup-box-other,.popup-box-parent,.depth-label').forEach(function(e){e.remove();});"
             "if(!x||x==='')return;"
             "var xf=parseFloat(x),yf=parseFloat(y),wf=parseFloat(w),hf=parseFloat(h);"
             "var xL=document.createElement('div');xL.className='anno-line h-dash';xL.style.left='0%';xL.style.top=y+'%';xL.style.width=x+'%';wrap.appendChild(xL);"
             "var yL=document.createElement('div');yL.className='anno-line v-dash';yL.style.left=x+'%';yL.style.top='0%';yL.style.height=y+'%';wrap.appendChild(yL);"
             "if(ox&&ox!==''){"
             "var oB=document.createElement('div');oB.className='popup-box-other';oB.style.display='block';oB.style.left=ox+'%';oB.style.top=oy+'%';oB.style.width=ow+'%';oB.style.height=oh+'%';wrap.appendChild(oB);}"
             "var p=document.createElement('div');p.className='anno-panel';"
             "function ai(k,c,v){var it=document.createElement('div');it.className='anno-item';"
             "var ks=document.createElement('span');ks.className='anno-key';ks.style.color=c;ks.textContent=k;"
             "var vs=document.createElement('span');vs.className='anno-val';vs.textContent=v;"
             "it.appendChild(ks);it.appendChild(vs);p.appendChild(it);}"
             "ai('x','#2980b9',vx?parseFloat(vx).toFixed(4):(xf/100).toFixed(4));ai('y','#2980b9',vy?parseFloat(vy).toFixed(4):(yf/100).toFixed(4));"
             "ai('w','#27ae60',vw?parseFloat(vw).toFixed(4):(wf/100).toFixed(4));ai('h','#27ae60',vh?parseFloat(vh).toFixed(4):(hf/100).toFixed(4));"
             "if(ox&&ox!==''){ai('IoU','#8e44ad',parseFloat(iou).toFixed(3));}"
             "wrap.appendChild(p);}"
             "function setAnnotationsTextStyle(wrapId,x,y,w,h,ox,oy,ow,oh,iou,vx,vy,vw,vh,tstyle){"
             "var wrap=document.getElementById(wrapId);if(!wrap)return;"
             "wrap.querySelectorAll('.anno-line,.anno-panel,.popup-box-other,.popup-box-parent,.depth-label').forEach(function(e){e.remove();});"
             "if(!x||x==='')return;"
             "var p=document.createElement('div');p.className='anno-panel';"
             "function ai(k,c,v){var it=document.createElement('div');it.className='anno-item';var ks=document.createElement('span');ks.className='anno-key';ks.style.color=c;ks.textContent=k;var vs=document.createElement('span');vs.className='anno-val';vs.textContent=v;it.appendChild(ks);it.appendChild(vs);p.appendChild(it);}"
             "if(tstyle){var ts=JSON.parse(tstyle);"
             "if(ts.fontSize)ai('字号','#2980b9',ts.fontSize.f_val+'px→'+ts.fontSize.h_val+'fp (换算'+ts.fontSize.figma_fp+'fp,差'+ts.fontSize.diff+') '+(ts.fontSize.ok?'✓':'✗'));"
             "if(ts.fontColor)ai('字色','#e74c3c',ts.fontColor.f_val+'→'+ts.fontColor.h_val+' (ΔE'+ts.fontColor.de+') '+(ts.fontColor.ok?'✓':'✗'));"
             "if(ts.fontWeight)ai('字重','#8e44ad',ts.fontWeight.f_val+'→'+ts.fontWeight.h_val+' (差'+ts.fontWeight.diff+') '+(ts.fontWeight.ok?'✓':'✗'));"
             "if(ts.truncation)ai('截断','#e67e22','压缩比'+ts.truncation.width_ratio+' '+ts.truncation.risk+' ('+ts.truncation.score+'分)');}"
             "wrap.appendChild(p);}"
             "function setAnnotationsNonText(wrapId,x,y,w,h,ox,oy,ow,oh,iou,vx,vy,vw,vh,ntstyle){"
             "var wrap=document.getElementById(wrapId);if(!wrap)return;"
             "wrap.querySelectorAll('.anno-line,.anno-panel,.popup-box-other,.popup-box-parent,.depth-label').forEach(function(e){e.remove();});"
             "if(!x||x==='')return;"
             "var p=document.createElement('div');p.className='anno-panel';"
             "function ai(k,c,v){var it=document.createElement('div');it.className='anno-item';var ks=document.createElement('span');ks.className='anno-key';ks.style.color=c;ks.textContent=k;var vs=document.createElement('span');vs.className='anno-val';vs.textContent=v;it.appendChild(ks);it.appendChild(vs);p.appendChild(it);}"
             "if(ntstyle){var ts=JSON.parse(ntstyle);"
             "if(ts.color)ai('背景色','#e74c3c',ts.color.f_val+'→'+ts.color.h_val+' (ΔE'+ts.color.de+') '+(ts.color.ok?'✓':'✗'));"
             "if(ts.cornerRadius)ai('圆角','#8e44ad',ts.cornerRadius.f_val+'→'+ts.cornerRadius.h_val+' (差'+ts.cornerRadius.diff+') '+(ts.cornerRadius.ok?'✓':'✗'));"
             "if(ts.opacity)ai('透明度','#2980b9',ts.opacity.f_val+'→'+ts.opacity.h_val+' (差'+ts.opacity.diff+') '+(ts.opacity.ok?'✓':'✗'));}"
             "wrap.appendChild(p);}"
             "function bindPopup(tableId,popupId,titleId,closeId,boxes,titleFn,onShow){"
             "var popup=document.getElementById(popupId);if(!popup)return;"
             "var title=document.getElementById(titleId);"
             "var closeBtn=document.getElementById(closeId);"
             "var state={el:popup,active:null};popups.push(state);"
             "document.querySelectorAll('#'+tableId+' tbody tr').forEach(function(tr){"
             "tr.addEventListener('click',function(e){"
             "e.stopPropagation();var wasActive=(state.active===tr);hideAllPopups();"
             "if(wasActive)return;"
             "state.active=tr;tr.classList.add('row-active');"
             "title.textContent=titleFn(tr);"
             "boxes.forEach(function(b){var ok=(typeof b.ok==='function')?b.ok(tr):b.ok;"
             "setBox(b.el,tr.getAttribute(b.x),tr.getAttribute(b.y),tr.getAttribute(b.w),tr.getAttribute(b.h),ok);});"
             "if(onShow)onShow(tr);"
             "popup.classList.add('show');});});"
             "if(closeBtn){closeBtn.addEventListener('click',function(e){e.stopPropagation();hideAllPopups();});}"
             "popup.addEventListener('click',function(e){e.stopPropagation();});}"
             "var pairBoxes=["
             "{el:document.getElementById('popup-fbox'),x:'data-fx',y:'data-fy',w:'data-fw',h:'data-fh',ok:function(tr){return tr.getAttribute('data-ok')==='1';}},"
             "{el:document.getElementById('popup-hbox'),x:'data-hx',y:'data-hy',w:'data-hw',h:'data-hh',ok:function(tr){return tr.getAttribute('data-ok')==='1';}}];"
             "function pairTitleFn(tr){var idx=tr.getAttribute('data-idx');var ok=tr.getAttribute('data-ok')==='1';"
             "return '#'+idx+(ok?'  \\u2713\\u5408\\u683c':'  \\u2717\\u4e0d\\u5408\\u683c');}"
             "function pairOnShow(tr){"
             "setAnnotations('popup-fwrap',tr.getAttribute('data-fx'),tr.getAttribute('data-fy'),tr.getAttribute('data-fw'),tr.getAttribute('data-fh'),tr.getAttribute('data-hx'),tr.getAttribute('data-hy'),tr.getAttribute('data-hw'),tr.getAttribute('data-hh'),tr.getAttribute('data-iou'),tr.getAttribute('data-fnx'),tr.getAttribute('data-fny'),tr.getAttribute('data-fnw'),tr.getAttribute('data-fnh'));"
             "setAnnotations('popup-hwrap',tr.getAttribute('data-hx'),tr.getAttribute('data-hy'),tr.getAttribute('data-hw'),tr.getAttribute('data-hh'),tr.getAttribute('data-fx'),tr.getAttribute('data-fy'),tr.getAttribute('data-fw'),tr.getAttribute('data-fh'),tr.getAttribute('data-iou'),tr.getAttribute('data-hnx'),tr.getAttribute('data-hny'),tr.getAttribute('data-hnw'),tr.getAttribute('data-hnh'));}"
             "function posSizeOnShow(tr){"
             "setAnnotationsPosSize('popup-fwrap',tr.getAttribute('data-fx'),tr.getAttribute('data-fy'),tr.getAttribute('data-fw'),tr.getAttribute('data-fh'),tr.getAttribute('data-hx'),tr.getAttribute('data-hy'),tr.getAttribute('data-hw'),tr.getAttribute('data-hh'),tr.getAttribute('data-iou'),tr.getAttribute('data-fnx'),tr.getAttribute('data-fny'),tr.getAttribute('data-fnw'),tr.getAttribute('data-fnh'));"
             "setAnnotationsPosSize('popup-hwrap',tr.getAttribute('data-hx'),tr.getAttribute('data-hy'),tr.getAttribute('data-hw'),tr.getAttribute('data-hh'),tr.getAttribute('data-fx'),tr.getAttribute('data-fy'),tr.getAttribute('data-fw'),tr.getAttribute('data-fh'),tr.getAttribute('data-iou'),tr.getAttribute('data-hnx'),tr.getAttribute('data-hny'),tr.getAttribute('data-hnw'),tr.getAttribute('data-hnh'));"
             "var fb=document.getElementById('popup-fbox'),hb=document.getElementById('popup-hbox');"
             "if(fb&&fb.style.display!=='none'){fb.style.borderColor='#2980b9';}"
             "if(hb&&hb.style.display!=='none'){hb.style.borderColor='#2980b9';}}"
             "function structureOnShow(tr){"
             "var fw=document.getElementById('popup-fwrap'),hw=document.getElementById('popup-hwrap');"
             "var fpx=tr.getAttribute('data-fpx'),fpy=tr.getAttribute('data-fpy'),fpw=tr.getAttribute('data-fpw'),fph=tr.getAttribute('data-fph');"
             "var hpx=tr.getAttribute('data-hpx'),hpy=tr.getAttribute('data-hpy'),hpw=tr.getAttribute('data-hpw'),hph=tr.getAttribute('data-hph');"
             "var fbox=document.getElementById('popup-fbox'),hbox=document.getElementById('popup-hbox');"
             "function dashChild(el){if(el&&el.style.display!=='none'){el.style.borderStyle='dashed';el.style.borderColor='#2980b9';}}"
             "dashChild(fbox);dashChild(hbox);"
             "function addPBox(wrap,x,y,w,h){if(!x||x==='')return;var b=document.createElement('div');b.className='popup-box-parent';b.style.display='block';b.style.left=x+'%';b.style.top=y+'%';b.style.width=w+'%';b.style.height=h+'%';wrap.appendChild(b);}"
             "addPBox(fw,fpx,fpy,fpw,fph);addPBox(hw,hpx,hpy,hpw,hph);"
             "var fd=tr.getAttribute('data-fdepth'),hd=tr.getAttribute('data-hdepth'),fpd=tr.getAttribute('data-fpdepth'),hpd=tr.getAttribute('data-hpdepth');"
             "var ok=tr.getAttribute('data-ok')==='1';"
             "function addPanel(wrap,cd,pd){var p=document.createElement('div');p.className='anno-panel';"
             "function ai(k,c,v){var it=document.createElement('div');it.className='anno-item';var ks=document.createElement('span');ks.className='anno-key';ks.style.color=c;ks.textContent=k;var vs=document.createElement('span');vs.className='anno-val';vs.textContent=v;it.appendChild(ks);it.appendChild(vs);p.appendChild(it);}"
             "ai('\\u5b50\\u5c42\\u7ea7','#2980b9','L'+cd);ai('\\u7236\\u5c42\\u7ea7','#e67e22','L'+pd);"
             "ai('\\u4fdd\\u6301','#00b894',ok?'\\u2713 \\u662f':'\\u2717 \\u5426');wrap.appendChild(p);}"
             "addPanel(fw,fd,fpd);addPanel(hw,hd,hpd);}"
            "function textStyleOnShow(tr){"
            "var ts=tr.getAttribute('data-tstyle');"
            "setAnnotationsTextStyle('popup-fwrap',tr.getAttribute('data-fx'),tr.getAttribute('data-fy'),tr.getAttribute('data-fw'),tr.getAttribute('data-fh'),tr.getAttribute('data-hx'),tr.getAttribute('data-hy'),tr.getAttribute('data-hw'),tr.getAttribute('data-hh'),tr.getAttribute('data-iou'),tr.getAttribute('data-fnx'),tr.getAttribute('data-fny'),tr.getAttribute('data-fnw'),tr.getAttribute('data-fnh'),ts);"
            "setAnnotationsTextStyle('popup-hwrap',tr.getAttribute('data-hx'),tr.getAttribute('data-hy'),tr.getAttribute('data-hw'),tr.getAttribute('data-hh'),tr.getAttribute('data-fx'),tr.getAttribute('data-fy'),tr.getAttribute('data-fw'),tr.getAttribute('data-fh'),tr.getAttribute('data-iou'),tr.getAttribute('data-hnx'),tr.getAttribute('data-hny'),tr.getAttribute('data-hnw'),tr.getAttribute('data-hnh'),ts);}"
            "function nonTextOnShow(tr){"
            "var ts=tr.getAttribute('data-ntstyle');"
            "setAnnotationsNonText('popup-fwrap',tr.getAttribute('data-fx'),tr.getAttribute('data-fy'),tr.getAttribute('data-fw'),tr.getAttribute('data-fh'),tr.getAttribute('data-hx'),tr.getAttribute('data-hy'),tr.getAttribute('data-hw'),tr.getAttribute('data-hh'),tr.getAttribute('data-iou'),tr.getAttribute('data-fnx'),tr.getAttribute('data-fny'),tr.getAttribute('data-fnw'),tr.getAttribute('data-fnh'),ts);"
            "setAnnotationsNonText('popup-hwrap',tr.getAttribute('data-hx'),tr.getAttribute('data-hy'),tr.getAttribute('data-hw'),tr.getAttribute('data-hh'),tr.getAttribute('data-fx'),tr.getAttribute('data-fy'),tr.getAttribute('data-fw'),tr.getAttribute('data-fh'),tr.getAttribute('data-iou'),tr.getAttribute('data-hnx'),tr.getAttribute('data-hny'),tr.getAttribute('data-hnw'),tr.getAttribute('data-hnh'),ts);}"
            "bindPopup('pair-table','pair-popup','popup-title','popup-close',pairBoxes,pairTitleFn,posSizeOnShow);"
             "bindPopup('text-pair-table','pair-popup','popup-title','popup-close',pairBoxes,pairTitleFn,posSizeOnShow);"
             "bindPopup('text-style-table','pair-popup','popup-title','popup-close',pairBoxes,pairTitleFn,textStyleOnShow);"
             "bindPopup('non-text-style-table','pair-popup','popup-title','popup-close',pairBoxes,pairTitleFn,nonTextOnShow);"
             "bindPopup('structure-table','pair-popup','popup-title','popup-close',pairBoxes,pairTitleFn,structureOnShow);"
             "bindPopup('unf-table','unf-popup','unf-popup-title','unf-popup-close',"
             "[{el:document.getElementById('unf-popup-box'),x:'data-x',y:'data-y',w:'data-w',h:'data-h',ok:function(tr){return tr.getAttribute('data-ok')==='1';}}],"
             "function(tr){var idx=tr.getAttribute('data-idx');var ok=tr.getAttribute('data-ok')==='1';"
             "return '#'+idx+(ok?'  \\u2713\\u5408\\u683c':'  \\u2717\\u4e0d\\u5408\\u683c')+'  Figma \\u5168\\u91cf\\u7ec4\\u4ef6';});"
             "bindPopup('unh-table','unh-popup','unh-popup-title','unh-popup-close',"
             "[{el:document.getElementById('unh-popup-box'),x:'data-x',y:'data-y',w:'data-w',h:'data-h',ok:function(tr){return tr.getAttribute('data-ok')==='1';}}],"
             "function(tr){var idx=tr.getAttribute('data-idx');var ok=tr.getAttribute('data-ok')==='1';"
             "return '#'+idx+(ok?'  \\u2713\\u5408\\u683c':'  \\u2717\\u4e0d\\u5408\\u683c')+'  \\u9e3f\\u8499 \\u5168\\u91cf\\u7ec4\\u4ef6';});"
             "document.addEventListener('click',hideAllPopups);"
             "});"
             "</script>")
    H.append("</body></html>")
    path.write_text("\n".join(H), encoding="utf-8")
    return path


# ============================================================
# 汇总报告与 Tab 切换壳
# ============================================================

def build_tab_shell(N, out_dir):
    """生成单页两级 Tab 壳（侧边栏一级 + 顶部按钮组二级）。"""
    path = out_dir / f"对比报告.html"
    H = []
    H.append("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='UTF-8'>")
    H.append(f"<meta name='viewport' content='width=device-width,initial-scale=1'>")
    H.append(f"<title>对比报告 {N}</title>")
    H.append(f"<style>{_MAIN_TAB_CSS}</style></head><body>")
    H.append("<div class='app-layout'>")
    # 侧边栏（一级导航）
    H.append("<div class='sidebar'>")
    H.append("<button class='main-tab active' data-tab='layout' onclick=\"switchMainTab('layout',this)\">布局分析</button>")
    H.append("<button class='main-tab' data-tab='visual' onclick=\"switchMainTab('visual',this)\">元素分析</button>")
    H.append("</div>")
    # 右侧区域
    H.append("<div class='main-area'>")
    # 布局分析面板（含二级按钮组）
    H.append("<div id='main-layout' class='main-tab-content active'>")
    H.append("<div class='sub-tab-bar'>")
    H.append("<button class='sub-tab active' onclick=\"switchSubTab('original',this)\">全量对比</button>")
    H.append("<button class='sub-tab' onclick=\"switchSubTab('denoised',this)\">清洗对比</button>")
    H.append("<button class='sub-tab' onclick=\"switchSubTab('leaf',this)\">内容元素对比</button>")
    H.append("</div>")
    H.append(f"<div id='sub-original' class='sub-tab-content active'><iframe src='对比报告_全量.html'></iframe></div>")
    H.append(f"<div id='sub-denoised' class='sub-tab-content'><iframe src='对比报告_清洗.html'></iframe></div>")
    H.append(f"<div id='sub-leaf' class='sub-tab-content'><iframe src='对比报告_内容元素.html'></iframe></div>")
    H.append("</div>")
    # 元素分析面板
    H.append(f"<div id='main-visual' class='main-tab-content'><iframe src='元素分析.html'></iframe></div>")
    H.append("</div>")  # end main-area
    H.append("</div>")  # end app-layout
    H.append(f"<script>{_MAIN_TAB_JS}</script>")
    H.append("</body></html>")
    path.write_text("\n".join(H), encoding="utf-8")
    return path


def write_html_summary(results, out_dir, suffix=""):
    path = out_dir / f"汇总报告{suffix}.html"
    H = []
    H.append("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='UTF-8'>")
    H.append(f"<meta name='viewport' content='width=device-width,initial-scale=1'>")
    H.append(f"<title>Figma × 鸿蒙 还原度对比汇总</title>")
    H.append(f"<style>{_HTML_CSS}</style></head><body>")

    avg = statistics.mean(r["total"] for r in results)
    H.append(f"<header><h1>Figma × 鸿蒙 还原度对比汇总报告</h1>"
             f"<div class='score-row'><span class='total-score'>{avg:.1f}</span>"
             f"<span class='stars'>{_grade_stars(avg)}</span>"
             f"<span class='meta'>生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}</span></div></header>")

    H.append("<section><h2>各页面还原度</h2>")
    H.append("<table><thead><tr><th>页面</th><th>Figma名</th><th>鸿蒙页</th><th>还原度</th><th>评级</th>"
             "<th>S1</th><th>S2</th><th>S3</th><th>S4</th><th>S5</th><th>S6</th><th>报告</th></tr></thead><tbody>")
    for r in results:
        d = r["dims"]
        score_cells = "".join(f"<td>{d[k]['score']:.0f}</td>" for k in ['S1','S2','S3','S4','S5','S6'])
        H.append(f"<tr>"
                 f"<td>{r['N']}</td>"
                 f"<td class='text-cell'>{_esc(r['fname'])}</td>"
                 f"<td class='text-cell'>{_esc(r['hname'])}</td>"
                 f"<td><b style='color:{_dim_color(r['total'])}'>{r['total']:.1f}</b></td>"
                 f"<td>{r['grade']}</td>"
                 f"{score_cells}"
                 f"<td><a href='index.html#page-{r['N']}' target='_top'>查看</a></td>"
                 f"</tr>")
    H.append("</tbody></table>")
    w = results[0]["weights"] if results else WEIGHTS
    wstr = "  ".join(f"{k}×{w[k]:.2f}" for k in ["S1","S2","S3","S4","S5","S6"])
    H.append("<p style='font-size:13px;color:#666;margin-top:10px'>"
             f"权重：{wstr} | "
             "评级：≥90 优秀 / 80-89 良好 / 70-79 一般 / <70 待改进</p>")
    H.append("</section>")

    avg_dims = {k: {"score": statistics.mean(r["dims"][k]["score"] for r in results)} for k in ["S1", "S2", "S3", "S4", "S5", "S6"]}
    H.append("<section><h2>还原度对比图</h2><div class='dim-layout'>")
    H.append("<div class='dim-left'><div class='bar-chart'>")
    for r in results:
        col = _dim_color(r["total"])
        H.append(f"<div class='bar-col'>"
                 f"<div class='val'>{r['total']:.0f}</div>"
                 f"<div class='bar' style='height:{r['total']:.0f}%;background:{col}'></div>"
                 f"<div class='label'>{r['N']}</div></div>")
    H.append("</div></div>")
    H.append(f"<div class='dim-right'>{_radar_svg(avg_dims)}"
             "<div class='radar-cap'>六维度平均雷达图（满分 100）</div></div>")
    H.append("</div></section>")

    H.append(f"<section><h2>对比依据</h2><div class='basis-box'>"
             "<p><b>数据来源</b>：Figma API 布局树（figma_tool.py 清洗）× 鸿蒙 ArkUI 无障碍树（harmony_parse.py 清洗）</p>"
             "<p style='margin-top:6px'><b>对比流程</b>：</p><ul>"
             "<li>坐标归一化到 [0,1] 空间，文本锚点自动对齐修正偏移</li>"
             "<li>三阶段节点匹配（匈牙利全局最优分配）：文本精确（唯一候选直接配对/多候选按IoU分配）→ 文本模糊(0.7×文本+0.3×IoU≥0.8) → 空间IoU(≥0.5, CAN_PAIR类别矩阵约束)</li>"
             f"<li>六维度加权评分（全量/清洗对比）：位置尺寸35% + 文本25% + 样式25%（非文本样式 × 0.2：背景色 CIE76 ΔE ≤ {COLOR_DE}，透明度差 ≤ {OPACITY_TOL}，圆角差 ≤ 2px；文本样式 × 0.8：字号差 ≤ {FONT_SIZE_TOL}fp，字色 ΔE ≤ {COLOR_DE}，字重差 ≤ {FONT_WEIGHT_TOL}）+ 结构层级5% + 类型分布5% + 节点数量5%</li>"
             "<li>六维度加权评分（内容元素对比）：位置尺寸30% + 文本30% + 样式30% + 结构层级0% + 类型分布5% + 节点数量5%</li>"
             "</ul>"
             "</div></section>")

    H.append("</body></html>")
    path.write_text("\n".join(H), encoding="utf-8")
    return path


def build_summary_tab_shell(out_dir):
    """生成汇总报告两级 Tab 壳（侧边栏一级 + 顶部按钮组二级）。"""
    path = out_dir / "汇总报告.html"
    H = []
    H.append("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='UTF-8'>")
    H.append(f"<meta name='viewport' content='width=device-width,initial-scale=1'>")
    H.append(f"<title>Figma × 鸿蒙 还原度对比汇总</title>")
    H.append(f"<style>{_MAIN_TAB_CSS}</style></head><body>")
    H.append("<div class='app-layout'>")
    # 侧边栏（一级导航）
    H.append("<div class='sidebar'>")
    H.append("<button class='main-tab active' onclick=\"switchMainTab('layout',this)\">布局分析</button>")
    H.append("<button class='main-tab' onclick=\"switchMainTab('visual',this)\">元素分析</button>")
    H.append("</div>")
    # 右侧区域
    H.append("<div class='main-area'>")
    # 布局分析面板
    H.append("<div id='main-layout' class='main-tab-content active'>")
    H.append("<div class='sub-tab-bar'>")
    H.append("<button class='sub-tab active' onclick=\"switchSubTab('original',this)\">全量对比</button>")
    H.append("<button class='sub-tab' onclick=\"switchSubTab('denoised',this)\">清洗对比</button>")
    H.append("<button class='sub-tab' onclick=\"switchSubTab('leaf',this)\">内容元素对比</button>")
    H.append("</div>")
    H.append(f"<div id='sub-original' class='sub-tab-content active'><iframe src='汇总报告_全量.html'></iframe></div>")
    H.append(f"<div id='sub-denoised' class='sub-tab-content'><iframe src='汇总报告_清洗.html'></iframe></div>")
    H.append(f"<div id='sub-leaf' class='sub-tab-content'><iframe src='汇总报告_内容元素.html'></iframe></div>")
    H.append("</div>")
    # 元素分析面板
    H.append(f"<div id='main-visual' class='main-tab-content'><iframe src='汇总报告_元素分析.html'></iframe></div>")
    H.append("</div>")  # end main-area
    H.append("</div>")  # end app-layout
    H.append(f"<script>{_MAIN_TAB_JS}</script>")
    H.append("</body></html>")
    path.write_text("\n".join(H), encoding="utf-8")
    return path


# ============================================================
# 视图树：树数据构建
# ============================================================

import re as _re


def _parse_harmony_bounds(bounds_str):
    """解析鸿蒙 bounds 字符串 '[x1,y1][x2,y2]' 返回 (x1, y1, x2, y2)。"""
    if not bounds_str or not isinstance(bounds_str, str):
        return None
    m = _re.match(r'\[([\d.]+),([\d.]+)\]\[([\d.]+),([\d.]+)\]', bounds_str)
    if not m:
        return None
    return float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4))


def _extract_props(node, exclude=None):
    """提取节点的所有属性（排除指定键），用于属性面板展示。"""
    exclude = exclude or set()
    props = {}
    for k, v in node.items():
        if k in exclude:
            continue
        props[k] = v
    return props


def _build_figma_tree_raw(node, rx, ry, rw, rh):
    """从原始 Figma JSON 节点构建树（读 absoluteBoundingBox）。"""
    bbox = node.get("absoluteBoundingBox") or {}
    x, y = bbox.get("x"), bbox.get("y")
    w, h = bbox.get("width"), bbox.get("height")
    nx = round((x - rx) / rw, 6) if x is not None and rw else 0
    ny = round((y - ry) / rh, 6) if y is not None and rh else 0
    nw = round(w / rw, 6) if w is not None and rw else 0
    nh = round(h / rh, 6) if h is not None and rh else 0
    return {
        "name": node.get("name", ""),
        "type": node.get("type", ""),
        "text": node.get("characters", "") if node.get("type") == "TEXT" else "",
        "nx": nx, "ny": ny, "nw": nw, "nh": nh,
        "px": round(x - rx) if x is not None else 0, "py": round(y - ry) if y is not None else 0,
        "pw": round(w) if w is not None else 0, "ph": round(h) if h is not None else 0,
        "childCount": len(node.get("children") or []),
        "props": _extract_props(node, {"children"}),
        "children": [_build_figma_tree_raw(c, rx, ry, rw, rh)
                      for c in (node.get("children") or [])],
    }


def _build_figma_tree_cleaned(node, rx, ry, rw, rh):
    """从清洗后 Figma JSON 节点构建树（读 position/size）。"""
    pos = node.get("position") or {}
    size = node.get("size") or {}
    x, y = pos.get("x"), pos.get("y")
    w, h = size.get("width"), size.get("height")
    nx = round((x - rx) / rw, 6) if x is not None and rw else 0
    ny = round((y - ry) / rh, 6) if y is not None and rh else 0
    nw = round(w / rw, 6) if w is not None and rw else 0
    nh = round(h / rh, 6) if h is not None and rh else 0
    return {
        "name": node.get("name", ""),
        "type": node.get("type", ""),
        "text": node.get("content", ""),
        "nx": nx, "ny": ny, "nw": nw, "nh": nh,
        "px": round(x - rx) if x is not None else 0, "py": round(y - ry) if y is not None else 0,
        "pw": round(w) if w is not None else 0, "ph": round(h) if h is not None else 0,
        "childCount": len(node.get("children") or []),
        "props": _extract_props(node, {"children"}),
        "children": [_build_figma_tree_cleaned(c, rx, ry, rw, rh)
                      for c in (node.get("children") or [])],
    }


def _build_harmony_tree(node, rx1, ry1, rw, rh):
    """从鸿蒙 JSON 节点构建树（读 attributes.bounds）。"""
    attrs = node.get("attributes") or {}
    bounds = _parse_harmony_bounds(attrs.get("bounds", ""))
    if bounds:
        x1, y1, x2, y2 = bounds
        nx = round((x1 - rx1) / rw, 6) if rw else 0
        ny = round((y1 - ry1) / rh, 6) if rh else 0
        nw = round((x2 - x1) / rw, 6) if rw else 0
        nh = round((y2 - y1) / rh, 6) if rh else 0
        px, py, pw, ph = round(x1 - rx1), round(y1 - ry1), round(x2 - x1), round(y2 - y1)
    else:
        nx = ny = nw = nh = 0
        px = py = pw = ph = 0
    return {
        "name": attrs.get("type", ""),
        "type": attrs.get("type", ""),
        "text": attrs.get("text", ""),
        "nx": nx, "ny": ny, "nw": nw, "nh": nh,
        "px": px, "py": py, "pw": pw, "ph": ph,
        "childCount": len(node.get("children") or []),
        "props": _extract_props(attrs),
        "children": [_build_harmony_tree(c, rx1, ry1, rw, rh)
                      for c in (node.get("children") or [])],
    }


def _get_figma_root_coords_raw(root):
    """获取原始 Figma JSON 根节点坐标。"""
    bbox = root.get("absoluteBoundingBox") or {}
    return bbox.get("x", 0), bbox.get("y", 0), bbox.get("width", 1), bbox.get("height", 1)


def _get_figma_root_coords_cleaned(root):
    """获取清洗后 Figma JSON 根节点坐标。"""
    pos = root.get("position") or {}
    size = root.get("size") or {}
    return pos.get("x", 0), pos.get("y", 0), size.get("width", 1), size.get("height", 1)


def _get_harmony_root_coords(root):
    """获取鸿蒙 JSON 根节点坐标。"""
    attrs = root.get("attributes") or {}
    bounds = _parse_harmony_bounds(attrs.get("bounds", ""))
    if bounds:
        return bounds[0], bounds[1], bounds[2] - bounds[0], bounds[3] - bounds[1]
    return 0, 0, 1, 1


def build_tree_data(figma_dir, harmony_dir, N):
    """为页面 N 构建三种模式的树数据。

    Returns:
        {original: {figmaTree, harmonyTree}, denoised: {...}, leaf: {...}}
    """
    result = {}
    # 全量对比：原始 JSON
    figma_raw_path = figma_dir / f"{N}.json"
    harmony_raw_path = harmony_dir / f"{N}.json"
    if figma_raw_path.exists() and harmony_raw_path.exists():
        with open(figma_raw_path, encoding="utf-8") as f:
            froot = json.load(f)
        with open(harmony_raw_path, encoding="utf-8") as f:
            hroot = json.load(f)
        fx, fy, fw, fh = _get_figma_root_coords_raw(froot)
        hx, hy, hw, hh = _get_harmony_root_coords(hroot)
        result["original"] = {
            "figmaTree": _build_figma_tree_raw(froot, fx, fy, fw, fh),
            "harmonyTree": _build_harmony_tree(hroot, hx, hy, hw, hh),
        }
    # 清洗对比 + 内容元素对比：清洗后 JSON
    figma_cleaned_path = figma_dir / f"{N}_cleaned.json"
    harmony_cleaned_path = harmony_dir / f"{N}_cleaned.json"
    if figma_cleaned_path.exists() and harmony_cleaned_path.exists():
        with open(figma_cleaned_path, encoding="utf-8") as f:
            froot = json.load(f)
        with open(harmony_cleaned_path, encoding="utf-8") as f:
            hroot = json.load(f)
        fx, fy, fw, fh = _get_figma_root_coords_cleaned(froot)
        hx, hy, hw, hh = _get_harmony_root_coords(hroot)
        cleaned_data = {
            "figmaTree": _build_figma_tree_cleaned(froot, fx, fy, fw, fh),
            "harmonyTree": _build_harmony_tree(hroot, hx, hy, hw, hh),
        }
        result["denoised"] = cleaned_data
        result["leaf"] = cleaned_data  # 内容元素对比使用相同树数据
    return result


def build_unified_shell(pairs_data, out_dir, figma_dir=None, harmony_dir=None, has_layout=True):
    """生成统一 shell：侧边栏 + 页面分段器 + 二级分段器（带分数）+ iframe。

    pairs_data: list[dict]，每项含 id/label/scores/iframes。
    figma_dir, harmony_dir: 用于构建视图树数据。
    has_layout: 是否包含布局分析面板（False 时仅显示元素分析）。
    """
    path = out_dir / "index.html"
    first = pairs_data[0]
    H = []
    H.append("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='UTF-8'>")
    H.append("<meta name='viewport' content='width=device-width,initial-scale=1'>")
    H.append("<title>Figma × 鸿蒙 还原度对比</title>")
    H.append(f"<style>{_MAIN_TAB_CSS}</style></head><body>")
    H.append("<div class='app-layout'>")
    # ---- 侧边栏（一级导航） ----
    H.append("<div class='sidebar'>")
    if has_layout:
        H.append("<button class='main-tab active' data-tab='layout' onclick=\"switchMainTab('layout',this)\">布局分析</button>")
        H.append("<button class='main-tab' data-tab='visual' onclick=\"switchMainTab('visual',this)\">元素分析</button>")
    else:
        H.append("<button class='main-tab active' data-tab='visual' onclick=\"switchMainTab('visual',this)\">元素分析</button>")
    H.append("</div>")
    # ---- 右侧区域 ----
    H.append("<div class='main-area'>")
    # 页面分段器
    H.append("<div class='page-bar'>")
    H.append("<div class='seg-indicator'></div>")
    for i, p in enumerate(pairs_data):
        cls = "page-tab active" if i == 0 else "page-tab"
        H.append(f"<button class='{cls}' data-page='{p['id']}' onclick=\"switchPage('{p['id']}',this)\">{p['label']}</button>")
    H.append("</div>")
    # 布局分析面板
    if has_layout:
        H.append("<div id='main-layout' class='main-tab-content active'>")
        # 二级分段器（带分数）
        H.append("<div class='sub-tab-bar'>")
        H.append("<div class='seg-control'>")
        H.append("<div class='seg-indicator'></div>")
        for key, label in [("original", "全量对比"), ("denoised", "清洗对比"), ("leaf", "内容元素对比")]:
            score = first["scores"].get(key)
            score_str = f"{score:.1f}" if isinstance(score, (int, float)) else "-"
            cls = "sub-tab active" if key == "original" else "sub-tab"
            H.append(f"<button class='{cls}' onclick=\"switchSubTab('{key}',this)\">"
                     f"{label} <span id='score-{key}' class='sub-tab-score'>{score_str}</span>"
                     f"</button>")
        H.append("</div>")
        H.append("</div>")
        # iframe 内容
        for key in ["original", "denoised", "leaf"]:
            cls = "sub-tab-content active" if key == "original" else "sub-tab-content"
            src = first["iframes"].get(key, "")
            H.append(f"<div id='sub-{key}' class='{cls}'><iframe id='iframe-{key}' src='{src}'></iframe></div>")
        H.append("</div>")  # end main-layout
        # 元素分析面板
        visual_active = "" if has_layout else " active"
        H.append(f"<div id='main-visual' class='main-tab-content{visual_active}'>"
                 f"<iframe id='iframe-visual' src='{first['iframes'].get('visual', '')}'></iframe></div>")
    else:
        # 仅元素分析
        H.append(f"<div id='main-visual' class='main-tab-content active'>"
                 f"<iframe id='iframe-visual' src='{first['iframes'].get('visual', '')}'></iframe></div>")
    H.append("</div>")  # end main-area
    H.append("</div>")  # end app-layout
    # ---- 视图树悬浮按钮 + 弹窗（仅布局分析时显示）----
    if has_layout:
        H.append("<button class='vt-fab' onclick='openTreeModal()'>"
                 "<svg viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2'>"
                 "<path d='M3 6h18M3 12h18M3 18h18M7 6v12M17 6v12'/></svg>"
                 "视图树</button>")
        # ---- 视图树弹窗 ----
        H.append("<div id='vt-overlay' class='vt-overlay' onclick=\"if(event.target===this)closeTreeModal()\">")
        H.append("<div class='vt-modal'>")
        # 标题栏
        H.append("<div class='vt-header'>"
                 "<span id='vt-title' class='vt-title'>视图树</span>"
                 "<button class='vt-close' onclick='closeTreeModal()'>×</button>"
                 "</div>")
        # 主体：左右四列 Figma图片 -> Figma布局树 -> 鸿蒙实现图 -> 鸿蒙布局树
        H.append("<div class='vt-body'>")
        # Figma 图片
        H.append("<div class='vt-img-col'>")
        H.append("<div id='vt-img-wrap-figma' class='vt-img-wrap'>"
                 "<img id='vt-figma-img' onclick='onVtImageClick(event,\"figma\")'></div>")
        H.append("</div>")
        # Figma 布局树
        H.append("<div class='vt-tree-col'>")
        H.append("<div class='vt-search'>"
                 "<input id='vt-search-figma' placeholder='搜索节点...' onkeydown=\"if(event.key==='Enter')searchVtTree('figma')\">"
                 "<button onclick=\"searchVtTree('figma')\">搜索</button>"
                 "</div>")
        H.append("<div id='vt-tree-figma' class='vt-tree'></div>")
        H.append("<div id='vt-attrs-figma' class='vt-attrs'></div>")
        H.append("</div>")
        # 鸿蒙 实现图
        H.append("<div class='vt-img-col'>")
        H.append("<div id='vt-img-wrap-harmony' class='vt-img-wrap'>"
                 "<img id='vt-harmony-img' onclick='onVtImageClick(event,\"harmony\")'></div>")
        H.append("</div>")
        # 鸿蒙 布局树
        H.append("<div class='vt-tree-col'>")
        H.append("<div class='vt-search'>"
                 "<input id='vt-search-harmony' placeholder='搜索节点...' onkeydown=\"if(event.key==='Enter')searchVtTree('harmony')\">"
                 "<button onclick=\"searchVtTree('harmony')\">搜索</button>"
                 "</div>")
        H.append("<div id='vt-tree-harmony' class='vt-tree'></div>")
        H.append("<div id='vt-attrs-harmony' class='vt-attrs'></div>")
        H.append("</div>")
        H.append("</div>")  # end vt-body
        H.append("</div>")  # end vt-modal
        H.append("</div>")  # end vt-overlay
    # 嵌入页面数据 + 视图树数据 + JS
    page_json = json.dumps({p["id"]: p for p in pairs_data}, ensure_ascii=False)
    # 构建视图树数据（仅 has_layout 时）
    tree_data = {}
    if has_layout and figma_dir and harmony_dir:
        for p in pairs_data:
            N = p["id"].replace("page-", "")
            try:
                td = build_tree_data(figma_dir, harmony_dir, N)
                if td:
                    tree_data[p["id"]] = td
            except Exception as e:
                print(f"  [视图树] 页面 {N} 数据构建失败: {e}")
    tree_json = json.dumps(tree_data, ensure_ascii=False)
    H.append(f"<script>const PAGE_DATA={page_json};const TREE_DATA={tree_json};{_MAIN_TAB_JS}</script>")
    H.append("</body></html>")
    path.write_text("\n".join(H), encoding="utf-8")
    return path


# ============================================================
# 元素分析（像素级视觉对比）报告
# ============================================================

def write_visual_report(r, out_dir):
    """生成单页元素分析 HTML 报告。"""
    out_dir = Path(out_dir)
    N = r["id"]
    path = out_dir / f"元素分析.html"

    score = r["final_baseline_score"]
    score_color = _dim_color(score)

    # 指标明细表
    metric_rows = []
    metrics_info = [
        ("SSIM 结构相似度", r["ssim"], r["ssim_score"], r["weights"]["ssim"], "[-1, 1]，越高越相似"),
        ("Edge SSIM 边缘相似度", r["edge_ssim"], r["edge_score"], r["weights"]["edge"], "[-1, 1]，越高越相似"),
        ("MAE 平均绝对误差", r["mean_abs_error"], r["mae_score"], r["weights"]["mae"], "[0, 255]，越低越好"),
        ("Color Distance 色差", r["average_color_distance"], r["color_score"], r["weights"]["color"], "RGB 欧氏距离，越低越好"),
        ("Height Delta 高度差", r["normalized_height_delta_ratio"], r["height_score"], r["weights"]["height"], "高度差异比，越低越好"),
    ]
    for name, raw, sub, weight, desc in metrics_info:
        metric_rows.append(
            f"<tr onclick=\"showMetricDetail('{_esc(name)}')\" style='cursor:pointer'>"
            f"<td>{_esc(name)}</td>"
            f"<td>{raw}</td>"
            f"<td style='color:{_dim_color(sub)};font-weight:600'>{sub}</td>"
            f"<td>{weight*100:.0f}%</td>"
            f"<td style='color:#888;font-size:12px'>{_esc(desc)}</td>"
            f"</tr>"
        )

    # 分带指标表
    band_rows = []
    for bname, bdata in r["band_metrics"].items():
        y0, y1 = bdata["y_range"]
        band_rows.append(
            f"<tr onclick=\"showBandDetail('{_esc(bname)}',{y0},{y1})\" style='cursor:pointer'>"
            f"<td>{_esc(bname)}</td>"
            f"<td>{y0}-{y1}px</td>"
            f"<td>{bdata['ssim']}</td>"
            f"<td style='color:{_dim_color(bdata['ssim_score'])}'>{bdata['ssim_score']}</td>"
            f"<td>{bdata['edge_ssim']}</td>"
            f"<td style='color:{_dim_color(bdata['edge_score'])}'>{bdata['edge_score']}</td>"
            f"<td>{bdata['mae']}</td>"
            f"</tr>"
        )

    # 问题提示
    hints_html = ""
    if r.get("issue_hints"):
        hints_items = []
        for h in r["issue_hints"]:
            sev_color = {"high": "#e74c3c", "medium": "#f39c12", "info": "#3498db"}.get(h["severity"], "#888")
            hints_items.append(
                f"<div style='border-left:3px solid {sev_color};padding:5px 10px;margin:4px 0;background:#f8f8f8'>"
                f"<span style='color:{sev_color};font-weight:600;font-size:10px'>[{h['severity'].upper()}]</span> "
                f"<strong style='font-size:11px'>{_esc(h['area'])}</strong>: <span style='font-size:11px'>{_esc(h['hint'])}</span>"
                f"</div>"
            )
        hints_html = "".join(hints_items)
    else:
        hints_html = "<p style='color:#888'>未检测到明显问题</p>"

    # 图片相对路径：优先使用 report 目录内已拷贝的图片 (visual/{N}/)，
    # 这样通过 artifacts API 单文件服务时相对路径能正确解析。
    def rel(p):
        try:
            return str(Path(p).resolve().relative_to(out_dir.resolve())).replace("\\", "/")
        except Exception:
            # Fall back to the in-report copy at visual/{N}/<basename>
            base = Path(p).name
            in_report = out_dir / "visual" / str(N) / base
            if in_report.exists():
                return f"visual/{N}/{base}"
            return str(p).replace("\\", "/")

    ref_img = rel(r["artifacts"]["reference_normalized"])
    cand_img = rel(r["artifacts"]["candidate_normalized"])
    heatmap_img = rel(r["artifacts"]["diff_heatmap"])

    # 指标对比弹窗
    ref_h = r['reference_normalized_size'][1]
    cand_h = r['candidate_normalized_size'][1]
    common_h = r['common_compared_height']
    modal_css = """
.metric-modal{position:fixed;z-index:9999;display:none;top:50%;left:50%;transform:translate(-50%,-50%);background:rgba(255,255,255,.96);border:1px solid #ccc;border-radius:10px;box-shadow:0 8px 30px rgba(0,0,0,.3);padding:14px;max-width:680px;backdrop-filter:blur(4px)}
.metric-modal.show{display:block}
.metric-modal .modal-title{font-size:13px;font-weight:600;margin-bottom:8px;color:#333}
.metric-modal .modal-imgs{display:flex;gap:12px}
.metric-modal .modal-panel{flex:1;min-width:0}
.metric-modal .modal-panel h4{font-size:12px;margin-bottom:4px;color:#666;text-align:center}
.modal-img-wrap{position:relative;display:inline-block;width:100%;border:1px solid #ddd;border-radius:4px;overflow:hidden}
.modal-img-wrap img{display:block;width:100%;height:auto}
.modal-box{position:absolute;left:0;right:0;border:3px solid #e74c3c;border-radius:2px;pointer-events:none;background:rgba(231,76,60,.22);box-shadow:0 0 0 1px rgba(231,76,60,.4)}
.modal-close{position:absolute;top:8px;right:10px;width:24px;height:24px;border:none;border-radius:50%;background:#eee;color:#666;font-size:16px;cursor:pointer;line-height:1;display:flex;align-items:center;justify-content:center}
.modal-close:hover{background:#ddd;color:#333}
"""
    modal_html = """
<div id="metric-modal" class="metric-modal">
  <button class="modal-close" onclick="closeModal()">&times;</button>
  <div class="modal-title" id="modal-title">指标对比</div>
  <div class="modal-imgs" id="modal-content"></div>
</div>
<script>
const REF_IMG='__REF_IMG__';
const CAND_IMG='__CAND_IMG__';
const REF_HEIGHT=__REF_H__;
const CAND_HEIGHT=__CAND_H__;
const COMMON_HEIGHT=__COMMON_H__;
function showMetricDetail(title){showOverlay(title,0,COMMON_HEIGHT)}
function showBandDetail(title,y0,y1){showOverlay(title,y0,y1)}
function showOverlay(title,y0,y1){
  var refTop=(y0/REF_HEIGHT*100).toFixed(2);
  var refH=((y1-y0)/REF_HEIGHT*100).toFixed(2);
  var candTop=(y0/CAND_HEIGHT*100).toFixed(2);
  var candH=((y1-y0)/CAND_HEIGHT*100).toFixed(2);
  document.getElementById('modal-title').textContent=title;
  document.getElementById('modal-content').innerHTML=
    '<div class="modal-panel"><h4>设计稿</h4>'+
    '<div class="modal-img-wrap"><img src="'+REF_IMG+'">'+
    '<div class="modal-box" style="top:'+refTop+'%;height:'+refH+'%"></div></div></div>'+
    '<div class="modal-panel"><h4>实现截图</h4>'+
    '<div class="modal-img-wrap"><img src="'+CAND_IMG+'">'+
    '<div class="modal-box" style="top:'+candTop+'%;height:'+candH+'%"></div></div></div>';
  document.getElementById('metric-modal').classList.add('show');
}
function closeModal(){document.getElementById('metric-modal').classList.remove('show')}
document.addEventListener('click',function(e){
  var modal=document.getElementById('metric-modal');
  if(e.target===modal)modal.classList.remove('show');
});
</script>
"""
    modal_html = (modal_html
        .replace('__REF_IMG__', ref_img.replace('\\', '/'))
        .replace('__CAND_IMG__', cand_img.replace('\\', '/'))
        .replace('__REF_H__', str(ref_h))
        .replace('__CAND_H__', str(cand_h))
        .replace('__COMMON_H__', str(common_h)))

    doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>元素分析 - 页面 {N}</title>
<style>
{_HTML_CSS}
.score-card{{text-align:center;padding:30px;background:linear-gradient(135deg,#1a1a2e,#0f3460);color:#fff;border-radius:12px;margin:20px 0}}
.score-card .score{{font-size:56px;font-weight:700;color:{score_color}}}
.score-card .label{{font-size:14px;color:#aaa;margin-top:4px}}
.score-card .sub{{font-size:13px;color:#888;margin-top:8px}}
.metric-table{{width:100%;border-collapse:collapse;margin:16px 0}}
.metric-table th{{background:#1a1a2e;color:#fff;padding:10px;text-align:left;font-size:13px}}
.metric-table td{{padding:8px 10px;border-bottom:1px solid #e0e0e0;font-size:13px}}
.metric-table tr:hover{{background:#f5f5f5}}
.band-table{{width:100%;border-collapse:collapse;margin:16px 0}}
.band-table th{{background:#16213e;color:#fff;padding:10px;text-align:left;font-size:13px}}
.band-table td{{padding:8px 10px;border-bottom:1px solid #e0e0e0;font-size:13px}}
.band-table tr:hover{{background:#f5f5f5}}
.artifact-img{{max-width:100%;border:1px solid #ddd;border-radius:8px;margin:8px 0}}
.section-title{{font-size:18px;font-weight:700;color:#1a1a2e;margin:24px 0 8px;padding-bottom:6px;border-bottom:2px solid #0f3460}}
.info-box{{background:#f0f4ff;border-radius:8px;padding:12px 16px;margin:12px 0;font-size:13px;color:#333}}
{modal_css}
</style>
</head>
<body>
<div style="max-width:960px;margin:0 auto;padding:20px">

<!-- 评分卡片 -->
<div class="score-card">
  <div class="score">{score:.1f}</div>
  <div class="label">视觉还原度</div>
</div>

<!-- 指标明细 -->
<h2 class="section-title">指标明细</h2>
<table class="metric-table">
<thead><tr><th>指标</th><th>原始值</th><th>评分</th><th>权重</th><th>说明</th></tr></thead>
<tbody>
{''.join(metric_rows)}
</tbody>
</table>
<div class="info-box">
  <p style="margin:0 0 6px"><strong>评分规则</strong>：各项原始指标按以下公式换算为 0-100 分，再按权重加权求和得到总分。</p>
  <ul style="margin:0;padding-left:20px;font-size:12px;color:#555;line-height:1.8">
    <li><strong>SSIM 评分</strong> = (SSIM + 1) × 50，SSIM ∈ [-1, 1] → 评分 ∈ [0, 100]</li>
    <li><strong>Edge SSIM 评分</strong> = (Edge SSIM + 1) × 50，同上</li>
    <li><strong>MAE 评分</strong> = 100 - MAE × 1.25，MAE ∈ [0, 255]，越低越好</li>
    <li><strong>色差评分</strong> = 100 - 色差 × 1.1，RGB 欧氏距离，越低越好</li>
    <li><strong>高度差评分</strong> = 100 - 高度差异比 × 180，越低越好</li>
  </ul>
  <p style="margin:6px 0 0;font-size:12px;color:#555"><strong>总分</strong> = SSIM评分×34% + Edge评分×22% + 色差评分×16% + MAE评分×16% + 高度差评分×12%</p>
</div>

<!-- 分带指标 -->
<h2 class="section-title">分带指标明细</h2>
<table class="band-table">
<thead><tr><th>区域</th><th>Y 范围</th><th>SSIM</th><th>SSIM 评分</th><th>Edge SSIM</th><th>Edge 评分</th><th>MAE</th></tr></thead>
<tbody>
{''.join(band_rows)}
</tbody>
</table>
<p style="color:#888;font-size:12px">将截图按高度分为 5 个带状区域，分别计算各区域视觉指标。点击任意行可查看该区域对比详情。</p>
<div class="info-box" style="font-size:12px;color:#555">
  <p style="margin:0"><strong>分带评分规则</strong>：各带状区域独立计算 SSIM 和 Edge SSIM，评分公式与全局一致：评分 = (指标值 + 1) × 50，映射到 [0, 100]。分带指标仅用于定位问题区域，不直接参与总分计算。</p>
</div>

<!-- 可视化产物 -->
<h2 class="section-title">可视化对比</h2>
<div style="display:flex;gap:12px;flex-wrap:wrap;align-items:flex-start">
  <div style="flex:1;min-width:200px;text-align:center">
    <h3 style="color:#333;font-size:15px;margin-bottom:4px">设计稿</h3>
    <img class="artifact-img" src="{_esc(ref_img)}" alt="reference" style="max-width:100%">
  </div>
  <div style="flex:1;min-width:200px;text-align:center">
    <h3 style="color:#333;font-size:15px;margin-bottom:4px">实现截图</h3>
    <img class="artifact-img" src="{_esc(cand_img)}" alt="candidate" style="max-width:100%">
  </div>
  <div style="flex:1;min-width:200px;text-align:center">
    <h3 style="color:#333;font-size:15px;margin-bottom:4px">差异热力图</h3>
    <img class="artifact-img" src="{_esc(heatmap_img)}" alt="heatmap" style="max-width:100%">
  </div>
</div>

<!-- 问题提示 -->
<h2 class="section-title">问题提示</h2>
{hints_html}

<!-- 图片信息 -->
<h2 class="section-title">图片信息</h2>
<div class="info-box">
  <p><strong>设计稿尺寸</strong>: {r['reference_size'][0]}×{r['reference_size'][1]} · <strong>实现截图尺寸</strong>: {r['candidate_size'][0]}×{r['candidate_size'][1]}</p>
  <p><strong>归一化宽度</strong>: {r['normalized_width']}px · <strong>忽略顶部</strong>: {r['ignored_top_status_px']}px</p>
  <p><strong>设计稿归一化尺寸</strong>: {r['reference_normalized_size'][0]}×{r['reference_normalized_size'][1]} · <strong>实现截图归一化尺寸</strong>: {r['candidate_normalized_size'][0]}×{r['candidate_normalized_size'][1]}</p>
  <p><strong>平均RGB（设计稿）</strong>: rgb({r['average_rgb_reference'][0]},{r['average_rgb_reference'][1]},{r['average_rgb_reference'][2]}) · <strong>平均RGB（实现）</strong>: rgb({r['average_rgb_candidate'][0]},{r['average_rgb_candidate'][1]},{r['average_rgb_candidate'][2]})</p>
</div>

</div>
{modal_html}
</body>
</html>"""
    path.write_text(doc, encoding="utf-8")
    return path


def write_visual_summary(results, out_dir):
    """生成元素分析汇总 HTML 报告。"""
    out_dir = Path(out_dir)
    path = out_dir / "汇总报告_元素分析.html"

    from .visual_scorer import aggregate_visual
    agg = aggregate_visual(results)
    avg_score = agg["final_baseline_score"]
    avg_color = _dim_color(avg_score)

    # 各页指标行
    rows = []
    for r in results:
        N = r["id"]
        s = r["final_baseline_score"]
        rows.append(
            f"<tr>"
            f"<td><a href='index.html#page-{N}' target='_top' style='color:#4e9eff;text-decoration:none'>页面 {N}</a></td>"
            f"<td style='color:{_dim_color(s)};font-weight:600'>{s:.1f}</td>"
            f"<td>{r['ssim']}</td>"
            f"<td>{r['edge_ssim']}</td>"
            f"<td>{r['mean_abs_error']}</td>"
            f"<td>{r['average_color_distance']}</td>"
            f"<td>{r['normalized_height_delta_ratio']}</td>"
            f"<td><a href='index.html#page-{N}-visual' target='_top' style='color:#4e9eff;text-decoration:none'>查看详情</a></td>"
            f"</tr>"
        )

    # 柱状图
    bar_labels = [str(r["id"]) for r in results]
    bar_values = [r["final_baseline_score"] for r in results]
    bar_colors = [_dim_color(v) for v in bar_values]
    bar_max = max(bar_values + [100])
    bars_html = ""
    for label, val, color in zip(bar_labels, bar_values, bar_colors):
        h = int(val / bar_max * 120)
        bars_html += (
            f"<div style='display:inline-block;text-align:center;margin:0 6px;vertical-align:bottom'>"
            f"<div style='font-size:12px;color:{color};margin-bottom:2px'>{val:.1f}</div>"
            f"<div style='width:40px;height:{h}px;background:{color};border-radius:4px 4px 0 0'></div>"
            f"<div style='font-size:12px;color:#888;margin-top:4px'>页面 {label}</div>"
            f"</div>"
        )

    doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>元素分析汇总报告</title>
<style>
{_HTML_CSS}
.score-card{{text-align:center;padding:30px;background:linear-gradient(135deg,#1a1a2e,#0f3460);color:#fff;border-radius:12px;margin:20px 0}}
.score-card .score{{font-size:56px;font-weight:700;color:{avg_color}}}
.score-card .label{{font-size:14px;color:#aaa;margin-top:4px}}
.summary-table{{width:100%;border-collapse:collapse;margin:16px 0}}
.summary-table th{{background:#1a1a2e;color:#fff;padding:10px;text-align:left;font-size:13px}}
.summary-table td{{padding:8px 10px;border-bottom:1px solid #e0e0e0;font-size:13px}}
.summary-table tr:hover{{background:#f5f5f5}}
.bar-chart{{display:block;text-align:center;padding:20px;background:#f8f8f8;border-radius:8px;margin:16px 0;height:auto;align-items:initial;gap:0;padding-bottom:20px;border-bottom:none;position:static}}
.section-title{{font-size:18px;font-weight:700;color:#1a1a2e;margin:24px 0 8px;padding-bottom:6px;border-bottom:2px solid #0f3460}}
</style>
</head>
<body>
<div style="max-width:960px;margin:0 auto;padding:20px">

<!-- 平均评分卡片 -->
<div class="score-card">
  <div class="score">{avg_score:.1f}</div>
  <div class="label">平均视觉还原度（{agg['pair_count']} 个页面）</div>
</div>

<!-- 柱状图 -->
<h2 class="section-title">各页面视觉还原度</h2>
<div class="bar-chart">
{bars_html}
</div>

<!-- 汇总表格 -->
<h2 class="section-title">各页面指标明细</h2>
<table class="summary-table">
<thead><tr><th>页面</th><th>最终评分</th><th>SSIM</th><th>Edge SSIM</th><th>MAE</th><th>色差</th><th>高度差</th><th>详情</th></tr></thead>
<tbody>
{''.join(rows)}
</tbody>
</table>

<!-- 方法论说明 -->
<h2 class="section-title">评分方法</h2>
<div style="background:#f0f4ff;border-radius:8px;padding:12px 16px;font-size:13px;color:#333">
  <p><strong>评分维度</strong>：SSIM 结构相似度(34%) + Edge SSIM 边缘相似度(22%) + MAE 平均绝对误差(16%) + Color Distance 色差(16%) + Height Delta 高度差(12%)</p>
  <p><strong>预处理</strong>：两端截图归一化到相同宽度，忽略顶部 {results[0].get('ignored_top_status_px', 44)}px 状态栏区域</p>
  <p><strong>分带分析</strong>：将截图分为 5 个带状区域（顶部应用区/上部内容区/中部内容区/下部内容区/底部区域），分别计算指标</p>
</div>

</div>
</body>
</html>"""
    path.write_text(doc, encoding="utf-8")
    return path
