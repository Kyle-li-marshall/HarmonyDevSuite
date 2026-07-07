"""合并各域的 functional_registry fragment 为完整的 functional_registry.json。

用法:
    python merge_domain_fragments.py <output_dir>

逻辑:
    1. 扫描 output_dir 下所有 *_fragment.json 文件
    2. 拼接所有 entries 数组
    3. 按 (feature_path, name) 去重（只保留第一个）
    4. 写入 functional_registry.json
    5. 跑 validate_registry_format.py 校验
"""

import json
import os
import sys
import subprocess


def merge_fragments(output_dir):
    # 找所有 fragment 文件
    fragment_files = []
    for f in os.listdir(output_dir):
        if f.endswith("_fragment.json"):
            fragment_files.append(os.path.join(output_dir, f))

    if not fragment_files:
        print("ERROR: No *_fragment.json files found in", output_dir)
        return False

    # 拼接所有 entries
    all_entries = []
    for fpath in sorted(fragment_files):
        with open(fpath, "r", encoding="utf-8") as f:
            data = json.load(f)
        entries = data.get("entries", [])
        domain_name = os.path.basename(fpath).replace("_fragment.json", "")
        print(f"  {domain_name}: {len(entries)} entries")
        all_entries.extend(entries)

    # 按 (feature_path, name) 去重
    seen = set()
    deduped = []
    duplicates = 0
    for entry in all_entries:
        key = (entry.get("feature_path", ""), entry.get("name", ""))
        if key not in seen:
            seen.add(key)
            deduped.append(entry)
        else:
            duplicates += 1

    print(f"Total entries: {len(all_entries)}, duplicates removed: {duplicates}, final: {len(deduped)}")

    # 写入 functional_registry.json
    registry = {"entries": deduped}
    registry_path = os.path.join(output_dir, "functional_registry.json")
    with open(registry_path, "w", encoding="utf-8") as f:
        json.dump(registry, f, indent=2, ensure_ascii=False)

    print(f"Written: {registry_path}")

    # 跑 validate_registry_format.py 校验
    validate_script = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "validate_registry_format.py"
    )
    if os.path.exists(validate_script):
        result = subprocess.run(
            [sys.executable, validate_script, registry_path],
            capture_output=True, text=True
        )
        print(result.stdout)
        if result.returncode != 0:
            print("VALIDATION FAILED:")
            print(result.stderr)
            return False
        print("Validation passed.")
    else:
        print(f"WARNING: validate_registry_format.py not found at {validate_script}, skipping validation")

    return True


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python merge_domain_fragments.py <output_dir>")
        sys.exit(1)

    output_dir = sys.argv[1]
    success = merge_fragments(output_dir)
    sys.exit(0 if success else 1)