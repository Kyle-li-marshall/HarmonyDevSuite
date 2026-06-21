"""
mirror_cross_references.py — 自动镜像跨引用条目

读取 functional_registry.json 和 cross_reference_map.json，
对每个跨引用域的功能条目自动生成镜像条目。

支持两种 functional_registry.json 格式：
1. 嵌套树格式（domains dict） — 为引用域创建镜像子树
2. 扁平列表格式（list of entries） — 为引用域的条目创建镜像条目

机械性操作，不包含任何智能决策。

用法：
    python mirror_cross_references.py <functional_registry.json> <cross_reference_map.json> <output_dir>

输出：
    更新后的 functional_registry.json（含镜像条目）
"""

import json
import sys
import os
import copy


def deep_clone_subtree(node):
    """Deep clone a subtree node, stripping is_mirror flags"""
    cloned = {
        "path": list(node.get("path", [])),
    }
    if "children" in node and node["children"]:
        cloned["children"] = {}
        for name, child in node["children"].items():
            cloned["children"][name] = deep_clone_subtree(child)
    cloned["is_mirror"] = True
    cloned["mirror_source_domain"] = node.get("path", [""])[0] if node.get("path") else ""
    return cloned


def find_domain_subtree(registry, domain_name):
    """Find and return the subtree for a given domain name (nested format)"""
    domains = registry.get("domains", {})
    if domain_name in domains:
        return domains[domain_name]
    return None


def insert_mirror_into_hub(registry, hub_domain, cross_ref_l2_name, referenced_subtree):
    """Insert a mirror of the referenced domain's subtree into the hub domain (nested format)"""
    domains = registry.get("domains", {})
    if hub_domain not in domains:
        print(f"Warning: hub domain '{hub_domain}' not found in registry")
        return 0

    hub_node = domains[hub_domain]
    hub_children = hub_node.get("children", {})

    ref_domain_name = referenced_subtree.get("path", [""])[0]
    mirror_l2 = {
        "path": [hub_domain, cross_ref_l2_name],
        "is_mirror": True,
        "mirror_source_domain": ref_domain_name,
        "children": {}
    }

    ref_children = referenced_subtree.get("children", {})
    mirror_count = 0
    for name, child in ref_children.items():
        cloned = deep_clone_subtree(child)
        old_path = cloned.get("path", [])
        new_path = [hub_domain, cross_ref_l2_name] + old_path[1:]
        cloned["path"] = new_path
        _rebase_paths(cloned, [hub_domain, cross_ref_l2_name], old_path[0])
        mirror_l2["children"][name] = cloned
        mirror_count += 1

    hub_children[cross_ref_l2_name] = mirror_l2
    hub_node["children"] = hub_children
    return mirror_count


def _rebase_paths(node, new_prefix, old_domain):
    """Recursively rebase path prefixes in a subtree"""
    if "children" in node and node["children"]:
        for name, child in node["children"].items():
            old_path = child.get("path", [])
            if old_path and old_path[0] == old_domain:
                new_path = list(new_prefix) + old_path[1:]
                child["path"] = new_path
            _rebase_paths(child, new_prefix, old_domain)


def mirror_flat_registry(registry, cross_ref_map):
    """Mirror entries for flat list format functional_registry.json"""
    mirror_entries = []

    for ref_info in cross_ref_map.get("cross_references", []):
        # Parse cross-reference info
        if "hub_domain" in ref_info and "referenced_domain" in ref_info:
            hub_domain = ref_info["hub_domain"]
            referenced_domain = ref_info["referenced_domain"]
            cross_ref_l2_name = ref_info.get("cross_ref_l2_name", referenced_domain)
        elif "source_domain" in ref_info and "target_domain" in ref_info:
            hub_domain = ref_info["source_domain"]
            referenced_domain = ref_info["target_domain"]
            source_path = ref_info.get("source_path", [])
            if len(source_path) >= 2:
                cross_ref_l2_name = source_path[1]
            else:
                cross_ref_l2_name = referenced_domain
        else:
            print(f"Warning: unrecognized cross_reference format: {ref_info}")
            continue

        # Find entries whose feature_path starts with referenced_domain
        for entry in registry:
            path = entry.get("feature_path") or entry.get("suggested_parent_path", "")
            if not path:
                continue

            parts = path.split(">")
            if parts[0] != referenced_domain:
                continue

            # Create mirror entry
            mirror_entry = dict(entry)
            # Replace first part with hub_domain > cross_ref_l2_name
            mirror_parts = [hub_domain, cross_ref_l2_name] + parts[1:]
            mirror_entry["feature_path"] = ">".join(mirror_parts)
            mirror_entry["is_mirror"] = True
            mirror_entry["mirror_source_domain"] = referenced_domain

            mirror_entries.append(mirror_entry)

    return mirror_entries


def main():
    if len(sys.argv) < 4:
        print("Usage: python mirror_cross_references.py <functional_registry.json> <cross_reference_map.json> <output_dir>")
        sys.exit(1)

    registry_path = sys.argv[1]
    cross_ref_path = sys.argv[2]
    output_dir = sys.argv[3]

    # Read functional registry
    with open(registry_path, "r", encoding="utf-8") as f:
        registry = json.load(f)

    # Read cross reference map
    with open(cross_ref_path, "r", encoding="utf-8") as f:
        cross_ref_map = json.load(f)

    # Determine registry format
    if isinstance(registry, dict) and "domains" in registry:
        # Nested tree format
        registry_data = registry
    elif isinstance(registry, dict) and "entries" in registry:
        # Flat list wrapped in dict with "entries" key
        registry_data = registry["entries"]
    elif isinstance(registry, list):
        # Flat list format
        registry_data = registry
    else:
        print(f"Error: unrecognized registry format")
        sys.exit(1)

    if isinstance(registry_data, dict) and "domains" in registry_data:
        # Nested tree format
        total_mirrors = 0
        for ref_info in cross_ref_map.get("cross_references", []):
            if "hub_domain" in ref_info and "referenced_domain" in ref_info:
                hub_domain = ref_info["hub_domain"]
                referenced_domain = ref_info["referenced_domain"]
                cross_ref_l2_name = ref_info.get("cross_ref_l2_name", referenced_domain)
            elif "source_domain" in ref_info and "target_domain" in ref_info:
                hub_domain = ref_info["source_domain"]
                referenced_domain = ref_info["target_domain"]
                source_path = ref_info.get("source_path", [])
                cross_ref_l2_name = source_path[1] if len(source_path) >= 2 else referenced_domain
            else:
                print(f"Warning: unrecognized format: {ref_info}")
                continue

            ref_subtree = find_domain_subtree(registry_data, referenced_domain)
            if ref_subtree is None:
                print(f"Warning: referenced domain '{referenced_domain}' not found")
                continue

            count = insert_mirror_into_hub(registry_data, hub_domain, cross_ref_l2_name, ref_subtree)
            total_mirrors += count
            print(f"Mirrored '{referenced_domain}' -> '{hub_domain}/{cross_ref_l2_name}': {count} L2 subtrees")

        print(f"Total mirror L2 subtrees added: {total_mirrors}")

        output_path = os.path.join(output_dir, "functional_registry.json")
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(registry_data, f, indent=2, ensure_ascii=False)
        print(f"Updated registry written to {output_path}")

    elif isinstance(registry_data, list):
        # Flat list format
        mirrors = mirror_flat_registry(registry_data, cross_ref_map)
        registry_data.extend(mirrors)

        print(f"Original entries: {len(registry_data) - len(mirrors)}")
        print(f"Mirror entries added: {len(mirrors)}")
        print(f"Total entries: {len(registry_data)}")

        output_path = os.path.join(output_dir, "functional_registry.json")
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump({"entries": registry_data}, f, indent=2, ensure_ascii=False)
        print(f"Updated registry written to {output_path}")
    else:
        print(f"Error: unrecognized registry format")
        sys.exit(1)


if __name__ == "__main__":
    main()