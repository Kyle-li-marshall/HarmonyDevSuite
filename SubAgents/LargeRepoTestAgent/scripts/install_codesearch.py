"""Install the reviewed upstream archive outside the application package."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from large_repo_test_agent.backends.codesearch import UPSTREAM, UPSTREAM_COMMIT
from large_repo_test_agent.backends.codesearch_patches import apply_patches
from large_repo_test_agent.util import AgentError, atomic_json, file_hash, json_text

ARCHIVE_SHA256 = "37806154bce8bc2365f885bda09dff2a9ac112f34357fe7dcaca08ce0acdc700"


def main():
    parser = argparse.ArgumentParser(
        description="Install pinned CodeSearch CLI, without model services"
    )
    parser.add_argument(
        "--prefix", type=Path, default=Path(__file__).resolve().parents[1] / ".tools/codesearch"
    )
    args = parser.parse_args()
    root = args.prefix.resolve()
    source = root / "upstream"
    root.mkdir(parents=True, exist_ok=True)
    if not source.exists():
        subprocess.run(["git", "clone", "--no-checkout", UPSTREAM, str(source)], check=True)
    origin = subprocess.check_output(
        ["git", "-C", str(source), "remote", "get-url", "origin"], text=True
    ).strip()
    if origin != UPSTREAM:
        raise AgentError(
            "installer_source_mismatch", "Existing upstream checkout has a different origin"
        )
    subprocess.run(["git", "-C", str(source), "fetch", "origin", UPSTREAM_COMMIT], check=True)
    archive = root / "codesearch-0.1.0.tgz"
    with archive.open("wb") as stream:
        subprocess.run(
            ["git", "-C", str(source), "show", UPSTREAM_COMMIT + ":codesearch-0.1.0.tgz"],
            stdout=stream,
            check=True,
        )
    if file_hash(archive) != ARCHIVE_SHA256:
        raise AgentError(
            "installer_archive_mismatch", "CodeSearch archive hash differs from reviewed input"
        )
    subprocess.run(
        ["npm", "install", "--prefix", str(root), str(archive), "--no-audit", "--no-fund"],
        check=True,
    )
    patches = apply_patches(root / "node_modules/codesearch")
    executable = root / "node_modules/codesearch/dist/cli/index.js"
    subprocess.run(["node", str(executable), "--help"], check=True, stdout=subprocess.DEVNULL)
    result = {
        "upstream": UPSTREAM,
        "commit": UPSTREAM_COMMIT,
        "archive_sha256": ARCHIVE_SHA256,
        "command": ["node", str(executable)],
        "semantic_services_installed": False,
        "patches": patches,
    }
    atomic_json(root / "installation.json", result)
    print(json_text(result))


if __name__ == "__main__":
    main()
