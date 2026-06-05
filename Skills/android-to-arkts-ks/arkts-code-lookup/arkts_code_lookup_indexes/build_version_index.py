#!/usr/bin/env python3
"""
Build VERSION_INDEX.json for HarmonyOS API reference documents.

Version formats handled:
  Format 1: **起始版本：** X.X.X(NN)  -> NN is the integer API version (space after ** is optional)
  Format 2: **起始版本：** X.X.X      -> major version integer parsed from string (space after ** is optional)
  Format 3: 首批接口从 API version N 开始支持 -> N is the integer API version
  Format 4: 从API version N开始支持  -> N (file/component-level declaration, e.g.
             "该组件从API version 10开始支持。后续版本如有新增内容，则采用上角标…")
             Distinguished from method-level "从API version N开始，该接口支持在元服务中使用"
             by requiring "支持" directly after "开始" (no comma between them).
"""

import os
import re
import json
from datetime import date
from collections import defaultdict

BASE_DIR    = os.path.dirname(os.path.abspath(__file__))
REFS_DIR    = os.path.normpath(os.path.join(BASE_DIR, "..", "arkts_code_lookup_references"))
OUTPUT_JSON = os.path.join(BASE_DIR, "VERSION_INDEX.json")

# ── regex patterns ─────────────────────────────────────────────────────────────
# Format 1 & 2: **起始版本：**X.X.X(NN)  or  **起始版本：**X.X.X
RE_VERSION_PAREN = re.compile(r'\*\*起始版本：\*\*\s*[\d.]+\((\d+)\)')
RE_VERSION_DOT   = re.compile(r'\*\*起始版本：\*\*\s*((\d+)\.[\d.]*)')
# Format 3
RE_VERSION_OLD       = re.compile(r'首批接口从\s*API\s+version\s+(\d+)\s*开始支持')
# Format 4: file/component-level "从API version N开始支持" (开始 + 支持 directly adjacent,
# no comma between them — excludes method-level "从API version N开始，该接口支持在元服务中使用")
RE_VERSION_COMPONENT = re.compile(r'从\s*API\s*version\s+(\d+)\s*开始支持')

# #### heading line
RE_HEADING4 = re.compile(r'^####\s+(.+)$')
# Superscript version embedded in heading text: "methodName18+" → version 18
# Matches N+ anywhere in heading (handles "on('event')8+" and "editEvent12+")
RE_HEADING_SUPERSCRIPT = re.compile(r'(\d+)\+')

# ── permission patterns ─────────────────────────────────────────────────────────
# Matches both "**需要权限：**..." and "**需要权限**：..." bold styles
RE_PERMISSION_LINE = re.compile(r'\*\*需要权限[：:]\*\*|\*\*需要权限\*\*\s*[：:]')
# Extracts all ohos.permission.* names from a matched line (handles 或/or separators)
RE_PERMISSION_NAME = re.compile(r'ohos\.permission\.[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*')


def extract_permissions(content: str) -> list:
    """Return a sorted, deduplicated list of ohos.permission.* names found in the file."""
    perms: set = set()
    for line in content.splitlines():
        if RE_PERMISSION_LINE.search(line):
            for perm in RE_PERMISSION_NAME.findall(line):
                perms.add(perm)
    return sorted(perms)


def parse_version_str(text: str):
    """Return int API version from a version marker occurrence in `text`,
    or None if none found. Checks Format 1, then 2, then 3, then 4."""
    m = RE_VERSION_PAREN.search(text)
    if m:
        return int(m.group(1))
    m = RE_VERSION_DOT.search(text)
    if m:
        return int(m.group(2))   # major integer
    m = RE_VERSION_OLD.search(text)
    if m:
        return int(m.group(1))
    m = RE_VERSION_COMPONENT.search(text)
    if m:
        return int(m.group(1))
    return None


def extract_heading_name(raw: str) -> str:
    """Strip parameters, generics, and superscript version from a heading."""
    name = raw.strip()
    # Remove markdown inline code backticks if present
    name = name.strip('`')
    # Take only the part before '(' to strip parameter lists
    name = name.split('(')[0].strip()
    # Take only the part before '<' to strip generics
    name = name.split('<')[0].strip()
    # Strip trailing superscript version annotation: "editEvent12+" → "editEvent"
    name = re.sub(r'\d+\+\s*$', '', name).strip()
    return name or raw.strip()


def parse_file(filepath: str):
    """
    Returns:
        module_version: int | None
        api_versions: dict[str, int]  — heading_name -> version (only those != module_version)
        permissions: list[str]        — sorted, deduplicated ohos.permission.* names
    """
    with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
        content = f.read()

    lines = content.splitlines()

    # ── Step 1: find module-level version (first occurrence anywhere) ──────────
    module_version = parse_version_str(content)

    # ── Step 2: scan line-by-line to associate headings with versions ──────────
    # We track the most recent #### heading, and collect the FIRST 起始版本 marker
    # that follows it (before the next #### heading).

    api_versions: dict = {}

    current_heading = None
    heading_version = None  # version seen under current heading

    for line in lines:
        hm = RE_HEADING4.match(line)
        if hm:
            # Flush previous heading
            if current_heading is not None and heading_version is not None:
                name = extract_heading_name(current_heading)
                # Keep the minimum version for headings that appear multiple times
                if name not in api_versions or heading_version < api_versions[name]:
                    api_versions[name] = heading_version
            current_heading = hm.group(1)
            # First try to extract version from heading text itself (superscript pattern):
            # "#### editEvent12+" → version 12, "#### on('event')8+" → version 8
            sm = RE_HEADING_SUPERSCRIPT.search(current_heading)
            heading_version = int(sm.group(1)) if sm else None
        else:
            # Fall back: look for **起始版本：** annotation in body lines
            # (only used when heading text has no superscript version)
            if current_heading is not None and heading_version is None:
                v = parse_version_str(line)
                if v is not None:
                    heading_version = v

    # Flush last heading
    if current_heading is not None and heading_version is not None:
        name = extract_heading_name(current_heading)
        if name not in api_versions or heading_version < api_versions[name]:
            api_versions[name] = heading_version

    # ── Step 3: keep only API entries that DIFFER from module_version ──────────
    if module_version is not None:
        filtered = {k: v for k, v in api_versions.items() if v != module_version}
    else:
        # If module version unknown, keep all API-level entries
        filtered = dict(api_versions)

    # ── Step 4: extract required permissions ───────────────────────────────────
    permissions = extract_permissions(content)

    return module_version, filtered, permissions


def main():
    today = date.today().isoformat()

    # Collect all .md files (recursively) under REFS_DIR
    md_files = []
    for root, dirs, files in os.walk(REFS_DIR):
        for fn in files:
            if fn.endswith('.md'):
                md_files.append(os.path.join(root, fn))

    md_files.sort()
    total_files = len(md_files)

    print(f"Found {total_files} .md files to process...")

    files_data: dict[str, dict] = {}
    null_version_count = 0
    version_histogram: dict[int, int] = defaultdict(int)

    for i, filepath in enumerate(md_files):
        if i > 0 and i % 200 == 0:
            print(f"  Processed {i}/{total_files}...")

        rel_path = os.path.relpath(filepath, REFS_DIR)
        # Normalise to forward slashes
        rel_path = rel_path.replace(os.sep, '/')

        try:
            mod_ver, api_vers, perms = parse_file(filepath)
        except Exception as e:
            print(f"  ERROR parsing {rel_path}: {e}")
            mod_ver, api_vers, perms = None, {}, []

        entry: dict = {"v": mod_ver}
        if perms:
            entry["permissions"] = perms
        if api_vers:
            entry["api_version_overrides"] = api_vers

        files_data[rel_path] = entry

        if mod_ver is None:
            null_version_count += 1
        else:
            version_histogram[mod_ver] += 1

    # ── Write JSON ─────────────────────────────────────────────────────────────
    index_json = {
        "generated": today,
        "total_files": total_files,
        "files": files_data,
    }

    with open(OUTPUT_JSON, 'w', encoding='utf-8') as f:
        json.dump(index_json, f, ensure_ascii=False, indent=2)

    print(f"\nWrote {OUTPUT_JSON}")

    # ── Stats ──────────────────────────────────────────────────────────────────
    print(f"\n{'='*60}")
    print(f"  Total files processed : {total_files}")
    print(f"  Files with null version: {null_version_count}")
    print(f"  Files with known version: {total_files - null_version_count}")
    print(f"\n  Version distribution histogram:")
    for ver in sorted(version_histogram.keys()):
        bar = '#' * min(version_histogram[ver], 60)
        print(f"    API {ver:3d} | {bar} ({version_histogram[ver]})")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
