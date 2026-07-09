#!/usr/bin/env python3
"""合并所有域的 intents JSON 为完整的 test_intents.json

用法: python merge_domain_intents.py <output_dir>

功能:
1. 读取 <output_dir> 下所有 *_intents.json 文件
2. 合并 4 个数组（independent/setup/dependent/blocked）
3. 统一分配全局 id（INTxxx/SETxxx/BLKxxx）
4. 替换 setup 占位符为实际分配的 id
5. 提取 app_package_name（从源码）
6. 计算 statistics
7. 写入 test_intents.json
"""

import json
import os
import sys
import glob
import re


def main():
    if len(sys.argv) < 2:
        print(f"用法: python {sys.argv[0]} <output_dir> [source_dir]")
        print("  output_dir: 域 intents 文件所在目录（如 <output_dir>/source_analysis/）")
        print("  source_dir: 源码目录（可选，用于提取 app_package_name）")
        sys.exit(1)

    output_dir = sys.argv[1]
    source_dir = sys.argv[2] if len(sys.argv) > 2 else None

    # 1. 读取所有域 intents 文件
    pattern = os.path.join(output_dir, "*_intents.json")
    files = sorted(glob.glob(pattern))

    if not files:
        print(f"FAIL - 未找到任何域 intents 文件: {pattern}")
        sys.exit(1)

    print(f"找到 {len(files)} 个域 intents 文件:")
    for f in files:
        print(f"  {os.path.basename(f)}")

    all_independent = []
    all_setup = []
    all_dependent = []
    all_blocked = []

    for fpath in files:
        domain_name = os.path.basename(fpath).replace("_intents.json", "")
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            print(f"FAIL - 无法解析 {fpath}: {e}")
            sys.exit(1)

        # 合并 4 个数组
        independent = data.get("independent_intents", [])
        setup = data.get("setup_intents", [])
        dependent = data.get("dependent_intents", [])
        blocked = data.get("blocked_intents", [])

        # 标记 domain（如果缺失）
        for item in independent + dependent + blocked:
            if "domain" not in item or not item["domain"]:
                item["domain"] = domain_name

        for item in setup:
            if "domain" not in item or not item["domain"]:
                item["domain"] = domain_name

        all_independent.extend(independent)
        all_setup.extend(setup)
        all_dependent.extend(dependent)
        all_blocked.extend(blocked)

    print(f"\n合并结果:")
    print(f"  independent: {len(all_independent)}")
    print(f"  setup: {len(all_setup)}")
    print(f"  dependent: {len(all_dependent)}")
    print(f"  blocked: {len(all_blocked)}")

    # 2. 分配全局 id
    # setup: SET001, SET002, ...
    # independent + dependent: INT001, INT002, ...
    # blocked: BLK001, BLK002, ...

    setup_id_map = {}  # placeholder -> actual id
    for i, item in enumerate(all_setup, 1):
        actual_id = f"SET{i:03d}"
        item["id"] = actual_id
        # 记录该域内 setup 的占位符映射
        domain = item.get("domain", "")
        # 占位符格式: SET_placeholder_序号（同域内按顺序）
        placeholder_key = f"{domain}_setup_{i}"
        setup_id_map[placeholder_key] = actual_id

    # 为 setup 分配同域内的占位符映射
    domain_setup_counters = {}
    for item in all_setup:
        domain = item.get("domain", "")
        if domain not in domain_setup_counters:
            domain_setup_counters[domain] = []
        domain_setup_counters[domain].append(item["id"])

    # 构建占位符到实际 id 的映射
    placeholder_to_id = {}
    for domain, setup_ids in domain_setup_counters.items():
        for seq, actual_id in enumerate(setup_ids, 1):
            placeholder = f"SET_placeholder_{seq}"
            # 用 domain + placeholder 作为唯一 key
            key = f"{domain}::{placeholder}"
            placeholder_to_id[key] = actual_id
            # 也记录不带 domain 的（兼容）
            placeholder_to_id[placeholder] = actual_id

    int_counter = 0
    for item in all_independent + all_dependent:
        int_counter += 1
        actual_id = f"INT{int_counter:03d}"
        item["id"] = actual_id

    for i, item in enumerate(all_blocked, 1):
        item["id"] = f"BLK{i:03d}"

    # 3. 替换 dependent_intents 中的 setup 占位符
    for item in all_dependent:
        deps = item.get("depends_on_setup", [])
        if not isinstance(deps, list):
            deps = [deps] if deps else []
        new_deps = []
        domain = item.get("domain", "")
        for dep in deps:
            if not isinstance(dep, str):
                continue
            # 尝试 domain 特定的占位符
            key = f"{domain}::{dep}"
            if key in placeholder_to_id:
                new_deps.append(placeholder_to_id[key])
            elif dep in placeholder_to_id:
                new_deps.append(placeholder_to_id[dep])
            else:
                # 保留原始值（可能是已经替换过的实际 id）
                new_deps.append(dep)
        item["depends_on_setup"] = new_deps

    # 4. 提取 app_package_name
    package_name = ""
    if source_dir:
        package_name = _extract_package_name(source_dir)

    # 5. 计算 statistics
    # function_points = feature_checklist 的叶路径数，这里无法直接计算
    # 用 intent 总数代替
    statistics = {
        "independent": len(all_independent),
        "setup": len(all_setup),
        "dependent": len(all_dependent),
        "blocked": len(all_blocked),
        "total": len(all_independent) + len(all_setup) + len(all_dependent) + len(all_blocked),
    }

    # 6. 写入 test_intents.json
    result = {
        "app_package_name": package_name,
        "independent_intents": all_independent,
        "setup_intents": all_setup,
        "dependent_intents": all_dependent,
        "blocked_intents": all_blocked,
        "statistics": statistics,
    }

    out_path = os.path.join(output_dir, "test_intents.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\nPASS - 合并完成: {out_path}")
    print(f"  app_package_name: {package_name}")
    print(f"  总意图数: {statistics['total']}")


def _extract_package_name(source_dir):
    """从 Android 源码提取 app_package_name"""
    # 方法1: 从 AndroidManifest.xml 提取
    manifest_paths = [
        os.path.join(source_dir, "app", "src", "main", "AndroidManifest.xml"),
        os.path.join(source_dir, "AndroidManifest.xml"),
    ]
    for mpath in manifest_paths:
        if os.path.exists(mpath):
            try:
                with open(mpath, "r", encoding="utf-8") as f:
                    content = f.read()
                match = re.search(r'package="([^"]+)"', content)
                if match:
                    return match.group(1)
            except Exception:
                pass

    # 方法2: 从 build.gradle 提取
    gradle_paths = [
        os.path.join(source_dir, "app", "build.gradle"),
        os.path.join(source_dir, "app", "build.gradle.kts"),
    ]
    for gpath in gradle_paths:
        if os.path.exists(gpath):
            try:
                with open(gpath, "r", encoding="utf-8") as f:
                    content = f.read()
                match = re.search(r'applicationId\s*=?\s*["\']([^"\']+)["\']', content)
                if match:
                    return match.group(1)
            except Exception:
                pass

    return ""


if __name__ == "__main__":
    main()
