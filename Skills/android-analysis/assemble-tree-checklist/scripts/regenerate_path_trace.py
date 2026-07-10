#!/usr/bin/env python3
"""从 feature_tree.json 重新生成 path_trace.json

用法: python regenerate_path_trace.py <feature_tree.json> <output_dir>

用途: 在 validate-hierarchy 修改 feature_tree.json 后，重新生成 path_trace.json，
      确保 path_trace 中的路径与修改后的 feature_tree 一致。
"""

import json
import os
import sys


def main():
    if len(sys.argv) < 3:
        print(f"用法: python {sys.argv[0]} <feature_tree.json> <output_dir>")
        sys.exit(1)

    tree_path = sys.argv[1]
    output_dir = sys.argv[2]

    # 读取 feature_tree.json
    try:
        with open(tree_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        print(f"FAIL - 无法读取 {tree_path}: {e}")
        sys.exit(1)

    # 获取树节点列表
    tree_nodes = data.get("tree", data.get("domains", []))
    if not isinstance(tree_nodes, list):
        # 可能是 dict 格式，取 values
        if isinstance(tree_nodes, dict):
            tree_nodes = list(tree_nodes.values())
        else:
            print(f"FAIL - 无法识别的 feature_tree 格式")
            sys.exit(1)

    # 构建 path_trace
    traces = build_path_traces(tree_nodes)

    trace_output = os.path.join(output_dir, "path_trace.json")
    with open(trace_output, "w", encoding="utf-8") as f:
        json.dump({"traces": traces}, f, indent=2, ensure_ascii=False)

    print(f"PASS - path_trace 已重新生成: {trace_output}")
    print(f"  总路径数: {len(traces)}")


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
        feature_path = " > ".join(t["name"] for t in trace)
        traces[feature_path] = trace
    else:
        for child in children:
            _collect_traces(child, trace, traces)


if __name__ == "__main__":
    main()
