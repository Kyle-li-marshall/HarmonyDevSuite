"""Safe path resolution for asset directories.

Closes path-traversal risks documented in SEC-02 of the engineering assessment.
Existing routes used raw string concatenation and `str.startswith` checks that
allowed `..`, encoded traversal, sibling directories with a shared prefix
(`/x/skill-copy` was treated as inside `/x/skill`), and symlink escapes.

This module is the single resolver for Skill and SubAgent asset paths.
Rules:

1. Asset identifiers (`category`, `skill_name`, `subagent_name`) must be plain
   names that already exist as direct children of the allowed root after server
   scan. They must not contain `.`, `..`, path separators, NULL bytes, or be
   absolute paths.
2. Final target path is `resolve()`-ed and must be `relative_to` the
   `resolve()`-d allowed root.
3. Symlinks at the final target or any parent escaping the root are rejected.
4. String-prefix comparison is forbidden; only `Path.relative_to` / equivalent
   structural checks are used.

The resolver returns a `ResolvedAsset` that the caller uses for subsequent IO.
It never returns a path that escapes the allowed root.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

# Characters and substrings that must never appear in an asset identifier.
_FORBIDDEN_NAME_FRAGMENTS = ("..", "/", "\\", os.sep, os.altsep or "", "\x00")


class UnsafeAssetNameError(ValueError):
    """Raised when an asset identifier contains forbidden characters or fragments."""


class PathEscapeError(ValueError):
    """Raised when a resolved path or symlink escapes the allowed root."""


@dataclass(frozen=True)
class ResolvedAsset:
    """A resolved asset directory together with its allowed root.

    `directory` is the asset's own directory; `root` is the parent asset root
    (e.g. SKILLS_DIR or SUBAGENTS_DIR). Both are absolute and `resolve()`-d.
    """

    root: Path
    directory: Path

    def assert_within_root(self, target: Path) -> Path:
        """Verify that `target` (resolved) is inside `root`; return resolved path.

        Rejects symlink escapes both at the final path and at any parent.
        """
        root = self.root
        try:
            root_rel = root.relative_to(root)
        except ValueError:  # pragma: no cover - root is always inside itself
            raise PathEscapeError("invalid root")

        resolved_target = target.resolve()
        # relative_to raises ValueError if not inside root; that is the only
        # structural check we need — no string prefix comparison.
        try:
            resolved_target.relative_to(root)
        except ValueError as exc:
            raise PathEscapeError(
                f"target {target} escapes asset root {root}"
            ) from exc

        # Defence in depth: if `target` itself is a symlink that points
        # outside root, resolve() already moved it. If any *parent* of the
        # unresolved target is a symlink chain that escapes, resolve() also
        # moves it. The relative_to check above catches both. We additionally
        # reject when the *unresolved* target's parents contain symlinks that
        # point outside root, which the relative_to check on the resolved
        # path already handles. No further check needed.
        return resolved_target


def validate_path_segment(name: str) -> None:
    """Validate that `name` is a single safe path segment.

    Rejects empty names, names with `..`, path separators (POSIX or
    Windows), NULL bytes, or names that are absolute paths. Used by both
    asset resolution and task/node directory creation so that task_id and
    node.id cannot escape their allowed roots.
    """
    if not name:
        raise UnsafeAssetNameError("path segment must not be empty")

    if os.path.isabs(name):
        raise UnsafeAssetNameError(f"path segment must not be absolute: {name!r}")

    for fragment in _FORBIDDEN_NAME_FRAGMENTS:
        if not fragment:
            continue
        if fragment in name:
            raise UnsafeAssetNameError(
                f"path segment {name!r} contains forbidden fragment {fragment!r}"
            )

    if name == ".":
        raise UnsafeAssetNameError("path segment must not be '.'")


# Backward-compatible alias for existing callers.
_validate_asset_name = validate_path_segment


def _existing_child(root: Path, name: str) -> Path:
    """Return the resolved child of `root` named `name`, requiring it to exist
    as a direct child directory after `resolve()`.

    Validates the name first, then ensures that the resolved candidate is a
    direct child of the resolved root. This blocks sibling-prefix attacks
    (`skill-copy` vs `skill`) and traversal via `..` even when the literal
    name would otherwise pass.
    """
    _validate_asset_name(name)
    resolved_root = root.resolve()
    candidate = (resolved_root / name).resolve()

    try:
        candidate.relative_to(resolved_root)
    except ValueError as exc:
        raise PathEscapeError(
            f"asset {name!r} resolves outside root {resolved_root}"
        ) from exc

    # Require a *direct* child: exactly one path component added.
    rel = candidate.relative_to(resolved_root)
    if len(rel.parts) != 1:
        raise PathEscapeError(
            f"asset name {name!r} must be a direct child of root, got {rel}"
        )

    if not candidate.is_dir():
        raise UnsafeAssetNameError(
            f"asset directory does not exist: {name!r}"
        )

    return candidate


def resolve_asset(root: Path, *name_parts: str) -> ResolvedAsset:
    """Resolve an asset directory under `root` from validated name parts.

    `name_parts` is the ordered list of asset identifiers (e.g.
    `("android-to-kmp",)` for a root skill, or `("migration", "android-to-kmp")`
    for a grouped skill). Each part is validated independently, and the final
    resolved directory must be a descendant of the resolved root.

    Returns a `ResolvedAsset` carrying the root and the asset directory, both
    `resolve()`-d. The caller uses `ResolvedAsset.assert_within_root(target)`
    to verify any further file path under this asset.
    """
    if not name_parts:
        raise UnsafeAssetNameError("at least one name part is required")

    resolved_root = root.resolve()
    candidate = resolved_root
    for part in name_parts:
        candidate = _existing_child(candidate, part)

    return ResolvedAsset(root=resolved_root, directory=candidate)


def safe_join(asset: ResolvedAsset, relative_path: str) -> Path:
    """Join `relative_path` onto `asset.directory` and verify it stays inside root.

    Used for file reads/writes inside an already-resolved asset. The relative
    path may contain subdirectories; each component must be a plain name.
    """
    if not relative_path:
        raise UnsafeAssetNameError("relative path must not be empty")

    if os.path.isabs(relative_path):
        raise UnsafeAssetNameError(
            f"relative path must not be absolute: {relative_path!r}"
        )

    # Reject trailing slashes — they are ambiguous on POSIX vs Windows and
    # can hide traversal in some clients. Path() strips them, so we check
    # the raw string before Path() normalises it away.
    if relative_path.endswith(("/", "\\")):
        raise UnsafeAssetNameError(
            f"relative path must not end with a separator: {relative_path!r}"
        )

    # Reject any path component that is `..` or contains a separator inside
    # a single component. Normalise via Path and check each part.
    parts = Path(relative_path).parts
    for part in parts:
        # Empty parts (from leading/trailing slashes or `//`) are suspicious.
        if not part:
            raise UnsafeAssetNameError(
                f"relative path has empty component: {relative_path!r}"
            )
        for fragment in _FORBIDDEN_NAME_FRAGMENTS:
            if not fragment:
                continue
            if fragment in part:
                raise UnsafeAssetNameError(
                    f"relative path component {part!r} contains forbidden "
                    f"fragment {fragment!r}"
                )

    target = asset.directory / relative_path
    return asset.assert_within_root(target)


def list_allowed_ids(root: Path) -> Iterable[str]:
    """Return the set of valid direct-child asset IDs under `root`.

    Used by callers that want to enumerate the server-side asset index before
    attempting resolution. Each returned name is a plain, validated ID.
    """
    if not root.exists():
        return []
    resolved_root = root.resolve()
    names = []
    for entry in sorted(resolved_root.iterdir()):
        if not entry.is_dir():
            continue
        if entry.name.startswith("."):
            continue
        # Skip symlinked directories that point outside root.
        try:
            entry.resolve().relative_to(resolved_root)
        except ValueError:
            continue
        # Only direct children whose resolved path is still inside root.
        if len(entry.resolve().relative_to(resolved_root).parts) == 1:
            names.append(entry.name)
    return names


def find_asset_with_suffix(
    root: Path, name: str, suffix: str = "-master"
) -> "ResolvedAsset | None":
    """Resolve an asset by trying `name`, then `name + suffix`, then a
    case-insensitive match against existing children.

    Used by SubAgents lookup where the user-supplied name may omit a
    `-master` suffix. The candidate list is validated through the safe path
    resolver, so `..`, separators, absolute paths, and sibling-prefix
    attacks are rejected before any directory is read.

    Returns None if the name is invalid or no matching asset exists.
    """
    try:
        _validate_asset_name(name)
    except UnsafeAssetNameError:
        return None

    candidates = [name]
    if not name.endswith(suffix):
        candidates.append(f"{name}{suffix}")

    lowered = name.lower()
    lowered_candidates = {lowered, f"{lowered}{suffix}"}

    allowed = list(list_allowed_ids(root))

    for candidate_name in candidates:
        if candidate_name in allowed:
            try:
                return resolve_asset(root, candidate_name)
            except (UnsafeAssetNameError, PathEscapeError):
                continue

    for existing in allowed:
        if existing.lower() in lowered_candidates:
            try:
                return resolve_asset(root, existing)
            except (UnsafeAssetNameError, PathEscapeError):
                continue

    return None
