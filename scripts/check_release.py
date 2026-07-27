#!/usr/bin/env python3
"""Validate the small set of release metadata that must stay consistent."""
from __future__ import annotations

import json
import os
import re
import tomllib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SEMVER = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?$")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def check_version() -> None:
    pyproject = tomllib.loads(
        (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )
    project = pyproject["project"]
    version = project.get("version", "")
    require(bool(SEMVER.fullmatch(version)), f"invalid project.version: {version!r}")
    require("dynamic" not in project, "pyproject has a second version mechanism")
    uv_lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    locked_project = next(
        (
            package
            for package in uv_lock["package"]
            if package.get("name") == project["name"]
        ),
        None,
    )
    require(locked_project is not None, "uv.lock omits the root project")
    require(
        locked_project["version"] == version,
        "uv.lock root project version is stale",
    )
    package = json.loads(
        (ROOT / "Platform/frontend/package.json").read_text(encoding="utf-8")
    )
    require(
        "version" not in package,
        "private frontend package contains a second version",
    )
    lock = json.loads(
        (ROOT / "Platform/frontend/package-lock.json").read_text(
            encoding="utf-8"
        )
    )
    require(
        "version" not in lock,
        "frontend lock contains a second top-level version",
    )
    require(
        "version" not in lock["packages"][""],
        "frontend lock root contains a second version",
    )
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    require(
        f"当前发布版本：`{version}`" in readme,
        "README current version is stale",
    )
    application = (
        ROOT / "Platform/backend/application.py"
    ).read_text(encoding="utf-8")
    vite = (
        ROOT / "Platform/frontend/vite.config.ts"
    ).read_text(encoding="utf-8")
    require("get_version()" in application, "FastAPI does not read pyproject")
    require('"version": app_version' in application, "health omits version")
    require("../../pyproject.toml" in vite, "Vite does not inject project.version")
    if os.environ.get("GITHUB_REF_TYPE") == "tag":
        require(
            os.environ.get("GITHUB_REF_NAME") == f"v{version}",
            "release tag does not match project.version",
        )


def check_license_and_notice() -> None:
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    for section in range(1, 10):
        require(
            f"   {section}." in license_text,
            f"Apache license section {section} is missing",
        )
    require(
        "END OF TERMS AND CONDITIONS" in license_text
        and "APPENDIX: How to apply the Apache License" in license_text,
        "root Apache license is incomplete",
    )
    notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
    for referenced in re.findall(r"`([^`]+)`", notice):
        require(
            (ROOT / referenced.rstrip("/")).exists(),
            f"NOTICE references missing path: {referenced}",
        )


def main() -> int:
    check_version()
    check_license_and_notice()
    print("release metadata checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
