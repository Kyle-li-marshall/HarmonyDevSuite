"""
设备管理服务

负责设备列表查询和设备选择。
"""

import asyncio
import subprocess
import sys
import yaml
from logger import logger
from constants import LOCAL_CONFIG_PATH
from AutoTest.common.config import config_manager


def _run_hdc(args: list, timeout: int = 5) -> subprocess.CompletedProcess:
    """在线程中运行 hdc 命令，避免阻塞事件循环"""
    kwargs = {"capture_output": True, "text": True, "timeout": timeout}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    return subprocess.run(args, **kwargs)


class DeviceService:
    """设备管理服务"""
    
    async def list_devices(self) -> dict:
        """列出可用设备"""
        logger.info("查询设备列表")
        
        config_manager.load_file_config()
        config = config_manager.get_effective_config()
        
        devices = []
        current_sn = config.device_sn or ""
        current_ip = config.ip or "127.0.0.1"
        current_port = config.port or 8710
        hdc_available = False
        hdc_detail = ""
        
        devices.append({
            "device_sn": current_sn or "default",
            "ip": current_ip,
            "port": current_port,
            "is_current": True,
            "status": "unknown",
            "model": "",
            "detail": "",
        })
        
        try:
            result = await asyncio.to_thread(_run_hdc, ["hdc", "list", "targets"])
            
            if result.returncode == 0:
                hdc_available = True
                output = result.stdout.strip()
                
                if output and output != "[Empty]":
                    lines = [l.strip() for l in output.split("\n") if l.strip() and l.strip() != "[Empty]"]
                    devices = []
                    
                    for line in lines:
                        parts = line.split()
                        sn = parts[0] if parts else line
                        is_current = (sn == current_sn) if current_sn else (len(devices) == 0)
                        devices.append({
                            "device_sn": sn,
                            "ip": current_ip if is_current else "",
                            "port": current_port if is_current else 0,
                            "is_current": is_current,
                            "status": "online",
                            "model": "",
                            "detail": "",
                        })
                    
                    if not any(d["is_current"] for d in devices) and current_sn:
                        devices.insert(0, {
                            "device_sn": current_sn or "default",
                            "ip": current_ip,
                            "port": current_port,
                            "is_current": True,
                            "status": "offline",
                            "model": "",
                            "detail": "配置中的设备未连接",
                        })
                else:
                    devices[0]["detail"] = "无设备连接"
            else:
                hdc_detail = f"HDC 命令失败: {result.stderr.strip() or '未知错误'}"
                devices[0]["detail"] = hdc_detail
        
        except FileNotFoundError:
            hdc_detail = "HDC 工具未安装，请安装 HarmonyOS SDK"
            devices[0]["status"] = "unknown"
            devices[0]["detail"] = hdc_detail
        except subprocess.TimeoutExpired:
            hdc_detail = "HDC 命令超时"
            devices[0]["status"] = "unknown"
            devices[0]["detail"] = hdc_detail
        except Exception as e:
            hdc_detail = str(e)
            devices[0]["status"] = "unknown"
            devices[0]["detail"] = hdc_detail
        
        # 获取设备型号
        for d in devices:
            if d["status"] == "online" and d["device_sn"]:
                try:
                    r = await asyncio.to_thread(_run_hdc, ["hdc", "-t", d["device_sn"], "shell", "getprop", "ro.product.model"])
                    if r.returncode == 0 and r.stdout.strip():
                        d["model"] = r.stdout.strip()
                except Exception:
                    pass
        
        logger.info(f"查询到 {len(devices)} 个设备，HDC可用：{hdc_available}")
        return {"devices": devices, "hdc_available": hdc_available, "hdc_detail": hdc_detail}
    
    def select_device(self, device_sn: str) -> dict:
        """选择设备"""
        logger.info(f"选择设备：{device_sn}")
        
        config_manager.load_file_config()
        local_config = {}
        
        if LOCAL_CONFIG_PATH.exists():
            with open(LOCAL_CONFIG_PATH, "r", encoding="utf-8") as f:
                local_config = yaml.safe_load(f) or {}
        
        if "device" not in local_config:
            local_config["device"] = {}
        
        local_config["device"]["device_sn"] = device_sn
        
        with open(LOCAL_CONFIG_PATH, "w", encoding="utf-8") as f:
            yaml.dump(local_config, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
        
        config_manager.load_file_config()
        logger.info(f"设备 {device_sn} 已选择")
        
        return {"message": f"Device {device_sn} selected", "device_sn": device_sn}
