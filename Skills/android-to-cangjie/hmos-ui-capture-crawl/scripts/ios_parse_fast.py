#!/usr/bin/env python3
"""
iOS 模拟器/真机页面遍历工具（加速版）
功能：遍历每个页面，保存截图、View XML（XCUIElement 树）、屏幕身份信息

驱动 = WebDriverAgent (WDA, Appium 标准)，全走 HTTP JSON API（标准库 urllib，无第三方依赖）。
产物契约与 Android `android_parse_fast.py` 逐字节对齐，供下游 `hmos-batch-ui-align` 零改动消费。

设计规范唯一权威：skills/hmos-ui-capture-crawl/IOS_CAPTURE_DESIGN.md

结构（镜像 Android 两层）：
1. IOSDriver     —— 设备层，与 Android ADBHelper 同名同签名的原语（全走 WDA）
2. iOS 视图树解析 + PageCrawler —— 图模型 BFS / 断点续跑 / 报告
   屏幕身份 = 布局模板哈希（§4.2，承担 Android activity_key 的角色），
   frontier = (来源屏幕, 元素语义 id) 边级去重 + 同构列表代表采样 + 共享 chrome 全局一次
"""

import time
import json
import re
import base64
import html as html_module
import shutil
import urllib.request
import urllib.error
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Optional


# ─────────────────────────────────────────────
# 默认配置值（对标 Android 脚本；新增 WDA / iOS 相关项）
# ─────────────────────────────────────────────
WDA_URL_DEFAULT = "http://127.0.0.1:8100"   # 见 IOS_CAPTURE_DESIGN.md §2.4 默认 wda-url
UDID_DEFAULT = None                          # 对标 Android --device；None=自动选 booted 模拟器
IDLE_POLL_INTERVAL_DEFAULT = 0.2
IDLE_TIMEOUT_DEFAULT = 5
MAX_PAGES_DEFAULT = 500
MAX_SCROLLS_DEFAULT = 10
SCROLL_DURATION_S_DEFAULT = 0.3              # WDA drag duration 单位是秒
BACK_MAX_DEFAULT = 10
HTTP_TIMEOUT_DEFAULT = 30

# §4.1 交互控件类型白名单（短类型名，已去掉 XCUIElementType 前缀）
IOS_INTERACTIVE_TYPES = {
    "Button", "Cell", "Link", "SegmentedControl", "Switch", "TextField",
    "SecureTextField", "SearchField", "Slider", "Stepper", "PageIndicator",
    "MenuItem", "Key", "Tab",
}
# §4.5 弱信号：带非空 name 且属于这些类型 + accessible，才勉强纳入
IOS_WEAK_TYPES = {"StaticText", "Image", "Other"}
# §4.2 overlay 检测类型（替代 Android window-focus overlay 判定）
IOS_OVERLAY_TYPES = {"Alert", "Sheet", "Popover", "ActionSheet"}
# §4.2 / §3 可滚动容器类型白名单
IOS_SCROLL_TYPES = {"ScrollView", "Table", "CollectionView"}

# 复用 Android 的跳过 resource-id（iOS 里 resource-id=accessibilityIdentifier）
SKIP_RESOURCE_ID_PATTERNS_DEFAULT = [
    "statusBarBackground",
    "navigationBarBackground",
    "StatusBar",
]
ROOT_RECOVERY_CLICKS_DEFAULT = []

# §4.2 图遍历参数（布局模板身份 + 边模型）
SETTLE_TIMEOUT_S = 4        # tap 后等待屏幕模板身份定型的上限（秒）
SAMPLE_GROUP_MIN = 4        # 滚动区内同构可点击元素达到该数量视为数据列表（触发代表采样）
SAMPLE_KEEP = 2             # 每个同构组只探索的代表元素个数
MAX_NODE_NAV_FAILURES = 3   # 到某屏幕的导航连续失败该次数后，放弃该屏幕的剩余待探索边


# ─────────────────────────────────────────────
# 小工具：从 PNG 头（IHDR）读取像素宽高（无需 PIL）
# ─────────────────────────────────────────────
def _png_size(data: bytes) -> Optional[tuple[int, int]]:
    # PNG: 8字节签名 + 4字节长度 + "IHDR" + 4字节宽 + 4字节高
    if not data or len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    try:
        w = int.from_bytes(data[16:20], "big")
        h = int.from_bytes(data[20:24], "big")
        return (w, h)
    except Exception:
        return None


# ─────────────────────────────────────────────
# IOSDriver：封装所有 WDA 设备通信与交互操作
#   与 Android ADBHelper 同名同签名的原语（见 IOS_CAPTURE_DESIGN.md §Phase 1）
#   全部交互坐标对外一律用「像素」（与 Android/meta 契约一致），
#   在 driver 内部换算成 WDA 需要的「逻辑 points」（见 §4.3）。
# ─────────────────────────────────────────────
class IOSDriver:

    def __init__(
        self,
        wda_url=WDA_URL_DEFAULT,
        udid=UDID_DEFAULT,
        bundle_id=None,
        idle_poll_interval=IDLE_POLL_INTERVAL_DEFAULT,
        idle_timeout=IDLE_TIMEOUT_DEFAULT,
        scroll_duration_s=SCROLL_DURATION_S_DEFAULT,
        http_timeout=HTTP_TIMEOUT_DEFAULT,
    ):
        self.wda_url = wda_url.rstrip("/")
        self.udid = udid                # 对标 Android device_serial；仅模拟器兜底时用
        self.bundle_id = bundle_id
        self.idle_poll_interval = idle_poll_interval
        self.idle_timeout = idle_timeout
        self.scroll_duration_s = scroll_duration_s
        self.http_timeout = http_timeout
        self.session_id: Optional[str] = None
        self.scale: float = 2.0         # §4.3 points→pixels，默认 2x，check_device 时探测校正

    # ── 底层 HTTP（标准库 urllib，不引第三方）──

    def _url(self, path: str, with_session: bool = False) -> str:
        if with_session and self.session_id:
            return f"{self.wda_url}/session/{self.session_id}{path}"
        return f"{self.wda_url}{path}"

    def _get(self, path: str, with_session: bool = False, timeout=None) -> Optional[dict]:
        url = self._url(path, with_session)
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=timeout or self.http_timeout) as resp:
                body = resp.read().decode("utf-8", "replace")
            return json.loads(body) if body.strip().startswith("{") else {"raw": body}
        except urllib.error.URLError as e:
            print(f"  [WARN] WDA GET 失败 {path}: {e}")
            return None
        except Exception as e:
            print(f"  [WARN] WDA GET 异常 {path}: {e}")
            return None

    def _get_text(self, path: str, timeout=None) -> str:
        url = self._url(path)
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=timeout or self.http_timeout) as resp:
                return resp.read().decode("utf-8", "replace")
        except Exception as e:
            print(f"  [WARN] WDA GET(text) 失败 {path}: {e}")
            return ""

    def _post(self, path: str, body: dict, with_session: bool = False, timeout=None) -> Optional[dict]:
        url = self._url(path, with_session)
        try:
            data = json.dumps(body).encode("utf-8")
            req = urllib.request.Request(
                url, data=data, method="POST",
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=timeout or self.http_timeout) as resp:
                text = resp.read().decode("utf-8", "replace")
            return json.loads(text) if text.strip().startswith("{") else {"raw": text}
        except urllib.error.URLError as e:
            print(f"  [WARN] WDA POST 失败 {path}: {e}")
            return None
        except Exception as e:
            print(f"  [WARN] WDA POST 异常 {path}: {e}")
            return None

    # ── 坐标换算（§4.3：对外像素，对内 points）──

    def _to_points(self, px: float) -> float:
        return px / self.scale if self.scale else px

    # ── check_device（对标 ADBHelper.check_device）──
    #   见 IOS_CAPTURE_DESIGN.md §3 / §Phase 1：GET /status 校验 WDA 就绪 +
    #   simctl 兜底自动启一台 booted 模拟器；未起 WDA 清晰报错并返回 False。
    def check_device(self) -> bool:
        # 1) 模拟器兜底：若未指定 udid，尝试用 simctl 找一台已 booted 的模拟器
        if self.udid is None:
            booted = self._simctl_booted_udid()
            if booted:
                self.udid = booted
                print(f" 未指定 --udid，自动选择已启动模拟器: {self.udid}")
            else:
                print(" 未指定 --udid 且未发现 booted 模拟器（真机请显式传 --udid）")

        # 2) 校验 WDA 就绪（核心热路径，模拟器/真机通吃）
        status = self._get("/status")
        if not status:
            print(f" [ERR] 无法连接 WebDriverAgent（{self.wda_url}）。")
            print("       请先启动 WDA（建议 Appium 预置 WDA），确认 GET /status 返回就绪。")
            print("       真机还需 iproxy/usbmux 端口转发到 8100。")
            return False
        ready = True
        val = status.get("value", {}) if isinstance(status, dict) else {}
        if isinstance(val, dict) and "ready" in val:
            ready = bool(val.get("ready"))
        if not ready:
            print(f" [ERR] WDA 未就绪: {val}")
            return False
        sess = ""
        if isinstance(status, dict):
            sess = status.get("sessionId") or val.get("sessionId", "")
        print(f" WDA 就绪 ({self.wda_url})，设备: {self.udid or '真机/未知'}，既有 session={sess or '无'}")

        # 3) 建立/复用 session（/wda/tap 等交互原语需要 session）
        if not self._ensure_session():
            print(" [ERR] 无法建立 WDA session")
            return False

        # 4) 探测 scale（§4.3：screenshot 像素 / source 根节点 points）
        self._detect_scale()
        return True

    def _simctl_booted_udid(self) -> Optional[str]:
        import subprocess
        try:
            out = subprocess.run(
                ["xcrun", "simctl", "list", "devices", "booted"],
                capture_output=True, timeout=15, encoding="utf-8", errors="replace",
            ).stdout or ""
        except Exception:
            return None
        m = re.search(r"\(([0-9A-Fa-f-]{36})\)\s*\(Booted\)", out)
        return m.group(1) if m else None

    def _ensure_session(self) -> bool:
        # 优先复用 /status 里的 sessionId；否则新建（capabilities 里固化默认值）
        st = self._get("/status")
        if st:
            sid = st.get("sessionId")
            if not sid and isinstance(st.get("value"), dict):
                sid = st["value"].get("sessionId")
            if sid:
                self.session_id = sid
                return True
        caps = {
            "capabilities": {
                "alwaysMatch": {
                    # §4.6 关闭 quiescence；§4.5 自动接受系统弹窗
                    "shouldWaitForQuiescence": False,
                    "shouldUseCompactResponses": True,
                    "autoAcceptAlerts": True,
                }
            }
        }
        if self.bundle_id:
            caps["capabilities"]["alwaysMatch"]["bundleId"] = self.bundle_id
        resp = self._post("/session", caps)
        if resp and resp.get("sessionId"):
            self.session_id = resp["sessionId"]
            return True
        if resp and isinstance(resp.get("value"), dict) and resp["value"].get("sessionId"):
            self.session_id = resp["value"]["sessionId"]
            return True
        return False

    def _detect_scale(self):
        # §4.3：scale = screenshot 像素宽 / source 根节点 points 宽
        data = self.screencap_bytes()
        size = _png_size(data) if data else None
        xml = self.dump_xml_quick()
        root_w = None
        if xml:
            import xml.etree.ElementTree as ET
            try:
                root = ET.fromstring(xml)
                root_w = float(root.get("width", "0")) or None
            except Exception:
                root_w = None
        if size and root_w and root_w > 0:
            raw = size[0] / root_w
            # 就近吸附到 1/2/3（常见 Retina 倍率），偏差大则保留浮点
            for cand in (1.0, 2.0, 3.0):
                if abs(raw - cand) <= 0.15:
                    self.scale = cand
                    break
            else:
                self.scale = round(raw, 3)
            print(f" 📐 scale 探测: screenshot={size[0]}px / root={root_w}pt = {self.scale}x")
        else:
            print(f" [WARN] scale 探测失败，沿用默认 {self.scale}x")

    # ── wait_for_idle（§4.6：关 quiescence，改轮询 /source 稳定 + 硬超时）──
    def wait_for_idle(self):
        deadline = time.time() + self.idle_timeout
        prev_keys = None
        interval = self.idle_poll_interval
        while time.time() < deadline:
            time.sleep(interval)
            interval = min(interval * 1.5, 0.5)
            xml = self.dump_xml_quick()
            keys = self._quick_keys(xml)
            if prev_keys is not None and keys == prev_keys:
                return  # 连续两次视图树 key 集合相同 → 视为稳定
            prev_keys = keys
        # 硬超时兜底：超时即继续（常驻动画页不阻塞）
        print(f"  [WARN] 等待 UI 空闲超时 ({self.idle_timeout}s)，继续执行")

    @staticmethod
    def _quick_keys(xml_content: str) -> frozenset:
        # driver 内部轻量 key（type/name/label），不依赖解析层
        import xml.etree.ElementTree as ET
        if not xml_content:
            return frozenset()
        try:
            root = ET.fromstring(xml_content)
        except Exception:
            return frozenset()
        keys = set()
        for el in root.iter():
            keys.add((el.tag, el.get("name", ""), el.get("label", "")))
        return frozenset(keys)

    # ── get_current_screen（对标 get_current_activity）──
    #   见 IOS_CAPTURE_DESIGN.md §3 / §4.2：返 bundleId + navTitle + tabSel。
    #   同时合成 current_focus / resumed_activity 两个键，保 report/命名逻辑可用。
    def get_current_screen(self, xml_content: Optional[str] = None) -> dict:
        info: dict = {}
        # 1) activeAppInfo → bundleId
        app = self._get("/wda/activeAppInfo", with_session=True)
        bundle = ""
        if app and isinstance(app.get("value"), dict):
            bundle = app["value"].get("bundleId", "") or ""
            info["pid"] = app["value"].get("pid")
        if not bundle:
            bundle = self.bundle_id or ""
        info["bundle_id"] = bundle

        # 2) navTitle + tabSel 从视图树提取
        if xml_content is None:
            xml_content = self.dump_xml_quick()
        nav_title, tab_sel = self._extract_nav_tab(xml_content)
        info["nav_title"] = nav_title
        info["tab_selected"] = tab_sel

        # 3) 合成 Android 兼容键（供 report + _screen_name 复用）
        short = bundle.split(".")[-1] if bundle else "app"
        focus_name = nav_title or tab_sel or short
        info["current_focus"] = f"{bundle}/{focus_name}"
        info["resumed_activity"] = f"{bundle}/{focus_name}"
        return info

    @staticmethod
    def _extract_nav_tab(xml_content: str) -> tuple[str, str]:
        import xml.etree.ElementTree as ET
        if not xml_content:
            return "", ""
        try:
            root = ET.fromstring(xml_content)
        except Exception:
            return "", ""
        nav_title = ""
        tab_sel = ""
        for el in root.iter():
            short = IOSParseMixin._short_type(el.tag)
            if not nav_title and short == "NavigationBar":
                nav_title = el.get("name", "") or el.get("label", "")
            if short == "TabBar":
                # 选中的 tab：value=="1" 或 selected=="true"
                for child in el.iter():
                    cshort = IOSParseMixin._short_type(child.tag)
                    if cshort in ("Button", "Tab", "Cell"):
                        if child.get("value") == "1" or child.get("selected") == "true":
                            tab_sel = child.get("name", "") or child.get("label", "")
                            break
        return nav_title, tab_sel

    # ── tap / long_press / tap_or_long_press（坐标为像素，内部换 points）──
    def tap(self, x: int, y: int):
        # WDA 坐标点按端点是 /wda/tap（无 element-id 后缀）；旧写法 /wda/tap/0、/wda/tap/nil 在当前
        # WDA(15.x) 返 404，导致所有导航点击静默失败、只能采到根页。
        self._post("/wda/tap", {"x": self._to_points(x), "y": self._to_points(y)}, with_session=True)
        self.wait_for_idle()

    def long_press(self, x: int, y: int, duration_s: float = 1.0):
        self._post(
            "/wda/touchAndHold",
            {"x": self._to_points(x), "y": self._to_points(y), "duration": duration_s},
            with_session=True,
        )
        self.wait_for_idle()

    def tap_or_long_press(self, x: int, y: int, is_long_click: bool = False):
        if is_long_click:
            self.long_press(x, y)
        else:
            self.tap(x, y)

    # ── press_back（§4.7：best-effort，非核心遍历依赖）──
    def press_back(self):
        # 优先点导航栏返回按钮，兜底左缘 edge-swipe
        xml = self.dump_xml_quick()
        back_center = self._find_back_button(xml)
        if back_center:
            self.tap(back_center[0], back_center[1])
            return
        # edge-swipe：从左缘往右拖（像素坐标，内部换 points）
        import xml.etree.ElementTree as ET
        h_px = 400
        try:
            root = ET.fromstring(xml) if xml else None
            if root is not None:
                h_px = int(float(root.get("height", "0")) * self.scale) or 400
        except Exception:
            pass
        self._post(
            "/wda/dragfromtoforduration",
            {
                "fromX": self._to_points(2), "fromY": self._to_points(h_px // 2),
                "toX": self._to_points(int(200 * self.scale)), "toY": self._to_points(h_px // 2),
                "duration": 0.2,
            },
            with_session=True,
        )
        self.wait_for_idle()

    def _find_back_button(self, xml_content: str) -> Optional[tuple[int, int]]:
        import xml.etree.ElementTree as ET
        if not xml_content:
            return None
        try:
            root = ET.fromstring(xml_content)
        except Exception:
            return None
        for el in root.iter():
            if IOSParseMixin._short_type(el.tag) != "Button":
                continue
            name = (el.get("name", "") + el.get("label", "")).lower()
            if "back" in name or "返回" in name:
                rect = IOSParseMixin._rect_of(el)
                if rect:
                    x, y, w, h = rect
                    cx = int((x + w / 2) * self.scale)
                    cy = int((y + h / 2) * self.scale)
                    return (cx, cy)
        return None

    # ── dump_xml_quick / get_view_xml_fast（GET /source?format=xml）──
    def dump_xml_quick(self) -> str:
        # WDA /source 在复杂 App 上可能慢/超大：加超时（§4.1 性能）
        raw = self._get_text("/source?format=xml", timeout=self.http_timeout)
        if not raw:
            return ""
        # WDA 所有端点都返 JSON 信封 {"value": "<?xml ...>"}，XML 是转义字符串（与 /screenshot 一致）。
        # 必须解封取 value，否则 ET.fromstring 会在第 0 列的 '{' 处报 not well-formed。
        s = raw.lstrip()
        if s.startswith("{"):
            try:
                val = json.loads(raw).get("value")
                if isinstance(val, str):
                    return val
            except Exception:
                pass
        return raw  # 已是裸 XML（某些 WDA 代理/版本直出）则原样返回

    def get_view_xml_fast(self, page_dir: Path) -> str:
        local_path = page_dir / "view.xml"
        xml_content = self.dump_xml_quick()
        if xml_content:
            local_path.write_text(xml_content, encoding="utf-8")
        return xml_content

    # ── screencap_bytes / take_screenshot（§4.3 记录 scale）──
    def screencap_bytes(self) -> Optional[bytes]:
        resp = self._get("/screenshot")
        if resp and isinstance(resp.get("value"), str):
            try:
                return base64.b64decode(resp["value"])
            except Exception:
                pass
        # 模拟器兜底：simctl io booted screenshot
        if self.udid:
            import subprocess, tempfile, os
            try:
                tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
                tmp.close()
                subprocess.run(
                    ["xcrun", "simctl", "io", self.udid, "screenshot", tmp.name],
                    capture_output=True, timeout=15,
                )
                data = Path(tmp.name).read_bytes()
                os.unlink(tmp.name)
                return data
            except Exception:
                print("  [WARN] simctl 截图兜底失败")
        return None

    def take_screenshot(self, page_dir: Path):
        local_path = page_dir / "screenshot.png"
        data = self.screencap_bytes()
        if data:
            local_path.write_bytes(data)
        else:
            print("  [WARN] 截图失败（WDA /screenshot 与 simctl 兜底均无输出）")

    # ── scroll_to_position（§3：/wda/dragfromtoforduration；坐标为像素）──
    def scroll_to_position(self, container_bounds: tuple[int, int, int, int], scroll_index: int):
        if scroll_index <= 0:
            return
        x1, y1, x2, y2 = container_bounds
        cx = (x1 + x2) // 2
        height = y2 - y1
        swipe_from_y = y1 + int(height * 0.7)
        swipe_to_y = y1 + int(height * 0.3)
        for _ in range(scroll_index):
            self._post(
                "/wda/dragfromtoforduration",
                {
                    "fromX": self._to_points(cx), "fromY": self._to_points(swipe_from_y),
                    "toX": self._to_points(cx), "toY": self._to_points(swipe_to_y),
                    "duration": self.scroll_duration_s,
                },
                with_session=True,
            )
            self.wait_for_idle()

    # ── replay_scroll（按配方复现滚动：沿轴 v/h 各滑 count 次；供导航重放到达滚动位/分页）──
    def replay_scroll(self, container_bounds: tuple, recipe: list):
        x1, y1, x2, y2 = container_bounds
        cx = (x1 + x2) // 2
        cy = (y1 + y2) // 2
        w = x2 - x1
        h = y2 - y1
        for axis, count in recipe:
            for _ in range(int(count)):
                if axis == "h":
                    fx, fy, tx, ty = x1 + int(w * 0.8), cy, x1 + int(w * 0.2), cy
                else:
                    fx, fy, tx, ty = cx, y1 + int(h * 0.7), cx, y1 + int(h * 0.3)
                self._post(
                    "/wda/dragfromtoforduration",
                    {"fromX": self._to_points(fx), "fromY": self._to_points(fy),
                     "toX": self._to_points(tx), "toY": self._to_points(ty),
                     "duration": self.scroll_duration_s},
                    with_session=True,
                )
                self.wait_for_idle()

    # ── grant_permissions（§4.5：模拟器 simctl privacy grant；真机运行时自动接受弹窗）──
    def grant_permissions(self, bundle_id: str):
        if not bundle_id:
            return
        if self.udid:
            import subprocess
            try:
                out = subprocess.run(
                    ["xcrun", "simctl", "privacy", self.udid, "grant", "all", bundle_id],
                    capture_output=True, timeout=15, encoding="utf-8", errors="replace",
                )
                if out.returncode == 0:
                    print(f" ✅ simctl 已授权（模拟器）: all → {bundle_id}")
                else:
                    print(f" [WARN] simctl privacy grant 失败（可能是真机/权限名不支持）")
            except Exception as e:
                print(f" [WARN] simctl privacy grant 异常: {e}")
        else:
            # 真机无命令行预授权（诚实声明，见 §4.5）；靠 session autoAcceptAlerts 兜底
            print(" [INFO] 真机无命令行预授权，依赖 autoAcceptAlerts 运行时接受弹窗（ATT 等仍可能挡路）")

    # ── restart（§4.4：terminate + launch；不杀 WDA、session 不重连）──
    def restart(self, bundle_id: str):
        if not bundle_id:
            print("  [WARN] 缺少 bundle_id，无法重启")
            return
        self._post("/wda/apps/terminate", {"bundleId": bundle_id}, with_session=True)
        time.sleep(0.8)
        self._post("/wda/apps/launch", {"bundleId": bundle_id}, with_session=True)
        self.wait_for_idle()

    def flush_pending_pulls(self):
        # iOS 无异步 pull，占位以对齐 Android 调用点
        return


# ─────────────────────────────────────────────
# IOSParseMixin：iOS 视图树解析层（§Phase 2）
#   实例方法（需 self.scale 做 points→pixels 换算，§4.3）。
#   输出键与 Android 完全一致：
#     class/text/resource-id/content-desc/bounds/center/long-clickable/scroll_index
# ─────────────────────────────────────────────
class IOSParseMixin:

    # ── 类型/矩形工具 ──

    @staticmethod
    def _short_type(tag: str) -> str:
        # "XCUIElementTypeButton" → "Button"
        if tag.startswith("XCUIElementType"):
            return tag[len("XCUIElementType"):]
        return tag

    # ── 布局模板身份（§4.2：承担 Android 版 activity_key 的角色）──
    #   判据：布局模板相同 = 同一屏幕（同模板不同数据 —— 列表行数、文案、数值 —— 不改变身份；
    #   模板变化 —— 进新页 / 弹浮层 / 内容区结构变 —— 才算新屏幕）。规范化规则：
    #     1. 只保留类型层级结构，丢弃全部文案 / 数值 / rect；
    #     2. 形状相同的兄弟子树折叠为一个（N 行列表 ≡ 1 行）；
    #     3. 稳定标识仅取 name != label 的 name（显式 accessibilityIdentifier），
    #        且仅限滚动容器外（滚动区 = 数据区，标识可能随数据生成）；
    #     4. 键盘子树不参与模板（焦点在不在输入框不构成新屏幕）。

    def _template_tree(self, el, in_scroll: bool = False) -> tuple:
        short = self._short_type(el.tag)
        name = el.get("name", "")
        label = el.get("label", "")
        sid = name if (name and name != label and not in_scroll) else ""
        child_in = in_scroll or (short in IOS_SCROLL_TYPES)
        children = []
        seen = set()
        for c in list(el):
            if self._short_type(c.tag) == "Keyboard":
                continue
            sub = self._template_tree(c, child_in)
            if sub not in seen:
                seen.add(sub)
                children.append(sub)
        return (short, sid, tuple(children))

    def _subtree_template_hash(self, el) -> str:
        # 单个元素的子树模板哈希（供同构列表元素分组 / 代表采样）
        from hashlib import md5
        return md5(repr(self._template_tree(el, in_scroll=True)).encode("utf-8")).hexdigest()[:12]

    def screen_key(self, xml_content: str) -> str:
        from hashlib import md5
        import xml.etree.ElementTree as ET
        if not xml_content:
            return "tpl:empty"
        try:
            root = ET.fromstring(xml_content)
        except ET.ParseError:
            return "tpl:parse_err"
        overlay = ""
        for el in root.iter():
            short = self._short_type(el.tag)
            if short in IOS_OVERLAY_TYPES:
                overlay = short
                break
        tpl_hash = md5(repr(self._template_tree(root)).encode("utf-8")).hexdigest()[:16]
        # overlay 已含在模板内，后缀仅为日志可读性
        return f"tpl:{tpl_hash}|overlay={overlay}" if overlay else f"tpl:{tpl_hash}"

    @staticmethod
    def _rect_of(el) -> Optional[tuple[float, float, float, float]]:
        try:
            x = float(el.get("x", "0"))
            y = float(el.get("y", "0"))
            w = float(el.get("width", "0"))
            h = float(el.get("height", "0"))
            return (x, y, w, h)
        except Exception:
            return None

    def _bounds_px(self, x: float, y: float, w: float, h: float) -> str:
        # §4.3：落盘 bounds 一律换算成 pixels，复刻 Android [x1,y1][x2,y2] 契约
        s = self.scale
        x1 = int(round(x * s)); y1 = int(round(y * s))
        x2 = int(round((x + w) * s)); y2 = int(round((y + h) * s))
        return f"[{x1},{y1}][{x2},{y2}]"

    # ── parse_bounds_center（§4.3；bounds 已是 pixel 字符串）──

    @staticmethod
    def parse_bounds_center(bounds: str) -> Optional[tuple[int, int]]:
        m = re.findall(r"\d+", bounds)
        if len(m) == 4:
            x1, y1, x2, y2 = map(int, m)
            return ((x1 + x2) // 2, (y1 + y2) // 2)
        return None

    def _is_onscreen(self, x, y, w, h, win_w, win_h) -> bool:
        # §4.3 离屏元素过滤：rect 为负 / 尺寸<=0 / 完全在窗口外 → 丢弃
        if w <= 0 or h <= 0:
            return False
        if x + w <= 0 or y + h <= 0:
            return False
        if win_w and x >= win_w:
            return False
        if win_h and y >= win_h:
            return False
        return True

    # ── get_clickable_elements（§4.1 启发式；输出键对齐 Android）──

    def get_clickable_elements(self, xml_content: str) -> list[dict]:
        import xml.etree.ElementTree as ET

        elements: list[dict] = []
        if not xml_content:
            return elements
        try:
            root = ET.fromstring(xml_content)
        except ET.ParseError as e:
            print(f"  [WARN] XML 解析失败: {e}")
            return elements

        win_rect = self._rect_of(root)
        win_w = win_rect[2] if win_rect else 0
        win_h = win_rect[3] if win_rect else 0

        for el in root.iter():
            short = self._short_type(el.tag)

            enabled = el.get("enabled", "true") != "false"
            visible = el.get("visible", "true") != "false"
            if not enabled or not visible:
                continue

            rect = self._rect_of(el)
            if not rect:
                continue
            x, y, w, h = rect
            if not self._is_onscreen(x, y, w, h, win_w, win_h):
                continue

            name = el.get("name", "")
            accessible = el.get("accessible", "") == "true"

            # 纳入条件（§4.1）
            include = False
            if short in IOS_INTERACTIVE_TYPES:
                include = True
            elif short in IOS_WEAK_TYPES and name and accessible:
                include = True  # 弱信号（实测调参）

            if not include:
                continue

            bounds = self._bounds_px(x, y, w, h)
            label = el.get("label", "")
            value = el.get("value", "")
            # text 对齐 Android：优先可读文本（label/value/name）
            text = label or value or name

            base_info = {
                "class": el.tag,                 # 保留完整 XCUIElementType 名
                "text": text,
                "resource-id": name,             # accessibilityIdentifier
                "content-desc": label,           # 无障碍标签
                "bounds": bounds,
                "center": self.parse_bounds_center(bounds),
                "tpl": self._subtree_template_hash(el),  # 子树模板（同构列表元素分组用）
            }
            # long-clickable：iOS 基本无对应，默认 False（§4.1）
            elements.append({**base_info, "long-clickable": False})

        return elements

    # ── _extract_node_keys（type/name/label/value 节点键集合）──
    #   本文件内部已不用（滚动补采改用 _scroll_progress_keys），但它是兄弟 skill 的依赖：
    #   hmos-ui-capture-targeted/scripts/page_capture.py 的 WDA 滚动到底判定调用它，勿删。

    def _extract_node_keys(self, xml_content: str) -> set:
        import xml.etree.ElementTree as ET
        keys: set = set()
        if not xml_content:
            return keys
        try:
            root = ET.fromstring(xml_content)
        except ET.ParseError:
            return keys
        for el in root.iter():
            keys.add((
                el.tag,
                el.get("name", ""),
                el.get("label", ""),
                el.get("value", ""),
            ))
        return keys

    # ── find_scrollable_containers（type 白名单）──

    def find_scrollable_containers(self, xml_content: str) -> list[dict]:
        import xml.etree.ElementTree as ET
        containers: list[dict] = []
        if not xml_content:
            return containers
        try:
            root = ET.fromstring(xml_content)
        except ET.ParseError:
            return containers

        for el in root.iter():
            short = self._short_type(el.tag)
            if short not in IOS_SCROLL_TYPES:
                continue
            rect = self._rect_of(el)
            if not rect:
                continue
            x, y, w, h = rect
            if h <= 0:
                continue
            x1 = int(round(x * self.scale)); y1 = int(round(y * self.scale))
            x2 = int(round((x + w) * self.scale)); y2 = int(round((y + h) * self.scale))
            if y2 - y1 < 200:  # 与 Android 一致：太矮的不算
                continue
            containers.append({
                "bounds": (x1, y1, x2, y2),
                "class": el.tag,
                "resource-id": el.get("name", ""),
            })

        containers.sort(
            key=lambda c: (c["bounds"][2] - c["bounds"][0]) * (c["bounds"][3] - c["bounds"][1]),
            reverse=True,
        )
        return containers

    # ── find_element_on_screen（§4.2：语义定位，不用 bounds —— iOS 动态布局下坐标会漂移）──
    #   sem_id = (class, resource-id, text, content-desc, ordinal)；
    #   同屏同语义的重复元素靠 ordinal（同语义序号）区分，接管 bounds 原先的消歧职责。

    def find_element_on_screen(self, xml_content: str, sem_id: tuple) -> Optional[dict]:
        cls, rid, text, desc = sem_id[0], sem_id[1], sem_id[2], sem_id[3]
        ordinal = sem_id[4] if len(sem_id) > 4 else 0
        candidates = [
            e for e in self.get_clickable_elements(xml_content)
            if (not cls or e.get("class", "") == cls)
            and e.get("resource-id", "") == rid
            and e.get("text", "") == text
            and e.get("content-desc", "") == desc
        ]
        if not candidates:
            return None
        return candidates[ordinal] if isinstance(ordinal, int) and 0 <= ordinal < len(candidates) else candidates[0]


# ─────────────────────────────────────────────
# PageCrawler：UI 遍历逻辑、页面采集、断点续跑、报告生成
#   复用 Android 的 BFS/断点续跑/report 思路（本文件内自带，不 import android 脚本）。
#   把对 activity_key 的依赖替换为 screen_key（§4.2 两处：去重 + 导航自校验）。
# ─────────────────────────────────────────────
class PageCrawler(IOSParseMixin):

    def __init__(
        self,
        driver: IOSDriver,
        bundle_id: str,
        output_dir: str,
        max_pages=MAX_PAGES_DEFAULT,
        max_scrolls=MAX_SCROLLS_DEFAULT,
        skip_patterns=None,
        root_recovery_clicks=None,
    ):
        self.driver = driver
        self.bundle_id = bundle_id
        self.output_root = Path(output_dir)
        self.max_pages = max_pages
        self.max_scrolls = max_scrolls
        self.skip_patterns = skip_patterns if skip_patterns is not None else SKIP_RESOURCE_ID_PATTERNS_DEFAULT
        self.root_recovery_clicks = root_recovery_clicks if root_recovery_clicks is not None else ROOT_RECOVERY_CLICKS_DEFAULT

    # scale 供解析层使用（IOSParseMixin 通过 self.scale 访问 driver 的 scale）
    @property
    def scale(self) -> float:
        return self.driver.scale

    # ── 屏幕名派生（§Phase 3：navTitle 或 tabSel 或 bundle 短名）──

    def _screen_name(self, activity_info: dict) -> str:
        nav = activity_info.get("nav_title") or ""
        tab = activity_info.get("tab_selected") or ""
        bundle = activity_info.get("bundle_id", "") or self.bundle_id or ""
        raw = nav or tab or (bundle.split(".")[-1] if bundle else "Screen")
        # 清洗成可用作目录后缀的字符
        name = re.sub(r"[^0-9A-Za-z一-鿿]+", "_", raw).strip("_")
        return name[:40] if name else "Screen"

    # ── 元素过滤 ──

    def should_skip_element(self, elem: dict) -> bool:
        rid = elem.get("resource-id", "")
        text = elem.get("text", "")
        desc = elem.get("content-desc", "")
        cls = elem.get("class", "")

        for pattern in self.skip_patterns:
            if pattern in rid:
                return True

        # 无任何标识的裸 Image → 跳过（防狂点，§4.1）
        if not text and not desc and not rid:
            if "Image" in cls or "Other" in cls:
                return True
        return False

    def is_in_target_app(self, activity_info: dict) -> bool:
        bundle = activity_info.get("bundle_id", "")
        return bool(bundle) and (bundle == self.bundle_id)

    # ── 滚动补采 ──

    def _scroll_progress_keys(self, xml_content: str) -> set:
        # 结构进度键：(type, name) 集合，不含 value/rect。判"滑动后是否出现新内容"——
        # 出现新 (type,name)=有新内容、继续；一次滑动无任何新键=到端、停止。
        import xml.etree.ElementTree as ET
        keys = set()
        if not xml_content:
            return keys
        try:
            root = ET.fromstring(xml_content)
        except ET.ParseError:
            return keys
        for el in root.iter():
            name = el.get("name", "")
            if name:
                keys.add((self._short_type(el.tag), name))
        return keys

    def scroll_and_dump(
        self,
        page_dir: Path,
        container_bounds: tuple,
        initial_xml: str = "",
    ):
        # 沿"有效轴"遍历补采：先竖向滚到底、再横向翻页到尽头（横向≈鸿蒙 Swiper）。
        #   - 每轴各自在"结构进度键不再新增"时停止（不再用整树相等即停，避免挑错容器 1 次误判到底）；
        #   - 每个补采记配方 [["v",k]]/[["h",j]] 供 replay_scroll 复现；横向前尽量回顶，与 replay 一致。
        x1, y1, x2, y2 = container_bounds
        cx = (x1 + x2) // 2
        cy = (y1 + y2) // 2
        w = x2 - x1
        h = y2 - y1

        xml_list = []
        xml_paths = []
        ss_paths = []
        recipes = []
        seen = set(self._scroll_progress_keys(initial_xml)) if initial_xml else set()
        counter = [0]

        def _swipe(axis):
            if axis == "h":
                fx, fy, tx, ty = x1 + int(w * 0.8), cy, x1 + int(w * 0.2), cy
            elif axis == "v_up":
                fx, fy, tx, ty = cx, y1 + int(h * 0.3), cx, y1 + int(h * 0.7)
            else:
                fx, fy, tx, ty = cx, y1 + int(h * 0.7), cx, y1 + int(h * 0.3)
            self.driver._post(
                "/wda/dragfromtoforduration",
                {"fromX": self.driver._to_points(fx), "fromY": self.driver._to_points(fy),
                 "toX": self.driver._to_points(tx), "toY": self.driver._to_points(ty),
                 "duration": self.driver.scroll_duration_s},
                with_session=True,
            )
            self.driver.wait_for_idle()

        def _save(new_xml, recipe, tag):
            counter[0] += 1
            n = counter[0]
            xml_list.append(new_xml)
            xp = page_dir / f"view_scroll_{n}.xml"
            xp.write_text(new_xml, encoding="utf-8")
            xml_paths.append(xp)
            recipes.append(recipe)
            data = self.driver.screencap_bytes()
            if data:
                sp = page_dir / f"screenshot_scroll_{n}.png"
                sp.write_bytes(data)
                ss_paths.append(sp)
            print(f"   📸 补采 {n} [{tag} {recipe}]：XML + 截图已保存")

        vsteps = 0
        for k in range(1, self.max_scrolls + 1):
            _swipe("v")
            new_xml = self.driver.dump_xml_quick()
            nk = self._scroll_progress_keys(new_xml)
            if not (nk - seen):
                print(f"   📜 竖向第 {k} 次无新内容，竖向到底")
                break
            seen |= nk
            vsteps = k
            _save(new_xml, [["v", k]], "竖向")

        for _ in range(vsteps):
            _swipe("v_up")

        for j in range(1, self.max_scrolls + 1):
            _swipe("h")
            new_xml = self.driver.dump_xml_quick()
            nk = self._scroll_progress_keys(new_xml)
            if not (nk - seen):
                print(f"   📜 横向第 {j} 次无新内容，横向到尽头")
                break
            seen |= nk
            _save(new_xml, [["h", j]], "横向")

        return xml_list, xml_paths, ss_paths, recipes

    # ── 页面采集 ──

    def capture_page(self, label: str):
        tmp_dir = self.output_root / "_tmp_capture"
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
        tmp_dir.mkdir(exist_ok=True)

        print(f"\n📄 [采集中] {label}")

        xml_content = self.driver.get_view_xml_fast(tmp_dir)
        print(f"   View XML 已保存 ({len(xml_content)} bytes)")

        act_info = self.driver.get_current_screen(xml_content)
        print(f"   Bundle : {act_info.get('bundle_id', 'N/A')}")
        print(f"   NavTitle: {act_info.get('nav_title', 'N/A')} | Tab: {act_info.get('tab_selected', 'N/A')}")

        self.driver.take_screenshot(tmp_dir)
        print(f"   截图已保存")

        all_screenshots = [tmp_dir / "screenshot.png"]
        all_view_xmls = [tmp_dir / "view.xml"]
        all_xml_contents = [xml_content]
        all_recipes = [[]]
        scroll_containers = self.find_scrollable_containers(xml_content)
        if scroll_containers:
            container = scroll_containers[0]
            print(f"   📜 检测到可滚动容器: {container['class']} {container.get('resource-id', '')}")
            scroll_xmls, scroll_xml_paths, scroll_ss, scroll_recipes = self.scroll_and_dump(
                tmp_dir, container["bounds"], initial_xml=xml_content,
            )
            if scroll_xmls:
                all_xml_contents.extend(scroll_xmls)
                all_view_xmls.extend(scroll_xml_paths)
                all_screenshots.extend(scroll_ss)
                all_recipes.extend(scroll_recipes)
                print(f"   📜 滚动采集完成：{len(scroll_xmls)} 次滚动，共 {len(all_screenshots)} 张截图")

        # 语义去重（不含 bounds，坐标漂移不会造成重复入队）：同一语义元素跨滚动快照
        # 只保留首次出现；同一快照内的同语义重复元素用 ordinal（快照内序号）区分。
        seen_sems = set()
        clickable = []
        for idx, xc in enumerate(all_xml_contents):
            snapshot_counts: dict = {}
            for elem in self.get_clickable_elements(xc):
                core = (
                    elem.get("class", ""),
                    elem.get("resource-id", ""),
                    elem.get("text", ""),
                    elem.get("content-desc", ""),
                )
                ordinal = snapshot_counts.get(core, 0)
                snapshot_counts[core] = ordinal + 1
                if core + (ordinal,) in seen_sems:
                    continue
                seen_sems.add(core + (ordinal,))
                elem["ordinal"] = ordinal
                elem["scroll_index"] = idx
                elem["scroll_recipe"] = all_recipes[idx] if idx < len(all_recipes) else []
                clickable.append(elem)
        print(f"   可点击元素: {len(clickable)} 个")

        scroll_container_bounds = None
        if scroll_containers:
            scroll_container_bounds = scroll_containers[0]["bounds"]

        # 滚动区归属：滚动快照里出现的、或中心点落在滚动容器内的 → 数据区元素
        # （参与代表采样）；其余为固定框架（chrome，参与全局去重）。
        for e in clickable:
            in_scroll = e.get("scroll_index", 0) > 0
            if not in_scroll and scroll_container_bounds and e.get("center"):
                x1, y1, x2, y2 = scroll_container_bounds
                cx, cy = e["center"]
                in_scroll = x1 <= cx <= x2 and y1 <= cy <= y2
            e["in_scroll"] = in_scroll

        record = {
            "page_id": None,
            "label": label,
            "timestamp": datetime.now().isoformat(),
            "activity_info": act_info,
            "clickable_count": len(clickable),
            "clickable_elements": clickable,
            "scroll_container_bounds": list(scroll_container_bounds) if scroll_container_bounds else None,
            "_tmp_dir": str(tmp_dir),
            "_screenshots": [str(p) for p in all_screenshots],
            "_view_xmls": [str(p) for p in all_view_xmls],
        }
        return record, xml_content, clickable, scroll_container_bounds

    # ── 屏幕定型探测（§4.2：避免拿加载/动画中间态当身份）──

    def _settled_screen(self) -> tuple[str, str]:
        """等到连续两次 dump 的模板键一致（或超时），返回 (screen_key, xml)。"""
        xml = self.driver.dump_xml_quick()
        key = self.screen_key(xml)
        deadline = time.time() + SETTLE_TIMEOUT_S
        while time.time() < deadline:
            time.sleep(0.3)
            xml2 = self.driver.dump_xml_quick()
            key2 = self.screen_key(xml2)
            if key2 == key:
                break
            xml, key = xml2, key2
        return key, xml

    # ── 边模型（§4.2：frontier = (来源屏幕, 元素语义 id)，替代 路径×元素实例）──

    @staticmethod
    def _sem_id(elem: dict) -> tuple:
        return (
            elem.get("class", ""),
            elem.get("resource-id", ""),
            elem.get("text", ""),
            elem.get("content-desc", ""),
            elem.get("ordinal", 0),
        )

    def _enqueue_screen_elements(self, src_key: str, clickable: list, scroll_bounds):
        """把一个屏幕的可点击元素按三道过滤入队为待探索边：
        1. 低价值元素过滤（同旧版 should_skip_element）；
        2. 共享 chrome 全局去重 —— 固定位置 + 同语义的框架元素（tab bar 等）
           会出现在多个屏幕上，全局只探索一次；
        3. 同构代表采样 —— 滚动区内子树模板相同的元素（数据列表行）只探索前
           SAMPLE_KEEP 个（同模板行通向同一详情模板，逐行探索没有增量）。"""
        group_counts: dict = {}
        for e in clickable:
            if e.get("in_scroll"):
                g = e.get("tpl", "")
                group_counts[g] = group_counts.get(g, 0) + 1

        group_taken: dict = {}
        sampled_here = 0
        for e in clickable:
            if self.should_skip_element(e):
                self.stats["skipped_elements"] += 1
                continue
            if not e.get("in_scroll"):
                chrome_key = self._sem_id(e)[:4] + (e.get("bounds", ""),)
                if chrome_key in self.explored_chrome:
                    self.stats["chrome_skipped"] += 1
                    continue
                self.explored_chrome.add(chrome_key)
            else:
                g = e.get("tpl", "")
                if group_counts.get(g, 0) >= SAMPLE_GROUP_MIN:
                    if group_taken.get(g, 0) >= SAMPLE_KEEP:
                        self.stats["sampled_skipped"] += 1
                        sampled_here += 1
                        continue
                    group_taken[g] = group_taken.get(g, 0) + 1

            sem = self._sem_id(e)
            if (src_key, sem) in self.tried_edges:
                continue
            recipe = e.get("scroll_recipe") or []
            scroll_info = None
            if recipe and scroll_bounds:
                scroll_info = {"recipe": recipe, "container_bounds": list(scroll_bounds)}
            self.queue.append((src_key, sem, scroll_info))

        if sampled_here:
            print(f"   ✂️ 代表采样：{sampled_here} 个同构列表元素未入队（每组只探索前 {SAMPLE_KEEP} 个）")

    # ── 重启回放导航（§4.2 / §4.4：terminate+launch 回根，用模板键自校验）──

    def restart_to_root(self, root_screen_key: Optional[str]) -> bool:
        def _is_at_root() -> bool:
            if root_screen_key is None:
                return True
            cur, _ = self._settled_screen()
            if cur != root_screen_key:
                print(f"   [DEBUG] 根屏幕不匹配：期望 {root_screen_key} 实际 {cur}")
                return False
            return True

        def _try_recovery_clicks() -> bool:
            if not self.root_recovery_clicks:
                return False
            print(f"   [INFO] 尝试通过点击路径恢复到根页面...")
            for step in self.root_recovery_clicks:
                xml = self.driver.dump_xml_quick()
                clickable = self.get_clickable_elements(xml)
                found = None
                for e in clickable:
                    if step.get("content-desc") and e.get("content-desc") == step["content-desc"]:
                        found = e; break
                    if step.get("text") and e.get("text") == step["text"]:
                        found = e; break
                    if step.get("resource-id") and e.get("resource-id") == step["resource-id"]:
                        found = e; break
                if found and found.get("center"):
                    self.driver.tap(found["center"][0], found["center"][1])
                elif step.get("center"):
                    self.driver.tap(step["center"][0], step["center"][1])
                else:
                    print(f"   [WARN] 恢复路径中未找到元素: {step}")
                    return False
            return _is_at_root()

        # §4.4：terminate + launch（不杀 WDA、session 不重连）
        self.driver.restart(self.bundle_id)

        for _retry in range(4):
            if _is_at_root():
                return True
            print(f"   [INFO] 等待页面加载完成... (重试 {_retry + 1}/4)")
            time.sleep(2)

        print(f"   [WARN] terminate+launch 后未到达根屏幕（App 可能恢复了上次界面）")
        if _try_recovery_clicks():
            return True

        print(f"   [INFO] 尝试 back + 点击路径恢复...")
        self.driver.press_back()
        if _is_at_root():
            return True
        if _try_recovery_clicks():
            return True

        print(f"   [WARN] 所有恢复方式均失败，跳过此次导航")
        return False

    def navigate_via_restart(
        self,
        click_path: list,
        root_screen_key: Optional[str],
        step_keys: Optional[list] = None,
    ) -> bool:
        """回根后按 click_path 重放；step_keys[i] 为第 i 步之后应到达的屏幕模板键，
        逐步校验（模板级，内容变化不算跑偏），不匹配即剪枝。"""
        if not self.bundle_id:
            print("   [WARN] bundle_id 为空，无法导航")
            return False

        if not self.restart_to_root(root_screen_key):
            print("   [ERR] 无法回到根页面，导航失败")
            return False

        for i, step in enumerate(click_path):
            xml = self.driver.dump_xml_quick()

            step_scroll = step.get("scroll_info")
            if step_scroll and step_scroll.get("recipe"):
                self.driver.replay_scroll(
                    tuple(step_scroll["container_bounds"]),
                    step_scroll["recipe"],
                )
                xml = self.driver.dump_xml_quick()

            sem = (
                step.get("class", ""),
                step.get("resource-id", ""),
                step.get("text", ""),
                step.get("content-desc", ""),
                step.get("ordinal", 0),
            )
            found = self.find_element_on_screen(xml, sem)
            is_long = step.get("long-clickable", False)
            if found and found.get("center"):
                self.driver.tap_or_long_press(found["center"][0], found["center"][1], is_long)
            elif step.get("center"):
                print(f"   [WARN] 未找到元素 {step.get('element', '?')}，使用记录坐标")
                self.driver.tap_or_long_press(step["center"][0], step["center"][1], is_long)
            else:
                print(f"   [ERR] 无法导航到步骤: {step.get('element', '?')}")
                return False

            if step_keys and i < len(step_keys) and step_keys[i]:
                cur, _ = self._settled_screen()
                if cur != step_keys[i]:
                    print(f"   [WARN] 步骤 {i + 1} 后屏幕模板不匹配（期望 {step_keys[i]} 实际 {cur}），判定跑偏，剪枝")
                    return False
        return True

    # ── 断点续跑（图状态恢复：节点表从 index.json + view.xml 重算，队列优先精确恢复）──

    def _save_queue(self, queue: deque):
        items = [[src_key, list(sem), scroll_info] for src_key, sem, scroll_info in queue]
        try:
            (self.output_root / "queue_checkpoint.json").write_text(
                json.dumps(items, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception as e:
            print(f"  [WARN] 保存队列检查点失败: {e}")

    def _load_queue(self) -> "deque | None":
        qfile = self.output_root / "queue_checkpoint.json"
        if not qfile.exists():
            return None
        try:
            items = json.loads(qfile.read_text(encoding="utf-8"))
            q: deque = deque()
            for src_key, sem_list, scroll_info in items:
                if not isinstance(src_key, str):
                    raise ValueError("旧版检查点格式")
                q.append((src_key, tuple(sem_list), scroll_info))
            return q
        except Exception as e:
            print(f"  [WARN] 加载队列检查点失败: {e}，将按入队规则重建队列")
            return None

    def _try_load_checkpoint(self) -> bool:
        """从 index.json 恢复节点表（screen_key 由 view.xml 重算，无需持久化身份），
        队列优先精确恢复 queue_checkpoint.json，否则对每个已采页面重跑入队规则。"""
        index_file = self.output_root / "index.json"
        if not index_file.exists():
            return False
        try:
            pages_index = json.loads(index_file.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"  [WARN] 读取 index.json 失败: {e}，重新开始")
            return False
        if not pages_index:
            return False

        print(f"\n⏩ 发现已有检查点：{len(pages_index)} 个页面，尝试断点续跑...")

        page_keys = []  # 与 pages_index 对齐的 screen_key（重建队列用）
        for page in pages_index:
            page_id = page.get("page_id", "")
            key = None
            m = re.match(r"page_(\d+)", page_id)
            if m:
                self.page_counter = max(self.page_counter, int(m.group(1)))
                view_xml_path = self.output_root / page_id / "view.xml"
                if view_xml_path.exists():
                    xml_content = view_xml_path.read_text(encoding="utf-8", errors="replace")
                    key = self.screen_key(xml_content)
                    if key not in self.screens:
                        self.screens[key] = {
                            "page_id": page_id,
                            "path": page.get("click_path") or [],
                            "step_keys": page.get("step_keys") or [],
                            "fail_count": 0,
                        }
            page_keys.append(key)
        self.pages_index = pages_index

        saved_queue = self._load_queue()
        if saved_queue is not None:
            self.queue = saved_queue
            print(f"   队列已从检查点恢复：{len(self.queue)} 条待探索边（精确续跑）")
        else:
            for page, key in zip(pages_index, page_keys):
                if key and self.screens[key]["page_id"] == page.get("page_id"):
                    self._enqueue_screen_elements(
                        key, page.get("clickable_elements", []), page.get("scroll_container_bounds"),
                    )
            print(f"   队列已按入队规则重建：{len(self.queue)} 条待探索边")

        print(f"   已恢复 {len(self.screens)} 个屏幕节点")
        return True

    # ── 页面提交 ──

    def _commit_page(self, record: dict) -> str:
        self.page_counter += 1
        screen_name = self._screen_name(record.get("activity_info", {}))
        suffix = f"_{screen_name}" if screen_name else ""
        page_id = f"page_{self.page_counter:04d}{suffix}"
        page_dir = self.output_root / page_id

        tmp_dir = Path(record["_tmp_dir"])
        if tmp_dir.exists():
            tmp_dir.rename(page_dir)
        else:
            page_dir.mkdir(exist_ok=True)

        record["page_id"] = page_id
        record["screenshot"] = f"{page_id}/screenshot.png"
        record["view_xml"] = f"{page_id}/view.xml"

        screenshots_list = [f"{page_id}/screenshot.png"]
        tmp_screenshots = record.pop("_screenshots", [])
        for ss_path_str in tmp_screenshots:
            ss_name = Path(ss_path_str).name
            if ss_name != "screenshot.png":
                screenshots_list.append(f"{page_id}/{ss_name}")
        record["screenshots"] = screenshots_list

        view_xmls_list = [f"{page_id}/view.xml"]
        tmp_view_xmls = record.pop("_view_xmls", [])
        for xml_path_str in tmp_view_xmls:
            xml_name = Path(xml_path_str).name
            if xml_name != "view.xml":
                view_xmls_list.append(f"{page_id}/{xml_name}")
        record["view_xmls"] = view_xmls_list

        del record["_tmp_dir"]

        (page_dir / "meta.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"   ✅ 已保存为 [{page_id}]")
        return page_id

    def _commit_manual_page(self, record: dict, page_counter: int) -> str:
        screen_name = self._screen_name(record.get("activity_info", {}))
        suffix = f"_{screen_name}" if screen_name else ""
        page_id = f"manual_{page_counter:04d}{suffix}"
        page_dir = self.output_root / page_id

        tmp_dir = Path(record["_tmp_dir"])
        if tmp_dir.exists():
            tmp_dir.rename(page_dir)
        else:
            page_dir.mkdir(exist_ok=True)

        record["page_id"] = page_id
        record["screenshot"] = f"{page_id}/screenshot.png"
        record["view_xml"] = f"{page_id}/view.xml"

        screenshots_list = [f"{page_id}/screenshot.png"]
        tmp_screenshots = record.pop("_screenshots", [])
        for ss_path_str in tmp_screenshots:
            ss_name = Path(ss_path_str).name
            if ss_name != "screenshot.png":
                screenshots_list.append(f"{page_id}/{ss_name}")
        record["screenshots"] = screenshots_list

        view_xmls_list = [f"{page_id}/view.xml"]
        tmp_view_xmls = record.pop("_view_xmls", [])
        for xml_path_str in tmp_view_xmls:
            xml_name = Path(xml_path_str).name
            if xml_name != "view.xml":
                view_xmls_list.append(f"{page_id}/{xml_name}")
        record["view_xmls"] = view_xmls_list

        del record["_tmp_dir"]

        (page_dir / "meta.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"   ✅ 已保存为 [{page_id}]")
        return page_id

    # ── HTML 报告生成 ──

    def generate_html_report(self, pages: list[dict]):
        cards = ""
        for p in pages:
            activity = html_module.escape(p["activity_info"].get("current_focus", "N/A"))
            resumed = html_module.escape(p["activity_info"].get("resumed_activity", "N/A"))
            click_path = p.get("click_path", [])
            if click_path == "manual":
                desc = html_module.escape(p.get("description", "手动采集"))
                path_display = f"（手动采集：{desc}）"
            elif click_path:
                long_click_tag = '<b class="long-click">长按</b>'
                path_display = " → ".join(
                    [
                        "<code>{}</code> {} <b>{}</b>".format(
                            html_module.escape(s['from']),
                            long_click_tag if s.get('long-clickable') else '点击',
                            html_module.escape(s['element']),
                        )
                        for s in click_path
                    ]
                )
            else:
                path_display = "（初始页）"
            screenshot_path = html_module.escape(p["screenshot"])
            screenshots = p.get("screenshots", [screenshot_path])
            view_xmls = p.get("view_xmls", [p["view_xml"]])
            if len(screenshots) > 1:
                pairs_html = ""
                for idx, ss in enumerate(screenshots):
                    xml_link = view_xmls[idx] if idx < len(view_xmls) else view_xmls[-1]
                    label_tag = "初始" if idx == 0 else f"滚动{idx}"
                    pairs_html += (
                        f'<div class="scroll-pair">'
                        f'<img src="{html_module.escape(ss)}" alt="screenshot" onerror="this.style.display=\'none\'"/>'
                        f'<a href="{html_module.escape(xml_link)}" target="_blank">{label_tag} XML</a>'
                        f'</div>'
                    )
                screenshots_html = f'<div class="screenshots-gallery">{pairs_html}</div>'
            else:
                screenshots_html = f'<img src="{html_module.escape(screenshots[0])}" alt="screenshot" onerror="this.style.display=\'none\'"/>'
            label_escaped = html_module.escape(p["label"])
            page_id_escaped = html_module.escape(p["page_id"])
            view_xml_escaped = html_module.escape(p["view_xml"])
            if len(view_xmls) > 1:
                xml_links_html = " ".join(
                    f'<a href="{html_module.escape(vx)}" target="_blank">📄 XML{"" if i == 0 else f"_{i}"}</a>'
                    for i, vx in enumerate(view_xmls)
                )
            else:
                xml_links_html = f'<a href="{view_xml_escaped}" target="_blank">📄 查看 View XML</a>'
            cards += f"""
            <div class="card">
              <div class="card-header">
                <span class="pid">{page_id_escaped}</span>
                <span class="label">{label_escaped}</span>
                <span class="time">{html_module.escape(p["timestamp"][:19])}</span>
              </div>
              <div class="card-body">
                {screenshots_html}
                <div class="meta">
                  <div><b>Screen:</b> <code>{activity}</code></div>
                  <div><b>Bundle:</b> <code>{resumed}</code></div>
                  <div><b>点击路径:</b> {path_display}</div>
                  <div><b>可点击元素:</b> {p["clickable_count"]} 个</div>
                  <div class="links">
                    {xml_links_html}
                    <a href="{page_id_escaped}/meta.json" target="_blank">🗂 元数据 JSON</a>
                  </div>
                </div>
              </div>
            </div>"""

        html = f"""<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="UTF-8">
<title>iOS 页面遍历报告（加速版）</title>
<style>
  body {{ font-family: -apple-system, sans-serif; background: #f5f5f5; margin: 0; padding: 20px; }}
  h1 {{ color: #333; }}
  .summary {{ background: #fff; border-radius: 8px; padding: 16px; margin-bottom: 20px; box-shadow: 0 1px 4px rgba(0,0,0,.1); }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(420px, 1fr)); gap: 16px; }}
  .card {{ background: #fff; border-radius: 8px; overflow: hidden; box-shadow: 0 1px 4px rgba(0,0,0,.1); }}
  .card-header {{ background: #1a73e8; color: #fff; padding: 10px 14px; display: flex; gap: 10px; align-items: center; }}
  .pid {{ font-weight: bold; font-size: 13px; background: rgba(255,255,255,.2); padding: 2px 8px; border-radius: 4px; }}
  .label {{ flex: 1; font-size: 14px; }}
  .time {{ font-size: 11px; opacity: .8; }}
  .card-body {{ display: flex; gap: 12px; padding: 12px; }}
  .card-body img {{ width: 140px; height: auto; border-radius: 4px; border: 1px solid #eee; object-fit: cover; flex-shrink: 0; }}
  .screenshots-gallery {{ display: flex; gap: 6px; overflow-x: auto; flex-shrink: 0; max-width: 320px; padding-bottom: 4px; }}
  .screenshots-gallery img {{ width: 120px; height: auto; border-radius: 4px; border: 1px solid #eee; object-fit: cover; flex-shrink: 0; }}
  .scroll-pair {{ display: flex; flex-direction: column; align-items: center; gap: 2px; flex-shrink: 0; }}
  .scroll-pair a {{ font-size: 10px; color: #1a73e8; text-decoration: none; }}
  .scroll-pair a:hover {{ text-decoration: underline; }}
  .meta {{ font-size: 12px; color: #444; display: flex; flex-direction: column; gap: 6px; overflow: hidden; }}
  .meta code {{ font-size: 11px; background: #f0f0f0; padding: 1px 4px; border-radius: 3px; word-break: break-all; }}
  .links {{ display: flex; gap: 10px; margin-top: 4px; }}
  .links a {{ color: #1a73e8; text-decoration: none; font-size: 12px; }}
  .links a:hover {{ text-decoration: underline; }}
  .long-click {{ color: #e65100; background: #fff3e0; padding: 1px 5px; border-radius: 3px; font-size: 11px; }}
</style>
</head>
<body>
<h1>📱 iOS 页面遍历报告（加速版）</h1>
<div class="summary">
  <b>生成时间：</b>{datetime.now().strftime("%Y-%m-%d %H:%M:%S")} &nbsp;|&nbsp;
  <b>共采集页面：</b>{len(pages)} 个
</div>
<div class="grid">
{cards}
</div>
</body>
</html>"""

        (self.output_root / "report.html").write_text(html, encoding="utf-8")

    # ── 主遍历逻辑（BFS + 重启导航 + 轻量探测）──

    def _flush_report(self):
        try:
            (self.output_root / "index.json").write_text(
                json.dumps(self.pages_index, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.generate_html_report(self.pages_index)
            self._save_queue(self.queue)
        except Exception as e:
            print(f"  [WARN] 写入报告失败: {e}")

    def crawl(self):
        if not self.driver.check_device():
            return

        # §4.5 授权（模拟器全对齐；真机部分对齐）
        self.driver.grant_permissions(self.bundle_id)

        # 冷启动到目标 App（§4.4 terminate+launch）
        print(f"启动目标 App: {self.bundle_id} ...")
        self.driver.restart(self.bundle_id)
        activity_info = self.driver.get_current_screen()
        if not self.is_in_target_app(activity_info):
            print(
                f"[ERR] 启动后仍未进入目标 App ({self.bundle_id})，"
                f"当前 bundle={activity_info.get('bundle_id')}，请检查 --bundle-id 是否正确"
            )
            return

        self.output_root.mkdir(exist_ok=True)

        # 图状态（§4.2）：节点 = 布局模板（screen_key → 规范路径），边 = (来源屏, 元素语义 id)
        self.pages_index = []
        self.screens = {}
        self.tried_edges = set()
        self.explored_chrome = set()
        self.blocked_sems = set()
        self.queue = deque()
        self.page_counter = 0
        self.stats = {
            "skipped_elements": 0,
            "probe_skipped": 0,
            "chrome_skipped": 0,
            "sampled_skipped": 0,
        }

        print(f"\n📂 输出目录: {self.output_root.resolve()}\n")
        print("=" * 60)
        print("开始遍历（图模型：布局模板节点 + 边级去重 / WDA 驱动）...")
        print("=" * 60)

        if not self._try_load_checkpoint():
            record, xml_content, clickable, init_scroll_bounds = self.capture_page("初始页面")
            root_key = self.screen_key(xml_content)
            page_id = self._commit_page(record)
            record["click_path"] = []
            record["step_keys"] = []
            record["screen_key"] = root_key
            (self.output_root / page_id / "meta.json").write_text(
                json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            self.screens[root_key] = {"page_id": page_id, "path": [], "step_keys": [], "fail_count": 0}
            self.pages_index.append(record)
            self._flush_report()
            self._enqueue_screen_elements(root_key, clickable, init_scroll_bounds)

        root_key = next((k for k, n in self.screens.items() if not n["path"]), None)

        while self.queue and self.page_counter < self.max_pages:
            src_key, sem_id, scroll_info = self.queue.popleft()

            # 边级去重发生在导航之前：重复边一次设备操作都不花
            if (src_key, sem_id) in self.tried_edges or sem_id[:4] in self.blocked_sems:
                continue
            self.tried_edges.add((src_key, sem_id))

            node = self.screens.get(src_key)
            if node is None or node["fail_count"] >= MAX_NODE_NAV_FAILURES:
                continue

            label_text = sem_id[2] or sem_id[3] or sem_id[1] or "unknown"
            print(f"\n🧭 探索边: [{node['page_id']}] → 「{label_text}」")

            if not self.navigate_via_restart(node["path"], root_key, node["step_keys"]):
                node["fail_count"] += 1
                print(f"   [ERR] 导航到 [{node['page_id']}] 失败（{node['fail_count']}/{MAX_NODE_NAV_FAILURES}），跳过此边")
                continue
            node["fail_count"] = 0

            fresh_xml = self.driver.dump_xml_quick()
            if scroll_info and scroll_info.get("recipe"):
                print(f"   📜 按配方滚动到元素位置: {scroll_info['recipe']}")
                self.driver.replay_scroll(tuple(scroll_info["container_bounds"]), scroll_info["recipe"])
                fresh_xml = self.driver.dump_xml_quick()

            found_elem = self.find_element_on_screen(fresh_xml, sem_id)
            if not found_elem or not found_elem.get("center"):
                print(f"   [SKIP] 无法找到元素: {sem_id[:4]}")
                continue

            center = found_elem["center"]
            is_long = found_elem.get("long-clickable", False)
            print(f"👆 点击: [{label_text}] @ {center}" + ("（长按）" if is_long else ""))
            self.driver.tap_or_long_press(center[0], center[1], is_long)

            # 等模板身份定型再判重，避免拿加载/动画中间态当新屏幕
            new_key, probe_xml = self._settled_screen()
            probe_info = self.driver.get_current_screen(probe_xml)

            if not self.is_in_target_app(probe_info):
                print(f"   ⚠️  跳转到其他 App，标记该元素并跳过")
                self.blocked_sems.add(sem_id[:4])
                continue

            if new_key in self.screens:
                print(f"   ♻️  已访问过 [{self.screens[new_key]['page_id']}]，跳过（省截图）")
                self.stats["probe_skipped"] += 1
                continue

            new_record, new_xml, new_clickable, new_scroll_bounds = self.capture_page(f"点击'{label_text}'后")
            # 采集期间页面可能继续定型：以落盘的 view.xml 重算身份，且必须再查一次重
            #（否则探测态 ≠ 定型态时同一屏幕会被反复落库）
            new_key = self.screen_key(new_xml)
            if new_key in self.screens:
                print(f"   ♻️  采集后判定与 [{self.screens[new_key]['page_id']}] 同屏，丢弃本次采集")
                self.stats["probe_skipped"] += 1
                continue

            page_id = self._commit_page(new_record)

            step = {
                "from": node["page_id"],
                "element": label_text,
                "class": sem_id[0],
                "resource-id": sem_id[1],
                "text": sem_id[2],
                "content-desc": sem_id[3],
                "ordinal": sem_id[4],
                "center": list(center),
                "long-clickable": is_long,
                "scroll_info": scroll_info,
            }
            new_path = node["path"] + [step]
            new_step_keys = node["step_keys"] + [new_key]

            new_record["came_from"] = node["page_id"]
            new_record["trigger_element"] = label_text
            new_record["click_path"] = new_path
            new_record["step_keys"] = new_step_keys
            new_record["screen_key"] = new_key
            (self.output_root / page_id / "meta.json").write_text(
                json.dumps(new_record, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.screens[new_key] = {
                "page_id": page_id, "path": new_path, "step_keys": new_step_keys, "fail_count": 0,
            }
            self.pages_index.append(new_record)
            self._flush_report()
            self._enqueue_screen_elements(new_key, new_clickable, new_scroll_bounds)

        self.driver.flush_pending_pulls()
        self._flush_report()

        # 队列耗尽 = 真正跑完 → 清理检查点；因 max_pages 停止 → 保留剩余队列，
        # 调大 --max-pages 重跑即可从此处精确续跑
        if self.queue:
            self._save_queue(self.queue)
            print(f"\n⏸️  达到 max_pages 上限，剩余 {len(self.queue)} 条待探索边已存入检查点（调大 --max-pages 可续跑）")
        else:
            try:
                (self.output_root / "queue_checkpoint.json").unlink(missing_ok=True)
            except Exception:
                pass

        print("\n" + "=" * 60)
        print(f"✅ 遍历完成！共采集 {len(self.pages_index)} 个页面（{len(self.screens)} 个屏幕节点）")
        print(f"📂 输出目录: {self.output_root.resolve()}")
        print(f"📋 索引文件: {self.output_root / 'index.json'}")
        print(f"🌐 HTML报告: {self.output_root / 'report.html'}")
        print(f"\n📊 加速统计:")
        print(f"   过滤低价值元素: {self.stats['skipped_elements']} 个")
        print(f"   共享 chrome 全局去重: {self.stats['chrome_skipped']} 个")
        print(f"   同构列表代表采样跳过: {self.stats['sampled_skipped']} 个")
        print(f"   轻量探测跳过（省截图）: {self.stats['probe_skipped']} 次")
        print("=" * 60)

    # ── 手动采集模式（与 Android 对齐）──

    def manual_crawl(self):
        if not self.driver.check_device():
            return

        self.output_root.mkdir(exist_ok=True)

        pages_index = []
        index_file = self.output_root / "index.json"
        if index_file.exists():
            try:
                pages_index = json.loads(index_file.read_text(encoding="utf-8"))
                print(f"📂 已加载 {len(pages_index)} 个已有页面")
            except Exception as e:
                print(f"[WARN] 读取 index.json 失败: {e}，将创建新索引")

        manual_counter = 0
        for p in pages_index:
            pid = p.get("page_id", "")
            m = re.match(r"manual_(\d+)", pid)
            if m:
                manual_counter = max(manual_counter, int(m.group(1)))

        print(f"\n📂 输出目录: {self.output_root.resolve()}")
        print(f"📝 手动采集模式已启动（manual 编号从 {manual_counter + 1} 开始）")
        print("=" * 60)
        print("操作说明：")
        print("  1. 在设备上手动导航到目标页面")
        print('  2. 输入页面描述（如"设置页 > 关于"），然后按回车开始采集')
        print("  3. 输入 q 退出")
        print("=" * 60)

        while True:
            print()
            desc = input("📝 输入页面描述（q 退出）: ").strip()
            if desc.lower() == "q":
                print("👋 退出手动采集模式")
                break
            if not desc:
                desc = "手动采集"

            manual_counter += 1
            record, xml_content, clickable, scroll_bounds = self.capture_page(desc)

            record["click_path"] = "manual"
            record["description"] = desc
            self._commit_manual_page(record, manual_counter)

            pages_index.append(record)

            (self.output_root / "index.json").write_text(
                json.dumps(pages_index, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.generate_html_report(pages_index)
            print(f"   📋 index.json 和 report.html 已更新（共 {len(pages_index)} 个页面）")

        print(f"\n✅ 手动采集完成！共 {len(pages_index)} 个页面（含自动遍历）")
        print(f"📂 输出目录: {self.output_root.resolve()}")


# ─────────────────────────────────────────────
# 入口
# ─────────────────────────────────────────────
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="iOS 模拟器/真机页面遍历工具（WDA 驱动，加速版）")
    parser.add_argument(
        "--bundle-id", "-p",
        required=True,
        help="目标 App bundleId（必选，对标 Android --package）",
    )
    parser.add_argument(
        "--output", "-o",
        required=True,
        help="输出目录（必选）",
    )
    parser.add_argument(
        "--manual", action="store_true",
        help="手动采集模式：手动导航到页面后按回车触发采集",
    )
    parser.add_argument(
        "--udid",
        default=UDID_DEFAULT,
        help="设备 udid（对标 Android --device；缺省自动选 booted 模拟器，真机请显式指定）",
    )
    parser.add_argument(
        "--wda-url",
        default=WDA_URL_DEFAULT,
        help=f"WebDriverAgent 基址（默认: {WDA_URL_DEFAULT}）",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=MAX_PAGES_DEFAULT,
        help=f"最多遍历页面数（默认: {MAX_PAGES_DEFAULT}）",
    )
    parser.add_argument(
        "--max-scrolls",
        type=int,
        default=MAX_SCROLLS_DEFAULT,
        help=f"每个可滚动容器最多滚动次数（默认: {MAX_SCROLLS_DEFAULT}）",
    )
    args = parser.parse_args()

    driver = IOSDriver(
        wda_url=args.wda_url,
        udid=args.udid,
        bundle_id=args.bundle_id,
    )
    crawler = PageCrawler(
        driver=driver,
        bundle_id=args.bundle_id,
        output_dir=args.output,
        max_pages=args.max_pages,
        max_scrolls=args.max_scrolls,
    )

    if args.manual:
        crawler.manual_crawl()
    else:
        crawler.crawl()
