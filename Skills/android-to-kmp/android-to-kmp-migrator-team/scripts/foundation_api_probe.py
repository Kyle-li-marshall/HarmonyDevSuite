#!/usr/bin/env python3
"""Probe Maven/KMP artifacts and write API evidence for migration decisions.

The probe is intentionally lightweight. It does not decompile bytecode; it
collects Gradle metadata, target variants, artifact entries, source declarations
when source jars exist, and KLIB manifests when visible.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import textwrap
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.etree import ElementTree


DEFAULT_REPOS = [
    "https://maven.eazytec-cloud.com/nexus/repository/maven-public/",
    "https://maven.eazytec-cloud.com/nexus/repository/maven-hw/",
    "https://repo1.maven.org/maven2/",
]

DECL_RE = re.compile(
    r"^\s*(?:public\s+|internal\s+|private\s+|protected\s+)?"
    r"(?:actual\s+|expect\s+|open\s+|sealed\s+|data\s+|value\s+|"
    r"enum\s+|annotation\s+|fun\s+)?"
    r"(class|interface|object|fun|val|var|typealias)\s+([A-Za-z_][A-Za-z0-9_]*)"
)
PACKAGE_RE = re.compile(r"^\s*package\s+([A-Za-z_][A-Za-z0-9_.]*)")
IMPORT_RE = re.compile(r"^\s*import\s+([A-Za-z_][A-Za-z0-9_.*]*)")


@dataclass(frozen=True)
class Coordinate:
    group: str
    artifact: str
    version: str

    @classmethod
    def parse(cls, value: str) -> "Coordinate":
        parts = value.strip().split(":")
        if len(parts) != 3 or not all(parts):
            raise ValueError(f"Expected group:artifact:version, got {value!r}")
        return cls(parts[0], parts[1], parts[2])

    @property
    def gav(self) -> str:
        return f"{self.group}:{self.artifact}:{self.version}"

    @property
    def base_path(self) -> str:
        return f"{self.group.replace('.', '/')}/{self.artifact}/{self.version}"


def normalize_repo(url: str) -> str:
    return url if url.endswith("/") else f"{url}/"


def artifact_url(repo: str, coord: Coordinate, suffix: str) -> str:
    return (
        f"{normalize_repo(repo)}{coord.base_path}/"
        f"{coord.artifact}-{coord.version}{suffix}"
    )


def request(url: str, timeout: int = 8) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": "foundation-api-probe/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.read()
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
        return None


def first_available(repos: list[str], coord: Coordinate, suffix: str, timeout: int) -> tuple[str, bytes] | None:
    for repo in repos:
        url = artifact_url(repo, coord, suffix)
        data = request(url, timeout=timeout)
        if data is not None:
            return url, data
    return None


def parse_pom(data: bytes) -> dict[str, Any]:
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError as exc:
        return {"parse_error": str(exc)}

    ns = ""
    if root.tag.startswith("{"):
        ns = root.tag.split("}", 1)[0] + "}"

    def text(name: str) -> str | None:
        node = root.find(f"{ns}{name}")
        return node.text.strip() if node is not None and node.text else None

    deps = []
    for dep in root.findall(f".//{ns}dependency"):
        group = dep.findtext(f"{ns}groupId")
        artifact = dep.findtext(f"{ns}artifactId")
        version = dep.findtext(f"{ns}version")
        scope = dep.findtext(f"{ns}scope")
        if group and artifact:
            deps.append(
                {
                    "group": group.strip(),
                    "artifact": artifact.strip(),
                    "version": version.strip() if version else None,
                    "scope": scope.strip() if scope else None,
                }
            )
    return {
        "name": text("name"),
        "description": text("description"),
        "packaging": text("packaging"),
        "dependencies": deps[:80],
    }


def variant_summary(module: dict[str, Any]) -> list[dict[str, Any]]:
    variants = []
    for variant in module.get("variants", []):
        attrs = variant.get("attributes", {})
        files = variant.get("files", [])
        available_at = variant.get("available-at")
        variants.append(
            {
                "name": variant.get("name"),
                "attributes": attrs,
                "files": [
                    {"name": f.get("name"), "url": f.get("url"), "size": f.get("size")}
                    for f in files[:10]
                ],
                "available_at": available_at,
            }
        )
    return variants


def target_support(variants: list[dict[str, Any]]) -> dict[str, bool]:
    text = json.dumps(variants, ensure_ascii=False).lower()
    return {
        "ohosArm64": "ohosarm64" in text,
        "ohosX64": "ohosx64" in text,
        "android": "android" in text,
        "ios": "ios" in text,
        "jvm": "jvm" in text,
    }


def collect_zip_evidence(data: bytes, name: str, max_entries: int) -> dict[str, Any]:
    path_like = Path(name)
    evidence: dict[str, Any] = {
        "name": name,
        "kind": "zip",
        "entries_sample": [],
        "packages": [],
        "imports": [],
        "declarations": [],
        "klib_manifests": {},
    }
    try:
        import io

        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = zf.namelist()
            evidence["entries_sample"] = names[:max_entries]
            source_names = [
                item for item in names if item.endswith((".kt", ".kts", ".java"))
            ][:max_entries]
            packages: set[str] = set()
            imports: set[str] = set()
            declarations: list[dict[str, str]] = []
            for source_name in source_names:
                try:
                    content = zf.read(source_name).decode("utf-8", errors="replace")
                except KeyError:
                    continue
                for line in content.splitlines():
                    package_match = PACKAGE_RE.match(line)
                    if package_match:
                        packages.add(package_match.group(1))
                    import_match = IMPORT_RE.match(line)
                    if import_match and len(imports) < 120:
                        imports.add(import_match.group(1))
                    decl_match = DECL_RE.match(line)
                    if decl_match and len(declarations) < 200:
                        declarations.append(
                            {
                                "source": source_name,
                                "kind": decl_match.group(1),
                                "name": decl_match.group(2),
                            }
                        )
            manifests = {}
            for item in names:
                lower = item.lower()
                if lower.endswith("manifest") or "manifest" in lower:
                    try:
                        text = zf.read(item).decode("utf-8", errors="replace")
                    except Exception:
                        continue
                    if len(text.strip()) > 0:
                        manifests[item] = text[:4000]
                    if len(manifests) >= 6:
                        break
            evidence["packages"] = sorted(packages)[:120]
            evidence["imports"] = sorted(imports)[:120]
            evidence["declarations"] = declarations
            evidence["klib_manifests"] = manifests
    except zipfile.BadZipFile:
        evidence["kind"] = path_like.suffix.lstrip(".") or "binary"
        evidence["zip_error"] = "not a zip-compatible artifact"
    return evidence


def probe_coordinate(
    coord: Coordinate,
    repos: list[str],
    cache_dir: Path,
    max_entries: int,
    timeout: int,
    include_artifacts: bool,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "coordinate": coord.gav,
        "metadata": {},
        "target_support": {},
        "artifacts": [],
        "errors": [],
    }

    pom = first_available(repos, coord, ".pom", timeout)
    if pom:
        url, data = pom
        result["metadata"]["pom_url"] = url
        result["metadata"]["pom"] = parse_pom(data)

    module = first_available(repos, coord, ".module", timeout)
    variants: list[dict[str, Any]] = []
    if module:
        url, data = module
        result["metadata"]["module_url"] = url
        try:
            module_json = json.loads(data.decode("utf-8"))
            variants = variant_summary(module_json)
            result["metadata"]["variants"] = variants[:120]
            result["target_support"] = target_support(variants)
        except json.JSONDecodeError as exc:
            result["errors"].append(f"module json parse failed: {exc}")

    if not include_artifacts:
        return result

    suffixes = [".jar", "-sources.jar", ".klib"]
    seen_urls: set[str] = set()
    for suffix in suffixes:
        found = first_available(repos, coord, suffix, timeout)
        if not found:
            continue
        url, data = found
        seen_urls.add(url)
        cache_file = cache_dir / f"{coord.group}.{coord.artifact}-{coord.version}{suffix}"
        cache_file.write_bytes(data)
        artifact = collect_zip_evidence(data, cache_file.name, max_entries)
        artifact["url"] = url
        artifact["cached_path"] = str(cache_file)
        result["artifacts"].append(artifact)

    for variant in variants:
        for file_info in variant.get("files", [])[:4]:
            rel_url = file_info.get("url")
            if not rel_url:
                continue
            base = result["metadata"].get("module_url")
            if not base:
                continue
            url = base.rsplit("/", 1)[0] + "/" + rel_url
            if url in seen_urls:
                continue
            data = request(url, timeout=timeout)
            if data is None:
                continue
            seen_urls.add(url)
            safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", f"{coord.artifact}-{variant.get('name')}-{Path(rel_url).name}")
            cache_file = cache_dir / safe_name
            cache_file.write_bytes(data)
            artifact = collect_zip_evidence(data, safe_name, max_entries)
            artifact["url"] = url
            artifact["variant"] = variant.get("name")
            artifact["cached_path"] = str(cache_file)
            result["artifacts"].append(artifact)
            if len(result["artifacts"]) >= 12:
                break
        if len(result["artifacts"]) >= 12:
            break

    if not result["metadata"]:
        result["errors"].append("no pom/module metadata resolved from configured repositories")
    if not result["target_support"] and variants:
        result["target_support"] = target_support(variants)
    return result


def write_markdown(results: list[dict[str, Any]], path: Path) -> None:
    lines = ["# Foundation Library API Evidence", ""]
    for item in results:
        lines.append(f"## `{item['coordinate']}`")
        support = item.get("target_support") or {}
        if support:
            lines.append(
                "- Target support: "
                + ", ".join(f"{key}={str(value).lower()}" for key, value in support.items())
            )
        metadata = item.get("metadata") or {}
        if metadata.get("pom_url"):
            lines.append(f"- POM: {metadata['pom_url']}")
        if metadata.get("module_url"):
            lines.append(f"- Module metadata: {metadata['module_url']}")
        variants = metadata.get("variants") or []
        if variants:
            names = [v.get("name") for v in variants if v.get("name")]
            lines.append("- Variants: " + ", ".join(names[:30]))
        for artifact in item.get("artifacts", []):
            lines.append(f"- Artifact: `{artifact.get('name')}`")
            if artifact.get("url"):
                lines.append(f"  - URL: {artifact['url']}")
            packages = artifact.get("packages") or []
            declarations = artifact.get("declarations") or []
            if packages:
                lines.append("  - Packages: " + ", ".join(packages[:20]))
            if declarations:
                sample = [
                    f"{d['kind']} {d['name']}" for d in declarations[:30]
                ]
                lines.append("  - Declaration sample: " + ", ".join(sample))
        errors = item.get("errors") or []
        if errors:
            lines.append("- Errors: " + "; ".join(errors))
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Probe Maven/KMP artifacts and write API evidence.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent(
            """\
            Example:
              foundation_api_probe.py \
                --coordinate io.ktor:ktor-client-core:3.3.3-0.3.0 \
                --coordinate io.coil-kt.coil3:coil-compose:3.3.0-0.3.0 \
                --out-dir .a2c/kmp-migration/nodes/phase2/foundation-api-evidence
            """
        ),
    )
    parser.add_argument("--coordinate", action="append", default=[], help="Maven coordinate: group:artifact:version")
    parser.add_argument("--coordinates-file", help="Text file containing one coordinate per line")
    parser.add_argument("--repo", action="append", default=[], help="Maven repository base URL")
    parser.add_argument("--out-dir", required=True, help="Output directory")
    parser.add_argument("--max-entries", type=int, default=160, help="Maximum zip/source entries to inspect")
    parser.add_argument("--timeout", type=int, default=8, help="Per-request timeout in seconds")
    parser.add_argument("--workers", type=int, default=8, help="Number of concurrent coordinate probes")
    parser.add_argument(
        "--include-artifacts",
        action="store_true",
        help="Download jars/source jars/KLIB-like artifacts in addition to .pom/.module metadata.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    coord_values = list(args.coordinate)
    if args.coordinates_file:
        coord_values.extend(
            line.strip()
            for line in Path(args.coordinates_file).read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        )
    if not coord_values:
        print("No coordinates supplied", file=sys.stderr)
        return 2

    out_dir = Path(args.out_dir)
    cache_dir = out_dir / "artifacts"
    cache_dir.mkdir(parents=True, exist_ok=True)
    repos = [normalize_repo(repo) for repo in (args.repo or DEFAULT_REPOS)]

    coords = [Coordinate.parse(value) for value in coord_values]

    def run_probe(coord: Coordinate) -> dict[str, Any]:
        return probe_coordinate(
            coord,
            repos,
            cache_dir,
            args.max_entries,
            args.timeout,
            args.include_artifacts,
        )

    workers = max(1, min(args.workers, len(coords)))
    if workers == 1:
        results = [run_probe(coord) for coord in coords]
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(run_probe, coords))

    json_path = out_dir / "foundation_api_evidence.json"
    md_path = out_dir / "foundation_api_evidence.md"
    json_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    write_markdown(results, md_path)
    print(f"Wrote {json_path}")
    print(f"Wrote {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
