#!/usr/bin/env python3
"""Bootstrap a Roborazzi/Robolectric screenshot path for KMP Compose projects.

The script is intentionally conservative: it edits only common Gradle Kotlin DSL
patterns and records every action in a JSON report. Use --dry-run first on
external projects.
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


VERSION_ENTRIES = {
    "robolectric": '"4.16.1"',
    "roborazzi": '"1.64.0"',
    "androidx-test-core": '"1.7.0"',
    "androidx-test-runner": '"1.7.0"',
}

LIBRARY_ENTRIES = {
    "androidx-test-core": '{ module = "androidx.test:core", version.ref = "androidx-test-core" }',
    "androidx-test-runner": '{ module = "androidx.test:runner", version.ref = "androidx-test-runner" }',
    "robolectric": '{ module = "org.robolectric:robolectric", version.ref = "robolectric" }',
    "roborazzi": '{ module = "io.github.takahirom.roborazzi:roborazzi", version.ref = "roborazzi" }',
    "roborazzi-compose": '{ module = "io.github.takahirom.roborazzi:roborazzi-compose", version.ref = "roborazzi" }',
    "compose-ui-test-junit4": '{ module = "androidx.compose.ui:ui-test-junit4", version.ref = "compose" }',
    "compose-ui-test-manifest": '{ module = "androidx.compose.ui:ui-test-manifest", version.ref = "compose" }',
}

PLUGIN_ENTRIES = {
    "roborazzi": '{ id = "io.github.takahirom.roborazzi", version.ref = "roborazzi" }',
}

ANDROID_UNIT_DEPS = [
    "implementation(libs.junit)",
    "implementation(libs.androidx.test.core)",
    "implementation(libs.androidx.test.runner)",
    "implementation(libs.androidx.testExt.junit)",
    "implementation(libs.compose.ui.test.junit4)",
    "implementation(libs.robolectric)",
    "implementation(libs.roborazzi)",
    "implementation(libs.roborazzi.compose)",
]

ROOT_DEPS = [
    "debugImplementation(libs.compose.ui.test.manifest)",
]


@dataclass
class Report:
    project: str
    module: str | None = None
    dry_run: bool = False
    changed_files: list[str] = field(default_factory=list)
    actions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    resource_fixes: int = 0
    screenshot_test: str | None = None

    def action(self, message: str) -> None:
        self.actions.append(message)

    def warning(self, message: str) -> None:
        self.warnings.append(message)

    def changed(self, path: Path) -> None:
        text = str(path)
        if text not in self.changed_files:
            self.changed_files.append(text)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, help="KMP project root")
    parser.add_argument("--module", help="Android/KMP module path or Gradle path, e.g. composeApp or :composeApp")
    parser.add_argument("--package", help="Package for generated screenshot test")
    parser.add_argument("--entrypoint-call", default="App()", help="Composable call used inside setContent")
    parser.add_argument("--visual-id", default="home", help="Stable visual id for output naming")
    parser.add_argument("--test-name", default="A2kPreviewScreenshotTest")
    parser.add_argument("--qualifiers", help='Robolectric qualifiers, e.g. "w360dp-h800dp-xxhdpi"')
    parser.add_argument("--reference", help="Reference screenshot used to derive qualifiers when Pillow is available")
    parser.add_argument("--density", type=float, default=3.0)
    parser.add_argument("--settle-ms", type=int, default=5000)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skip-resource-fixes", action="store_true")
    parser.add_argument("--report", help="JSON report path")
    return parser.parse_args()


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_if_changed(path: Path, content: str, report: Report) -> None:
    old = read(path) if path.exists() else None
    if old == content:
        return
    report.changed(path)
    if not report.dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def key_exists(content: str, key: str) -> bool:
    return re.search(rf"(?m)^\s*{re.escape(key)}\s*=", content) is not None


def ensure_toml_section(content: str, section: str) -> str:
    if re.search(rf"(?m)^\[{re.escape(section)}\]\s*$", content):
        return content
    if content and not content.endswith("\n"):
        content += "\n"
    return content + f"\n[{section}]\n"


def insert_toml_entries(content: str, section: str, entries: dict[str, str]) -> tuple[str, list[str]]:
    content = ensure_toml_section(content, section)
    added: list[str] = []
    section_match = re.search(rf"(?m)^\[{re.escape(section)}\]\s*$", content)
    if not section_match:
        return content, added
    insert_at = len(content)
    next_section = re.search(r"(?m)^\[[^\]]+\]\s*$", content[section_match.end() :])
    if next_section:
        insert_at = section_match.end() + next_section.start()
    block = content[section_match.end() : insert_at]
    lines = []
    for key, value in entries.items():
        if key_exists(content, key):
            continue
        lines.append(f'{key} = {value}')
        added.append(key)
    if not lines:
        return content, added
    prefix = "" if block.endswith("\n") or not block else "\n"
    insertion = prefix + "\n".join(lines) + "\n"
    return content[:insert_at] + insertion + content[insert_at:], added


def find_matching_brace(content: str, open_brace_index: int) -> int | None:
    depth = 0
    for index in range(open_brace_index, len(content)):
        char = content[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index
    return None


def find_named_block(content: str, name: str) -> tuple[int, int, int] | None:
    match = re.search(rf"(?m)^(\s*){re.escape(name)}\s*\{{", content)
    if not match:
        return None
    brace = content.find("{", match.start())
    end = find_matching_brace(content, brace)
    if end is None:
        return None
    return match.start(), brace, end


def ensure_repositories(settings: Path, report: Report) -> None:
    if not settings.exists():
        report.warning(f"settings.gradle.kts not found: {settings}")
        return
    content = read(settings)
    original = content
    for block_name, repos in (
        ("pluginManagement", ["google()", "mavenCentral()", "gradlePluginPortal()"]),
        ("dependencyResolutionManagement", ["google()", "mavenCentral()"]),
    ):
        block = find_named_block(content, block_name)
        if not block:
            report.warning(f"{block_name} block not found in settings.gradle.kts")
            continue
        _, _, end = block
        block_text = content[block[0] : end]
        missing = [repo for repo in repos if repo not in block_text]
        if not missing:
            continue
        repo_match = re.search(r"repositories\s*\{", block_text)
        if not repo_match:
            report.warning(f"{block_name}.repositories block not found")
            continue
        insert_at = block[0] + repo_match.end()
        insertion = "\n" + "".join(f"        {repo}\n" for repo in missing)
        content = content[:insert_at] + insertion + content[insert_at:]
        report.action(f"add repositories to {block_name}: {', '.join(missing)}")
    if content != original:
        write_if_changed(settings, content, report)


def ensure_version_catalog(catalog: Path, report: Report) -> bool:
    if not catalog.exists():
        report.warning("version catalog gradle/libs.versions.toml not found; raw dependency fallback is not implemented")
        return False
    content = read(catalog)
    original = content
    for section, entries in (
        ("versions", VERSION_ENTRIES),
        ("libraries", LIBRARY_ENTRIES),
        ("plugins", PLUGIN_ENTRIES),
    ):
        content, added = insert_toml_entries(content, section, entries)
        if added:
            report.action(f"add {section} catalog entries: {', '.join(added)}")
    if content != original:
        write_if_changed(catalog, content, report)
    return True


def gradle_module_name(module_path: Path, project: Path) -> str:
    rel = module_path.relative_to(project).as_posix()
    return ":" + rel.replace("/", ":")


def normalize_module_arg(project: Path, module: str | None) -> Path | None:
    if not module:
        return None
    clean = module.strip()
    if clean.startswith(":"):
        clean = clean[1:].replace(":", "/")
    path = Path(clean)
    if not path.is_absolute():
        path = project / path
    return path


def detect_module(project: Path, module_arg: str | None, report: Report) -> Path | None:
    explicit = normalize_module_arg(project, module_arg)
    if explicit:
        build = explicit / "build.gradle.kts"
        if build.exists():
            return explicit
        report.warning(f"explicit module has no build.gradle.kts: {explicit}")
        return None
    candidates = []
    for build in project.rglob("build.gradle.kts"):
        if ".gradle" in build.parts or "build" in build.parts:
            continue
        text = read(build)
        if "com.android.application" in text or "com.android.library" in text or "androidApplication" in text or "androidLibrary" in text:
            candidates.append(build.parent)
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        report.warning("no Android/KMP module build.gradle.kts detected")
    else:
        report.warning("multiple Android modules detected; pass --module: " + ", ".join(str(p) for p in candidates))
    return None


def derive_package(build_file: Path) -> str | None:
    text = read(build_file)
    match = re.search(r'namespace\s*=\s*"([^"]+)"', text)
    if match:
        return match.group(1)
    match = re.search(r'applicationId\s*=\s*"([^"]+)"', text)
    if match:
        return match.group(1)
    return None


def derive_qualifiers(reference: str | None, density: float) -> str:
    if reference:
        try:
            from PIL import Image

            image = Image.open(reference)
            width_dp = max(1, round(image.width / density))
            height_dp = max(1, round(image.height / density))
            return f"w{width_dp}dp-h{height_dp}dp-xxhdpi"
        except Exception:
            pass
    return "w360dp-h800dp-xxhdpi"


def ensure_plugins(content: str, report: Report) -> str:
    if "libs.plugins.roborazzi" in content or 'id("io.github.takahirom.roborazzi")' in content:
        return content
    block = find_named_block(content, "plugins")
    if not block:
        report.warning("plugins block not found in module build file")
        return content
    _, _, end = block
    report.action("apply Roborazzi Gradle plugin")
    return content[:end] + "    alias(libs.plugins.roborazzi)\n" + content[end:]


def ensure_source_set_deps(content: str, report: Report) -> str:
    source_sets = find_named_block(content, "sourceSets")
    if not source_sets:
        report.warning("kotlin.sourceSets block not found; cannot add androidUnitTest dependencies automatically")
        return content
    start, _, end = source_sets
    block_text = content[start:end]
    missing = [dep for dep in ANDROID_UNIT_DEPS if dep not in content]
    if not missing:
        return content
    unit_block = re.search(r"androidUnitTest\.dependencies\s*\{", block_text)
    if unit_block:
        abs_brace = start + block_text.find("{", unit_block.start())
        abs_end = find_matching_brace(content, abs_brace)
        if abs_end is None:
            report.warning("androidUnitTest.dependencies block is malformed")
            return content
        insertion = "".join(f"            {dep}\n" for dep in missing)
        report.action("add missing androidUnitTest dependencies")
        return content[:abs_end] + insertion + content[abs_end:]
    insertion = (
        "        androidUnitTest.dependencies {\n"
        + "".join(f"            {dep}\n" for dep in missing)
        + "        }\n"
    )
    report.action("create androidUnitTest dependencies block")
    return content[:end] + insertion + content[end:]


def ensure_android_test_options(content: str, report: Report) -> str:
    if "isIncludeAndroidResources = true" in content:
        return content
    block = find_named_block(content, "android")
    if not block:
        report.warning("android block not found; cannot enable unit test Android resources")
        return content
    _, _, end = block
    insertion = (
        "    testOptions {\n"
        "        unitTests {\n"
        "            isIncludeAndroidResources = true\n"
        "        }\n"
        "    }\n"
    )
    report.action("enable Android resources for unit tests")
    return content[:end] + insertion + content[end:]


def ensure_root_dependencies(content: str, report: Report) -> str:
    missing = [dep for dep in ROOT_DEPS if dep not in content]
    if not missing:
        return content
    block = find_named_block(content, "dependencies")
    insertion = "".join(f"    {dep}\n" for dep in missing)
    if block:
        _, _, end = block
        report.action("add debug screenshot manifest dependency")
        return content[:end] + insertion + content[end:]
    report.action("create root dependencies block for debug screenshot manifest")
    suffix = "" if content.endswith("\n") else "\n"
    return content + suffix + "dependencies {\n" + insertion + "}\n"


def ensure_tasks(content: str, module_name: str, report: Report) -> str:
    changed = False
    if "recordA2kPreviewScreenshots" not in content:
        task = (
            '\ntasks.register("recordA2kPreviewScreenshots") {\n'
            '    group = "verification"\n'
            '    description = "Record deterministic Android Compose screenshots for A2K visual parity checks."\n'
            '    dependsOn("recordRoborazziDebug")\n'
            "}\n"
        )
        content += ("" if content.endswith("\n") else "\n") + task
        report.action(f"register {module_name}:recordA2kPreviewScreenshots")
        changed = True
    if 'name == "testDebugUnitTest"' not in content or 'name == "recordRoborazziDebug"' not in content:
        config = (
            '\ntasks.configureEach {\n'
            '    if (name == "testDebugUnitTest" || name == "recordRoborazziDebug") {\n'
            "        outputs.upToDateWhen { false }\n"
            "        outputs.cacheIf { false }\n"
            "    }\n"
            "}\n"
        )
        content += ("" if content.endswith("\n") else "\n") + config
        report.action("disable stale screenshot task outputs")
        changed = True
    if not changed:
        return content
    return content


def ensure_module_build(module_path: Path, project: Path, report: Report) -> None:
    build = module_path / "build.gradle.kts"
    content = read(build)
    original = content
    module_name = gradle_module_name(module_path, project)
    content = ensure_plugins(content, report)
    content = ensure_source_set_deps(content, report)
    content = ensure_android_test_options(content, report)
    content = ensure_root_dependencies(content, report)
    content = ensure_tasks(content, module_name, report)
    if content != original:
        write_if_changed(build, content, report)


def kt_package_dir(package_name: str) -> Path:
    return Path(*package_name.split("."))


def screenshot_test_content(
    package_name: str,
    class_name: str,
    entrypoint_call: str,
    qualifiers: str,
    visual_id: str,
    settle_ms: int,
) -> str:
    method_name = re.sub(r"[^A-Za-z0-9_]", "_", visual_id)
    if not method_name or method_name[0].isdigit():
        method_name = "visual_" + method_name
    output_name = f"{visual_id}_phone.png"
    return f"""package {package_name}

import android.content.Context
import androidx.activity.ComponentActivity
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onRoot
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.github.takahirom.roborazzi.captureRoboImage
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

@RunWith(AndroidJUnit4::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "{qualifiers}")
class {class_name} {{

    @get:Rule
    val composeRule = createAndroidComposeRule<ComponentActivity>()

    @Before
    fun setUp() {{
        val context = ApplicationProvider.getApplicationContext<Context>()
        val clazz = Class.forName("org.jetbrains.compose.resources.AndroidContextProvider")
        val field = clazz.getDeclaredField("ANDROID_CONTEXT")
        field.isAccessible = true
        field.set(null, context)
    }}

    @Test
    fun {method_name}Phone() {{
        composeRule.setContent {{
            {entrypoint_call}
        }}

        Thread.sleep({settle_ms})

        composeRule.onRoot().captureRoboImage(
            filePath = "build/outputs/a2k-preview-screenshots/{output_name}",
        )
    }}
}}
"""


def ensure_screenshot_test(
    module_path: Path,
    package_name: str,
    class_name: str,
    entrypoint_call: str,
    qualifiers: str,
    visual_id: str,
    settle_ms: int,
    report: Report,
) -> None:
    existing_root = module_path / "src" / "androidUnitTest" / "kotlin"
    if existing_root.exists():
        for existing in existing_root.rglob("*.kt"):
            text = read(existing)
            if class_name in text and "captureRoboImage" in text:
                report.screenshot_test = str(existing)
                report.action(f"reuse existing screenshot test: {existing}")
                return
    test_dir = module_path / "src" / "androidUnitTest" / "kotlin" / kt_package_dir(package_name)
    test_file = test_dir / f"{class_name}.kt"
    content = screenshot_test_content(package_name, class_name, entrypoint_call, qualifiers, visual_id, settle_ms)
    report.screenshot_test = str(test_file)
    if test_file.exists() and "captureRoboImage" in read(test_file):
        report.action(f"reuse existing screenshot test: {test_file}")
        return
    report.action(f"write screenshot test: {test_file}")
    write_if_changed(test_file, content, report)


def iter_resource_xml(module_path: Path) -> Iterable[Path]:
    for root in (
        module_path / "src" / "commonMain" / "composeResources",
        module_path / "src" / "main" / "res",
    ):
        if root.exists():
            yield from root.rglob("*.xml")


def fix_resource_values(module_path: Path, report: Report) -> None:
    replacements = {
        "@android:color/white": "#FFFFFFFF",
        "@android:color/black": "#FF000000",
        "?attr/colorControlNormal": "#FFFFFFFF",
    }
    changed_count = 0
    for path in iter_resource_xml(module_path):
        content = read(path)
        updated = content
        for old, new in replacements.items():
            updated = updated.replace(old, new)
        if updated != content:
            changed_count += 1
            write_if_changed(path, updated, report)
    report.resource_fixes = changed_count
    if changed_count:
        report.action(f"normalize Android-only vector color refs in {changed_count} XML files")


def write_report(args: argparse.Namespace, report: Report) -> None:
    payload = {
        "project": report.project,
        "module": report.module,
        "dry_run": report.dry_run,
        "changed_files": report.changed_files,
        "actions": report.actions,
        "warnings": report.warnings,
        "resource_fixes": report.resource_fixes,
        "screenshot_test": report.screenshot_test,
        "next_command": f"./gradlew {report.module}:clean {report.module}:recordA2kPreviewScreenshots --no-configuration-cache --no-build-cache"
        if report.module
        else None,
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.report:
        path = Path(args.report).expanduser().resolve()
        if not report.dry_run:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text + "\n", encoding="utf-8")
        else:
            print(text)
    else:
        print(text)


def main() -> int:
    args = parse_args()
    project = Path(args.project).expanduser().resolve()
    report = Report(project=str(project), dry_run=args.dry_run)
    if not project.exists():
        report.warning(f"project does not exist: {project}")
        write_report(args, report)
        return 2

    module_path = detect_module(project, args.module, report)
    if not module_path:
        write_report(args, report)
        return 2
    report.module = gradle_module_name(module_path, project)

    settings = project / "settings.gradle.kts"
    catalog = project / "gradle" / "libs.versions.toml"
    build_file = module_path / "build.gradle.kts"
    package_name = args.package or derive_package(build_file)
    if not package_name:
        report.warning("cannot derive package; pass --package")
        write_report(args, report)
        return 2

    ensure_repositories(settings, report)
    has_catalog = ensure_version_catalog(catalog, report)
    if has_catalog:
        ensure_module_build(module_path, project, report)
    qualifiers = args.qualifiers or derive_qualifiers(args.reference, args.density)
    ensure_screenshot_test(
        module_path,
        package_name,
        args.test_name,
        args.entrypoint_call,
        qualifiers,
        args.visual_id,
        args.settle_ms,
        report,
    )
    if not args.skip_resource_fixes:
        fix_resource_values(module_path, report)

    write_report(args, report)
    return 0 if not report.warnings else 1


if __name__ == "__main__":
    raise SystemExit(main())
