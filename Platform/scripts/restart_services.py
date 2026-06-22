import yaml
import subprocess
import sys
import os
import signal
import time
from pathlib import Path

PLATFORM_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = PLATFORM_DIR / "backend"
FRONTEND_DIR = PLATFORM_DIR / "frontend"
CONFIG_DIR = BACKEND_DIR / "config"

def load_ports():
    path = CONFIG_DIR / "ports.yaml"
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data

def kill_port(port):
    try:
        result = subprocess.run(
            ["powershell", "-Command",
             f"Get-NetTCPConnection -LocalPort {port} -State Listen | ForEach-Object {{ Stop-Process -Id $_.OwningProcess -Force }}"],
            capture_output=True, text=True, timeout=10
        )
    except Exception:
        pass

def start_backend(backend_only=False):
    ports = load_ports()
    backend_port = ports["backend"]["port"]
    backend_host = ports["backend"]["host"]
    kill_port(backend_port)

    env = os.environ.copy()
    env["PYTHONPATH"] = str(BACKEND_DIR)

    backend_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app",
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

    if not (FRONTEND_DIR / "node_modules").exists():
        print("Installing frontend dependencies...")
        subprocess.run(["npm", "install"], cwd=str(FRONTEND_DIR), shell=True, check=True)

    frontend_proc = subprocess.Popen(
        ["npm", "run", "dev"],
        cwd=str(FRONTEND_DIR),
        shell=True,
    )
    print(f"Frontend started on port {frontend_port} (PID: {frontend_proc.pid})")
    return frontend_proc

def main():
    backend_only = "--backend-only" in sys.argv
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