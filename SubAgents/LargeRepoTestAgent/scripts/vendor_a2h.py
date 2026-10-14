"""Freeze the A2H files used by LRTA; never change the upstream repository."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

FILES = (
    "skills/source-locator/SKILL.md",
    "skills/source-locator/scripts/source_locator.py",
    "skills/source-locator/scripts/ledger_writer.py",
)


def main():
    parser = argparse.ArgumentParser(description="固定 LRTA 使用的 A2H 原始能力及文件哈希")
    parser.add_argument("a2h_root", type=Path)
    args = parser.parse_args()
    upstream = args.a2h_root.resolve()
    for name in FILES:
        if not (upstream / ".claude" / name).is_file():
            parser.error(f"缺少上游文件: {name}")
    commit = subprocess.check_output(
        ["git", "-C", str(upstream), "rev-parse", "HEAD"], text=True
    ).strip()
    changed = subprocess.check_output(
        [
            "git",
            "-C",
            str(upstream),
            "status",
            "--porcelain",
            "--",
            *[".claude/" + n for n in FILES],
        ],
        text=True,
    ).splitlines()
    target = (
        Path(__file__).resolve().parents[1] / "src/large_repo_test_agent/integrations/_vendor/a2h"
    )
    hashes = {}
    for name in FILES:
        source, destination = upstream / ".claude" / name, target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        hashes[name] = hashlib.sha256(destination.read_bytes()).hexdigest()
    manifest = {
        "schema": "lrta.a2h-native-bundle/v1",
        "upstream_project": "A2HTestAgentSkills",
        "upstream_commit": commit,
        "upstream_modified_files": changed,
        "files": hashes,
        "capabilities": ["source_anchoring"],
        "source_locator_commands": ["ledger-init", "batch-append", "mark-unmatched"],
    }
    (target / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({"path": str(target), "upstream_commit": commit, "files": len(hashes)}))


if __name__ == "__main__":
    main()
