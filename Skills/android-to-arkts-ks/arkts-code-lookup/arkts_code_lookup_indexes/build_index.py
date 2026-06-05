#!/usr/bin/env python3
"""
Build INDEX.md from harmonyos_references/ directory.

Directory structure rules:
  - Non-系统: harmonyos_references/{cat}/{kit}/{api_type}/{[subdir/]file}.md
  - 系统:     harmonyos_references/系统/{sub_cat}/{kit}/{api_type}/{[subdir/]file}.md

INDEX.md structure:
  - Non-系统: ## {cat} / ### {kit} / #### {api_type} / - [name](path)
  - 系统:     ## 系统  / ### {sub_cat} / #### {kit}  / - [name](path)
"""

import re
from pathlib import Path
from collections import OrderedDict

BASE_DIR        = Path(__file__).parent
REFERENCES_BASE = BASE_DIR.parent / "arkts_code_lookup_references"
REFS_DIR        = REFERENCES_BASE / "harmonyos_references"
OUTPUT_MD       = BASE_DIR / "INDEX.md"

# 系统 uses an extra sub-category level
SYSTEM_CATEGORY = "系统"

# Preferred display order for known categories.
# Categories NOT listed here are still collected from the filesystem and
# appended (sorted) after the known ones — no code change needed for new cats.
CATEGORY_ORDER = ["AI", "图形", "媒体", "应用服务", "应用框架", "系统"]

# 应用框架 is split into per-Kit sub-indexes
APP_FRAMEWORK_CATEGORY = "应用框架"

# Kit display name → file suffix override for INDEX_应用框架_{suffix}.md
# Auto-derivation handles most cases (see _derive_kit_suffix below).
# Add entries here ONLY when auto-derivation gives the wrong result.
APP_FRAMEWORK_KIT_SUFFIX = {
    "Ability Kit（程序框架服务）":             "AbilityKit",
    "Accessibility Kit（无障碍服务）":          "AccessibilityKit",
    "ArkData（方舟数据管理）":                  "ArkData",
    "ArkTS（方舟编程语言）":                    "ArkTS",
    "ArkUI（方舟UI框架）":                      "ArkUI",
    "ArkWeb（方舟Web）":                        "ArkWeb",
    "Background Tasks Kit（后台任务开发服务）":  "BackgroundTasksKit",
    "Core File Kit（文件基础服务）":             "CoreFileKit",
    "Data Augmentation Kit（数据增强服务）":     "DataAugmentationKit",
    "Form Kit（卡片开发服务）":                  "FormKit",
    "IME Kit（输入法开发服务）":                 "IMEKit",
    "IPC Kit（进程间通信服务）":                 "IPCKit",
    "Localization Kit（本地化开发服务）":         "LocalizationKit",
    "UI Design Kit（UI设计套件）":               "UIDesignKit",
}

# Kit display name → keyword description (for INDEX_应用框架_TOC.md quick-routing table)
APP_FRAMEWORK_KIT_DESC = {
    "ArkUI（方舟UI框架）":                      "UI组件（Button/Text/List/Grid/Navigation等）、动画、手势、窗口、屏幕管理",
    "Ability Kit（程序框架服务）":               "UIAbility、ExtensionAbility、Want、Context、Bundle管理",
    "ArkWeb（方舟Web）":                         "Web组件、WebviewController、Cookie/Storage管理",
    "ArkTS（方舟编程语言）":                     "collections容器、taskpool、worker、util工具、buffer、XML/JSON解析",
    "ArkData（方舟数据管理）":                    "relationalStore、preferences、distributedKVStore、dataShare、UDMF",
    "UI Design Kit（UI设计套件）":               "HDS设计组件（HdsNavigation/HdsTabs等）、符号注册",
    "Core File Kit（文件基础服务）":              "文件读写(fs)、picker选择器、文件分享、端云同步",
    "Form Kit（卡片开发服务）":                   "FormExtensionAbility、卡片数据绑定、卡片管理",
    "IME Kit（输入法开发服务）":                  "输入法框架、输入法服务、输入法面板",
    "Localization Kit（本地化开发服务）":          "i18n国际化、intl、resourceManager资源管理",
    "Background Tasks Kit（后台任务开发服务）":   "后台任务管理、延迟调度、代理提醒",
    "Accessibility Kit（无障碍服务）":            "辅助功能扩展能力",
    "Data Augmentation Kit（数据增强服务）":      "知识加工、RAG检索增强生成、端侧问答模型",
    "IPC Kit（进程间通信服务）":                  "RPC进程间通信",
}


def _scan_api_types() -> frozenset:
    """Auto-discover api_type directory names from harmonyos_references/.

    For non-系统 categories, every directory at the cat/kit/[dir] level is an
    api_type directory (e.g. "ArkTS API", "ArkTS组件", "REST API参考").
    There are no content subdirectories at this depth, so collecting all of them
    is safe and automatically adapts when new api_type dirs are added.
    """
    if not REFS_DIR.exists():
        return frozenset()
    names: set = set()
    for cat_dir in REFS_DIR.iterdir():
        if not cat_dir.is_dir() or cat_dir.name == SYSTEM_CATEGORY:
            continue
        for kit_dir in cat_dir.iterdir():
            if not kit_dir.is_dir():
                continue
            for entry in kit_dir.iterdir():
                if entry.is_dir():
                    names.add(entry.name)
    return frozenset(names)


# Discovered at import time — adapts automatically when new api_type dirs appear.
# Currently: {'ArkTS API', 'ArkTS组件', 'REST API', 'ArkTS API参考',
#              'ArkTS 组件', 'REST API参考'}
API_TYPES = _scan_api_types()


def _build_category_list() -> list:
    """Return the ordered list of categories to index, derived from the filesystem.

    Algorithm:
      1. Scan REFS_DIR for actual top-level category directories.
      2. Emit CATEGORY_ORDER entries first (only those that exist on disk).
      3. Append any new directories not in CATEGORY_ORDER, sorted alphabetically.

    This means:
      - New category dirs are auto-collected without any code change.
      - Removing a category dir won't leave an empty 0-doc section in output.
      - CATEGORY_ORDER controls display position for known categories only.
    """
    if not REFS_DIR.exists():
        return list(CATEGORY_ORDER)
    on_disk = {p.name for p in REFS_DIR.iterdir() if p.is_dir()}
    ordered = [c for c in CATEGORY_ORDER if c in on_disk]
    new_cats = sorted(on_disk - set(CATEGORY_ORDER))
    return ordered + new_cats


def _derive_kit_suffix(kit_name: str) -> str:
    """Auto-derive a clean ASCII CamelCase suffix from a Kit display name.

    Algorithm: strip the Chinese parenthesized description （...）, then join
    the remaining ASCII words without spaces.

    Examples:
      "Ability Kit（程序框架服务）"          → "AbilityKit"
      "ArkUI（方舟UI框架）"                  → "ArkUI"
      "Background Tasks Kit（后台任务...）"  → "BackgroundTasksKit"
      "IPC Kit（进程间通信服务）"             → "IPCKit"
    """
    name = re.sub(r'（[^）]*）', '', kit_name).strip()
    return "".join(name.split())


def _kit_suffix(kit_name: str) -> str:
    """Return the file suffix for a Kit: override table first, auto-derive fallback."""
    return APP_FRAMEWORK_KIT_SUFFIX.get(kit_name) or _derive_kit_suffix(kit_name)


def collect_entries():
    """Walk harmonyos_references and collect all entries.

    Returns:
        dict: {cat: {key1: {key2: [{name, path}]}}}
        For non-系统: key1=kit, key2=api_type
        For 系统:     key1=sub_cat, key2=kit (api_type is collapsed)
    """
    categories = OrderedDict()
    for cat in _build_category_list():
        categories[cat] = OrderedDict()

    for md_file in sorted(REFS_DIR.rglob("*.md")):
        rel = md_file.relative_to(REFERENCES_BASE)
        parts = rel.parts  # ('harmonyos_references', cat, ...)

        if len(parts) < 4:
            continue

        cat = parts[1]
        if cat not in categories:
            # Shouldn't happen (already seeded), but guard defensively
            categories[cat] = OrderedDict()

        path_str = "/".join(parts)  # relative to REFERENCES_BASE (arkts_code_lookup_references/)

        if cat == SYSTEM_CATEGORY:
            # parts: (harmonyos_references, 系统, sub_cat, kit, [api_type,] [...,] file.md)
            if len(parts) < 6:
                continue
            sub_cat = parts[2]
            kit     = parts[3]
            # Everything after kit: may start with an api_type dir
            after_kit = parts[4:]
            if after_kit[0] in API_TYPES:
                name_parts = after_kit[1:]   # skip api_type in display name
            else:
                name_parts = after_kit

            name = _make_name(name_parts)

            if sub_cat not in categories[cat]:
                categories[cat][sub_cat] = OrderedDict()
            if kit not in categories[cat][sub_cat]:
                categories[cat][sub_cat][kit] = []
            categories[cat][sub_cat][kit].append({"name": name, "path": path_str})

        else:
            # parts: (harmonyos_references, cat, kit, [api_type,] [...,] file.md)
            if len(parts) < 4:
                continue
            kit      = parts[2]
            if len(parts) == 4 or parts[3] not in API_TYPES:
                # File directly under kit dir (no api_type subdir), or unknown api_type
                api_type   = "其他"
                name_parts = parts[3:]
            else:
                api_type   = parts[3]
                name_parts = parts[4:]

            name = _make_name(name_parts)

            if kit not in categories[cat]:
                categories[cat][kit] = OrderedDict()
            if api_type not in categories[cat][kit]:
                categories[cat][kit][api_type] = []
            categories[cat][kit][api_type].append({"name": name, "path": path_str})

    return categories


def _make_name(parts):
    """Build display name from path parts, stripping .md from the last part."""
    parts = list(parts)
    if not parts:
        return ""
    parts[-1] = parts[-1].removesuffix(".md")
    return "/".join(parts)


def _count_entries(node):
    """Recursively count leaf entries in a nested dict/list structure."""
    if isinstance(node, list):
        return len(node)
    return sum(_count_entries(v) for v in node.values())


def build_markdown(categories):
    lines = []

    total = sum(_count_entries(v) for v in categories.values())
    lines.append("# HarmonyOS API Reference Index\n")
    lines.append(f"Total API docs: **{total}**\n")
    lines.append("> This index is auto-generated from the `harmonyos_references/` directory tree.")
    lines.append("> Use it to locate the exact file path for any API doc before reading it.\n")
    lines.append("---\n")

    # Table of Contents
    lines.append("## Table of Contents\n")
    for cat, kits_or_subcats in categories.items():
        anchor = cat
        lines.append(f"- [{cat}](#{anchor})")
        for k2, v2 in kits_or_subcats.items():
            n = _count_entries(v2)
            lines.append(f"  - {k2} ({n} docs)")
    lines.append("")
    lines.append("---\n")

    # Body
    for cat, kits_or_subcats in categories.items():
        lines.append(f"## {cat}\n")

        if cat == SYSTEM_CATEGORY:
            # kits_or_subcats: {sub_cat: {kit: [entries]}}
            for sub_cat, kits in kits_or_subcats.items():
                n_sub = _count_entries(kits)
                lines.append(f"### {sub_cat} ({n_sub} docs)\n")
                for kit, entries in kits.items():
                    lines.append(f"#### {kit}\n")
                    for e in entries:
                        lines.append(f"- [{e['name']}]({e['path']})")
                    lines.append("")
        else:
            # kits_or_subcats: {kit: {api_type: [entries]}}
            for kit, api_types in kits_or_subcats.items():
                n_kit = _count_entries(api_types)
                lines.append(f"### {kit} ({n_kit} docs)\n")
                for api_type, entries in api_types.items():
                    lines.append(f"#### {api_type}\n")
                    for e in entries:
                        lines.append(f"- [{e['name']}]({e['path']})")
                    lines.append("")

    return "\n".join(lines)


def build_category_markdown(cat, kits_or_subcats):
    """Build the markdown body for a single category (no global TOC, no header)."""
    lines = []
    lines.append(f"## {cat}\n")

    if cat == SYSTEM_CATEGORY:
        for sub_cat, kits in kits_or_subcats.items():
            n_sub = _count_entries(kits)
            lines.append(f"### {sub_cat} ({n_sub} docs)\n")
            for kit, entries in kits.items():
                lines.append(f"#### {kit}\n")
                for e in entries:
                    lines.append(f"- [{e['name']}]({e['path']})")
                lines.append("")
    else:
        for kit, api_types in kits_or_subcats.items():
            n_kit = _count_entries(api_types)
            lines.append(f"### {kit} ({n_kit} docs)\n")
            for api_type, entries in api_types.items():
                lines.append(f"#### {api_type}\n")
                for e in entries:
                    lines.append(f"- [{e['name']}]({e['path']})")
                lines.append("")

    return "\n".join(lines)


def build_toc_markdown(categories):
    """Build the compact master TOC (INDEX_TOC.md)."""
    lines = []
    lines.append("# HarmonyOS API Reference — Master TOC\n")

    total = sum(_count_entries(v) for v in categories.values())
    lines.append(f"Total API docs: **{total}** across {len(categories)} categories.\n")
    lines.append("> **Usage**: Scan this file to find which category an API belongs to,")
    lines.append("> then load the corresponding category index file for exact file paths.\n")
    lines.append("---\n")

    lines.append("## Category → Index File Mapping\n")
    lines.append("| 分类 | 文档数 | 索引文件 |")
    lines.append("|------|--------|----------|")
    for cat, data in categories.items():
        n = _count_entries(data)
        if cat == APP_FRAMEWORK_CATEGORY:
            n_kits = len(data)  # actual kit count from filesystem
            lines.append(
                f"| {cat} | {n} | "
                f"`INDEX_应用框架_TOC.md` → `INDEX_应用框架_{{Kit}}.md`"
                f"（{n_kits}个Kit分别索引） |"
            )
        else:
            lines.append(f"| {cat} | {n} | `INDEX_{cat}.md` |")
    lines.append("")
    lines.append("---\n")

    for cat, kits_or_subcats in categories.items():
        n = _count_entries(kits_or_subcats)
        if cat == APP_FRAMEWORK_CATEGORY:
            lines.append(
                f"## {cat}（{n} docs） → "
                f"先读 `INDEX_应用框架_TOC.md` 确定 Kit，再读对应 Kit 索引\n"
            )
            lines.append("| Kit | 文档数 | 索引文件 |")
            lines.append("|-----|--------|----------|")
            # Sort kits by doc count desc
            kit_rows = [
                (kit, _count_entries(api_types))
                for kit, api_types in kits_or_subcats.items()
            ]
            kit_rows.sort(key=lambda x: x[1], reverse=True)
            for kit, n_kit in kit_rows:
                suffix = _kit_suffix(kit)
                lines.append(f"| {kit} | {n_kit} | `INDEX_应用框架_{suffix}.md` |")
            lines.append("")
        elif cat == SYSTEM_CATEGORY:
            lines.append(f"## {cat}（{n} docs） → `INDEX_{cat}.md`\n")
            for sub_cat in kits_or_subcats:
                lines.append(f"- {sub_cat}")
            lines.append("")
        else:
            lines.append(f"## {cat}（{n} docs） → `INDEX_{cat}.md`\n")
            for kit in kits_or_subcats:
                lines.append(f"- {kit}")
            lines.append("")

    return "\n".join(lines)


def build_app_framework_kit_toc_markdown(kits_or_subcats):
    """Build the second-level TOC for 应用框架 (INDEX_应用框架_TOC.md).

    Lists all 14 Kits with doc counts, index file names, keyword descriptions,
    and quick-routing rules — so the agent can pick the right Kit file without
    scanning the full 681-entry INDEX_应用框架.md.
    """
    # Sort kits by doc count desc
    kit_rows = [
        (kit, _count_entries(api_types))
        for kit, api_types in kits_or_subcats.items()
    ]
    kit_rows.sort(key=lambda x: x[1], reverse=True)

    total = sum(n for _, n in kit_rows)
    n_kits = len(kit_rows)

    lines = []
    lines.append("# 应用框架 Kit 索引 (二级 TOC)\n")
    lines.append(f"共 {total} 份文档，{n_kits} 个 Kit。\n")
    lines.append(
        "> **用法**：先读本文件确定 Kit，再加载对应的 "
        "`INDEX_应用框架_{Kit}.md`，获取精确文件路径。\n"
    )
    lines.append("---\n")
    lines.append("## Kit → 索引文件映射\n")
    lines.append("| Kit | 文档数 | 关键词/范围 | 索引文件 |")
    lines.append("|-----|--------|------------|----------|")
    for kit, n_kit in kit_rows:
        suffix = _kit_suffix(kit)
        desc   = APP_FRAMEWORK_KIT_DESC.get(kit, "")
        lines.append(f"| {kit} | {n_kit} | {desc} | `INDEX_应用框架_{suffix}.md` |")
    lines.append("")
    lines.append("---\n")
    lines.append("## 快速路由规则\n")
    lines.append("遇到以下关键词时，可直接跳过本 TOC 加载对应索引：\n")
    lines.append("| 关键词 / API名称 | 直接加载 |")
    lines.append("|-----------------|----------|")
    # Second element is Kit display name (not suffix), resolved via _kit_suffix()
    # to stay consistent with file generation. Only the keyword↔Kit mapping is
    # hard-coded here (semantic content; cannot be auto-derived).
    routing = [
        (
            "`@Component`、`@Builder`、`@State`、`Text`、`Button`、`List`、`Grid`、"
            "`Navigation`、`Column`、`Row`、`Stack`、`Flex`、`animateTo`、`Tabs`、"
            "`Swiper`、`Image`、`Dialog`、窗口、屏幕、手势",
            "ArkUI（方舟UI框架）",
        ),
        (
            "`UIAbility`、`Want`、`AbilityStage`、`startAbility`、`Context`、"
            "`ExtensionAbility`、`bundleManager`",
            "Ability Kit（程序框架服务）",
        ),
        ("Web组件、`WebviewController`、`WebCookieManager`、`webview`", "ArkWeb（方舟Web）"),
        (
            "`relationalStore`、`preferences`、`distributedKVStore`、"
            "`dataShare`、`unifiedDataChannel`",
            "ArkData（方舟数据管理）",
        ),
        ("`taskpool`、`worker`、`collections`、`util`、`@arkts`", "ArkTS（方舟编程语言）"),
        ("`i18n`、`intl`、`resourceManager`、国际化、本地化", "Localization Kit（本地化开发服务）"),
        ("`FormExtensionAbility`、卡片", "Form Kit（卡片开发服务）"),
        ("`inputMethod`、输入法", "IME Kit（输入法开发服务）"),
        ("`backgroundTaskManager`、`workScheduler`、后台任务", "Background Tasks Kit（后台任务开发服务）"),
        ("`file.fs`、`file.picker`、文件读写", "Core File Kit（文件基础服务）"),
        ("`HdsNavigation`、`HdsTabs`、`symbolRegister`、HDS", "UI Design Kit（UI设计套件）"),
        ("RAG、`localChatModel`、`knowledgeProcessor`", "Data Augmentation Kit（数据增强服务）"),
        ("`accessibility`、辅助功能", "Accessibility Kit（无障碍服务）"),
        ("`@ohos.rpc`、IPC、RPC", "IPC Kit（进程间通信服务）"),
    ]
    for keyword, kit_name in routing:
        suffix = _kit_suffix(kit_name)
        lines.append(f"| {keyword} | `INDEX_应用框架_{suffix}.md` |")
    lines.append("")

    return "\n".join(lines)


def build_app_framework_kit_markdown(kit, api_types):
    """Build the index markdown for a single 应用框架 Kit.

    Output file: INDEX_应用框架_{suffix}.md
    Structure mirrors build_category_markdown but scoped to one Kit.
    """
    n_kit = _count_entries(api_types)
    lines = []
    lines.append(f"## 应用框架 / {kit}\n")
    lines.append(f"### {kit} ({n_kit} docs)\n")
    for api_type, entries in api_types.items():
        lines.append(f"#### {api_type}\n")
        for e in entries:
            lines.append(f"- [{e['name']}]({e['path']})")
        lines.append("")
    return "\n".join(lines)


def main():
    categories = collect_entries()

    # Write INDEX.md (full index, kept as fallback)
    md = build_markdown(categories)
    with open(OUTPUT_MD, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"Written {OUTPUT_MD}")

    # Write INDEX_TOC.md
    toc_md = build_toc_markdown(categories)
    toc_path = BASE_DIR / "INDEX_TOC.md"
    with open(toc_path, "w", encoding="utf-8") as f:
        f.write(toc_md)
    print(f"Written {toc_path}")

    # Write per-category index files: INDEX_{cat}.md
    for cat, kits_or_subcats in categories.items():
        cat_md = build_category_markdown(cat, kits_or_subcats)
        cat_path = BASE_DIR / f"INDEX_{cat}.md"
        with open(cat_path, "w", encoding="utf-8") as f:
            f.write(cat_md)
        n = _count_entries(kits_or_subcats)
        print(f"Written {cat_path}  ({n} docs)")

    # Write 应用框架 second-level TOC: INDEX_应用框架_TOC.md
    app_kits = categories.get(APP_FRAMEWORK_CATEGORY, {})
    if app_kits:
        kit_toc_md = build_app_framework_kit_toc_markdown(app_kits)
        kit_toc_path = BASE_DIR / "INDEX_应用框架_TOC.md"
        with open(kit_toc_path, "w", encoding="utf-8") as f:
            f.write(kit_toc_md)
        print(f"Written {kit_toc_path}  ({len(app_kits)} Kits)")

        # Write per-Kit index files: INDEX_应用框架_{suffix}.md
        for kit, api_types in app_kits.items():
            suffix = _kit_suffix(kit)
            if kit not in APP_FRAMEWORK_KIT_SUFFIX:
                print(f"INFO: auto-derived suffix for new Kit '{kit}' → '{suffix}'")
            kit_md = build_app_framework_kit_markdown(kit, api_types)
            kit_path = BASE_DIR / f"INDEX_应用框架_{suffix}.md"
            with open(kit_path, "w", encoding="utf-8") as f:
                f.write(kit_md)
            n_kit = _count_entries(api_types)
            print(f"Written {kit_path}  ({n_kit} docs)")


if __name__ == "__main__":
    main()
