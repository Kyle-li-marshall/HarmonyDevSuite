"""MCP设备适配器工厂

根据设备类型或参数创建对应的MCP设备适配器。

核心功能：
1. 设备检测（HDC + ADB双重检测）
2. 适配器创建（根据platform创建HarmonyMCPAdapter或AndroidMCPAdapter）
3. 自定义适配器支持（通过配置文件指定类路径）
"""

import importlib
import os
import shutil
import subprocess
from typing import Dict, Optional, Type

from AutoTest.config import AppConfig
from AutoTest.logger import logger
from .harmony_adapter import HarmonyMCPAdapter
from .android_adapter import AndroidMCPAdapter
from .base_adapter import MCPDeviceAdapter


_registered_adapters: Dict[str, Type[MCPDeviceAdapter]] = {}


def _resolve_command(name: str, env_var: str) -> Optional[str]:
    configured = os.environ.get(env_var)
    if configured and os.path.exists(configured):
        return configured
    return shutil.which(name)


def register_adapter(name: str, adapter_class: Type[MCPDeviceAdapter]) -> None:
    """注册自定义适配器
    
    Args:
        name: 适配器名称（如 "ios"）
        adapter_class: 适配器类（必须继承 MCPDeviceAdapter）
    
    Raises:
        TypeError: 类不是 MCPDeviceAdapter 子类
    """
    if not isinstance(adapter_class, type) or not issubclass(adapter_class, MCPDeviceAdapter):
        raise TypeError(f"{adapter_class} 不是 MCPDeviceAdapter 的子类")
    _registered_adapters[name] = adapter_class


def create_adapter_from_class_path(
    class_path: str,
    device_sn: str,
    ip: str,
    port: int
) -> MCPDeviceAdapter:
    """根据类路径动态导入并创建适配器
    
    Args:
        class_path: 适配器类的完整路径（如 "external.custom_adapter.CustomMCPAdapter"）
        device_sn: 设备序列号
        ip: 服务 IP
        port: 服务端口
    
    Returns:
        MCPDeviceAdapter 实例
    
    Raises:
        ImportError: 模块导入失败
        AttributeError: 类不存在
        TypeError: 类不是 MCPDeviceAdapter 子类
        ValueError: 类路径格式错误
    """
    parts = class_path.rsplit(".", 1)
    if len(parts) != 2:
        raise ValueError(f"类路径格式错误: {class_path} (应为 'module.ClassName')")
    
    module_path, class_name = parts
    
    try:
        module = importlib.import_module(module_path)
        adapter_class = getattr(module, class_name)
        
        if not isinstance(adapter_class, type) or not issubclass(adapter_class, MCPDeviceAdapter):
            raise TypeError(f"{class_path} 不是 MCPDeviceAdapter 的子类")
        
        return adapter_class(device_sn, ip, port)
    
    except ImportError as e:
        raise ImportError(f"导入模块失败: {module_path} - {e}")
    except AttributeError:
        raise AttributeError(f"类不存在: {class_name} in {module_path}")


def create_adapter(platform: str, device_sn: str, ip: str, port: int) -> MCPDeviceAdapter:
    """根据platform创建适配器
    
    Args:
        platform: 平台标识（"harmony"或"android"）
        device_sn: 设备序列号
        ip: HDC/ADB服务IP
        port: HDC/ADB服务端口
    
    Returns:
        MCPDeviceAdapter实例
    
    Raises:
        ValueError: 不支持的平台
    """
    if platform == "harmony":
        return HarmonyMCPAdapter(device_sn, ip, port)
    elif platform == "android":
        return AndroidMCPAdapter(device_sn, ip, port)
    else:
        raise ValueError(f"不支持的平台: {platform}")


def create_adapter_from_device_info(
    device_sn: Optional[str],
    ip: Optional[str],
    port: Optional[int],
    config: AppConfig
) -> MCPDeviceAdapter:
    """根据设备信息和配置创建适配器
    
    优先级：
    1. config.adapter_class（配置显式指定）→ 跳过设备检测
    2. _registered_adapters（运行时注册）
    3. 设备检测 → 自动识别平台
    
    Args:
        device_sn: 设备序列号（可选）
        ip: 服务 IP（可选）
        port: 服务端口（可选）
        config: AppConfig 实例
    
    Returns:
        MCPDeviceAdapter 实例
    
    Raises:
        RuntimeError: 设备类型识别失败或适配器导入失败
    """
    device_sn = device_sn or config.device_sn
    ip = ip or config.ip
    port = port or config.port
    
    logger.info(f"[AdapterFactory] 设备参数：device_sn={device_sn}, ip={ip}, port={port}")
    
    if config.adapter_class:
        logger.info(f"[AdapterFactory] 使用配置适配器：{config.adapter_class}")
        adapter = create_adapter_from_class_path(
            config.adapter_class,
            device_sn or "default",
            ip,
            port
        )
        logger.info(f"[AdapterFactory] 创建适配器：{adapter.__class__.__name__}")
        return adapter
    
    platform = detect_device_platform(device_sn, ip, port)
    logger.info(f"[AdapterFactory] 检测到设备平台：{platform}")
    
    adapter = create_adapter(platform, device_sn or "default", ip, port)
    logger.info(f"[AdapterFactory] 创建适配器：{adapter.__class__.__name__}")
    
    return adapter


def detect_device_platform(
    device_sn: Optional[str],
    ip: Optional[str],
    port: Optional[int]
) -> str:
    """检测设备平台类型
    
    流程：
    1. 尝试HDC检测（HarmonyOS）
       - 如果指定ip:port，先连接TCP设备（hdc tconn）
       - 检测设备：hdc -t device_sn shell getprop
       - 成功 → "harmony"
    
    2. HDC失败，尝试ADB检测
       - 如果指定ip:port，先连接TCP设备（adb connect）
       - 检测设备：adb -s device_sn shell getprop
       - 成功 → "android"
    
    Args:
        device_sn: 设备序列号（可选，未指定则检测第一个设备）
        ip: 服务IP（可选）
        port: 服务端口（可选）
    
    Returns:
        "harmony"或"android"
    
    Raises:
        RuntimeError: 无法识别设备类型
    """
    # 步骤1：尝试HDC检测
    platform = try_hdc_detect(device_sn, ip, port)
    if platform:
        return platform
    
    # 步骤2：尝试ADB检测
    platform = try_adb_detect(device_sn, ip, port)
    if platform:
        return platform
    
    # 步骤3：检测失败
    raise RuntimeError(
        f"无法识别设备类型。\n"
        f"请检查：\n"
        f"1. 设备是否已连接（hdc list targets / adb devices）\n"
        f"2. device_sn是否正确: {device_sn}\n"
        f"3. ip:port是否正确: {ip}:{port}\n"
        f"4. HDC或ADB工具是否可用"
    )


def try_hdc_detect(
    device_sn: Optional[str],
    ip: Optional[str],
    port: Optional[int]
) -> Optional[str]:
    """尝试HDC检测（HarmonyOS）
    
    Args:
        device_sn: 设备序列号（可选）
        ip: HDC服务IP（可选）
        port: HDC服务端口（可选）
    
    Returns:
        "harmony"或None
    """
    try:
        hdc_cmd = _resolve_command("hdc", "HDC_PATH")
        if not hdc_cmd:
            logger.debug(f"[HDC] hdc命令不存在")
            return None

        # 如果指定ip:port，先连接TCP设备
        if ip and port:
            subprocess.run(
                [hdc_cmd, "tconn", f"{ip}:{port}"],
                capture_output=True,
                timeout=5
            )
        
        # 检测设备列表
        list_result = subprocess.run(
            [hdc_cmd, "list", "targets"],
            capture_output=True,
            timeout=5,
            text=True
        )
        
        if list_result.returncode == 0 and list_result.stdout.strip():
            devices = list_result.stdout.strip().split('\n')
            devices = [d.strip() for d in devices if d.strip()]
            
            if devices:
                # 如果指定了device_sn，需要验证是否匹配
                if device_sn:
                    if device_sn in devices:
                        logger.debug(f"[HDC] 设备ID匹配，确认HarmonyOS设备: {device_sn}")
                        return "harmony"
                    else:
                        logger.debug(f"[HDC] 设备ID不匹配，跳过HDC检测")
                        return None
                else:
                    # 未指定device_sn，假设第一个HDC设备是HarmonyOS
                    logger.debug(f"[HDC] 检测到HarmonyOS设备: {devices[0]}")
                    return "harmony"
        
    except subprocess.TimeoutExpired:
        logger.debug(f"[HDC] 检测超时")
    except FileNotFoundError:
        logger.debug(f"[HDC] hdc命令不存在")
    except Exception as e:
        logger.debug(f"[HDC] 检测失败：{e}")
    
    return None


def try_adb_detect(
    device_sn: Optional[str],
    ip: Optional[str],
    port: Optional[int]
) -> Optional[str]:
    """尝试ADB检测
    
    Args:
        device_sn: 设备序列号（可选）
        ip: ADB服务IP（可选）
        port: ADB服务端口（可选）
    
    Returns:
        "android"或None
    """
    try:
        adb_cmd = _resolve_command("adb", "ADB_PATH")
        if not adb_cmd:
            logger.debug(f"[ADB] adb命令不存在")
            return None

        # 如果指定ip:port，先连接TCP设备
        if ip and port:
            subprocess.run(
                [adb_cmd, "connect", f"{ip}:{port}"],
                capture_output=True,
                timeout=5
            )
        
        # 检测设备
        if device_sn:
            # 指定了device_sn，验证设备是否连接
            result = subprocess.run(
                [adb_cmd, "-s", device_sn, "shell", "getprop", "ro.build.version.release"],
                capture_output=True,
                timeout=5
            )
            
            if result.returncode == 0:
                logger.debug(f"[ADB] 设备ID匹配，确认Android设备: {device_sn}")
                return "android"
            else:
                logger.debug(f"[ADB] 设备ID不匹配或设备未连接")
                return None
        else:
            # 未指定device_sn → 检测第一个可用设备
            list_result = subprocess.run(
                [adb_cmd, "devices"],
                capture_output=True,
                timeout=5,
                text=True
            )
            
            if list_result.returncode == 0:
                lines = list_result.stdout.strip().split('\n')[1:]  # 跳过header
                device_lines = [l for l in lines if 'device' in l and 'offline' not in l]
                
                if device_lines:
                    first_device = device_lines[0].split('\t')[0]
                    logger.debug(f"[ADB] 检测到Android设备: {first_device}")
                    return "android"
                else:
                    logger.debug(f"[ADB] 未检测到在线设备")
                    return None
            else:
                return None
        
    except subprocess.TimeoutExpired:
        logger.debug(f"[ADB] 检测超时")
    except FileNotFoundError:
        logger.debug(f"[ADB] adb命令不存在")
    except Exception as e:
        logger.debug(f"[ADB] 检测失败：{e}")
    
    return None
