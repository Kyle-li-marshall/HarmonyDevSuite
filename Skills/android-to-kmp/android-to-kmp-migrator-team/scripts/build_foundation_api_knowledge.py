#!/usr/bin/env python3
"""Build the fixed foundation API knowledge base from the foundation library table.

This is an offline maintenance tool. Normal migration runs should read
references/foundation-api-knowledge/index.json and should not probe Maven.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path


TABLE_ROW_RE = re.compile(
    r"^\|\s*([^|]+?)\s*\|\s*`([^`]+)`\s*\|\s*`?([^`|]+?)`?\s*\|"
)


def default_skill_dir() -> Path:
    return Path(__file__).resolve().parents[1]


def extract_coordinates(reference_path: Path) -> list[dict[str, str]]:
    entries: dict[str, dict[str, str]] = {}
    for line in reference_path.read_text(encoding="utf-8").splitlines():
        match = TABLE_ROW_RE.match(line)
        if not match:
            continue
        capability = match.group(1).strip()
        coordinate = match.group(2).strip()
        version = match.group(3).strip()
        if coordinate.count(":") != 1:
            continue
        if "*" in coordinate or version.lower() in {"prefer for shared api clients", "unknown", "missing"}:
            continue
        gav = f"{coordinate}:{version}"
        if gav not in entries:
            entries[gav] = {
                "capability": capability,
                "coordinate": coordinate,
                "version": version,
                "gav": gav,
            }
    return list(entries.values())


def write_coordinates_file(entries: list[dict[str, str]], path: Path) -> None:
    path.write_text(
        "\n".join(entry["gav"] for entry in entries) + "\n",
        encoding="utf-8",
    )


def build_index(entries: list[dict[str, str]], evidence_json: Path, output_dir: Path, track: str) -> None:
    evidence_by_coord = {}
    if evidence_json.exists():
        try:
            for item in json.loads(evidence_json.read_text(encoding="utf-8")):
                evidence_by_coord[item.get("coordinate")] = item
        except json.JSONDecodeError:
            evidence_by_coord = {}

    cookbook_map = {
        "io.ktor:ktor-client-core": "cookbook/ktor-client.md",
        "io.ktor:ktor-client-content-negotiation": "cookbook/ktor-client.md",
        "io.ktor:ktor-serialization-kotlinx-json": "cookbook/ktor-client.md",
        "io.ktor:ktor-client-logging": "cookbook/ktor-client.md",
        "io.coil-kt.coil3:coil": "cookbook/coil-compose.md",
        "io.coil-kt.coil3:coil-compose": "cookbook/coil-compose.md",
        "io.coil-kt.coil3:coil-network-ktor3": "cookbook/coil-compose.md",
        "io.coil-kt.coil3:coil-gif": "cookbook/coil-compose.md",
        "io.insert-koin:koin-core": "cookbook/koin.md",
        "io.insert-koin:koin-compose": "cookbook/koin.md",
        "io.insert-koin:koin-compose-viewmodel": "cookbook/koin.md",
        "app.cash.sqldelight:runtime": "cookbook/sqldelight-native-driver.md",
        "app.cash.sqldelight:coroutines-extensions": "cookbook/sqldelight-native-driver.md",
        "app.cash.sqldelight:native-driver": "cookbook/sqldelight-native-driver.md",
        "com.russhwolf:multiplatform-settings": "cookbook/multiplatform-settings.md",
        "com.russhwolf:multiplatform-settings-coroutines": "cookbook/multiplatform-settings.md",
        "com.russhwolf:multiplatform-settings-serialization": "cookbook/multiplatform-settings.md",
        "org.jetbrains.kotlinx:kotlinx-serialization-core": "cookbook/serialization-json.md",
        "org.jetbrains.kotlinx:kotlinx-serialization-json": "cookbook/serialization-json.md",
    }
    index_entries = []
    for entry in entries:
        evidence = evidence_by_coord.get(entry["gav"], {})
        artifacts = evidence.get("artifacts") or []
        packages = []
        declarations = []
        for artifact in artifacts:
            packages.extend(artifact.get("packages") or [])
            declarations.extend(artifact.get("declarations") or [])
        index_entries.append(
            {
                "capability": entry["capability"],
                "coordinate": entry["coordinate"],
                "version": entry["version"],
                "gav": entry["gav"],
                "target_support": evidence.get("target_support", {}),
                "metadata": {
                    "pom_url": evidence.get("metadata", {}).get("pom_url"),
                    "module_url": evidence.get("metadata", {}).get("module_url"),
                },
                "api_summary": {
                    "packages": sorted(set(packages))[:80],
                    "declarations": declarations[:120],
                },
                "cookbook": cookbook_map.get(entry["coordinate"]),
                "evidence_file": "foundation_api_evidence.json",
                "evidence_level": "metadata" if evidence else "coordinate_only",
                "status": "available" if evidence else "indexed",
            }
        )

    index = {
        "schema_version": 1,
        "snapshot": date.today().isoformat(),
        "track": track,
        "description": "Fixed API knowledge index for HarmonyOS KMP foundation libraries. Migration runs should read this knowledge base instead of probing Maven artifacts online.",
        "refresh_policy": "Only refresh when foundation library versions change, new coordinates are added, or an API gap is found.",
        "generated_by": "scripts/build_foundation_api_knowledge.py",
        "entries": index_entries,
    }
    (output_dir / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def merge_evidence(existing_path: Path, incoming_path: Path) -> None:
    def load(path: Path) -> dict[str, dict]:
        if not path.exists():
            return {}
        try:
            items = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
        return {
            item.get("coordinate"): item
            for item in items
            if isinstance(item, dict) and item.get("coordinate")
        }

    existing = load(existing_path)
    incoming = load(incoming_path)
    merged = dict(existing)
    for coordinate, item in incoming.items():
        previous = merged.get(coordinate)
        if previous:
            previous_artifacts = previous.get("artifacts") or []
            item_artifacts = item.get("artifacts") or []
            if previous_artifacts and not item_artifacts:
                item["artifacts"] = previous_artifacts
            if previous.get("metadata") and not item.get("metadata"):
                item["metadata"] = previous["metadata"]
            if previous.get("target_support") and not item.get("target_support"):
                item["target_support"] = previous["target_support"]
        merged[coordinate] = item
    existing_path.write_text(
        json.dumps(list(merged.values()), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def write_evidence_markdown(evidence_json: Path, evidence_md: Path) -> None:
    if not evidence_json.exists():
        evidence_md.write_text("# Foundation Library API Evidence\n\nNo evidence generated.\n", encoding="utf-8")
        return
    try:
        items = json.loads(evidence_json.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        evidence_md.write_text("# Foundation Library API Evidence\n\nEvidence JSON is invalid.\n", encoding="utf-8")
        return
    lines = ["# Foundation Library API Evidence", ""]
    for item in items:
        coordinate = item.get("coordinate", "<unknown>")
        lines.append(f"## `{coordinate}`")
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
            names = [variant.get("name") for variant in variants if variant.get("name")]
            lines.append("- Variants: " + ", ".join(names[:30]))
        artifacts = item.get("artifacts") or []
        if artifacts:
            for artifact in artifacts[:6]:
                lines.append(f"- Artifact: `{artifact.get('name')}`")
                packages = artifact.get("packages") or []
                declarations = artifact.get("declarations") or []
                if packages:
                    lines.append("  - Packages: " + ", ".join(packages[:20]))
                if declarations:
                    sample = [f"{d.get('kind')} {d.get('name')}" for d in declarations[:30]]
                    lines.append("  - Declaration sample: " + ", ".join(sample))
        errors = item.get("errors") or []
        if errors:
            lines.append("- Errors: " + "; ".join(errors))
        lines.append("")
    evidence_md.write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    skill_dir = default_skill_dir()
    parser = argparse.ArgumentParser(description="Build fixed foundation API knowledge.")
    parser.add_argument(
        "--reference",
        default=str(skill_dir / "references" / "harmonyos-kmp-foundation-libraries.md"),
        help="Foundation library markdown reference.",
    )
    parser.add_argument(
        "--out-dir",
        default=str(skill_dir / "references" / "foundation-api-knowledge"),
        help="Knowledge base output directory.",
    )
    parser.add_argument("--track", default="CPF-KMP-CMP 0.3.0")
    parser.add_argument(
        "--coordinate",
        action="append",
        default=[],
        help="Limit refresh to one or more exact group:artifact:version coordinates.",
    )
    parser.add_argument("--limit", type=int, help="Limit the number of coordinates refreshed.")
    parser.add_argument("--timeout", type=int, default=8, help="Per-request timeout for artifact probing.")
    parser.add_argument("--workers", type=int, default=8, help="Number of concurrent coordinate probes.")
    parser.add_argument(
        "--include-artifacts",
        action="store_true",
        help="Also download jars/source jars/KLIB-like artifacts. Default refresh only uses .pom/.module metadata.",
    )
    parser.add_argument(
        "--skip-download",
        action="store_true",
        help="Only regenerate coordinates/index shell without probing Maven.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    reference_path = Path(args.reference)
    output_dir = Path(args.out_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    all_entries = extract_coordinates(reference_path)
    entries = list(all_entries)
    if args.coordinate:
        requested = set(args.coordinate)
        entries = [entry for entry in entries if entry["gav"] in requested]
    if args.limit:
        entries = entries[: args.limit]
    coordinates_file = output_dir / "coordinates.txt"
    write_coordinates_file(entries, coordinates_file)

    evidence_json = output_dir / "foundation_api_evidence.json"
    if not args.skip_download:
        probe = Path(__file__).resolve().with_name("foundation_api_probe.py")
        probe_out_dir = output_dir / ".refresh-tmp"
        if probe_out_dir.exists():
            shutil.rmtree(probe_out_dir)
        probe_out_dir.mkdir(parents=True, exist_ok=True)
        cmd = [
            sys.executable,
            str(probe),
            "--coordinates-file",
            str(coordinates_file),
            "--out-dir",
            str(probe_out_dir),
            "--timeout",
            str(args.timeout),
            "--workers",
            str(args.workers),
        ]
        if args.include_artifacts:
            cmd.append("--include-artifacts")
        subprocess.run(cmd, check=True)
        merge_evidence(evidence_json, probe_out_dir / "foundation_api_evidence.json")
        shutil.rmtree(probe_out_dir, ignore_errors=True)

    build_index(all_entries, evidence_json, output_dir, args.track)
    write_evidence_markdown(evidence_json, output_dir / "foundation_api_evidence.md")
    print(f"Wrote {output_dir / 'index.json'}")
    print(f"Wrote {coordinates_file}")
    if evidence_json.exists():
        print(f"Wrote {evidence_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
