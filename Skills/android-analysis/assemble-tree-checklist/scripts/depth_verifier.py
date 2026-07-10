"""
depth_verifier.py — 导航路径深度验证脚本

读取 feature_tree.json，计算每个节点的实际树深度，
标记深度异常（冗余中间层、深度偏移等）。

纯机械计算，不含智能决策。输出异常列表供 LLM agent 审查和修正。

用法：
    python depth_verifier.py <feature_tree.json> <output_dir>

输出：
    depth_anomalies.json — 深度异常列表
"""

import json
import sys
import os


def analyze_tree(tree_data):
    """分析树中每个节点的深度信息"""
    anomalies = []
    stats = {
        "total_nodes": 0,
        "total_leaves": 0,
        "depth_distribution": {},
        "single_child_chains": [],
        "empty_intermediate_nodes": [],
        "deep_nodes": [],
    }

    for l1_node in tree_data.get("tree", []):
        _analyze_node(l1_node, [], 1, anomalies, stats)

    return anomalies, stats


def _analyze_node(node, ancestors, depth, anomalies, stats):
    """递归分析节点"""
    stats["total_nodes"] += 1
    depth_key = f"L{depth}"
    stats["depth_distribution"][depth_key] = stats["depth_distribution"].get(depth_key, 0) + 1

    children = node.get("children", [])
    name = node.get("name", "")
    path = " > ".join([a["name"] for a in ancestors] + [name])

    if not children:
        stats["total_leaves"] += 1

    # Check: single-child chain (potential redundant intermediate)
    if len(children) == 1 and depth >= 2:
        child = children[0]
        child_children = child.get("children", [])
        if child_children:
            stats["single_child_chains"].append({
                "path": path,
                "single_child": child.get("name", ""),
                "depth": depth,
            })
            anomalies.append({
                "type": "SINGLE_CHILD_CHAIN",
                "path": path,
                "child_name": child.get("name", ""),
                "depth": depth,
                "severity": "low",
                "suggestion": f"Consider merging '{name}' with its only child '{child.get('name', '')}'"
            })

    # Check: intermediate node with no meaningful contribution
    if children and depth >= 3:
        wrapper_indicators = ["详情", "功能", "选项"]
        # 弹出式 UI 白名单：Dialog/BottomSheet/PopupWindow 等是合法的中间层，不算包装节点
        popup_whitelist = [
            "弹窗", "对话框", "面板", "菜单", "更多",
            "Dialog", "BottomSheet", "PopupWindow", "PopupMenu",
            "选择", "设置", "排序", "筛选",
        ]
        is_popup = any(kw in name for kw in popup_whitelist)

        if not is_popup:
            for indicator in wrapper_indicators:
                if indicator in name and len(children) <= 3:
                    anomalies.append({
                        "type": "POTENTIAL_WRAPPER",
                        "path": path,
                        "depth": depth,
                        "children_count": len(children),
                        "severity": "medium",
                        "suggestion": f"'{name}' may be a non-navigational wrapper node"
                    })
                    break

    # Check: excessive depth (>6)
    if depth > 6:
        stats["deep_nodes"].append({"path": path, "depth": depth})
        anomalies.append({
            "type": "EXCESSIVE_DEPTH",
            "path": path,
            "depth": depth,
            "severity": "high",
            "suggestion": "Node exceeds L6 maximum depth"
        })

    # Recurse
    for child in children:
        _analyze_node(child, ancestors + [node], depth + 1, anomalies, stats)


def main():
    if len(sys.argv) < 3:
        print("Usage: python depth_verifier.py <feature_tree.json> <output_dir>")
        sys.exit(1)

    tree_path = sys.argv[1]
    output_dir = sys.argv[2]

    os.makedirs(output_dir, exist_ok=True)

    with open(tree_path, "r", encoding="utf-8") as f:
        tree_data = json.load(f)

    anomalies, stats = analyze_tree(tree_data)

    # Sort anomalies by severity
    severity_order = {"high": 0, "medium": 1, "low": 2}
    anomalies.sort(key=lambda a: severity_order.get(a.get("severity", "low"), 3))

    output = {
        "summary": {
            "total_nodes": stats["total_nodes"],
            "total_leaves": stats["total_leaves"],
            "total_anomalies": len(anomalies),
            "high_severity": sum(1 for a in anomalies if a.get("severity") == "high"),
            "medium_severity": sum(1 for a in anomalies if a.get("severity") == "medium"),
            "low_severity": sum(1 for a in anomalies if a.get("severity") == "low"),
            "depth_distribution": stats["depth_distribution"],
        },
        "anomalies": anomalies,
    }

    output_path = os.path.join(output_dir, "depth_anomalies.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"Depth verification complete: {output_path}")
    print(f"Total nodes: {stats['total_nodes']}, Leaves: {stats['total_leaves']}")
    print(f"Anomalies found: {len(anomalies)} (high={output['summary']['high_severity']}, medium={output['summary']['medium_severity']}, low={output['summary']['low_severity']})")
    print(f"Depth distribution: {stats['depth_distribution']}")


if __name__ == "__main__":
    main()
