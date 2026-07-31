"""Android resource fidelity helpers shared by migration workflows.

The resource-migration skills are intentionally kept as business instructions.
This module provides deterministic low-level validation and repair primitives
that workflows and agents can call without duplicating XML namespace handling.
"""

from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Iterable


ANDROID_NS = "http://schemas.android.com/apk/res/android"
DRAWING_ELEMENTS = {
    "path",
    "rect",
    "circle",
    "ellipse",
    "polygon",
    "polyline",
    "line",
    "image",
}
SYSTEM_COLORS = {
    "@android:color/white": "#FFFFFFFF",
    "@android:color/black": "#FF000000",
    "@android:color/transparent": "#00000000",
}


def _android_attr(element: ET.Element, name: str, default: str | None = None) -> str | None:
    return element.attrib.get(f"{{{ANDROID_NS}}}{name}", element.attrib.get(f"android:{name}", default))


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _strip_dimension(value: str | None, default: str) -> str:
    if not value:
        return default
    return re.sub(r"(?:dp|dip|sp|px)$", "", value.strip())


def _normalize_svg_color(value: str) -> tuple[str, str | None]:
    value = value.strip()
    if re.fullmatch(r"#[0-9A-Fa-f]{8}", value):
        return f"#{value[3:]}", f"{int(value[1:3], 16) / 255:.3f}".rstrip("0").rstrip(".")
    if re.fullmatch(r"#[0-9A-Fa-f]{4}", value):
        alpha, red, green, blue = value[1:]
        return f"#{red * 2}{green * 2}{blue * 2}", f"{int(alpha * 2, 16) / 255:.3f}".rstrip("0").rstrip(".")
    if re.fullmatch(r"#[0-9A-Fa-f]{3}", value):
        red, green, blue = value[1:]
        return f"#{red * 2}{green * 2}{blue * 2}", None
    if re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
        return value, None
    return "#000000", None


def load_android_colors(resource_root: Path, qualifier: str | None = None) -> dict[str, str]:
    """Load and resolve Android color values, optionally preferring a qualifier."""

    raw: dict[str, str] = {}
    value_dirs = [resource_root / "values"]
    if qualifier:
        value_dirs.append(resource_root / f"values-{qualifier}")
    for value_dir in value_dirs:
        if not value_dir.is_dir():
            continue
        for xml_path in sorted(value_dir.glob("*.xml")):
            try:
                root = ET.parse(xml_path).getroot()
            except ET.ParseError:
                continue
            for element in root:
                if _local_name(element.tag) != "color":
                    continue
                name = element.attrib.get("name")
                value = "".join(element.itertext()).strip()
                if name and value:
                    raw[name] = value

    resolved: dict[str, str] = {}

    def resolve(name: str, seen: set[str]) -> str | None:
        if name in resolved:
            return resolved[name]
        if name in seen or name not in raw:
            return None
        value = raw[name]
        if value.startswith("@color/"):
            value = resolve(value.split("/", 1)[1], seen | {name}) or value
        elif value in SYSTEM_COLORS:
            value = SYSTEM_COLORS[value]
        if value.startswith("#"):
            resolved[name] = value
            return value
        return None

    for color_name in raw:
        resolve(color_name, set())
    return resolved


def _resolve_color(value: str | None, colors: dict[str, str], fallback: str = "#FF000000") -> str:
    if not value:
        return fallback
    if value in SYSTEM_COLORS:
        return SYSTEM_COLORS[value]
    if value.startswith("@color/"):
        return colors.get(value.split("/", 1)[1], fallback)
    if value.startswith("#"):
        return value
    return fallback


def svg_has_drawing_content(path: Path) -> bool:
    """Return True only when an SVG contains at least one drawable element."""

    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        return False
    return any(_local_name(element.tag) in DRAWING_ELEMENTS for element in root.iter())


def convert_vector_drawable(source: Path, colors: dict[str, str] | None = None) -> str:
    """Convert one Android VectorDrawable XML document to an SVG string."""

    colors = colors or {}
    root = ET.parse(source).getroot()
    if _local_name(root.tag) != "vector":
        raise ValueError(f"unsupported Android drawable root: {_local_name(root.tag)}")

    width = _strip_dimension(_android_attr(root, "width"), "24")
    height = _strip_dimension(_android_attr(root, "height"), "24")
    viewport_width = _android_attr(root, "viewportWidth", width) or width
    viewport_height = _android_attr(root, "viewportHeight", height) or height
    tint_value = _android_attr(root, "tint")
    if tint_value and tint_value.startswith("?"):
        tint = colors.get("defaultIconTint")
    else:
        tint = _resolve_color(tint_value, colors) if tint_value else None

    svg_root = ET.Element(
        "svg",
        {
            "xmlns": "http://www.w3.org/2000/svg",
            "width": width,
            "height": height,
            "viewBox": f"0 0 {viewport_width} {viewport_height}",
        },
    )
    root_alpha = _android_attr(root, "alpha")
    if root_alpha:
        svg_root.set("opacity", root_alpha)

    def append_children(android_parent: ET.Element, svg_parent: ET.Element) -> None:
        for child in android_parent:
            kind = _local_name(child.tag)
            if kind == "group":
                target = ET.SubElement(svg_parent, "g")
                transforms: list[str] = []
                tx = _android_attr(child, "translateX", "0")
                ty = _android_attr(child, "translateY", "0")
                sx = _android_attr(child, "scaleX", "1")
                sy = _android_attr(child, "scaleY", "1")
                rotation = _android_attr(child, "rotation", "0")
                pivot_x = _android_attr(child, "pivotX", "0")
                pivot_y = _android_attr(child, "pivotY", "0")
                if tx != "0" or ty != "0":
                    transforms.append(f"translate({tx},{ty})")
                if sx != "1" or sy != "1":
                    transforms.append(f"scale({sx},{sy})")
                if rotation != "0":
                    transforms.append(f"rotate({rotation},{pivot_x},{pivot_y})")
                if transforms:
                    target.set("transform", " ".join(transforms))
                append_children(child, target)
                continue
            if kind != "path":
                continue
            path_data = _android_attr(child, "pathData")
            if not path_data:
                continue
            target = ET.SubElement(svg_parent, "path", {"d": path_data})
            fill_value = tint or _resolve_color(_android_attr(child, "fillColor"), colors)
            fill, fill_opacity = _normalize_svg_color(fill_value)
            target.set("fill", fill)
            if fill_opacity:
                target.set("fill-opacity", fill_opacity)
            explicit_fill_alpha = _android_attr(child, "fillAlpha")
            if explicit_fill_alpha:
                target.set("fill-opacity", explicit_fill_alpha)
            stroke_value = _android_attr(child, "strokeColor")
            if stroke_value:
                stroke, stroke_opacity = _normalize_svg_color(tint or _resolve_color(stroke_value, colors))
                target.set("stroke", stroke)
                if stroke_opacity:
                    target.set("stroke-opacity", stroke_opacity)
            attribute_map = {
                "strokeWidth": "stroke-width",
                "strokeAlpha": "stroke-opacity",
                "strokeLineCap": "stroke-linecap",
                "strokeLineJoin": "stroke-linejoin",
                "strokeMiterLimit": "stroke-miterlimit",
            }
            for android_name, svg_name in attribute_map.items():
                value = _android_attr(child, android_name)
                if value:
                    target.set(svg_name, _strip_dimension(value, value))
            fill_type = _android_attr(child, "fillType")
            if fill_type:
                target.set("fill-rule", {"evenOdd": "evenodd", "nonZero": "nonzero"}.get(fill_type, fill_type))

    append_children(root, svg_root)
    if not any(_local_name(element.tag) == "path" for element in svg_root.iter()):
        raise ValueError(f"vector drawable has no pathData: {source}")
    ET.indent(svg_root, space="  ")
    return ET.tostring(svg_root, encoding="unicode", short_empty_elements=True) + "\n"


def find_empty_svgs(media_dir: Path) -> list[Path]:
    return sorted(path for path in media_dir.glob("*.svg") if not svg_has_drawing_content(path))


def find_ets_media_references(ets_root: Path) -> dict[str, list[str]]:
    references: dict[str, set[str]] = {}
    pattern = re.compile(r"""\$r\(\s*['"]app\.media\.([A-Za-z0-9_]+)['"]\s*\)""")
    for ets_path in sorted(ets_root.rglob("*.ets")):
        try:
            source = ets_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for match in pattern.finditer(source):
            references.setdefault(match.group(1), set()).add(str(ets_path.relative_to(ets_root)))
    return {name: sorted(paths) for name, paths in sorted(references.items())}


def audit_referenced_media(ets_root: Path, media_dir: Path) -> dict[str, object]:
    """Audit resources that production ArkTS source actually references."""

    references = find_ets_media_references(ets_root)
    assets_by_name: dict[str, list[Path]] = {}
    for asset in media_dir.iterdir():
        if asset.is_file():
            assets_by_name.setdefault(asset.stem, []).append(asset)
    missing: list[dict[str, object]] = []
    empty_svg: list[dict[str, object]] = []
    for name, locations in references.items():
        assets = assets_by_name.get(name, [])
        if not assets:
            missing.append({"name": name, "referenced_in": locations})
            continue
        if all(asset.suffix.lower() == ".svg" and not svg_has_drawing_content(asset) for asset in assets):
            empty_svg.append({"name": name, "referenced_in": locations})
    return {
        "referenced_media_count": len(references),
        "missing_referenced_media": missing,
        "empty_referenced_svg": empty_svg,
    }


def repair_empty_vectors(
    android_res: Path,
    harmony_media: Path,
    *,
    qualifier: str | None = None,
    names: Iterable[str] | None = None,
) -> dict[str, object]:
    """Replace empty target SVGs when a same-name Android vector exists."""

    requested = set(names or ())
    colors = load_android_colors(android_res, qualifier)
    empty_before = find_empty_svgs(harmony_media)
    repaired: list[str] = []
    skipped: dict[str, str] = {}
    for target in empty_before:
        name = target.stem
        if requested and name not in requested:
            continue
        candidates = sorted(android_res.glob(f"drawable*/{name}.xml"))
        if not candidates:
            skipped[name] = "no same-name Android drawable"
            continue
        source = candidates[0]
        try:
            svg = convert_vector_drawable(source, colors)
        except (ET.ParseError, ValueError) as exc:
            skipped[name] = str(exc)
            continue
        target.write_text(svg, encoding="utf-8")
        repaired.append(name)
    return {
        "empty_before": len(empty_before),
        "repaired": repaired,
        "skipped": skipped,
        "empty_after": len(find_empty_svgs(harmony_media)),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit and repair empty HarmonyOS SVG resources")
    parser.add_argument("--android-res", type=Path, required=True)
    parser.add_argument("--harmony-media", type=Path, required=True)
    parser.add_argument("--qualifier", help="preferred Android values qualifier, for example night")
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument("--ets-root", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--name", action="append", default=[])
    parser.add_argument(
        "--vector-source",
        type=Path,
        action="append",
        default=[],
        help="additional same-name VectorDrawable XML to convert directly",
    )
    args = parser.parse_args()

    if args.audit_only:
        result: dict[str, object] = {
            "empty": [path.name for path in find_empty_svgs(args.harmony_media)]
        }
    else:
        result = repair_empty_vectors(
            args.android_res,
            args.harmony_media,
            qualifier=args.qualifier,
            names=args.name,
        )
        if args.vector_source:
            colors = load_android_colors(args.android_res, args.qualifier)
            direct_repaired: list[str] = []
            for source in args.vector_source:
                target = args.harmony_media / f"{source.stem}.svg"
                if target.exists() and not svg_has_drawing_content(target):
                    target.write_text(convert_vector_drawable(source, colors), encoding="utf-8")
                    direct_repaired.append(source.stem)
            result["direct_repaired"] = direct_repaired
            result["empty_after"] = len(find_empty_svgs(args.harmony_media))
    if args.ets_root:
        result.update(audit_referenced_media(args.ets_root, args.harmony_media))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    invalid = bool(
        result.get("empty")
        or result.get("missing_referenced_media")
        or result.get("empty_referenced_svg")
    )
    return 1 if invalid else 0


if __name__ == "__main__":
    raise SystemExit(main())
