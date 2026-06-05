import yaml
import subprocess
import sys
from pathlib import Path

PLATFORM_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = PLATFORM_DIR / "backend"
CONFIG_DIR = BACKEND_DIR / "config"

def load_ports():
    with open(CONFIG_DIR / "ports.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def kill_port(port):
    try:
        subprocess.run(
            ["powershell", "-Command",
             f"Get-NetTCPConnection -LocalPort {port} -State Listen | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }"],
            capture_output=True, text=True, timeout=10
        )
    except Exception:
        pass

def main():
    ports = load_ports()
    print("Stopping HarmonyAgenticE2ELoop Platform services...")
    kill_port(ports["backend"]["port"])
    kill_port(ports["frontend"]["port"])
    print("Services stopped.")

if __name__ == "__main__":
    main()