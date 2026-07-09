"""校验 functional_registry.json 格式是否符合 SKILL.md 规范。

校验规则：
- 顶层结构必须是 {"entries": [...]} 扁平数组格式
- 每个 entry 必须有 name、depth、feature_path、source_file 四个字段
- depth 必须是 2-6 的整数
- feature_path 分隔符必须用 >，禁止 /
- source_file 必须包含 /（从源码根目录开始的相对路径），禁止只写文件名
- 禁止出现 details、suggested_level、suggested_parent_path 等废弃字段
- 禁止出现 domains、L6_leaf_nodes 等废弃结构

输出：
  PASS + 统计信息 → 退出码 0
  FAIL + 详细错误列表 → 退出码 1
"""

import json
import sys
import os
import re


REQUIRED_FIELDS = {"name", "depth", "feature_path", "source_file"}
DEPRECATED_FIELDS = {"details", "suggested_level", "suggested_parent_path"}
DEPRECATED_STRUCTURES = {"domains", "L6_leaf_nodes"}
OPTIONAL_FIELDS = {"source_section", "raw_identifier"}
ALL_VALID_FIELDS = REQUIRED_FIELDS | OPTIONAL_FIELDS


def validate_registry(registry_path):
    """校验 functional_registry.json 格式"""
    errors = []
    warnings = []

    # 1. 加载文件
    try:
        with open(registry_path, "r", encoding="utf-8") as f:
            registry = json.load(f)
    except json.JSONDecodeError as e:
        return False, [f"JSON 解析失败: {e}"], []
    except FileNotFoundError:
        return False, [f"文件不存在: {registry_path}"], []

    # 2. 顶层结构检查：必须是 {"entries": [...]}
    if not isinstance(registry, dict):
        errors.append(f"顶层结构必须是 dict，实际是 {type(registry).__name__}")
        return False, errors, warnings

    # 废弃结构检查
    for dep_struct in DEPRECATED_STRUCTURES:
        if dep_struct in registry:
            errors.append(
                f"顶层包含废弃结构 '{dep_struct}'，必须使用 'entries' 扁平数组格式")

    if "entries" not in registry:
        errors.append("顶层缺少 'entries' 字段，必须使用 {\"entries\": [...]} 格式")
        return False, errors, warnings

    entries = registry["entries"]
    if not isinstance(entries, list):
        errors.append(f"'entries' 必须是数组，实际是 {type(entries).__name__}")
        return False, errors, warnings

    if len(entries) == 0:
        errors.append("'entries' 数组为空，没有任何功能点")
        return False, errors, warnings

    # 3. 逐条检查 entry
    for i, entry in enumerate(entries):
        entry_id = entry.get("name", f"entry#{i}")

        # 3a. 必填字段检查
        for field in REQUIRED_FIELDS:
            if field not in entry:
                errors.append(f"[{entry_id}] 缺少必填字段 '{field}'")
            elif not entry[field]:
                errors.append(f"[{entry_id}] 字段 '{field}' 为空")

        # 3b. 废弃字段检查
        for field in DEPRECATED_FIELDS:
            if field in entry:
                errors.append(
                    f"[{entry_id}] 包含废弃字段 '{field}'，请删除此字段")

        # 3c. depth 类型检查
        depth = entry.get("depth")
        if depth is not None:
            if not isinstance(depth, int):
                errors.append(
                    f"[{entry_id}] depth 必须是整数，实际是 {type(depth).__name__}: {depth}")
            elif depth < 2 or depth > 6:
                errors.append(
                    f"[{entry_id}] depth 必须在 2-6 范围内，实际是 {depth}")

        # 3d. feature_path 分隔符检查
        feature_path = entry.get("feature_path", "")
        if feature_path:
            if re.search(r'\S/\S', feature_path):
                errors.append(
                    f"[{entry_id}] feature_path 分隔符必须用 '>'，禁止用 '/': {feature_path}")
            if ">" not in feature_path and len(feature_path) > 0:
                warnings.append(
                    f"[{entry_id}] feature_path 没有 '>' 分隔符，可能是单级路径: {feature_path}")

        # 3e. source_file 格式检查
        source_file = entry.get("source_file", "")
        if source_file:
            if "/" not in source_file:
                errors.append(
                    f"[{entry_id}] source_file 必须是从源码根目录开始的相对路径（包含 '/'），"
                    f"禁止只写文件名: {source_file}")

        # 3f. 未知字段检查
        for field in entry:
            if field not in ALL_VALID_FIELDS and field not in DEPRECATED_FIELDS:
                warnings.append(f"[{entry_id}] 包含未定义字段 '{field}'")

    # 4. 统计信息
    stats = {
        "total_entries": len(entries),
        "has_required_fields": sum(1 for e in entries if all(f in e for f in REQUIRED_FIELDS)),
        "depth_distribution": {},
        "source_section_distribution": {},
    }

    depth_dist = {}
    for entry in entries:
        d = entry.get("depth", "?")
        depth_dist[str(d)] = depth_dist.get(str(d), 0) + 1
    stats["depth_distribution"] = depth_dist

    section_dist = {}
    for entry in entries:
        s = entry.get("source_section", "none")
        section_dist[s] = section_dist.get(s, 0) + 1
    stats["source_section_distribution"] = section_dist

    passed = len(errors) == 0
    return passed, errors, warnings


def main():
    if len(sys.argv) < 2:
        print("Usage: python validate_registry_format.py <functional_registry.json>")
        print("校验 functional_registry.json 格式是否符合 SKILL.md 规范")
        sys.exit(1)

    registry_path = sys.argv[1]
    passed, errors, warnings = validate_registry(registry_path)

    if passed:
        print("PASS - functional_registry.json 格式校验通过")
        print(f"  总条目数: {len(json.load(open(registry_path, encoding='utf-8'))['entries'])}")
        print(f"  错误数: 0")
        if warnings:
            print(f"  警告数: {len(warnings)}")
            for w in warnings:
                print(f"  [WARN] {w}")
        sys.exit(0)
    else:
        print("FAIL - functional_registry.json 格式校验失败")
        print(f"  错误数: {len(errors)}")
        for e in errors:
            print(f"  [ERR] {e}")
        if warnings:
            print(f"  警告数: {len(warnings)}")
            for w in warnings:
                print(f"  [WARN] {w}")
        sys.exit(1)


if __name__ == "__main__":
    main()