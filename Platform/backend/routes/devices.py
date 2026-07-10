import asyncio
from typing import Optional, List, Dict, Any
import json
import logging
import subprocess
import sys
import tempfile
import os
import shutil
import threading
import time
from collections import deque
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

import jpype
import av
from PIL import Image

import io

from services.environment_config_service import get_platform_config

logger = logging.getLogger("devices")

router = APIRouter(prefix="/api/devices", tags=["devices"])

TEMP_DIR = tempfile.gettempdir()

WIN_FLAGS = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _get_hos_scrcpy_jar() -> str:
    env_path = os.environ.get("HOS_SCRCPY_JAR")
    if env_path and os.path.isfile(env_path):
        return env_path
    return os.path.join(BACKEND_DIR, "libs", "hosScrcpy-1.0.15-beta.jar")


def _get_hos_scrcpy_libs_dir() -> str:
    return os.path.join(BACKEND_DIR, "libs")


def _find_hdc_path() -> str:
    env_path = os.environ.get("HDC_PATH")
    if env_path and os.path.isfile(env_path):
        return env_path
    configured_path = str(get_platform_config().get("tools", {}).get("hdc_path", ""))
    if configured_path and os.path.isfile(configured_path):
        return configured_path
    path_candidate = shutil.which("hdc")
    if path_candidate and os.path.isfile(path_candidate):
        return path_candidate
    try:
        result = subprocess.run(
            ["where", "hdc"], capture_output=True, text=True, timeout=5,
            creationflags=WIN_FLAGS
        )
        if result.returncode == 0:
            first_line = result.stdout.strip().splitlines()[0].strip()
            if os.path.isfile(first_line):
                return first_line
    except Exception:
        pass
    return ""


def _ensure_jvm():
    if jpype.isJVMStarted():
        return True
    hos_scrcpy_jar = _get_hos_scrcpy_jar()
    hos_scrcpy_libs_dir = _get_hos_scrcpy_libs_dir()
    if not os.path.isfile(hos_scrcpy_jar):
        logger.warning(f"hosScrcpy JAR not found: {hos_scrcpy_jar}")
        return False
    try:
        jars = [hos_scrcpy_jar]
        if os.path.isdir(hos_scrcpy_libs_dir):
            for f in os.listdir(hos_scrcpy_libs_dir):
                if f.endswith(".jar"):
                    full = os.path.join(hos_scrcpy_libs_dir, f)
                    if full not in jars:
                        jars.append(full)
        jpype.startJVM(classpath=jars)
        logger.info(f"JVM started with {len(jars)} JARs for hosScrcpy SDK")
        return True
    except Exception as e:
        logger.warning(f"JVM start failed: {e}")
        return False


SCREENSHOT_METHODS = [
    ("snapshot_display", "snapshot_display", "-f"),
    ("screenshot", "screenshot", "-f"),
]

_screencast_locks: dict[str, asyncio.Lock] = {}


def _get_screencast_lock(device_sn: str) -> asyncio.Lock:
    lock = _screencast_locks.get(device_sn)
    if lock is None:
        lock = asyncio.Lock()
        _screencast_locks[device_sn] = lock
    return lock


def _run_hdc(args: list, timeout: int = 15) -> subprocess.CompletedProcess:
    hdc_path = _find_hdc_path()
    if not hdc_path:
        raise FileNotFoundError("hdc")
    command = [hdc_path if arg == "hdc" and idx == 0 else arg for idx, arg in enumerate(args)]
    return subprocess.run(
        command, capture_output=True, text=True, timeout=timeout,
        creationflags=WIN_FLAGS
    )


def _is_device_online(device_sn: str) -> bool:
    try:
        result = _run_hdc(["hdc", "list", "targets"], timeout=3)
    except Exception:
        return False
    if result.returncode != 0:
        return False
    lines = [line.strip().split()[0] for line in result.stdout.splitlines() if line.strip() and line.strip() != "[Empty]"]
    return device_sn in lines


@router.get("")
async def list_devices():
    devices = []
    hdc_available = False
    hdc_detail = ""

    try:
        result = await asyncio.to_thread(_run_hdc, ["hdc", "list", "targets"])

        if result.returncode == 0:
            hdc_available = True
            output = result.stdout.strip()

            if output and output != "[Empty]":
                lines = [l.strip() for l in output.split("\n") if l.strip() and l.strip() != "[Empty]"]

                for line in lines:
                    parts = line.split()
                    sn = parts[0] if parts else line
                    devices.append({
                        "device_sn": sn,
                        "status": "online",
                        "model": "",
                    })

                for d in devices:
                    try:
                        model = ""
                        for param_key in ["const.product.model", "const.product.name", "persist.product.model", "ro.product.model"]:
                            r = await asyncio.to_thread(_run_hdc, ["hdc", "-t", d["device_sn"], "shell", "param", "get", param_key])
                            val = r.stdout.strip() if r.returncode == 0 else ""
                            if val and "inaccessible" not in val and "not found" not in val:
                                model = val
                                break
                        if not model:
                            r = await asyncio.to_thread(_run_hdc, ["hdc", "-t", d["device_sn"], "shell", "getprop", "ro.product.model"])
                            val = r.stdout.strip() if r.returncode == 0 else ""
                            if val and "inaccessible" not in val and "not found" not in val:
                                model = val
                        if model:
                            d["model"] = model
                    except Exception:
                        pass
            else:
                hdc_detail = "无设备连接"
        else:
            hdc_detail = f"HDC 命令失败: {result.stderr.strip() or '未知错误'}"

    except FileNotFoundError:
        hdc_detail = "HDC 工具未安装，请安装 HarmonyOS SDK"
    except subprocess.TimeoutExpired:
        hdc_detail = "HDC 命令超时"
    except Exception as e:
        hdc_detail = str(e)

    return {"devices": devices, "hdc_available": hdc_available, "hdc_detail": hdc_detail}


async def _detect_screenshot_method(device_sn: str) -> Optional[str]:
    device_tmp_path = "/data/local/tmp/ws_detect.jpeg"
    for method_name, cmd, flag in SCREENSHOT_METHODS:
        result = await asyncio.to_thread(_run_hdc, [
            "hdc", "-t", device_sn, "shell", cmd, flag, device_tmp_path
        ], timeout=10)
        if result.returncode == 0 and "invalid" not in result.stderr.lower() and "invalid" not in result.stdout.lower():
            ls_result = await asyncio.to_thread(_run_hdc, [
                "hdc", "-t", device_sn, "shell", "ls", device_tmp_path
            ], timeout=5)
            if ls_result.returncode == 0 and "No such file" not in ls_result.stdout and "No such file" not in ls_result.stderr:
                await asyncio.to_thread(_run_hdc, [
                    "hdc", "-t", device_sn, "shell", "rm", device_tmp_path
                ], timeout=3)
                logger.info(f"Detected screenshot method for {device_sn}: {method_name}")
                return method_name
    return None


class ScreencastSession:
    def __init__(self, device_sn: str, method_name: str):
        self.device_sn = device_sn
        self.method_name = method_name
        self._latest_frame: Optional[bytes] = None
        self._frame_seq: int = 0
        self._lock = threading.Lock()
        self._running = False
        self._thread: threading.Optional[Thread] = None
        self._consecutive_errors = 0
        self._fatal_error: Optional[str] = None
        self._fps = 0.0
        self._frame_count = 0
        self._fps_start = time.monotonic()
        self._next_cap_proc: subprocess.Optional[Popen] = None
        self._cur_idx: int = 0

    def start(self):
        self._running = True
        self._next_cap_proc = self._start_snapshot(self._cur_idx)
        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._next_cap_proc:
            try:
                self._next_cap_proc.kill()
            except Exception:
                pass
            self._next_cap_proc = None
        if self._thread:
            self._thread.join(timeout=3)

    def get_frame(self) -> tuple[Optional[bytes], int, Optional[str], float]:
        with self._lock:
            return self._latest_frame, self._frame_seq, self._fatal_error, self._fps

    def _popen_hdc(self, args: list) -> subprocess.Popen:
        hdc_path = _find_hdc_path()
        if not hdc_path:
            raise FileNotFoundError("hdc")
        command = [hdc_path if arg == "hdc" and idx == 0 else arg for idx, arg in enumerate(args)]
        return subprocess.Popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=WIN_FLAGS
        )

    def _wait_proc(self, proc: subprocess.Popen, timeout: float = 8.0) -> int:
        try:
            return proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=2)
            return -1

    def _device_path(self, idx: int) -> str:
        return f"/data/local/tmp/ws_scr_{idx}.jpeg"

    def _local_path(self, idx: int) -> str:
        safe_sn = self.device_sn.replace(":", "_").replace("/", "_")
        return os.path.join(TEMP_DIR, f"ws_scr_{safe_sn}_{idx}.jpeg")

    def _start_snapshot(self, idx: int) -> subprocess.Popen:
        return self._popen_hdc([
            "hdc", "-t", self.device_sn, "shell",
            self.method_name, "-f", self._device_path(idx)
        ])

    def _start_recv(self, idx: int) -> subprocess.Popen:
        return self._popen_hdc([
            "hdc", "-t", self.device_sn, "file", "recv",
            self._device_path(idx), self._local_path(idx)
        ])

    def _read_local(self, idx: int) -> Optional[bytes]:
        path = self._local_path(idx)
        if not os.path.isfile(path):
            return None
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            return None
        if len(data) < 100:
            return None
        return data

    def _capture_loop(self):
        while self._running:
            try:
                if self._next_cap_proc is None:
                    self._next_cap_proc = self._start_snapshot(self._cur_idx)

                cur_idx = self._cur_idx
                next_idx = 1 - cur_idx

                cap_proc = self._next_cap_proc
                self._next_cap_proc = None
                rc = self._wait_proc(cap_proc, timeout=8.0)
                if rc != 0:
                    self._consecutive_errors += 1
                    if self._consecutive_errors >= 15:
                        with self._lock:
                            self._fatal_error = f"连续截图失败{self._consecutive_errors}次"
                        break
                    self._cur_idx = next_idx
                    self._next_cap_proc = self._start_snapshot(self._cur_idx)
                    continue

                recv_proc = self._start_recv(cur_idx)
                self._cur_idx = next_idx
                self._next_cap_proc = self._start_snapshot(self._cur_idx)

                rc = self._wait_proc(recv_proc, timeout=8.0)
                if rc != 0:
                    self._consecutive_errors += 1
                    if self._consecutive_errors >= 15:
                        with self._lock:
                            self._fatal_error = f"连续截图失败{self._consecutive_errors}次"
                        break
                    continue

                data = self._read_local(cur_idx)

                if data is not None:
                    self._consecutive_errors = 0
                    self._frame_count += 1

                    now = time.monotonic()
                    elapsed = now - self._fps_start
                    if elapsed >= 3.0:
                        self._fps = self._frame_count / elapsed
                        self._frame_count = 0
                        self._fps_start = now

                    with self._lock:
                        self._latest_frame = data
                        self._frame_seq += 1
                        self._fatal_error = None
                else:
                    self._consecutive_errors += 1
                    if self._consecutive_errors >= 15:
                        with self._lock:
                            self._fatal_error = f"连续截图失败{self._consecutive_errors}次"
                        break

            except subprocess.TimeoutExpired:
                self._consecutive_errors += 1
            except Exception as e:
                logger.warning(f"Capture exception for {self.device_sn}: {e}")
                self._consecutive_errors += 1


class SdkScreencastSession:
    def __init__(self, device_sn: str, scale: int = 1):
        self.device_sn = device_sn
        self._scale = scale
        self._latest_frame: Optional[bytes] = None
        self._frame_seq: int = 0
        self._raw_frame: Optional[bytes] = None
        self._raw_seq: int = 0
        self._raw_queue = deque(maxlen=300)
        self._lock = threading.Lock()
        self._fatal_error: Optional[str] = None
        self._fps = 0.0
        self._frame_count = 0
        self._fps_start = time.monotonic()
        self._device = None
        self._callback = None
        self._capturing = False
        self._ready = False
        self._codec_ctx = None
        self._decoder_lock = threading.Lock()
        self._buffer = bytearray()
        self._logged_raw_prefix = False
        self._decode_error_count = 0

    def _init_decoder(self):
        self._codec_ctx = av.codec.CodecContext.create('h264', 'r')
        self._codec_ctx.open()

    def _normalize_h264_chunk(self, data: bytes) -> bytes:
        if data.startswith(b"\x00\x00\x00\x01") or data.startswith(b"\x00\x00\x01"):
            return data
        if len(data) < 5:
            return data

        out = bytearray()
        pos = 0
        nal_count = 0
        while pos + 4 <= len(data):
            nal_len = int.from_bytes(data[pos:pos + 4], "big")
            if nal_len <= 0 or pos + 4 + nal_len > len(data):
                break
            out.extend(b"\x00\x00\x00\x01")
            out.extend(data[pos + 4:pos + 4 + nal_len])
            pos += 4 + nal_len
            nal_count += 1
        if nal_count > 0 and pos == len(data):
            return bytes(out)
        return data

    def _try_decode(self, data: bytes) -> Optional[list]:
        if self._codec_ctx is None:
            return None
        try:
            frames = []
            for packet in self._codec_ctx.parse(data):
                frames.extend(self._codec_ctx.decode(packet))
            if frames:
                return frames
            return []
        except av.error.InvalidDataError:
            return None
        except Exception:
            return None

    def _frames_to_jpeg(self, frames) -> Optional[bytes]:
        if not frames:
            return None
        frame = frames[-1]
        try:
            img = frame.to_image()
            buf = io.BytesIO()
            img.save(buf, format='JPEG', quality=50)
            return buf.getvalue()
        except Exception:
            return None

    def _decode_h264_to_jpeg(self, data: bytes) -> Optional[bytes]:
        """单包解码（保留兼容），推荐使用 _decode_h264_batch。"""
        with self._decoder_lock:
            if self._codec_ctx is None:
                return None

            normalized = self._normalize_h264_chunk(data)
            result = self._try_decode(normalized)
            if result is not None and len(result) > 0:
                self._decode_error_count = 0
                return self._frames_to_jpeg(result)
            if result is None:
                self._decode_error_count += 1
                if self._decode_error_count >= 60:
                    self._codec_ctx = av.codec.CodecContext.create('h264', 'r')
                    self._codec_ctx.open()
                    self._decode_error_count = 0
            return None

    def _decode_h264_batch(self, chunks: list) -> Optional[bytes]:
        """累积多个 H264 chunk 后一起 parse+decode，解决 SPS/PPS/IDR 分包导致首帧解不出的问题。"""
        if not chunks:
            return None
        with self._decoder_lock:
            if self._codec_ctx is None:
                return None
            # 累积到 buffer，限制大小避免无限增长
            for chunk in chunks:
                normalized = self._normalize_h264_chunk(chunk)
                self._buffer.extend(normalized)
            if len(self._buffer) > 4 * 1024 * 1024:
                self._buffer = self._buffer[-4 * 1024 * 1024:]
            try:
                frames = []
                for packet in self._codec_ctx.parse(bytes(self._buffer)):
                    frames.extend(self._codec_ctx.decode(packet))
                if frames:
                    self._decode_error_count = 0
                    # 解出帧后清空 buffer，后续从新 IDR 开始累积
                    self._buffer.clear()
                    return self._frames_to_jpeg(frames)
                return None
            except av.error.InvalidDataError:
                self._decode_error_count += 1
                if self._decode_error_count >= 60:
                    self._codec_ctx = av.codec.CodecContext.create('h264', 'r')
                    self._codec_ctx.open()
                    self._decode_error_count = 0
                    self._buffer.clear()
                return None
            except Exception:
                return None

    def request_keyframe(self):
        if not self._device:
            return
        try:
            self._device.requestIDRFrame()
            logger.info(f"Requested SDK IDR frame for {self.device_sn}")
        except Exception as e:
            logger.warning(f"SDK requestIDRFrame failed for {self.device_sn}: {e}")

    def start(self) -> bool:
        if not _ensure_jvm():
            return False
        try:
            self._init_decoder()

            HosRemoteConfig = jpype.JClass("com.huawei.hosscrcpy.api.HosRemoteConfig")
            HosRemoteDevice = jpype.JClass("com.huawei.hosscrcpy.api.HosRemoteDevice")
            ScreenCapCallback = jpype.JClass("com.huawei.hosscrcpy.api.ScreenCapCallback")

            config = HosRemoteConfig(self.device_sn)
            config.setScale(self._scale)
            config.setFrameRate(60)
            hdc_path = _find_hdc_path()
            if hdc_path:
                config.setHdcPath(hdc_path)
                logger.info(f"SDK using hdc at: {hdc_path}")
            else:
                logger.warning("hdc path not found, SDK may fail to connect device")

            # 先尝试清理可能残留的 5000 端口转发（忽略 not exist）
            try:
                _run_hdc(["hdc", "-t", self.device_sn, "fport", "rm", "tcp:5000", "tcp:5000"], timeout=5)
            except Exception:
                pass
            # 建立 5000 端口转发，检查返回值
            try:
                fp_result = _run_hdc(["hdc", "-t", self.device_sn, "fport", "tcp:5000", "tcp:5000"], timeout=10)
                if fp_result.returncode != 0:
                    err = (fp_result.stderr or fp_result.stdout or "").strip()
                    logger.warning(f"fport tcp:5000 setup failed (rc={fp_result.returncode}): {err}")
                else:
                    logger.info(f"fport tcp:5000 -> tcp:5000 established for {self.device_sn}")
            except Exception as e:
                logger.warning(f"fport tcp:5000 setup exception: {e}")

            # Wake screen and keep it on during screencast
            try:
                _run_hdc(["hdc", "-t", self.device_sn, "shell", "power-shell wakeup"], timeout=5)
                _run_hdc(["hdc", "-t", self.device_sn, "shell", "snapshot_display set screenalways on"], timeout=5)
                logger.info(f"Screen wakeup + always-on for {self.device_sn}")
            except Exception as e:
                logger.warning(f"Screen wakeup failed: {e}")

            self._device = HosRemoteDevice(config)

            session_ref = self

            @jpype.JImplements(ScreenCapCallback)
            class PyScreenCapCallback:
                @jpype.JOverride
                def onData(self, byteBuffer):
                    try:
                        if not session_ref._capturing:
                            return
                        remaining = byteBuffer.remaining()
                        if session_ref._frame_count == 0:
                            logger.info(f"SDK onData first frame: {remaining} bytes")
                        if remaining <= 0:
                            return
                        # Fast path: use jpype's built-in buffer conversion
                        data = None
                        try:
                            if byteBuffer.hasArray():
                                arr = byteBuffer.array()
                                offset = byteBuffer.arrayOffset() + byteBuffer.position()
                                data = bytes(arr[offset:offset + remaining])
                                byteBuffer.position(byteBuffer.position() + remaining)
                        except Exception:
                            data = None
                        if data is None:
                            try:
                                # Allocate byte[] and bulk-get, then convert via memoryview
                                JArray = jpype.JClass("java.lang.reflect.Array")
                                JByte = jpype.JClass("java.lang.Byte")
                                arr = JArray.newInstance(JByte.TYPE, remaining)
                                byteBuffer.get(arr)
                                data = bytes(arr)
                            except Exception:
                                data = None
                        if data is None:
                            buf = bytearray(remaining)
                            for i in range(remaining):
                                buf[i] = byteBuffer.get() & 0xFF
                            data = bytes(buf)

                        session_ref._frame_count += 1
                        now = time.monotonic()
                        elapsed = now - session_ref._fps_start
                        if elapsed >= 3.0:
                            with session_ref._lock:
                                session_ref._fps = session_ref._frame_count / elapsed
                            session_ref._frame_count = 0
                            session_ref._fps_start = now

                        # Store raw H264 data; decoding happens in get_frame()
                        with session_ref._lock:
                            session_ref._raw_frame = data
                            session_ref._raw_queue.append(data)
                            session_ref._raw_seq += 1
                            session_ref._fatal_error = None
                            should_log_prefix = not session_ref._logged_raw_prefix
                            session_ref._logged_raw_prefix = True
                        if should_log_prefix:
                            logger.info(
                                f"SDK raw first chunk for {session_ref.device_sn}: "
                                f"{len(data)} bytes, prefix={data[:32].hex()}"
                            )
                    except Exception as e:
                        logger.warning(f"SDK onData error: {type(e).__name__}: {e}")

                @jpype.JOverride
                def onException(self, throwable):
                    try:
                        msg = "Unknown error"
                        if throwable is not None:
                            try:
                                java_msg = throwable.getMessage()
                                if java_msg is not None:
                                    msg = str(java_msg)
                            except Exception:
                                pass
                        with session_ref._lock:
                            session_ref._fatal_error = msg
                    except Exception as e:
                        logger.warning(f"SDK onException error: {type(e).__name__}: {e}")

                @jpype.JOverride
                def onReady(self):
                    session_ref._ready = True
                    session_ref.request_keyframe()

            self._capturing = True
            self._callback = PyScreenCapCallback()
            self._device.startCaptureScreen(self._callback)
            self.request_keyframe()
            logger.info(f"SDK screencast started for {self.device_sn} (H.264 mode)")
            return True
        except Exception as e:
            logger.warning(f"SDK screencast start failed for {self.device_sn}: {e}")
            self._capturing = False
            self._fatal_error = str(e)
            with self._decoder_lock:
                self._codec_ctx = None
            return False

    def stop(self):
        self._capturing = False
        with self._decoder_lock:
            self._codec_ctx = None
        if self._device:
            try:
                self._device.stopCaptureScreen()
            except Exception as e:
                logger.warning(f"stopCaptureScreen failed for {self.device_sn}: {e}")
            self._device = None
        try:
            rm_result = _run_hdc(["hdc", "-t", self.device_sn, "fport", "rm", "tcp:5000", "tcp:5000"], timeout=5)
            if rm_result.returncode != 0:
                err = (rm_result.stderr or rm_result.stdout or "").strip()
                if "not exist" not in err.lower():
                    logger.warning(f"fport rm tcp:5000 failed for {self.device_sn}: {err}")
        except Exception as e:
            logger.warning(f"fport rm tcp:5000 exception for {self.device_sn}: {e}")
        try:
            _run_hdc(["hdc", "-t", self.device_sn, "shell", "snapshot_display set screenalways off"], timeout=5)
        except Exception as e:
            logger.warning(f"screenalways off failed for {self.device_sn}: {e}")
        logger.info(f"SDK screencast stopped for {self.device_sn}")

    def get_frame(self) -> tuple[Optional[bytes], int, Optional[str], float]:
        with self._lock:
            raw_items = list(self._raw_queue)
            self._raw_queue.clear()
            fatal, fps = self._fatal_error, self._fps
        if raw_items:
            # 批量累积解码，解决 SPS/PPS/IDR 分包导致首帧解不出的问题
            jpeg = self._decode_h264_batch(raw_items)
            if jpeg is not None:
                self._frame_seq += 1
                self._latest_frame = jpeg
        with self._lock:
            return self._latest_frame, self._frame_seq, self._fatal_error, self._fps

    def get_raw_seq(self) -> int:
        with self._lock:
            return self._raw_seq


@router.websocket("/{device_sn}/screencast")
async def screencast_ws(websocket: WebSocket, device_sn: str):
    await websocket.accept()

    lock = _get_screencast_lock(device_sn)
    if lock.locked():
        await websocket.send_json({"type": "status", "message": "已有投屏连接，正在等待释放"})
    await lock.acquire()

    async def start_snapshot_fallback(reason: str) -> Optional[ScreencastSession]:
        logger.warning(f"SDK screencast unavailable for {device_sn}: {reason}; falling back to hdc screenshots")
        try:
            await websocket.send_json({"type": "status", "message": "SDK 视频流无首帧，切换截图模式"})
        except Exception:
            pass
        method_name = await _detect_screenshot_method(device_sn)
        if not method_name:
            try:
                await websocket.send_json({"type": "fatal_error", "message": "SDK 视频流无首帧，且未找到可用截图命令"})
            except Exception:
                pass
            return None
        fallback = ScreencastSession(device_sn, method_name)
        fallback.start()
        return fallback

    session = None
    sdk_session = SdkScreencastSession(device_sn)
    if sdk_session.start():
        session = sdk_session
    else:
        session = await start_snapshot_fallback("SDK start failed")
        if session is None:
            await websocket.close()
            lock.release()
            return

    last_sent_seq = -1
    last_keyframe_request = time.monotonic()
    sdk_start_time = time.monotonic()
    last_device_check = 0.0

    try:
        while True:
            try:
                await asyncio.wait_for(websocket.receive_text(), timeout=0.05)
            except asyncio.TimeoutError:
                pass

            frame, seq, fatal_error, fps = session.get_frame()
            now = time.monotonic()

            if now - last_device_check >= 1.0:
                last_device_check = now
                if not await asyncio.to_thread(_is_device_online, device_sn):
                    try:
                        await websocket.send_json({"type": "device_disconnected", "message": "设备已断开，请重新连接后点击重连"})
                    except Exception:
                        pass
                    break

            if fatal_error:
                if isinstance(session, SdkScreencastSession):
                    session.stop()
                    session = await start_snapshot_fallback(fatal_error)
                    last_sent_seq = -1
                    if session is not None:
                        continue
                try:
                    await websocket.send_json({"type": "fatal_error", "message": fatal_error})
                except Exception:
                    pass
                break

            if isinstance(session, SdkScreencastSession) and seq <= 0 and now - sdk_start_time >= 15.0:
                raw_seq = session.get_raw_seq()
                session.stop()
                session = await start_snapshot_fallback(f"SDK decoded first frame timeout, raw_seq={raw_seq}")
                last_sent_seq = -1
                if session is None:
                    break
                continue

            if (
                isinstance(session, SdkScreencastSession)
                and seq <= 0
                and now - last_keyframe_request >= 1.0
            ):
                session.request_keyframe()
                last_keyframe_request = now

            if frame is not None and seq > last_sent_seq:
                last_sent_seq = seq
                try:
                    await asyncio.wait_for(websocket.send_bytes(frame), timeout=2.0)
                except asyncio.TimeoutError:
                    logger.warning(f"WebSocket send timeout for {device_sn}, client may be slow")
                except Exception:
                    break
            else:
                await asyncio.sleep(0.005)

    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        if session is not None:
            session.stop()
        if lock.locked():
            lock.release()
