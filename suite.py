#!/usr/bin/env python3
"""HarmonyAINativeSUITE cross-platform launcher.

Usage:
    python suite.py              # 启动 Web 模式（等价 dev.sh）
    python suite.py --cli        # 启动 CLI 模式
    python suite.py --build      # 构建前端 + 生产模式
    python suite.py --backend    # 仅后端
    python suite.py --install    # 安装所有依赖
    python suite.py --help       # 帮助
"""
from __future__ import annotations

import subprocess
import sys
import os
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent
BACKEND_DIR = REPO_DIR / "Platform" / "backend"
FRONTEND_DIR = REPO_DIR / "Platform" / "frontend"

IS_WINDOWS = sys.platform == "win32"

# Cross-platform venv python path
if IS_WINDOWS:
    VENV_PYTHON = REPO_DIR / ".venv" / "Scripts" / "python.exe"
else:
    VENV_PYTHON = REPO_DIR / ".venv" / "bin" / "python"


def info(msg: str) -> None:
    print(f"[INFO]  {msg}")


def ok(msg: str) -> None:
    print(f"[OK]    {msg}")


def warn(msg: str) -> None:
    print(f"[WARN]  {msg}")


def fail(msg: str) -> None:
    print(f"[ERROR] {msg}", file=sys.stderr)
    sys.exit(1)


def run(cmd: list[str], cwd: Path | None = None) -> int:
    """Run a command, streaming output to terminal.

    On Windows, npm/node are .cmd/.bat wrappers, so shell=True is needed.
    """
    return subprocess.call(
        cmd,
        cwd=str(cwd) if cwd else None,
        shell=IS_WINDOWS,
    )


def popen(cmd: list[str], cwd: Path | None = None) -> subprocess.Popen:
    """Start a subprocess, compatible with Windows npm.cmd wrappers."""
    return subprocess.Popen(
        cmd,
        cwd=str(cwd) if cwd else None,
        shell=IS_WINDOWS,
    )


def skills_need_sync() -> bool:
    """Return whether npm-distributed Skills need reinstalling."""
    result = subprocess.run(
        ["node", "scripts/install_skills.js", "--check"],
        cwd=str(REPO_DIR),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        shell=IS_WINDOWS,
    )
    return result.returncode != 0


def ensure_deps() -> None:
    """Install all dependencies if not present."""
    # Backend venv
    if not VENV_PYTHON.exists():
        info("Creating Python virtual environment and installing backend deps...")
        run(["uv", "sync", "--all-groups"], cwd=REPO_DIR)
        ok("Backend dependencies installed")
    else:
        run(["uv", "sync", "--all-groups"], cwd=REPO_DIR)

    # Skill npm packages. The installer state fingerprints package.json and
    # package-lock.json so an existing but stale .skills/ is refreshed.
    if skills_need_sync():
        info("Installing or updating Skill npm packages...")
        run(["npm", "install"], cwd=REPO_DIR)
        run(["node", "scripts/install_skills.js"], cwd=REPO_DIR)
        ok("Skills installed -> .skills/")

    # Frontend node_modules
    if not (FRONTEND_DIR / "node_modules").exists():
        info("Installing frontend dependencies...")
        run(["npm", "ci"], cwd=FRONTEND_DIR)
        ok("Frontend dependencies installed")


def get_backend_port() -> int:
    ports_file = BACKEND_DIR / "config" / "ports.yaml"
    if ports_file.exists() and VENV_PYTHON.exists():
        try:
            result = subprocess.run(
                [str(VENV_PYTHON), "-c",
                 f"import yaml; print(yaml.safe_load(open(r'{ports_file}'))['backend']['port'])"],
                capture_output=True, text=True,
            )
            if result.returncode == 0:
                return int(result.stdout.strip())
        except Exception:
            pass
    return 21002


def start_backend(port: int | None = None) -> subprocess.Popen:
    port = port or get_backend_port()
    info(f"Starting backend on 127.0.0.1:{port} ...")
    proc = popen(
        [str(VENV_PYTHON), "-m", "uvicorn", "main:app",
         "--host", "127.0.0.1", "--port", str(port)],
        cwd=BACKEND_DIR,
    )
    ok(f"Backend started (PID: {proc.pid})")
    return proc


def start_frontend(port: int = 21001) -> subprocess.Popen:
    info(f"Starting frontend on 127.0.0.1:{port} ...")
    proc = popen(
        ["npm", "run", "dev", "--", "--host", "127.0.0.1", "--port", str(port)],
        cwd=FRONTEND_DIR,
    )
    ok(f"Frontend started (PID: {proc.pid})")
    return proc


def build_frontend() -> None:
    info("Building frontend production bundle...")
    run(["npm", "run", "build"], cwd=FRONTEND_DIR)
    ok(f"Frontend built -> {FRONTEND_DIR / 'dist'}")


def _terminate_proc(proc: subprocess.Popen) -> None:
    """Cross-platform process termination."""
    if IS_WINDOWS:
        # On Windows, terminate() calls TerminateProcess which kills the
        # process but not its children. Use taskkill for the process tree.
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            capture_output=True,
        )
    else:
        proc.terminate()


def cmd_web(args: list[str]) -> int:
    """Start web mode."""
    ensure_deps()
    backend_only = "--backend" in args
    prod_mode = "--build" in args

    if prod_mode:
        build_frontend()
        info("Starting production mode (single server)...")
        return run(
            [str(VENV_PYTHON), "-m", "uvicorn", "main:app",
             "--host", "127.0.0.1", "--port", str(get_backend_port())],
            cwd=BACKEND_DIR,
        )

    procs: list[subprocess.Popen] = []
    try:
        procs.append(start_backend())
        if not backend_only:
            procs.append(start_frontend())
            info("\n========================================")
            info("  HarmonyAINativeSUITE started")
            info("========================================")
            info(f"  Frontend: http://127.0.0.1:21001")
            info(f"  Backend:  http://127.0.0.1:{get_backend_port()}")
            info(f"  Health:   http://127.0.0.1:{get_backend_port()}/api/health")
            info("\n  Press Ctrl+C to stop\n")
        # Wait for processes
        for proc in procs:
            proc.wait()
    except KeyboardInterrupt:
        info("\nStopping all services...")
        for proc in procs:
            _terminate_proc(proc)
        for proc in procs:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                _terminate_proc(proc)
        ok("All services stopped")
    return 0


def cmd_cli(args: list[str]) -> int:
    """Start CLI mode."""
    ensure_deps()
    return run(
        [str(VENV_PYTHON), "-m", "cli"] + args,
        cwd=BACKEND_DIR,
    )


def cmd_install() -> int:
    """Install all dependencies."""
    ensure_deps()
    ok("All dependencies installed. Ready to use!")
    info("\n  Web mode:  python suite.py")
    info("  CLI mode:  python suite.py --cli scenario list")
    return 0


def main() -> int:
    args = sys.argv[1:]

    if args and args[0] in ("--help", "-h"):
        print(__doc__)
        return 0

    if not args:
        return cmd_web(args)

    if args[0] == "--install":
        return cmd_install()

    if args[0] == "--cli":
        return cmd_cli(args[1:])

    if args[0] in ("--backend", "--build"):
        return cmd_web(args)

    # Default: web mode
    return cmd_web(args)


if __name__ == "__main__":
    sys.exit(main())
