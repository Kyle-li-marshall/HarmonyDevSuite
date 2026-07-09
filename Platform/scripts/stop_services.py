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
BACKEND_DIR = PLATFORM_DIR / "backend"
CONFIG_DIR = BACKEND_DIR / "config"

def load_ports():
    with open(CONFIG_DIR / "ports.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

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
    print("Refusing to stop: running tasks would be interrupted.")
    for task in active[:10]:
        print(f"  - {task.get('id')} · {task.get('scenario_name') or task.get('scenario_id') or 'task'}")
    if len(active) > 10:
        print(f"  ... and {len(active) - 10} more")
    print("Use --force to stop anyway.")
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

def main():
    ports = load_ports()
    abort_if_tasks_running(ports)
    print("Stopping HarmonyAgenticE2ELoop Platform services...")
    kill_port(ports["backend"]["port"])
    kill_port(ports["frontend"]["port"])
    print("Services stopped.")

if __name__ == "__main__":
    main()
