"""Smoke-test an installed wheel with example data and a synthetic model host."""

from __future__ import annotations

import argparse
import json
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

import large_repo_test_agent
from large_repo_test_agent.integrations import a2h_bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codesearch", type=Path, help="Installed CodeSearch CLI JavaScript file")
    args = parser.parse_args()
    checkout = Path(__file__).resolve().parents[1]
    package = Path(large_repo_test_agent.__file__).resolve().parent
    if package.is_relative_to(checkout):
        raise SystemExit("Run with an installed wheel, not the checkout's editable installation.")
    skills = a2h_bundle.adapter_skills()
    assert skills == package / "_skills"
    assert len(a2h_bundle.verify_bundle()["files"]) == 3
    workflow = runpy.run_path(str(checkout / "tests/integration/documented_workflow.py"))
    with tempfile.TemporaryDirectory(prefix="lrta-wheel-") as temporary:
        root = Path(temporary)
        result = workflow["run_documented_workflow"](checkout, root, args.codesearch)
        launched = subprocess.run(
            [
                sys.executable,
                str(skills / "large-repo-test/scripts/main.py"),
                "--config",
                result["config_path"],
                "a2h",
                "context",
                result["task_id"],
                "--section",
                "overview",
            ],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert json.loads(launched.stdout)["task_id"] == result["task_id"]
        print(
            json.dumps(
                {
                    **result,
                    "installed_package": str(package),
                    "packaged_skills": True,
                    "packaged_launcher": True,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
