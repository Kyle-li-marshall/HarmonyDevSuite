#!/usr/bin/env python3
"""Wrapper for AutoTestAgent batch.py.

Runs batch.py and tees its stdout to a progress file for real-time tailing
by AgentExecutor's progress file tailer.  Also writes a result.json on
completion.

This script is meant to be called by the Agent (via its bash tool) inside
an ``agent`` workflow node that declares a ``progress`` output of type
``file``.  The AgentExecutor detects the ``progress`` output and tails the
file, pushing new lines through the standard ``on_stdout`` channel so they
appear in the frontend Log tab.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def _resolve_autotest_python(autotest_dir: Path) -> Path:
    if sys.platform == "win32":
        candidates = [
            autotest_dir / ".venv" / "Scripts" / "python.exe",
            autotest_dir / "venv" / "Scripts" / "python.exe",
        ]
    else:
        candidates = [
            autotest_dir / ".venv" / "bin" / "python",
            autotest_dir / ".venv" / "bin" / "python3",
            autotest_dir / "venv" / "bin" / "python",
            autotest_dir / "venv" / "bin" / "python3",
        ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return Path(sys.executable)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run AutoTestAgent batch.py with progress file output."
    )
    parser.add_argument("--task-dir", required=True, help="Directory for batch reports")
    parser.add_argument("--testcases", required=True, help="Path to testcases.jsonl")
    parser.add_argument(
        "--work-dir",
        required=True,
        help="Path to AutoTestAgent-master directory",
    )
    parser.add_argument("--category", default="intent-test")
    parser.add_argument("--device", default="", help="HDC device serial number")
    parser.add_argument("--config", default="", help="Model override config file path")
    parser.add_argument(
        "--progress-file",
        required=True,
        help="Path to write real-time stdout for tailing",
    )
    parser.add_argument(
        "--result",
        required=True,
        help="Path to write result.json",
    )
    args = parser.parse_args()

    autotest_dir = Path(args.work_dir)
    autotest_work_dir = autotest_dir / "AutoTest"
    batch_script = autotest_work_dir / "batch.py"

    if not batch_script.exists():
        print(f"[ERROR] batch.py not found: {batch_script}", flush=True)
        return 1

    python = _resolve_autotest_python(autotest_dir)

    # Build command
    cmd = [
        str(python),
        str(batch_script),
        "--task-dir",
        args.task_dir,
        "--testcases",
        args.testcases,
        "--category",
        args.category,
        "--work-dir",
        str(autotest_dir),
    ]
    if args.device:
        cmd.extend(["--device", args.device])
    if args.config:
        cmd.extend(["--config", args.config])

    # Set up environment
    env = os.environ.copy()
    env["PYTHONPATH"] = str(autotest_dir) + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    venv_bin = str(python.parent)
    env["PATH"] = venv_bin + os.pathsep + env.get("PATH", "")

    # Resolve HDC path
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "Platform" / "backend"))
        from tools.hdc_resolver import resolve_hdc  # type: ignore

        hdc_resolution = resolve_hdc({})
        if hdc_resolution.path:
            env["HDC_PATH"] = str(hdc_resolution.path)
            env["PATH"] = str(Path(hdc_resolution.path).parent) + os.pathsep + env.get("PATH", "")
    except Exception:
        pass

    # Open progress file and run batch.py, teeing stdout
    progress_path = Path(args.progress_file)
    progress_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"[INFO] Starting AutoTestAgent batch.py", flush=True)
    print(f"[INFO] Python: {python}", flush=True)
    print(f"[INFO] Command: {' '.join(cmd)}", flush=True)
    print(f"[INFO] Progress file: {progress_path}", flush=True)

    with open(progress_path, "w", encoding="utf-8") as progress_file:
        progress_file.write(f"[INFO] Starting AutoTestAgent batch.py\n")
        progress_file.flush()

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            cwd=str(autotest_dir),
            env=env,
        )

        assert proc.stdout is not None
        for line in iter(proc.stdout.readline, b""):
            text = line.decode("utf-8", errors="replace")
            progress_file.write(text)
            progress_file.flush()

        proc.wait()
        exit_code = proc.returncode

    # Write result.json
    result = {
        "exit_code": exit_code,
        "command": " ".join(cmd),
        "task_dir": args.task_dir,
        "testcases": args.testcases,
        "category": args.category,
        "progress_file": str(progress_path),
    }

    result_path = Path(args.result)
    result_path.parent.mkdir(parents=True, exist_ok=True)
    with open(result_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"[INFO] batch.py exited with code {exit_code}", flush=True)
    print(f"[INFO] Result written to {result_path}", flush=True)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
