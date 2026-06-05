"""
Web UI 服务停止脚本

停止前后端服务并清理端口占用。
使用 restart_services.py 中共享的工具函数。
"""

import sys
from pathlib import Path

# 导入共享的工具函数
sys.path.insert(0, str(Path(__file__).resolve().parent))
from restart_services import load_ports_config, kill_port_process


def main():
    """停止前后端服务"""
    print("=" * 60)
    print("Web UI 服务停止脚本")
    print("=" * 60)
    
    config = load_ports_config()
    
    frontend_port = config.get("frontend", {}).get("port", 20001)
    backend_port = config.get("backend", {}).get("port", 20002)
    
    print(f"[配置] 前端端口: {frontend_port}")
    print(f"[配置] 后端端口: {backend_port}")
    print()
    
    print("停止服务...")
    print("-" * 60)
    kill_port_process(frontend_port)
    kill_port_process(backend_port)
    print()
    
    print("=" * 60)
    print("所有服务已停止")
    print("=" * 60)


if __name__ == "__main__":
    main()
