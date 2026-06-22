#!/usr/bin/env python3
import json
import os
import sys
import glob


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    if len(sys.argv) < 3:
        print(f"用法: python {sys.argv[0]} <output_dir> <domain_name>")
        sys.exit(1)

    output_dir = sys.argv[1]
    domain_name = sys.argv[2]

    pattern = os.path.join(output_dir, f"{domain_name}_chunk_*.json")
    chunk_files = sorted(glob.glob(pattern))

    if not chunk_files:
        print(f"FAIL - 未找到任何 chunk 文件: {pattern}")
        sys.exit(1)

    print(f"找到 {len(chunk_files)} 个 chunk 文件:")
    for f in chunk_files:
        print(f"  {os.path.basename(f)}")

    merged_independent = []
    merged_setup = []
    merged_dependent = []
    merged_blocked = []

    for fpath in chunk_files:
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            print(f"FAIL - 无法解析 {fpath}: {e}")
            sys.exit(1)

        merged_independent.extend(data.get("independent_intents", []))
        merged_setup.extend(data.get("setup_intents", []))
        merged_dependent.extend(data.get("dependent_intents", []))
        merged_blocked.extend(data.get("blocked_intents", []))

    result = {
        "independent_intents": merged_independent,
        "setup_intents": merged_setup,
        "dependent_intents": merged_dependent,
        "blocked_intents": merged_blocked,
    }

    out_path = os.path.join(output_dir, f"{domain_name}_intents.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n合并结果:")
    print(f"  independent_intents: {len(merged_independent)}")
    print(f"  setup_intents: {len(merged_setup)}")
    print(f"  dependent_intents: {len(merged_dependent)}")
    print(f"  blocked_intents: {len(merged_blocked)}")
    print(f"  总计: {len(merged_independent) + len(merged_setup) + len(merged_dependent) + len(merged_blocked)}")
    print(f"\nPASS - 合并完成: {out_path}")


if __name__ == "__main__":
    main()
