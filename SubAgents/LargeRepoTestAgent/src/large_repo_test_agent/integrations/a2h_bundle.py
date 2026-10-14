"""Load the pinned upstream files and construct explicit runtime adaptations."""

from __future__ import annotations

import shutil
from pathlib import Path

from ..util import AgentError, atomic_json, file_hash, read_json

BUNDLE = Path(__file__).parent / "_vendor/a2h"


def verify_bundle(root=BUNDLE):
    manifest = read_json(root / "manifest.json")
    for name, checksum in manifest["files"].items():
        path = root / name
        if not path.is_file() or file_hash(path) != checksum:
            raise AgentError("a2h_bundle_changed", "Pinned upstream file differs", path=name)
    return manifest


def adapter_skills():
    packaged = Path(__file__).resolve().parents[1] / "_skills"
    checkout = Path(__file__).resolve().parents[3] / ".claude/skills"
    for candidate in (packaged, checkout):
        if (candidate / "a2h-case-binding/SKILL.md").is_file():
            return candidate
    raise AgentError(
        "a2h_adapter_missing", "Binding Skill resources are missing from this installation"
    )


def plugin(root):
    """Copy the immutable native binding subset and the packaged adapter resources."""
    manifest = verify_bundle()
    destination = root / "plugin"
    shutil.copytree(BUNDLE / "skills", destination / "skills")
    skills = adapter_skills()
    shutil.copytree(skills / "a2h-case-binding", destination / "skills/a2h-case-binding")
    reference = destination / "skills/a2h-case-binding/references/evidence_contract.md"
    reference.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(skills / "large-repo-test/references/evidence_contract.md", reference)
    atomic_json(
        destination / ".claude-plugin/plugin.json",
        {
            "name": "lrta-a2h",
            "version": "0.2.0",
            "description": "A2H 原始能力与 LRTA 手工用例适配",
            "author": {"name": "LargeRepoTestAgent"},
        },
    )
    atomic_json(root / "upstream.json", {**manifest, "adapter_mode": "manual_case_binding"})
    return destination
