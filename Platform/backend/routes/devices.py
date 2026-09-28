import asyncio
import logging
import subprocess
import sys
import tempfile
import os
import threading
import time
from collections import deque
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

try:
    import jpype
except ModuleNotFoundError:
    jpype = None
try:
    import av
except ModuleNotFoundError:
    av = None
try:
    from PIL import Image
except ModuleNotFoundError:
    Image = None

import io

from services.environment_config_service import get_platform_config
from tools.deveco import resolve_emulator
from tools.hdc import resolve_hdc
from utils.task_supervisor import COMPLETED, FAILED, TIMED_OUT, TaskSupervisor

logger = logging.getLogger("devices")
# 确保 logger 有 handler 输出到 stderr（uvicorn 默认 log_config 可能不包含自定义 logger）
if not logger.handlers:
    import sys as _sys
    _h = logging.StreamHandler(_sys.stderr)
    _h.setFormatter(logging.Formatter("%(asctime)s [%(name)s] %(levelname)s: %(message)s"))
    logger.addHandler(_h)
logger.setLevel(logging.DEBUG)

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
    try:
        tools = get_platform_config().get("tools", {}) or {}
    except Exception:
        tools = {}
    resolution = resolve_hdc(tools)
    return str(resolution.path) if resolution.path else ""


def _find_emulator_path() -> str:
    """Compatibility wrapper around the common DevEco resolver."""
    try:
        tools = get_platform_config().get("tools", {}) or {}
    except Exception:
        tools = {}
    resolved = resolve_emulator(str(tools.get("deveco_path") or ""))
    return str(resolved) if resolved else ""


def _list_emulator_avds() -> tuple[list[dict], str]:
    """Return (emulators, detail). Uses `Emulator -list` to enumerate local HarmonyOS emulators.

    The official `Emulator -list` command (supported since DevEco Studio 6.0.0 Beta3) lists all
    configured emulator instances, including ones that are not currently running. Output is one
    name per line, e.g. "Huawei_Phone", "Pura 90". We also tolerate table/JSON-like output for
    forward compatibility. `-list-avds` is used as a fallback (older DevEco / Android-style).
    """
    emu_path = _find_emulator_path()
    if not emu_path:
        return [], "Emulator CLI not found (configure deveco_path in Environment Config)"
    # Try the official `-list` first; fall back to `-list-avds` for older/alternate builds.
    result: subprocess.CompletedProcess | None = None
    last_err = ""
    for flag in ("-list", "-list-avds"):
        try:
            result = subprocess.run(
                [emu_path, flag],
                capture_output=True, text=True, timeout=10,
                creationflags=WIN_FLAGS,
            )
        except subprocess.TimeoutExpired:
            last_err = f"Emulator {flag} timed out"
            continue
        except OSError as exc:
            last_err = f"Emulator command failed: {exc}"
            continue
        if result.returncode == 0 and (result.stdout or "").strip():
            break
        last_err = (result.stderr or result.stdout or "unknown error").strip() or last_err
        result = None
    if result is None:
        return [], f"Emulator list failed: {last_err or 'no output'}"

    stdout = (result.stdout or "")
    emulators = _parse_emulator_list_output(stdout)
    return emulators, ""


def _parse_emulator_list_output(stdout: str) -> list[dict]:
    """Parse `Emulator -list` output into emulator records.

    Tolerates: one-name-per-line, "name | state" tables, and JSON arrays of objects.
    """
    emulators: list[dict] = []
    seen: set[str] = set()
    text = stdout.strip()
    skip_headers = {"[empty]", "available arm devices:", "available devices:",
                    "name", "emulator name", "device", "id"}

    # JSON array form (forward compat): [{"name": "Pura 90", ...}, ...]
    if text.startswith("[") or text.startswith("{"):
        try:
            import json as _json
            data = _json.loads(text)
            if isinstance(data, dict):
                data = data.get("emulators") or data.get("list") or []
            if isinstance(data, list):
                for item in data:
                    if not isinstance(item, dict):
                        continue
                    name = str(item.get("name") or item.get("emulatorName") or item.get("hvd") or "").strip()
                    if not name or name in seen:
                        continue
                    seen.add(name)
                    status = str(item.get("status") or item.get("state") or "offline").lower()
                    emulators.append({
                        "device_sn": name,
                        "model": name,
                        "status": "online" if status == "online" or status == "running" else "offline",
                        "is_emulator": True,
                    })
            if emulators:
                return emulators
        except Exception:
            pass  # fall through to line parsing

    for raw_line in stdout.splitlines():
        line = raw_line.strip()
        if not line or line.lower() in skip_headers:
            continue
        # Table form: "Pura 90  | running" or "Pura 90  running"
        name = line
        status = "offline"
        for sep in ("|", "\t"):
            if sep in line:
                parts = [p.strip() for p in line.split(sep) if p.strip()]
                if parts:
                    name = parts[0]
                    if len(parts) > 1:
                        status = "online" if parts[1].lower() in {"online", "running", "connected"} else "offline"
                break
        if name.lower() in skip_headers or name in seen:
            continue
        seen.add(name)
        emulators.append({
            "device_sn": name,
            "model": name,
            "status": status,
            "is_emulator": True,
        })
    return emulators


_JVM_STATE = {"broken": False}


def _read_java_release_version(java_home: str) -> str | None:
    release_path = os.path.join(java_home, "release")
    try:
        with open(release_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("JAVA_VERSION"):
                    return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        return None
    return None


def _java_major(version: str) -> int:
    parts = (version or "").split(".")
    try:
        return int(parts[1]) if parts[0] == "1" else int(parts[0])
    except (IndexError, ValueError):
        return 0


def _jvm_home_from_library(jvmpath: str) -> str:
    home = os.path.dirname(os.path.abspath(jvmpath))
    if os.path.basename(home).lower() in {"server", "client"}:
        home = os.path.dirname(home)
    if os.path.basename(home).lower() == "bin":
        home = os.path.dirname(home)
    return home


def _jvm_library_candidates() -> list[str]:
    candidates: list[str] = []
    explicit = os.environ.get("HOS_SCRCPY_JVM")
    if explicit:
        candidates.append(explicit)

    deveco_roots: list[str] = []
    env_deveco = os.environ.get("DEVECO_PATH") or ""
    if env_deveco:
        deveco_roots.append(env_deveco)
    try:
        tools = get_platform_config().get("tools", {}) or {}
    except Exception:
        tools = {}
    configured = str(tools.get("deveco_path") or "").strip()
    if configured:
        deveco_roots.append(configured)
    if sys.platform == "win32":
        deveco_roots += [
            r"D:\DevEco Studio",
            r"C:\DevEco Studio",
            r"C:\Program Files\Huawei\DevEco Studio",
            r"D:\Program Files\Huawei\DevEco Studio",
        ]
    elif sys.platform == "darwin":
        deveco_roots += ["/Applications/DevEco-Studio.app"]

    for root in deveco_roots:
        root = root.rstrip("\\/ ")
        if sys.platform == "win32":
            candidates.append(os.path.join(root, "jbr", "bin", "server", "jvm.dll"))
        elif sys.platform == "darwin":
            candidates.append(os.path.join(root, "Contents", "jbr", "Contents", "Home", "lib", "libjvm.dylib"))
        else:
            candidates.append(os.path.join(root, "jbr", "lib", "server", "libjvm.so"))

    java_home = os.environ.get("JAVA_HOME") or ""
    if java_home:
        if sys.platform == "win32":
            candidates.append(os.path.join(java_home, "bin", "server", "jvm.dll"))
        elif sys.platform == "darwin":
            candidates.append(os.path.join(java_home, "lib", "server", "libjvm.dylib"))
        else:
            candidates.append(os.path.join(java_home, "lib", "server", "libjvm.so"))
    return candidates


def _resolve_jvm_path() -> str | None:
    """Pick a Java 9+ JVM library, preferring verified installations.

    Loading a Java 8 jvm.dll poisons the process: JPype raises "Java version
    too old" but the library stays mapped, and any later JNI call segfaults
    the whole backend. Only JVMs verified as Java 9+ (or explicitly pinned by
    the user) are returned.
    """
    verified: list[str] = []
    unverified: list[str] = []
    for candidate in _jvm_library_candidates():
        if not candidate or not os.path.isfile(candidate):
            continue
        version = _read_java_release_version(_jvm_home_from_library(candidate))
        if version is not None and _java_major(version) < 9:
            logger.info(f"Skipping JVM candidate {candidate}: Java {version} is too old (Java 9+ required)")
            continue
        if version is None:
            unverified.append(candidate)
        else:
            verified.append(candidate)
    return (verified + unverified)[0] if (verified or unverified) else None


def _ensure_jvm():
    if jpype is None:
        return False
    if _JVM_STATE["broken"]:
        return False
    if jpype.isJVMStarted():
        return True
    hos_scrcpy_jar = _get_hos_scrcpy_jar()
    hos_scrcpy_libs_dir = _get_hos_scrcpy_libs_dir()
    if not os.path.isfile(hos_scrcpy_jar):
        logger.warning(f"hosScrcpy JAR not found: {hos_scrcpy_jar}")
        return False
    jars = [hos_scrcpy_jar]
    if os.path.isdir(hos_scrcpy_libs_dir):
        for f in os.listdir(hos_scrcpy_libs_dir):
            if f.endswith(".jar"):
                full = os.path.join(hos_scrcpy_libs_dir, f)
                if full not in jars:
                    jars.append(full)
    jvmpath = _resolve_jvm_path()
    if jvmpath is None:
        _JVM_STATE["broken"] = True
        logger.error(
            "No usable JVM (Java 9+) found for hosScrcpy SDK; H.264 screencast "
            "disabled, falling back to hdc screenshots. Set HOS_SCRCPY_JVM to a "
            "JDK 9+ runtime library, e.g. DevEco Studio's bundled JBR at "
            "<DevEco Studio>\\jbr\\bin\\server\\jvm.dll, or install JDK 11+."
        )
        return False
    try:
        jpype.startJVM(jvmpath=jvmpath, classpath=jars)
    except Exception as e:
        # A failed startJVM may leave the JVM library mapped in-process;
        # touching JPype again would segfault, so latch the failure.
        _JVM_STATE["broken"] = True
        logger.error(f"JVM start failed: {e}; H.264 screencast disabled for this process run")
        return False
    logger.info(f"JVM started ({jvmpath}) with {len(jars)} JARs for hosScrcpy SDK")
    return True


SCREENSHOT_METHODS = [
    ("snapshot_display", "snapshot_display", "-f"),
    ("screenshot", "screenshot", "-f"),
]

def _normalize_stream_mode(mode: str | None) -> str:
    return mode if mode in {"h264", "jpeg"} else "jpeg"


class ScreencastSessionRegistry:
    def __init__(self, cleanup_delay: float = 15.0):
        self.cleanup_delay = cleanup_delay
        self._entries: dict[str, dict] = {}
        self._lock = threading.Lock()

    def acquire(self, device_sn: str, factory):
        with self._lock:
            entry = self._entries.get(device_sn)
            if entry is None:
                session = factory(device_sn)
                if not session.start():
                    return None
                entry = {"session": session, "subscribers": 0, "timer": None}
                self._entries[device_sn] = entry
            timer = entry.get("timer")
            if timer is not None:
                timer.cancel()
                entry["timer"] = None
            entry["subscribers"] += 1
            return entry["session"]

    def release(self, device_sn: str):
        with self._lock:
            entry = self._entries.get(device_sn)
            if entry is None:
                return
            entry["subscribers"] = max(0, entry["subscribers"] - 1)
            if entry["subscribers"] > 0:
                return
            timer = threading.Timer(self.cleanup_delay, self._cleanup, args=(device_sn, entry["session"]))
            timer.daemon = True
            entry["timer"] = timer
            timer.start()

    def _cleanup(self, device_sn: str, session):
        with self._lock:
            entry = self._entries.get(device_sn)
            if entry is None or entry["session"] is not session or entry["subscribers"] > 0:
                return
            self._entries.pop(device_sn, None)
        session.stop()

    def subscriber_count(self, device_sn: str) -> int:
        with self._lock:
            entry = self._entries.get(device_sn)
            return int(entry["subscribers"]) if entry else 0

    def stop_all(self) -> None:
        with self._lock:
            entries = list(self._entries.values())
            self._entries.clear()
        for entry in entries:
            timer = entry.get("timer")
            if timer is not None:
                timer.cancel()
            entry["session"].stop()


def _get_screencast_registry(websocket: WebSocket) -> ScreencastSessionRegistry:
    runtime = websocket.app.state.container.runtime_registry
    return runtime.get_or_create_resource(
        "device:sdk-screencast-registry",
        ScreencastSessionRegistry,
    )


def _get_screencast_lock(websocket: WebSocket, device_sn: str) -> asyncio.Lock:
    runtime = websocket.app.state.container.runtime_registry
    return runtime.get_or_create_resource(
        f"device:screencast-lock:{device_sn}",
        asyncio.Lock,
    )


def _run_hdc(args: list, timeout: int = 15) -> subprocess.CompletedProcess:
    hdc_path = _find_hdc_path()
    if not hdc_path:
        raise FileNotFoundError("hdc")
    command = [hdc_path if arg == "hdc" and idx == 0 else arg for idx, arg in enumerate(args)]
    return subprocess.run(
        command, capture_output=True, text=True, timeout=timeout,
        creationflags=WIN_FLAGS
    )


def _hdc_kill_and_restart():
    """Kill and restart hdc server to recover from stale connections."""
    hdc_path = _find_hdc_path()
    if not hdc_path:
        return
    try:
        subprocess.run([hdc_path, "kill"], capture_output=True, text=True, timeout=5, creationflags=WIN_FLAGS)
        time.sleep(1)
        subprocess.run([hdc_path, "start"], capture_output=True, text=True, timeout=5, creationflags=WIN_FLAGS)
        time.sleep(1)
    except Exception:
        pass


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

            # If no devices found, try restarting hdc server once
            if not output or output == "[Empty]":
                logger.info("No devices found, restarting hdc server...")
                await asyncio.to_thread(_hdc_kill_and_restart)
                result = await asyncio.to_thread(_run_hdc, ["hdc", "list", "targets"])
                output = result.stdout.strip() if result.returncode == 0 else ""

            if output and output != "[Empty]":
                lines = [l.strip() for l in output.split("\n") if l.strip() and l.strip() != "[Empty]"]

                for line in lines:
                    parts = line.split()
                    sn = parts[0] if parts else line
                    devices.append({
                        "device_sn": sn,
                        "status": "online",
                        "model": "",
                        "is_emulator": False,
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

    # Enumerate local HarmonyOS phone emulators (even when not running).
    emulators, emulator_detail = await asyncio.to_thread(_list_emulator_avds)

    # Mark any hdc-detected device whose SN matches a known emulator name as a running emulator.
    emulator_names = {e["device_sn"] for e in emulators}
    for d in devices:
        if d.get("device_sn") in emulator_names:
            d["is_emulator"] = True
            d["status"] = "online"

    return {
        "devices": devices,
        "hdc_available": hdc_available,
        "hdc_detail": hdc_detail,
        "emulators": emulators,
        "emulator_available": bool(emulators),
        "emulator_detail": emulator_detail,
    }


async def _detect_screenshot_method(device_sn: str) -> str | None:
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
    def __init__(
        self,
        device_sn: str,
        method_name: str,
        supervisor: TaskSupervisor,
    ):
        self.device_sn = device_sn
        self.method_name = method_name
        self._supervisor = supervisor
        self._task_id = f"device-screencast-{device_sn}"
        self._latest_frame: bytes | None = None
        self._frame_seq: int = 0
        self._lock = threading.Lock()
        self._running = False
        self._thread: threading.Thread | None = None
        self._consecutive_errors = 0
        self._fatal_error: str | None = None
        self._fps = 0.0
        self._frame_count = 0
        self._fps_start = time.monotonic()
        self._next_cap_proc: subprocess.Popen | None = None
        self._cur_idx: int = 0

    def start(self):
        self._running = True
        self._next_cap_proc = self._start_snapshot(self._cur_idx)
        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._next_cap_proc:
            self._stop_proc(self._next_cap_proc, FAILED)
            self._next_cap_proc = None
        if self._thread:
            self._thread.join(timeout=3)

    def get_frame(self) -> tuple[bytes | None, int, str | None, float]:
        with self._lock:
            return self._latest_frame, self._frame_seq, self._fatal_error, self._fps

    def _popen_hdc(self, args: list) -> subprocess.Popen:
        hdc_path = _find_hdc_path()
        if not hdc_path:
            raise FileNotFoundError("hdc")
        command = [hdc_path if arg == "hdc" and idx == 0 else arg for idx, arg in enumerate(args)]
        process = subprocess.Popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **(
                {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
                if sys.platform == "win32"
                else {"start_new_session": True}
            ),
        )
        self._supervisor.register_process(
            self._task_id,
            process,
            name="device-screenshot",
            owner="device",
            metadata={"device_sn": self.device_sn},
        )
        return process

    def _wait_proc(self, proc: subprocess.Popen, timeout: float = 8.0) -> int:
        outcome = FAILED
        try:
            returncode = proc.wait(timeout=timeout)
            outcome = COMPLETED if returncode == 0 else FAILED
            return returncode
        except subprocess.TimeoutExpired:
            outcome = TIMED_OUT
            self._stop_proc(proc, outcome)
            return -1
        finally:
            self._supervisor.unregister_process(
                self._task_id,
                proc.pid,
                outcome,
            )

    def _stop_proc(self, proc: subprocess.Popen, outcome: str) -> None:
        try:
            proc.kill()
            proc.wait(timeout=2)
        except Exception:
            pass
        finally:
            self._supervisor.unregister_process(
                self._task_id,
                proc.pid,
                outcome,
            )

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

    def _read_local(self, idx: int) -> bytes | None:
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
        self._latest_frame: bytes | None = None
        self._frame_seq: int = 0
        self._raw_seq: int = 0
        self._raw_queue = deque(maxlen=300)
        self._raw_history = deque(maxlen=300)
        self._lock = threading.Lock()
        self._fatal_error: str | None = None
        self._fps = 0.0
        self._frame_count = 0
        self._fps_start = time.monotonic()
        self._device = None
        self._callback = None
        self._capturing = False
        self._codec_ctx = None
        self._stream_parser = None
        self._decoder_lock = threading.Lock()
        self._buffer = bytearray()
        self._decode_error_count = 0

    def _append_raw_chunk(self, data: bytes):
        normalized = self._normalize_h264_chunk(data)
        packets = self._packetize_h264(normalized)
        with self._lock:
            self._raw_queue.append(normalized)
            for packet in packets:
                self._raw_seq += 1
                self._raw_history.append((self._raw_seq, packet))
            self._fatal_error = None

    def _packetize_h264(self, data: bytes) -> list[bytes]:
        if self._stream_parser is None:
            return [data]
        try:
            return [bytes(packet) for packet in self._stream_parser.parse(data) if packet.size > 0]
        except Exception:
            return []

    def get_raw_chunks_since(self, sequence: int) -> list[tuple[int, bytes]]:
        with self._lock:
            return [(seq, data) for seq, data in self._raw_history if seq > sequence]

    def _normalize_h264_chunk(self, data: bytes) -> bytes:
        if data.startswith(b"\x00\x00\x00\x01") or data.startswith(b"\x00\x00\x01"):
            return data
        if len(data) < 5:
            return data
        output = bytearray()
        position = 0
        while position + 4 <= len(data):
            nal_length = int.from_bytes(data[position:position + 4], "big")
            if nal_length <= 0 or position + 4 + nal_length > len(data):
                return data
            output.extend(b"\x00\x00\x00\x01")
            output.extend(data[position + 4:position + 4 + nal_length])
            position += 4 + nal_length
        return bytes(output) if position == len(data) else data

    def _init_decoder(self):
        if av is None:
            raise RuntimeError("PyAV is not installed; SDK H.264 screencast is unavailable")
        self._codec_ctx = av.codec.CodecContext.create('h264', 'r')
        self._codec_ctx.open()
        self._stream_parser = av.codec.CodecContext.create('h264', 'r')
        self._stream_parser.open()

    def _try_decode(self, data: bytes) -> list | None:
        if self._codec_ctx is None:
            return None
        try:
            frames = []
            for packet in self._codec_ctx.parse(data):
                frames.extend(self._codec_ctx.decode(packet))
            if frames:
                return list(frames)
            return []
        except av.error.InvalidDataError:
            return None
        except Exception:
            return None

    def _frames_to_jpeg(self, frames) -> bytes | None:
        if not frames:
            return None
        try:
            img = frames[-1].to_image()
            buf = io.BytesIO()
            img.save(buf, format='JPEG', quality=50)
            return buf.getvalue()
        except Exception:
            return None

    def _decode_h264_to_jpeg(self, data: bytes) -> bytes | None:
        with self._decoder_lock:
            if self._codec_ctx is None:
                return None

            result = self._try_decode(self._normalize_h264_chunk(data))
            if result is not None and len(result) > 0:
                self._buffer.clear()
                return self._frames_to_jpeg(result)
            elif result is not None:
                return None

            self._buffer.extend(self._normalize_h264_chunk(data))

            if len(self._buffer) >= 4096:
                result = self._try_decode(bytes(self._buffer))
                if result is not None and len(result) > 0:
                    self._buffer.clear()
                    return self._frames_to_jpeg(result)

            if len(self._buffer) > 4 * 1024 * 1024:
                self._buffer.clear()

            return None

    def start(self) -> bool:
        if not _ensure_jvm():
            self._fatal_error = "JVM not available"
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
            self._device = HosRemoteDevice(config)

            session_ref = self

            @jpype.JImplements(ScreenCapCallback)
            class PyScreenCapCallback:
                @jpype.JOverride
                def onData(self, byteBuffer):
                    try:
                        if not jpype.isThreadAttachedToJVM():
                            jpype.attachThreadToJVM()
                        if not session_ref._capturing:
                            return
                        remaining = byteBuffer.remaining()
                        if remaining <= 0:
                            return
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
                                JArray = jpype.JClass("java.lang.reflect.Array")
                                JByte = jpype.JClass("java.lang.Byte")
                                arr = JArray.newInstance(JByte.TYPE, remaining)
                                byteBuffer.get(arr)
                                buf = bytearray(remaining)
                                for i in range(remaining):
                                    v = int(arr[i])
                                    buf[i] = v if v >= 0 else v + 256
                                data = bytes(buf)
                            except Exception:
                                data = None
                        if data is None:
                            buf = bytearray(remaining)
                            pos = byteBuffer.position()
                            for i in range(remaining):
                                buf[i] = byteBuffer.get() & 0xFF
                            data = bytes(buf)

                        session_ref._frame_count += 1
                        now = time.monotonic()
                        elapsed = now - session_ref._fps_start
                        if elapsed >= 3.0:
                            with session_ref._lock:
                                session_ref._fps = session_ref._frame_count / elapsed
                                source_fps = session_ref._fps
                            session_ref._frame_count = 0
                            session_ref._fps_start = now
                            logger.info(f"SDK H.264 callback rate for {session_ref.device_sn}: {source_fps:.1f}/s")

                        session_ref._append_raw_chunk(data)
                    except Exception as e:
                        logger.warning(f"SDK onData error: {type(e).__name__}: {e}")

                @jpype.JOverride
                def onException(self, throwable):
                    try:
                        if not jpype.isThreadAttachedToJVM():
                            jpype.attachThreadToJVM()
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
                    if not jpype.isThreadAttachedToJVM():
                        jpype.attachThreadToJVM()

            self._capturing = True
            self._callback = PyScreenCapCallback()
            self._device.startCaptureScreen(self._callback)
            logger.info(f"SDK screencast started for {self.device_sn} (H.264 mode)")
            return True
        except Exception as e:
            logger.warning(f"SDK screencast start failed for {self.device_sn}: {e}")
            self._capturing = False
            self._fatal_error = str(e)
            with self._decoder_lock:
                if self._codec_ctx:
                    self._codec_ctx = None
                self._stream_parser = None
            return False

    def stop(self):
        self._capturing = False
        with self._decoder_lock:
            if self._codec_ctx:
                self._codec_ctx = None
            self._stream_parser = None
        if self._device:
            try:
                self._device.stopCaptureScreen()
            except Exception:
                pass
        logger.info(f"SDK screencast stopped for {self.device_sn}")

    def get_frame(self) -> tuple[bytes | None, int, str | None, float]:
        with self._lock:
            raw_chunks = list(self._raw_queue)
            self._raw_queue.clear()
        for chunk in raw_chunks:
            jpeg_data = self._decode_h264_to_jpeg(chunk)
            if jpeg_data is not None:
                self._latest_frame = jpeg_data
                self._frame_seq += 1
        with self._lock:
            return self._latest_frame, self._frame_seq, self._fatal_error, self._fps


@router.websocket("/{device_sn}/screencast")
async def screencast_ws(websocket: WebSocket, device_sn: str):
    await websocket.accept()
    supervisor = websocket.app.state.container.task_supervisor
    session_registry = _get_screencast_registry(websocket)

    mode = _normalize_stream_mode(websocket.query_params.get("mode"))
    if mode == "h264" and os.path.isfile(_get_hos_scrcpy_jar()):
        session = session_registry.acquire(device_sn, SdkScreencastSession)
        if session is not None:
            last_raw_seq = 0
            await websocket.send_json({"type": "stream_info", "mode": "h264", "codec": "avc1.42E01E"})
            try:
                while True:
                    try:
                        await asyncio.wait_for(websocket.receive_text(), timeout=0.02)
                    except asyncio.TimeoutError:
                        pass
                    chunks = session.get_raw_chunks_since(last_raw_seq)
                    for seq, chunk in chunks:
                        await websocket.send_bytes(chunk)
                        last_raw_seq = seq
                    _, _, fatal_error, _ = session.get_frame()
                    if fatal_error:
                        await websocket.send_json({"type": "fatal_error", "message": fatal_error})
                        break
                    if not chunks:
                        await asyncio.sleep(0.002)
            except (WebSocketDisconnect, Exception):
                pass
            finally:
                session_registry.release(device_sn)
            return

    if mode == "jpeg" and os.path.isfile(_get_hos_scrcpy_jar()):
        session = session_registry.acquire(device_sn, SdkScreencastSession)
        if session is not None:
            last_sent_seq = -1
            await websocket.send_json({"type": "stream_info", "mode": "jpeg"})
            try:
                while True:
                    try:
                        await asyncio.wait_for(websocket.receive_text(), timeout=0.05)
                    except asyncio.TimeoutError:
                        pass
                    frame, seq, fatal_error, _ = session.get_frame()
                    if fatal_error:
                        await websocket.send_json({"type": "fatal_error", "message": fatal_error})
                        break
                    if frame is not None and seq > last_sent_seq:
                        await websocket.send_bytes(frame)
                        last_sent_seq = seq
                    else:
                        await asyncio.sleep(0.005)
            except (WebSocketDisconnect, Exception):
                pass
            finally:
                session_registry.release(device_sn)
            return

    lock = _get_screencast_lock(websocket, device_sn)
    if lock.locked():
        await websocket.send_json({"type": "status", "message": "已有投屏连接，正在等待释放"})
    await lock.acquire()

    session = None

    if os.path.isfile(_get_hos_scrcpy_jar()):
        sdk_session = SdkScreencastSession(device_sn)
        if sdk_session.start():
            session = sdk_session

    if session is None:
        method_name = await _detect_screenshot_method(device_sn)
        if not method_name:
            try:
                await websocket.send_json({"type": "fatal_error", "message": "无法检测到可用的截图方法"})
            except Exception:
                pass
            await websocket.close()
            return
        session = ScreencastSession(device_sn, method_name, supervisor)
        session.start()

    await websocket.send_json({"type": "stream_info", "mode": "jpeg"})

    last_sent_seq = -1

    try:
        while True:
            try:
                await asyncio.wait_for(websocket.receive_text(), timeout=0.05)
            except asyncio.TimeoutError:
                pass

            frame, seq, fatal_error, fps = session.get_frame()

            if fatal_error:
                if isinstance(session, SdkScreencastSession):
                    session.stop()
                    logger.info(f"SDK screencast failed for {device_sn}, falling back to hdc screenshots")
                    method_name = await _detect_screenshot_method(device_sn)
                    if method_name:
                        session = ScreencastSession(
                            device_sn,
                            method_name,
                            supervisor,
                        )
                        session.start()
                        last_sent_seq = -1
                        continue
                try:
                    await websocket.send_json({"type": "fatal_error", "message": fatal_error})
                except Exception:
                    pass
                break

            if frame is not None and seq > last_sent_seq:
                last_sent_seq = seq
                try:
                    await websocket.send_bytes(frame)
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
