"""
deterministic_extractor.py — 确定性功能点提取脚本

从 Android 源码中机械提取所有可确定性识别的功能点：
1. Menu XML 中每个 <item> → 一条 menu_xml/context_menu/fab 条目
2. Preference XML 中每个 Preference → 一条 preference 条目
3. ListPreference 的 entries 数组每个 <item> → 一条 enum_options 条目

不依赖 LLM agent，100% 确定性，不会漏文件。

用法：
    python deterministic_extractor.py <functional_registry.json> <project_root> <strings_catalog.json>

输出：
    更新 functional_registry.json（追加缺失的确定性条目，不删除已有条目）
"""

import json
import os
import re
import sys
import glob


# ============================================================
# 1. String Resolution
# ============================================================

def load_strings_catalog(catalog_path):
    """Load strings catalog into a key→value lookup dict."""
    with open(catalog_path, "r", encoding="utf-8") as f:
        catalog = json.load(f)
    lookup = {}
    if isinstance(catalog, dict):
        # Handle nested format: {"strings": {...}, "string_arrays": {...}, ...}
        if "strings" in catalog and isinstance(catalog["strings"], dict):
            lookup = catalog["strings"]
        # Handle flat dict with "entries" key
        elif "entries" in catalog:
            entries = catalog["entries"]
            if isinstance(entries, dict):
                lookup = entries
            elif isinstance(entries, list):
                for item in entries:
                    key = item.get("key", item.get("name", ""))
                    val = item.get("value", item.get("text", ""))
                    if key:
                        lookup[key] = val
        # Handle flat dict where keys are string names directly
        else:
            lookup = catalog
    elif isinstance(catalog, list):
        for item in catalog:
            key = item.get("key", item.get("name", ""))
            val = item.get("value", item.get("text", ""))
            if key:
                lookup[key] = val
    return lookup


def resolve_string(ref, lookup):
    """Resolve @string/xxx to its localized value. Returns key if not found."""
    if not ref:
        return ""
    key = ref.replace("@string/", "").replace("@android:string/", "")
    return lookup.get(key, key)


# ============================================================
# 2. File Discovery
# ============================================================

def find_res_dirs(project_root):
    """Find all res/ directories in the project."""
    result = []
    for root, dirs, files in os.walk(project_root):
        if os.path.basename(root) == "res":
            result.append(root)
    return result


def find_menu_xml_files(project_root):
    """Find all menu XML files under res/menu/."""
    result = []
    for res_dir in find_res_dirs(project_root):
        for entry in sorted(os.listdir(res_dir)):
            full = os.path.join(res_dir, entry)
            if os.path.isdir(full) and (entry == "menu" or entry.startswith("menu-")):
                for fname in sorted(os.listdir(full)):
                    if fname.endswith(".xml"):
                        result.append(os.path.join(full, fname))
    return result


def find_preference_xml_files(project_root):
    """Find all preference XML files under res/xml/."""
    result = []
    for res_dir in find_res_dirs(project_root):
        for entry in sorted(os.listdir(res_dir)):
            full = os.path.join(res_dir, entry)
            if os.path.isdir(full) and (entry == "xml" or entry.startswith("xml-")):
                for fname in sorted(os.listdir(full)):
                    if fname.startswith("preferences") and fname.endswith(".xml"):
                        result.append(os.path.join(full, fname))
    return result


def find_arrays_xml_files(project_root):
    """Find default values/arrays.xml files (not localized)."""
    result = []
    for res_dir in find_res_dirs(project_root):
        af = os.path.join(res_dir, "values", "arrays.xml")
        if os.path.isfile(af):
            result.append(af)
    return result


def find_java_kt_files(project_root):
    """Find all .java and .kt source files."""
    result = []
    for root, dirs, files in os.walk(project_root):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "build" and d != "generated"]
        for f in files:
            if f.endswith(".java") or f.endswith(".kt"):
                result.append(os.path.join(root, f))
    return result


# ============================================================
# 3. XML Parsing
# ============================================================

def parse_menu_items(filepath):
    """Parse all <item> elements from a menu XML file."""
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    items = []
    for m in re.finditer(r"<item\b([^>]*?)(?:/>|>.*?</item>)", content, re.DOTALL):
        attrs = m.group(1)
        item_id = ""
        im = re.search(r'android:id="@\+id/(\w+)"', attrs)
        if im:
            item_id = im.group(1)
        title = ""
        tm = re.search(r'android:title="([^"]*)"', attrs)
        if tm:
            title = tm.group(1)
        show_as_action = ""
        sm = re.search(r'android:showAsAction="([^"]*)"', attrs)
        if sm:
            show_as_action = sm.group(1)
        visible = ""
        vm = re.search(r'android:visible="([^"]*)"', attrs)
        if vm:
            visible = vm.group(1)
        items.append({
            "id": item_id,
            "title": title,
            "showAsAction": show_as_action,
            "visible": visible,
        })
    return items


PREF_TYPES = [
    "SwitchPreference", "SwitchPreferenceCompat", "CheckBoxPreference",
    "ListPreference", "EditTextPreference", "SeekBarPreference",
    "MultiSelectListPreference", "Preference",
]

# Also match custom preference classes (e.g., MaterialListPreference)
PREF_SUFFIXES = [
    "SwitchPreference", "SwitchPreferenceCompat", "CheckBoxPreference",
    "ListPreference", "EditTextPreference", "SeekBarPreference",
    "MultiSelectListPreference", "Preference",
]

def parse_preference_items(filepath):
    """Parse Preference items from a preference XML file."""
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    items = []

    # Build regex pattern to match both standard and custom preference types
    # Standard: <ListPreference .../>
    # Custom: <com.example.MaterialListPreference .../>
    suffix_pattern = "|".join(PREF_SUFFIXES)
    tag_pattern = rf"<([\w.]+(?:{suffix_pattern}))\b([^>]*?)(?:/>|>.*?</\1>)"

    for m in re.finditer(tag_pattern, content, re.DOTALL):
        tag_name = m.group(1)
        attrs = m.group(2)

        # Determine preference type from tag name
        pref_type = "Preference"
        for suffix in PREF_SUFFIXES:
            if tag_name.endswith(suffix):
                pref_type = suffix
                break

        key = ""
        km = re.search(r'android:key="([^"]*)"', attrs)
        if km:
            key = km.group(1)
        title = ""
        tm = re.search(r'android:title="([^"]*)"', attrs)
        if tm:
            title = tm.group(1)
        entries_ref = ""
        em = re.search(r'android:entries="@array/(\w+)"', attrs)
        if em:
            entries_ref = em.group(1)
        entry_values_ref = ""
        evm = re.search(r'android:entryValues="@array/(\w+)"', attrs)
        if evm:
            entry_values_ref = evm.group(1)
        items.append({
            "type": pref_type,
            "key": key,
            "title": title,
            "entries_ref": entries_ref,
            "entryValues_ref": entry_values_ref,
        })
    return items


def parse_array_entries(filepath, array_name):
    """Parse <item> elements from a named string-array."""
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    pattern = rf'<string-array name="{array_name}">(.*?)</string-array>'
    m = re.search(pattern, content, re.DOTALL)
    if m:
        return re.findall(r"<item>(.*?)</item>", m.group(1))
    return []


# ============================================================
# 4. Fragment→Path Mapping (auto-detect via grep)
# ============================================================

def find_java_kt_files(project_root):
    """Find all .java and .kt source files."""
    result = []
    for root, dirs, files in os.walk(project_root):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "build" and d != "generated"]
        for f in files:
            if f.endswith(".java") or f.endswith(".kt"):
                result.append(os.path.join(root, f))
    return result


def build_menu_to_fragment_map(project_root):
    """Search Java/Kt files to find which Fragment/Activity inflates each menu."""
    java_files = find_java_kt_files(project_root)
    menu_map = {}  # menu_name -> [(fragment_class, filepath)]

    for jf in java_files:
        try:
            with open(jf, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
        except (OSError, IOError):
            continue
        class_name = os.path.splitext(os.path.basename(jf))[0]
        # Find R.menu.xxx references
        for m in re.finditer(r"R\.menu\.(\w+)", content):
            menu_name = m.group(1)
            if menu_name not in menu_map:
                menu_map[menu_name] = set()
            menu_map[menu_name].add(class_name)

    return menu_map


def classify_fragment(fragment_name, project_root):
    """Classify a Fragment name into a domain path segment."""
    name_lower = fragment_name.lower()

    # Bottom nav tabs
    if "queue" in name_lower and "sort" not in name_lower:
        return "Queue"
    if "inbox" in name_lower:
        return "Inbox"
    if "home" in name_lower:
        return "Home"
    if "episode" in name_lower and "list" not in name_lower:
        return "Home > Episodes"
    if "episodeslist" in name_lower or "episodes" in name_lower:
        return "Home > Episodes"

    # More overflow items
    if "download" in name_lower and "log" not in name_lower:
        return "More > Downloads"
    if "downloadlog" in name_lower or "download_log" in name_lower:
        return "More > Downloads"
    if "playback" in name_lower and "history" in name_lower:
        return "More > Playback history"
    if "subscription" in name_lower:
        return "More > Subscriptions"
    if "feed" in name_lower and "item" not in name_lower and "list" not in name_lower:
        return "More > Subscriptions > Podcast detail"
    if "feeditem" in name_lower or "feedlist" in name_lower:
        return "More > Subscriptions > Podcast detail"
    if "statistic" in name_lower:
        return "More > Statistics"

    # Player
    if "player" in name_lower or "audio" in name_lower or "media" in name_lower:
        return "Player"
    if "transcript" in name_lower:
        return "Player"

    # Settings
    if "setting" in name_lower or "preference" in name_lower:
        return "More > Settings"

    # Search
    if "search" in name_lower:
        return "Home"

    # Navigation drawer
    if "nav" in name_lower or "drawer" in name_lower:
        return "More > Subscriptions"

    # OPML / import
    if "opml" in name_lower or "import" in name_lower:
        return "More > Settings > Import/Export"

    # Cast
    if "cast" in name_lower:
        return "Player"

    return "Home"  # Default


def get_parent_path_for_menu(menu_filename, menu_frag_map, project_root):
    """Determine feature_path for a menu file."""
    fname = os.path.splitext(os.path.basename(menu_filename))[0]

    # Hardcoded overrides for known menu files
    overrides = {
        "home": "Home",
        "queue": "Queue",
        "queue_context": "Queue",
        "inbox": "Inbox",
        "episodes": "Home > Episodes",
        "episodes_apply_action_speeddial": "Home > Episodes",
        "feedlist": "More > Subscriptions > Podcast detail",
        "feeditem_options": "More > Subscriptions > Podcast detail",
        "feeditemlist_context": "Home > Episodes",
        "feedinfo": "More > Subscriptions > Podcast detail",
        "subscriptions": "More > Subscriptions",
        "downloads_completed": "More > Downloads",
        "download_log": "More > Downloads",
        "playback_history": "More > Playback history",
        "mediaplayer": "Player",
        "transcript": "Player",
        "search": "Home",
        "multi_select_options": "Home > Episodes",
        "nav_feed_context": "More > Subscriptions",
        "nav_feed_action_speeddial": "More > Subscriptions",
        "nav_folder_context": "More > Subscriptions",
        "opml_selection_options": "More > Settings > Import/Export",
        "cast_button": "Player",
        "countries_menu": "More > Settings > Discovery",
        "statistics": "More > Statistics",
        "bug_report_options": "More > Settings > Project",
        "online_search": "More > Subscriptions",
    }

    if fname in overrides:
        return overrides[fname]

    # Auto-detect via Fragment mapping
    fragments = menu_frag_map.get(fname, set())
    if fragments:
        # Use the first matching fragment's classification
        for frag in sorted(fragments):
            path = classify_fragment(frag, project_root)
            return path

    return "Home"


def get_parent_path_for_pref(pref_filename):
    """Determine feature_path for a preference file."""
    fname = pref_filename.lower()

    if "feed_settings" in fname:
        return "More > Subscriptions > Podcast detail > Podcast settings"
    if "playback" in fname:
        return "More > Settings > Playback"
    if "autodownload" in fname or "auto_deletion" in fname:
        return "More > Settings > Downloads"
    if "download" in fname:
        return "More > Settings > Downloads"
    if "user_interface" in fname or "swipe" in fname:
        return "More > Settings > User interface"
    if "notification" in fname:
        return "More > Settings > Notifications"
    if "import_export" in fname:
        return "More > Settings > Import/Export"
    if "synchronization" in fname or "sync" in fname:
        return "More > Settings > Synchronization"
    if "about" in fname:
        return "More > Settings > Project"

    # preferences.xml is the main settings entry
    if fname == "preferences.xml":
        return "More > Settings"

    return "More > Settings"


def determine_menu_section(menu_filename):
    """Determine source_section from filename pattern."""
    fname = menu_filename.lower()
    if "context" in fname:
        return "context_menu"
    if "speeddial" in fname:
        return "fab"
    return "menu_xml"


# ============================================================
# 5. Dialog Button Extraction
# ============================================================

def extract_dialog_buttons(project_root, strings_catalog):
    """
    Extract all Dialog button entries from source code.

    Scans for setPositiveButton, setNegativeButton, setNeutralButton calls
    and extracts the button text as the feature name.
    """
    java_kt_files = find_java_kt_files(project_root)
    entries = []

    for file_path in java_kt_files:
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
        except Exception:
            continue

        # Find all setXxxButton calls
        # Pattern: setPositiveButton(R.string.xxx, ...) or setNegativeButton("Text", ...)
        button_pattern = r'set(?:Positive|Negative|Neutral)Button\s*\(\s*(R\.string\.\w+|"([^"\\]*(?:\\.[^"\\]*)*)"|android\.R\.string\.\w+|[A-Z_]+)\s*,'

        for match in re.finditer(button_pattern, content):
            button_text_raw = match.group(1)

            # Resolve string resource
            if button_text_raw.startswith('R.string.'):
                string_key = button_text_raw[9:]  # Remove 'R.string.'
                button_text = strings_catalog.get(string_key, string_key)
            elif button_text_raw.startswith('android.R.string.'):
                # Android system strings
                string_key = button_text_raw[17:]  # Remove 'android.R.string.'
                button_text = strings_catalog.get(string_key, string_key)
            elif button_text_raw.startswith('"') and button_text_raw.endswith('"'):
                # Hardcoded string
                button_text = button_text_raw[1:-1]  # Remove quotes
            else:
                # Constant or variable, use as-is
                button_text = button_text_raw

            # Get relative file path
            rel_path = os.path.relpath(file_path, project_root)

            entry = {
                "name": button_text,
                "depth": 4,  # Dialog buttons are typically L4
                "feature_path": "Home",  # Default, will be refined later
                "source_file": rel_path,
                "source_section": "dialog",
                "raw_identifier": f"dialog_button:{button_text_raw}",
            }
            entries.append(entry)

    return entries


# ============================================================
# 6. Programmatic Menu Extraction
# ============================================================

def extract_programmatic_menus(project_root, strings_catalog):
    """
    Extract all programmatic menu items from onCreateOptionsMenu methods.

    Scans for menu.add() calls and extracts the item title as the feature name.
    """
    java_kt_files = find_java_kt_files(project_root)
    entries = []

    for file_path in java_kt_files:
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
        except Exception:
            continue

        # Check if this file has onCreateOptionsMenu
        if 'onCreateOptionsMenu' not in content:
            continue

        # Find all menu.add() calls
        # Pattern: menu.add(groupId, itemId, order, R.string.xxx) or menu.add(R.string.xxx)
        # Also handle: menu.add("Text")
        menu_add_pattern = r'menu\.add\s*\([^)]*?(R\.string\.\w+|"([^"\\]*(?:\\.[^"\\]*)*)"[^)]*?)\)'

        for match in re.finditer(menu_add_pattern, content):
            title_raw = match.group(1)

            # Skip if it's a groupId or itemId (numeric)
            if title_raw.isdigit():
                continue

            # Resolve string resource
            if title_raw.startswith('R.string.'):
                string_key = title_raw[9:]  # Remove 'R.string.'
                title = strings_catalog.get(string_key, string_key)
            elif title_raw.startswith('"') and title_raw.endswith('"'):
                # Hardcoded string
                title = title_raw[1:-1]  # Remove quotes
            else:
                # Constant or variable, use as-is
                title = title_raw

            # Get relative file path
            rel_path = os.path.relpath(file_path, project_root)

            entry = {
                "name": title,
                "depth": 3,  # Menu items are typically L3
                "feature_path": "Home",  # Default, will be refined later
                "source_file": rel_path,
                "source_section": "menu_xml",
                "raw_identifier": f"programmatic_menu:{title_raw}",
            }
            entries.append(entry)

    return entries


# ============================================================
# 7. Main Extraction
# ============================================================

def extract(registry_path, project_root, catalog_path):
    """Main function: extract deterministic entries and merge into registry."""
    # Load existing registry
    with open(registry_path, "r", encoding="utf-8") as f:
        registry = json.load(f)
    entries = registry.get("entries", []) if isinstance(registry, dict) else registry

    # Load strings catalog
    strings = load_strings_catalog(catalog_path)

    # Build Fragment→menu mapping
    menu_frag_map = build_menu_to_fragment_map(project_root)

    # Build dedup sets from existing entries
    existing_menu = {}   # filename -> set of resolved names
    existing_pref = {}   # filename -> set of resolved names
    existing_enum = set()  # (array_name, resolved_name) pairs

    for e in entries:
        section = e.get("source_section", "")
        name = e.get("name", "")
        sf = e.get("source_file", "")
        raw = e.get("raw_identifier", "")

        if section in ("menu_xml", "context_menu", "fab"):
            existing_menu.setdefault(sf, set()).add(name)

        if section == "preference":
            existing_pref.setdefault(sf, set()).add(name)

        if section == "enum_options":
            m = re.match(r"(\w+)\[", raw)
            if m:
                existing_enum.add((m.group(1), name))

    new_entries = []
    stats = {"menu": 0, "preference": 0, "enum": 0}

    # === A: Menu XML items ===
    menu_files = find_menu_xml_files(project_root)
    for mf in menu_files:
        basename = os.path.basename(mf)
        items = parse_menu_items(mf)
        already = existing_menu.get(basename, set())
        parent_path = get_parent_path_for_menu(basename, menu_frag_map, project_root)
        parent_depth = len([p.strip() for p in parent_path.split(">") if p.strip()])
        section = determine_menu_section(basename)

        for item in items:
            title_resolved = resolve_string(item["title"], strings)
            if not title_resolved:
                title_resolved = item["id"] if item["id"] else item["title"].replace("@string/", "")
            if not title_resolved:
                continue

            if title_resolved in already:
                continue

            entry = {
                "name": title_resolved,
                "depth": parent_depth + 1,
                "feature_path": parent_path,
                "source_file": basename,
                "source_section": section,
                "raw_identifier": f"{item['id'] or item['title']} (menu item in {basename})",
            }
            new_entries.append(entry)
            already.add(title_resolved)
            stats["menu"] += 1

    # === B: Preference XML items ===
    pref_files = find_preference_xml_files(project_root)
    for pf in pref_files:
        basename = os.path.basename(pf)
        items = parse_preference_items(pf)
        already = existing_pref.get(basename, set())
        parent_path = get_parent_path_for_pref(basename)
        parent_depth = len([p.strip() for p in parent_path.split(">") if p.strip()])

        for item in items:
            title_resolved = resolve_string(item["title"], strings)
            if not title_resolved:
                title_resolved = item["key"] if item["key"] else item["title"].replace("@string/", "")
            if not title_resolved:
                continue

            if title_resolved in already:
                continue

            entry = {
                "name": title_resolved,
                "depth": parent_depth + 1,
                "feature_path": parent_path,
                "source_file": basename,
                "source_section": "preference",
                "raw_identifier": f"{item['type']} key={item['key']}",
            }
            new_entries.append(entry)
            already.add(title_resolved)
            stats["preference"] += 1

    # === C: ListPreference enum values ===
    arrays_files = find_arrays_xml_files(project_root)
    if not arrays_files:
        print("Warning: No arrays.xml found, skipping enum extraction")
    else:
        print(f"Found {len(arrays_files)} arrays.xml files")

        # Build a map of array_name -> entries from ALL arrays.xml files
        all_arrays = {}
        for af in arrays_files:
            with open(af, "r", encoding="utf-8") as f:
                content = f.read()
            # Find all string-array definitions
            for m in re.finditer(r'<string-array name="(\w+)">(.*?)</string-array>', content, re.DOTALL):
                arr_name = m.group(1)
                if arr_name not in all_arrays:  # First definition wins
                    entries_text = m.group(2)
                    all_arrays[arr_name] = re.findall(r"<item>(.*?)</item>", entries_text)

        for pf in pref_files:
            items = parse_preference_items(pf)
            pref_parent = get_parent_path_for_pref(os.path.basename(pf))

            for item in items:
                if not item["entries_ref"]:
                    continue
                arr_name = item["entries_ref"]
                pref_title = resolve_string(item["title"], strings)
                if not pref_title:
                    pref_title = item["key"] or arr_name

                array_entries = all_arrays.get(arr_name, [])
                if not array_entries:
                    continue

                for entry_text in array_entries:
                    resolved = resolve_string(entry_text, strings)
                    if not resolved:
                        resolved = entry_text

                    pair_key = (arr_name, resolved)
                    if pair_key in existing_enum:
                        continue

                    enum_parent = f"{pref_parent} > {pref_title}"
                    enum_depth = len([p.strip() for p in enum_parent.split(">") if p.strip()])

                    entry = {
                        "name": resolved,
                        "depth": enum_depth + 1,
                        "feature_path": enum_parent,
                        "source_file": "arrays.xml",
                        "source_section": "enum_options",
                        "raw_identifier": f"{arr_name}[{entry_text}]",
                    }
                    new_entries.append(entry)
                    existing_enum.add(pair_key)
                    stats["enum"] += 1

    # Write updated registry (add menu/pref/enum first)
    total_new = sum(stats.values())
    if total_new > 0:
        entries.extend(new_entries)

    # === D: Dialog buttons ===
    dialog_entries = extract_dialog_buttons(project_root, strings)
    dialog_added = 0
    for entry in dialog_entries:
        # Check if already exists (by name + source_file + source_section)
        exists = False
        for existing in entries:
            if (existing.get("name") == entry["name"] and
                existing.get("source_file") == entry["source_file"] and
                existing.get("source_section") == "dialog"):
                exists = True
                break
        if not exists:
            entries.append(entry)
            dialog_added += 1

    # === E: Programmatic menus ===
    prog_menu_entries = extract_programmatic_menus(project_root, strings)
    prog_menu_added = 0
    for entry in prog_menu_entries:
        # Check if already exists (by name + source_file + raw_identifier)
        exists = False
        for existing in entries:
            if (existing.get("name") == entry["name"] and
                existing.get("source_file") == entry["source_file"] and
                existing.get("raw_identifier", "").startswith("programmatic_menu:")):
                exists = True
                break
        if not exists:
            entries.append(entry)
            prog_menu_added += 1

    # Write final registry (includes all entries)
    if total_new > 0 or dialog_added > 0 or prog_menu_added > 0:
        if isinstance(registry, dict):
            registry["entries"] = entries
            with open(registry_path, "w", encoding="utf-8") as f:
                json.dump(registry, f, indent=2, ensure_ascii=False)
        else:
            with open(registry_path, "w", encoding="utf-8") as f:
                json.dump(entries, f, indent=2, ensure_ascii=False)

    grand_total = total_new + dialog_added + prog_menu_added
    print(f"Deterministic extraction complete")
    print(f"  Menu items added:       {stats['menu']}")
    print(f"  Preference items added: {stats['preference']}")
    print(f"  Enum options added:     {stats['enum']}")
    print(f"  Dialog buttons added:   {dialog_added}")
    print(f"  Programmatic menus:     {prog_menu_added}")
    print(f"  Total added:            {grand_total}")
    print(f"  Registry now has:       {len(entries)} entries")

    stats["dialog"] = dialog_added
    stats["programmatic_menu"] = prog_menu_added
    return stats


def main():
    if len(sys.argv) < 4:
        print("Usage: python deterministic_extractor.py <functional_registry.json> <project_root> <strings_catalog.json>")
        sys.exit(1)
    extract(sys.argv[1], sys.argv[2], sys.argv[3])


if __name__ == "__main__":
    main()
