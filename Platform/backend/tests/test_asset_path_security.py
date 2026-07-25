"""Regression tests for asset path security (SEC-02).

Covers every vector listed in `docs/progressive-remediation-plan-2026-07-23.md`
step 1:

- normal nested file read/write
- URL-encoded and double-encoded `..`
- absolute paths
- sibling directories sharing a prefix (`skill-copy` vs `skill`)
- symlinks pointing outside the asset root
- `subagent_name=..` and the `-master` boundary

These tests target the `utils.safe_path` resolver directly so the contract
is enforced regardless of the FastAPI routing layer.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from utils import safe_path
from utils.safe_path import (
    PathEscapeError,
    ResolvedAsset,
    UnsafeAssetNameError,
    find_asset_with_suffix,
    list_allowed_ids,
    resolve_asset,
    safe_join,
)


_HAS_SYMLINK = hasattr(os, "symlink")


def _make_root_with_skill(tmp: Path, skill_name: str = "skill") -> Path:
    """Create a Skills-style root with a single skill directory."""
    root = tmp / "Skills"
    root.mkdir()
    skill_dir = root / skill_name
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text("test skill\n", encoding="utf-8")
    (skill_dir / "nested").mkdir()
    (skill_dir / "nested" / "deep.md").write_text("deep\n", encoding="utf-8")
    return root


def _make_root_with_subagent(tmp: Path, subagent_name: str = "AutoTestAgent") -> Path:
    """Create a SubAgents-style root with a single subagent directory and its
    `-master` sibling."""
    root = tmp / "SubAgents"
    root.mkdir()
    sub_dir = root / f"{subagent_name}-master"
    sub_dir.mkdir()
    (sub_dir / "README.md").write_text("subagent\n", encoding="utf-8")
    return root


class TestAssetNameValidation(unittest.TestCase):
    def test_empty_name_rejected(self):
        with self.assertRaises(UnsafeAssetNameError):
            safe_path._validate_asset_name("")

    def test_dot_rejected(self):
        with self.assertRaises(UnsafeAssetNameError):
            safe_path._validate_asset_name(".")

    def test_dotdot_rejected(self):
        with self.assertRaises(UnsafeAssetNameError):
            safe_path._validate_asset_name("..")

    def test_path_separator_rejected(self):
        for sep in ("/", "\\", os.sep):
            with self.subTest(sep=sep):
                with self.assertRaises(UnsafeAssetNameError):
                    safe_path._validate_asset_name(f"prefix{sep}suffix")

    def test_absolute_path_rejected(self):
        for abs_path in ("/etc/passwd", "C:\\Windows\\System32", "/etc"):
            with self.subTest(abs_path=abs_path):
                with self.assertRaises(UnsafeAssetNameError):
                    safe_path._validate_asset_name(abs_path)

    def test_null_byte_rejected(self):
        with self.assertRaises(UnsafeAssetNameError):
            safe_path._validate_asset_name("skill\x00name")

    def test_plain_name_accepted(self):
        # Should not raise.
        safe_path._validate_asset_name("android-to-kmp")
        safe_path._validate_asset_name("AutoTestAgent")


class TestResolveAsset(unittest.TestCase):
    def test_normal_skill_resolution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root_with_skill(Path(tmp))
            asset = resolve_asset(root, "skill")
            self.assertTrue(asset.directory.is_dir())
            self.assertEqual(asset.directory.name, "skill")

    def test_nonexistent_skill_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root_with_skill(Path(tmp))
            with self.assertRaises(UnsafeAssetNameError):
                resolve_asset(root, "does-not-exist")

    def test_dotdot_in_skill_name_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root_with_skill(Path(tmp))
            with self.assertRaises(UnsafeAssetNameError):
                resolve_asset(root, "..")

    def test_nested_path_in_skill_name_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root_with_skill(Path(tmp))
            with self.assertRaises(UnsafeAssetNameError):
                resolve_asset(root, "migration/../skill")

    def test_absolute_skill_name_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root_with_skill(Path(tmp))
            with self.assertRaises(UnsafeAssetNameError):
                resolve_asset(root, "/etc/passwd")


class TestSiblingPrefixAttack(unittest.TestCase):
    """Reproduces the SEC-02 sibling-prefix bug from `routes/skills.py:117`.

    Old code used `str(target).startswith(str(skill_dir.resolve()))`, so a
    target under `/x/skill-copy` was treated as inside `/x/skill`.
    """

    def test_sibling_with_shared_prefix_not_confused(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            root = tmp_path / "Skills"
            root.mkdir()
            (root / "skill").mkdir()
            (root / "skill" / "real.md").write_text("real\n", encoding="utf-8")
            (root / "skill-copy").mkdir()
            (root / "skill-copy" / "impostor.md").write_text(
                "impostor\n", encoding="utf-8"
            )

            # Resolve the legitimate `skill` asset.
            asset = resolve_asset(root, "skill")

            # Trying to read from the sibling `skill-copy` via `..` must fail
            # at the name-validation layer (the `..` is rejected before any
            # path resolution). Either UnsafeAssetNameError or PathEscapeError
            # is acceptable — both block the attack; we accept ValueError.
            with self.assertRaises(ValueError):
                safe_join(asset, "../skill-copy/impostor.md")

            # The same impostor file reached without `..` (impossible without
            # a real sibling dir lookup) does not exist inside `skill`, so
            # safe_join still returns a path that is inside the asset dir but
            # the file does not exist — that is the caller's responsibility.
            joined = safe_join(asset, "impostor.md")
            self.assertFalse(joined.exists())
            self.assertEqual(joined.parent, asset.directory)

    def test_sibling_directory_direct_resolution_independent(self):
        """Resolving `skill-copy` directly is fine; it does not become `skill`."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            root = tmp_path / "Skills"
            root.mkdir()
            (root / "skill").mkdir()
            (root / "skill-copy").mkdir()
            (root / "skill-copy" / "f.md").write_text("x\n", encoding="utf-8")

            asset_copy = resolve_asset(root, "skill-copy")
            self.assertEqual(asset_copy.directory.name, "skill-copy")
            self.assertTrue(safe_join(asset_copy, "f.md").is_file())


class TestSafeJoin(unittest.TestCase):
    def test_normal_nested_file_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root_with_skill(Path(tmp))
            asset = resolve_asset(root, "skill")
            joined = safe_join(asset, "nested/deep.md")
            self.assertTrue(joined.is_file())
            self.assertEqual(joined.read_text(encoding="utf-8"), "deep\n")

    def test_trailing_slash_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root_with_skill(Path(tmp))
            asset = resolve_asset(root, "skill")
            with self.assertRaises(UnsafeAssetNameError):
                safe_join(asset, "nested/")

    def test_dotdot_in_relative_path_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root_with_skill(Path(tmp))
            asset = resolve_asset(root, "skill")
            with self.assertRaises(UnsafeAssetNameError):
                safe_join(asset, "../outside.md")

    def test_absolute_relative_path_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root_with_skill(Path(tmp))
            asset = resolve_asset(root, "skill")
            with self.assertRaises(UnsafeAssetNameError):
                safe_join(asset, "/etc/passwd")

    def test_empty_relative_path_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root_with_skill(Path(tmp))
            asset = resolve_asset(root, "skill")
            with self.assertRaises(UnsafeAssetNameError):
                safe_join(asset, "")


class TestUrlEncodedTraversal(unittest.TestCase):
    """FastAPI decodes URL-encoded path parameters once before calling the
    route function. A double-encoded `%252e%252e` becomes `%2e%2e` after one
    decode, which is the literal string `%2e%2e` — not a valid directory name
    and not `..`. The resolver must reject it because the directory does not
    exist, NOT accidentally treat it as `..`."""

    def test_single_decoded_dotdot_rejected(self):
        # After FastAPI decodes `%2e%2e` once, the route sees `..`.
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root_with_skill(Path(tmp))
            with self.assertRaises(UnsafeAssetNameError):
                resolve_asset(root, "..")

    def test_double_decoded_remains_literal_rejected(self):
        # `%252e%252e` decodes once to `%2e%2e` — literal `%2e%2e` chars.
        # This is not `..`, but it is also not a real asset directory.
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root_with_skill(Path(tmp))
            with self.assertRaises(UnsafeAssetNameError):
                resolve_asset(root, "%2e%2e")

    def test_url_encoded_separator_in_name_rejected(self):
        # `%2f` decodes to `/`. After FastAPI decode, name contains `/`.
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root_with_skill(Path(tmp))
            with self.assertRaises(UnsafeAssetNameError):
                resolve_asset(root, "skill%2f..")


@unittest.skipUnless(_HAS_SYMLINK, "symlink not supported on this platform")
class TestSymlinkEscape(unittest.TestCase):
    def _create_symlink(self, target: Path, link: Path) -> None:
        # symlinketo -> link points to target.
        os.symlink(target, link)

    def test_symlink_inside_target_rejected_when_outside_root(self):
        with tempfile.TemporaryDirectory() as tmp_outside, tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp_outside) / "secret.txt"
            outside.write_text("secret\n", encoding="utf-8")

            root = _make_root_with_skill(Path(tmp))
            asset = resolve_asset(root, "skill")
            # Place a symlink inside the skill dir that points outside root.
            link_path = asset.directory / "escape.md"
            self._create_symlink(outside, link_path)

            # Resolving the symlink target must reject the escape.
            with self.assertRaises(PathEscapeError):
                asset.assert_within_root(link_path)

    def test_symlinked_skill_directory_pointing_outside_rejected(self):
        with tempfile.TemporaryDirectory() as tmp_outside, tempfile.TemporaryDirectory() as tmp:
            outside_target = Path(tmp_outside) / "stolen-skill"
            outside_target.mkdir()
            (outside_target / "SKILL.md").write_text(
                "stolen\n", encoding="utf-8"
            )

            root = Path(tmp) / "Skills"
            root.mkdir()
            link_to_outside = root / "leak"
            os.symlink(outside_target, link_to_outside)

            # `list_allowed_ids` must skip the symlinked dir that escapes root.
            allowed = list(list_allowed_ids(root))
            self.assertNotIn("leak", allowed)

            # Direct resolution must reject the symlinked dir.
            with self.assertRaises(PathEscapeError):
                resolve_asset(root, "leak")


class TestSubagentMasterBoundary(unittest.TestCase):
    """The `-master` suffix is a special case in `routes/subagents.py`.

    A request with `subagent_name=".."` would previously make the candidate
    directory the parent of SUBAGENTS_DIR. The new resolver must reject any
    such traversal, and must still resolve `AutoTestAgent` to its
    `AutoTestAgent-master` directory without confusion.
    """

    def test_subagent_dotdot_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root_with_subagent(Path(tmp))
            with self.assertRaises(UnsafeAssetNameError):
                resolve_asset(root, "..")

    def test_subagent_with_separator_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root_with_subagent(Path(tmp))
            with self.assertRaises(UnsafeAssetNameError):
                resolve_asset(root, ".." + os.sep + "elsewhere")

    def test_subagent_master_directory_resolvable_directly(self):
        # The new resolver requires the *exact* name; `-master` must be passed
        # explicitly by the caller. The SubAgents route will translate the
        # bare name to its `-master` sibling before calling resolve_asset.
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root_with_subagent(Path(tmp))
            asset = resolve_asset(root, "AutoTestAgent-master")
            self.assertEqual(asset.directory.name, "AutoTestAgent-master")

    def test_subagent_bare_name_without_master_does_not_resolve(self):
        # If the route does not append `-master`, the bare name does not exist.
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root_with_subagent(Path(tmp))
            with self.assertRaises(UnsafeAssetNameError):
                resolve_asset(root, "AutoTestAgent")


class TestListAllowedIds(unittest.TestCase):
    def test_empty_root_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Empty"
            self.assertEqual(list(list_allowed_ids(root)), [])

    def test_hidden_directories_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Skills"
            root.mkdir()
            (root / ".hidden").mkdir()
            (root / "visible").mkdir()
            allowed = list(list_allowed_ids(root))
            self.assertEqual(allowed, ["visible"])

    def test_files_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Skills"
            root.mkdir()
            (root / "not_a_dir.txt").write_text("x\n", encoding="utf-8")
            (root / "real_dir").mkdir()
            allowed = list(list_allowed_ids(root))
            self.assertEqual(allowed, ["real_dir"])


class TestFindAssetWithSuffix(unittest.TestCase):
    """Covers the SubAgent `-master` lookup that previously allowed `..`
    to traverse above SUBAGENTS_DIR (SEC-02 in `routes/subagents.py:11-24`).
    """

    def _make_root(self, tmp: Path, subagent_dir_name: str) -> Path:
        root = tmp / "SubAgents"
        root.mkdir()
        sub = root / subagent_dir_name
        sub.mkdir()
        (sub / "README.md").write_text("sub\n", encoding="utf-8")
        return root

    def test_dotdot_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_root(Path(tmp), "AutoTestAgent-master")
            self.assertIsNone(find_asset_with_suffix(root, ".."))

    def test_separator_in_name_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_root(Path(tmp), "AutoTestAgent-master")
            self.assertIsNone(
                find_asset_with_suffix(root, ".." + os.sep + "elsewhere")
            )

    def test_exact_master_name_resolves(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_root(Path(tmp), "AutoTestAgent-master")
            asset = find_asset_with_suffix(root, "AutoTestAgent-master")
            assert asset is not None
            self.assertEqual(asset.directory.name, "AutoTestAgent-master")

    def test_bare_name_appends_master_suffix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_root(Path(tmp), "AutoTestAgent-master")
            asset = find_asset_with_suffix(root, "AutoTestAgent")
            assert asset is not None
            self.assertEqual(asset.directory.name, "AutoTestAgent-master")

    def test_case_insensitive_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_root(Path(tmp), "AutoTestAgent-master")
            asset = find_asset_with_suffix(root, "autotestagent")
            assert asset is not None
            self.assertEqual(asset.directory.name, "AutoTestAgent-master")

    def test_nonexistent_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_root(Path(tmp), "AutoTestAgent-master")
            self.assertIsNone(find_asset_with_suffix(root, "does-not-exist"))

    def test_absolute_name_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_root(Path(tmp), "AutoTestAgent-master")
            self.assertIsNone(find_asset_with_suffix(root, "/etc/passwd"))


if __name__ == "__main__":
    unittest.main()
