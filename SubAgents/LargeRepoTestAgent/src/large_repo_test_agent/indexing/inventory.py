from __future__ import annotations

import fnmatch
import hashlib
import os
import stat
import subprocess
from pathlib import Path

from ..config import EXTENSIONS, Config
from ..telemetry import measured
from ..util import AgentError, json_text

BUILD_MARKERS = (
    "build.gradle",
    "build.gradle.kts",
    "pom.xml",
    "package.json",
    "CMakeLists.txt",
    "oh-package.json5",
    "BUILD",
    "BUILD.bazel",
    "Cargo.toml",
    "pyproject.toml",
)


def git_head(root: Path) -> str | None:
    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True
    )
    return result.stdout.strip() if result.returncode == 0 else None


def is_git_root(root: Path) -> bool:
    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--show-toplevel"], capture_output=True, text=True
    )
    return result.returncode == 0 and Path(result.stdout.strip()).resolve() == root.resolve()


def nul_records(args: list[str]):
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        pending = b""
        assert process.stdout is not None
        while chunk := process.stdout.read(65536):
            parts = (pending + chunk).split(b"\0")
            pending = parts.pop()
            yield from (part.decode("utf-8", "surrogateescape") for part in parts)
        if pending:
            raise AgentError("inventory_failed", "Incomplete Git inventory")
        if process.wait() != 0:
            raise AgentError("inventory_failed", "Git inventory command failed")


class Inventory:
    def __init__(self, config: Config):
        self.config = config
        self.modules: dict[str, str] = {}

    def excluded(self, relative: str) -> bool:
        path = Path(relative)
        absolute = self.config.repo_path / relative
        if absolute == self.config.runtime_dir or absolute.is_relative_to(self.config.runtime_dir):
            return True
        return any(
            fnmatch.fnmatchcase(relative, pattern)
            or any(fnmatch.fnmatchcase(part, pattern) for part in path.parts)
            for pattern in self.config.exclude
        )

    def module(self, relative: str) -> str:
        for prefix, name in sorted(self.config.modules.items(), key=lambda item: -len(item[0])):
            if relative == prefix or relative.startswith(prefix.rstrip("/") + "/"):
                return name
        parent = Path(relative).parent
        key = parent.as_posix()
        if key not in self.modules:
            found = None
            for candidate in (parent, *parent.parents):
                if candidate == Path("."):
                    break
                if any(
                    (self.config.repo_path / candidate / marker).is_file()
                    for marker in BUILD_MARKERS
                ):
                    found = candidate.as_posix()
                    break
            self.modules[key] = found or (
                Path(relative).parts[0] if len(Path(relative).parts) > 1 else "."
            )
        return self.modules[key]

    def paths(self, root: Path | None = None, prefix: str = ""):
        root = root or self.config.repo_path
        if is_git_root(root):
            for record in nul_records(["git", "-C", str(root), "ls-files", "--stage", "-z"]):
                header, relative = record.split("\t", 1)
                mode, commit, stage = header.split()
                path = prefix + relative
                if stage != "0":
                    raise AgentError("merge_conflict", f"Unmerged file: {path}")
                if mode == "160000":
                    yield path, "submodule:" + commit
                    if not self.excluded(path) and is_git_root(root / relative):
                        yield from self.paths(root / relative, path + "/")
                else:
                    yield path, mode
            if self.config.include_untracked:
                for relative in nul_records(
                    ["git", "-C", str(root), "ls-files", "--others", "--exclude-standard", "-z"]
                ):
                    yield prefix + relative, "untracked"
        else:
            yield from self.walk(root, prefix)

    def walk(self, root: Path, prefix: str):
        try:
            with os.scandir(root) as entries:
                for entry in sorted(entries, key=lambda e: e.name):
                    relative = prefix + entry.name
                    if entry.is_dir(follow_symlinks=False):
                        if not self.excluded(relative):
                            yield from self.walk(Path(entry.path), relative + "/")
                    else:
                        yield relative, "filesystem"
        except OSError as exc:
            raise AgentError("inventory_failed", f"Cannot list {root}: {exc}") from exc

    def records(self):
        for relative, mode in self.paths():
            if any(0xDC80 <= ord(char) <= 0xDCFF for char in relative):
                raise AgentError("unsupported_path", "Repository paths must be valid UTF-8")
            path = self.config.repo_path / relative
            row = {
                "path": relative,
                "module": self.module(relative),
                "shard": int(hashlib.sha256(relative.encode()).hexdigest()[:8], 16)
                % self.config.shard_count,
                "language": EXTENSIONS.get(path.suffix.lower()),
                "size": 0,
                "mtime_ns": 0,
                "ctime_ns": 0,
                "mode": mode,
                "sha256": None,
                "status": "pending",
                "detail": "",
            }
            if mode.startswith("submodule:"):
                head = git_head(path) if is_git_root(path) else None
                row.update(status="submodule" if head else "missing_submodule", detail=head or "")
            elif self.excluded(relative):
                # Excluded build/cache mutations must not invalidate source snapshots.
                row.update(status="excluded")
            else:
                try:
                    info = path.lstat()
                    row.update(
                        size=info.st_size, mtime_ns=info.st_mtime_ns, ctime_ns=info.st_ctime_ns
                    )
                    if path.resolve() != path.absolute() or not stat.S_ISREG(info.st_mode):
                        row.update(status="nonregular", detail="Symlinks are not followed")
                    elif not row["language"]:
                        row.update(status="unsupported", detail="No configured source reader")
                    elif info.st_size > self.config.max_file_bytes:
                        row.update(status="oversized", detail="Exceeds max_file_bytes")
                except OSError as exc:
                    row.update(status="unreadable", detail=str(exc))
            yield row


def stat_identity(row: dict) -> tuple:
    return tuple(row[key] for key in ("path", "size", "mtime_ns", "ctime_ns", "mode"))


@measured("index.inventory_verify")
def inventory_fingerprint(config: Config) -> str:
    # Order-independent digest, so Git's tracked/untracked ordering is irrelevant.
    accumulator = 0
    count = 0
    for row in Inventory(config).records():
        if row["status"] == "excluded":
            continue
        value = [*stat_identity(row), row["detail"] if row["mode"].startswith("submodule:") else ""]
        accumulator ^= int(hashlib.sha256(json_text(value).encode()).hexdigest(), 16)
        count += 1
    return hashlib.sha256(
        json_text([git_head(config.repo_path), count, accumulator]).encode()
    ).hexdigest()
