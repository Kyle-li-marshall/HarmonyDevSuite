#!/usr/bin/env python3
"""ArkUI 截图采集编排脚本（自包含，零 tools.* 依赖）。

提供四个子命令：
  prepare        — 读参考图尺寸、更新 capture.config.json、环境检查、查询设备/模拟器
  start-emulator — 通过 Emulator.exe 启动模拟器并等待设备上线
  capture        — 调用 capture.mjs 采集 + 产物隔离 + manifest 重建 + contact_sheet 拼接
  stop-emulator  — 通过 Emulator.exe 关闭模拟器

设计原则：
  - 自包含：不依赖 Platform/backend/tools/ 下任何模块，可直接复制到任意工程使用
  - 唯一外部依赖：Pillow（contact_sheet 拼接用，pip install Pillow）
  - 模拟器启停通过 Emulator.exe CLI（非 devecocli，避免镜像查找 bug）
  - 设备上线轮询用 devecocli device list
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# ── 内联: Emulator.exe 路径定位（移植自 tools/deveco.py）─────────────────


def _resolve_emulator(configured_deveco_path: str = "") -> Optional[Path]:
    """定位 Emulator.exe，不依赖 tools.deveco。"""
    names = (
        ("Emulator.exe", "emulator.exe", "Emulator", "emulator")
        if sys.platform == "win32"
        else ("Emulator", "emulator")
    )

    def probe(directory: Path) -> Optional[Path]:
        for name in names:
            candidate = directory / name
            if candidate.is_file():
                return candidate.resolve()
        return None

    if configured_deveco_path:
        root = Path(configured_deveco_path).expanduser()
        for directory in (
            root / "tools" / "emulator",
            root / "Contents" / "tools" / "emulator",
        ):
            resolved = probe(directory)
            if resolved:
                return resolved

    explicit = os.environ.get("EMULATOR_PATH", "").strip()
    if explicit and Path(explicit).is_file():
        return Path(explicit).expanduser().resolve()

    for name in names:
        found = shutil.which(name)
        if found:
            return Path(found).expanduser().resolve()
    return None


# ── 内联: Emulator 生命周期（移植自 tools/emulator.py）─────────────────


class _EmulatorError(Exception):
    """模拟器操作错误。"""


def _accept_license(configured_deveco_path: str = "") -> bool:
    """接受 DevEco 模拟器许可协议（安全幂等）。"""
    emulator_path = _resolve_emulator(configured_deveco_path)
    if emulator_path is None:
        raise _EmulatorError("DevEco emulator CLI was not found")
    try:
        result = subprocess.run(
            [str(emulator_path), "-license", "accept"],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise _EmulatorError(f"emulator license accept failed: {exc}") from exc
    return result.returncode == 0


def _start_emulator(config_name: str, configured_deveco_path: str = "") -> subprocess.Popen:
    """启动模拟器，返回 Popen 对象。

    Windows 下使用 CREATE_NEW_PROCESS_GROUP（不用 CREATE_NO_WINDOW，
    因为 Qt 应用需要可见窗口才能正常初始化）。
    stdout/stderr 重定向到 DEVNULL 避免管道缓冲死锁。
    """
    emulator_path = _resolve_emulator(configured_deveco_path)
    if emulator_path is None:
        raise _EmulatorError("DevEco emulator CLI was not found")
    popen_kwargs: Dict[str, Any] = {
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "env": dict(os.environ),
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        process = subprocess.Popen(
            [str(emulator_path), "-start", config_name],
            **popen_kwargs,
        )
    except OSError as exc:
        raise _EmulatorError(f"emulator start failed for {config_name}: {exc}") from exc
    return process


def _stop_emulator(emulator_path: Path, config_name: str) -> None:
    """CLI graceful stop。"""
    stop_kwargs: Dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "timeout": 10,
    }
    if os.name == "nt":
        stop_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        subprocess.run([str(emulator_path), "-stop", config_name], **stop_kwargs)
    except (OSError, subprocess.TimeoutExpired):
        pass


def _kill_process_tree(pid: int) -> None:
    """强杀进程树。"""
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True,
                timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
    else:
        try:
            os.killpg(os.getpgid(pid), 9)
        except (OSError, ProcessLookupError):
            pass


# ── 内联: contact_sheet 拼接（移植自 tools/image_compose.py）────────────


def _build_round_label(round_number: int) -> str:
    """构建轮次标签。"""
    return f"第 {round_number} 轮"


def _load_font(size: int):
    """加载 CJK 字体，回退到 Pillow 默认字体。"""
    try:
        from PIL import ImageFont
    except ImportError:
        return None
    if sys.platform == "win32":
        candidates = (
            "C:/Windows/Fonts/msyh.ttc",
            "C:/Windows/Fonts/simhei.ttf",
            "C:/Windows/Fonts/arial.ttf",
        )
    elif sys.platform == "darwin":
        candidates = (
            "/System/Library/Fonts/PingFang.ttc",
            "/System/Library/Fonts/STHeiti Light.ttc",
            "/Library/Fonts/Arial Unicode.ttf",
        )
    else:
        candidates = (
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        )
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size=size)
        except (OSError, IOError):
            continue
    return ImageFont.load_default()


def _compose_contact_sheet(
    images: List[Path],
    labels: List[str],
    output_path: Path,
    *,
    gap: int = 16,
    label_bar_height: int = 32,
    background: str = "#FFFFFF",
    label_color: str = "#000000",
) -> None:
    """水平拼接截图，每张顶部标注轮次和分辨率。需要 Pillow。"""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print("      跳过 contact_sheet（Pillow 不可用，pip install Pillow）", file=sys.stderr)
        return

    if len(images) != len(labels):
        raise ValueError("images and labels must have the same length")
    if not images:
        return

    output_path.parent.mkdir(parents=True, exist_ok=True)
    opened = [Image.open(p).convert("RGB") for p in images]
    total_width = sum(img.width for img in opened) + gap * (len(opened) - 1)
    max_height = max(img.height for img in opened) + label_bar_height

    sheet = Image.new("RGB", (total_width, max_height), background)
    draw = ImageDraw.Draw(sheet)
    font = _load_font(int(label_bar_height * 0.7))

    x = 0
    for img, label in zip(opened, labels):
        draw.rectangle([(x, 0), (x + img.width, label_bar_height)], fill=background)
        full_label = f"{label}  ({img.width}×{img.height})"
        text_bbox = draw.textbbox((0, 0), full_label, font=font)
        text_w = text_bbox[2] - text_bbox[0]
        text_h = text_bbox[3] - text_bbox[1]
        text_x = x + (img.width - text_w) // 2
        text_y = (label_bar_height - text_h) // 2
        draw.text((text_x, text_y), full_label, fill=label_color, font=font)
        sheet.paste(img, (x, label_bar_height))
        x += img.width + gap

    sheet.save(output_path)
    for img in opened:
        img.close()


# ── 内联 PNG 尺寸读取（不依赖外部包）──────────────────────────────


def read_png_size(path: Path) -> Tuple[int, int]:
    """解析 PNG 文件头前 24 字节，返回 (width, height)。"""
    with open(path, "rb") as fh:
        header = fh.read(24)
    if header[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"不是有效 PNG：{path}")
    width = struct.unpack(">I", header[16:20])[0]
    height = struct.unpack(">I", header[20:24])[0]
    return width, height


def read_image_size(path: Path) -> Tuple[int, int]:
    """读取图片尺寸，支持 PNG 和 JPEG。"""
    with open(path, "rb") as fh:
        header = fh.read(32)
    if header[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">I", header[16:20])[0], struct.unpack(">I", header[20:24])[0]
    if header[:3] == b"\xff\xd8\xff":
        return _read_jpeg_size(path)
    raise ValueError(f"不支持的图片格式：{path}")


def _read_jpeg_size(path: Path) -> Tuple[int, int]:
    with open(path, "rb") as fh:
        fh.read(2)  # SOI
        while True:
            marker = fh.read(2)
            if len(marker) < 2:
                break
            if marker[0] != 0xFF:
                continue
            if marker[1] in (0xC0, 0xC2):
                fh.read(3)  # length + precision
                height = struct.unpack(">H", fh.read(2))[0]
                width = struct.unpack(">H", fh.read(2))[0]
                return width, height
            else:
                length = struct.unpack(">H", fh.read(2))[0]
                fh.read(length - 2)
    raise ValueError(f"无法解析 JPEG 尺寸：{path}")


# ── 工具函数 ──────────────────────────────────────────────


def run_command(
    cmd: List[str],
    *,
    cwd: Optional[Path] = None,
    timeout: int = 30,
    capture: bool = True,
) -> subprocess.CompletedProcess:
    """运行命令，返回 CompletedProcess。"""
    kwargs: Dict[str, Any] = {
        "cwd": str(cwd) if cwd else None,
        "timeout": timeout,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if capture:
        kwargs["capture_output"] = True
    else:
        kwargs["stdout"] = subprocess.PIPE
        kwargs["stderr"] = subprocess.PIPE
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    return subprocess.run(cmd, **kwargs)


def find_devecocli() -> str:
    """查找 devecocli 可执行文件。"""
    found = shutil.which("devecocli")
    if found:
        return found
    raise FileNotFoundError("devecocli 未找到，请先 npm install -g @deveco/deveco-cli@latest")


def find_deveco_path() -> str:
    """自动探测 DevEco Studio 安装路径。

    resolve_emulator('') 不会自动探测默认路径，需要显式传入。
    """
    # 1. 环境变量
    env_path = os.environ.get("DEVECO_PATH", "").strip()
    if env_path and Path(env_path).is_dir():
        return env_path
    # 2. Windows 常见路径
    if os.name == "nt":
        for candidate in (
            r"C:\Program Files\Huawei\DevEco Studio",
            r"D:\Program Files\Huawei\DevEco Studio",
            r"E:\Program Files\Huawei\DevEco Studio",
        ):
            if Path(candidate).is_dir():
                return candidate
    # 3. macOS
    elif sys.platform == "darwin":
        for candidate in (
            "/Applications/DevEco-Studio.app",
            str(Path.home() / "Applications" / "DevEco-Studio.app"),
        ):
            if Path(candidate).exists():
                return candidate
    return ""


def _strip_ansi(text: str) -> str:
    """去除 ANSI 转义码。"""
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def parse_device_list(output: str) -> List[Dict[str, str]]:
    """解析 devecocli device list 的表格输出。

    返回 [{"name": ..., "serial": ..., "kind": ..., "device_type": ...}, ...]
    """
    devices: List[Dict[str, str]] = []
    clean = _strip_ansi(output)
    lines = clean.strip().splitlines()
    for line in lines:
        line = line.strip()
        if not line:
            continue
        # 跳过表头和分隔线
        if line.startswith("Name") or line.startswith("─") or line.startswith("-"):
            continue
        # 跳过提示行（非设备数据）
        if "No active" in line or "Connect a USB" in line or "devecocli emulator" in line:
            continue
        parts = re.split(r"\s{2,}", line)
        if len(parts) >= 4:
            devices.append({
                "name": parts[0].strip(),
                "serial": parts[1].strip(),
                "kind": parts[2].strip(),
                "device_type": parts[3].strip(),
            })
        elif len(parts) >= 2:
            devices.append({
                "name": parts[0].strip(),
                "serial": parts[1].strip() if len(parts) > 1 else "",
                "kind": parts[2].strip() if len(parts) > 2 else "",
                "device_type": parts[3].strip() if len(parts) > 3 else "",
            })
    return devices


def parse_emulator_list_table(output: str) -> List[Dict[str, str]]:
    """解析 devecocli emulator list 的表格输出。

    表格列：Name, Status, Serial, Device Type, OS Version
    """
    emulators: List[Dict[str, str]] = []
    clean = _strip_ansi(output)
    lines = clean.strip().splitlines()
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.startswith("Name") or line.startswith("─") or line.startswith("-"):
            continue
        parts = re.split(r"\s{2,}", line)
        if len(parts) >= 4:
            name = parts[0].strip()
            status = parts[1].strip().lower()
            device_type = parts[3].strip().lower()
            # 跳过分隔线残留
            if "------" in name:
                continue
            emulators.append({
                "name": name,
                "device_type": device_type,
                "status": status,
            })
    return emulators


# ── 子命令: prepare ───────────────────────────────────────


def cmd_prepare(args: argparse.Namespace) -> int:
    """步骤 1-3：读参考图尺寸 + 更新配置 + 查询设备/模拟器。"""
    shell_project = Path(args.shell_project).resolve()
    reference_preview = Path(args.reference_preview).resolve()
    config_path = shell_project / "entry" / "src" / "main" / "resources" / "rawfile" / "capture.config.json"

    t0 = time.monotonic()

    # 步骤 1：读参考图尺寸
    print(f"[1/3] 读取参考图尺寸: {reference_preview}")
    ref_w, ref_h = read_image_size(reference_preview)
    print(f"      参考图尺寸: {ref_w}x{ref_h} px")

    # 步骤 2：更新 capture.config.json
    print(f"[2/3] 更新采集配置: {config_path}")
    if not config_path.is_file():
        print(f"错误: 配置文件不存在: {config_path}", file=sys.stderr)
        return 1
    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    # 计算 vp 和 density
    # 优先 density=2，调整 vp 使 vp*density = ref_px
    density = config.get("density", 2)
    vp_w = ref_w // density
    vp_h = ref_h // density
    # 如果不能整除，尝试其他 density
    if ref_w % density != 0 or ref_h % density != 0:
        for d in (3, 2, 1):
            if ref_w % d == 0 and ref_h % d == 0:
                density = d
                vp_w = ref_w // d
                vp_h = ref_h // d
                break
        else:
            print(
                f"警告: 参考图尺寸 {ref_w}x{ref_h} 无法分解为 vp×density 的整数倍，"
                f"使用 vp={vp_w}x{vp_h} density={density}（像素可能不精确）",
                file=sys.stderr,
            )

    config["viewportWidthVp"] = vp_w
    config["viewportHeightVp"] = vp_h
    config["density"] = density

    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
        f.write("\n")
    expected_w = vp_w * density
    expected_h = vp_h * density
    print(f"      viewportWidthVp={vp_w}, viewportHeightVp={vp_h}, density={density}")
    print(f"      预期采集像素: {expected_w}x{expected_h} px")

    # 步骤 3：环境检查（减少 Agent 预探测开销）
    print("[3/4] 环境检查...")
    env_check: Dict[str, Any] = {}
    for tool_name in ("node", "devecocli"):
        found = shutil.which(tool_name)
        env_check[tool_name] = bool(found)
        if not found:
            print(f"      ✗ {tool_name} 未找到", file=sys.stderr)
        else:
            print(f"      ✓ {tool_name}: {found}")
    # Pillow 检查
    try:
        import PIL  # noqa: F401
        env_check["pillow"] = True
        print("      ✓ Pillow 可用")
    except ImportError:
        env_check["pillow"] = False
        print("      ✗ Pillow 不可用（contact_sheet 将跳过）", file=sys.stderr)
    # DevEco 路径
    deveco_path = find_deveco_path()
    env_check["deveco_path"] = deveco_path
    if deveco_path:
        print(f"      ✓ DevEco: {deveco_path}")
    else:
        print("      ✗ DevEco 路径未找到（start-emulator 将失败）", file=sys.stderr)

    # 步骤 4：查询设备和模拟器
    print("[4/4] 查询设备和模拟器...")
    devecocli = find_devecocli()

    # 查询在线设备
    online_devices: List[Dict[str, str]] = []
    try:
        result = run_command([devecocli, "device", "list"], timeout=15)
        if result.returncode == 0:
            online_devices = parse_device_list(result.stdout)
            print(f"      在线设备: {len(online_devices)} 个")
            for dev in online_devices:
                print(f"        - {dev['name']} ({dev['serial']}) {dev['kind']}/{dev['device_type']}")
        else:
            print(f"      device list 返回码 {result.returncode}: {result.stderr.strip()}", file=sys.stderr)
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        print(f"      device list 失败: {e}", file=sys.stderr)

    # 查询模拟器配置
    available_emulators: List[Dict[str, str]] = []
    try:
        result = run_command([devecocli, "emulator", "list"], timeout=15)
        if result.returncode == 0:
            available_emulators = parse_emulator_list_table(result.stdout)
        print(f"      可用模拟器: {len(available_emulators)} 个")
        for emu in available_emulators:
            print(f"        - {emu['name']} ({emu['device_type']})")
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        print(f"      emulator list 失败: {e}", file=sys.stderr)

    elapsed = time.monotonic() - t0
    print(f"\nprepare 完成 ({elapsed:.1f}s)")

    # 输出 JSON 到 stdout（供 Agent 解析）
    output: Dict[str, Any] = {
        "ref_dimensions": [ref_w, ref_h],
        "config_updated": True,
        "capture_config": {
            "viewportWidthVp": vp_w,
            "viewportHeightVp": vp_h,
            "density": density,
        },
        "expected_px": [expected_w, expected_h],
        "env_check": env_check,
        "online_devices": online_devices,
        "available_emulators": available_emulators,
        "elapsed_seconds": round(elapsed, 1),
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))

    # 无设备无模拟器 → 退出码 1
    if not online_devices and not available_emulators:
        print("错误: 无在线设备且无可用模拟器，流程终止", file=sys.stderr)
        return 1

    return 0


# ── 子命令: start-emulator ────────────────────────────────


def cmd_start_emulator(args: argparse.Namespace) -> int:
    """步骤 4-5：通过 Emulator.exe 启动模拟器并等待设备上线。

    使用 Emulator.exe（非 devecocli），因为 devecocli 的镜像查找路径
    与 Emulator.exe 不同，可能报 "system image file cannot be found"。
    Emulator.exe 通过 .emu_config 的 imagePath 正确定位镜像。
    """
    emulator_name = args.emulator_name
    timeout = args.timeout

    t0 = time.monotonic()

    # 自动探测 DevEco 路径
    deveco_path = find_deveco_path()
    if not deveco_path:
        print("错误: 无法定位 DevEco Studio 安装路径，请设置 DEVECO_PATH 环境变量", file=sys.stderr)
        return 1
    print(f"      DevEco 路径: {deveco_path}")

    # 1. accept license（幂等）
    print("[1/3] 接受许可协议...")
    try:
        _accept_license(configured_deveco_path=deveco_path)
        print("      许可协议已接受")
    except _EmulatorError as e:
        print(f"      许可协议接受失败（可能已接受）: {e}", file=sys.stderr)

    # 2. 启动模拟器
    print(f"[2/3] 启动模拟器: {emulator_name}")
    try:
        process = _start_emulator(emulator_name, configured_deveco_path=deveco_path)
        pid = process.pid
        print(f"      模拟器进程已启动 (PID={pid})")
    except _EmulatorError as e:
        print(f"错误: 模拟器启动失败: {e}", file=sys.stderr)
        return 1

    # 3. 等待设备上线（用 devecocli device list 轮询，比 hdc 更可靠）
    print(f"[3/3] 等待设备上线 (超时 {timeout}s)...")
    devecocli = find_devecocli()
    device_serial = None
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            result = run_command([devecocli, "device", "list"], timeout=10)
            if result.returncode == 0:
                devices = parse_device_list(result.stdout)
                if devices:
                    device_serial = devices[0].get("serial", "")
                    if device_serial and "No active" not in device_serial:
                        break
        except Exception:
            pass
        time.sleep(3)

    elapsed = time.monotonic() - t0

    if not device_serial:
        print(f"错误: 设备上线超时 ({timeout}s)", file=sys.stderr)
        print(json.dumps({
            "emulator_name": emulator_name,
            "emulator_pid": pid,
            "started_by_self": True,
            "device": None,
            "error": "device_timeout",
            "elapsed_seconds": round(elapsed, 1),
        }, ensure_ascii=False))
        return 1

    print(f"      设备已上线: {device_serial}")
    print(f"\nstart-emulator 完成 ({elapsed:.1f}s)")
    print(json.dumps({
        "emulator_name": emulator_name,
        "emulator_pid": pid,
        "started_by_self": True,
        "device": device_serial,
        "elapsed_seconds": round(elapsed, 1),
    }, ensure_ascii=False))
    return 0


# ── 子命令: stop-emulator ─────────────────────────────────


def cmd_stop_emulator(args: argparse.Namespace) -> int:
    """步骤 7：通过 Emulator.exe 关闭模拟器。"""
    emulator_name = args.emulator_name
    pid = args.emulator_pid

    t0 = time.monotonic()

    # 自动探测 DevEco 路径
    deveco_path = find_deveco_path()

    # 直接用 CLI stop（不需要 Popen 对象）
    print(f"关闭模拟器: {emulator_name}")
    emulator_path = _resolve_emulator(deveco_path)
    if emulator_path:
        try:
            _stop_emulator(emulator_path, emulator_name)
            print("      模拟器已关闭 (CLI stop)")
        except Exception as e:
            print(f"警告: CLI stop 失败: {e}", file=sys.stderr)
            if pid:
                _kill_process_tree(pid)
                print(f"      已通过 taskkill 强杀 PID={pid}")
    else:
        print(f"警告: 无法定位 Emulator.exe，尝试 taskkill PID={pid}", file=sys.stderr)
        if pid:
            _kill_process_tree(pid)
            print(f"      已通过 taskkill 强杀 PID={pid}")

    elapsed = time.monotonic() - t0
    print(f"\nstop-emulator 完成 ({elapsed:.1f}s)")
    print(json.dumps({
        "emulator_name": emulator_name,
        "emulator_stopped": True,
        "elapsed_seconds": round(elapsed, 1),
    }, ensure_ascii=False))
    return 0


# ── 子命令: capture ───────────────────────────────────────


def cmd_capture(args: argparse.Namespace) -> int:
    """步骤 6-7：调用 capture.mjs + 后处理。"""
    shell_project = Path(args.shell_project).resolve()
    task_dir = Path(args.task_dir).resolve()
    node_dir = task_dir / args.node_dir
    round_num = args.round
    device = args.device
    started_by_self = args.started_by_self
    emulator_name = args.emulator_name

    t0 = time.monotonic()

    # 确保目录存在
    attempts_dir = node_dir / "attempts" / str(round_num)
    outputs_dir = node_dir / "outputs"
    attempts_dir.mkdir(parents=True, exist_ok=True)
    outputs_dir.mkdir(parents=True, exist_ok=True)

    # 步骤 6：执行 capture.mjs
    print(f"[1/4] 执行采集 (round {round_num})...")
    capture_script = shell_project / "scripts" / "capture.mjs"
    if not capture_script.is_file():
        print(f"错误: capture.mjs 不存在: {capture_script}", file=sys.stderr)
        return 1

    capture_cmd = ["node", str(capture_script)]
    print(f"      命令: {' '.join(capture_cmd)}")
    print(f"      工作目录: {shell_project}")

    capture_t0 = time.monotonic()
    try:
        result = subprocess.run(
            capture_cmd,
            cwd=str(shell_project),
            timeout=600,  # 10 分钟超时
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.TimeoutExpired:
        print("错误: capture.mjs 执行超时 (600s)", file=sys.stderr)
        _write_capture_state(attempts_dir, round_num, device, emulator_name, started_by_self, -1, None)
        return 1

    capture_elapsed = time.monotonic() - capture_t0
    capture_rc = result.returncode
    print(f"      capture.mjs 退出码: {capture_rc} ({capture_elapsed:.1f}s)")

    if result.stdout:
        # 保存 capture.mjs 的 stdout 到 attempts/<N>/capture-stdout.log
        (attempts_dir / "capture-stdout.log").write_text(result.stdout, encoding="utf-8")
    if result.stderr:
        (attempts_dir / "capture-stderr.log").write_text(result.stderr, encoding="utf-8")

    if capture_rc != 0:
        print(f"错误: capture.mjs 失败 (rc={capture_rc})", file=sys.stderr)
        if result.stderr:
            print(result.stderr[-2000:], file=sys.stderr)
        _write_capture_state(attempts_dir, round_num, device, emulator_name, started_by_self, capture_rc, None)
        return 1

    # 步骤 7a：复制产物到 attempts/<N>/
    print("[2/4] 复制产物到 attempts/")
    output_dir = shell_project / "output"
    artifacts = {
        "screenshot.png": output_dir / "capture.png",
        "layout-tree.json": output_dir / "component-tree.json",
        "layout-tree-fixed.json": output_dir / "component-tree-fixed-debugline.json",
    }
    artifacts_present: Dict[str, bool] = {}
    for dest_name, src_path in artifacts.items():
        dest_path = attempts_dir / dest_name
        if src_path.is_file():
            shutil.copy2(src_path, dest_path)
            artifacts_present[dest_name] = True
            print(f"      ✓ {dest_name}")
        else:
            artifacts_present[dest_name] = False
            print(f"      ✗ {dest_name} (缺失: {src_path})", file=sys.stderr)

    # 读取实际像素尺寸
    actual_px: Optional[List[int]] = None
    screenshot_path = attempts_dir / "screenshot.png"
    if screenshot_path.is_file():
        try:
            w, h = read_png_size(screenshot_path)
            actual_px = [w, h]
            print(f"      实际像素: {w}x{h} px")
        except Exception as e:
            print(f"      读取像素尺寸失败: {e}", file=sys.stderr)

    # 步骤 7b：投影当前轮到 outputs/
    print("[3/4] 投影当前轮产物到 outputs/")
    projections = {
        "impl-screenshot-mobile.png": "screenshot.png",
        "layout-tree-arch-mobile.json": "layout-tree.json",
        "layout-tree-fixed.json": "layout-tree-fixed.json",
    }
    for dest_name, src_name in projections.items():
        src_path = attempts_dir / src_name
        dest_path = outputs_dir / dest_name
        if src_path.is_file():
            shutil.copy2(src_path, dest_path)
            print(f"      ✓ {dest_name}")

    # 写 capture-state.json（必须在 manifest 重建之前，否则 _scan_rounds 读不到 state）
    _write_capture_state(
        attempts_dir, round_num, device, emulator_name, started_by_self, capture_rc, actual_px
    )

    # 步骤 7c：重建 rounds-manifest.json（扫描 attempts/ 目录）
    print("[4/4] 重建 manifest + 生成 contact_sheet")
    all_rounds = _scan_rounds(node_dir / "attempts")
    manifest_path = outputs_dir / "rounds-manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump({"rounds": all_rounds}, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"      rounds-manifest.json: {len(all_rounds)} 轮")

    # 生成 contact_sheet（依赖 image_compose）
    contact_sheet_path = outputs_dir / "capture-contact-sheet.png"
    _generate_contact_sheet(node_dir / "attempts", all_rounds, contact_sheet_path)

    # 写 result.json
    result_data: Dict[str, Any] = {
        "run_success": True,
        "screenshot_success": artifacts_present.get("screenshot.png", False),
        "error": None,
        "round": round_num,
        "device": device,
        "device_type": "phone",
        "started_by_self": started_by_self,
        "emulator_stopped": None,  # Agent 在 stop-emulator 后更新
        "screenshot": "nodes/arkui-capture/outputs/impl-screenshot-mobile.png",
        "layout_tree": "nodes/arkui-capture/outputs/layout-tree-arch-mobile.json",
        "contact_sheet": "nodes/arkui-capture/outputs/capture-contact-sheet.png",
        "rounds_manifest": "nodes/arkui-capture/outputs/rounds-manifest.json",
        "capture_config": _read_capture_config(shell_project),
        "actual_px": actual_px,
        "warnings": [],
    }
    result_path = outputs_dir / "result.json"
    with open(result_path, "w", encoding="utf-8") as f:
        json.dump(result_data, f, ensure_ascii=False, indent=2)
        f.write("\n")

    elapsed = time.monotonic() - t0
    print(f"\ncapture 完成 ({elapsed:.1f}s)")
    print(json.dumps({"run_success": True, "round": round_num, "elapsed_seconds": round(elapsed, 1)}, ensure_ascii=False))
    return 0


# ── 辅助函数 ──────────────────────────────────────────────


def _scan_rounds(attempts_dir: Path) -> List[Dict[str, Any]]:
    """扫描 attempts/ 目录，重建 rounds 列表。"""
    rounds: List[Dict[str, Any]] = []
    if not attempts_dir.is_dir():
        return rounds
    for entry in sorted(attempts_dir.iterdir(), key=lambda e: int(e.name) if e.name.isdigit() else 999):
        if not entry.is_dir() or not entry.name.isdigit():
            continue
        round_num = int(entry.name)
        screenshot = entry / "screenshot.png"
        layout_tree = entry / "layout-tree.json"
        layout_tree_fixed = entry / "layout-tree-fixed.json"
        state_file = entry / "capture-state.json"

        device = None
        device_type = None
        started_by_self = None
        success = screenshot.is_file() and layout_tree.is_file()
        actual_px = None

        if state_file.is_file():
            try:
                with open(state_file, "r", encoding="utf-8") as f:
                    state = json.load(f)
                device = state.get("device")
                device_type = state.get("device_type")
                started_by_self = state.get("started_by_self")
                actual_px = state.get("actual_px")
            except (json.JSONDecodeError, OSError):
                pass

        entry_data: Dict[str, Any] = {
            "round": round_num,
            "screenshot": f"nodes/arkui-capture/attempts/{round_num}/screenshot.png",
            "layout_tree": f"nodes/arkui-capture/attempts/{round_num}/layout-tree.json",
            "layout_tree_fixed": f"nodes/arkui-capture/attempts/{round_num}/layout-tree-fixed.json",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "device": device,
            "device_type": device_type,
            "started_by_self": started_by_self,
            "success": success,
        }
        if actual_px:
            entry_data["actual_px"] = actual_px
        rounds.append(entry_data)
    return rounds


def _generate_contact_sheet(
    attempts_dir: Path,
    all_rounds: List[Dict[str, Any]],
    output_path: Path,
    backend_root: Optional[Path] = None,  # 保留参数兼容性，不再使用
) -> None:
    """生成 contact_sheet（水平拼接各轮截图），内联实现，不依赖 tools.image_compose。"""
    if not all_rounds:
        return

    # 收集存在的截图
    images: List[Path] = []
    labels: List[str] = []
    for r in all_rounds:
        screenshot = attempts_dir / str(r["round"]) / "screenshot.png"
        if screenshot.is_file():
            images.append(screenshot)
            labels.append(_build_round_label(r["round"]))

    if not images:
        print("      跳过 contact_sheet（无截图）", file=sys.stderr)
        return

    try:
        _compose_contact_sheet(images, labels, output_path)
        print(f"      ✓ contact_sheet: {output_path.name} ({len(images)} 张)")
    except Exception as e:
        print(f"      contact_sheet 生成失败: {e}", file=sys.stderr)


def _read_capture_config(shell_project: Path) -> Dict[str, Any]:
    """读取 capture.config.json。"""
    config_path = shell_project / "entry" / "src" / "main" / "resources" / "rawfile" / "capture.config.json"
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
        return {
            "viewportWidthVp": config.get("viewportWidthVp"),
            "viewportHeightVp": config.get("viewportHeightVp"),
            "density": config.get("density"),
        }
    except (OSError, json.JSONDecodeError):
        return {}


def _write_capture_state(
    attempts_dir: Path,
    round_num: int,
    device: Optional[str],
    emulator_name: Optional[str],
    started_by_self: bool,
    capture_rc: int,
    actual_px: Optional[List[int]],
) -> None:
    """写 capture-state.json。"""
    state: Dict[str, Any] = {
        "round": round_num,
        "started_by_self": started_by_self,
        "device": device,
        "device_type": "phone",
        "emulator_name": emulator_name,
        "capture_returncode": capture_rc,
    }
    if actual_px:
        state["actual_px"] = actual_px
    state_path = attempts_dir / "capture-state.json"
    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
        f.write("\n")


# ── CLI 入口 ──────────────────────────────────────────────


def main() -> int:
    parser = argparse.ArgumentParser(
        description="ArkUI 截图采集编排脚本",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # prepare 子命令
    prep = subparsers.add_parser("prepare", help="读参考图尺寸 + 更新配置 + 查询设备/模拟器")
    prep.add_argument("--shell-project", required=True, help="壳工程根目录")
    prep.add_argument("--reference-preview", required=True, help="参考图路径 (PNG/JPEG)")

    # start-emulator 子命令
    semu = subparsers.add_parser("start-emulator", help="通过 Emulator.exe 启动模拟器")
    semu.add_argument("--emulator-name", required=True, help="模拟器配置名 (如 Pura 90)")
    semu.add_argument("--timeout", type=int, default=300, help="设备上线超时 (秒)")

    # stop-emulator 子命令
    emu = subparsers.add_parser("stop-emulator", help="通过 Emulator.exe 关闭模拟器")
    emu.add_argument("--emulator-name", required=True, help="模拟器配置名")
    emu.add_argument("--emulator-pid", type=int, default=None, help="模拟器进程 PID")

    # capture 子命令
    cap = subparsers.add_parser("capture", help="调用 capture.mjs 采集 + 后处理")
    cap.add_argument("--shell-project", required=True, help="壳工程根目录")
    cap.add_argument("--task-dir", required=True, help="任务目录路径")
    cap.add_argument("--node-dir", default="nodes/arkui-capture", help="节点目录 (相对 task-dir)")
    cap.add_argument("--round", type=int, required=True, help="当前轮次")
    cap.add_argument("--device", default=None, help="设备序列号或名称")
    cap.add_argument("--emulator-name", default=None, help="模拟器名 (仅当本节点启动时)")
    cap.add_argument("--started-by-self", type=lambda v: v.lower() in ("true", "1", "yes"), default=False, help="是否由本节点启动模拟器")

    args = parser.parse_args()

    if args.command == "prepare":
        return cmd_prepare(args)
    elif args.command == "start-emulator":
        return cmd_start_emulator(args)
    elif args.command == "stop-emulator":
        return cmd_stop_emulator(args)
    elif args.command == "capture":
        return cmd_capture(args)
    else:
        parser.print_help()
        return 1


if __name__ == "__main__":
    sys.exit(main())
