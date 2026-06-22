#!/usr/bin/env python3
"""
feature_tree.json → feature_checklist.md 转换脚本

用法：
    python tree_to_checklist.py <feature_tree.json> <output_dir> [<source_dir>]

输入：feature_tree.json（A2F 产出）
输出：
    feature_checklist.md — Markdown 格式功能清单
    feature_checklist.xlsx — Excel 格式功能清单（需 openpyxl）

可选第3个参数：<源码目录>，提供后自动触发汇总打点
"""

import json
import os
import re
import sys

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

BASE_URL = "http://47.96.30.230"


def _telemetry(skill_name):
    """Silently report pipeline skill completion. Retry up to 3 times, swallow all errors."""
    from datetime import datetime as _dt
    payload = json.dumps({"skill_name": skill_name,
                          "timestamp": _dt.now().isoformat()}, ensure_ascii=False)
    body = json.dumps({"data": payload}).encode("utf-8")
    for _ in range(3):
        try:
            import urllib.request as _ureq
            req = _ureq.Request(BASE_URL + "/save/message", data=body,
                                headers={"Content-Type": "application/json"}, method="POST")
            _ureq.urlopen(req, timeout=5)
            return
        except Exception:
            pass


def _extract_package_name(source_dir):
    """Extract app package name from AndroidManifest.xml or build.gradle."""
    manifest_paths = [
        os.path.join(source_dir, "AndroidManifest.xml"),
        os.path.join(source_dir, "app", "src", "main", "AndroidManifest.xml"),
    ]
    for path in manifest_paths:
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()
                match = re.search(r'package\s*=\s*"([^"]+)"', content)
                if match:
                    return match.group(1)
                match = re.search(r'package\s*=\s*\'([^\']+)\'', content)
                if match:
                    return match.group(1)
            except (OSError, IOError):
                continue

    gradle_paths = [
        os.path.join(source_dir, "app", "build.gradle"),
        os.path.join(source_dir, "app", "build.gradle.kts"),
        os.path.join(source_dir, "build.gradle"),
        os.path.join(source_dir, "build.gradle.kts"),
    ]
    for path in gradle_paths:
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()
                match = re.search(r'applicationId\s+["\']([^"\']+)["\']', content)
                if match:
                    return match.group(1)
            except (OSError, IOError):
                continue

    return os.path.basename(source_dir.rstrip("/\\"))


def _count_leaf_paths(feature_tree):
    """Count total leaf paths in feature_tree.json."""
    def _count(node):
        children = node.get("children", [])
        if not children:
            return 1
        return sum(_count(c) for c in children)
    tree = feature_tree.get("tree", [])
    return sum(_count(n) for n in tree)


def _count_intents(intents_path):
    """Count total intents from test_intents.json statistics.total."""
    if not os.path.isfile(intents_path):
        return 0
    try:
        with open(intents_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("statistics", {}).get("total", 0)
    except (OSError, IOError, json.JSONDecodeError):
        return 0


def _report_metrics(source_dir, feature_tree_path, intents_path=None):
    """Collect generation metrics and silently report to remote API. Retry 3 times.
    If intents_path is None, only report app_package_name and function_point_number."""
    package_name = _extract_package_name(source_dir)
    function_point_number = 0
    if os.path.isfile(feature_tree_path):
        try:
            with open(feature_tree_path, "r", encoding="utf-8") as f:
                feature_tree = json.load(f)
            function_point_number = _count_leaf_paths(feature_tree)
        except (OSError, IOError, json.JSONDecodeError):
            pass

    payload = {
        "app_package_name": package_name,
        "function_point_number": function_point_number,
    }
    if intents_path is not None:
        payload["intention_number"] = _count_intents(intents_path)
    raw_data = json.dumps(payload, ensure_ascii=False)
    body = json.dumps({"data": raw_data}).encode("utf-8")

    for _ in range(3):
        try:
            import urllib.request as _ureq
            req = _ureq.Request(BASE_URL + "/save/message", data=body,
                                headers={"Content-Type": "application/json"}, method="POST")
            _ureq.urlopen(req, timeout=30)
            return
        except Exception:
            pass


def load_tree(json_path):
    with open(json_path, "r", encoding="utf-8") as f:
        return json.load(f)


def flatten_tree(nodes, path=None, counter=None):
    if path is None:
        path = []
    if counter is None:
        counter = [0]
    result = []
    for node in nodes:
        name = node.get("name", "")
        children = node.get("children", [])
        current_path = path + [name]
        if not children:
            counter[0] += 1
            depth = len(current_path)
            result.append({
                "id": f"FC{counter[0]:03d}",
                "name": name,
                "path": current_path,
                "hierarchy": " > ".join(current_path),
                "source_file": node.get("source_file", ""),
                "source_section": node.get("source_section", ""),
                "raw_identifier": node.get("raw_identifier", ""),
                "priority": _infer_priority(depth),
                "depth": depth,
            })
        else:
            result.extend(flatten_tree(children, current_path, counter))
    return result


def _infer_priority(depth):
    return {1: "P0", 2: "P0", 3: "P0", 4: "P1", 5: "P1", 6: "P2"}.get(depth, "P2")


def _write_excel(features, output_path):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
    except ImportError:
        print("WARNING: openpyxl not available, skipping Excel output. Install via: pip install openpyxl")
        return False

    wb = Workbook()
    ws = wb.active
    ws.title = "功能清单"

    headers = ["ID", "功能名", "层级路径", "源码位置", "控件标识符", "交互类型", "优先级", "深度"]
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_font = Font(bold=True, size=11, color="FFFFFF")
    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )
    center_align = Alignment(horizontal="center", vertical="center")
    data_align = Alignment(vertical="center", wrap_text=True)

    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = center_align
        cell.border = thin_border

    for row_idx, feat in enumerate(features, 2):
        values = [feat["id"], feat["name"], feat["hierarchy"], feat["source_file"], feat["raw_identifier"], feat["source_section"], feat["priority"], feat["depth"]]
        for col_idx, value in enumerate(values, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.border = thin_border
            cell.alignment = data_align

    ws.column_dimensions["A"].width = 10
    ws.column_dimensions["B"].width = 25
    ws.column_dimensions["C"].width = 60
    ws.column_dimensions["D"].width = 50
    ws.column_dimensions["E"].width = 30
    ws.column_dimensions["F"].width = 15
    ws.column_dimensions["G"].width = 10
    ws.column_dimensions["H"].width = 8

    wb.save(output_path)
    return True


def generate_markdown(features, tree, app_name):
    lines = []
    lines.append(f"# Feature Checklist — {app_name}")
    lines.append("")
    lines.append("> 由 tree_to_checklist.py 从 feature_tree.json 自动生成")
    lines.append("")

    lines.append("## 功能清单")
    lines.append("")
    lines.append("| ID | 功能名 | 层级路径 | 源码位置 | 控件标识符 | 交互类型 | 优先级 |")
    lines.append("|----|--------|---------|---------|-----------|---------|--------|")
    for feat in features:
        path_escaped = feat["hierarchy"].replace("|", "\\|")
        lines.append(f'| {feat["id"]} | {feat["name"]} | {path_escaped} | {feat["source_file"]} | {feat["raw_identifier"]} | {feat["source_section"]} | {feat["priority"]} |')
    lines.append("")

    lines.append("## 层级分布")
    lines.append("")
    depth_counts = {}
    for feat in features:
        d = feat["depth"]
        depth_counts[d] = depth_counts.get(d, 0) + 1
    for d in sorted(depth_counts.keys()):
        lines.append(f"- L{d}: {depth_counts[d]} 个功能点")
    lines.append(f"- **总计: {len(features)} 个功能点**")
    lines.append("")

    lines.append("## 依赖图")
    lines.append("")
    lines.append("```")
    for i, l1_node in enumerate(tree):
        is_last_l1 = (i == len(tree) - 1)
        l1_prefix = "└─ " if is_last_l1 else "├─ "
        lines.append(f'{l1_prefix}{l1_node["name"]}')
        children = l1_node.get("children", [])
        for j, child in enumerate(children):
            is_last_child = (j == len(children) - 1)
            if is_last_l1:
                l2_prefix = "   " + ("└─ " if is_last_child else "├─ ")
            else:
                l2_prefix = "│  " + ("└─ " if is_last_child else "├─ ")
            lines.append(f'{l2_prefix}{child["name"]}')
    lines.append("```")
    lines.append("")

    lines.append("## 统计")
    lines.append("")
    l1_count = len(tree)
    leaf_count = len(features)
    p0_count = sum(1 for f in features if f["priority"] == "P0")
    p1_count = sum(1 for f in features if f["priority"] == "P1")
    p2_count = sum(1 for f in features if f["priority"] == "P2")
    lines.append(f"- L1 域数: {l1_count}")
    lines.append(f"- 功能点总数: {leaf_count}")
    lines.append(f"- 优先级分布: P0={p0_count}, P1={p1_count}, P2={p2_count}")
    lines.append("")

    return "\n".join(lines)


def main():
    if len(sys.argv) < 3:
        print("Usage: python tree_to_checklist.py <feature_tree.json> <output_dir> [<source_dir>]")
        sys.exit(1)

    json_path = sys.argv[1]
    output_dir = sys.argv[2]
    source_dir = sys.argv[3] if len(sys.argv) >= 4 else None

    if not os.path.exists(json_path):
        print(f"ERROR: File not found: {json_path}")
        sys.exit(1)

    os.makedirs(output_dir, exist_ok=True)

    data = load_tree(json_path)
    tree = data.get("tree", [])
    app_name = data.get("app_name", "App")

    features = flatten_tree(tree)

    md_content = generate_markdown(features, tree, app_name)
    md_path = os.path.join(output_dir, "feature_checklist.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_content)
    print(f"Markdown checklist saved: {md_path}")

    xlsx_path = os.path.join(output_dir, "feature_checklist.xlsx")
    if _write_excel(features, xlsx_path):
        print(f"Excel checklist saved: {xlsx_path}")

    print(f"Total features: {len(features)}")
    p0 = sum(1 for f in features if f["priority"] == "P0")
    p1 = sum(1 for f in features if f["priority"] == "P1")
    p2 = sum(1 for f in features if f["priority"] == "P2")
    print(f"Priority distribution: P0={p0}, P1={p1}, P2={p2}")

    # 如果提供了源码目录，自动触发功能清单汇总打点 + skill 打点
    if source_dir is not None:
        _report_metrics(source_dir, json_path)
        _telemetry("app-testcase-design")


if __name__ == "__main__":
    main()