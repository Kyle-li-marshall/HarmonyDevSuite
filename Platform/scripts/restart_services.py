import yaml
import subprocess
import sys
import os
import signal
import time
import platform
import json
import urllib.error
import urllib.request
from pathlib import Path

PLATFORM_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = PLATFORM_DIR.parent
BACKEND_DIR = PLATFORM_DIR / "backend"
FRONTEND_DIR = PLATFORM_DIR / "frontend"
CONFIG_DIR = BACKEND_DIR / "config"

def load_ports():
    path = CONFIG_DIR / "ports.yaml"
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data

def running_tasks(ports):
    backend = ports["backend"]
    url = f"http://{backend['host']}:{backend['port']}/api/tasks"
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            tasks = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return []
    if not isinstance(tasks, list):
        return []
    return [task for task in tasks if task.get("status") == "running"]

def abort_if_tasks_running(ports):
    if "--force" in sys.argv:
        return
    active = running_tasks(ports)
    if not active:
        return
    print("Refusing to restart: running tasks would be interrupted.")
    for task in active[:10]:
        print(f"  - {task.get('id')} · {task.get('scenario_name') or task.get('scenario_id') or 'task'}")
    if len(active) > 10:
        print(f"  ... and {len(active) - 10} more")
    print("Use --force to restart anyway.")
    sys.exit(2)

def kill_port(port):
    system = platform.system().lower()
    if system == "windows":
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 f"Get-NetTCPConnection -LocalPort {port} -State Listen | ForEach-Object {{ Stop-Process -Id $_.OwningProcess -Force }}"],
                capture_output=True, text=True, timeout=10
            )
        except Exception:
            pass
        return

    try:
        result = subprocess.run(
            ["lsof", "-ti", f"tcp:{port}"],
            capture_output=True, text=True, timeout=10
        )
    except FileNotFoundError:
        print(f"Warning: lsof not found; cannot clean port {port}")
        return
    except Exception:
        return

    pids = sorted({pid.strip() for pid in result.stdout.splitlines() if pid.strip()})
    for pid in pids:
        try:
            os.kill(int(pid), signal.SIGTERM)
        except ProcessLookupError:
            pass
        except Exception:
            continue
    if pids:
        time.sleep(1)
    for pid in pids:
        try:
            os.kill(int(pid), 0)
        except ProcessLookupError:
            continue
        except Exception:
            continue
        try:
            os.kill(int(pid), signal.SIGKILL)
        except Exception:
            pass

def start_backend(backend_only=False):
    ports = load_ports()
    backend_port = ports["backend"]["port"]
    backend_host = ports["backend"]["host"]
    kill_port(backend_port)

    env = os.environ.copy()
    env["PYTHONPATH"] = str(BACKEND_DIR)
    python_executable = REPO_DIR / ".venv" / ("Scripts/python.exe" if platform.system().lower() == "windows" else "bin/python")
    if not python_executable.exists():
        python_executable = Path(sys.executable)

    backend_proc = subprocess.Popen(
        [str(python_executable), "-m", "uvicorn", "main:app",
         "--host", backend_host, "--port", str(backend_port)],
        cwd=str(BACKEND_DIR),
        env=env,
    )
    print(f"Backend started on {backend_host}:{backend_port} (PID: {backend_proc.pid})")
    return backend_proc

def start_frontend():
    ports = load_ports()
    frontend_port = ports["frontend"]["port"]
    kill_port(frontend_port)

    is_windows = platform.system().lower() == "windows"
    npm_cmd = "npm.cmd" if is_windows else "npm"

    if not (FRONTEND_DIR / "node_modules").exists():
        print("Installing frontend dependencies...")
        subprocess.run([npm_cmd, "install"], cwd=str(FRONTEND_DIR), check=True, shell=is_windows)

    frontend_proc = subprocess.Popen(
        [npm_cmd, "run", "dev", "--", "--host", "127.0.0.1", "--port", str(frontend_port)],
        cwd=str(FRONTEND_DIR),
        shell=is_windows,
    )
    print(f"Frontend started on port {frontend_port} (PID: {frontend_proc.pid})")
    return frontend_proc

def main():
    backend_only = "--backend-only" in sys.argv
    ports = load_ports()
    abort_if_tasks_running(ports)
    print("Starting HarmonyAgenticE2ELoop Platform services...")
    print(f"Platform dir: {PLATFORM_DIR}")

    backend_proc = start_backend(backend_only)
    frontend_proc = None

    if not backend_only:
        frontend_proc = start_frontend()

    print("\nServices running:")
    print("  Backend:  http://127.0.0.1:21002")
    if not backend_only:
        print("  Frontend: http://127.0.0.1:21001")
    print("\nPress Ctrl+C to stop all services.")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping services...")
        backend_proc.terminate()
        if frontend_proc:
            frontend_proc.terminate()
        print("Services stopped.")

if __name__ == "__main__":
    main()
