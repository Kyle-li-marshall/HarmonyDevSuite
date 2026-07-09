"""
extraction_verifier.py — 功能提取完整性验证脚本

对比 functional_registry.json 与源码中的确定性数据源（Menu XML、Preference XML、
arrays.xml），找出遗漏的功能点。

这些遗漏是可以被脚本精确检测的——不依赖 agent 的执行质量。

用法：
    python extraction_verifier.py <functional_registry.json> <project_root> <output_dir>

输出：
    extraction_gaps.json — 缺失条目列表，按类型分组
"""

import json
import os
import re
import sys
import glob


def count_menu_items_in_file(filepath):
    """Count <item> elements in a menu XML file."""
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    return len(re.findall(r"<item\b", content))


def get_menu_item_titles(filepath):
    """Extract android:title values from menu XML items."""
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    # Match android:title="..." or app:title="..."
    titles = re.findall(r'(?:android|app):title="([^"]*)"', content)
    return titles


def count_preference_items(filepath):
    """Count Preference elements (excluding PreferenceCategory/PreferenceScreen containers)."""
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    pref_types = [
        "SwitchPreference",
        "SwitchPreferenceCompat",
        "CheckBoxPreference",
        "ListPreference",
        "EditTextPreference",
        "SeekBarPreference",
        "MultiSelectListPreference",
        "Preference",
    ]
    count = 0
    for pt in pref_types:
        count += len(re.findall(rf"<{pt}\b", content))
    return count


def get_list_preference_arrays(filepath):
    """Extract ListPreference entries array references."""
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    # Find android:entries="@array/xxx"
    refs = re.findall(r'android:entries="@array/(\w+)"', content)
    return refs


def count_array_entries(arrays_dir, array_name):
    """Count <item> elements in a named string-array."""
    for af in glob.glob(os.path.join(arrays_dir, "arrays.xml")):
        with open(af, "r", encoding="utf-8") as f:
            content = f.read()
        pattern = rf'<string-array name="{array_name}">(.*?)</string-array>'
        match = re.search(pattern, content, re.DOTALL)
        if match:
            return len(re.findall(r"<item>", match.group(1)))
    # Try values/ subdirectory
    for af in glob.glob(os.path.join(arrays_dir, "**/arrays.xml"), recursive=True):
        with open(af, "r", encoding="utf-8") as f:
            content = f.read()
        pattern = rf'<string-array name="{array_name}">(.*?)</string-array>'
        match = re.search(pattern, content, re.DOTALL)
        if match:
            return len(re.findall(r"<item>", match.group(1)))
    return -1  # Not found


def find_menu_xml_files(project_root):
    """Find all menu XML files under res/menu/."""
    results = []
    for root, dirs, files in os.walk(project_root):
        dirname = os.path.basename(root)
        if dirname == "menu" or dirname.startswith("menu-"):
            parent = os.path.basename(os.path.dirname(root))
            if parent == "res":
                for fname in files:
                    if fname.endswith(".xml"):
                        results.append(os.path.join(root, fname))
    return sorted(results)


def find_preference_xml_files(project_root):
    """Find all preference XML files under res/xml/."""
    results = []
    for root, dirs, files in os.walk(project_root):
        dirname = os.path.basename(root)
        if dirname == "xml" or dirname.startswith("xml-"):
            parent = os.path.basename(os.path.dirname(root))
            if parent == "res":
                for fname in files:
                    if fname.startswith("preferences") and fname.endswith(".xml"):
                        results.append(os.path.join(root, fname))
    return sorted(results)


def find_arrays_dirs(project_root):
    """Find all values/ directories containing arrays.xml."""
    results = []
    for root, dirs, files in os.walk(project_root):
        dirname = os.path.basename(root)
        if dirname == "values" and "arrays.xml" in files:
            results.append(root)
    return results


def verify_extraction(registry_path, project_root, output_dir):
    """Main verification function."""
    # Load registry
    with open(registry_path, "r", encoding="utf-8") as f:
        registry = json.load(f)
    entries = registry.get("entries", []) if isinstance(registry, dict) else registry

    # Build set of extracted source_file + name pairs
    extracted_menu_files = set()
    extracted_menu_counts = {}
    extracted_pref_counts = {}
    extracted_enum_names = set()

    for e in entries:
        sf = e.get("source_file", "")
        name = e.get("name", "")
        section = e.get("source_section", "")

        if section in ("menu_xml", "context_menu", "menu_programmatic"):
            basename = os.path.basename(sf)
            if basename not in extracted_menu_counts:
                extracted_menu_counts[basename] = 0
            extracted_menu_counts[basename] += 1

        if section == "preference":
            basename = os.path.basename(sf)
            if basename not in extracted_pref_counts:
                extracted_pref_counts[basename] = 0
            extracted_pref_counts[basename] += 1

        if section == "enum_options":
            extracted_enum_names.add(name)

    gaps = {
        "menu_xml_gaps": [],
        "preference_gaps": [],
        "list_preference_enum_gaps": [],
        "summary": {},
    }

    total_actual = 0
    total_extracted = 0
    total_gaps = 0

    # === Check 1: Menu XML completeness ===
    menu_files = find_menu_xml_files(project_root)
    for mf in menu_files:
        basename = os.path.basename(mf)
        actual = count_menu_items_in_file(mf)
        extracted = extracted_menu_counts.get(basename, 0)
        total_actual += actual
        total_extracted += extracted
        gap = actual - extracted
        if gap > 0:
            titles = get_menu_item_titles(mf)
            gaps["menu_xml_gaps"].append(
                {
                    "file": basename,
                    "actual_items": actual,
                    "extracted_items": extracted,
                    "missing_count": gap,
                    "titles_in_xml": titles,
                }
            )
            total_gaps += gap

    # === Check 2: Preference XML completeness ===
    pref_files = find_preference_xml_files(project_root)
    for pf in pref_files:
        basename = os.path.basename(pf)
        actual = count_preference_items(pf)
        extracted = extracted_pref_counts.get(basename, 0)
        gap = actual - extracted
        if gap > 0:
            gaps["preference_gaps"].append(
                {
                    "file": basename,
                    "actual_items": actual,
                    "extracted_items": extracted,
                    "missing_count": gap,
                }
            )

    # === Check 3: ListPreference enum completeness ===
    arrays_dirs = find_arrays_dirs(project_root)
    for pf in pref_files:
        array_refs = get_list_preference_arrays(pf)
        for arr_name in array_refs:
            for ad in arrays_dirs:
                expected = count_array_entries(ad, arr_name)
                if expected > 0:
                    # Count how many enum_options reference this array
                    # (by checking source_file is arrays.xml and raw_identifier mentions array)
                    matching = sum(
                        1
                        for e in entries
                        if e.get("source_section") == "enum_options"
                        and arr_name in str(e.get("raw_identifier", ""))
                    )
                    if matching < expected:
                        gaps["list_preference_enum_gaps"].append(
                            {
                                "array_name": arr_name,
                                "source_pref_file": os.path.basename(pf),
                                "expected_entries": expected,
                                "extracted_entries": matching,
                                "missing_count": expected - matching,
                            }
                        )
                    break  # Only check first matching arrays dir

    # Summary
    gaps["summary"] = {
        "menu_xml_total_actual": total_actual,
        "menu_xml_total_extracted": total_extracted,
        "menu_xml_total_missing": total_actual - total_extracted,
        "menu_xml_files_with_gaps": len(gaps["menu_xml_gaps"]),
        "preference_files_with_gaps": len(gaps["preference_gaps"]),
        "list_preference_arrays_with_gaps": len(
            gaps["list_preference_enum_gaps"]
        ),
        "total_registry_entries": len(entries),
    }

    # Write output
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "extraction_gaps.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(gaps, f, indent=2, ensure_ascii=False)

    # Print summary
    s = gaps["summary"]
    print(f"Extraction verification complete: {output_path}")
    print(f"Menu XML: {s['menu_xml_total_actual']} actual, {s['menu_xml_total_extracted']} extracted, {s['menu_xml_total_missing']} missing")
    print(f"  Files with gaps: {s['menu_xml_files_with_gaps']}")
    print(f"Preference files with gaps: {s['preference_files_with_gaps']}")
    print(f"ListPreference arrays with gaps: {s['list_preference_arrays_with_gaps']}")

    total_gap_items = (
        s["menu_xml_total_missing"]
        + sum(g["missing_count"] for g in gaps["preference_gaps"])
        + sum(g["missing_count"] for g in gaps["list_preference_enum_gaps"])
    )
    print(f"Total deterministic gaps: {total_gap_items} items")

    return gaps


def main():
    if len(sys.argv) < 4:
        print(
            "Usage: python extraction_verifier.py <functional_registry.json> <project_root> <output_dir>"
        )
        sys.exit(1)

    registry_path = sys.argv[1]
    project_root = sys.argv[2]
    output_dir = sys.argv[3]

    verify_extraction(registry_path, project_root, output_dir)


if __name__ == "__main__":
    main()
