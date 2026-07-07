"""
source_index_generator.py - Scan Android app source code directory and generate
a structured index file (source_index.json) that helps agents navigate the
large source tree efficiently.

This is a pure mechanical operation with zero decision-making.

Usage:
    python source_index_generator.py <android_source_dir> <output_dir>

Output:
    <output_dir>/source_index.json

The index includes:
    - module_list: list of Gradle modules extracted from settings.gradle
    - key_files: dict of module -> list of important file paths
    - menu_xml_paths: all menu XML file paths
    - preference_xml_paths: all preference/settings XML file paths
    - layout_xml_paths: all layout XML file paths
    - enum_class_paths: Java/Kotlin files containing enum definitions
    - event_class_paths: Java/Kotlin files in event-related packages
    - strings_xml_paths: all strings.xml file paths
    - manifest_paths: all AndroidManifest.xml file paths
    - file_counts: dict of module -> {java: N, kt: N, xml: N}
"""

import json
import os
import re
import sys


def parse_settings_gradle(source_dir):
    """Extract module list from settings.gradle or settings.gradle.kts.

    Parses include ':module' and include ':module:sub' lines,
    converting Gradle module notation to filesystem directory paths.
    Supports both Groovy DSL (.gradle) and Kotlin DSL (.gradle.kts).

    Returns:
        list of dicts: [{gradle_name: ':app', fs_path: 'app'}, ...]
    """
    # Try both Groovy and Kotlin DSL variants
    settings_path = None
    for candidate in ("settings.gradle.kts", "settings.gradle"):
        full_candidate = os.path.join(source_dir, candidate)
        if os.path.isfile(full_candidate):
            settings_path = full_candidate
            break

    if not settings_path:
        print(f"Warning: settings.gradle/settings.gradle.kts not found at {source_dir}")
        return []

    modules = []
    with open(settings_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            # Match Kotlin DSL: include(":app") or include(":net:discovery")
            match = re.match(r'^include\(\s*"([^"]+)"\s*\)', line)
            if match:
                gradle_name = match.group(1)
                fs_path = gradle_name.lstrip(":").replace(":", "/")
                modules.append({
                    "gradle_name": gradle_name,
                    "fs_path": fs_path
                })
                continue
            # Match Groovy DSL: include ':app' or include ":app"
            # Also handles comma-separated: include ':app', ':lib'
            match = re.match(r"^include\s+(.+)", line)
            if match:
                rest = match.group(1)
                # Extract all quoted module names (single or double quotes)
                quoted = re.findall(r"""['"]([^'"]+)['"]""", rest)
                for gradle_name in quoted:
                    fs_path = gradle_name.lstrip(":").replace(":", "/")
                    modules.append({
                        "gradle_name": gradle_name,
                        "fs_path": fs_path
                    })

    return modules


def find_android_manifests(source_dir):
    """Find all AndroidManifest.xml files in the source tree.

    Returns:
        list of relative file paths (relative to source_dir)
    """
    manifests = []
    for root, dirs, files in os.walk(source_dir):
        for fname in files:
            if fname == "AndroidManifest.xml":
                full_path = os.path.join(root, fname)
                rel_path = os.path.relpath(full_path, source_dir)
                manifests.append(rel_path)
    return sorted(manifests)


def find_menu_xml_files(source_dir):
    """Find all menu XML resource files.

    Menu XMLs are located in res/menu/ directories.

    Returns:
        list of relative file paths
    """
    menu_files = []
    for root, dirs, files in os.walk(source_dir):
        # Check if this directory is a "menu" resource directory
        # Pattern: res/menu/ or res/menu-*/ (for qualified configs)
        dirname = os.path.basename(root)
        if dirname == "menu" or dirname.startswith("menu-"):
            parent = os.path.basename(os.path.dirname(root))
            if parent == "res":
                for fname in files:
                    if fname.endswith(".xml"):
                        full_path = os.path.join(root, fname)
                        rel_path = os.path.relpath(full_path, source_dir)
                        menu_files.append(rel_path)
    return sorted(menu_files)


def find_preference_xml_files(source_dir):
    """Find all preference/settings XML resource files.

    Preference XMLs are located in res/xml/ directories and typically
    have names starting with 'preferences' or containing preference-related
    keywords.

    Returns:
        list of relative file paths
    """
    pref_files = []
    for root, dirs, files in os.walk(source_dir):
        dirname = os.path.basename(root)
        if dirname == "xml" or dirname.startswith("xml-"):
            parent = os.path.basename(os.path.dirname(root))
            if parent == "res":
                for fname in files:
                    if fname.endswith(".xml"):
                        # Include all XML files in res/xml/ as potential preferences
                        # (the agent will determine which are actually preferences)
                        full_path = os.path.join(root, fname)
                        rel_path = os.path.relpath(full_path, source_dir)
                        pref_files.append(rel_path)
    return sorted(pref_files)


def find_layout_xml_files(source_dir):
    """Find all layout XML resource files.

    Layout XMLs are located in res/layout/ directories.

    Returns:
        list of relative file paths
    """
    layout_files = []
    for root, dirs, files in os.walk(source_dir):
        dirname = os.path.basename(root)
        if dirname == "layout" or dirname.startswith("layout-"):
            parent = os.path.basename(os.path.dirname(root))
            if parent == "res":
                for fname in files:
                    if fname.endswith(".xml"):
                        full_path = os.path.join(root, fname)
                        rel_path = os.path.relpath(full_path, source_dir)
                        layout_files.append(rel_path)
    return sorted(layout_files)


def find_strings_xml_files(source_dir):
    """Find all strings.xml files in the source tree.

    Returns:
        list of relative file paths
    """
    strings_files = []
    for root, dirs, files in os.walk(source_dir):
        for fname in files:
            if fname == "strings.xml":
                # Verify it's in a values/ resource directory
                dirname = os.path.basename(root)
                if dirname == "values" or dirname.startswith("values-"):
                    parent = os.path.basename(os.path.dirname(root))
                    if parent == "res":
                        full_path = os.path.join(root, fname)
                        rel_path = os.path.relpath(full_path, source_dir)
                        strings_files.append(rel_path)
    return sorted(strings_files)


def find_enum_classes(source_dir):
    """Find Java/Kotlin files that contain enum definitions.

    Scans .java and .kt files for 'enum' keyword patterns.

    Returns:
        list of relative file paths
    """
    enum_files = []
    # Pattern for Java enum classes: "enum ClassName" or "public enum"
    java_enum_pattern = re.compile(r'\benum\s+\w+', re.IGNORECASE)
    # Pattern for Kotlin enum classes: "enum class ClassName"
    kotlin_enum_pattern = re.compile(r'enum\s+class\s+\w+')

    for root, dirs, files in os.walk(source_dir):
        # Skip hidden directories and build directories
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "build"]

        for fname in files:
            if not (fname.endswith(".java") or fname.endswith(".kt")):
                continue

            full_path = os.path.join(root, fname)
            rel_path = os.path.relpath(full_path, source_dir)

            try:
                with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()
            except (OSError, IOError):
                continue

            if fname.endswith(".kt"):
                if kotlin_enum_pattern.search(content):
                    enum_files.append(rel_path)
            else:
                if java_enum_pattern.search(content):
                    enum_files.append(rel_path)

    return sorted(enum_files)


def find_event_classes(source_dir):
    """Find Java/Kotlin event class files.

    Event classes are identified by:
    - Class name ending with 'Event'
    - Files in packages/directories named 'event' or 'events'
    - Files containing EventBus annotations (@Subscribe, @Event)

    Returns:
        list of relative file paths
    """
    event_files = []

    for root, dirs, files in os.walk(source_dir):
        # Skip hidden directories and build directories
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "build"]

        for fname in files:
            if not (fname.endswith(".java") or fname.endswith(".kt")):
                continue

            full_path = os.path.join(root, fname)
            rel_path = os.path.relpath(full_path, source_dir)

            # Check if the file path contains an 'event' or 'events' directory component
            path_parts = rel_path.replace("\\", "/").split("/")
            in_event_package = any(
                part in ("event", "events") for part in path_parts
            )

            # Check if the class name ends with 'Event'
            class_name = os.path.splitext(fname)[0]
            is_event_class = class_name.endswith("Event")

            if in_event_package or is_event_class:
                event_files.append(rel_path)

    return sorted(event_files)


def find_key_classes_per_module(source_dir, module_fs_path):
    """Find key Java/Kotlin classes in a specific module.

    Key classes are those that serve as entry points or define important
    navigation/configuration structures:
    - Activity classes (name ends with 'Activity')
    - Fragment classes (name ends with 'Fragment')
    - Service classes (name ends with 'Service')
    - Adapter classes (name ends with 'Adapter')
    - Navigation/BottomNavigation related classes

    Returns:
        list of relative file paths (relative to source_dir)
    """
    # General Android architecture patterns — not tied to any specific app
    key_suffixes = (
        "Activity", "Fragment", "Service", "Adapter", "ViewModel",
        "Application", "Navigation", "BottomNavigation",
        "NavHostFragment", "Preferences", "Settings",
        "Configurator", "Configuration", "Config",
        "Receiver", "Provider",
    )

    module_dir = os.path.join(source_dir, module_fs_path)
    if not os.path.isdir(module_dir):
        return []

    key_files = []

    for root, dirs, files in os.walk(module_dir):
        # Skip hidden directories and build directories
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "build"]

        for fname in files:
            if not (fname.endswith(".java") or fname.endswith(".kt")):
                continue

            class_name = os.path.splitext(fname)[0]

            # Check if class name ends with a key suffix
            is_key = False
            for suffix in key_suffixes:
                if class_name.endswith(suffix):
                    is_key = True
                    break

            # Also check if the filename contains navigation-related keywords
            if not is_key:
                nav_keywords = ("navigation", "nav", "drawer", "bottomnav")
                for kw in nav_keywords:
                    if kw in class_name.lower():
                        is_key = True
                        break

            if is_key:
                full_path = os.path.join(root, fname)
                rel_path = os.path.relpath(full_path, source_dir)
                key_files.append(rel_path)

    return sorted(key_files)


def count_files_per_type_per_module(source_dir, module_fs_path):
    """Count source files per type (java, kt, xml) in a module.

    Returns:
        dict: {"java": N, "kt": N, "xml": N}
    """
    module_dir = os.path.join(source_dir, module_fs_path)
    if not os.path.isdir(module_dir):
        return {"java": 0, "kt": 0, "xml": 0}

    counts = {"java": 0, "kt": 0, "xml": 0}

    for root, dirs, files in os.walk(module_dir):
        # Skip hidden directories and build directories
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "build"]

        for fname in files:
            if fname.endswith(".java"):
                counts["java"] += 1
            elif fname.endswith(".kt"):
                counts["kt"] += 1
            elif fname.endswith(".xml"):
                counts["xml"] += 1

    return counts


def build_key_files_dict(source_dir, modules):
    """Build the key_files dictionary mapping each module to its important files.

    For each module, collects:
    - Key classes (Activity/Fragment/Service/Adapter/Navigation)
    - AndroidManifest.xml files within the module
    - Menu XML files within the module
    - Preference XML files within the module

    Returns:
        dict: {module_gradle_name: [list of relative paths]}
    """
    key_files_dict = {}

    # Pre-compute full lists
    all_manifests = find_android_manifests(source_dir)
    all_menu_files = find_menu_xml_files(source_dir)
    all_pref_files = find_preference_xml_files(source_dir)

    for module in modules:
        gradle_name = module["gradle_name"]
        fs_path = module["fs_path"]

        module_key_files = []

        # Add key classes for this module
        module_key_files.extend(find_key_classes_per_module(source_dir, fs_path))

        # Add manifest files belonging to this module
        for mf in all_manifests:
            # A manifest belongs to a module if its path starts with the module's fs_path
            if mf.replace("\\", "/").startswith(fs_path + "/"):
                module_key_files.append(mf)

        # Add menu XML files belonging to this module
        for mf in all_menu_files:
            if mf.replace("\\", "/").startswith(fs_path + "/"):
                module_key_files.append(mf)

        # Add preference XML files belonging to this module
        for pf in all_pref_files:
            if pf.replace("\\", "/").startswith(fs_path + "/"):
                module_key_files.append(pf)

        key_files_dict[gradle_name] = sorted(module_key_files)

    return key_files_dict


def build_file_counts_dict(source_dir, modules):
    """Build file_counts dictionary per module.

    Returns:
        dict: {module_gradle_name: {"java": N, "kt": N, "xml": N}}
    """
    file_counts = {}
    for module in modules:
        gradle_name = module["gradle_name"]
        fs_path = module["fs_path"]
        file_counts[gradle_name] = count_files_per_type_per_module(source_dir, fs_path)
    return file_counts


def find_programmatic_menus(source_dir):
    """Find Java/Kotlin files containing programmatic menu creation.

    Scans for onCreateOptionsMenu and onCreateContextMenu overrides,
    which define menus in code rather than XML.

    Returns:
        dict with keys 'options_menu_files' and 'context_menu_files',
        each a list of relative file paths
    """
    options_menu_files = []
    context_menu_files = []

    opts_pattern = re.compile(r'onCreateOptionsMenu\s*\(')
    ctx_pattern = re.compile(r'onCreateContextMenu\s*\(')

    for root, dirs, files in os.walk(source_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "build"]
        for fname in files:
            if not (fname.endswith(".java") or fname.endswith(".kt")):
                continue
            full_path = os.path.join(root, fname)
            rel_path = os.path.relpath(full_path, source_dir)
            try:
                with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()
            except (OSError, IOError):
                continue
            if opts_pattern.search(content):
                options_menu_files.append(rel_path)
            if ctx_pattern.search(content):
                context_menu_files.append(rel_path)

    return {
        "options_menu_files": sorted(options_menu_files),
        "context_menu_files": sorted(context_menu_files),
    }


def find_ui_component_references(source_dir):
    """Find Java/Kotlin/XML files referencing common Android UI components.

    Scans for: FloatingActionButton, BottomSheet, DrawerLayout,
    AlertDialog/DialogFragment, ViewPager/ViewPager2, TabLayout.

    Returns:
        dict with keys for each component type, each a list of relative paths
    """
    patterns = {
        "fab": re.compile(
            r'FloatingActionButton|com\.google\.android\.material\.fab',
            re.IGNORECASE,
        ),
        "bottom_sheet": re.compile(
            r'BottomSheet|bottom_sheet_behavior',
            re.IGNORECASE,
        ),
        "drawer": re.compile(
            r'DrawerLayout|NavigationView|androidx\.drawerlayout',
            re.IGNORECASE,
        ),
        "dialog": re.compile(
            r'AlertDialog\.Builder|DialogFragment|AppCompatDialogFragment',
        ),
        "view_pager": re.compile(r'ViewPager2?'),
        "tab_layout": re.compile(r'TabLayout'),
    }

    results = {k: [] for k in patterns}

    for root, dirs, files in os.walk(source_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "build"]
        for fname in files:
            if not (
                fname.endswith(".java")
                or fname.endswith(".kt")
                or fname.endswith(".xml")
            ):
                continue
            full_path = os.path.join(root, fname)
            rel_path = os.path.relpath(full_path, source_dir)
            try:
                with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()
            except (OSError, IOError):
                continue
            for comp_name, pat in patterns.items():
                if pat.search(content):
                    results[comp_name].append(rel_path)

    for k in results:
        results[k] = sorted(results[k])
    return results


def find_settings_gradle(source_dir):
    """Find settings.gradle or settings.gradle.kts, searching subdirectories.

    Checks root first, then one level of subdirectories (for apps like cmaps
    where the Android project lives in an android/ subdirectory).

    Returns:
        tuple (settings_path, project_root) or (None, None)
    """
    for candidate in ("settings.gradle.kts", "settings.gradle"):
        full = os.path.join(source_dir, candidate)
        if os.path.isfile(full):
            return full, source_dir

    # Check one level of subdirectories
    for entry in sorted(os.listdir(source_dir)):
        subdir = os.path.join(source_dir, entry)
        if not os.path.isdir(subdir) or entry.startswith("."):
            continue
        for candidate in ("settings.gradle.kts", "settings.gradle"):
            full = os.path.join(subdir, candidate)
            if os.path.isfile(full):
                return full, subdir

    return None, None


def generate_source_index(source_dir, output_dir):
    """Main function: generate the complete source index JSON.

    Args:
        source_dir: path to the Android app source code root
        output_dir: path to write the output source_index.json

    Returns:
        None (writes file to disk)
    """
    print(f"Scanning source directory: {source_dir}")

    # Step 1: Find settings.gradle (may be in subdirectory)
    settings_path, project_root = find_settings_gradle(source_dir)
    if not settings_path:
        print(f"Error: No settings.gradle/settings.gradle.kts found in {source_dir} or subdirectories.")
        sys.exit(1)

    print(f"Found settings.gradle at: {os.path.relpath(settings_path, source_dir)}")
    if project_root != source_dir:
        print(f"  (project root: {os.path.relpath(project_root, source_dir)})")

    # Parse settings.gradle from the actual project root
    modules = parse_settings_gradle(project_root)
    if not modules:
        print("Error: No modules found in settings.gradle. Cannot proceed.")
        sys.exit(1)

    print(f"Found {len(modules)} modules in settings.gradle")

    # Step 2: Build module list
    module_list = [m["gradle_name"] for m in modules]

    # Step 3: Find all key files per module (search from project_root)
    key_files = build_key_files_dict(project_root, modules)
    for gradle_name, files in key_files.items():
        print(f"  Module {gradle_name}: {len(files)} key files")

    # Step 4: Find menu XML files
    menu_xml_paths = find_menu_xml_files(project_root)
    print(f"Found {len(menu_xml_paths)} menu XML files")

    # Step 5: Find preference XML files
    preference_xml_paths = find_preference_xml_files(project_root)
    print(f"Found {len(preference_xml_paths)} preference XML files")

    # Step 6: Find layout XML files
    layout_xml_paths = find_layout_xml_files(project_root)
    print(f"Found {len(layout_xml_paths)} layout XML files")

    # Step 7: Find enum classes
    enum_class_paths = find_enum_classes(project_root)
    print(f"Found {len(enum_class_paths)} enum class files")

    # Step 8: Find event classes
    event_class_paths = find_event_classes(project_root)
    print(f"Found {len(event_class_paths)} event class files")

    # Step 9: Find strings.xml files
    strings_xml_paths = find_strings_xml_files(project_root)
    print(f"Found {len(strings_xml_paths)} strings.xml files")

    # Step 10: Find AndroidManifest.xml files
    manifest_paths = find_android_manifests(project_root)
    print(f"Found {len(manifest_paths)} AndroidManifest.xml files")

    # Step 11: Find programmatic menus (onCreateOptionsMenu/onCreateContextMenu)
    prog_menus = find_programmatic_menus(project_root)
    print(f"Found {len(prog_menus['options_menu_files'])} files with onCreateOptionsMenu")
    print(f"Found {len(prog_menus['context_menu_files'])} files with onCreateContextMenu")

    # Step 12: Find UI component references (FAB/BottomSheet/Drawer/Dialog/ViewPager/TabLayout)
    ui_refs = find_ui_component_references(project_root)
    print(f"Found FAB references in {len(ui_refs['fab'])} files")
    print(f"Found BottomSheet references in {len(ui_refs['bottom_sheet'])} files")
    print(f"Found DrawerLayout references in {len(ui_refs['drawer'])} files")
    print(f"Found Dialog references in {len(ui_refs['dialog'])} files")
    print(f"Found ViewPager references in {len(ui_refs['view_pager'])} files")
    print(f"Found TabLayout references in {len(ui_refs['tab_layout'])} files")

    # Step 13: Build file counts per module
    file_counts = build_file_counts_dict(project_root, modules)
    for gradle_name, counts in file_counts.items():
        total = counts["java"] + counts["kt"] + counts["xml"]
        print(f"  Module {gradle_name}: {counts['java']} java, {counts['kt']} kt, {counts['xml']} xml (total: {total})")

    # Step 14: Assemble the index structure
    source_index = {
        "source_dir": os.path.abspath(source_dir),
        "project_root": os.path.abspath(project_root),
        "module_list": module_list,
        "key_files": key_files,
        "menu_xml_paths": menu_xml_paths,
        "preference_xml_paths": preference_xml_paths,
        "layout_xml_paths": layout_xml_paths,
        "enum_class_paths": enum_class_paths,
        "event_class_paths": event_class_paths,
        "strings_xml_paths": strings_xml_paths,
        "manifest_paths": manifest_paths,
        "programmatic_menu_files": prog_menus,
        "ui_component_references": ui_refs,
        "file_counts": file_counts,
        "total_modules": len(module_list),
        "total_menu_xml": len(menu_xml_paths),
        "total_preference_xml": len(preference_xml_paths),
        "total_layout_xml": len(layout_xml_paths),
        "total_enum_classes": len(enum_class_paths),
        "total_event_classes": len(event_class_paths),
        "total_strings_xml": len(strings_xml_paths),
        "total_manifests": len(manifest_paths),
        "total_programmatic_options_menus": len(prog_menus["options_menu_files"]),
        "total_programmatic_context_menus": len(prog_menus["context_menu_files"]),
        "total_fab_references": len(ui_refs["fab"]),
        "total_bottom_sheet_references": len(ui_refs["bottom_sheet"]),
        "total_drawer_references": len(ui_refs["drawer"]),
        "total_dialog_references": len(ui_refs["dialog"]),
        "total_view_pager_references": len(ui_refs["view_pager"]),
        "total_tab_layout_references": len(ui_refs["tab_layout"]),
    }

    # Step 13: Write output JSON
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "source_index.json")

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(source_index, f, indent=2, ensure_ascii=False)

    print(f"\nSource index written to: {output_path}")
    print(f"Total modules: {len(module_list)}")
    print(f"Total key files across all modules: {sum(len(v) for v in key_files.values())}")


def main():
    if len(sys.argv) != 3:
        print("Usage: python source_index_generator.py <android_source_dir> <output_dir>")
        print("  android_source_dir: Root directory of the Android app source code")
        print("  output_dir: Directory to write source_index.json")
        sys.exit(1)

    source_dir = sys.argv[1]
    output_dir = sys.argv[2]

    # Validate source directory
    if not os.path.isdir(source_dir):
        print(f"Error: Source directory does not exist: {source_dir}")
        sys.exit(1)

    # Validate that settings.gradle or settings.gradle.kts exists (root or subdirectory)
    settings_path, _ = find_settings_gradle(source_dir)
    if not settings_path:
        print(f"Error: settings.gradle/settings.gradle.kts not found in {source_dir} or subdirectories")
        print("  The source directory must be a valid Android project root.")
        sys.exit(1)

    generate_source_index(source_dir, output_dir)


if __name__ == "__main__":
    main()