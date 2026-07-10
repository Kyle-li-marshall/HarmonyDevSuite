from __future__ import annotations

import hashlib
import re
from pathlib import Path


class NodeBoundaryService:
    IGNORED_DIRS = {
        ".git", ".gradle", ".idea", ".kotlin", ".a2c", "build",
        "node_modules", "oh_modules", "test_pipeline_outputs",
    }
    SOURCE_SUFFIXES = {
        ".kt", ".kts", ".java", ".ets", ".ts", ".js", ".c", ".cc",
        ".cpp", ".h", ".hpp", ".xml", ".json", ".json5", ".toml",
        ".properties", ".gradle",
    }
    ROOT_CONFIG_NAMES = {
        "settings.gradle", "settings.gradle.kts", "build.gradle",
        "build.gradle.kts", "gradle.properties", "libs.versions.toml",
        "oh-package.json5", "build-profile.json5",
    }

    def snapshot_target_sources(self, target_root: Path) -> dict[str, str]:
        target_root = target_root.expanduser().resolve()
        snapshot: dict[str, str] = {}
        if not target_root.is_dir():
            return snapshot
        for path in target_root.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(target_root)
            if any(part in self.IGNORED_DIRS for part in relative.parts):
                continue
            if path.suffix.lower() not in self.SOURCE_SUFFIXES and path.name not in self.ROOT_CONFIG_NAMES:
                continue
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            snapshot[relative.as_posix()] = f"{path.stat().st_size}:{digest}"
        return snapshot

    @staticmethod
    def changed_files(before: dict[str, str], after: dict[str, str]) -> list[str]:
        return sorted(
            path for path in set(before) | set(after)
            if before.get(path) != after.get(path)
        )

    @staticmethod
    def forbidden_analysis_command(line: str) -> str | None:
        normalized = line.lower()
        if re.search(r"(?:\./)?gradlew?\b[^\n]*(?:assemble|build|publish|compile|test)", normalized):
            return "gradle-build"
        if re.search(r"\bohpm\b[^\n]*(?:install|update)", normalized):
            return "ohpm"
        if re.search(r"\bhvigor(?:w)?(?:\.js)?\b", normalized):
            return "hvigor"
        if re.search(r"\bhdc\b[^\n]*\binstall\b", normalized):
            return "hdc-install"
        return None
