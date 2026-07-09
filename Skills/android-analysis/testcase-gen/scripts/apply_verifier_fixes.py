#!/usr/bin/env python3
"""应用 verifier 修复后的 intents 到 test_intents.json

用法: python apply_verifier_fixes.py <output_dir>

功能:
1. 读取 test_intents.json
2. 读取所有 *_verified_intents.json 文件
3. 对于每个 verified 文件，按 domain 匹配并替换 test_intents.json 中对应的 intents
4. 写回 test_intents.json

注意：
- 如果某个域有 verified 文件，则该域的所有 intents 都被替换
- 如果没有 verified 文件，保持原 intents 不变
"""

import json
import os
import sys
import glob


def main():
    if len(sys.argv) < 2:
        print(f"用法: python {sys.argv[0]} <output_dir>")
        sys.exit(1)

    output_dir = sys.argv[1]

    # 1. 读取 test_intents.json
    test_intents_path = os.path.join(output_dir, "test_intents.json")
    try:
        with open(test_intents_path, "r", encoding="utf-8") as f:
            test_intents = json.load(f)
    except Exception as e:
        print(f"FAIL - 无法读取 {test_intents_path}: {e}")
        sys.exit(1)

    # 2. 读取所有 verified 文件
    pattern = os.path.join(output_dir, "*_verified_intents.json")
    verified_files = sorted(glob.glob(pattern))

    if not verified_files:
        print(f"INFO - 未找到任何 verified 文件，保持 test_intents.json 不变")
        print(f"PASS - 无需应用修复")
        sys.exit(0)

    print(f"找到 {len(verified_files)} 个 verified 文件:")
    for f in verified_files:
        print(f"  {os.path.basename(f)}")

    # 3. 构建 domain -> verified intents 映射
    domain_verified = {}
    for fpath in verified_files:
        # 从文件名提取 domain_name（去掉 _verified_intents.json 后缀）
        basename = os.path.basename(fpath)
        domain_name = basename.replace("_verified_intents.json", "")
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                verified_data = json.load(f)
            domain_verified[domain_name] = verified_data
        except Exception as e:
            print(f"FAIL - 无法解析 {fpath}: {e}")
            sys.exit(1)

    # 4. 应用修复：按 domain 替换
    applied_domains = []
    for domain_name, verified_data in domain_verified.items():
        # 从 verified 文件中提取该域的 intents
        verified_independent = [
            item for item in verified_data.get("independent_intents", [])
            if item.get("domain") == domain_name
        ]
        verified_setup = [
            item for item in verified_data.get("setup_intents", [])
            if item.get("domain") == domain_name
        ]
        verified_dependent = [
            item for item in verified_data.get("dependent_intents", [])
            if item.get("domain") == domain_name
        ]
        verified_blocked = [
            item for item in verified_data.get("blocked_intents", [])
            if item.get("domain") == domain_name
        ]

        # 从 test_intents 中过滤出非该域的 intents
        test_independent = [
            item for item in test_intents.get("independent_intents", [])
            if item.get("domain") != domain_name
        ]
        test_setup = [
            item for item in test_intents.get("setup_intents", [])
            if item.get("domain") != domain_name
        ]
        test_dependent = [
            item for item in test_intents.get("dependent_intents", [])
            if item.get("domain") != domain_name
        ]
        test_blocked = [
            item for item in test_intents.get("blocked_intents", [])
            if item.get("domain") != domain_name
        ]

        # 合并：保留其他域 + 替换当前域
        test_intents["independent_intents"] = test_independent + verified_independent
        test_intents["setup_intents"] = test_setup + verified_setup
        test_intents["dependent_intents"] = test_dependent + verified_dependent
        test_intents["blocked_intents"] = test_blocked + verified_blocked

        applied_domains.append(domain_name)
        print(f"  应用修复: {domain_name}")
        print(f"    independent: {len(verified_independent)} 条")
        print(f"    setup: {len(verified_setup)} 条")
        print(f"    dependent: {len(verified_dependent)} 条")
        print(f"    blocked: {len(verified_blocked)} 条")

    # 5. 重新计算 statistics
    statistics = {
        "independent": len(test_intents.get("independent_intents", [])),
        "setup": len(test_intents.get("setup_intents", [])),
        "dependent": len(test_intents.get("dependent_intents", [])),
        "blocked": len(test_intents.get("blocked_intents", [])),
        "total": (
            len(test_intents.get("independent_intents", []))
            + len(test_intents.get("setup_intents", []))
            + len(test_intents.get("dependent_intents", []))
            + len(test_intents.get("blocked_intents", []))
        ),
    }
    test_intents["statistics"] = statistics

    # 6. 写回 test_intents.json
    with open(test_intents_path, "w", encoding="utf-8") as f:
        json.dump(test_intents, f, ensure_ascii=False, indent=2)

    print(f"\nPASS - 已应用 {len(applied_domains)} 个域的修复")
    print(f"  修复的域: {', '.join(applied_domains)}")
    print(f"  总意图数: {statistics['total']}")


if __name__ == "__main__":
    main()
