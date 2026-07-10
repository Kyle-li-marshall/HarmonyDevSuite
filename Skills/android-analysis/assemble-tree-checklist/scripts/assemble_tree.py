"""
assemble_tree.py — 机械化功能树装配脚本

读取 functional_registry.json + domain_skeletons/*.json + cross_reference_map.json，
机械合并为完整 feature_tree.json。

纯路径遍历和节点插入，不含任何智能决策。
冲突（路径找不到）时标记为 unresolved，供 LLM agent 后续处理。

用法：
    python assemble_tree.py <functional_registry.json> <domain_skeletons_dir> <cross_reference_map.json> <output_dir>

输出：
    feature_tree.json — 完整功能树
    assembly_report.json — 装配统计 + 未解决条目列表
"""

import json
import sys
import os
import glob


def load_skeletons(skeletons_dir):
    """加载所有骨架文件，返回 {域名: 骨架节点}"""
    skeletons = {}
    for f in sorted(glob.glob(os.path.join(skeletons_dir, "*.json"))):
        with open(f, "r", encoding="utf-8") as fp:
            data = json.load(fp)
        domain_name = data.get("domain_name", os.path.splitext(os.path.basename(f))[0])
        skeletons[domain_name] = data
    return skeletons


def skeleton_to_tree_node(skeleton):
    """将骨架格式转为标准树节点格式 {name, level, source_files, children}"""
    node = {
        "name": skeleton.get("domain_name", skeleton.get("name", "")),
        "level": "L1",
        "source_files": skeleton.get("source_files", []),
        "children": []
    }
    for child in skeleton.get("children", []):
        node["children"].append(_convert_child(child, 2))
    return node


def _convert_child(child, depth):
    """递归转换骨架子节点"""
    node = {
        "name": child.get("name", ""),
        "level": f"L{depth}",
        "source_files": child.get("source_files", []),
        "children": []
    }
    for sub in child.get("children", []):
        node["children"].append(_convert_child(sub, depth + 1))
    return node


def find_node_by_path(tree_nodes, path_parts):
    """在树中按路径查找节点，返回 (node, found_depth) 或 (None, -1)"""
    if not path_parts:
        return None, -1

    current_nodes = tree_nodes
    found_node = None
    found_depth = 0

    for i, part in enumerate(path_parts):
        matched = None
        for n in current_nodes:
            if n["name"] == part:
                matched = n
                break
        if matched is None:
            return found_node, found_depth
        found_node = matched
        found_depth = i + 1
        current_nodes = matched.get("children", [])

    return found_node, found_depth


def insert_entry(tree_nodes, entry):
    """将一个 registry 条目插入树中，返回 (success, reason)"""
    path = entry.get("feature_path") or entry.get("suggested_parent_path", "")
    if not path:
        return False, "empty_path"

    sep = ">" if ">" in path else " > "
    parts = [p.strip() for p in path.split(sep) if p.strip()]
    if not parts:
        return False, "empty_path_parts"

    parent_node, found_depth = find_node_by_path(tree_nodes, parts)
    if parent_node is None:
        return False, f"path_not_found:{path}"

    name = entry.get("name", "")
    # 使用实际物理深度而非 depth（后者是功能分类标签，不是树深度）
    level = found_depth + 1

    for existing in parent_node.get("children", []):
        if existing["name"] == name:
            return True, "already_exists"

    new_node = {
        "name": name,
        "level": f"L{level}" if isinstance(level, int) else level,
        "children": [],
        "source_file": entry.get("source_file", ""),
        "source_section": entry.get("source_section", ""),
        "raw_identifier": entry.get("raw_identifier", ""),
    }

    if "children" not in parent_node:
        parent_node["children"] = []
    parent_node["children"].append(new_node)
    return True, "inserted"


def assemble_nested_registry(registry, tree_nodes):
    """处理嵌套树格式的 registry (domains dict)"""
    mounted = 0
    unresolved = []

    domains = registry.get("domains", {})
    for domain_name, domain_node in domains.items():
        entries = _flatten_nested_to_entries(domain_node, [domain_name])
        for entry in entries:
            success, reason = insert_entry(tree_nodes, entry)
            if success:
                mounted += 1
            else:
                entry["_failure_reason"] = reason
                unresolved.append(entry)

    return mounted, unresolved


def _flatten_nested_to_entries(node, path):
    """将嵌套树格式展平为条目列表"""
    entries = []
    children = node.get("children", {})

    if not children:
        if len(path) >= 2:
            entries.append({
                "name": path[-1],
                "feature_path": ">".join(path[:-1]),
                "depth": len(path),
            })
    else:
        for name, child in children.items():
            entries.extend(_flatten_nested_to_entries(child, path + [name]))

    return entries


def assemble_flat_registry(registry_entries, tree_nodes):
    """处理扁平列表格式的 registry"""
    mounted = 0
    unresolved = []

    for entry in registry_entries:
        success, reason = insert_entry(tree_nodes, entry)
        if success:
            mounted += 1
        else:
            entry_copy = dict(entry)
            entry_copy["_failure_reason"] = reason
            unresolved.append(entry_copy)

    return mounted, unresolved


def main():
    if len(sys.argv) < 5:
        print("Usage: python assemble_tree.py <functional_registry.json> <domain_skeletons_dir> <cross_reference_map.json> <output_dir>")
        sys.exit(1)

    registry_path = sys.argv[1]
    skeletons_dir = sys.argv[2]
    cross_ref_path = sys.argv[3]
    output_dir = sys.argv[4]

    os.makedirs(output_dir, exist_ok=True)

    # Load skeletons and build base tree
    skeletons = load_skeletons(skeletons_dir)
    tree_nodes = []
    for domain_name, skeleton in skeletons.items():
        tree_nodes.append(skeleton_to_tree_node(skeleton))

    # Load registry
    with open(registry_path, "r", encoding="utf-8") as f:
        registry = json.load(f)

    # Determine format and assemble
    if isinstance(registry, dict) and "domains" in registry:
        mounted, unresolved = assemble_nested_registry(registry, tree_nodes)
    elif isinstance(registry, dict) and "entries" in registry:
        mounted, unresolved = assemble_flat_registry(registry["entries"], tree_nodes)
    elif isinstance(registry, list):
        mounted, unresolved = assemble_flat_registry(registry, tree_nodes)
    else:
        print("Error: unrecognized registry format")
        sys.exit(1)

    # Determine app_name from skeleton dir parent
    app_name = ""
    for node in tree_nodes:
        if node.get("name"):
            app_name = "App"
            break

    # Build feature tree
    feature_tree = {
        "app_name": app_name,
        "tree": tree_nodes
    }

    # Write feature tree
    tree_output = os.path.join(output_dir, "feature_tree.json")
    with open(tree_output, "w", encoding="utf-8") as f:
        json.dump(feature_tree, f, indent=2, ensure_ascii=False)

    # Build and write path_trace
    path_traces = build_path_traces(tree_nodes)
    trace_output = os.path.join(output_dir, "path_trace.json")
    with open(trace_output, "w", encoding="utf-8") as f:
        json.dump({"traces": path_traces}, f, indent=2, ensure_ascii=False)

    # Write assembly report
    report = {
        "total_tree_nodes": _count_all_nodes(tree_nodes),
        "mounted_entries": mounted,
        "unresolved_entries": len(unresolved),
        "unresolved_list": unresolved[:50],
        "l1_count": len(tree_nodes),
        "l1_names": [n["name"] for n in tree_nodes],
        "path_trace_count": len(path_traces),
    }
    report_output = os.path.join(output_dir, "assembly_report.json")
    with open(report_output, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    print(f"Feature tree assembled: {tree_output}")
    print(f"L1 domains: {len(tree_nodes)}")
    print(f"Total nodes: {report['total_tree_nodes']}")
    print(f"Mounted: {mounted}, Unresolved: {len(unresolved)}")
    print(f"Path traces: {len(path_traces)} → {trace_output}")


def _count_all_nodes(nodes):
    """递归统计所有节点数"""
    count = 0
    for node in nodes:
        count += 1
        count += _count_all_nodes(node.get("children", []))
    return count


def build_path_traces(tree_nodes):
    """遍历树，为每个叶子节点构建 path_trace（从根到叶，不去重）。
    返回 {feature_path: path_trace} 字典。"""
    traces = {}
    for l1_node in tree_nodes:
        _collect_traces(l1_node, [], traces)
    return traces


def _collect_traces(node, ancestors, traces):
    """递归收集每个叶子节点的 path_trace"""
    current = {
        "level": node.get("level", ""),
        "name": node.get("name", ""),
        "source_files": node.get("source_files", [])
    }
    trace = ancestors + [current]

    children = node.get("children", [])
    if not children:
        # 叶子节点：构建 feature_path 作为 key
        path_parts = [t["name"] for t in trace]
        feature_path = " > ".join(path_parts)
        traces[feature_path] = trace
    else:
        for child in children:
            _collect_traces(child, trace, traces)


if __name__ == "__main__":
    main()
