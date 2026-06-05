"""
Web UI 服务重启脚本

自动清理端口占用并重启前后端服务。
"""

import os
import sys
import shutil
import subprocess
import time
import yaml
import argparse
from pathlib import Path

# ============================================================================
# 配置
# ============================================================================

SCRIPT_DIR = Path(__file__).resolve().parent
WEBUI_DIR = SCRIPT_DIR.parent
PORTS_CONFIG = WEBUI_DIR / "config" / "ports.yaml"
BACKEND_DIR = WEBUI_DIR / "backend"
FRONTEND_DIR = WEBUI_DIR / "frontend"
LOGS_DIR = WEBUI_DIR / "logs"
LOGS_DIR.mkdir(exist_ok=True)


# ============================================================================
# 工具函数
# ============================================================================


def load_ports_config():
    """加载端口配置"""
    if not PORTS_CONFIG.exists():
        print(f"[错误] 端口配置文件不存在: {PORTS_CONFIG}")
        sys.exit(1)
    
    with open(PORTS_CONFIG, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    
    return config


def _get_listen_pids_windows(port: int) -> list[int]:
    """获取占用指定端口（Listen 状态）的进程 PID 列表"""
    try:
        result = subprocess.run(
            ["powershell", "-Command",
             f"Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique"],
            capture_output=True,
            text=True,
            timeout=10
        )
        if result.returncode != 0 or not result.stdout.strip():
            return []
        pids = []
        for line in result.stdout.strip().split("\n"):
            line = line.strip()
            if line and line.isdigit() and int(line) > 0:
                pids.append(int(line))
        return pids
    except Exception:
        return []


def _get_listen_pids(port: int) -> list[int]:
    """获取占用指定端口（Listen 状态）的进程 PID 列表（跨平台）"""
    if sys.platform == "win32":
        return _get_listen_pids_windows(port)
    else:
        return _get_listen_pids_linux(port)


def _get_listen_pids_linux(port: int) -> list[int]:
    """获取占用指定端口（Listen 状态）的进程 PID 列表（Linux/Mac）"""
    try:
        result = subprocess.run(
            ["lsof", "-ti", f":{port}"],
            capture_output=True,
            text=True,
            timeout=10
        )
        if result.returncode != 0 or not result.stdout.strip():
            return []
        return [int(line.strip()) for line in result.stdout.strip().split("\n") if line.strip() and line.strip().isdigit()]
    except Exception:
        return []


def wait_for_port_free(port: int, timeout: int = 15) -> bool:
    """轮询等待端口释放（无 Listen 状态），最多等待 timeout 秒"""
    for i in range(timeout):
        pids = _get_listen_pids(port)
        if not pids:
            return True
        if i == 0:
            print(f"[等待] 端口 {port} 仍在释放中（PID: {pids}）...")
        time.sleep(1)
    pids = _get_listen_pids(port)
    if pids:
        print(f"[超时] 端口 {port} 等待 {timeout}s 后仍被占用（PID: {pids}）")
        return False
    return True


def wait_for_port_listen(port: int, timeout: int = 30) -> bool:
    """轮询等待端口进入 Listen 状态，最多等待 timeout 秒"""
    for i in range(timeout):
        pids = _get_listen_pids(port)
        if pids:
            return True
        time.sleep(1)
    print(f"[超时] 端口 {port} 等待 {timeout}s 后未进入 Listen 状态")
    return False


def kill_port_process_windows(port: int):
    """杀死占用指定端口的进程（Windows）"""
    print(f"[清理] 检查端口 {port} 占用情况...")
    
    try:
        pids = _get_listen_pids_windows(port)
        
        if not pids:
            print(f"[清理] 端口 {port} 未被占用")
            return
        
        for pid in pids:
            print(f"[清理] 杀死进程树 PID={pid}（占用端口 {port}）")
            kill_result = subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                capture_output=True,
                text=True,
                timeout=5
            )
            if kill_result.returncode != 0:
                print(f"[警告] 杀死进程 PID={pid} 失败（可能需要管理员权限）: {kill_result.stderr.strip()}")
        
        if wait_for_port_free(port):
            print(f"[清理] 端口 {port} 已清理完成")
        
    except subprocess.TimeoutExpired:
        print(f"[警告] 检查端口 {port} 超时")
    except Exception as e:
        print(f"[错误] 清理端口 {port} 失败: {e}")


def kill_port_process_linux(port: int):
    """杀死占用指定端口的进程（Linux/Mac）"""
    print(f"[清理] 检查端口 {port} 占用情况...")
    
    try:
        result = subprocess.run(
            ["lsof", "-ti", f":{port}"],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        if result.returncode != 0 or not result.stdout.strip():
            print(f"[清理] 端口 {port} 未被占用")
            return
        
        pids = [int(line.strip()) for line in result.stdout.strip().split("\n") if line.strip()]
        
        if not pids:
            print(f"[清理] 端口 {port} 未找到占用进程")
            return
        
        for pid in pids:
            print(f"[清理] 杀死进程 PID={pid}（占用端口 {port}）")
            subprocess.run(["kill", "-9", str(pid)], capture_output=True, timeout=5)
        
        if wait_for_port_free(port):
            print(f"[清理] 端口 {port} 已清理完成")
        
    except subprocess.TimeoutExpired:
        print(f"[警告] 检查端口 {port} 超时")
    except Exception as e:
        print(f"[错误] 清理端口 {port} 失败: {e}")


def kill_port_process(port: int):
    """杀死占用指定端口的进程（自动判断操作系统）"""
    if sys.platform == "win32":
        kill_port_process_windows(port)
    else:
        kill_port_process_linux(port)


def start_backend(port: int, host: str):
    """启动后端服务（不使用 reload）"""
    print(f"[后端] 启动服务 - 端口: {port}, 主机: {host}")
    
    log_file = LOGS_DIR / "start.log"
    cmd = [
        sys.executable,
        "-m", "uvicorn",
        "main:app",
        "--host", host,
        "--port", str(port),
    ]
    
    try:
        log_fh = open(log_file, "a")
        kwargs = {
            "cwd": BACKEND_DIR,
            "stdout": log_fh,
            "stderr": subprocess.STDOUT,
        }
        
        if sys.platform == "win32":
            CREATE_NO_WINDOW = 0x08000000
            kwargs["creationflags"] = CREATE_NO_WINDOW
        else:
            kwargs["preexec_fn"] = getattr(os, "setpgrp", None)
        
        subprocess.Popen(cmd, **kwargs)
        # Popen 继承文件描述符后关闭父进程的引用
        log_fh.close()
        print(f"[后端] 服务已启动（后台运行）")
        print(f"[后端] 日志文件: {log_file}")
    except Exception as e:
        print(f"[错误] 启动后端失败: {e}")


def start_frontend(port: int):
    """启动前端服务"""
    print(f"[前端] 启动服务 - 端口: {port}")
    
    log_file = LOGS_DIR / "start.log"
    npm_cmd = shutil.which("npm") or "npm"
    cmd = [npm_cmd, "run", "dev"]
    
    try:
        log_fh = open(log_file, "a")
        kwargs = {
            "cwd": FRONTEND_DIR,
            "stdout": log_fh,
            "stderr": subprocess.STDOUT,
        }
        
        if sys.platform == "win32":
            CREATE_NO_WINDOW = 0x08000000
            kwargs["creationflags"] = CREATE_NO_WINDOW
        else:
            kwargs["preexec_fn"] = getattr(os, "setpgrp", None)
        
        subprocess.Popen(cmd, **kwargs)
        log_fh.close()
        print(f"[前端] 服务已启动（后台运行）")
        print(f"[前端] 日志文件: {log_file}")
    except Exception as e:
        print(f"[错误] 启动前端失败: {e}")





# ============================================================================
# 主流程
# ============================================================================


def main():
    """重启前后端服务"""
    parser = argparse.ArgumentParser(description="Web UI 服务重启脚本")
    parser.add_argument(
        "--backend-only",
        action="store_true",
        help="仅重启后端服务，跳过前端"
    )
    args = parser.parse_args()
    
    print("=" * 60)
    print("Web UI 服务重启脚本")
    if args.backend_only:
        print("模式: 仅重启后端")
    print("=" * 60)
    
    # 1. 加载端口配置
    config = load_ports_config()
    
    frontend_port = config.get("frontend", {}).get("port", 20001)
    backend_port = config.get("backend", {}).get("port", 20002)
    backend_host = config.get("backend", {}).get("host", "0.0.0.0")
    
    print(f"[配置] 后端端口: {backend_port}, 主机: {backend_host}")
    if not args.backend_only:
        print(f"[配置] 前端端口: {frontend_port}")
    print()
    
    # 2. 清理端口占用
    print("步骤 1: 清理端口占用")
    print("-" * 60)
    kill_port_process(backend_port)
    if not args.backend_only:
        kill_port_process(frontend_port)
    print()
    
    # 3. 启动后端
    print("步骤 2: 启动后端服务")
    print("-" * 60)
    start_backend(backend_port, backend_host)
    backend_running = wait_for_port_listen(backend_port, timeout=15)
    if backend_running:
        print(f"[后端] ✓ 服务已就绪（端口 {backend_port}）")
    else:
        print(f"[后端] ✗ 启动失败，请检查日志: {LOGS_DIR / 'start.log'}")
    print()
    
    # 4. 启动前端（如果未指定 --backend-only）
    frontend_running = True
    if not args.backend_only:
        print("步骤 3: 启动前端服务")
        print("-" * 60)
        start_frontend(frontend_port)
        frontend_running = wait_for_port_listen(frontend_port, timeout=30)
        if frontend_running:
            print(f"[前端] ✓ 服务已就绪（端口 {frontend_port}）")
        else:
            print(f"[前端] ✗ 启动失败，请检查日志: {LOGS_DIR / 'start.log'}")
        print()
    
    # 5. 总结
    print("=" * 60)
    print("重启完成")
    print("=" * 60)
    
    if backend_running and frontend_running:
        if args.backend_only:
            print(f"[成功] 后端服务已正常启动")
            print(f"[访问] 后端地址: http://localhost:{backend_port}")
        else:
            print(f"[成功] 所有服务已正常启动")
            print(f"[访问] 前端地址: http://localhost:{frontend_port}")
            print(f"[访问] 后端地址: http://localhost:{backend_port}")
    else:
        print(f"[警告] 部分服务启动失败，请检查日志")
    
    print()
    print("提示: 服务在后台运行，关闭本脚本不会停止服务")
    print("提示: 如需停止服务，请运行: python scripts/stop_services.py")


if __name__ == "__main__":
    main()
