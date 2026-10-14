"""Explicit reuse of an attested index after query-only changes."""

from __future__ import annotations

import ast
import hashlib
import subprocess
from pathlib import Path

from ..util import AgentError, atomic_json, digest, file_hash, read_json, safe_child

INDEX_INPUTS = (
    "indexing/__init__.py",
    "indexing/builder.py",
    "indexing/inventory.py",
    "indexing/parsers.py",
    "storage/__init__.py",
    "storage/database.py",
    "graph/model.py",
    "util.py",
    "__init__.py",
)


def config_index_ast(source: Path) -> str:
    return _config_index_ast((source / "config.py").read_bytes())


def _config_index_ast(content: bytes) -> str:
    nodes = []
    for node in ast.parse(content).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "EXTENSIONS" for target in node.targets
        ):
            nodes.append(ast.dump(node, include_attributes=False))
        if isinstance(node, ast.ClassDef) and node.name == "Config":
            nodes.extend(
                ast.dump(item, include_attributes=False)
                for item in node.body
                if isinstance(item, ast.FunctionDef) and item.name == "fingerprint"
            )
    return digest(nodes)


def reuse_path(config, manifest: dict) -> Path:
    return config.index_compatibility or (
        config.index_root / "compatibility" / (manifest["snapshot"] + ".json")
    )


def _packages(values):
    return {key: value for key, value in values.items() if key != "implementation"}


def _builder_index_ast(content: bytes) -> str:
    tree = ast.parse(content)
    # Freshness checks do not produce index data; all build logic must still match.
    tree.body = [
        node
        for node in tree.body
        if not (isinstance(node, ast.FunctionDef) and node.name == "assert_fresh")
    ]
    return ast.dump(tree, include_attributes=False)


def attest_reuse(config, revision: str = "HEAD") -> dict:
    from .builder import current_snapshot, toolchain
    from .inventory import inventory_fingerprint

    root = current_snapshot(config)
    manifest = read_json(root / "manifest.json")
    current = toolchain()
    source = Path(__file__).resolve().parents[1]

    def git(*args):
        try:
            return subprocess.run(
                ["git", "-C", str(source), *args],
                capture_output=True,
                check=True,
            ).stdout
        except (OSError, subprocess.CalledProcessError) as exc:
            raise AgentError(
                "index_reuse_revision", "Cannot read the index-building LRTA Git revision"
            ) from exc

    if manifest["config_fingerprint"] != config.fingerprint:
        raise AgentError("index_reuse_mismatch", "Index interpretation settings changed")
    if _packages(current) != _packages(manifest["toolchain"]):
        raise AgentError("index_reuse_mismatch", "Index parser package versions changed")
    checkout = Path(git("rev-parse", "--show-toplevel").decode().strip())
    resolved = (
        git("rev-parse", "--verify", "--end-of-options", revision + "^{commit}").decode().strip()
    )
    prefix = source.relative_to(checkout).as_posix() + "/"
    paths = (
        git("ls-tree", "-rz", "--full-tree", "--name-only", resolved, "--", prefix)
        .decode()
        .split("\0")
    )
    baseline = {
        name.removeprefix(prefix): git("show", resolved + ":" + name)
        for name in paths
        if name.endswith(".py")
    }
    implementation = digest(
        [(name, hashlib.sha256(content).hexdigest()) for name, content in sorted(baseline.items())]
    )
    if implementation != manifest["toolchain"]["implementation"]:
        raise AgentError(
            "index_reuse_revision", "LRTA revision does not match the index-building implementation"
        )
    for name in INDEX_INPUTS:
        previous = baseline.get(name)
        content = safe_child(source, name).read_bytes()
        matches = previous is not None and (
            _builder_index_ast(previous) == _builder_index_ast(content)
            if name == "indexing/builder.py"
            else previous == content
        )
        if not matches:
            raise AgentError("index_reuse_mismatch", "Index-building code changed", path=name)
    if _config_index_ast(baseline["config.py"]) != config_index_ast(source):
        raise AgentError("index_reuse_mismatch", "Index configuration interpretation changed")
    if inventory_fingerprint(config) != manifest["inventory_fingerprint"]:
        raise AgentError("stale_index", "Source checkout changed; rebuild the index")
    record = {
        "schema": "lrta.index-compatibility/v1",
        "snapshot": manifest["snapshot"],
        "manifest_sha256": file_hash(root / "manifest.json"),
        "toolchain": manifest["toolchain"],
        "config_index_ast": config_index_ast(source),
        "index_inputs": {name: file_hash(source / name) for name in INDEX_INPUTS},
        "baseline_revision": resolved,
        "verification": "git_baseline_index_inputs_packages_and_source_inventory",
    }
    path = reuse_path(config, manifest)
    atomic_json(path, record)
    verify_reuse(config, root, manifest, current)
    return {
        "ok": True,
        "snapshot": manifest["snapshot"],
        "compatibility_path": str(path),
        "baseline_revision": resolved,
        "verification": record["verification"],
        "rebuilt": False,
    }


def verify_reuse(config, root: Path, manifest: dict, current: dict) -> None:
    path = reuse_path(config, manifest)
    if not path.is_file():
        raise AgentError(
            "stale_index",
            "Index settings/toolchain changed; rebuild or attest query-only changes with: "
            "lrta index reuse --revision <index-building-LRTA-commit>",
        )
    record = read_json(path)
    source = Path(__file__).resolve().parents[1]

    if (
        record.get("schema") != "lrta.index-compatibility/v1"
        or record.get("snapshot") != manifest["snapshot"]
        or record.get("manifest_sha256") != file_hash(root / "manifest.json")
        or record.get("toolchain") != manifest["toolchain"]
        or _packages(current) != _packages(manifest["toolchain"])
        or record.get("config_index_ast") != config_index_ast(source)
        or not set(INDEX_INPUTS) <= record.get("index_inputs", {}).keys()
        or any(
            file_hash(safe_child(source, name)) != checksum
            for name, checksum in record.get("index_inputs", {}).items()
        )
    ):
        raise AgentError(
            "index_reuse_mismatch", "Index interpretation or reuse attestation changed"
        )
